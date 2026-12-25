// The agent policy: pure decisions from a tool call and the policy file. No I/O here, so the
// tests can check every rule. The hooks in register.ts read the files and call decide().

export type Policy = {
  version: number
  mode: 'read-only' | 'work'
  draftFolders: string[]
  neverWrite: string[]
  // allowTools: full names of MCP tools that may send. A project file without the key counts as empty.
  send: { commands: string[]; toolWords: string[]; alwaysWords?: string[]; allowTools?: string[] }
  records?: { folders: string[]; extensions: string[] }
  tools?: { readOnly: string[]; allow?: string[] }
  draftWords: string[]
  delete: { commands: string[]; toolWords: string[]; approvers: string[]; approvalFile: string }
  readOnlyCommands: string[]
  readOnlyExact: string[]
  blockedArgs: string[]
  readWords: string[]
  log: string
  undoFolder: string
}

export type Approval = { person: string; target: string; until: string }

export type Call = { tool: string; input: Record<string, unknown> }

export type Decision =
  | { action: 'allow'; why: string }
  | { action: 'deny'; why: string; kind: 'read-only' | 'send' | 'delete' | 'protected' }
  | { action: 'allow-write'; why: string; target: string; kind: 'draft' | 'write' | 'shell' | 'tool'; backup: boolean }

export const WRITE_TOOLS = ['Write', 'Edit', 'MultiEdit', 'NotebookEdit']
export const SHELL_TOOLS = ['Bash', 'PowerShell', 'Monitor']

// Normalises a path to forward slashes, lower case and no dot segments, against root.
export function norm(root: string, p: string): string {
  const slashed = p.replace(/\\/g, '/')
  const abs = /^([a-zA-Z]:)?\//.test(slashed) ? slashed : root.replace(/\\/g, '/').replace(/\/+$/, '') + '/' + slashed
  const out: string[] = []
  for (const part of abs.split('/')) {
    if (part === '..') out.pop()
    else if (part !== '.' && part !== '') out.push(part)
  }
  const head = abs.startsWith('/') && !/^[a-zA-Z]:/.test(out[0] ?? '') ? '/' : ''
  return (head + out.join('/')).toLowerCase()
}

const inside = (target: string, folder: string) => target === folder || target.startsWith(folder + '/')

// Splits a tool name such as mcp__slack__send_message_draft into lower-case words.
export function words(name: string): string[] {
  const tail = name.startsWith('mcp__') ? name.split('__').slice(2).join('_') : name
  return tail
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(Boolean)
}

// A value from a policy file that should be a list: anything else counts as empty.
const list = (v: unknown): string[] => (Array.isArray(v) ? v : [])

const has = (names: string[], ws: string[]) => ws.some(w => names.includes(w))

const lower = (s: string) => s.toLowerCase()

// True when the command line (any case) contains `c` as whole words, so "rm" does not match "confirm".
export function mentions(line: string, c: string): boolean {
  const esc = c.trim().toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp('(^|[\\s;&|(])' + esc + '(?=$|[\\s;&|)])').test(line.toLowerCase())
}

// The shell scanner: one closed grammar, read once from left to right. Anything else is refused.
// Bash and Monitor drop the backslash of \c; PowerShell keeps it.
// glob: a word holds an unquoted * or ?, which the shell turns into file names after this check.
// shim: a PowerShell word that a batch-file shim would get unquoted, so cmd.exe would read its
// & | < > ^ ( ) as its own (a ) ends the block in which a shim forwards %*, and what follows runs),
// or a line that cmd.exe would rewrite (expands). (A double quote inside a
// quoted word is refused by the scanner already.)
export type Seg = string[] & { glob?: boolean; shim?: boolean }
const PLAIN = /[A-Za-z0-9_.\/:@%+,~^*?=-]/
const REDIRECTS = { bash: ['2>&1', '2>/dev/null'], powershell: ['2>&1'] }

// Through a batch file, cmd.exe also replaces %NAME% inside quoted words, the two % in different
// words too, and a shim with delayed expansion replaces !name:old=new!. Either can write any text.
const expands = (line: string) => [/%[^%]*%/, /![^!]*:[^!]*!/].some(r => r.test(line))

