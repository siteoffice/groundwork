# Agent policy

The rules an agent follows in a folder that uses Groundwork. They sit in one plain file,
`agent-policy.json`, so another tool can follow the same rules. In Claude Code the
`groundwork-mods` plugin enforces them with hooks. Other harnesses are not covered yet.

## The rules

1. **Read-only by default.** The agent reads, lists and searches, runs Groundwork's own loop
   command, and writes drafts and the notes of a flow. Other shell commands and file writes are
   refused until you open more: the mode, an approval to delete, `send.allowTools` or
   `tools.allow`. This is a check on text and names, not a sandbox; the limits are listed under
   [What this is not](#what-this-is-not).
2. **Drafts and notes are allowed.** The agent may write into a drafts folder (`drafts\` by
   default) and may write `.md` files under `flows\` and `handovers\` (the key `records`). A
   `receipts\` folder inside a flow stays closed to it. A draft is a file a person reads and
   sends. The same goes for an MCP tool whose name says draft, unless the name also says send
   (`send.alwaysWords`: `send_draft`, `send_the_draft` and `draft_then_send` are sends; the form
   `send_message_draft` is a draft) or "and" or "then" joins a send word to it (`draft_and_reply`
   is a send, `create_reply_draft` is a draft). A delete word wins over a draft word.
   In read-only mode no file tool writes into `.git` or to a file named `HEAD`, also inside a
   drafts folder: with those an agent could lay out a repository whose settings make git run a
   program. In read-only mode it also writes into no `.claude` folder, at any depth, drafts and
   notes included: Claude Code obeys the skills, hooks and settings in one, and a skill can run
   commands. (A worktree under `.claude\worktrees\` is not held to this.) Nor does it write below
   the project folder through a name that holds `~` and a digit, because Windows can read such a
   short name as another folder.
   In both modes a file tool path is refused when the policy cannot follow it: a leading `~`, a
   drive without a slash (`D:notes.md`), a space at either end, and on macOS and Linux a
   backslash, which is part of a file name there. The loop command's `--root` takes no backslash
   there either.
3. **The usual ways to send are blocked, in both modes.** `git push`, a pull request, an email or
   chat message, a post, a publish. The agent writes the draft; you send it. The policy reads the
   text of a command and the name of a tool, so it does not see a send that a script makes.
   A tool name can hold a send word and still go only to your own conversation. To open one
   tool, add its full name to `send.allowTools` in `.groundwork\agent-policy.json`, for example
   `{ "send": { "allowTools": ["mcp__myserver__post_message"] } }`. The list is empty by default,
   takes exact names only (no wildcard, no whole server), and applies in both modes. It skips the
   send-word check only: the delete rule and the shell send rule stay. Each call of a listed tool
   gets a log line, and the Setup Doctor names the list.
4. **No delete without a named person.** A delete the policy recognises runs only when a person
   named in `approvers` has recorded an approval for that exact target, and the approval has not
   expired. See [Record an approval to delete](#record-an-approval-to-delete).
5. **Writes are logged.** One line per write the policy lets through in
   `.groundwork\agent-log.ndjson`: when, what, a receipt id and an undo note. For a file tool the
   old copy is kept in `.groundwork\undo\`, and the note is one copy command. For a new file the
   note says to delete it. If the copy could not be saved, the note says that no copy was kept. A
   command or a tool call has no automatic undo, and the note says so. Blocked attempts are logged
   too. Reading commands, the loop command and the tools on `tools.readOnly` or `tools.allow` get
   no line; a flow keeps its own log. The log rotates at 1 MiB: the full log is copied to
   `agent-log.<UTC yyyyMMdd-HHmmss>.ndjson` in the same folder, nothing is deleted, and a new log
   starts. If a log line cannot be written, the policy still decides as before and the Setup Doctor
   shows "Agent log: the last write failed".
6. **The rules are yours.** The agent's file tools can never write into `.groundwork\`, also not
   through its short names (`GROUND~1`, `GR1A2B~1`), and they
   write no `agent-policy.json` or `approvals.json` through a path that holds `~` and a digit. A shell
   command that names the folder is refused, unless it only reads or is the loop command. A script
   can still write there. When that happens to `agent-policy.json` or `approvals.json` during a
   command in work mode, the log gets a `policy-changed` line and the session is told. Nothing is
   restored.

## Turn on work mode

The file is `.groundwork\agent-policy.json` in your project, and it overrides the plugin's file.
Its content:

```json
{ "mode": "work" }
```

One command creates the folder and the file. It does not overwrite a file that exists: change the
value of `mode` in that file instead. Run it yourself; the policy refuses it to the agent.

```powershell
# runs in: PowerShell. cwd: your project folder.
if (Test-Path .groundwork\agent-policy.json) { 'The file exists. Set "mode" to "work" in it.' } else { New-Item -ItemType Directory -Force .groundwork | Out-Null; Set-Content .groundwork\agent-policy.json '{ "mode": "work" }' }
```

```bash
# runs in: bash or zsh on macOS or Linux. cwd: your project folder.
if [ -e .groundwork/agent-policy.json ]; then echo 'The file exists. Set "mode" to "work" in it.'; else mkdir -p .groundwork && echo '{ "mode": "work" }' > .groundwork/agent-policy.json; fi
```

In work mode the agent may change files, also outside the project folder, and run commands. Rules
3 to 6 still apply, as far as the policy recognises a command. Keep your own backups. Set the value
back to `"read-only"` when you are done. Only the exact value `work` is work mode; any other value
is read-only.

The project is the nearest folder, from where the agent works upward, that holds a
`.groundwork\agent-policy.json` file; with no such file, the nearest `.groundwork\` folder. A `cd`
into a subfolder does not leave that project, and a log folder left in a subfolder does not hide
it. Add `.groundwork/` to the project's `.gitignore`: the log and the undo copies live there and
are yours, not part of the work. The skeleton in `templates\skeleton\` already does.

## What runs in read-only mode

A command runs when every part of it is a reading command from `readOnlyCommands` or
`readOnlyExact`. The line may hold plain words, quoted text, `&&`, `||`, `;`, `|` and `2>&1`; in
Bash also `2>/dev/null`. A variable, another redirect, a script block, a sub-expression, a second
line and a flag that names an output file or a program to run (`--output`, `--pre`,
`--upload-pack`, `--ext-diff`, `--textconv` and the rest of `blockedArgs`, also shortened, and
`rg -z`) turn the line into one that is refused. So does `test` with `[`. `Get-Command` is
refused, also when your own `readOnlyCommands` names it: PowerShell imports, and so runs, a module
file named in its argument. Before you add a command to that list, check that no argument of it
loads or runs a file.

The shell turns an unquoted `*` or `?` into file names after the check, and a file named like a
flag would then act as one. So `git`, `rg`, `test` and every command you add to
`readOnlyCommands` take no unquoted `*` or `?`: quote the pattern (`rg TODO . -g '*.py'`). The
plain reading commands of the shipped list, such as `ls`, `cat`, `grep` and the `Get-` cmdlets,
still take them. The loop command takes none at all.

In PowerShell a word that holds `&`, `|`, `<`, `>`, `^`, `(` or `)` needs a space in it too, or the
line is refused. PowerShell hands such a word without quotes to a program that is started through a
batch file, and `cmd.exe` then reads those characters as its own: a `)` ends the block in which many
npm and pnpm shims forward their arguments, and what follows runs. This also refuses `rg 'a|b'`,
`rg 'foo\(' .`, a path such as `'C:\app(1)'` and `git diff HEAD^` there; write `HEAD~1`, or use Bash.
The cmdlets of the shipped list, such as `Select-String`, are not batch files and are not held to
this. A shim can also split a word at `,`, `;` and `=`, so each piece is checked as a flag, in both
shells.

`git config --get` takes one setting name and nothing else: git before 2.46 lets `--no-get` cancel
`--get`, and the line then writes the setting.

`cmd.exe` also replaces `%NAME%` inside a quoted word, and the two `%` can sit in different words. So
a PowerShell line with two or more `%` is refused: `git log --format=%h` runs,
`git log '--format=%h %s'` does not (use Bash). A line with `!name:old=new!` is refused too, for a batch file that switches
delayed expansion on. The cmdlets of the shipped list are not held to either rule.

A built-in tool runs when it is on `tools.readOnly`. To add one, put its name in `tools.allow`; a
tool on that list runs in both modes and gets no log line. An MCP tool runs when its name says read
or draft, or it is in `send.allowTools`.

## Keys you may change

Your file needs only the keys you change. Inside `send`, `delete` and `tools`, a key you leave out
keeps the shipped value. Every other key replaces the shipped one as a whole, so give `records`
both `folders` and `extensions`.

| Key | What it holds |
|---|---|
| `mode` | `read-only` or `work` |
| `draftFolders` | folders the agent may always write into |
| `records` | the folders and file extensions of notes the agent may always write |
| `tools.readOnly`, `tools.allow` | built-in tools that run in read-only mode; `allow` is for your additions |
| `send.commands`, `send.toolWords`, `send.alwaysWords`, `send.allowTools` | what counts as a send |
| `delete.commands`, `delete.toolWords`, `delete.approvers`, `delete.approvalFile` | what counts as a delete, and who may approve one |

## Switch the policy off for a folder

With no policy file, a folder still gets the plugin's file: read-only, and a `.groundwork\` folder
with a log after the first blocked call. For a folder that should get no check and no log at all,
name it in the plugin setting `policyOffFolders`, paths separated by semicolons:

```json
{ "pluginConfigs": { "groundwork-mods": { "options": { "policyOffFolders": "C:\\clients;D:\\scratch" } } } }
```

A session that starts in a listed folder, or below one, runs every tool call without the policy.
Nothing is read from or written into that folder for the policy. The match is on the folder the
session starts in, not on the file a call touches: a session that starts elsewhere is checked as
before, also when it writes into a listed folder. Start a new session after a change. This setting
lives in your Claude Code settings, not in `.groundwork\`, so an agent that may edit those settings
can change it. Keep the list short.

## Record an approval to delete

A person writes this file. `.groundwork\approvals.json`:

```json
[{ "person": "Sam", "target": "build\\old-output", "until": "2026-12-31T23:59:59Z" }]
```

`person` must also be listed in `delete.approvers` in the policy. `target` is the folder or file,
read from the project folder; the approval covers it and what is inside it. An approval works in
both modes.

- The targets in a command are read from the folder the command runs in.
- The line holds plain deletes of approved targets and reading commands, nothing else: no single
  pipe, no comma list, no `--`, no folder change, and a flag and its value as two words.
- In Bash every flag comes before the first target (`rm -r build/x`, not `rm build/x -r`): after
  a target, a word that starts with `-` can be a path.
- A git delete (`git clean`, `git branch -d`, `git reset --hard`) is never covered by an approval.
  A person runs it.
- For an MCP tool that deletes, `target` is the exact tool name.

## What this is not

A guardrail, not a security boundary. It stops an agent that is trying to do the work the normal
way. It cannot stop a person or a script outside Claude Code, and it does not understand every
command. Keep your own backups and read the log. Known limits:

- In work mode, a name that is built while the command runs (a wildcard, brace expansion, a
  variable, joined strings, a script) can reach `.groundwork\`. A changed `agent-policy.json` or
  `approvals.json` is then logged and reported when the command returns. A change to another file
  there is not, and neither is a change made later by a command left running in the background.
- `cd .groundwork` is a reading command. A later command in work mode can write the policy from
  there without naming the folder.
- In work mode a `cmd.exe` caret spelling (`.ground^work`) in a command reaches `.groundwork\`: the
  policy does not read the caret as `cmd.exe` does.
- The protection of `.groundwork\` covers the built-in file tools, not the file tools of an MCP
  server.
- In work mode, other spellings of a delete or a send are not recognised, for example `ri`, `rd`,
  `find -delete`, `\rm`, `git -C x clean`, `git -C x push` and a delete inside `-c` of another
  shell.
- An approval of the project folder also covers `.groundwork\` inside it. Paths are compared
  without case, and symlinks and junctions are not followed.
- Read-only mode is not airtight. A read-only git command can still run a program that the git
  settings of your repository or your computer name (`core.fsmonitor`, an external diff, a
  textconv filter).
- Reading commands also obey your other settings. If one of them points at a relative file, such
  as `RIPGREP_CONFIG_PATH=.ripgreprc`, a draft can become that file and name a program to run.
- The agent can write a `CLAUDE.md` or `AGENTS.md` into a drafts folder, and Claude Code may load
  it as instructions when it works there. The policy checks the calls that follow as usual.
- A reading command can read a network path (`\\host\share`), which contacts that host.
- In PowerShell, a `python` or `py` that is a batch file which reads its arguments again (pyenv-win
  writes such shims) lets the loop command create flow files outside the project, through a
  `--root` value that holds a `%` or a comma.
- In PowerShell, a `git` that is a batch file with delayed expansion switched on can turn a quoted
  word with `!`, such as `'--out!put=x'`, into a flag that writes a file.
- A short name with a hash (`GR1A2B~1`) in a shell command is not recognised as `.groundwork`.
- With no policy file and no `.groundwork\` folder above it, the project is the folder the agent
  works in at that moment, so it moves with `cd`.
- The policy cannot see whether you gave a verdict at a gate. The `one-loop` skill tells the agent
  to ask you.
