import { describe, expect, mock, test } from 'claude-code/testing'

import { buildReport } from '../hooks/doctor/checks'
import type { DoctorFacts } from '../types'

import { POLICY_RX, policyText } from './host'

const MIB = 1048576
const NOW = Date.parse('2026-12-09T10:00:00Z')
const LOG = '/work/shop/.groundwork/agent-log.ndjson'
const norm = (p: unknown) => String(p).replace(/\\/g, '/').replace(/^[A-Za-z]:(?=\/)/, '')
const line = (n: number) => JSON.stringify({ ts: '2026-12-01T00:00:00.000Z', tool: 'Write', decision: 'denied', n }) + '\n'
const filler = (bytes: number) => ('x'.repeat(bytes - 1) + '\n')

// A host with a small file system. Like the real one, a read or a write over 4 MiB rejects.
// `reads` counts the bytes read from the log; `writes` records every write path in order.
function world(files: Record<string, string>, over: { failLogWrite?: boolean; skewCopySize?: boolean } = {}) {
  const reads: Record<string, number> = {}
  const writes: string[] = []
  const setup = ($: unknown, on: any, mode = 'read-only') => {
    const clock = mock.clock(on, { now: NOW })
    on('session.cwd', () => ({ value: '/work/shop' }))
    on('fs.exists', (_: unknown, e: { path: string }) => ({ value: POLICY_RX.test(norm(e.path)) || norm(e.path) in files }))
    on('fs.stat', (_: unknown, e: { path: string }) => ({ value: { kind: 'file', size: (files[norm(e.path)] ?? '').length + (over.skewCopySize && norm(e.path) !== LOG ? 1 : 0), mtimeMs: 0, isLink: false } }) as never)
    on('fs.read', (_: unknown, e: { path: string }) => {
      const p = norm(e.path)
      if (POLICY_RX.test(p)) return { value: policyText({ mode }) }
      const text = files[p] ?? ''
      if (text.length > 4 * MIB) return { deny: 'file too large to read' } as never
      reads[p] = (reads[p] ?? 0) + text.length
      return { value: text }
    })
    on('fs.write', (_: unknown, e: { path: string; text: string }) => {
      const p = norm(e.path)
      if (over.failLogWrite && p === LOG) return { deny: 'disk full' } as never
      if (String(e.text).length > 4 * MIB) return { deny: 'content too large to write' } as never
      writes.push(p)
      files[p] = String(e.text)
      return { value: undefined }
    })
    return clock
  }
  const rotated = () => Object.keys(files).filter(p => /\/agent-log\..+\.ndjson$/.test(p) && p !== LOG)
  return { files, reads, writes, setup, rotated }
}

const deny = ($: any) => $.tool.call({ tool: 'Write', file_path: 'src/app.ts', content: 'x' } as never)