function scan(cmd: string, tool: string): { segs: Seg[]; pipe: boolean } | null {
  const c = cmd.trim()
  const ps = tool === 'PowerShell'
  if (!c || c.length > 4000 || /[\x00-\x1f\u2018-\u201f]/.test(c)) return null
  // --% stops PowerShell from reading quotes and joiners the way this scanner does.
  if (ps && c.includes('--%')) return null
  const segs: Seg[] = [[]]
  let pipe = false
  let word: string | null = null
  let i = 0
  const end = () => {
    if (word === null) return
    const seg = segs[segs.length - 1]
    if (ps && /[&|<>^()]/.test(word) && !word.includes(' ')) seg.shim = true
    seg.push(word); word = null
  }
  while (i < c.length) {
    const ch = c[i]
    if (ch === ' ') { end(); i += 1; continue }
    if (word === null) {
      const m = REDIRECTS[ps ? 'powershell' : 'bash'].find(r => c.startsWith(r, i) && (i + r.length === c.length || ' ;|&'.includes(c[i + r.length])))
      if (m) { if (!segs[segs.length - 1].length) return null; i += m.length; continue }
      if (ps && ch === '@') return null
    }
    const j = c.startsWith('&&', i) || c.startsWith('||', i) ? 2 : ch === ';' || ch === '|' ? 1 : 0
    if (j) {
      end()
      if (!segs[segs.length - 1].length) return null
      if (ch === '|' && j === 1) pipe = true
      segs.push([]); i += j; continue
    }
    if (ch === "'" || ch === '"') {
      const close = c.indexOf(ch, i + 1)
      if (close < 0) return null
      const inner = c.slice(i + 1, close)
      if (ch === '"' && /[$`\\!]/.test(inner)) return null
      if (ps) {
        // PowerShell splits 'x'y into two arguments.
        if (word !== null || (close + 1 < c.length && !' ;|&'.includes(c[close + 1]))) return null
        // Windows PowerShell 5.1 does not escape these for a program, so one argument can become two.
        if (inner.includes('"') || (inner.endsWith('\\') && /\s/.test(inner))) return null
      }
      word = (word ?? '') + inner; i = close + 1; continue
    }
    if (ch === '\\') {
      if (!/[A-Za-z0-9_.*-]/.test(c[i + 1] ?? '')) return null
      if (!ps) { word = (word ?? '') + c[i + 1]; i += 2; continue }
    } else if (!PLAIN.test(ch)) return null
    if (ch === '*' || ch === '?') segs[segs.length - 1].glob = true
    word = (word ?? '') + ch; i += 1
  }
  end()
  if (ps && expands(c)) for (const s of segs) s.shim = true
  return segs[segs.length - 1].length ? { segs, pipe } : null
}

export const parse = (cmd: string, tool = 'Bash'): Seg[] | null => scan(cmd, tool)?.segs ?? null

// git accepts a shortened long flag, so a prefix of a blocked flag counts as that flag.
function blocked(tok: string, p: Policy): boolean {
  const name = lower(tok).split('=')[0]
  if (p.blockedArgs.includes(name)) return true
  return name.startsWith('--') && name.length >= 5 && name !== '--text' && p.blockedArgs.some(f => f.startsWith(name))
}

// True when the words of the segment begin with the words of the command.
const starts = (s: Seg, command: string) => command.trim().split(' ').every((w, i) => lower(s[i] ?? '') === w)

// Commands of the shipped list that take an unquoted * or ?: none of them has a flag, as far as we
// know, that a file name could supply to write or run something. Every other command, also one a
// project adds, takes none: a file named --pre=x or --output=x would become a flag, and for test a
// file name is evaluated.
const GLOB_SAFE = [
  'cd', 'set-location', 'pushd', 'popd', 'ls', 'dir', 'cat', 'type', 'pwd', 'echo', 'head', 'tail', 'wc', 'cut',
  'diff', 'stat', 'du', 'df', 'basename', 'dirname', 'realpath', 'whoami', 'true', 'false', 'grep', 'findstr',
  'which', 'where', 'get-childitem', 'get-item', 'get-content', 'get-location', 'get-date',
  'get-filehash', 'resolve-path', 'split-path', 'join-path', 'select-string', 'test-path', 'measure-object',
  'select-object', 'where-object', 'sort-object', 'format-list', 'format-table',
]

function readOnlySeg(s: Seg, p: Policy): boolean {
  const head = lower(s[0])
  // Get-Command imports, and so runs, a module file named by an argument (drafts/x.psm1\name).
  // Refused here too, so a project's own command list cannot bring it back.
  if (head === 'get-command') return false
  // A cmdlet of the list is never a batch file, so no shim can read its words.
  const cmdlet = head.includes('-') && GLOB_SAFE.includes(head)
  if ((s.shim && !cmdlet) || (s.glob && !GLOB_SAFE.includes(head))) return false
  // Windows PowerShell 5.1 drops a comma before a word and splits at one after it: ",--output" and
  // "--output," both reach the program as the flag, so each piece is checked. A batch-file shim that
  // forwards %1 %2 also splits a word at ; and =.
  const pieces = s.flatMap(t => t.split(/[,;=]/))
  if (pieces.some(t => blocked(t, p))) return false
  // git before 2.46 lets --no-get cancel --get, and then a name and a value write the setting. So
  // --get takes one name and nothing else (a comma makes two words of it in PowerShell).
  if (head === 'git' && lower(s[1] ?? '') === 'config' && lower(s[2] ?? '') === '--get' && (s.length !== 4 || /^-|,/.test(s[3]))) return false
  // rg -z runs a program, like --search-zip.
  if (head === 'rg' && pieces.some(t => /^-(?!-).*z/.test(t))) return false
  // bash runs a command held in an array index: test -v 'a[$(...)]'.
  if (head === 'test' && s.some(t => t.includes('['))) return false
  return p.readOnlyExact.some(c => starts(s, c) && c.trim().split(' ').length === s.length) || p.readOnlyCommands.some(c => starts(s, c))
}

export function readOnlyLine(cmd: string, p: Policy, tool = 'Bash'): boolean {
  const segs = parse(cmd, tool)
  return !!segs && segs.every(s => readOnlySeg(s, p))
}

// Under a root that is no drive or network path (macOS, Linux) a backslash is part of a file name,
// but norm() reads it as a separator, so such a path cannot be judged.
const oddBackslash = (root: string, path: string) => path.includes('\\') && !/^([a-zA-Z]:|\\\\|\/\/)/.test(root)

// A path the policy can follow: no home folder, no drive-relative or provider form, and no glob
// that can match ".." (bash lets .? and .* match it).
const checkable = (path: string) =>
  !path.startsWith('~') &&
  (!path.includes(':') || /^[A-Za-z]:[\\/][^:]*$/.test(path)) &&
  !path.split(/[\\/]/).some(part => part.startsWith('.') && /[*?]/.test(part))

// Why an approval cannot cover this delete, or null. The whole line must fit the scanner;
// every part is a plain delete of approved targets or a reading command.
export function deleteRefusal(policy: Policy, cmd: string, approvals: Approval[], root: string, cwd: string, nowIso: string, tool = 'Bash'): string | null {
  const people = policy.delete.approvers.map(lower)
  if (!people.length) return 'no approver is named in the policy'
  const line = scan(cmd, tool)
  const unfit = 'the line holds more than plain deletes, so an approval cannot cover it'
  if (!line) return unfit
  if (line.pipe) return 'run the delete without a pipe'
  if (tool === 'PowerShell' && expands(cmd)) return unfit
  // To PowerShell a quoted word that starts with - is a path, not a flag.
  if (tool === 'PowerShell' && /\s['"]-/.test(cmd)) return 'write a flag without quotes'
  for (const s of line.segs) {
    const c = policy.delete.commands.map(x => x.trim()).find(x => starts(s, x))
    if (!c) {
      if (/^(cd|pushd|popd|set-location)$/i.test(s[0])) return 'run the delete without a folder change'
      if (!readOnlySeg(s, policy)) return unfit
      continue
    }
    if (c.includes(' ')) return 'a person runs this git command'
    const rest = s.slice(1)
    if (rest.includes('--')) return 'run the delete without --'
    // After the first target, a word such as -d/../src can be a path to rm, not a flag.
    const first = rest.findIndex(t => !t.startsWith('-'))
    if (tool !== 'PowerShell' && first >= 0 && rest.slice(first).some(t => t.startsWith('-'))) return 'write every flag before the first target'
    // rmdir -p also removes the parent folders, which no approval names.
    if (c === 'rmdir' && rest.some(t => /^(-[pv]*p[pv]*$|--p)/.test(t))) return 'name each folder, without the parents flag'
    if (rest.some(t => t.startsWith('-') && t.includes(':'))) return 'write a flag and its value as two words'
    if (rest.some(t => t.includes(','))) return 'name one target per word, without a comma'
    const targets = rest.filter(t => !t.startsWith('-'))
    if (!targets.length) return 'the delete names no target the policy can check'
    for (const t of targets) {
      if (!checkable(t) || t.includes('%') || (tool !== 'PowerShell' && oddBackslash(root, t))) return 'the policy cannot check the target ' + t
      const nt = norm(cwd, t)
      if (!approvals.some(a => people.includes(lower(a.person)) && a.until > nowIso && inside(nt, norm(root, a.target)))) return 'no unexpired approval from a named person covers ' + t
    }
  }
  return null
}

// Windows drops trailing dots and spaces of a name, reads name:stream as name, and keeps a short
// name ground~1, or after a few clashes a hashed one such as gr1a2b~1, for .groundwork.
function canonPart(part: string): string {
  const base = part.split(':')[0].replace(/(?<![. ])[. ]+$/, '')
  return /^(ground|gr[0-9a-f]{4})~\d+$/.test(base) ? '.groundwork' : base
}

const canon = (path: string) => path.split('/').map((part, i) => (i === 0 && /^[a-z]:$/.test(part) ? part : canonPart(part))).join('/')

function isProtected(target: string, policy: Policy, root: string): boolean {
  const t = canon(target)
  if (t.split('/').includes('.groundwork')) return true
  return policy.neverWrite.some(f => inside(t, canon(norm(root, f))) || (!/[\\/]/.test(f) && t.split('/').includes(lower(f))))
}

// A note of the record: a file with a listed extension under a record folder, never in receipts.
function isRecord(target: string, policy: Policy, root: string): boolean {
  const rec = policy.records
  if (!rec || !list(rec.extensions).some(x => target.endsWith(x))) return false
  return list(rec.folders).some(f => {
    const base = norm(root, f)
    if (!target.startsWith(base + '/')) return false
    const rest = target.slice(base.length + 1)
    return !rest.includes(':') && !rest.split('/').slice(0, -1).map(canonPart).slice(2).includes('receipts')
  })
}

// A .git part or a file named HEAD: with these a repository can be laid out, and git runs the
// programs its config names (core.fsmonitor). git~1 is the short name Windows keeps for .git.
function isGitPath(target: string): boolean {
  const parts = canon(target).split('/')
  return parts.some(p => p === '.git' || /^git~\d+$/.test(p)) || parts[parts.length - 1] === 'head'
}

// Windows also keeps short names with a hash, such as GR1A2B~1 for .groundwork or AGENT-~1.JSO
// for agent-policy.json, which no list can name: a policy file reached through one is refused.
function isShortPolicyPath(target: string): boolean {
  const parts = canon(target).split('/')
  const last = parts[parts.length - 1]
  return parts.some(p => /~\d/.test(p)) && (last === 'agent-policy.json' || last === 'approvals.json' || /~\d+\.jso$/.test(last))
}

// Claude Code obeys skills, hooks and settings in a .claude folder, also a nested one, and a skill
// can run commands. claude~1 is the short name. The project's own worktrees live under
// .claude/worktrees and stay open.
function isClaudePath(target: string): boolean {
  const parts = canon(target).split('/')
  return parts.some((p, i) => (p === '.claude' || /^claude~\d+$/.test(p)) && parts[i + 1] !== 'worktrees')
}

const LOOP_COMMANDS = ['new', 'status', 'advance', 'resume', 'gate', 'close']

export function decide(policy: Policy, call: Call, ctx: { root: string; cwd?: string; approvals: Approval[]; nowIso: string; isOwnScript?: (path: string) => boolean }): Decision {
  const { tool, input } = call
  const readOnly = policy.mode !== 'work'
  const cwd = ctx.cwd ?? ctx.root

  if (WRITE_TOOLS.includes(tool)) {
    const raw = String((tool === 'NotebookEdit' ? input.notebook_path : input.file_path ?? input.path) ?? '')
    if (!raw) return { action: 'deny', kind: 'read-only', why: tool + ' names no file' }
    const target = norm(cwd, raw)
    if (isProtected(target, policy, ctx.root) || isShortPolicyPath(target)) {
      return { action: 'deny', kind: 'protected', why: raw + ' is part of the policy itself, or can be under a short name; only a person changes it' }
    }
    // The host trims spaces, opens ~ as the home folder and D:x from the folder of drive D, so the
    // path compared here would not be the path written.
    if (raw !== raw.trim() || raw.startsWith('~') || /^[A-Za-z]:(?![\\/])/.test(raw) || oddBackslash(ctx.root, raw)) {
      return { action: 'deny', kind: 'read-only', why: 'the policy cannot follow the path ' + raw + '. Write the full path or one from the project folder: no leading ~, no drive without a slash, no space at either end, and no backslash on macOS or Linux' }
    }
    if (readOnly && isGitPath(target)) {
      return { action: 'deny', kind: 'read-only', why: 'read-only by default: no write into .git or to a file named HEAD, because git runs what a repository names' }
    }
    if (readOnly && isClaudePath(target)) {
      return { action: 'deny', kind: 'read-only', why: 'read-only by default: no write into a .claude folder, because Claude Code obeys the skills, hooks and settings in it' }
    }
    // A short name with a hash can also stand for .git or .claude.
    const base = norm(ctx.root, '.')
    if (readOnly && inside(target, base) && /~\d/.test(target.slice(base.length))) {
      return { action: 'deny', kind: 'read-only', why: 'read-only by default: no write through a name that holds ~ and a digit, because Windows can read it as another folder' }
    }
    if (policy.draftFolders.some(f => inside(target, norm(ctx.root, f)))) {
      return { action: 'allow-write', kind: 'draft', target: raw, backup: true, why: 'a draft' }
    }
    if (isRecord(target, policy, ctx.root)) {
      return { action: 'allow-write', kind: 'draft', target: raw, backup: true, why: 'a record note' }
    }
    if (readOnly) {
      return { action: 'deny', kind: 'read-only', why: 'read-only by default. Write a draft into ' + policy.draftFolders.join(' or ') + ', or ask the person to set the mode to work' }
    }
    return { action: 'allow-write', kind: 'write', target: raw, backup: true, why: 'work mode' }
  }

  if (SHELL_TOOLS.includes(tool) && input.command) {
    const cmd = String(input.command)
    const l = lower(cmd)
    // Groundwork's own loop command, with a root folder inside the project.
    const own = (s: Seg) => {
      const py = lower(s[0])
      const at = py === 'python' || py === 'python3' ? 1 : py === 'py' && s[1] === '-3' ? 2 : 0
      // A * or ? can expand to a second --root; a batch-file shim would run part of a word.
      if (!at || s.glob || s.shim) return false
      const [script, flag, dir, verb] = s.slice(at, at + 4)
      if (!script || flag !== '--root' || !dir || !LOOP_COMMANDS.includes(verb)) return false
      if (s.filter(t => t.startsWith('--root')).length !== 1 || !ctx.isOwnScript?.(script) || !checkable(dir) || oddBackslash(ctx.root, dir)) return false
      // PowerShell would pass another folder than the one written here.
      if (tool === 'PowerShell' && /^,|,$/.test(dir)) return false
      const folder = norm(cwd, dir)
      return inside(folder, norm(ctx.root, '.')) && !isProtected(folder, policy, ctx.root)
    }
    const one = parse(cmd, tool)
    if (one?.length === 1 && own(one[0])) return { action: 'allow', why: "Groundwork's own loop command" }
    if (readOnlyLine(cmd, policy, tool)) return { action: 'allow', why: 'a read-only command' }
    // Quotes, backslashes and a continued line can split the name, so the text without them is tested too.
    if ([l, l.replace(/\\\n|['"\\`]/g, '')].some(t => t.includes('.groundwork') || /(^|[^a-z0-9_])ground~\d/.test(t))) {
      return { action: 'deny', kind: 'protected', why: 'this command names .groundwork, which only a person changes' }
    }
    if (policy.send.commands.some(c => mentions(l, c))) {
      return { action: 'deny', kind: 'send', why: 'sends are blocked. Write the message or change as a draft; a person sends it' }
    }
    if (policy.delete.commands.some(c => mentions(l, c))) {
      const why = deleteRefusal(policy, cmd, ctx.approvals, ctx.root, cwd, ctx.nowIso, tool)
      if (why) return { action: 'deny', kind: 'delete', why: 'a delete needs a named person. ' + why }
      return { action: 'allow-write', kind: 'shell', target: cmd, backup: false, why: 'an approved delete' }
    }
    if (readOnly) return { action: 'deny', kind: 'read-only', why: 'read-only by default: only plain reading commands run, with no variable, redirect or script' }
    return { action: 'allow-write', kind: 'shell', target: cmd, backup: false, why: 'work mode' }
  }

  if (tool.startsWith('mcp__')) {
    const ws = words(tool)
    // 'send_message_draft' makes a draft. Every other name with a send word and a draft word sends:
    // send_draft, send_the_draft, draft_then_send. "and" or "then" also joins a send to a draft.
    const sends = list(policy.send.alwaysWords)
    const always = ws.some((w, i) =>
      ((sends.includes(w) || list(policy.send.toolWords).includes(w)) && [ws[i - 1], ws[i + 1]].some(n => n === 'and' || n === 'then'))
      || (sends.includes(w) && ws.some((d, j) => policy.draftWords.includes(d) && !(j === i + 2 && ws[i + 1] === 'message'))))
    if (has(ws, policy.draftWords) && !always && !has(ws, policy.delete.toolWords)) return { action: 'allow-write', kind: 'tool', target: tool, backup: false, why: 'a draft tool' }
    // A person named this exact tool in send.allowTools: it skips the send-word check only.
    const listed = list(policy.send.allowTools).includes(tool)
    if (!listed && has(ws, policy.send.toolWords)) return { action: 'deny', kind: 'send', why: tool + ' sends; sends are blocked. Make a draft instead' }
    if (has(ws, policy.delete.toolWords)) {
      const people = policy.delete.approvers.map(lower)
      if (!ctx.approvals.some(a => people.includes(lower(a.person)) && a.until > ctx.nowIso && a.target === tool)) {
        return { action: 'deny', kind: 'delete', why: 'a delete needs a named person. no unexpired approval from a named person names ' + tool }
      }
      return { action: 'allow-write', kind: 'tool', target: tool, backup: false, why: 'an approved delete' }
    }
    if (listed) return { action: 'allow-write', kind: 'tool', target: tool, backup: false, why: 'listed in send.allowTools' }
    if (has(ws, policy.readWords)) return { action: 'allow', why: 'a read tool' }
    if (readOnly) return { action: 'deny', kind: 'read-only', why: tool + ' may change something; read-only by default' }
    return { action: 'allow-write', kind: 'tool', target: tool, backup: false, why: 'work mode' }
  }

  if (list(policy.tools?.readOnly).includes(tool) || list(policy.tools?.allow).includes(tool)) return { action: 'allow', why: 'a tool that only reads or talks to you' }
  if (readOnly) return { action: 'deny', kind: 'read-only', why: tool + ' is not on the read-only tool list. Add it to tools.allow in .groundwork/agent-policy.json if you want it' }
  return { action: 'allow-write', kind: 'tool', target: tool, backup: false, why: 'work mode' }
}

