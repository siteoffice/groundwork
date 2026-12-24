# Set up Groundwork

Groundwork needs two plugin installs and one folder. Nothing runs by itself: the agent works
inside your session, and you decide at each gate.

The steps below cover Windows, macOS and Linux. Which systems a CI run has proven is in the
[Tested on](#tested-on) table below and, step by step, in [install-matrix.md](install-matrix.md).

## What you need

- **Claude Code or Claude Desktop.** Claude Code is the main route; the skills are plain Markdown
  and other tools can read them, but the hooks only work in Claude Code. Claude Desktop runs on
  Windows and macOS only. On Linux you use Claude Code from a terminal.
- **Python 3.9 or newer.** The engine and the board run on it and need nothing else.
- **A folder for your work.** Any folder. Git is useful but not required.

Check Python first.

```powershell
# runs in: PowerShell on Windows. cwd: any.
py -3 --version
```

```bash
# runs in: Terminal on macOS. cwd: any.
python3 --version
```

```bash
# runs in: Terminal on Linux. cwd: any.
python3 --version
```

No version printed? Install Python, then check again.

```powershell
# runs in: PowerShell on Windows. cwd: any.
winget install --id Python.Python.3.12 -e
```

```bash
# runs in: Terminal on macOS. cwd: any. Needs Homebrew.
brew install python
```

```bash
# runs in: Terminal on Linux (Ubuntu or Debian). cwd: any. Needs sudo.
sudo apt install python3
```

On another Linux distribution, install `python3` with its own package manager (for example
`sudo dnf install python3` on Fedora). The version it prints must be 3.9 or newer.

## Install Claude Code from a terminal

Skip this if you use Claude Desktop or already have Claude Code. The terminal install needs
Node.js; Claude Code's own [setup page](https://docs.claude.com/en/docs/claude-code/setup) names
its minimum version. The command is the same on every system. CI uses Node.js 22, and this
repository's trust tests need Node.js 22.18 or newer.

```powershell
# runs in: PowerShell on Windows. cwd: any. Needs Node.js (see Claude Code's setup page).
node --version
npm install -g @anthropic-ai/claude-code
claude --version
```

```bash
# runs in: Terminal on macOS or Linux. cwd: any. Needs Node.js (see Claude Code's setup page).
node --version
npm install -g @anthropic-ai/claude-code
claude --version
```

On Linux, if `npm install -g` fails with a permission error, point npm's global folder at a
folder in your home directory rather than running it with `sudo`.

## Install the plugins

**In Claude Desktop, no terminal (Windows and macOS; there is no Desktop app for Linux, so on
Linux use Claude Code):** click your name (bottom left), then Settings, then Plugins,
then Add marketplace, and paste `siteoffice/groundwork`. Install `groundwork`. Install
`groundwork-mods` too if you want the Setup Doctor and the agent policy.

**In Claude Code:**

```text
# runs in: inside Claude Code, in any session.
/plugin marketplace add siteoffice/groundwork
/plugin install groundwork@groundwork
/plugin install groundwork-mods@groundwork
```

The same steps from a terminal, outside a session. These are the commands CI runs on
Windows, macOS and Linux, with one difference: CI adds the marketplace from its own checkout of
this repository instead of `siteoffice/groundwork`, so the GitHub shorthand itself is not proven
by CI.

```bash
# runs in: a terminal on Windows (PowerShell or Git Bash), macOS or Linux. cwd: any.
claude plugin marketplace add siteoffice/groundwork
claude plugin install groundwork@groundwork --scope user
claude plugin install groundwork-mods@groundwork --scope user
claude plugin list
```

Pick **user scope** when Claude Code asks where to install, or add `--scope user` to
`claude plugin install` in a terminal. A project-scope install loads only in the folder you were
in, so `/setup-doctor` is "unknown" everywhere else.

Restart Claude Code after the install. The mods load at the start of a session.

## Check it

Type `/setup-doctor` in Claude Code. It lists what is missing, each with one fix you can copy.
It only reads; it changes nothing. Press the refresh button after you fix something. An optional
BurnMon line at the bottom says whether BurnMon runs; it never counts as something to fix.

If the doctor says "Session start events reach the mods" is not met, a plugin that runs before the
mods is passing the start event on past them. Groundwork still works. The mods then miss the reset
after `/clear` and `/resume`. Restart once and check again before you worry.

## What needs BurnMon

BurnMon is a separate app that watches your agent sessions and writes a small snapshot file in
your home folder. The Fleet's BurnMon line and the Doctor's BurnMon line need it; everything else
in Groundwork works without it. BurnMon is not bundled: get it from
<https://github.com/siteoffice/burnmon/releases>. The Doctor shows grey "not installed" when the
snapshot file is missing, amber "installed but not running" when it is ten seconds or older or
cannot be read, and green when it is fresh. The Fleet's line (off until you switch the Fleet on,
see the README) says the same in words: "BurnMon is not installed", "BurnMon is not running" or
"BurnMon is running". Both read only the `written_at` field.

## Run your first loop

