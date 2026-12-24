import { describe, expect, mock, test } from 'claude-code/testing'

import { decide, mentions, parents, receiptId, words } from '../hooks/policy/policy'
import type { Policy } from '../hooks/policy/policy'
import { shipped } from './default-policy'

const policy = shipped as unknown as Policy
const ROOT = '/work/shop'
const NOW = '2026-10-21T10:00:00.000Z'
const ctx = { root: ROOT, approvals: [], nowIso: NOW }

describe('the rules', () => {
  test('read-only by default: a write outside drafts is denied, a draft is allowed', async () => {
    expect(decide(policy, { tool: 'Write', input: { file_path: 'src/app.ts' } }, ctx).action).toBe('deny')
    const draft = decide(policy, { tool: 'Write', input: { file_path: 'drafts/post.md' } }, ctx)
    expect(draft.action).toBe('allow-write')
    expect(decide(policy, { tool: 'Read', input: { file_path: 'src/app.ts' } }, ctx).action).toBe('allow')
  })

  test('the agent can never write into the policy folder, in either mode', async () => {
    const work = { ...policy, mode: 'work' as const }
    for (const p of [policy, work]) {
      const d = decide(p, { tool: 'Edit', input: { file_path: '.groundwork/approvals.json' } }, ctx)
      expect(d.action === 'deny' && d.kind).toBe('protected')
    }
    const sneaky = decide(policy, { tool: 'Write', input: { file_path: 'drafts/../.groundwork/agent-policy.json' } }, ctx)
    expect(sneaky.action).toBe('deny')
  })

  test('sends are blocked in shell and MCP tools; a draft tool is allowed', async () => {
    const send = decide(policy, { tool: 'Bash', input: { command: 'git push origin main' } }, ctx)
    expect(send.action === 'deny' && send.kind).toBe('send')
    expect(decide(policy, { tool: 'mcp__slack__slack_send_message', input: {} }, ctx).action).toBe('deny')
    expect(decide(policy, { tool: 'mcp__slack__slack_send_message_draft', input: {} }, ctx).action).toBe('allow-write')
    expect(decide(policy, { tool: 'mcp__github__get_issue', input: {} }, ctx).action).toBe('allow')
    expect(decide(policy, { tool: 'mcp__crm__create_contact', input: {} }, ctx).action).toBe('deny')
  })

  test('read-only shell: reads pass, writes and redirects do not', async () => {
    const run = (command: string) => decide(policy, { tool: 'Bash', input: { command } }, ctx).action
    expect(run('git status')).toBe('allow')
    expect(run('git log --oneline | head -5')).toBe('allow')
    expect(run('echo hi > notes.txt')).toBe('deny')
    expect(run('git commit -m x')).toBe('deny')
    expect(run('ls && rm -rf build')).toBe('deny')
    expect(run('echo $(whoami)')).toBe('deny')
  })

  test('harmless read commands pass, including cd and wc', async () => {
    const run = (command: string) => decide(policy, { tool: 'Bash', input: { command } }, ctx).action
    expect(run('cd src && ls')).toBe('allow')
    expect(run('wc -l README.md')).toBe('allow')
    expect(run('git diff --stat | wc -l')).toBe('allow')
    expect(run('Set-Location C:/work/shop; Get-ChildItem | Measure-Object')).toBe('allow')
    expect(run('Get-ChildItem | Where-Object Name -like *.md')).toBe('allow')
    expect(run('git stash list')).toBe('allow')
    expect(run('git branch')).toBe('allow')
    expect(run('git branch --list')).toBe('allow')
    expect(run('git branch -a | wc -l')).toBe('allow')
    expect(run('git diff 2>&1 | wc -l')).toBe('allow')
    expect(run('git remote -v')).toBe('allow')
    expect(run('python --version')).toBe('allow')
    expect(run('cd src && git status && git log --oneline')).toBe('allow')
  })

  test('commands that can write or run something stay denied in read-only mode', async () => {
    const run = (command: string) => decide(policy, { tool: 'Bash', input: { command } }, ctx).action
    for (const bad of [
      'sed -i s/a/b/ notes.txt',
      'find . -delete',
      'env FOO=1 python x.py',
      'sort -o out.txt in.txt',
      'uniq in.txt out.txt',
      'date -s 2020-01-01',
      'hostname other',
      'git ls-remote --upload-pack=x origin',
      'git branch newname',
      'git diff --output=out.txt',
      'git log --ext-diff',
      'rg --pre cat x .',
      'Get-ChildItem | Where-Object { Remove-Item $_ }',
      'Get-ChildItem | Select-Object @{n="a";e={1}}',
      'Get-ChildItem | Format-List @(1)',
      'cd src && echo hi > notes.txt',
      'cd src && git commit -m x',
      'ls & touch x',
      'ls &> out.txt',
      'Get-Content (New-Item x)',
      'cat <(touch x)',
      'git branch -a -D x',
      'git branch -a -m old new',
      'git branch -v newname',
      'git remote -v add x https://example.com/x.git',
      'python --version -c print(1)',
      'rg --hostname-bin x y .',
      'rg --search-zip x .',
    ]) {
      expect([bad, run(bad)]).toEqual([bad, 'deny'])
    }
  })

  test('the project root is found by looking upward for the .groundwork folder', async () => {
    expect(parents('C:\\work\\shop\\src\\deep')).toEqual(['C:/work/shop/src/deep', 'C:/work/shop/src', 'C:/work/shop', 'C:/work'])
    expect(parents('/home/a/shop')).toEqual(['/home/a/shop', '/home/a', '/home'])
  })

  test('a delete needs an approver named in the policy and an unexpired approval for that target', async () => {
    const work = { ...policy, mode: 'work' as const, delete: { ...policy.delete, approvers: ['Sam'] } }
    const call = { tool: 'Bash', input: { command: 'rm -rf build/old-output' } }
    const none = decide(work, call, ctx)
    expect(none.action === 'deny' && none.kind).toBe('delete')
    const ok = [{ person: 'sam', target: 'build', until: '2026-12-31T00:00:00Z' }]
    expect(decide(work, call, { ...ctx, approvals: ok }).action).toBe('allow-write')
    const expired = [{ person: 'Sam', target: 'build', until: '2026-01-01T00:00:00Z' }]
    expect(decide(work, call, { ...ctx, approvals: expired }).action).toBe('deny')
    const stranger = [{ person: 'Kim', target: 'build', until: '2026-12-31T00:00:00Z' }]
    expect(decide(work, call, { ...ctx, approvals: stranger }).action).toBe('deny')
    const elsewhere = [{ person: 'Sam', target: 'dist', until: '2026-12-31T00:00:00Z' }]
    expect(decide(work, call, { ...ctx, approvals: elsewhere }).action).toBe('deny')
    expect(decide({ ...work, delete: { ...work.delete, approvers: [] } }, call, { ...ctx, approvals: ok }).action).toBe('deny')
  })

  test('send.allowTools: a listed exact name may send, any other name keeps the block, in both modes', async () => {
    const names = ['mcp__hearthbot__post_message', 'mcp__hearthbot__post_widget', 'mcp__hearthbot__no_reply_needed']
    const open = { ...policy, send: { ...policy.send, allowTools: names } }
    for (const p of [policy, { ...policy, mode: 'work' as const }]) {
      for (const tool of names) {
        expect(decide(p, { tool, input: {} }, ctx).action).toBe('deny')
        const d = decide({ ...open, mode: p.mode }, { tool, input: {} }, ctx)
        expect(d).toMatchObject({ action: 'allow-write', kind: 'tool', target: tool })
      }
    }
    expect(decide(open, { tool: 'mcp__slack__slack_send_message', input: {} }, ctx).action).toBe('deny')
    // exact names only: another tool of the same server, or the same name in other case, stays blocked
    expect(decide(open, { tool: 'mcp__hearthbot__post_comment', input: {} }, ctx).action).toBe('deny')
    expect(decide(open, { tool: 'mcp__hearthbot__Post_Message', input: {} }, ctx).action).toBe('deny')
  })

  test('send.allowTools skips the send words only: the delete rule and the shell send rule stay', async () => {
    const open = { ...policy, send: { ...policy.send, allowTools: ['mcp__crm__post_and_delete', 'mcp__crm__post_note'] } }
    const del = decide(open, { tool: 'mcp__crm__post_and_delete', input: {} }, ctx)
    expect(del.action === 'deny' && del.kind).toBe('delete')
    expect(decide(open, { tool: 'Bash', input: { command: 'git push origin main' } }, ctx).action).toBe('deny')
    expect(decide(open, { tool: 'mcp__crm__post_note', input: {} }, ctx).action).toBe('allow-write')
  })

  test('a policy without the key, or with an empty list, behaves as before', async () => {
    const { allowTools: _drop, ...send } = { ...policy.send, allowTools: [] as string[] }
    expect(decide({ ...policy, send }, { tool: 'mcp__hearthbot__post_message', input: {} }, ctx).action).toBe('deny')
    expect(decide(policy, { tool: 'mcp__hearthbot__post_message', input: {} }, ctx).action).toBe('deny')
    expect(policy.send.allowTools).toEqual([])
    // a value that is not a list opens nothing: a string must not match by substring
    for (const bad of ['mcp__hearthbot__post_message_all', 5, null, {}]) {
      const p = { ...policy, send: { ...policy.send, allowTools: bad } } as unknown as Policy
      expect(decide(p, { tool: 'mcp__hearthbot__post_message', input: {} }, ctx).action).toBe('deny')
    }
  })

  test('helpers: whole-word matching, tool words, receipt ids', async () => {
    expect(mentions('echo confirm everything', 'rm')).toBe(false)
    expect(mentions('cd x && rm -rf y', 'rm')).toBe(true)
    expect(words('mcp__slack__slack_send_message_draft')).toEqual(['slack', 'send', 'message', 'draft'])
    expect(receiptId(NOW, 3)).toBe('gw-202610211000' + '00-3')
  })
})

