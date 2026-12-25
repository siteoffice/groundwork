# Changelog

All notable changes. The version is one clock for the whole repository: `groundwork`,
`groundwork-mods` and the marketplace move together.

## Unreleased

- **The first flow starts in the default mode, and every verdict has a next step.** `one-loop` now gives each command as one full line, which the agent policy allows in read-only mode. After reject you choose a new spec (`advance --respec`) or skip the step (`advance --skip "<reason>"`), after hold the work goes on (`advance`), and after park `resume` picks the flow up. The agent may write the `.md` notes under `flows\` and `handovers\` (the new key `records`). The Setup Doctor shows the policy mode and how to change it, and the setup guide, the README and the policy README show the file that turns on work mode.
- **The policy is stricter where it let too much through.** Ways out of read-only mode that reviews found are closed: a redirect, an output flag, a policy file in a drafts folder, a file name that an unquoted `*` or `?` turns into a flag, a repository laid out with a file tool (no write into `.git` or to a file named `HEAD`), a skill written into a nested `.claude` folder, a `Get-Command` that imports a module file named in its argument, a second `--root` in the loop command, a `git config --get` that older git turns into a write, and in PowerShell a quoted word that a batch file would run, also through a `)` or `%NAME%` or `!name:old=new!`, which `cmd.exe` expands. It is still a check and not a sandbox: a read-only git command runs what your own git settings name. `.groundwork` is protected at any depth and in any case, `send_draft`, `send_the_draft`, `draft_then_send` and `draft_and_send` count as a send, in Bash an approved delete takes its flags before the first target, a git delete is never covered by an approval, and only the exact value `work` is work mode. In work mode a command that changes `agent-policy.json` or `approvals.json` gets a `policy-changed` log line. An undo note no longer says to delete a file when no copy of it could be kept.
- **This can surprise you: read-only mode refuses some lines it ran before.** `git`, `rg` and `test` with an unquoted `*` or `?` (quote the pattern), and in PowerShell, outside the cmdlets of the list, a word with `&`, `|`, `<`, `>`, `^`, `(` or `)` and no space, such as `rg 'a|b'`, `rg 'foo\(' .` or `git diff HEAD^`, and there also a line with two or more `%`, such as `git log '--format=%h %s'`, or with `!name:old=new!`. `git config --get` takes one name and nothing else, `Get-Command` is off the read-only list, and file tools write into no `.claude` folder (worktrees under `.claude\worktrees\` excepted) and through no `~1`-style short name below the project folder.
- **File tools refuse a path the policy cannot follow, in both modes.** A leading `~`, a drive without a slash (`D:x`), a space at either end, and on macOS and Linux a backslash (also in the loop command's `--root`). `agent-policy.json` and `approvals.json` cannot be written through a short name such as `GR1A2B~1`, and nothing is written into `.groundwork` through one.
- **The text says where work mode stops.** In work mode the policy stops the usual ways to push, send and delete, and does not understand every command. It reads the text of a command, so a push made inside the git skill's own script (`git_flow`, steps `propose` and `land`) is not seen by it.
- **This can surprise you: the spec gate now needs a spec file.** `advance` opens the gate only with `--spec` and a `.md` file inside the project that exists and is not empty. A flow that 0.9.1 left at an approved gate without a spec records one with the same flag and goes on.
- **This can surprise you: read-only mode denies built-in tools that are not on the list.** The list is `tools.readOnly` in `agent-policy.json`. Add a tool you want to `tools.allow` in your project's `.groundwork\agent-policy.json`.

## 0.9.1

- **The engine names the 5.6 generation and prices it per model.** The expected model per class is now `claude-opus-5-6`, `claude-sonnet-5-6`, `claude-haiku-5-5` and `claude-fable-5-2`. The budget fence has prices for these, uses the higher Haiku 5.5 price for a prompt over 100,000 tokens, and prices a Sonnet 5.5 cache read at 0.10 instead of 0.20.

## 0.9.0

- **The agent policy can be switched off for named folders.** Before, the policy pack ran in every folder: a session in a folder with no policy file was read-only, and its first denied call made a `.groundwork` folder there (measured 2026-12-20 in an empty folder: the write was denied and `.groundwork\agent-log.ndjson` appeared). A new plugin setting `policyOffFolders` takes folder paths separated by semicolons. A session that starts in one of them, or below one, gets no check, no log and no undo copy, and nothing is written into that folder. The match is on the session's working folder only; a session that starts elsewhere is checked as before, also when it writes into a listed folder. Empty by default, so nothing changes until you fill it in. Any session that can edit your settings can change this list, so keep it short. See `plugins\groundwork-mods\policy\README.md`.

## 0.8.0

- **A person can name the exact tools that may send.** The agent policy blocks an MCP tool whose name holds a send word such as "post" or "reply", even when it only posts to your own conversation, as a Claude project thread does. A new list `send.allowTools` in `agent-policy.json` holds full tool names that skip the send-word check. It is empty by default, takes exact names only, applies in both modes, and leaves the delete rule, the protected folder and the shell send rule as they are. A listed call is still logged, and the Setup Doctor names the list. See `plugins\groundwork-mods\policy\README.md`, rule 3.

## 0.7.2

- **The cleanup skill checks pinned strings before it compacts an instruction file.** Tests and CI can assert on the exact text of AGENTS.md, CLAUDE.md or STATUS.md. Pass 3 of `siteoffice-cleanup` now finds those tests first, lists the asserted strings, keeps them verbatim, and gives you a snippet that runs those tests before the commit. No engine change.

## 0.7.1

- **The handover skill drops its 300-word cap.** The skill now asks for a document short enough to read in a minute, with the same six sections.

## 0.7.0

- **Snippet generator and snippet lint, off by default.** `engine\snip\snip.py` prints every
  command block and every git block in one fixed form for Windows (PowerShell) and the Mac (sh):
  where it runs, the folder, what it needs, and what success looks like, with five git recipes
  (`save`, `share`, `land`, `tag`, `sync`). `engine\snip\snippet_lint.py` refuses a block in a
  Markdown file that breaks that form, a git block without a recipe, and text damaged by eaten
  backslashes. A repo turns both on with `"outputStandards": true` in `settings` of its
  `siteoffice.json`. The lint checks files, not chat replies. No engine change: `engine\foreman`
  and `engine\sync` are untouched.

## 0.6.1

- **The Setup Doctor gives the Python fix for your system.** It said `brew install python` on
  every system that is not Windows, Linux included (issue 15). macOS still gets
  `brew install python`, Linux now gets `sudo apt install python3`, Windows keeps `winget`. The
  doctor tells macOS from Linux with `uname -s`. A new mods test pins all three.

## 0.6.0

- **New skill: `sprint`.** Builds one approved step with you present: a task list, its own
  branch (never `main`), the spec's tests, then a blind check by a fresh agent that sees the spec,
  the diff and the success criteria but no summary from the builder. Five rounds at most. It ends
  with a report whose Close-out block names every leftover as DO, ASK, HAND or DROP. Attended
  only. No engine change: it drives `sprint_step.py` and `render_dashboard.py`, which already ship.
- **README correction.** The README said the engine ships no sprint runner. The engine folder
  holds `sprint_runner.py`, a headless launcher that no skill calls and that this release does not
  support. Section 7 now names what comes next.

## 0.5.2

- **The engine tests run on Python 3.9 again.** One vendored fixture called
  `Path.write_text(..., newline=)`, which needs Python 3.10, so six engine tests failed on 3.9 in
  the install matrix. The fixture now writes bytes, and a new engine test fails on any
  `write_text(newline=)` or `read_text(newline=)`. No runtime code changed.
- **Engine synced from Siteoffice `83d26fa` (0.11.1).**

## 0.5.1

- **The marketplace text of `groundwork-mods` names the Fleet and the Git lane.** Both stay behind
  their own switch and off by default, as the plugin README says.
- **Two new tests.** The two `Invoke-SiteofficeAudit.ps1` copies (siteoffice-cleanup and
  siteoffice-migrate) must stay equal byte for byte, and the marketplace text must name the Fleet
  and the Git lane as switches that are off by default.

## 0.5.0

- **Two named gates.** The loop stops at `spec` and `accept`. Old ids read as names: G1 and G2
  read as spec, G4 as accept, G3 is retired, and learnings run without a gate.
- **Old records stay readable.** Flow logs and stored tokens are never rewritten.
- **`--steps` is read at the breakdown-to-execute crossing.** No plan gate opens.
- **A receipt is written on `ship` at the accept gate.** This includes old records whose open
  gate is stored as G4.
- **The one-loop skill, the tour and the READMEs name the two gates.**
- **Engine synced from Siteoffice `f0c6b76` (0.11.0).**

## 0.4.3

- **siteoffice-setup writes refusals with their reason.** Each AGENTS.md refusal from the
  interview now carries its reason; "never" stays for real hard limits, the rest becomes "ask
  before X", because current models read "never" as absolute.

## 0.4.2

- **Skill rules carry their reason (Fable 5.2).** Anthropic's Fable 5.2 prompting guide says the
  model reads "never" as absolute. Fourteen rule lines in one-loop, retro and the five siteoffice
  skills now give a reason or a scope, or ask first instead of forbidding.
- **Shorter skill descriptions.** Every description is 350 characters or less, because every
  session loads every description and an overflowing skill list drops them.
- docs(readme): How it compares (EGM, Spec Kit, Matt Pocock's skills)
- **README: "Before you rely on it" and "Feedback and issues".** What Groundwork does not do yet,
  and where bugs, surprises and ideas go: three issue templates (Bug, "It did not do what I
  expected", Idea) and `FEEDBACK.md` with five questions for after two weeks. The old bug report
  template is gone. I read every issue within two working days.
- **README section 6 rewritten for a repo you already have.** Install, the Setup Doctor, one flow
  on a real change, what lands in your repo and what the agent may do there.
- **Roadmap and known limits brought up to date.** The install matrix is green since 0.4.0; the
  Claude Desktop install is the open check.
- **The Fleet reads BurnMon's wait states (G6).** What waits on you in the Fleet now comes from
  BurnMon's snapshot file: blocked and your turn per session. Tested on a fixture, not yet against
  a live BurnMon.

- **Engine, board and sync resynced from Siteoffice `ca0b00e`.** The GW14 fixes from
  siteoffice/siteoffice-private#105 and the Python 3.9 floor. The flow page Next line lists the
  verdicts the open gate takes, the steps table counts from 1, Waiting on you reads the default
  `flows` folder, and a flow with no sprint runner shows "work step ready" instead of the
  `/sprint` line.
## 0.4.1

- **Fixed: the Git lane closed in every repo on Claude Code 2.1.317 and later with reason core.alternaterefscommand.**
  Claude Code pins that key at command scope to git's own default for-each-ref command; the trust check
  now accepts exactly that value (or an empty one) at command scope, and refuses any other value or scope.
- **Changed: the closed-lane line now says how to reopen the lane.** After the setting it adds "Fix the
  setting, then start a new session: refresh keeps this verdict." The README now states as checked live
  on 2026-11-04 that a new session clears the verdict.

## 0.4.0

- **Changed requirement: Python 3.9 or newer (was 3.8).** The Setup Doctor now checks the version
  and names the fix when it is older.
- **CI install matrix on Windows, macOS and Linux with Python 3.9 and 3.13.** Every pull request and
  release tag installs Claude Code, runs the `claude plugin` install commands and the engine, board
  and repository suites and the mods plugin test, each against a floor. Steps that need a Claude login are marked skipped,
  not passed. The Claude Desktop app install is not tested by CI. The result per step and per
  system is in `docs/install-matrix.md`.
- **Linux install steps and a Tested on table** in `docs/setup-guide.md`, beside Windows and macOS,
  with the terminal route for Claude Code (needs Node.js; CI uses Node.js 22, the trust tests need
  22.18 or newer) and a section on what CI proves.
- **Guided tour.** `docs/tour.md` explains every screen of a running flow and what to do next;
  `scripts/render-tour.py` renders the screens.
- **Release route.** `scripts/bump-version.ps1` moves the one version clock for the marketplace and
  both plugins.
- **Engine resynced from Siteoffice v0.10.4; sprint run modes and notices are vendored, unused by
  one-loop.**
- **Tour dates follow the render day.** `scripts/render-tour.py` shifts the dates in its temporary
  copy of the Molenwerk example, so the board shows no overdue line and a filled next two weeks.
  `docs/tour.md` explains the panels that stay empty in a local example and lists three known
  issues from the vendored engine.

## 0.3.0

- **New skill `retro`: a monthly check-up of your own Claude Code and Cowork sessions.** It reads
  the sessions of the last N days (default 30) from your own disk and counts where time and output
  leak: pasted shell output, approvals, relays between sessions, restarts and permission answers per
  finished piece of work, plus silent failures (headless or scheduled runs that ended in an API
  error, hooks and MCP servers that keep failing, scheduled runs with no success line). It writes
  `report.md`, `report.html` and `metrics.json` with a trend against last month. This release
  measures only: the report is marked "counts only", and the agent analysis and guided apply come
  in a later release.
- **Private by design.** Everything stays on your machine. The collector never opens a `.env*`
  file and logs every file it opens in `opened.log`. Every string passes a secret scrubber first: a
  secret found in a transcript becomes a finding with its location and kind, never its value.
  Folders you mark as a separate world get their own report and never mix into the main one.
- **Optional monthly scheduled scan.** `register_retro_task.ps1` (Windows, hidden window, proven
  by its exit code) plus `launchd` and `cron` examples. Nothing is registered unless you run it.
## 0.2.4

- **No more "its classic.SessionStart hook was skipped" line at session start.** Claude Code's
  built-in `cc-plugin-sec-default` passes the classic SessionStart event on past every installed
  plugin, so a hook there never runs. No mod hooks that event any more. The Fleet and the Git lane
  already restore what /clear, /resume and /branch reset on their next tick, and now rely on that
  alone. Setup Doctor drops its `sessionstart` check, which only detected this case.

## 0.2.3

- **The trust check no longer closes every folder in a live Claude Code session.** Claude Code adds
  its own command-scope git settings to every git a plugin runs (an empty `core.askpass`,
  `hook.<name>.enabled=false` for each hook, `protocol.ext.allow=never`, `submodule.recurse=false`),
  and the check counted them, so the lane closed with reason `core.askpass` even in a fresh repo.
  Command scope is now judged by value: a value that switches a program off passes, any other
  value, a key that switches one on and a second, different value for the same key still close the
  folder. Local and worktree scope stay strict. The mods tests' mock host now answers the check
  with the 37 settings captured from a live session, and a real-git test reproduces the case.
- **The Git lane runs every git and gh call hardened, and only shows in a folder it does not trust.** Git runs with core.fsmonitor off and no hooks path (so your own pre-commit and pre-push hooks do not run on the lane's own git calls; in a Siteoffice repo the lane's saves run through the siteoffice-git engine, whose git calls are not hardened here, so the repo's own hooks run there), `git diff` with no external diff, no textconv and submodules ignored, `git status` with submodules ignored, and gh gets the same settings through environment variables. Before it runs git the lane runs the Fleet's trust check on the session folder. In a folder it calls untrusted the lane only shows one line with the reason: it saves, pushes and calls the engine for nothing, and runs no git beyond the read-only settings check itself (`git config`, `git rev-parse`) and no gh. The Git guard keeps full strength there: a push to the default branch (main, master and the name in `.git\refs\remotes\origin\HEAD`, read as a file and never with git, all count when the lane cannot ask; a linked worktree follows its `.git` file to the main repository, a repository with no such file, such as a reftable clone, protects main and master only; before the lane's first refresh the guard also counts main and master) and a write outside the folder are still held. The check is a warning from a list of known settings, not a guarantee, so open the lane only in repos you trust. A clean verdict is checked again on every refresh; an untrusted verdict stays for the session (restart the session after moving a setting to your global git config). A repo with submodules closes the lane on purpose.
- **The Fleet shares the lane's git safety code, so its check is a little stricter.** It sets `LC_ALL=C`, runs `git status` with submodules ignored, and now also closes a folder whose local config has a `gpg.*`, `alias.*`, `hook.*`, `url.*`, `lfs.customtransfer.*`, `lfs.extension.*` or `lfs.standalonetransferagent` setting, or a remote url with a transport helper. Its other behaviour is unchanged.
- **The siteoffice-git engine's worktree list runs hardened,** with the same git settings as the lane.
- **The guard message shows the remote's branch name safely.** It is quoted, control characters are removed, it is cut at 60 characters, and the guard matches it literally, not as a pattern.
- **The payload gate checks the files git knows.** Inside a git work tree it lists tracked files and new files that are not ignored; outside a repository it walks the folder as before.
- **The `siteoffice-git` skill names this repository's own marketplace** and no person.

## 0.2.2

- **`siteoffice-checkup` no longer warns about skills another repo authors.** Check P2 judges
  "published but no longer routed" against `publish-manifest.json`, the same list the publish
  script prunes from, so `one-loop` is no longer flagged.
- **`siteoffice-migrate` description trimmed to 888 characters.** The duplicate trigger
  "path inventory" is gone; the inventory mode is still named.
- **The Git lane, the Setup Doctor and the `siteoffice-git` launcher take their engine only from
  `SITEOFFICE_SYNC_DIR` or the bundled engine.** A repo can no longer name its own: `settings.git.engine`
  and `<repo>\sync\git_flow.py` are gone. `SITEOFFICE_SYNC_DIR` is ignored when it resolves inside the
  repo or any of its worktrees, compared by real path; relative, drive-relative, UNC and device
  values, and a bare root such as `/`, are ignored too (the launcher no longer crashes on a bare
  root). The Doctor says so in one line and names the reason, in the launcher's own words.
- **The Fleet runs every git call hardened.** `core.fsmonitor` is off and no hooks path is used,
  `git diff` runs without external diff or textconv and with submodules ignored, and `gh` gets the
  same settings through environment variables (git 2.31 or newer). It follows a thread folder only
  under `.claude\worktrees`, only for thread agents, only after a successful tool call. It refuses
  to show a diff for a folder whose git config defines programs to run, and checks again on every
  refresh. The check counts a hit in the local, worktree or command scope, and a check that fails
  or cannot run, as untrusted. In tests, the pattern and the classification run against real git;
  the Fleet's own code paths run against a mock host.
- **The Git lane's prompts carry only the pull request number.** The remote's default branch name
  no longer reaches a prompt.
- **The Doctor no longer names a private tool, and the payload gate skips a worktree's `.git`
  pointer file,** so it exits 0 inside a worktree (run it on `pwsh`).

## 0.2.1

- **The Git guard can allow a folder outside the project for good.** When it holds a write outside
  the project, a second chip sits next to Allow once: "Allow always for this folder, in this
  project". The folder is stored per project root and survives sessions; writes into it or below it
  are no longer held. A chip in the pane forgets the folders for this project. Deletes, deploys,
  publishes and migrations stay allow-once only.
- **The Doctor has an optional BurnMon row.** Green when `~/.burnmon/snapshot.json` is younger
  than two ticks (10 seconds), amber "installed but not running" when it is older or cannot be
  read, grey "not installed" when it is missing. It reads only the `written_at` field, and it never
  counts toward the tally or the daily toast. The README and the setup guide say what needs BurnMon.
- **`groundwork-mods` has two switches, both off by default.** `fleet` turns on the Fleet (`/fleet`,
  `/thread`, `/threads`, `/burnmon`, `/blackbox`, `/plain`, `/tower`): what waits on you, this
  session's agents, threads and shells, other sessions, a usage band. `gitLane` turns on the Git
  lane (`/git`): your change as one lane, a next-step button, a guard on Claude's risky git, a Test
  Bench and a PR Desk, with no model calls of its own (its Ask Claude buttons send a prompt in your session). A switch that is off registers nothing. Start a new
  session after switching. Do not switch either on next to another plugin that registers `/fleet`,
  `/git` or a git guard.
- **Plain Mode inside the Fleet stays off until you switch it on.** It then makes small model calls
  on your own quota (about 1,100 tokens per "So what", about 400 per question set), at most 50,000
  tokens a day, each call logged to `~/.burnmon/overhead`.
- **The Fleet shows a BurnMon line.** It reads only `written_at` from `~/.burnmon/snapshot.json`
  and says running (younger than 10 seconds), not running (10 seconds or older, or unreadable) or
  not installed. The README says what needs BurnMon.

## 0.2.0

- **The `groundwork` plugin now registers the `siteoffice-git` guard hook.** It runs before every
  Bash and PowerShell call and denies raw mutating git (`commit`, `push`, `merge`, `rebase` and the
  like) in an agent session; read-only git such as `git status` runs as before. The registration is
  `plugins\groundwork\hooks\hooks.json`, next to the skill, so a Groundwork install gets the guard.
- **It runs on `powershell`, else `pwsh`, and stays silent when neither exists.** No error and no
  output on a machine without PowerShell; the call is allowed. The entry sets `"shell": "bash"`
  explicitly, because the command line is POSIX.
- `tests\test_guard_hook.py` covers the deny, the allow, both fallbacks and the single
  registration.

## 0.1.6

- **The Doctor names the real cause of the skipped session-start row.** Claude Code skips the
  `classic.SessionStart` hooks of installed plugins where an organisation manages it; only managed
  settings can change that. The row says so, says what is lost (the reset after `/clear` and
  `/resume`) and what is not (the agent policy), and no longer sends you looking for a plugin to
  remove. The README known limit says the same.

## 0.1.5

- **`siteoffice-git` now works from a fresh install.** Its engine (`git_flow.py`, `git_ops.py`,
  `owner_check.py`, standard library only) was missing from the plugin, so the skill stopped at
  "Engine not found". The engine ships in `plugins\groundwork\engine\sync`, the launcher finds it
  last of its four places, and the Setup Doctor counts it as found.
- **Install scope documented.** A project-scope install loads only in that folder; the guide and
  README say to choose user scope.
- **README known limit:** `siteoffice-git` pushes, and the agent policy blocks pushes.
- 25 mod tests pass. The vendored engine suite passes 448 tests in about 25 minutes on Windows; five
  more check the Siteoffice repository's own layout and are skipped here (`engine\conftest.py`).

## 0.1.4

- **README:** the known limits now explain the Cowork warning about an unknown `types` key in the
  `groundwork-mods` manifest. Nothing else changed.

## 0.1.3

- **`siteoffice-migrate` loads with its description.** The description held `Modes: audit ...`;
  a colon followed by a space ends a plain YAML value, so the skill loaded with no description and
  never triggered by name or phrase. It now reads `Modes are audit ...`. Found by installing into
  an empty Claude config and running `claude plugin validate` on the installed copy.
- **A test parses every skill's frontmatter** (`tests\test_skills.py`), so this cannot recur.

## 0.1.2

Patch for the agent policy: the read-only check had gaps that the 0.1.1 review found.

- **Read-only commands are stricter.** Any grouping (`( ) [ ] { }`), sub-expression or process
  substitution, and a lone `&` (which starts a second command) are refused. `git branch -a -D x`,
  `git remote -v add ...` and `python --version -c ...` got through on a prefix match. All `git
  branch` forms, `git remote -v` and the three `--version` commands now match exactly. `rg
  --hostname-bin` and `--search-zip` are blocked flags.
- **The project root is the nearest folder with a policy file.** In 0.1.1 a leftover log folder in
  a subfolder hid the project's mode.
- **README:** the line about install screenshots is gone; the repository shows features, not
  install steps. 23 mod tests pass.

## 0.1.1

Patch for the agent policy, found by using it on this repository.

- **Safer read-only list.** `git branch <name>`, `rg --pre`, `git diff --output` and
  `git ls-remote --upload-pack` could write a file, create a branch or run a program in read-only
  mode. They are blocked now, as are `sort`, `uniq`, `tree`, `date` and `hostname`, which can
  write or set things. A script block (`{`), a sub-expression (`$(`, `@(`) or an output or run flag
  in a read-only command is refused.
- **More harmless reads.** `cd`, `wc`, `cut`, `diff`, `stat`, `du`, `df`, `basename`, `dirname`,
  `realpath`, `Get-Item`, `Measure-Object` and the read-only `git` forms (`rev-list`, `describe`,
  `blame`, `shortlog`, `stash list`, `config --get`, the list forms of `branch`) are on the list.
- **The project root is found upward.** A `cd` into a subfolder no longer drops the project's
  mode. The log and undo copies stay in the project's `.groundwork\` folder.
- **`.groundwork/` is ignored** in this repository and in both templates. 22 mod tests pass.

## 0.1.0

First public version. Windows tested; macOS untested.

- **`groundwork` plugin.** The `one-loop` skill takes one idea from plan to close with four gates.
  `gw.py` is its command line over the vendored Foreman engine (987 tests pass with it). A local
  receipt, a readable page and a JSON file, is written when you ship at G4, labelled
  self-issued, not signed.
- **Skills.** `siteoffice-setup`, `siteoffice-migrate`, `siteoffice-cleanup`,
  `siteoffice-checkup`, `siteoffice-git` and `handover` moved here from the ZeroNonsense.dev
  skills marketplace.
- **Board.** `render_board.py` writes one static HTML file from a folder tree. It only reads.
  185 tests pass.
- **`groundwork-mods` plugin.** The Setup Doctor (`/setup-doctor`) checks the computer and names
  the skipped session-start state. The agent policy is read-only by default, allows drafts, blocks
  sends, needs a named person to delete, and logs every write with a receipt and an undo note.
  18 tests pass.
- **Templates.** An empty unit skeleton and Molenwerk, a finished example.
- **Docs.** Setup guide, the story page and the questionnaire.

Known limits: the agent policy cannot see a symbolic link that leads out of a folder; the engine
runs the work step in your session and ships no sprint runner; the Slack sweep is an optional
adapter that needs a token.