1. Make a folder for the work and open Claude Code in it.
2. Say: "Start a flow for <your idea>". The `one-loop` skill takes it from there.
3. You decide at two gates: spec and accept. Learnings run without a gate. At spec you approve,
   reject (this spec will not do: you then choose a new spec, or skip the step) or park (pause,
   answer later). At accept you ship (accept), hold (send back) or park. Groundwork merges
   nothing. Old records stay readable: older flows keep their old gate codes and still read; the
   0.5.0 entry in `CHANGELOG.md` lists how they map.
4. If the step changes code, turn on work mode first (below). The agent shows you the command.
5. Say "ship" at the accept gate when you accept the result. That writes a receipt, a readable page and a JSON
   file, under `flows\<project>\<slug>\receipts\`. It is self-issued and not signed: your own
   record, not proof to anyone else.

A closed flow is not deleted. Everything stays in plain files in your folder.

## Build the folder structure

Say "set up my company hub" and the `siteoffice-setup` skill builds the folders and fills them
from an interview. Or copy `templates\skeleton\` yourself and fill it in. `templates\molenwerk\` is
a finished example; open it to see where the words go.

## See the board

The board writes one HTML file, so an agent needs work mode to run it. In your own terminal you
need nothing extra.

```powershell
# runs in: PowerShell on Windows. cwd: the folder of this checkout.
py -3 .\plugins\groundwork\board\render_board.py node .\templates\molenwerk
```

```bash
# runs in: Terminal on macOS or Linux. cwd: the folder of this checkout.
python3 ./plugins/groundwork/board/render_board.py node ./templates/molenwerk
```

Open `_board\board.html` in a browser. It is one file and it only reads your folders.

## Turn on work mode

Out of the box the agent reads, runs the loop, and writes drafts and the notes of a flow (and of
handovers). Other shell commands and file writes are refused unless you open more yourself, and so
is a file write into a `.claude` folder, also inside drafts. That
is the agent policy in `groundwork-mods`; the rules, the keys (`records`, `tools`,
`send.alwaysWords` and the rest) and the limits are in
[the policy README](../plugins/groundwork-mods/policy/README.md). It is a guardrail, not a lock: a
read-only git command still runs what your own git settings name.

To let the agent change code, the file `.groundwork\agent-policy.json` in your project holds:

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

Add `.groundwork/` to the project's `.gitignore`.

- In work mode the agent may change files, also outside the project folder, and run commands. The
  policy stops the usual ways to push, send and delete. It does not understand every command. Keep
  your own backups.
- The git guard stops raw commit, push and merge. It needs PowerShell. Without it, which is common
  on a Mac and on Linux, nothing stops a commit in work mode.
- The policy cannot see whether you gave a verdict. The skill tells the agent to ask you.

The policy is a guardrail, not a lock. It does not stop you.

## Tested on

One row per green run of the install matrix, copied from the run summary: the runner image, the
Python, Node and Claude Code versions it used, the date and a link to the run.

| OS image | Python | Node | Claude Code | Date | Run |
|---|---|---|---|---|---|
| windows-latest | 3.9.13 | v22.23.4 | 2.1.316 | 2026-11-01 | [run](https://github.com/siteoffice/groundwork/actions/runs/41332885453) |
| windows-latest | 3.13.16 | v22.23.4 | 2.1.316 | 2026-11-01 | [run](https://github.com/siteoffice/groundwork/actions/runs/41332885453) |
| macos-latest | 3.9.13 | v22.23.4 | 2.1.316 | 2026-11-01 | [run](https://github.com/siteoffice/groundwork/actions/runs/41332885453) |
| macos-latest | 3.13.17 | v22.23.4 | 2.1.316 | 2026-11-01 | [run](https://github.com/siteoffice/groundwork/actions/runs/41332885453) |
| ubuntu-24.04 | 3.9.25 | v22.23.4 | 2.1.316 | 2026-11-01 | [run](https://github.com/siteoffice/groundwork/actions/runs/41332885453) |
| ubuntu-24.04 | 3.13.17 | v22.23.4 | 2.1.316 | 2026-11-01 | [run](https://github.com/siteoffice/groundwork/actions/runs/41332885453) |

## What CI proves

CI proves the command-line install and the tests. On Windows, macOS and Linux, each with
Python 3.9 and 3.13, it installs Claude Code with npm, runs the `claude plugin` commands above,
and runs the engine, board and repository test suites and the mods plugin test. CI does not log in to Claude. A step that
asks for a login is marked "skipped: needs a Claude login", not passed, with its reason in the job
summary. The matrix page shows which steps ran.
Claude Desktop app install is not tested by CI: the Desktop steps above come from the app, not
from a run. The result per step and per system is in [install-matrix.md](install-matrix.md).

## Why it is built this way

Chat windows lose things. A decision made in a chat is gone when the chat is. Groundwork keeps the
plans, the decisions and the record in plain files in your folder, so any person or any tool can
read them tomorrow. The gates exist because a plan nobody approved is a guess, and an agent that
ships without asking is a risk you did not choose.

## If something goes wrong

- `python` is not found: install Python, restart the terminal, try again. On macOS and Linux
  the command is `python3`, not `python`.
- A command prints `refused: ...`: the engine rejected the call. Read the reason; it names the
  gate or the missing step.
- The doctor shows nothing: you are not in Claude Code, or `groundwork-mods` is not installed.
- Anything else: open an issue on the repository with the command and what it printed.