// The folders to look in for the project's .groundwork folder: the working directory first, then
// each parent, like git looks for .git. A cd inside the project must not leave the project's mode.
export function parents(cwd: string): string[] {
  const parts = cwd.replace(/\\/g, '/').replace(/\/+$/, '').split('/')
  const out: string[] = []
  for (let i = parts.length; i > 0; i--) {
    const dir = parts.slice(0, i).join('/')
    if (dir && !/^[a-zA-Z]:$/.test(dir)) out.push(dir)
  }
  return out
}

export function receiptId(nowIso: string, n: number): string {
  return 'gw-' + nowIso.replace(/[-:]/g, '').replace(/\.\d+Z?$/, '').replace('T', '') + '-' + n
}

// kept: an old copy was saved, the file did not exist yet, or saving the copy failed.
export function undoNote(d: Extract<Decision, { action: 'allow-write' }>, receipt: string, undoFolder: string, kept: 'copy' | 'new' | 'failed'): string {
  if (d.kind === 'shell') return 'A command ran. There is no automatic undo: read the log line, then use git status and git diff to see what changed.'
  if (d.kind === 'tool') return 'A tool changed something outside the project. Undo it in that tool; the log line has the call.'
  if (kept === 'copy') return 'To undo, copy ' + undoFolder + '/' + receipt + '.bak over ' + d.target + '.'
  if (kept === 'new') return 'To undo, delete the new file ' + d.target + '.'
  return 'No copy of ' + d.target + ' was kept, so there is no automatic undo. Use git diff to see what changed.'
}
