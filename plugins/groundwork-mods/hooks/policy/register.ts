// The agent policy pack: the hooks. Reads the policy file (the project's own copy first, the
// plugin's default second), decides each tool call with policy.ts, and for every write keeps the
// old copy, writes one log line and hands the model a receipt id. The rules live in
// policy/README.md and policy/agent-policy.json; this file only enforces them.

import type { EngineInterface, Register } from 'claude-code'

import { ownScripts, resolvePath } from '../engine'
import { decide, parents, receiptId, SHELL_TOOLS, undoNote } from './policy'
import type { Approval, Decision, Policy } from './policy'

export const PROJECT_POLICY = '.groundwork/agent-policy.json'

async function readJson<T>($: EngineInterface, path: string, fallback: T): Promise<T> {
  try {
    if (!(await $.fs.exists(path))) return fallback
    return JSON.parse(String(await $.fs.read(path))) as T
  } catch {
    return fallback
  }
}

export async function loadPolicy($: EngineInterface, root: string): Promise<Policy> {
  const shipped = await readJson<Policy | null>($, $.plugin.root + '/policy/agent-policy.json', null)
  if (!shipped) throw new Error('the policy file is missing from the plugin')
  const own = await readJson<Partial<Policy>>($, root + '/' + PROJECT_POLICY, {})
  return { ...shipped, ...own, send: { ...shipped.send, ...(own.send ?? {}) }, delete: { ...shipped.delete, ...(own.delete ?? {}) }, tools: { ...shipped.tools, ...(own.tools ?? {}) } as Policy['tools'] }
}

let counter = 0

// The log is bounded by rotation: a log of 1 MiB or more is copied to a dated name before a new one
// starts. The host has no append and no rename, so a write reads the old log (under 1 MiB) and writes
// it back with the new line; a rotation reads it once, for the copy, and checks the copy by size.
// Nothing is ever deleted. The log is plain text, so its length in characters stands for its size.
const ROTATE_AT = 1048576

let held: { at: string; reason: string } | null = null

// The last failed log write, for the Setup Doctor; a later good write clears it.
export const agentLogFailure = () => held

async function rotatedName($: EngineInterface, path: string, nowIso: string): Promise<string> {
  const stamp = nowIso.replace(/[-:]/g, '').replace('T', '-').slice(0, 15)
  const base = path.slice(0, path.lastIndexOf('/') + 1) + 'agent-log.' + stamp
  let name = base + '.ndjson'
  for (let n = 2; await $.fs.exists(name); n += 1) name = base + '-' + n + '.ndjson'
  return name
}

// A rotation whose copy differed in size is not repeated for the same log: the log is kept as it was,
// so a retry would only add one more full copy per call.
let badRotation: { path: string; length: number } | null = null

async function appendLine($: EngineInterface, path: string, entry: Record<string, unknown>, nowIso: string) {
  let old = (await $.fs.exists(path)) ? String(await $.fs.read(path)) : ''
  if (old.length >= ROTATE_AT) {
    if (badRotation && badRotation.path === path && badRotation.length === old.length) throw new Error('the rotated copy of the log differed in size, not retried')
    const copy = await rotatedName($, path, nowIso)
    await $.fs.write(copy, old)
    if ((await $.fs.stat(copy)).size !== (await $.fs.stat(path)).size) {
      badRotation = { path, length: old.length }
      throw new Error('the rotated copy of the log differs in size')
    }
    old = ''
  }
  await $.fs.write(path, old + JSON.stringify(entry) + '\n')
}

// A failed write never changes the decision: it is kept for the Doctor and the policy goes on.
async function append($: EngineInterface, path: string, entry: Record<string, unknown>, nowIso: string) {
  try {
    await appendLine($, path, entry, nowIso)
    held = null
  } catch (err) {
    held = { at: nowIso, reason: String((err as Error)?.message ?? err).replace(/\s+/g, ' ').slice(0, 120) }
  }
}

// The project root is the nearest folder, from the working directory up, that holds a
// .groundwork/agent-policy.json: a folder with only a log in it must not shadow the project.
// With no policy file anywhere, the nearest .groundwork folder, else the working directory.
export async function projectRoot($: EngineInterface, cwd: string): Promise<string> {
  const dirs = parents(cwd)
  let found = ''
  for (const dir of dirs) {
    if (await $.fs.exists(dir + '/' + PROJECT_POLICY)) {
      found = dir
      break
    }
  }
  if (!found) {
    for (const dir of dirs) {
      if (await $.fs.exists(dir + '/.groundwork')) {
        found = dir
        break
      }
    }
  }
  return found || cwd.replace(/\\/g, '/')
}

// The folders where a person switched the pack off, from the plugin setting policyOffFolders:
// paths separated by semicolons. A session whose working directory is one of them, or below one,
// gets no check, no log and no undo copy. Matched on the text only, so nothing is read or written.
export function offFolders(setting: unknown): string[] {
  const raw = Array.isArray(setting) ? setting.map(String) : String(setting ?? '').split(';')
  return raw.map(p => p.trim().replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase()).filter(Boolean)
}

