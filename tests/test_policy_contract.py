"""The agent policy, run for real: node loads plugins/groundwork-mods/hooks/policy/policy.ts.

The tables say what the policy answers. Real bash and the real PowerShell parser then check that
a line the policy calls read-only writes nothing and reads the way the policy read it.
"""
import json
import os
import random
import shutil
import subprocess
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


def table():
    return new_cases() + today_cases() + finding_cases()


def run_table(cases, module=POLICY_TS):
    return node_json(DECIDE, module, {"policy": shipped(), "cases": cases})


def test_decision_table():
    cases = table()
    bad = []
    for c, got in zip(cases, run_table(cases)):
        action, _, kind = c["want"].partition(":")
        if got["action"] != action or (kind and got.get("kind") != kind):
            bad.append((c["mode"], c["tool"], c["input"], "want " + c["want"], "got", got["action"], got.get("kind")))
    assert not bad, "\n".join(str(b) for b in bad)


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
            "echo ", "ls ", " 2>&1", " 2>/dev/null", " 2>PWN", " >&PWN", "''", '""', "=", "*", "?"]


def allowed_random_commands(module, count=300):
    rnd = random.Random(99)
    seen = []
    known = set()
    for _ in range(20):
        batch = []
        while len(batch) < 5000:
            s = rnd.choice(["echo ", "ls ", "cat a "]) + "".join(rnd.choice(ALPHABET) for _ in range(rnd.randint(1, 9)))
            if "PWN" in s and s not in known:
                known.add(s)
                batch.append(s)
        seen += node_json("(m, a) => a.lines.filter(l => m.readOnlyLine(l, a.policy))", module,
                          {"policy": shipped(), "lines": batch})
        if len(seen) >= count:
            break
    assert len(seen) >= count, "only %d allowed commands" % len(seen)
    return seen[:count]


def writers(bash, commands, folder):
    """Run each command in an empty folder; the numbers of those that wrote something."""
    box = folder / "box"
    box.mkdir(parents=True)
    (box / "a").write_bytes(b"a\n")
    lines = ["command -v touch >/dev/null || exit 3", "shopt -s dotglob nullglob"]
    for i, c in enumerate(commands):
        quoted = "'" + c.replace("'", "'\\''") + "'"
        lines.append("bash -c %s </dev/null >/dev/null 2>&1" % quoted)
        lines.append('for x in *; do [ "$x" = a ] || { echo %d; rm -f -- "$x"; }; done' % i)
        lines.append('[ "$(cat a)" = a ] || { echo %d; echo a > a; }' % i)
    lines.append("echo done")
    harness = folder / "harness.sh"
    harness.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    env = dict(os.environ, PATH=str(Path(bash).parent) + os.pathsep + os.environ.get("PATH", ""))
    r = subprocess.run([bash, harness.as_posix()], cwd=box, env=env, capture_output=True, text=True, timeout=600)
    out = r.stdout.split()
    assert r.returncode == 0 and out[-1:] == ["done"], (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    return sorted({int(x) for x in out[:-1]})


def test_random_commands_write_nothing(tmp_path):
    bash = _find_bash()
    if bash is None:
        pytest.skip("bash is not installed")
    commands = allowed_random_commands(POLICY_TS)
    wrote = writers(bash, commands, tmp_path / "real")
    assert not wrote, [commands[i] for i in wrote]

    # Control: with > among the plain characters the same run must see a file appear.
    source = POLICY_TS.read_text(encoding="utf-8")
    assert source.count(PLAIN_CLASS) == 1
    broken = tmp_path / "policy.ts"
    broken.write_text(source.replace(PLAIN_CLASS, PLAIN_CLASS.replace("=-]/", "=>-]/")), encoding="utf-8")
    assert writers(bash, allowed_random_commands(broken), tmp_path / "control")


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
    cases = [c for c in table() if c["tool"] == "PowerShell"]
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
