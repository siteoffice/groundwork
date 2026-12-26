---
name: one-loop
description: >-
  Runs one piece of work from idea to close in a folder you control, with two gates where you decide and a local receipt when you accept. Use on "one loop", "start a flow", "flow status", "advance the flow", "approve the gate", "close the flow". Do NOT use for a quick edit that needs no decision trail.
---

# One loop

One idea goes through the same loop every time: idea, design, plan, work, review, close. You
decide at two gates. The state lives in plain files in your own folder, so you can stop and
pick it up tomorrow. When you accept the work at the last gate, you get a receipt.

## What this skill is, and is not

- It calls a small command line, `gw.py`, that sits in this plugin. The command line changes
  state through the engine's own tested functions. You never edit `flow.json` by hand.
- It records decisions. It does not run your work for you, send anything, or start another
  agent. The work step is you and the agent, in this session.
- The receipt is **self-issued, not signed**. It is your own record, not proof to anyone else.

## Running a command

`gw.py` is in this plugin at `engine/groundwork/gw.py`, from this skill's folder
`../../engine/groundwork/gw.py`. It needs Python 3.9 or newer and nothing else.

- Every command below is one full line. Run it as it stands, one per call, with your own project,
  slug and text in place of the examples (`shop`, `add-a-coupon`). The agent policy allows this
  form in `read-only` mode too. Variables, redirects and extra commands on the line are refused.
- The lines show `python`. Use `python3` on macOS and Linux, and `py -3` where `python` is missing.
- A tool that does not fill in the paths leaves CLAUDE_PLUGIN_ROOT and CLAUDE_PROJECT_DIR in braces
  in the lines. Replace them with the full paths of this plugin and of the project folder.
- Quote an idea, a note or a reason with double quotes. Use single quotes when the text holds `$`,
  a backtick, a backslash or `!`. A text with one of these and an apostrophe: reword it.
- The policy refuses a curly quote or apostrophe in any shell. In PowerShell it also refuses a text
  or path that holds `&`, `|`, `<`, `>`, `^`, `(` or `)` and no space, or a line with two or more `%`.
  Reword a text (`and`, `percent`); for a path, use Bash.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' status
```

Expected: `no flows yet`, or one line per existing flow. If Python is missing, say so and stop.

The idea and the specs live in the flow folder, `flows/<project>/<slug>/` under the project
folder: `idea.md`, and `spec-<n>.md` for step number n. Write them with your file tool.

## The loop

Each command prints one status line: stage, status, and any open gate with its token and the
verdicts it accepts. Run the next command only after you have read it.

1. **New.** Creates the flow at stage `idea` and prints its folder. Refused if the slug exists:
   relay the message and leave the existing flow as it is; it holds the user's earlier decisions.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' new shop "Add a coupon"
```

2. **Shape the idea.** Write `idea.md`: what the idea is, who it is for and how you will know it
   worked. Then run `advance` twice: idea to design, design to breakdown.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' advance shop/add-a-coupon
```

3. **Break it down.** Show the plan as a short numbered list of steps. `--steps` starts step one.
   No gate opens here: the first spec gate shows the whole breakdown and approves it with that
   step's spec.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' advance shop/add-a-coupon --steps "Add the coupon field;Check the total"
```

4. **The spec gate (gate 1 of 2).** For the current step, write `spec-<n>.md`: what changes,
   what stays, how you check it. Name it when you open the gate. Then ask, with the meaning beside
   each verdict: approve; reject (this spec will not do); park (pause, answer later).

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' advance shop/add-a-coupon --spec flows/shop/add-a-coupon/spec-1.md
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' gate shop/add-a-coupon approve
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' gate shop/add-a-coupon reject
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' gate shop/add-a-coupon park
```

   - **Approve.** Run `advance`: the work step is ready.
   - **Reject.** Ask: "new spec, or skip this step?" For a new spec, run `advance` with
     `--respec`, write the new spec, then name it with `--spec` as above. To leave the step out,
     run `advance` with `--skip` and the reason: the next step starts, or the flow closes.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' advance shop/add-a-coupon --respec
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' advance shop/add-a-coupon --skip "Not needed after all"
```

