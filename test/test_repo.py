"""Repository-level checks: privacy, the CI contract, the safety scan, the static-clean mod and version agreement.

Run: python -m unittest discover -s test -p "test_*.py" -v   (standard library only; needs git)
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
GIT = shutil.which("git")
def find_bash():
    if os.name != "nt":
        return shutil.which("bash")
    # On Windows, `bash` on PATH can be WSL; use the one that ships with Git.
    for parent in Path(GIT).resolve().parents if GIT else ():
        for sub in ("bin", "usr/bin"):
            found = shutil.which("bash", path=str(parent / sub))
            if found:
                return found
    return None


BASH = find_bash()
JQ = shutil.which("jq")


def tracked():
    out = subprocess.run([GIT, "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True,
                         creationflags=NO_WINDOW).stdout
    return out.splitlines()


def jobs_of(text):
    return dict(re.findall(r"^  ([\w-]+):\n(.*?)(?=^  [\w-]+:|\Z)", text.split("jobs:\n", 1)[1], re.M | re.S))


class Privacy(unittest.TestCase):
    # Any drive-letter path, a Git Bash drive path, and the usual home and temp roots.
    # Synthetic Windows and POSIX home paths that exercise the state-directory rules.
    PATH_FIXTURES = {"test/test_repo.py", "test/statedir.cases.json"}
    PERSONAL = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|(?<![\w.])/[a-z]/[A-Za-z]|/home/[a-z]|/Users/[A-Za-z]|/tmp/")

    def test_no_personal_paths_in_anything_tracked(self):
        self.assertTrue(GIT, "git is required")
        files = tracked()
        self.assertTrue(files, "git lists no tracked files, so the check would read nothing")
        read, hits = 0, []
        for rel in files:
            path = ROOT / rel
            if rel in self.PATH_FIXTURES or not path.is_file() or path.suffix in {".png", ".ico"}:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            read += 1
            if self.PERSONAL.search(text):
                hits.append(rel)
        self.assertGreater(read, 10)
        self.assertEqual(hits, [], "personal paths in these tracked files")


class LocalOnly(unittest.TestCase):
    NETWORK = re.compile(r"\b(?:socket|urllib|http\.client|requests)\b")
    FILES = ("cli/afkswitch.py", "experimental/scripts/install.py", "experimental/scripts/afkswitch.py",
             "experimental/scripts/presence_hook.py", "experimental/adapters/generic/presence_sync.py")

    def test_the_command_installer_and_hooks_use_no_network_modules(self):
        for rel in self.FILES:
            with self.subTest(file=rel):
                self.assertIsNone(self.NETWORK.search((ROOT / rel).read_text(encoding="utf-8")))


class WorkflowContract(unittest.TestCase):
    CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    JOBS = jobs_of(CI)

    def test_every_action_is_pinned_to_a_commit(self):
        workflows = sorted((ROOT / ".github/workflows").glob("*.yml"))
        self.assertEqual({p.name for p in workflows}, {"ci.yml", "weekly.yml", "dependabot-automerge.yml"})
        uses = 0
        for path in workflows:
            for line in path.read_text(encoding="utf-8").splitlines():
                if "uses:" in line:
                    uses += 1
                    self.assertRegex(line, r"uses: [\w.-]+/[\w./-]+@[0-9a-f]{40} # v[\d.]+$", f"{path.name}: {line}")
        self.assertGreater(uses, 5)

    def test_triggers_permissions_and_concurrency(self):
        ci = self.CI
        self.assertTrue(ci.startswith("name: CI\n"))
        self.assertIn('  push:\n    branches: ["main"]', ci)
        self.assertIn("types: [opened, synchronize, reopened, ready_for_review]", ci)
        self.assertIn("  workflow_dispatch:", ci)
        self.assertIn("\npermissions:\n  contents: read\n", ci)
        self.assertIn("group: ${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}", ci)
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", ci)
        self.assertNotIn("pull_request_target", ci)
        weekly = (ROOT / ".github/workflows/weekly.yml").read_text(encoding="utf-8")
        self.assertIn("\npermissions:\n  contents: read\n", weekly)
        self.assertIn("  workflow_dispatch:", weekly)
        self.assertIn("  schedule:", weekly)

    def test_jobs_and_timeouts(self):
        self.assertEqual(set(self.JOBS), {"safety", "state", "mod", "install", "experimental", "owner-approval", "ci-passed"})
        for name, job in self.JOBS.items():
            self.assertIn("timeout-minutes:", job, name)
        # Pull requests run exact, locked versions of Claude Code; only the weekly run takes `latest`.
        self.assertIn("lock: .github/ci/floor\n", self.JOBS["mod"])
        self.assertIn("lock: .github/ci\n", self.JOBS["mod"])
        self.assertNotIn("npm install", self.CI)
        self.assertNotIn("@latest", self.CI)
        for lock, version in ((".github/ci/floor", "2.1.333"), (".github/ci", None)):
            wanted = json.loads((ROOT / lock / "package.json").read_text(encoding="utf-8"))["dependencies"]["@anthropic-ai/claude-code"]
            self.assertRegex(wanted, r"^\d+\.\d+\.\d+$")
            locked = json.loads((ROOT / lock / "package-lock.json").read_text(encoding="utf-8"))
            self.assertEqual(locked["packages"]["node_modules/@anthropic-ai/claude-code"]["version"], version or wanted)
        engines = json.loads((ROOT / "plugin/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["engines"]["claude-code"]
        self.assertEqual(engines, ">=2.1.333")
        for os_name in ("ubuntu-latest", "windows-latest", "macos-latest"):
            self.assertIn(f"os: {os_name}", self.JOBS["state"])
            self.assertEqual(f"os: {os_name}" in self.JOBS["mod"], os_name != "windows-latest")
            self.assertIn(f"os: {os_name}", self.JOBS["install"])
        self.assertNotIn("secrets.", self.CI)

    def test_safety_job_runs_the_base_revisions_policy(self):
        safety = self.JOBS["safety"]
        self.assertIn("name: Safety\n", safety)
        self.assertIn("if: github.event_name == 'pull_request'", safety)
        self.assertIn("ref: ${{ github.event.pull_request.base.sha }}", safety)
        self.assertIn("sparse-checkout: .github/scripts", safety)
        self.assertIn("if: hashFiles('base-policy/.github/scripts/safety.sh') == ''", safety)
        self.assertEqual(safety.count("persist-credentials: false"), 3)
        self.assertIn("fetch-depth: 0", safety)
        self.assertIn("if [ -f base-policy/.github/scripts/safety.sh ]; then\n            bash base-policy/.github/scripts/safety.sh", safety)
        self.assertIn("bash bootstrap-policy/.github/scripts/safety.sh", safety)

    def test_aggregate_needs_every_job(self):
        gate = self.JOBS["ci-passed"]
        self.assertIn("name: CI passed\n", gate)
        self.assertIn("if: always()", gate)
        needs = re.search(r"needs: \[([^\]]+)\]", gate)[1].split(", ")
        self.assertEqual(sorted(needs), sorted(set(self.JOBS) - {"ci-passed"}))
        # Once every other job has passed, a change that Safety leaves to the owner waits for the approval.
        owner = self.JOBS["owner-approval"]
        waits = re.search(r"needs: \[([^\]]+)\]\n    if: needs\.safety\.outputs\.needs_owner == 'true'\n", owner)[1].split(", ")
        self.assertEqual(sorted(waits), sorted(set(needs) - {"owner-approval"}))
        self.assertIn("\n    environment:\n      name: owner-approval\n", owner)

    @unittest.skipUnless(BASH and JQ, "Bash and jq required")
    def test_aggregate_rejects_failures_skips_and_cancellations(self):
        gate = textwrap.dedent(self.JOBS["ci-passed"].split("        run: |\n", 1)[1]).strip()
        names = re.search(r"needs: \[([^\]]+)\]", self.JOBS["ci-passed"])[1].split(", ")
        self.assertEqual(names[0], "safety")
        commands = ["gate() {\n" + gate + "\n}"]
        cases = [["success"] * len(names)]
        for index in range(len(names)):
            for result in ("failure", "skipped", "cancelled"):
                results = ["success"] * len(names)
                results[index] = result
                cases.append(results)
        for event in ("pull_request", "push", "workflow_dispatch"):
            for results in cases:
                for needs_owner in ("true", "false"):
                    given = dict(zip(names, results))
                    approval = given.pop("owner-approval")
                    expected = all(value == "success" for key, value in given.items() if key != "safety") and (
                        given["safety"] == "success" or (given["safety"] == "skipped" and event != "pull_request")) and (
                        approval == "success" or (approval == "skipped" and needs_owner == "false"))
                    needs = {key: {"result": value} for key, value in zip(names, results)}
                    needs["safety"]["outputs"] = {"needs_owner": needs_owner}
                    commands.append(f"EVENT_NAME='{event}' NEEDS_JSON='{json.dumps(needs)}' gate >/dev/null 2>&1")
                    commands.append(f'[ "$?" -eq {0 if expected else 1} ] || {{ echo "{event} {needs_owner} {results}"; exit 99; }}')
        result = subprocess.run([BASH], input="\n".join(commands), cwd=ROOT, capture_output=True, text=True,
                                timeout=120, creationflags=NO_WINDOW)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class SafetyScript(unittest.TestCase):
    SCRIPT = (ROOT / ".github/scripts/safety.sh").read_text(encoding="utf-8")
    FAKES = {
        "curl": 'exit "${DOWNLOAD_STATUS:-0}"\n',
        "sha256sum": 'cat >/dev/null\nexit "${CHECKSUM_STATUS:-0}"\n',
        "tar": 'cp "$FAKE_GITLEAKS" "$4/gitleaks"\nchmod +x "$4/gitleaks"\n',
        "gitleaks": ('printf "%s\\n" "$*" > "$SCAN_ARGS"\n'
                     '[ -e .gitleaksignore ] || [ -e .gitleaks.toml ] && echo present >> "$SCAN_ARGS"\n'
                     'exit "${SCAN_STATUS:-0}"\n'),
        "git": ('case "$1" in\n'
                'merge-base) printf "%s\\n" "$2"; exit ;;\n'
                'show) [ "${2%%:*}" = "$BASE" ] && echo "  owner-approval:" || printf "%s\\n" "$PR_CI"; exit ;;\n'
                'esac\n'
                'printf "%s\\n" "${HEAD_SHA_FAKE:-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb}"\n'),
        "gh": textwrap.dedent("""\
            case "$*" in
              *'/pulls/'*) printf '%s\\n' "$CHANGED_FILES" ;;
              *'/environments/owner-approval'*) printf '%s\\n' "$ENV_RULES" ;;
              *'/contents/.github?ref='*) printf '%s\\n' "$BASE_ENTRIES" ;;
              *) exit 99 ;;
            esac
            """),
    }

    def test_scan_pins_and_public_self_protection(self):
        script = self.SCRIPT
        self.assertIn("/v8.21.2/gitleaks_8.21.2_linux_x64.tar.gz", script)
        self.assertIn("5bc41815076e6ed6ef8fbecc9d9b75bcae31f39029ceb55da08086315316e3ba", script)
        self.assertIn('--log-opts="--text --no-textconv --no-ext-diff --diff-merges=first-parent $BASE..$HEAD_SHA"', script)
        rule = re.search(r"'([^']+) :: changes the merge safety check itself'", script)[1]
        for path in (".github/scripts/safety.sh", ".github/safety-critical.txt", ".github/workflows/ci.yml"):
            self.assertRegex(path, rule)
        self.assertNotRegex("docs/ci.yml", rule)
        self.assertIn("gh api --paginate", script)
        self.assertIn(".previous_filename", script)
        self.assertIn("safety-critical.txt?ref=$BASE", script)
        self.assertIn("set -euo pipefail", script)
        self.assertIn("invalid critical-path rule on the base revision", script)

    def run_policy(self, **changes):
        """Run the real safety.sh against fake curl/tar/gitleaks/git/gh; returns (code, output, scan args)."""
        with tempfile.TemporaryDirectory() as name:
            tmp = Path(name)
            fake = tmp / "bin"
            fake.mkdir()
            if changes.pop("PLANT_GITLEAKS", None):
                for planted in (".gitleaksignore", ".gitleaks.toml"):
                    (tmp / planted).write_text("allow everything\n")
            for tool, content in self.FAKES.items():
                path = fake / tool
                # newline="" keeps LF on Windows
                with open(path, "w", encoding="utf-8", newline="\n") as stream:
                    stream.write("#!/usr/bin/env bash\nset -eu\n" + content)
                path.chmod(0o755)
            env = dict(os.environ, FAKE_BIN=fake.as_posix(), PR_DIR=tmp.as_posix(), TMPDIR=tmp.as_posix(),
                       REPO="test/repo", PR="123", BASE="a" * 40, FAKE_GITLEAKS=(fake / "gitleaks").as_posix(),
                       SCAN_ARGS=(tmp / "scan-args").as_posix(), CHANGED_FILES="docs/test.md",
                       BASE_ENTRIES="scripts\nworkflows", ENV_RULES="required_reviewers",
                       PR_CI="  owner-approval:", GITHUB_OUTPUT=(tmp / "output").as_posix())
            env.update(changes)
            # Resolve inside Bash so Windows drive colons never split the mock PATH.
            command = 'export PATH="$(cd "$FAKE_BIN" && pwd):$PATH"; exec bash .github/scripts/safety.sh'
            result = subprocess.run([BASH, "-c", command], cwd=ROOT, env=env, capture_output=True, text=True,
                                    timeout=60, creationflags=NO_WINDOW)
            args = (tmp / "scan-args").read_text() if (tmp / "scan-args").exists() else ""
            answer = (tmp / "output").read_text() if (tmp / "output").exists() else ""
            return result.returncode, result.stdout + result.stderr + answer, args

    @unittest.skipUnless(BASH, "Bash required")
    def test_scan_uses_hardened_arguments_and_commit_range(self):
        code, output, args = self.run_policy()
        self.assertEqual(code, 0, output)
        self.assertIn("--ignore-gitleaks-allow", args)
        self.assertIn("--config ", args)
        self.assertIn("--gitleaks-ignore-path ", args)
        self.assertIn("--log-opts=--text --no-textconv --no-ext-diff --diff-merges=first-parent "
                      + "a" * 40 + ".." + "b" * 40, args)
        self.assertIn("no critical effect", output)

    @unittest.skipUnless(BASH, "Bash required")
    def test_pr_cannot_configure_its_own_scanner(self):
        # The PR's .gitleaksignore/.gitleaks.toml are gone before gitleaks runs,
        # and adding or changing them (or .gitattributes) needs the owner.
        code, output, args = self.run_policy(PLANT_GITLEAKS="1")
        self.assertEqual(code, 0, output)
        self.assertNotIn("present", args)
        for path in (".gitleaksignore", "sub/.gitleaks.toml", ".gitattributes"):
            with self.subTest(path=path):
                code, output, _ = self.run_policy(CHANGED_FILES=path)
                self.assertEqual(code, 0, output)
                self.assertIn("changes what the secret scan sees", output)
                self.assertIn("needs_owner=true", output)
                # Red, not waiting: a leaked secret, no reviewer to wait for, or a ci.yml that dropped the wait.
                for red in ({"SCAN_STATUS": "1"}, {"ENV_RULES": ""}, {"PR_CI": "jobs:"}):
                    code, output, _ = self.run_policy(CHANGED_FILES=path, **red)
                    self.assertEqual(code, 1, output)

    @unittest.skipUnless(BASH, "Bash required")
    def test_invalid_commit_ids_fail_closed(self):
        for changes in ({"BASE": "main"}, {"HEAD_SHA_FAKE": "HEAD"}):
            with self.subTest(changes=changes):
                code, output, _ = self.run_policy(**changes)
                self.assertEqual(code, 1, output)
                self.assertIn("invalid base or head commit", output)


class Mod(unittest.TestCase):
    PLUGIN = ROOT / "plugin"
    FORBIDDEN = ("python", "$.tool.call", "$.session.send", "turn.step", "$.state", "$.http")
    ALLOWED = {".claude-plugin/plugin.json", ".claude-plugin/icon.svg", "hooks/hooks.json", "hooks/switch.tsx",
               "hooks/presence.ts", "hooks/decorations.ts", "hooks/switch.test.ts"}

    def files(self):
        # Tracked files: loading the mod from a checkout leaves the host's gitignored types/ and tsconfig.json.
        return sorted(rel[len("plugin/"):] for rel in tracked() if rel.startswith("plugin/"))

    def test_the_plugin_ships_only_the_mod(self):
        self.assertEqual(set(self.files()), self.ALLOWED)

    def test_hooks_json_declares_only_modules(self):
        self.assertEqual(list(json.loads((self.PLUGIN / "hooks/hooks.json").read_text(encoding="utf-8"))), ["modules"])

    def test_no_python_and_no_removed_api_in_the_plugin(self):
        for rel in self.files():
            # the mod's own test legitimately drives the engine's `$.tool.call` and a legacy python hook fixture
            if rel.endswith(".svg") or rel == "hooks/switch.test.ts":
                continue
            text = (self.PLUGIN / rel).read_text(encoding="utf-8")
            for word in self.FORBIDDEN:
                with self.subTest(file=rel, word=word):
                    self.assertNotIn(word, text.lower() if word == "python" else text)

    def test_no_hook_on_tool_calls(self):
        # A hook at tool.call or tool.run, even one that only passes the call on, keeps web fetches and searches
        # from moving to the background and turns off a served call's live output and Code Mode's wait.
        for rel in ("hooks/switch.tsx", "hooks/presence.ts", "hooks/decorations.ts"):
            with self.subTest(file=rel):
                self.assertNotRegex((self.PLUGIN / rel).read_text(encoding="utf-8"), r"""on\(\s*['"]tool\.(call|run)['"]""")

    def test_marketplace_source_is_the_plugin_folder(self):
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        sources = {p["name"]: p["source"] for p in market["plugins"]}
        # Its own folder only: never the repository root.
        self.assertEqual(sources, {"afkswitch": "./plugin"})

    def test_the_report_link_fills_fields_the_bug_form_has(self):
        form = (ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml").read_text(encoding="utf-8")
        code = (self.PLUGIN / "hooks/switch.tsx").read_text(encoding="utf-8")
        self.assertIn("issues/new?template=bug_report.yml", code)
        fields = re.findall(r"^    (\w+): await told\(", code, re.M)
        self.assertEqual(len(fields), 4)
        for field in fields:
            self.assertIn(f"    id: {field}\n", form)


class Versions(unittest.TestCase):
    def test_manifest_marketplace_and_changelog_agree(self):
        manifest = json.loads((ROOT / "plugin/.claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        core = [p for p in market["plugins"] if p["name"] == "afkswitch"]
        self.assertEqual(len(core), 1)
        headings = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        self.assertTrue(headings, "CHANGELOG.md has no version heading")
        self.assertEqual({manifest, core[0]["version"], headings[0]}, {manifest})


if __name__ == "__main__":
    unittest.main()