describe('agent log: append and rotation', () => {
  test('a log under 1 MiB gets one more line and keeps every old line', async ($, on) => {
    const w = world({ [LOG]: line(1) + line(2) })
    w.setup($, on)
    const out = await deny($)
    expect(String((out as { deny?: string }).deny)).toContain('Groundwork policy')
    expect(w.files[LOG].split('\n').filter(Boolean).length).toBe(3)
    expect(w.files[LOG].startsWith(line(1) + line(2))).toBe(true)
    expect(w.rotated()).toEqual([])
  })

  test('a log of 3 MiB rotates: one read for the copy, the new log holds one line', async ($, on) => {
    const old = line(1) + filler(3 * MIB - line(1).length)
    const w = world({ [LOG]: old })
    w.setup($, on)
    await deny($)
    expect(w.reads[LOG]).toBe(3 * MIB)
    expect(w.rotated().length).toBe(1)
    expect(w.rotated()[0]).toMatch(/\/agent-log\.20261209-100000\.ndjson$/)
    expect(w.files[w.rotated()[0]]).toBe(old)
    expect(w.files[LOG].split('\n').filter(Boolean).length).toBe(1)
  })

  test('a log of exactly 1 MiB rotates to a dated name and the new log holds one line', async ($, on) => {
    const w = world({ [LOG]: filler(MIB) })
    w.setup($, on)
    await deny($)
    expect(w.rotated().length).toBe(1)
    expect(w.files[LOG].split('\n').filter(Boolean).length).toBe(1)
  })

  test('a log of 1 MiB minus one byte does not rotate', async ($, on) => {
    const w = world({ [LOG]: filler(MIB - 1) })
    w.setup($, on)
    await deny($)
    expect(w.rotated()).toEqual([])
  })

  test('a rotated file is written once and never changed or removed', async ($, on) => {
    const old = filler(2 * MIB)
    const w = world({ [LOG]: old })
    w.setup($, on)
    await deny($)
    await deny($)
    await deny($)
    const name = w.rotated()[0]
    expect(w.writes.filter(p => p === name).length).toBe(1)
    expect(w.files[name]).toBe(old)
  })

  test('two rotations in the same second give two names, and both copies stay', async ($, on) => {
    const w = world({ [LOG]: filler(2 * MIB) })
    w.setup($, on)
    await deny($)
    w.files[LOG] = filler(3 * MIB)
    await deny($)
    const first = w.rotated().find(p => /100000\.ndjson$/.test(p))
    const second = w.rotated().find(p => /100000-2\.ndjson$/.test(p))
    expect(w.rotated().length).toBe(2)
    expect(w.files[first as string].length).toBe(2 * MIB)
    expect(w.files[second as string].length).toBe(3 * MIB)
  })

  test('F2: a copy that differs in size is not repeated on the next calls, and the log stays as it was', async ($, on) => {
    const w = world({ [LOG]: filler(2 * MIB) }, { skewCopySize: true })
    w.setup($, on)
    await deny($)
    await deny($)
    await deny($)
    expect(w.rotated().length).toBe(1)
    expect(w.files[LOG].length).toBe(2 * MIB)
  })

  test('row R1: a log of 4,194,225 bytes (the stalled one) rotates and writes again', async ($, on) => {
    const w = world({ [LOG]: filler(4194225) })
    w.setup($, on)
    const out = await deny($)
    expect(String((out as { deny?: string }).deny)).toContain('Groundwork policy')
    expect(w.rotated().length).toBe(1)
    expect(w.files[LOG].split('\n').filter(Boolean).length).toBe(1)
  })
})