export function isOff(cwd: string, folders: string[]): boolean {
  const c = cwd.replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase()
  return folders.some(f => c === f || c.startsWith(f + '/'))
}

// Whether a script path in a command is Groundwork's own gw.py. Only a full path without '..'
// counts; upper and lower case are the same only for a path with a drive letter.
function ownCheck(scripts: string[]): (path: string) => boolean {
  const key = (p: string) => (/^[a-zA-Z]:/.test(p) ? resolvePath(p).toLowerCase() : resolvePath(p))
  const own = new Set(scripts.map(key))
  return p => {
    const slashed = p.replace(/\\/g, '/')
    return /^([a-zA-Z]:)?\//.test(slashed) && !slashed.split('/').includes('..') && own.has(key(slashed))
  }
}

// The text of each file, or null when it is missing or cannot be read.
async function texts($: EngineInterface, paths: string[]): Promise<(string | null)[]> {
  const out: (string | null)[] = []
  for (const path of paths) {
    try {
      out.push((await $.fs.exists(path)) ? String(await $.fs.read(path)) : null)
    } catch {
      out.push(null)
    }
  }
  return out
}

export const registerPolicy: Register = (on, options) => {
  const off = offFolders(options?.policyOffFolders)
  on('tool.call', async ($, e, next) => {
    const cwd = await $.session.cwd()
    if (off.length && isOff(cwd, off)) return next(e)
    const root = await projectRoot($, cwd)
    const policy = await loadPolicy($, root)
    const nowIso = new Date(await $.clock.now()).toISOString()
    const input = e as unknown as Record<string, unknown>
    const tool = String(input.tool ?? '')
    const approvals = await readJson<Approval[]>($, root + '/' + policy.delete.approvalFile, [])
    const command = SHELL_TOOLS.includes(tool) ? String(input.command ?? '') : ''
    // The installed versions are looked up only for a command that can name the loop script.
    const isOwnScript = command.includes('gw.py') ? ownCheck(await ownScripts($)) : undefined
    const d: Decision = decide(policy, { tool, input }, { root, cwd, approvals, nowIso, isOwnScript })
    const log = root + '/' + policy.log

    if (d.action === 'deny') {
      await append($, log, { ts: nowIso, tool, decision: 'denied', kind: d.kind, why: d.why }, nowIso)
      return { deny: 'Groundwork policy: ' + d.why + '.' }
    }

    // In work mode a shell command can change the two policy files; say so when it happened. Nothing
    // is restored: the person may have changed them.
    const watched = command && policy.mode === 'work' ? [PROJECT_POLICY, policy.delete.approvalFile] : []
    const paths = watched.map(f => root + '/' + f)
    const changedSentence = async (before: (string | null)[]) => {
      const after = await texts($, paths)
      const files = watched.filter((_, i) => before[i] !== after[i]).map(f => f.slice(f.lastIndexOf('/') + 1))
      if (!files.length) return ''
      await append($, log, { ts: nowIso, tool, decision: 'policy-changed', files }, nowIso)
      return 'Groundwork policy: ' + files.join(' and ') + ' changed while this command ran. Check it before you go on; nothing was restored.'
    }
    const before = await texts($, paths)

    if (d.action === 'allow') {
      const ran = await next(e)
      const changed = await changedSentence(before)
      if (!changed || ran.deny !== undefined) return ran
      return { ...ran, context: [...(ran.context ?? []), changed] }
    }

    // A write: keep the old copy first, run it, then log it with a receipt and an undo note.
    const receipt = receiptId(nowIso, (counter += 1))
    let kept: 'copy' | 'new' | 'failed' = 'new'
    if (d.backup) {
      const path = d.target.replace(/\\/g, '/')
      const full = /^([a-zA-Z]:)?\//.test(path) ? path : cwd + '/' + path
      try {
        if (await $.fs.exists(full)) {
          await $.fs.write(root + '/' + policy.undoFolder + '/' + receipt + '.bak', String(await $.fs.read(full)))
          kept = 'copy'
        }
      } catch {
        kept = 'failed'
      }
    }
    const ran = await next(e)
    const failed = ran.deny !== undefined || ran.isError === true
    const undo = undoNote(d, receipt, policy.undoFolder, kept)
    await append($, log, {
      ts: nowIso, tool, decision: failed ? 'failed' : 'written', kind: d.kind, target: d.target,
      receipt, undo,
    }, nowIso)
    const changed = await changedSentence(before)
    if (ran.deny !== undefined) return ran
    const notes = [...(failed ? [] : ['Groundwork receipt ' + receipt + '. ' + undo]), ...(changed ? [changed] : [])]
    return notes.length ? { ...ran, context: [...(ran.context ?? []), ...notes] } : ran
  }).catch(($, e, next) => (next.called ? next(e) : { deny: 'Groundwork policy: the policy check failed, so this call was stopped. Run the Setup Doctor.' }))
}
