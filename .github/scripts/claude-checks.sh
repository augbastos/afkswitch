#!/usr/bin/env bash
# Claude Code checks for the plugin that need no login. `claude` and `node` must be on PATH; run from the checkout.
#   claude-checks.sh mod      validate the marketplace and the plugin, and run the plugin's tests
#   claude-checks.sh install  install 0.9, update to this checkout, then uninstall, in a throwaway config
set -euo pipefail

# The last tree before the mod-only layout (0.9.0): what an upgrading user has installed.
OLD=d012e9cf1b123e6ffc082386c97b30c124975283

winpath() { (cd "$1" && (pwd -W 2>/dev/null || pwd)); }
repo=$(winpath .)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
# Outside the checkout: the CLI will not run `plugin test` inside a folder it has not trusted.
cd -- "$tmp"
export CLAUDE_CONFIG_DIR="$(winpath "$tmp")/config"
mkdir -p "$CLAUDE_CONFIG_DIR"

# Prints the installed plugin's version, or nothing when it is not installed.
installed() {
  claude plugin list --json | node -e '
    const all = JSON.parse(require("fs").readFileSync(0, "utf8"))
    const mine = (Array.isArray(all) ? all : all.plugins ?? []).find(p => (p.id ?? p.name ?? "").startsWith("afkswitch"))
    if (mine) console.log(mine.version ?? "unknown")'
}
expect() { [ "$(installed)" = "$1" ] || { echo "::error::expected afkswitch ${1:-to be absent}, found: $(installed)"; exit 1; }; }

claude --version
case "${1:-}" in
  mod)
    claude plugin validate --strict "$repo"
    claude plugin validate --strict "$repo/plugin"
    claude plugin test "$repo/plugin"
    ;;
  install)
    # A marketplace folder that first holds 0.9 and then this checkout, as a `git pull` of the real one would.
    market="$(winpath "$tmp")/market"
    mkdir "$market"
    git -C "$repo" cat-file -e "$OLD^{commit}" 2>/dev/null || git -C "$repo" fetch --quiet --depth 1 origin "$OLD"
    git -C "$repo" archive "$OLD" | tar -x -C "$market"
    claude plugin marketplace add "$market"
    claude plugin install afkswitch@afkswitch
    expect 0.9.0

    find "$market" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
    (cd "$repo" && git ls-files -co --exclude-standard -z | tar -c --null -T -) | tar -x -C "$market"
    claude plugin marketplace update afkswitch
    claude plugin update afkswitch@afkswitch
    new=$(node -p 'require(process.argv[1]).version' "$market/plugin/.claude-plugin/plugin.json")
    expect "$new"
    # What is installed now is the mod alone: none of the 0.9 hook scripts or skills came along.
    now=$(find "$CLAUDE_CONFIG_DIR/plugins/cache" -type d -path "*afkswitch*" -name "$new")
    [ -f "$now/hooks/switch.tsx" ] && [ -f "$now/hooks/presence.ts" ] || { echo "::error::the mod is missing from $now"; exit 1; }
    [ -z "$(find "$now" -name '*.py' -o -name skills)" ] || { echo "::error::0.9 files in the updated plugin"; exit 1; }

    claude plugin uninstall afkswitch@afkswitch
    expect ""
    ;;
  *) echo "usage: claude-checks.sh mod|install" >&2; exit 2 ;;
esac