// The held failure lives in the hooks module, so the test reads it where a user does: in the Setup Doctor.
async function doctorShowsFailure($: any, on: any, w: ReturnType<typeof world>, steps: () => Promise<unknown>, mode = 'read-only') {
  mock.store(on)
  const clock = w.setup($, on, mode)
  on('command.register', () => ({ value: {} }) as never)
  on('config.list', () => ({ value: [] }))
  on('env.get', () => ({ value: undefined }) as never)
  on('session.version', () => ({ value: { version: '2.1.303' } }) as never)
  on('ui.open', () => ({ value: { isPlaced: true } }) as never)
  on('ui.toast', () => ({ value: undefined }) as never)
  on('fs.list', () => ({ value: [] }) as never)
  on('process.run', () => ({ value: { exitCode: 1, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }) as never)
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('command.run', () => ({}) as never)
  on('tool.call', () => ({ result: { ok: true } }) as never)
  await $.session.start({ cwd: '/work/shop', surface: 'terminal', isInteractive: true })
  await steps()
  await $.command.run({ command: 'setup-doctor', presentation: { isFullscreen: false, columns: 160 } } as never)
  await clock.advance(10)
  const ui = await $.ui.mount({ plugin: 'groundwork-mods', surface: 'terminal', component: 'Pane', requestId: 'groundwork-doctor', props: { title: 'Setup', isFocused: false, bodyColumns: 100, placement: 'dock', scroll: {}, view: {} } } as never)
  const row = await ui.find({ type: 'Text', text: /Agent log: the last write failed: / })
  const text = row ? JSON.stringify(row) : ''
  await ui.unmount()
  return text
}

describe('agent log: a failed write', () => {
  test('a denied call stays denied and the Doctor shows the reason', async ($, on) => {
    const w = world({}, { failLogWrite: true })
    let out: unknown
    const shown = await doctorShowsFailure($, on, w, async () => { out = await deny($) })
    expect(String((out as { deny?: string }).deny)).toContain('Groundwork policy')
    expect(shown).toContain('disk full')
  })

  test('a write that is allowed still runs when its log line fails', async ($, on) => {
    const w = world({}, { failLogWrite: true })
    let out: unknown
    const shown = await doctorShowsFailure($, on, w, async () => {
      out = await $.tool.call({ tool: 'Write', file_path: 'src/app.ts', content: 'x' } as never)
    }, 'work')
    expect((out as { deny?: string }).deny).toBeUndefined()
    expect(shown).toContain('disk full')
  })

  test('a log over 4 MiB is never overwritten: the Doctor shows why', async ($, on) => {
    const big = filler(5 * MIB)
    const w = world({ [LOG]: big })
    const shown = await doctorShowsFailure($, on, w, async () => { await deny($) })
    expect(w.files[LOG]).toBe(big)
    expect(w.writes).toEqual([])
    expect(shown).toContain('too large')
  })

  test('a good write after a failed one clears the row', async ($, on) => {
    const over = { failLogWrite: true }
    const w = world({}, over)
    const shown = await doctorShowsFailure($, on, w, async () => {
      await deny($)
      over.failLogWrite = false
      await deny($)
    })
    expect(w.files[LOG]?.split('\n').filter(Boolean).length).toBe(1)
    expect(shown).toBe('')
  })
})

describe('policy off in a folder: no check, no log', () => {
  const passThrough = (on: any) => on('tool.call', () => ({ result: { ok: true } }) as never)

  test('a session in a listed folder writes freely and nothing lands in .groundwork', { options: { policyOffFolders: '/work/shop' } }, async ($, on) => {
    const w = world({})
    w.setup($, on)
    passThrough(on)
    const out = await deny($)
    expect((out as { deny?: string }).deny).toBeUndefined()
    expect(w.writes).toEqual([])
  })

  test('a folder below a listed one is off too, whatever the case, slashes or spaces', { options: { policyOffFolders: ' C:\\elsewhere ; \\WORK\\ ' } }, async ($, on) => {
    const w = world({})
    w.setup($, on)
    passThrough(on)
    const out = await deny($)
    expect((out as { deny?: string }).deny).toBeUndefined()
    expect(w.writes).toEqual([])
  })

  test('a folder whose name only starts the same stays checked', { options: { policyOffFolders: '/work/sho' } }, async ($, on) => {
    const w = world({})
    w.setup($, on)
    const out = await deny($)
    expect(String((out as { deny?: string }).deny)).toContain('Groundwork policy')
    expect(w.files[LOG]?.split('\n').filter(Boolean).length).toBe(1)
  })

  test('an empty setting checks every folder', { options: { policyOffFolders: '' } }, async ($, on) => {
    const w = world({})
    w.setup($, on)
    const out = await deny($)
    expect(String((out as { deny?: string }).deny)).toContain('Groundwork policy')
  })
})

describe('agent log: the Doctor row', () => {
  const base: DoctorFacts = {
    isWindows: true, version: '2.1.303', isFullscreen: true,
    git: { ok: true, name: 'Sam', email: 'sam@example.com' }, gh: { installed: true, authed: true },
    python: 'py -3', pythonVersion: '3.11.9', repo: { inside: true, root: 'C:/work/shop' },
    manifest: { found: true, valid: true, checks: 1, engineOk: true }, plugin: true, notif: 'terminal_bell',
    needsBell: true, statusLine: true, burnmon: { exists: true, ageSeconds: 2 },
  }

  test('a held failure gives one recommended row with the spec words and the time', async () => {
    const rows = buildReport({ ...base, agentLog: { at: '2026-12-09T10:00:00.000Z', reason: 'disk full' } }).filter(p => p.id === 'agentlog')
    expect(rows.length).toBe(1)
    expect(rows[0].title).toBe('Agent log: the last write failed: disk full')
    expect(rows[0].level).toBe('recommended')
    expect(rows[0].ok).toBe(false)
    expect(rows[0].note).toContain('2026-12-09T10:00:00.000Z')
  })

  test('with no failure there is no row, and a null fact gives none either', async () => {
    expect(buildReport(base).some(p => p.id === 'agentlog')).toBe(false)
    expect(buildReport({ ...base, agentLog: null }).some(p => p.id === 'agentlog')).toBe(false)
  })

  test('the tools opened to send are named in one optional row; none gives no row', async () => {
    const names = ['mcp__hearthbot__post_message', 'mcp__hearthbot__post_widget']
    const rows = buildReport({ ...base, sendAllowTools: names }).filter(p => p.id === 'sendallow')
    expect(rows.length).toBe(1)
    expect(rows[0].title).toBe('Tools allowed to send: ' + names.join(', '))
    expect(rows[0].level).toBe('optional')
    expect(rows[0].ok).toBe(true)
    expect(buildReport({ ...base, sendAllowTools: [] }).some(p => p.id === 'sendallow')).toBe(false)
    expect(buildReport(base).some(p => p.id === 'sendallow')).toBe(false)
  })
})