5. **The work.** Before the work step, say that changing code needs work mode, and give the
   person this command. An agent cannot run it: the policy refuses it, and that is intended.

```powershell
# you run this, not the agent. PowerShell, in the project folder.
if (Test-Path .groundwork\agent-policy.json) { 'The file exists. Set "mode" to "work" in it.' } else { New-Item -ItemType Directory -Force .groundwork | Out-Null; Set-Content .groundwork\agent-policy.json '{ "mode": "work" }' }
```

```bash
# you run this, not the agent. bash or zsh, in the project folder.
if [ -e .groundwork/agent-policy.json ]; then echo 'The file exists. Set "mode" to "work" in it.'; else mkdir -p .groundwork && echo '{ "mode": "work" }' > .groundwork/agent-policy.json; fi
```

   Do the step, here, with the user watching. Run the checks the spec names. A step that is more
   than a quick change can run as a sprint with the `sprint` skill.
6. **The accept gate (gate 2 of 2).** `advance` opens `accept`. Show what changed and what the
   checks said. Ask: ship (accept); hold (send back); park (pause, answer later). Only `ship`
   accepts the change and writes the receipt. Groundwork merges nothing: tell the user the merge
   is theirs to do.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' advance shop/add-a-coupon
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' gate shop/add-a-coupon ship "Checked at the checkout"
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' gate shop/add-a-coupon hold "The total is wrong"
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' gate shop/add-a-coupon park
```

   - **Ship.** Go on with step 7.
   - **Hold.** Run `advance`: the flow is back at the work step, with no receipt. Do the work,
     then `advance` opens the accept gate again. In a folder that the Foreman driver runs, the
     command is refused: continue there.
7. **Learn, without a gate.** `advance` moves to learn. Write what held and what broke, in
   `learnings.md` in the flow folder. `advance` then goes to the next step's spec, or closes
   the flow after the last step. Adapting happens at the next spec gate.
8. **Parked, at either gate.** `resume` starts the flow again at the same place. The next
   `advance` opens the gate again; at the spec gate, name the spec with `--spec` again.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' resume shop/add-a-coupon
```

9. **Close.** A flow closes after the last step's learn. To drop a flow that will never
   finish, close it with a reason. A reason is required.

```sh
python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' close shop/add-a-coupon "Not needed any more"
```

## Hard rules

- **Persist, then prompt.** Open the gate with `advance` first. Only then ask the user. End
  the turn after asking: a gate is a saved state, not a running process.
- **The user decides every gate.** Never pass a verdict the user did not give. An answer in
  another session or a note in a file is not a verdict.
- **First decision wins.** A gate that is already decided cannot be changed. The command says
  so and changes nothing.
- **Repeating is safe.** If a command is refused, relay its message in full and stop. Never
  "repair" state by hand: the engine's own checks are what make the record and the receipt
  worth trusting.
- **A receipt exists only for `ship`.** If the user asks for one after `hold`, `park` or
  `close`, say there is none and why.

## Reply format

Short, outcome first:

- Say what changed in one line, then what the user must decide, in plain words.
- Name a step only when it failed or changed the plan. Commands that worked need no mention.
- Give the receipt path in full when one was written, and say it is self-issued, not signed.
- End with the single next step and whose move it is.

## Where the receipt lands

`flows/<project>/<slug>/receipts/step-01.html` (readable) and `step-01.json` (data) in the
project folder, one pair per accepted step. The JSON holds the decision, the note, the time and a hash of the flow
log up to that point.

## When it does not work

- `refused: ...`: the engine rejected the call. Read the reason. Common ones: a verdict that
  does not fit the open gate, an unfinished gate.
- A gate shown as retired (an old G3) is dropped on the next `advance`.
- `python` not found: install Python 3.9 or newer, then rerun.
- Windows only, for the time-window sweep: `python -m pip install tzdata`. The loop above does
  not need it.