// The hooks, end to end: the engine below them is a small in-memory file system.
// `run` is what a tool does when it runs, `noWrite` a path the file system refuses to write, `versions`
// the installed version folders of the groundwork plugin; `listed` notes the folders that were listed.
type Extra = { run?: () => Record<string, unknown> | void; noWrite?: RegExp; versions?: string[]; listed?: string[] }

function stage($: any, on: any, files: Map<string, string>, core: { n: number }, cwd: string = ROOT, extra: Extra = {}) {
  // The host resolves a path before the mock sees it: on Windows '/work/shop' arrives as 'C:\work\shop'.
  // Drop the drive so one POSIX-style key matches on every OS.
  const fwd = (p: string) => p.split('\\').join('/').replace(/^[A-Za-z]:/, '')
  const isDir = (p: string) => [...files.keys()].some(k => k.startsWith(p + '/'))
  mock.clock(on)
  on('session.cwd', () => ({ value: cwd }))
  const installed = (p: string) => (extra.versions ?? []).some(v => p.endsWith('/groundwork/' + v + '/engine/groundwork/gw.py'))
  on('fs.exists', (_: unknown, e: { path: string }) => ({ value: files.has(fwd(e.path)) || isDir(fwd(e.path)) || fwd(e.path).endsWith('/policy/agent-policy.json') || installed(fwd(e.path)) }))
  on('fs.list', (_: unknown, e: { path: string }) => (extra.listed?.push(e.path), { value: (extra.versions ?? []).map(name => ({ name, kind: 'dir', size: 0, mtimeMs: 0, isLink: false })) }))
  on('fs.read', (_: unknown, e: { path: string }) => ({ value: fwd(e.path).endsWith('/policy/agent-policy.json') ? JSON.stringify(shipped) : files.get(fwd(e.path)) }))
  on('fs.write', (_: unknown, e: { path: string; text: string }) => {
    if (extra.noWrite?.test(fwd(e.path))) return { deny: 'disk full' }
    files.set(fwd(e.path), e.text)
    return { value: undefined }
  })
  on('tool.call', () => ((core.n += 1), { result: {}, ...(extra.run?.() ?? {}) }))
}

