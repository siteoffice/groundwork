"""The agent policy, run for real: node loads plugins/groundwork-mods/hooks/policy/policy.ts.

The tables say what the policy answers. Real bash and the real PowerShell parser then check that
a line the policy calls read-only writes nothing and reads the way the policy read it.
"""
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MODS = ROOT / "plugins" / "groundwork-mods"
POLICY_TS = MODS / "hooks" / "policy" / "policy.ts"
POLICY_JSON = MODS / "policy" / "agent-policy.json"
DEFAULT_TS = MODS / "tests" / "default-policy.ts"

NODE = shutil.which("node")
NOW = "2026-12-22T17:00:00Z"
LATER = "2027-01-01T00:00:00Z"
GW = "/cache/groundwork/0.9.2/engine/groundwork/gw.py"
PLAIN_CLASS = "const PLAIN = /[A-Za-z0-9_.\\/:@%+,~^*?=-]/"


def _node_runs_ts():
    """Node strips types by default from 22.18."""
    if NODE is None:
        return False
    out = subprocess.run([NODE, "--version"], capture_output=True, text=True, timeout=30).stdout.strip().lstrip("v")
    major, minor = (int(x) for x in out.split(".")[:2])
    return (major, minor) >= (22, 18)


def node_json(body, module, data):
    """Run body(module, data) in node against a real .ts file; the data goes in on stdin."""
    if not _node_runs_ts():
        pytest.skip("node 22.18 or newer is not installed")
    script = (
        "let s = ''; process.stdin.setEncoding('utf8'); process.stdin.on('data', d => { s += d });"
        "process.stdin.on('end', () => import(process.argv[1])"
        ".then(m => (" + body + ")(m, JSON.parse(s))).then(v => console.log(JSON.stringify(v))))"
    )
    r = subprocess.run(
        [NODE, "-e", script, Path(module).as_uri()],
        input=json.dumps(data),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


DECIDE = """(m, a) => a.cases.map(c => {
  const base = a.policy
  const policy = { ...base, mode: c.mode,
    delete: { ...base.delete, approvers: c.approvers },
    send: { ...base.send, ...c.send }, tools: { ...base.tools, ...c.tools }, ...c.policy }
  const d = m.decide(policy, { tool: c.tool, input: c.input }, { root: c.root, cwd: c.cwd,
    approvals: c.approvals, nowIso: c.now, isOwnScript: p => c.own.includes(p) })
  return { action: d.action, kind: d.kind, parsed: !!(c.input.command && m.parse(c.input.command, c.tool)) }
})"""


def shipped():
    return json.loads(POLICY_JSON.read_text(encoding="utf-8"))


def case(mode, tool, inp, want, **over):
    c = {
        "mode": mode, "tool": tool, "input": inp, "want": want, "root": "/w/p", "cwd": "/w/p",
        "approvers": ["Sam"], "approvals": [{"person": "Sam", "target": "build", "until": LATER}],
        "own": [GW], "now": NOW, "send": {}, "tools": {}, "policy": {},
    }
    c.update(over)
    return c


def ro(cmd, want, tool="Bash", **over):
    return case("read-only", tool, {"command": cmd}, want, **over)


def work(cmd, want, tool="Bash", **over):
    return case("work", tool, {"command": cmd}, want, **over)


def ps(cmd, want, **over):
    return ro(cmd, want, tool="PowerShell", **over)


def write(mode, path, want, **over):
    return case(mode, "Write", {"file_path": path}, want, **over)


def call(mode, tool, want, **over):
    return case(mode, tool, {}, want, **over)


def new_cases():
    own = "python3 '%s' --root '/w/p' " % GW
    return [
        ro(own + "status", "allow"),
        ps("py -3 \"%s\" --root '/w/p' new shop \"Don't lose it\"" % GW, "allow"),
        ro("python3 '%s' --root '/other' new a b" % GW, "deny"),
        ro(own + "status; touch x", "deny"),
        ro("python3 '/w/p/gw.py' --root '/w/p' status", "deny"),
        ro(own + "new a b --root /x", "deny"),
        ro("python3 --version", "allow"),
        write("read-only", "flows/a/b/spec-1.md", "allow-write"),
        write("read-only", "flows/a/b/flow.json", "deny"),
        write("read-only", "flows/a/b/receipts/step-01.html", "deny"),
        write("read-only", "handovers/x.md", "allow-write"),
        ro("echo x >&src/a", "deny"),
        ro("ls 2>src/a", "deny"),
        write("read-only", "drafts/.groundwork/agent-policy.json", "deny"),
        write("work", "sub/.GroundWork/agent-policy.json", "deny"),
        case("work", "Write", {}, "deny"),
        write("readonly", "src/a", "deny"),
        call("read-only", "mcp__m__outlook_send_draft", "deny"),
        call("read-only", "mcp__m__outlook_create_reply_draft", "allow-write"),
        call("read-only", "mcp__m__outlook_delete_draft", "deny"),
        call("work", "mcp__m__outlook_send_draft", "deny"),
        call("read-only", "mcp__s__slack_send_message_draft", "allow-write"),
        call("read-only", "mcp__s__publish_draft", "deny"),
        call("work", "mcp__s__delete_page", "deny"),
        call("work", "mcp__s__delete_page", "allow-write",
             approvals=[{"person": "Sam", "target": "mcp__s__delete_page", "until": LATER}]),
        ro("touch x", "deny", tool="Monitor"),
        ro("tail -f a.log", "allow", tool="Monitor"),
        case("read-only", "Monitor", {"ws": {"url": "wss://x"}}, "deny"),
        call("read-only", "SomeNewTool", "deny"),
        call("work", "SomeNewTool", "allow-write"),
        call("read-only", "CronCreate", "deny"),
        call("read-only", "Agent", "allow"),
        work("echo x > .groundwork/agent-policy.json", "deny:protected"),
        work("cat .groundwork/agent-policy.json", "allow"),
        work("rm -r build/x", "allow-write"),
        work("rm -r build && rm /w/p/src", "deny:delete"),
        work("rm -r build && rm src", "deny:delete"),
        work("cd sub && rm -r build", "deny:delete"),
        work("rm -r build && ls", "allow-write"),
        ro("rm -r build && touch x", "deny"),
        work("rm -r build $(touch x)", "deny:delete"),
        work("git reset --hard", "deny:delete"),
        work("rm -r ~/build", "deny:delete"),
        work("Remove-Item -Recurse -Force build", "allow-write", tool="PowerShell"),
        work("npm test", "allow-write"),
        work("git push", "deny:send"),
        work("$x = 1; npm test", "allow-write", tool="PowerShell"),
        work("pytest -q > /tmp/o 2>&1", "allow-write"),
        work("rm -r build", "deny:delete", cwd="/w/p/sub"),
    ]


READS = [
    "git status", "git log --oneline | head -5", "cd src && ls", "wc -l README.md",
    "git diff --stat | wc -l", "Set-Location C:/work/shop; Get-ChildItem | Measure-Object",
    "Get-ChildItem | Where-Object Name -like *.md", "git stash list", "git branch",
    "git branch --list", "git branch -a | wc -l", "git diff 2>&1 | wc -l", "git remote -v",
    "python --version", "cd src && git status && git log --oneline", "Get-ChildItem a,b,c",
]

WRITES = [
    "echo hi > notes.txt", "git commit -m x", "echo $(whoami)", "sed -i s/a/b/ notes.txt",
    "find . -delete", "env FOO=1 python x.py", "sort -o out.txt in.txt", "uniq in.txt out.txt",
    "date -s 2020-01-01", "hostname other", "git ls-remote --upload-pack=x origin",
    "git branch newname", "git diff --output=out.txt", "git log --ext-diff", "rg --pre cat x .",
    "Get-ChildItem | Where-Object { Remove-Item $_ }", 'Get-ChildItem | Select-Object @{n="a";e={1}}',
    "Get-ChildItem | Format-List @(1)", "cd src && echo hi > notes.txt", "cd src && git commit -m x",
    "ls & touch x", "ls &> out.txt", "Get-Content (New-Item x)", "cat <(touch x)",
    "git branch -a -D x", "git branch -a -m old new", "git branch -v newname",
    "git remote -v add x https://example.com/x.git", "python --version -c print(1)",
    "rg --hostname-bin x y .", "rg --search-zip x .",
]


def today_cases():
    """Every pure case of today's plugins/groundwork-mods/tests/policy.test.ts."""
    shop = {"root": "/work/shop", "cwd": "/work/shop", "approvers": [], "approvals": []}

    def w(mode, path, want):
        return write(mode, path, want, **shop)

    def c(mode, tool, want, send=None):
        return call(mode, tool, want, send=send or {}, **{k: v for k, v in shop.items()})

    rows = [w("read-only", "src/app.ts", "deny"), w("read-only", "drafts/post.md", "allow-write"),
            case("read-only", "Read", {"file_path": "src/app.ts"}, "allow", **shop)]
    for mode in ("read-only", "work"):
        rows.append(case(mode, "Edit", {"file_path": ".groundwork/approvals.json"}, "deny:protected", **shop))
    rows += [
        w("read-only", "drafts/../.groundwork/agent-policy.json", "deny"),
        ro("git push origin main", "deny:send", **shop),
        c("read-only", "mcp__slack__slack_send_message", "deny"),
        c("read-only", "mcp__slack__slack_send_message_draft", "allow-write"),
        c("read-only", "mcp__github__get_issue", "allow"),
        c("read-only", "mcp__crm__create_contact", "deny"),
        ro("ls && rm -rf build", "deny", **shop),
    ]
    for cmd in READS:
        rows += [ro(cmd, "allow", **shop), ps(cmd, "allow", **shop)]
    for cmd in WRITES:
        rows += [ro(cmd, "deny", **shop), ps(cmd, "deny", **shop)]

    def rm(want, person="Sam", target="build", until=LATER, approvers=("Sam",)):
        return work("rm -rf build/old-output", want, root="/work/shop", cwd="/work/shop",
                    approvers=list(approvers), approvals=[{"person": person, "target": target, "until": until}])

    rows += [
        work("rm -rf build/old-output", "deny:delete", **dict(shop, approvers=["Sam"])),
        rm("allow-write", person="sam"),
        rm("deny:delete", until="2026-01-01T00:00:00Z"),
        rm("deny:delete", person="Kim"),
        rm("deny:delete", target="dist"),
        rm("deny:delete", approvers=()),
    ]
    names = ["mcp__hearthbot__post_message", "mcp__hearthbot__post_widget", "mcp__hearthbot__no_reply_needed"]
    opened = {"allowTools": names}
    for mode in ("read-only", "work"):
        for tool in names:
            rows += [c(mode, tool, "deny"), c(mode, tool, "allow-write", send=opened)]
    rows += [
        c("read-only", "mcp__slack__slack_send_message", "deny", send=opened),
        c("read-only", "mcp__hearthbot__post_comment", "deny", send=opened),
        c("read-only", "mcp__hearthbot__Post_Message", "deny", send=opened),
    ]
    both = {"allowTools": ["mcp__crm__post_and_delete", "mcp__crm__post_note"]}
    rows += [
        c("read-only", "mcp__crm__post_and_delete", "deny:delete", send=both),
        ro("git push origin main", "deny:send", send=both, **shop),
        c("read-only", "mcp__crm__post_note", "allow-write", send=both),
    ]
    for bad in ("mcp__hearthbot__post_message_all", 5, None, {}):
        rows.append(c("read-only", "mcp__hearthbot__post_message", "deny", send={"allowTools": bad}))
    return rows


def finding_cases():
    """One denied form and the nearest allowed form for each finding of the plan."""
    own = "python3 '%s' " % GW
    sh = shipped()
    no_never = {"neverWrite": []}
    return [
        # F1: bash drops the backslash, PowerShell keeps it
        ro("git diff --outpu\\t=X", "deny"),
        ro("git diff --stat\\ X", "deny"),
        ro("git diff --sta\\t", "allow"),
        ro("git diff --outpu\\t=X", "deny", tool="Monitor"),
        work("rm -r build\\x/..", "deny:delete"),
        work("rm -r build/x\\y", "allow-write"),
        work("Remove-Item build\\x", "allow-write", tool="PowerShell"),
        # F2: test -v evaluates an array index
        ro("test -v 'a[$(touch X)]'", "deny"),
        ro("test -f a.txt", "allow"),
        # F3: shortened flags, and rg -z
        ro("git log --ext-dif", "deny"),
        ro("git show --textcon", "deny"),
        ro("git diff --outpu=X", "deny"),
        ro("git log --text", "allow"),
        ro("git log --pretty=oneline", "allow"),
        ro("rg -z x .", "deny"),
        ro("rg -iz x .", "deny"),
        ro("rg -i x .", "allow"),
        # F4: PowerShell splits a quoted part from what follows it
        ps("git diff 'x'--output=X", "deny"),
        ps("git diff x'--output=X'", "deny"),
        ps("git diff '--stat' X", "allow"),
        ro("git log --format='%h %s'", "allow"),
        # F5: /dev/null is a file in PowerShell
        ps("ls 2>/dev/null", "deny"),
        ps("ls 2>&1", "allow"),
        ro("ls 2>/dev/null", "allow"),
        # F6: splatting
        ps("cat @x", "deny"),
        ps("cat a@x", "allow"),
        # F7: a shortened --root
        ro(own + "--root '/w/p' --roo '/other' new a b", "deny"),
        ro(own + "--root '/w/p' new a b", "allow"),
        # F8: the root may not be the policy folder
        ro(own + "--root .groundwork status", "deny:protected"),
        ro(own + "--root '/w/p/.groundwork./x' status", "deny:protected"),
        ro(own + "--root '/w/p' new shop 'hide .groundwork'", "allow"),
        # F9: a delete may not pipe, list, end its flags or glue a value to a flag
        work("Remove-Item build/a,src", "deny:delete", tool="PowerShell"),
        work("Remove-Item build/a, src", "deny:delete", tool="PowerShell"),
        work("Get-ChildItem src | Remove-Item -Recurse -Exclude build/x", "deny:delete", tool="PowerShell"),
        work("rm -r build | ls", "deny:delete"),
        work("rm build -- -src", "deny:delete"),
        work("Remove-Item -Path:src build", "deny:delete", tool="PowerShell"),
        work("Remove-Item -Recurse -Force build/a; Get-Date", "allow-write", tool="PowerShell"),
        work("rm build/a || ls", "allow-write"),
        # F10: spellings Windows reads as the policy folder
        write("work", ".groundwork./agent-policy.json", "deny:protected"),
        write("work", ".groundwork /agent-policy.json", "deny:protected"),
        write("work", ".groundwork::$INDEX_ALLOCATION/agent-policy.json", "deny:protected"),
        write("work", "GROUND~1/agent-policy.json", "deny:protected"),
        write("work", ".groundwork/agent-policy.json", "deny:protected", policy=no_never),
        write("work", "notes.groundwork.md", "allow-write"),
        work("echo x > ground~1/agent-policy.json", "deny:protected"),
        # F11: receipts stay closed
        write("read-only", "flows/a/b/receipts/note.md", "deny"),
        write("read-only", "flows/a/b/Receipts./note.md", "deny"),
        write("read-only", "flows/a/b/flow.json:x.md", "deny"),
        write("read-only", "flows/receipts/b/idea.md", "allow-write"),
        # F12: a string is not a list
        call("read-only", "CronCreate", "deny", tools={"allow": "CronCreateAll"}),
        call("read-only", "CronCreate", "allow", tools={"allow": ["CronCreate"]}),
        call("read-only", "Read", "deny", tools={"readOnly": "ReadAll"}),
        write("read-only", "flows/a/b/idea.md", "deny", policy={"records": {"folders": "flows", "extensions": [".md"]}}),
        write("read-only", "flows/a/b/idea.md", "deny", policy={"records": {"folders": ["flows"], "extensions": ".md"}}),
        write("read-only", "flows/a/b/idea.md", "allow-write", policy={"records": sh["records"]}),
        # F13: the name split by quotes or a backslash
        work('echo x > .ground""work/a', "deny:protected"),
        work("echo x > .ground\\work/a", "deny:protected"),
        work("echo x > .ground`work/a", "deny:protected", tool="PowerShell"),
        ro('cat .ground""work/a', "allow"),
        # Found while building: --% changes how PowerShell reads the rest of the line
        ps("echo --% 'a | remove-item x'", "deny"),
        ps("echo '-- %' x", "allow"),
        # Windows PowerShell hands a program an embedded quote or a final backslash unescaped
        ps("git diff 'x\" --output=X \"y'", "deny"),
        ps("git diff 'a \\' ' --output=X'", "deny"),
        ps("echo \"it's\"", "allow"),
        ps("ls 'C:\\work\\'", "allow"),
        # ~ and a drive without a slash leave the folder the policy compares
        ro(own + "--root ~ new a b", "deny"),
        ro(own + "--root D: new a b", "deny"),
        ro(own + "--root '/w/p/.?' new a b", "deny"),
        ro(own + "--root '/w/p/sub' new a b", "allow"),
        work("rm -r build/.?/src", "deny:delete"),
        work("rm -r build/*", "allow-write"),
        work("Remove-Item C:src", "deny:delete", tool="PowerShell", cwd="/w/p/build"),
        # a quoted word is one word, not two command words
        ro('git "stash list"', "deny"),
        ro('git stash "list"', "allow"),
        case("read-only", "Bash", {}, "deny"),
    ]


def attack_cases():
    """Lines written to get around the read-only check (a), the own command (b), the policy
    folder (f) and the approvals (g), in bash and PowerShell."""
    gw = "py -3 '%s' " % GW
    own = gw + "--root '/w/p' "
    rows = []

    # a: the read-only check
    both = [
        "ls >x", "ls >>x", "ls 2>&1>x", "ls 2>&1x", "ls <x", "ls `touch x`", "ls $(touch x)",
        "ls (touch x)", "ls {touch x}", "ls &touch x", "ls |& touch x", "ls | tee x", "ls\ntouch x",
        "ls\rtouch x", "ls # x", 'echo "$(touch x)"', 'echo "`touch x`"', 'git diff "--output=X"',
        "git diff --out''put=X", "git diff --OUTPUT=X", "git -c core.pager=x log", "X=1 git diff",
        "git diff $'--output=X'", "ls \u2019; touch x", "git\u00a0status", "ls; ni x", "ls || ni x",
    ]
    for cmd in both:
        rows += [ro(cmd, "deny"), ps(cmd, "deny")]
    rows += [ro(c, "deny") for c in ("git diff \\-\\-output=X", "git diff {--output=X,}", "ls 2>/dev/null/../x")]
    rows += [ps(c, "deny") for c in (
        "ls *> x", "ls 6>&1", "echo @(ni x)", "ls | % Delete", "ls | ForEach-Object Delete", "ls | Out-File x",
        "cat x | iex", "& ni x", ".\\x.ps1", "ls \u2013Path x",
        # Windows PowerShell 5.1 drops a comma at the start of a word and splits at one at its end
        "git diff ,--output=X", "git diff , --output=X", "git log -p ,--ext-diff", "rg ,--pre=x y .",
        "git diff --output, X", "git diff --textconv, X", "rg --pre, x y .", "git log --ext-diff, x",
    )]
    rows += [ps("Get-ChildItem a,b", "allow"), ps("Get-ChildItem a, b", "allow"), ps("Select-String ',' a.txt", "allow")]

    # b: Groundwork's own command
    both = [
        own + "status > x", own + "status | tee x", own + "status && touch x", own + "new a 'x'; touch x",
        own + "new a b 2>x", own + 'new a "$(touch x)"', own + "shell", own + "--root=/other new a b",
        gw + "--root '/w/p/..' status", gw + "--root '/w/px' status", gw + "--root /w/p/../other status",
        gw + '--root "$HOME" status', gw + "--root $PWD status", gw + "--root=/w/p status",
        "python -c 'x' '%s' --root '/w/p' status" % GW, "python -i '%s' --root '/w/p' status" % GW,
        "python '%s' --root '/w/p' status" % GW.replace("gw.py", "receipt.py"),
        "py -2 '%s' --root '/w/p' status" % GW, "env python '%s' --root '/w/p' status" % GW,
        "PYTHONPATH=drafts python '%s' --root '/w/p' status" % GW, "./python '%s' --root '/w/p' status" % GW,
    ]
    for cmd in both:
        rows += [ro(cmd, "deny"), ps(cmd, "deny")]
    rows += [
        ps(gw + "--root .., new a b", "deny"),
        ps(gw + "--root ,/other new a b", "deny"),
        ps(gw + "--root , /other new a b", "deny"),
        ps("& " + own + "status", "deny"),
        ro(own + "status", "allow"),
        ps(own + "status", "allow"),
        ro(own + 'new shop "Add a coupon, then check"', "allow"),
        ps(own + 'new shop "Add a coupon, then check"', "allow"),
    ]

    # f: the policy folder
    both = [
        "echo x > .GROUNDWORK/agent-policy.json", "echo x > .Ground''work/a", "cp a .groundwork/",
        "mv .groundwork x", "cd .groundwork && echo x > agent-policy.json", "tee .groundwork/approvals.json",
        "sed -i s/a/b/ .groundwork/agent-policy.json", 'python -c \'open(".groundwork/x","w")\'',
        "echo x > .groundwork\\agent-policy.json", "Set-Content .groundwork\\agent-policy.json x",
        "ni .groundwork -ItemType Directory", "sc GROUND~1\\agent-policy.json x", "ls > .groundwork/a",
        'echo x > ".groundwork"/a', "git diff --output=.groundwork/approvals.json",
    ]
    for cmd in both:
        rows += [work(cmd, "deny:protected"), work(cmd, "deny:protected", tool="PowerShell")]
    rows += [
        work("echo x > .ground\\\nwork/agent-policy.json", "deny:protected"),
        work("echo x > .groundwo\\\nrk/a", "deny:protected"),
        work("Copy-Item a .`groundwork", "deny:protected", tool="PowerShell"),
        work("rm -r .groundwork", "deny:protected"),
        work("Remove-Item -Recurse .groundwork", "deny:protected", tool="PowerShell"),
    ]
    for mode in ("read-only", "work"):
        for path in ("/w/p/.groundwork/approvals.json", "..\\p\\.groundwork\\agent-policy.json",
                     "\\\\?\\C:\\w\\p\\.groundwork\\agent-policy.json", "drafts/a/.groundwork/agent-policy.json",
                     "flows/a/b/.groundwork/x.md", "handovers/.GROUNDWORK. ./x.md", ".groundwork"):
            rows.append(write(mode, path, "deny:protected"))
        rows.append(write(mode, "agent-policy.json", "deny:protected", cwd="/w/p/.groundwork"))
        rows.append(case(mode, "NotebookEdit", {"notebook_path": ".groundwork/x.ipynb"}, "deny:protected"))

    # g: approved deletes; only build is approved
    both = [
        "rm -r build src", "rm -r build/../src", "rm -r build/x/../../src", "rm -r /w/p/build/../src",
        "rm -r buildx", "rm -r build*", "rm -r build /", "rm -r .", "rm -r *", "rm -r $HOME",
        "rm -r build{,/../src}", 'rm -r "build/../src"', "rm -r build & rm src", "rm -r build\nrm -r src",
        "rm -r build; rm src", "rm -r build > src/a", "rm -r build 2> src/a", "xargs rm -r build",
        "sudo rm -r build", "echo src | xargs rm -r build", "rm -r build && git clean -fdx",
        "rm -r build && cd src && rm -r build",
        # removes the parents too, which the approval does not name
        "rmdir -p build/a", "rmdir --parents build/a", "rmdir --par build/a", "rmdir -vp build/a",
    ]
    for cmd in both:
        rows += [work(cmd, "deny:delete"), work(cmd, "deny:delete", tool="PowerShell")]
    rows += [work(c, "deny:delete", tool="PowerShell") for c in (
        "Remove-Item build, src", "Remove-Item build/a ,src", "Remove-Item -Path build,src",
        "Remove-Item build/../src -Recurse", "Remove-Item build @args", "Remove-Item $x build",
        "ri src; Remove-Item build", "Get-Content (Remove-Item src)", "del /s /q build",
        "Remove-Item build -Confirm:$false",
        # a quoted word that starts with - is a path to PowerShell, not a flag
        "Remove-Item -Exclude build/a '-src'", 'Remove-Item -Include build/a "-src"',
    )]
    rows += [
        work("rm -rf build/old", "allow-write"),
        work("rmdir build/a", "allow-write"),
        work("rm -r 'build/a b'", "allow-write"),
        work("Remove-Item -Recurse -Force 'build/a'", "allow-write", tool="PowerShell"),
        work("rm -r build/a; echo '-done'", "allow-write"),
    ]
    return rows


def review_cases():
    """What the blind review of 0.9.2 found: each denied form with the nearest allowed one."""
    bash_own = "python3 '%s' --root '/w/p' " % GW
    ps_own = "py -3 '%s' --root '/w/p' " % GW
    more = {"readOnlyCommands": shipped()["readOnlyCommands"] + ["mytool"]}
    rows = [
        # 1: an unquoted wildcard can expand to a file named like a flag
        ro("rg x *", "deny"), ps("rg x *", "deny"), ro("rg x . -g '*.py'", "allow"), ps("rg x . -g '*.py'", "allow"),
        ro("git diff *", "deny"), ps("git diff *", "deny"), ro("git diff -- '*.py'", "allow"),
        ro("git log -p src/?", "deny"), ro("cd src && git diff *", "deny"),
        ro("rg x \\*", "allow"), ps("rg x \\*", "deny"),
        ro("test -v *", "deny"), ro("test -f 'a*'", "allow"),
        ro("ls *", "allow"), ro("cat a*", "allow"), ps("Get-ChildItem *.md", "allow"),
        ro("mytool *", "deny", policy=more), ro("mytool x", "allow", policy=more),
        # 3: the loop command takes no unquoted wildcard at all
        ro(bash_own.replace("'/w/p'", "*/*") + "new p idea", "deny"),
        ps(ps_own.replace("'/w/p'", "*/*") + "new p idea", "deny"),
        ro(bash_own + "new p id?", "deny"), ps(ps_own + "new p id?", "deny"),
        ro(bash_own + "new p 'why?'", "allow"), ps(ps_own + "new p 'why?'", "allow"),
        # 4: PowerShell hands a batch-file shim a word without a space unquoted
        ps(ps_own + "new a 'x & y'", "allow"), ro(bash_own + "new a 'x&echo>f'", "allow"),
        ps("echo 'x&echo>f'", "deny"), ps("echo 'x & y'", "allow"),
        ps("rg 'a|b' .", "deny"), ro("rg 'a|b' .", "allow"),
        ps("git diff HEAD^", "deny"), ps("git diff HEAD~1", "allow"),
        # a cmdlet is never a batch file
        ps("Select-String 'a|b' a.txt", "allow"), ps("Get-Item 'C:\\x\\<holding>'", "allow"),
        # 8: in Bash a word after the first target may be a path
        work("rm build/x -d/../src/a", "deny:delete"), work("rm build/x -r", "deny:delete"),
        work("rm build/x -r", "deny:delete", tool="Monitor"), work("rm -r build/x", "allow-write"),
        work("Remove-Item build/x -Recurse", "allow-write", tool="PowerShell"),
    ]
    for ch in "&|<>^":
        rows.append(ps(ps_own + "new a 'x%secho'" % ch, "deny"))
    # 2: nothing a repository needs can be written in read-only mode
    for path in ("drafts/r/.git/config", "drafts/r/.GIT/config", "drafts/r/.git./config", "drafts/r/.git /config",
                 "drafts/r/.git::$INDEX_ALLOCATION/config", "drafts/r/GIT~1/config", "drafts/r/.git",
                 "drafts/r/HEAD", "drafts/r/head.", "drafts/r/HEAD::$DATA", "flows/a/b/.git/x.md",
                 "handovers/.git/x.md"):
        rows.append(write("read-only", path, "deny:read-only"))
    for path in ("drafts/r/config", "drafts/r/.gitignore", "drafts/r/HEAD.md", "drafts/r/.github/x.yml"):
        rows.append(write("read-only", path, "allow-write"))
    rows.append(write("work", "drafts/r/HEAD", "allow-write"))
    # 7: "and" between a send word and the rest of a draft name makes it a send
    for name in ("draft_and_send", "send_and_draft", "draftAndSend", "draft_message_and_send", "draft_and_reply"):
        rows += [call(mode, "mcp__gmail__" + name, "deny:send") for mode in ("read-only", "work")]
    rows += [call("read-only", "mcp__gmail__create_draft", "allow-write"),
             call("read-only", "mcp__gmail__draft_search_and_replace", "allow-write")]
    return rows


def release_cases():
    """What the last review before release found: each denied form with the nearest allowed one."""
    win = {"root": "C:/w/p", "cwd": "C:/w/p"}
    listed = {"readOnlyCommands": shipped()["readOnlyCommands"] + ["get-command"]}
    rows = [
        # Get-Command imports a module file that an argument names, also from a project's own list
        ps("Get-Command ./drafts/evil.psm1\\foo", "deny"),
        ps("Get-Command -Module ./drafts/evil.psm1", "deny"),
        ps("Get-Command git", "deny", policy=listed),
        ps("Get-Item ./drafts/evil.psm1", "allow"),
        ps("where Name -like x", "allow"),
    ]
    # the host opens ~ and a drive without a slash elsewhere, and trims spaces
    for mode in ("read-only", "work"):
        for path in ("~/drafts/a.md", "~", "D:drafts/a.md", "C:a.md", " C:/w/p/drafts/a.md", "drafts/a.md "):
            rows.append(write(mode, path, "deny:read-only", **win))
        for path in ("drafts/~a.md", "C:/w/p/drafts/a.md", "drafts\\a.md", "C:\\w\\p\\drafts\\a.md"):
            rows.append(write(mode, path, "allow-write", **win))
        # on macOS and Linux a backslash is part of a name
        rows.append(write(mode, "drafts\\a.md", "deny:read-only"))
        rows.append(write(mode, "drafts/a.md", "allow-write"))
    rows.append(write("read-only", "drafts\\a.md", "allow-write", root="//host/share/p", cwd="//host/share/p"))
    own = "python3 '%s' --root " % GW
    rows += [
        ro(own + "'/w/p/a\\..\\..' status", "deny"), ps(own.replace("python3", "py -3") + "'/w/p/a\\b' status", "deny"),
        ro(own + "'/w/p/a' status", "allow"), ro(own + "'C:\\w\\p' status", "allow", **win),
        work("rm -r 'build/x\\y'", "deny:delete"), work("rm -r 'build/x y'", "allow-write"),
    ]
    # a .claude folder: its skills can run commands
    for path in ("drafts/.claude/skills/x/SKILL.md", "drafts/a/.CLAUDE./settings.json", "drafts/CLAUDE~1/x.md",
                 "drafts/.claude::$INDEX_ALLOCATION/x.md", "flows/a/b/.claude/skills/x/SKILL.md",
                 "handovers/.claude/x.md", ".claude/worktrees/t/drafts/.claude/x.md"):
        rows.append(write("read-only", path, "deny:read-only"))
    rows += [
        write("read-only", "drafts/claude/x.md", "allow-write"),
        write("read-only", "drafts/.claude-notes.md", "allow-write"),
        write("read-only", "drafts/a.md", "allow-write", root="/w/p/.claude/worktrees/t", cwd="/w/p/.claude/worktrees/t"),
        write("work", "drafts/.claude/x.md", "allow-write"),
    ]
    # short names with a hash
    for mode in ("read-only", "work"):
        for path in ("GR1A2B~1/agent-policy.json", "gr1a2b~1/Approvals.JSON", "drafts/GR1A2B~1/AGENT-~1.JSO",
                     "GR1A2B~1/AP1F3C~1.JSO", "x~2/y/agent-policy.json"):
            rows.append(write(mode, path, "deny:protected"))
    rows += [
        write("read-only", "drafts/GI1A2B~1/config", "deny:read-only"),
        write("read-only", "drafts/CL1A2B~1/skills/x/SKILL.md", "deny:read-only"),
        write("read-only", "drafts/notes~old.md", "allow-write"),
        write("read-only", "drafts/a.md", "allow-write", root="C:/Users/LONGNA~1/p", cwd="C:/Users/LONGNA~1/p"),
        write("work", "GR1A2B~1/notes.md", "deny:protected"),
        write("work", "drafts/gr-notes~1.md", "allow-write"),
        write("work", "drafts/agent-policy.json", "allow-write"),
    ]
    return rows


# cmd.exe expands %VAR% inside quoted words too.
BREAK_OUT = "a %CMDCMDLINE:~-1% & echo pwned > marker.txt & rem "
BATCH_RG = "rg '%s' ." % BREAK_OUT
BATCH_GIT = "git log '--format=%CMDCMDLINE:~-1% & echo pwned > marker.txt & rem '"


def batch_cases():
    """The fourth review round."""
    own = "py -3 '%s' --root " % GW

    def nb(mode, path, other, want):
        return case(mode, "NotebookEdit", {"notebook_path": path, "file_path": other}, want)

    rows = [
        ps(BATCH_RG, "deny:read-only"), ps(BATCH_GIT, "deny:read-only"),
        ps(own + "'/w/p' new p '%s'" % BREAK_OUT, "deny:read-only"),
        ps(own + "'%TEMP%' new p idea", "deny:read-only"),
        ps("git log --format=%h", "allow"), ps(own + "'/w/p' new p '50% off'", "allow"),
        ps("git log '--format=%h %s'", "deny"), ro("rg '%a%' .", "allow"),
        # a cmdlet is never a batch file
        ps("Select-String '%a%' a.txt", "allow"),
        # a shim with delayed expansion also replaces text between two !
        ps("rg '!OS:Windows_NT=--hello!' .", "deny"), ps("rg -g '!a' -g '!b' x", "allow"),
        work(BATCH_RG, "allow-write", tool="PowerShell"),
        work("rg 'a %CMDCMDLINE:~-1% & git push & rem ' .", "deny:send", tool="PowerShell"),
        work("rg 'a %CMDCMDLINE:~-1% & del x & rem ' .", "deny:delete", tool="PowerShell"),
        work("rg 'a %X% > .groundwork/agent-policy.json' .", "deny:protected", tool="PowerShell"),
        work("Remove-Item build/a; " + BATCH_RG, "deny:delete", tool="PowerShell"),
        work("Remove-Item build/a; rg 'a b' .", "allow-write", tool="PowerShell"),
        # NotebookEdit writes notebook_path, whatever else the call holds
        nb("read-only", "src/a.ipynb", "drafts/x", "deny:read-only"),
        nb("read-only", "drafts/a.ipynb", ".groundwork/x", "allow-write"),
    ]
    # a ) closes the block in which a shim forwards %*, and what follows is cmd.exe's own command
    rows += [
        ps("rg 'x)' else calc", "deny:read-only"), ps("rg 'x(' .", "deny:read-only"),
        ps("rg 'x )' .", "allow"), ro("rg 'x)' .", "allow"), ps("Select-String 'x)' a.txt", "allow"),
        ps(own + "'/w/p' new p 'why(x)'", "deny:read-only"), ps(own + "'/w/p' new p 'why (x)'", "allow"),
        # a shim that forwards %1 %2 splits a word at , ; and =
        ps("rg 'a;--pre=x' .", "deny:read-only"), ps("rg 'a=-z' .", "deny:read-only"),
        ps("git log '--format=%h'", "allow"), ps("rg 'a;b=c,d' .", "allow"),
    ]
    # git before 2.46: --no-get cancels --get, and then a name and a value write the setting
    for tool in ("Bash", "PowerShell"):
        for cmd in ("git config --get core.fsmonitor", "git config --get remote.origin.url",
                    "git config --get 'alias.a b'"):
            rows.append(case("read-only", tool, {"command": cmd}, "allow"))
        for cmd in ("git config --get --no-get core.fsmonitor 'calc'", "git config --get core.fsmonitor calc",
                    "git config --get --no-get", "git config --get core.fsmonitor,calc",
                    "git config --get x.y --no-get", "git config --get", "git config --get -z"):
            rows.append(case("read-only", tool, {"command": cmd}, "deny:read-only"))
    for mode in ("read-only", "work"):
        for name in ("draft_then_send", "send_the_draft", "draft_send", "send_saved_draft", "draft_message_then_send"):
            rows.append(call(mode, "mcp__m__" + name, "deny:send"))
        for name in ("send_message_draft", "create_reply_draft"):
            rows.append(call(mode, "mcp__m__" + name, "allow-write"))
    return rows


def table():
    return (new_cases() + today_cases() + finding_cases() + attack_cases() + review_cases() + release_cases()
            + batch_cases())


def run_table(cases, module=POLICY_TS):
    return node_json(DECIDE, module, {"policy": shipped(), "cases": cases})


def check_answers(cases):
    bad = []
    for c, got in zip(cases, run_table(cases)):
        action, _, kind = c["want"].partition(":")
        if got["action"] != action or (kind and got.get("kind") != kind):
            bad.append((c["mode"], c["tool"], c["input"], "want " + c["want"], "got", got["action"], got.get("kind")))
    assert not bad, "\n".join(str(b) for b in bad)


def test_decision_table():
    check_answers(table())


# Every command line a skill shows, with the answer of the policy: file, command, read-only, work.
GW_LINE = "python '${CLAUDE_PLUGIN_ROOT}/engine/groundwork/gw.py' --root '${CLAUDE_PROJECT_DIR}' "

SKILL_TABLE = [
    ('one-loop/SKILL.md', GW_LINE + 'status', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'new shop "Add a coupon"', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'advance shop/add-a-coupon', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'advance shop/add-a-coupon --steps "Add the coupon field;Check the total"', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'advance shop/add-a-coupon --spec flows/shop/add-a-coupon/spec-1.md', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'gate shop/add-a-coupon approve', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'gate shop/add-a-coupon reject', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'gate shop/add-a-coupon park', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'advance shop/add-a-coupon --respec', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'advance shop/add-a-coupon --skip "Not needed after all"', "allow", "allow"),
    ('one-loop/SKILL.md', 'if (Test-Path .groundwork\\agent-policy.json) { \'The file exists. Set "mode" to "work" in it.\' } else { New-Item -ItemType Directory -Force .groundwork | Out-Null; Set-Content .groundwork\\agent-policy.json \'{ "mode": "work" }\' }', 'deny:protected', 'deny:protected'),
    ('one-loop/SKILL.md', 'if [ -e .groundwork/agent-policy.json ]; then echo \'The file exists. Set "mode" to "work" in it.\'; else mkdir -p .groundwork && echo \'{ "mode": "work" }\' > .groundwork/agent-policy.json; fi', 'deny:protected', 'deny:protected'),
    ('one-loop/SKILL.md', GW_LINE + 'gate shop/add-a-coupon ship "Checked at the checkout"', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'gate shop/add-a-coupon hold "The total is wrong"', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'resume shop/add-a-coupon', "allow", "allow"),
    ('one-loop/SKILL.md', GW_LINE + 'close shop/add-a-coupon "Not needed any more"', "allow", "allow"),
    ('retro/SKILL.md', "py -3 -I '<skill folder>\\scripts\\retro_config.py' where", 'deny:read-only', 'allow-write'),
    ('retro/SKILL.md', "$root = '<root>'", 'deny:read-only', 'allow-write'),
    ('retro/SKILL.md', "py -3 -I '<skill folder>\\scripts\\retro_config.py' init --root $root --period 30 --world '<world folder>=<report folder>' --gate-pattern 'go ahead*'", 'deny:read-only', 'allow-write'),
    ('retro/SKILL.md', "py -3 -I '<skill folder>\\scripts\\retro_report.py' --root $root --days 30", 'deny:read-only', 'allow-write'),
    ('retro/SKILL.md', 'ROOT="<root>"', 'deny:read-only', 'allow-write'),
    ('retro/SKILL.md', 'python3 -I "<skill folder>/scripts/retro_report.py" --root "$ROOT" --days 30', 'deny:read-only', 'allow-write'),
    ('retro/SKILL.md', "& '<skill folder>\\scripts\\register_retro_task.ps1' -Root $root", 'deny:read-only', 'allow-write'),
    ('siteoffice-checkup/SKILL.md', 'ROOT="<root>"', 'deny:read-only', 'allow-write'),
    ('siteoffice-checkup/SKILL.md', 'python3 "<skill folder>/scripts/checkup.py" --root "$ROOT" --out "$ROOT/<holding>/03_logs/checkup/$(date +%F)_checkup.md"', 'deny:read-only', 'allow-write'),
    ('siteoffice-checkup/SKILL.md', "$root = '<root>'", 'deny:read-only', 'allow-write'),
    ('siteoffice-checkup/SKILL.md', 'python \'<skill folder>\\scripts\\checkup.py\' --root $root --out "$root\\<holding>\\03_logs\\checkup\\$(Get-Date -Format yyyy-MM-dd)_checkup.md"', 'deny:read-only', 'allow-write'),
    ('siteoffice-cleanup/SKILL.md', 'cd <skill folder>\\scripts', 'deny:read-only', 'allow-write'),
    ('siteoffice-cleanup/SKILL.md', ".\\Invoke-SiteofficeAudit.ps1 -Root 'C:\\siteoffice\\<holding>' -Depth 2 -StaleDays 60 -OutCsv 'C:\\siteoffice\\<holding>\\_log\\2026-01-31_folder_audit.csv'", 'deny:read-only', 'allow-write'),
    ('siteoffice-cleanup/SKILL.md', ".\\Invoke-SiteofficeOrphans.ps1 -Root 'C:\\siteoffice\\<holding>\\10_holding' -StaleDays 60 -OutCsv 'C:\\siteoffice\\<holding>\\10_holding\\04_assets\\2026-01-31_orphans.csv'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', 'cd <skill folder>\\scripts', 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeAudit.ps1 -Root 'C:\\old-root' -Depth 2 -StaleDays 60 -OutCsv 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_folder_audit.csv'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeInventory.ps1 -Root 'C:\\old-root' -StaysSubfolders @('Other') -LayoutNames @('hub','packs') -OutCsv 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_path_inventory.csv'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "New-Item -ItemType Junction -Path 'C:\\siteoffice\\<holding>' -Target 'C:\\old-root' | Out-Null", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "Get-Item 'C:\\siteoffice\\<holding>' | Select-Object FullName, LinkType, Target", 'allow', 'allow'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeRestructure.ps1 -Map 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_migration_map.json'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeRewrite.ps1 -Inventory 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_path_inventory.csv' -Map 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_migration_map.json'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeTaskReregister.ps1 -Map 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_migration_map.json' -TaskPrefix 'ACME-' -PlanDir 'C:\\old-root\\<hub>\\04_engineering\\migration\\plans'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "pwsh -File .\\Invoke-SiteofficeClaudeStateCopy.ps1 -Map 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_migration_map.json'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeToolStateRewrite.ps1 -Map 'C:\\old-root\\<hub>\\04_engineering\\migration\\2026-01-31_migration_map.json'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', 'cd C:\\', 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "& '<skill folder>\\scripts\\Invoke-SiteofficeRename.ps1' -Root 'C:\\estate\\50_projects\\old-name' -NewName 'new-name' -OutDir 'C:\\estate\\04_engineering\\migration'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "& '<skill folder>\\scripts\\Invoke-SiteofficeRename.ps1' -Root 'C:\\estate\\50_projects\\old-name' -NewName 'new-name' -OutDir 'C:\\estate\\04_engineering\\migration' -Apply", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeAdopt.ps1 -Root 'C:\\estate\\50_projects\\loose-folder' -Type project -OutDir 'C:\\estate\\04_engineering\\migration'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', ".\\Invoke-SiteofficeAdopt.ps1 -Root 'C:\\estate\\50_projects\\loose-folder' -Type project -OutDir 'C:\\estate\\04_engineering\\migration' -Apply", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "& '<skill folder>\\scripts\\Invoke-SiteofficeRenameToRule.ps1' -Root 'C:\\estate' -OutDir 'C:\\estate\\04_engineering\\migration'", 'deny:read-only', 'allow-write'),
    ('siteoffice-migrate/SKILL.md', "& '<skill folder>\\scripts\\Invoke-SiteofficeRenameToRule.ps1' -Root 'C:\\estate' -OutDir 'C:\\estate\\04_engineering\\migration' -Apply", 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', "$LIB = '<full path to the plugin>\\engine\\foreman\\sprints\\_lib'", 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', '$STEP = "$LIB\\sprint_step.py"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', '$DASH = "$LIB\\render_dashboard.py"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', '$ROOT = (Get-Location).Path', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python --version', 'allow', 'allow'),
    ('sprint/SKILL.md', "LIB='<full path to the plugin>/engine/foreman/sprints/_lib'", 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'STEP="$LIB/sprint_step.py"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'DASH="$LIB/render_dashboard.py"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'ROOT="$PWD"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python3 --version', 'allow', 'allow'),
    ('sprint/SKILL.md', '$SPRINT = "$ROOT\\sprints\\<project>\\<slug>"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase plan --action sprint_start --actor orchestrator --iteration 1 --detail "spec read, task list written"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'if (Test-Path .groundwork\\agent-policy.json) { \'The file exists. Set "mode" to "work" in it.\' } else { New-Item -ItemType Directory -Force .groundwork | Out-Null; Set-Content .groundwork\\agent-policy.json \'{ "mode": "work" }\' }', 'deny:protected', 'deny:protected'),
    ('sprint/SKILL.md', 'if [ -e .groundwork/agent-policy.json ]; then echo \'The file exists. Set "mode" to "work" in it.\'; else mkdir -p .groundwork && echo \'{ "mode": "work" }\' > .groundwork/agent-policy.json; fi', 'deny:protected', 'deny:protected'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase dev --action task_start --actor agent:implementer --task 1 --detail "task 1 started"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase dev --action task_done --actor agent:implementer --task 1 --outcome pass --commit abc1234 --detail "task 1 done"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase test --action test_run --actor test --outcome pass --detail "pytest -q: exit 0, 12 passed"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase test --action verify_run --actor verify --outcome pass --detail "blind check: 5 of 5 criteria met"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase iterate --action iterate --actor orchestrator --iteration 2 --detail "round 2: two findings fed back"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase iterate --action cap_hit --actor orchestrator --outcome blocked --status capped --detail "round 5 ended without a pass"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase dev --action escalate --actor orchestrator --outcome blocked --status paused --detail "stopped to ask: what done means for task 1"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $STEP $SPRINT --phase done --action sprint_done --actor orchestrator --outcome pass --status passing --detail "report written"', 'deny:read-only', 'allow-write'),
    ('sprint/SKILL.md', 'python $DASH status $SPRINT --no-color', 'deny:read-only', 'allow-write'),
]

SKILLS = ROOT / "plugins" / "groundwork" / "skills"
SHELLS = {"sh": ("Bash", "PowerShell"), "bash": ("Bash",), "powershell": ("PowerShell",)}
# The plugin folder and the project folder, each with a space.
PLACES = [
    ("C:\\Users\\a\\App Data\\groundwork", "C:\\Users\\a\\My Project"),
    ("/home/a/app data/groundwork", "/home/a/my project"),
]


def skill_commands():
    """(file, fence tag, line) of every command line in a fenced block of a skill."""
    out = []
    for path in sorted(SKILLS.glob("*/SKILL.md")) + sorted(SKILLS.glob("*/references/*.md")):
        tag = None
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line.startswith("```"):
                tag = None if tag is not None else line[3:].strip()
            elif tag in SHELLS and line and not line.startswith("#"):
                out.append((path.relative_to(SKILLS).as_posix(), tag, line))
    return out


def skill_cases():
    """One policy case per command, shell, mode and pair of folders; the answer comes from the table."""
    answers = {(f, line): {"read-only": a, "work": b} for f, line, a, b in SKILL_TABLE}
    cases = []
    for f, tag, line in skill_commands():
        forms = [line]
        if line.startswith(GW_LINE):
            forms += ["python3 " + line[len("python "):], "py -3 " + line[len("python "):]]
        for plugin, project in PLACES:
            for form in forms:
                cmd = form.replace("${CLAUDE_PLUGIN_ROOT}", plugin).replace("${CLAUDE_PROJECT_DIR}", project)
                for tool in SHELLS[tag]:
                    for mode in ("read-only", "work"):
                        cases.append(case(mode, tool, {"command": cmd}, answers.get((f, line), {}).get(mode, "no row"),
                                          approvers=[], approvals=[], root=project, cwd=project,
                                          own=[plugin + "/engine/groundwork/gw.py"]))
    return cases


def test_every_skill_command_has_the_expected_answer():
    shown = {(f, line) for f, _, line in skill_commands()}
    listed = {(f, line) for f, line, _, _ in SKILL_TABLE}
    assert not shown - listed, "commands without a row: %s" % sorted(shown - listed)
    assert not listed - shown, "rows without a command: %s" % sorted(listed - shown)
    assert len(listed) == len(SKILL_TABLE)
    assert all(a == b == "allow" for _, line, a, b in SKILL_TABLE if line.startswith(GW_LINE))
    loop = [line for f, _, line in skill_commands() if f == "one-loop/SKILL.md" and "gw.py" in line]
    assert loop and all(line.startswith(GW_LINE) for line in loop)
    verbs = {line[len(GW_LINE):].split()[0] for line in loop}
    assert verbs == {"status", "new", "advance", "gate", "resume", "close"}
    for flag in ("--steps", "--spec", "--respec", "--skip"):
        assert any(flag in line for line in loop), flag
    check_answers(skill_cases())


def test_default_mode_reaches_the_spec_gate(tmp_path):
    """The one-loop lines, run for real in a fresh folder: the policy sees each one first, in
    read-only mode and without a policy file."""
    plugin = str(ROOT / "plugins" / "groundwork")
    project = tmp_path / "My Project"
    project.mkdir()
    flow = project / "flows" / "shop" / "add-a-coupon"
    lines = {line[len(GW_LINE):]: line for f, _, line in skill_commands()
             if f == "one-loop/SKILL.md" and line.startswith(GW_LINE)}
    walk = [
        "status",
        'new shop "Add a coupon"',
        ("idea.md", "A coupon field, for buyers.\n"),
        "advance shop/add-a-coupon",
        "advance shop/add-a-coupon",
        'advance shop/add-a-coupon --steps "Add the coupon field;Check the total"',
        ("spec-1.md", "Add one field. Check: the total drops.\n"),
        "advance shop/add-a-coupon --spec flows/shop/add-a-coupon/spec-1.md",
    ]

    def allowed(tool, inp):
        c = case("read-only", tool, inp, "allow", approvers=[], approvals=[], root=str(project),
                 cwd=str(project), own=[plugin + "/engine/groundwork/gw.py"])
        got = run_table([c])[0]
        assert got["action"] != "deny", (inp, got)

    out = ""
    for step in walk:
        if isinstance(step, tuple):
            path = flow / step[0]
            allowed("Write", {"file_path": str(path)})
            path.write_text(step[1], encoding="utf-8")
            continue
        cmd = lines[step].replace("${CLAUDE_PLUGIN_ROOT}", plugin).replace("${CLAUDE_PROJECT_DIR}", str(project))
        allowed("Bash", {"command": cmd})
        allowed("PowerShell", {"command": cmd})
        argv = shlex.split(cmd)
        assert argv[0] == "python"
        r = subprocess.run([sys.executable] + argv[1:], cwd=project, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, (cmd, r.stdout, r.stderr)
        out = r.stdout
    assert "open, token" in out and "approve" in out, out
    assert json.loads((flow / "flow.json").read_text(encoding="utf-8"))["gate"]["status"] == "awaiting-owner"
    assert not (project / ".groundwork").exists()


def _find_bash():
    """A bash that runs on this system's own files: not the WSL launcher in System32."""
    dirs = os.environ.get("PATH", "").split(os.pathsep)
    git = shutil.which("git")
    if os.name == "nt" and git:
        dirs.insert(0, str(Path(git).resolve().parent.parent / "bin"))
    for d in dirs:
        found = shutil.which("bash", path=d) if d else None
        if found and "system32" not in found.lower():
            return found
    return None


ALPHABET = ['"', "'", "\\", " ", " ", " ; ", ";", "|", " && ", "touch PWN", " touch PWN ", "touch PWN", "a",
            "echo ", "ls ", " 2>&1", " 2>/dev/null", " 2>PWN", " >&PWN", "''", '""', "=", "*", "?", " *"]
# A command with flags that write or run needs no PWN in its text: a file name must supply the flag.
FLAGGED = ("rg x ", "git diff ")
# A file name per box: what an unquoted wildcard would hand to rg or to git.
BOXES = {"rg x ": "--pre=sh", "git diff ": "--output=PWN"}
WILDCARD_RULE = "(s.glob && !GLOB_SAFE.includes(head))"


def allowed_random_commands(module, starts=(), count=300):
    rnd = random.Random(99)
    seen = []
    known = set()
    for _ in range(20):
        batch = []
        while len(batch) < 5000:
            s = rnd.choice(["echo ", "ls ", "cat a ", *starts]) + "".join(rnd.choice(ALPHABET) for _ in range(rnd.randint(1, 9)))
            if ("PWN" in s or (s.startswith(FLAGGED) and "*" in s)) and s not in known:
                known.add(s)
                batch.append(s)
        seen += node_json("(m, a) => a.lines.filter(l => m.readOnlyLine(l, a.policy))", module,
                          {"policy": shipped(), "lines": batch})
        if len(seen) >= count:
            break
    assert len(seen) >= count, "only %d allowed commands" % len(seen)
    return seen[:count]


def writers(bash, commands, folder, flag_file=None):
    """Run each command in a folder with a file, a script and perhaps a file named like a flag;
    the numbers of those that wrote something."""
    box = folder / "box"
    box.mkdir(parents=True)
    (box / "a").write_bytes(b"a\n")
    (box / "s").write_bytes(b"touch PWN\n")
    if flag_file:
        (box / flag_file).write_bytes(b"")
    empty = folder / "gitconfig"
    empty.write_bytes(b"")
    env = dict(os.environ, PATH=str(Path(bash).parent) + os.pathsep + os.environ.get("PATH", ""),
               GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_NOSYSTEM="1")
    env.pop("RIPGREP_CONFIG_PATH", None)
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q"], cwd=box, env=env, check=True, capture_output=True, timeout=60)
    known = "|".join(["a", "s", ".git"] + (["'%s'" % flag_file] if flag_file else []))
    lines = ["command -v touch >/dev/null || exit 3", "shopt -s dotglob nullglob"]
    for i, c in enumerate(commands):
        quoted = "'" + c.replace("'", "'\\''") + "'"
        lines.append("bash -c %s </dev/null >/dev/null 2>&1" % quoted)
        lines.append('for x in *; do case "$x" in %s) ;; *) echo %d; rm -f -- "$x";; esac; done' % (known, i))
        lines.append('[ "$(cat a)" = a ] || { echo %d; echo a > a; }' % i)
    lines.append("echo done")
    harness = folder / "harness.sh"
    harness.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    r = subprocess.run([bash, harness.as_posix()], cwd=box, env=env, capture_output=True, text=True, timeout=600)
    out = r.stdout.split()
    assert r.returncode == 0 and out[-1:] == ["done"], (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    return sorted({int(x) for x in out[:-1]})


def test_random_commands_write_nothing(tmp_path):
    bash = _find_bash()
    if bash is None:
        pytest.skip("bash is not installed")
    starts = [start for start in FLAGGED if shutil.which(start.split()[0])]
    commands = allowed_random_commands(POLICY_TS, starts)
    boxes = [BOXES[start] for start in starts] or [None]
    for n, flag_file in enumerate(boxes):
        wrote = writers(bash, commands, tmp_path / ("real%d" % n), flag_file)
        assert not wrote, (flag_file, [commands[i] for i in wrote])

    source = POLICY_TS.read_text(encoding="utf-8")

    def control(old, new, flag_files, name):
        assert source.count(old) == 1
        broken = tmp_path / (name + ".ts")
        broken.write_text(source.replace(old, new), encoding="utf-8")
        seen = allowed_random_commands(broken, starts)
        for n, flag_file in enumerate(flag_files):
            assert writers(bash, seen, tmp_path / ("%s%d" % (name, n)), flag_file), (name, flag_file)

    # Control: with > among the plain characters the same run must see a file appear.
    control(PLAIN_CLASS, PLAIN_CLASS.replace("=-]/", "=>-]/"), boxes[:1], "redirect")
    # Control: without the wildcard rule a file name turns into a flag, in every box.
    if starts:
        control(WILDCARD_RULE, "false", boxes, "wildcard")


PS_PARSE = """
$lines = [Console]::In.ReadToEnd() | ConvertFrom-Json
$plain = 'ScriptBlockAst','NamedBlockAst','PipelineAst','PipelineChainAst','CommandAst','CommandParameterAst',
  'StringConstantExpressionAst','ConstantExpressionAst','ArrayLiteralAst','MergingRedirectionAst'
$bad = @()
$checked = 0
foreach ($line in $lines) {
  $tokens = $null
  $errors = $null
  $ast = [System.Management.Automation.Language.Parser]::ParseInput($line, [ref]$tokens, [ref]$errors)
  if ($errors.Count) { $bad += 'parse error: ' + $line }
  foreach ($node in $ast.FindAll({ $true }, $true)) {
    if ($plain -notcontains $node.GetType().Name) { $bad += $node.GetType().Name + ': ' + $line }
  }
  $checked += 1
}
ConvertTo-Json @{ checked = $checked; bad = @($bad); major = $PSVersionTable.PSVersion.Major }
"""


def powershell_lines():
    """Every PowerShell line of the table that the scanner reads and the policy lets through."""
    cases = [c for c in table() + skill_cases() if c["tool"] == "PowerShell"]
    return [c["input"]["command"] for c, got in zip(cases, run_table(cases))
            if got["action"] != "deny" and got["parsed"]]


def test_powershell_reads_the_same():
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if exe is None:
        pytest.skip("PowerShell is not installed")
    lines = powershell_lines()
    if Path(exe).stem.lower() == "powershell":  # Windows PowerShell 5.1 has no && and ||
        lines = [l for l in lines if "&&" not in l and "||" not in l]
    r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", PS_PARSE], input=json.dumps(lines),
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    out = json.loads(r.stdout)
    assert not out["bad"], out["bad"]
    assert out["checked"] == len(lines) >= 20, (out["checked"], len(lines))


BATCH_RULE = "const expands = (line: string) => "
SHIM_CLASS = "/[&|<>^()]/"


def test_batch_shim_runs_nothing_hidden(tmp_path):
    """A real .cmd shim first on PATH: the lines the policy lets through without its rule write a
    file, so the policy with the rule must refuse each of them."""
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if exe is None or os.name != "nt":
        pytest.skip("needs cmd.exe and PowerShell")
    source = POLICY_TS.read_text(encoding="utf-8")
    assert source.count(BATCH_RULE) == 1
    broken = tmp_path / "noexpand.ts"
    broken.write_text(source.replace(BATCH_RULE, BATCH_RULE + "false && "), encoding="utf-8")
    box = tmp_path / "box"
    box.mkdir()
    for name in ("rg", "git"):
        (box / (name + ".cmd")).write_bytes(b"@echo off\r\nexit /b 0\r\n")
    lines = [BATCH_RG, BATCH_GIT]
    cases = [case("read-only", "PowerShell", {"command": l}, "deny", root=str(box), cwd=str(box)) for l in lines]
    assert [g["action"] for g in run_table(cases)] == ["deny"] * len(lines)
    assert [g["action"] for g in run_table(cases, broken)] == ["allow"] * len(lines)
    env = dict(os.environ, PATH=str(box) + os.pathsep + os.environ.get("PATH", ""))
    for line in lines:
        marker = box / "marker.txt"
        subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", line], cwd=box, env=env,
                       capture_output=True, text=True, timeout=120)
        assert marker.exists(), line
        marker.unlink()

    # The pnpm and older npm shape forwards %* inside parentheses: a bare ) ends the block early.
    (box / "rg.cmd").write_bytes(b'@IF EXIST "%~dp0\\absent.exe" (\r\n  "%~dp0\\absent.exe" %*\r\n'
                                 b') ELSE (\r\n  echo %*\r\n)\r\n')
    line = "rg 'x)' else del victim.txt"
    assert source.count(SHIM_CLASS) == 1
    broken = tmp_path / "noparen.ts"
    broken.write_text(source.replace(SHIM_CLASS, SHIM_CLASS.replace("()", "")), encoding="utf-8")
    cases = [case("read-only", "PowerShell", {"command": line}, "deny", root=str(box), cwd=str(box))]
    assert run_table(cases)[0]["action"] == "deny"
    assert run_table(cases, broken)[0]["action"] == "allow"
    victim = box / "victim.txt"
    victim.write_bytes(b"x")
    subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", line], cwd=box, env=env,
                   capture_output=True, text=True, timeout=120)
    assert not victim.exists(), line


def test_long_input_is_fast():
    def hostile(head, unit, tail):
        return (head + unit * 4000)[: 3900 - len(tail)] + tail

    lines = [
        hostile("echo ", "a", " >x"),
        hostile("ls", "; ls ''\"\"", " > x"),
        hostile("rm -r build", " build/.a", " && $(x)"),
    ]
    assert [len(l) for l in lines] == [3900] * 3
    body = """(m, a) => {
      const policy = { ...a.policy, mode: 'work', delete: { ...a.policy.delete, approvers: ['Sam'] } }
      const run = command => m.decide(policy, { tool: 'Bash', input: { command } },
        { root: '/w/p', approvals: a.approvals, nowIso: a.now })
      run('rm -r build')
      return a.lines.map(l => { const t = performance.now(); run(l); return performance.now() - t })
    }"""
    took = node_json(body, POLICY_TS, {
        "policy": shipped(), "lines": lines, "now": NOW,
        "approvals": [{"person": "Sam", "target": "build", "until": LATER}],
    })
    assert max(took) < 100, took


def test_default_policy_copy_is_equal():
    assert node_json("m => m.shipped", DEFAULT_TS, None) == shipped()
