// The slice of the Claude Code mods API that presence.ts uses, over real files.
import { spawnSync } from 'node:child_process'
import * as fs from 'node:fs'
import * as path from 'node:path'

export type Faults = { rename?: (from: string, to: string) => void; read?: (file: string) => void; write?: (file: string) => void }

export function host(env: Record<string, string | undefined>, faults: Faults = {}, writes: string[] = []): any {
  return {
    env: { get: async (name: string) => env[name] },
    clock: { after: (ms: number, fn: () => void) => { setTimeout(fn, ms) } },
    plugin: { root: process.cwd() },
    session: { info: async () => ({ platform: process.platform === 'win32' ? 'windows' : process.platform === 'darwin' ? 'macos' : 'linux' }) },
    process: {
      run: async (argv: string[], options: { cwd?: string } = {}) => {
        const run = spawnSync(argv[0], argv.slice(1), { cwd: options.cwd, encoding: 'utf8' })
        return { exitCode: run.status ?? 1, stdout: run.stdout ?? '', stderr: run.stderr ?? '' }
      },
    },
    fs: {
      read: async (file: string) => { faults.read?.(file); return fs.readFileSync(file, 'utf8') },
      write: async (file: string, data: string, options?: { ifVersion: number }) => {
        faults.write?.(file)
        writes.push(path.basename(file))
        fs.mkdirSync(path.dirname(file), { recursive: true })
        if (options?.ifVersion !== 0) return void fs.writeFileSync(file, data)
        try { fs.writeFileSync(file, data, { flag: 'wx' }) } catch (err: any) {
          if (err.code === 'EEXIST' || err.code === 'EPERM' || err.code === 'EACCES') return { isSet: false, version: 1 }
          throw err
        }
        return { isSet: true, version: 1 }
      },
      remove: async (file: string) => fs.unlinkSync(file),
      rename: async (from: string, to: string) => { faults.rename?.(from, to); fs.renameSync(from, to) },
      copy: async (from: string, to: string) => fs.copyFileSync(from, to),
      exists: async (file: string) => fs.existsSync(file),
      stat: async (file: string) => { const at = fs.statSync(file); return { kind: 'file', size: at.size, mtimeMs: at.mtimeMs, isLink: false } },
      list: async (dir: string) => fs.readdirSync(dir).map(name => {
        const at = fs.statSync(path.join(dir, name))
        return { name, kind: at.isDirectory() ? 'dir' : 'file', size: at.size, mtimeMs: at.mtimeMs, isLink: false }
      }),
    },
  }
}