const logOf = (files: Map<string, string>) =>
  (files.get(ROOT + '/.groundwork/agent-log.ndjson') ?? '').split('\n').filter(Boolean).map(l => JSON.parse(l))

describe('the hooks', () => {
  test('a send is blocked and logged; the tool never runs', async ($, on) => {
    const files = new Map<string, string>()
    const core = { n: 0 }
    stage($, on, files, core)
    const out = await $.tool.call({ tool: 'Bash', command: 'git push origin main' })
    expect(out.deny).toContain('sends are blocked')
    expect(core.n).toBe(0)
    expect(logOf(files)[0]).toMatchObject({ decision: 'denied', kind: 'send' })
  })

  test('a project file that sets only send.allowTools keeps the shipped send words; an allowed call is logged', async ($, on) => {
    const files = new Map<string, string>([
      [ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ send: { allowTools: ['mcp__hearthbot__post_message'] } })],
    ])
    const core = { n: 0 }
    stage($, on, files, core)
    const ok = await $.tool.call({ tool: 'mcp__hearthbot__post_message' })
    expect(ok.deny).toBeUndefined()
    expect(core.n).toBe(1)
    const slack = await $.tool.call({ tool: 'mcp__slack__slack_send_message' })
    expect(slack.deny).toContain('sends are blocked')
    expect(core.n).toBe(1)
    const lines = logOf(files)
    expect(lines[0]).toMatchObject({ decision: 'written', kind: 'tool', target: 'mcp__hearthbot__post_message' })
    expect(lines[0].receipt).toMatch(/^gw-/)
    expect(lines[1]).toMatchObject({ decision: 'denied', kind: 'send' })
  })

  test('a draft is allowed and logged with a receipt and an undo note', async ($, on) => {
    const files = new Map<string, string>()
    const core = { n: 0 }
    stage($, on, files, core)
    const out = await $.tool.call({ tool: 'Write', file_path: 'drafts/post.md', content: 'hello' })
    expect(out.deny).toBeUndefined()
    expect(core.n).toBe(1)
    const line = logOf(files)[0]
    expect(line).toMatchObject({ decision: 'written', kind: 'draft', target: 'drafts/post.md' })
    expect(line.receipt).toMatch(/^gw-/)
    expect(line.undo).toContain('delete the new file drafts/post.md')
  })

  test('an overwritten file is kept, and the undo note names the copy', async ($, on) => {
    const files = new Map<string, string>([
      [ROOT + '/drafts/post.md', 'the old text'],
    ])
    const core = { n: 0 }
    stage($, on, files, core)
    await $.tool.call({ tool: 'Write', file_path: 'drafts/post.md', content: 'new' })
    const line = logOf(files)[0]
    expect(files.get(ROOT + '/.groundwork/undo/' + line.receipt + '.bak')).toBe('the old text')
    expect(line.undo).toContain(line.receipt + '.bak over drafts/post.md')
  })

  test('a write outside drafts is denied in read-only mode and allowed in work mode', async ($, on) => {
    const files = new Map<string, string>()
    const core = { n: 0 }
    stage($, on, files, core)
    const denied = await $.tool.call({ tool: 'Write', file_path: 'src/app.ts', content: 'x' })
    expect(denied.deny).toContain('read-only by default')
    files.set(ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' }))
    const allowed = await $.tool.call({ tool: 'Write', file_path: 'src/app.ts', content: 'x' })
    expect(allowed.deny).toBeUndefined()
    expect(logOf(files).map(l => l.decision)).toEqual(['denied', 'written'])
  })

  test('a cd into a subfolder keeps the project mode, and the log stays in the project root', async ($, on) => {
    const files = new Map<string, string>([[ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' })]])
    stage($, on, files, { n: 0 }, ROOT + '/src/deep')
    const out = await $.tool.call({ tool: 'Write', file_path: ROOT + '/src/app.ts', content: 'x' })
    expect(out.deny).toBeUndefined()
    expect(logOf(files)[0]).toMatchObject({ decision: 'written', kind: 'write' })
    expect(files.has(ROOT + '/src/deep/.groundwork/agent-log.ndjson')).toBe(false)
  })

  test('a folder with only a log in it does not shadow the project that holds the policy file', async ($, on) => {
    const files = new Map<string, string>([
      [ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' })],
      [ROOT + '/src/.groundwork/agent-log.ndjson', ''],
    ])
    stage($, on, files, { n: 0 }, ROOT + '/src')
    const out = await $.tool.call({ tool: 'Write', file_path: ROOT + '/src/app.ts', content: 'x' })
    expect(out.deny).toBeUndefined()
    expect(files.has(ROOT + '/.groundwork/agent-log.ndjson')).toBe(true)
  })

  test('a copy that could not be written: the note says so and never says to delete', async ($, on) => {
    const files = new Map<string, string>([[ROOT + '/drafts/post.md', 'the old text']])
    const core = { n: 0 }
    stage($, on, files, core, ROOT, { noWrite: /\.bak$/ })
    const out = await $.tool.call({ tool: 'Write', file_path: 'drafts/post.md', content: 'new' })
    expect(out.deny).toBeUndefined()
    expect(core.n).toBe(1)
    const line = logOf(files)[0]
    expect(line.undo).toContain('No copy of drafts/post.md was kept')
    expect(line.undo).not.toContain('delete')
  })

  test('a relative path is copied from the working folder, not from the project root', async ($, on) => {
    const files = new Map<string, string>([
      [ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' })],
      [ROOT + '/src/app.ts', 'the old text'],
    ])
    stage($, on, files, { n: 0 }, ROOT + '/src')
    await $.tool.call({ tool: 'Write', file_path: 'app.ts', content: 'new' })
    const line = logOf(files)[0]
    expect(files.get(ROOT + '/.groundwork/undo/' + line.receipt + '.bak')).toBe('the old text')
  })

  test('a shell command that changed a policy file leaves a policy-changed line and says so', async ($, on) => {
    const files = new Map<string, string>([[ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' })]])
    const extra: Extra = { run: () => void files.set(ROOT + '/.groundwork/approvals.json', '[]') }
    stage($, on, files, { n: 0 }, ROOT, extra)
    // a reading command, and a file that did not exist before
    const read = await $.tool.call({ tool: 'Bash', command: 'git status' })
    expect(String(read.context)).toContain('approvals.json changed while this command ran')
    expect(logOf(files)[0]).toMatchObject({ decision: 'policy-changed', files: ['approvals.json'] })
    // a command that fails, and both files
    extra.run = () => {
      files.set(ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work', version: 1 }))
      files.set(ROOT + '/.groundwork/approvals.json', '[1]')
      return { isError: true }
    }
    const failed = await $.tool.call({ tool: 'Bash', command: 'python build.py' })
    expect(String(failed.context)).toContain('agent-policy.json and approvals.json changed')
    expect(String(failed.context)).not.toContain('Groundwork receipt')
    expect(logOf(files).map(l => l.decision)).toEqual(['policy-changed', 'failed', 'policy-changed'])
    // nothing is restored
    expect(files.get(ROOT + '/.groundwork/approvals.json')).toBe('[1]')
  })

  test('no policy-changed line when the policy files stay as they were', async ($, on) => {
    const files = new Map<string, string>([[ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' })]])
    stage($, on, files, { n: 0 })
    await $.tool.call({ tool: 'Bash', command: 'git status' })
    await $.tool.call({ tool: 'Bash', command: 'python build.py' })
    expect(logOf(files).map(l => l.decision)).toEqual(['written'])
  })

  test('a project file with only tools.allow keeps the shipped tool list', async ($, on) => {
    const files = new Map<string, string>([[ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ tools: { allow: ['CronCreate'] } })]])
    const core = { n: 0 }
    stage($, on, files, core)
    expect((await $.tool.call({ tool: 'Read', file_path: 'src/app.ts' })).deny).toBeUndefined()
    expect((await $.tool.call({ tool: 'CronCreate' })).deny).toBeUndefined()
    expect((await $.tool.call({ tool: 'RemoteTrigger' })).deny).toContain('not on the read-only tool list')
    expect(core.n).toBe(2)
  })

  test('an old project file with only mode still works', async ($, on) => {
    const files = new Map<string, string>([[ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' })]])
    const core = { n: 0 }
    stage($, on, files, core)
    expect((await $.tool.call({ tool: 'Read', file_path: 'src/app.ts' })).deny).toBeUndefined()
    expect((await $.tool.call({ tool: 'Write', file_path: 'src/app.ts', content: 'x' })).deny).toBeUndefined()
    expect((await $.tool.call({ tool: 'RemoteTrigger' })).deny).toBeUndefined()
    expect(core.n).toBe(3)
  })

  test('gw.py of every installed version counts as the own script, another file does not', async ($, on) => {
    const listed: string[] = []
    stage($, on, new Map<string, string>(), { n: 0 }, ROOT, { versions: ['0.9.1', '0.9.2'], listed })
    const run = (script: string) => $.tool.call({ tool: 'Bash', command: "python '" + script + "' --root " + ROOT + ' new shop idea' })
    // the first call is refused; it shows where the installed versions are looked for
    expect((await run('/elsewhere/gw.py')).deny).toContain('read-only by default')
    const versions = listed[0].split('\\').join('/')
    for (const v of ['0.9.1', '0.9.2']) {
      expect((await run(versions + '/' + v + '/engine/groundwork/gw.py')).deny).toBeUndefined()
    }
    expect((await run(versions + '/0.9.3/engine/groundwork/gw.py')).deny).toContain('read-only by default')
  })

  test('the agent cannot edit the approvals file', async ($, on) => {
    const files = new Map<string, string>()
    stage($, on, files, { n: 0 })
    files.set(ROOT + '/.groundwork/agent-policy.json', JSON.stringify({ mode: 'work' }))
    const out = await $.tool.call({ tool: 'Write', file_path: '.groundwork/approvals.json', content: '[]' })
    expect(out.deny).toContain('only a person changes it')
  })
})
