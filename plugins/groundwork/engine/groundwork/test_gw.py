"""Tests for gw.py and receipt.py: a fresh folder goes idea to close, and receipts appear only
when a change is accepted (ship at the accept gate)."""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gw  # noqa: E402

FLOW = "demo/add-a-login-page"


def run(root, *args):
    return gw.main(["--root", str(root)] + list(args))


def write_spec(root, name="spec.md", text="A login page.\n"):
    path = pathlib.Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def to_accept(root, steps="build the page"):
    """Drive a fresh flow to an open accept gate."""
    assert run(root, "new", "demo", "add a login page") == 0
    run(root, "advance", FLOW)  # idea -> design
    run(root, "advance", FLOW)  # design -> breakdown
    run(root, "advance", FLOW, "--steps", steps)  # execute, grill (no gate)
    write_spec(root)
    run(root, "advance", FLOW, "--spec", str(root / "spec.md"))  # spec opens
    run(root, "gate", FLOW, "approve")
    run(root, "advance", FLOW)  # work step ready
    run(root, "advance", FLOW)  # accept opens


def flow_dir(root):
    return pathlib.Path(root) / "flows" / FLOW


def load(root):
    return json.loads((flow_dir(root) / "flow.json").read_text(encoding="utf-8"))


def test_fresh_folder_goes_idea_to_close_with_a_receipt(tmp_path, capsys):
    to_accept(tmp_path)
    assert load(tmp_path)["gate"]["id"] == "accept"
    assert not (flow_dir(tmp_path) / "receipts").exists()

    run(tmp_path, "gate", FLOW, "ship", "looks right")
    receipts = flow_dir(tmp_path) / "receipts"
    data = json.loads((receipts / "step-01.json").read_text(encoding="utf-8"))
    page = (receipts / "step-01.html").read_text(encoding="utf-8")
    assert data["label"] == "self-issued, not signed"
    assert data["verdict"] == "ship" and data["gate"] == "accept"
    assert data["step_title"] == "build the page" and data["note"] == "looks right"
    assert data["flow_log_sha256"]
    assert "self-issued, not signed" in page and "build the page" in page

    run(tmp_path, "advance", FLOW)  # learn, no gate
    flow = load(tmp_path)
    assert flow["gate"] is None and flow["current_step"]["phase"] == "learn"
    run(tmp_path, "advance", FLOW)  # closed
    flow = load(tmp_path)
    assert flow["stage"] == "closed" and flow["status"] == "closed"


def test_receipt_on_accept(tmp_path):
    for name in ("ship", "hold", "park"):
        root = tmp_path / name
        to_accept(root)
        run(root, "gate", FLOW, name)
    receipts = flow_dir(tmp_path / "ship") / "receipts"
    assert (receipts / "step-01.json").exists() and (receipts / "step-01.html").exists()
    assert not (flow_dir(tmp_path / "hold") / "receipts").exists()
    assert not (flow_dir(tmp_path / "park") / "receipts").exists()


def test_receipt_on_old_g4(tmp_path):
    to_accept(tmp_path)
    fpath = flow_dir(tmp_path) / "flow.json"
    flow = json.loads(fpath.read_text(encoding="utf-8"))
    flow["gate"]["id"] = "G4"
    flow["gate"]["token"] = flow["gate"]["token"].replace("-accept-", "-G4-")
    fpath.write_text(json.dumps(flow, indent=2), encoding="utf-8")
    logpath = flow_dir(tmp_path) / "flow-log.ndjson"
    before = logpath.read_bytes()
    run(tmp_path, "gate", FLOW, "ship")
    receipts = flow_dir(tmp_path) / "receipts"
    assert (receipts / "step-01.json").exists() and (receipts / "step-01.html").exists()
    assert logpath.read_bytes().startswith(before)
    data = json.loads((receipts / "step-01.json").read_text(encoding="utf-8"))
    assert "-G4-" in data["gate_token"]


def test_receipt_page_names_the_gate(tmp_path):
    to_accept(tmp_path)
    run(tmp_path, "gate", FLOW, "ship")
    receipts = flow_dir(tmp_path) / "receipts"
    page = (receipts / "step-01.html").read_text(encoding="utf-8")
    assert "ship at the accept gate" in page and "G4" not in page
    data = json.loads((receipts / "step-01.json").read_text(encoding="utf-8"))
    assert set(data) == {
        "schema", "label", "flow_id", "project", "slug", "idea", "step_index",
        "step_title", "spec_path", "gate", "gate_token", "verdict", "note",
        "surface", "decided_at", "flow_log_lines", "flow_log_sha256",
    }


def test_full_loop_names(tmp_path, capsys):
    run(tmp_path, "new", "demo", "add a login page")
    run(tmp_path, "advance", FLOW)
    run(tmp_path, "advance", FLOW)
    run(tmp_path, "advance", FLOW, "--steps", "a;b")
    assert load(tmp_path)["gate"] is None
    write_spec(tmp_path)
    for _ in range(2):
        run(tmp_path, "advance", FLOW, "--spec", str(tmp_path / "spec.md"))  # spec opens
        run(tmp_path, "gate", FLOW, "approve")
        run(tmp_path, "advance", FLOW)  # work step ready
        run(tmp_path, "advance", FLOW)  # accept opens
        run(tmp_path, "gate", FLOW, "ship")
        run(tmp_path, "advance", FLOW)  # learn, no gate
        flow = load(tmp_path)
        assert flow["gate"] is None and flow["current_step"]["phase"] == "learn"
        run(tmp_path, "advance", FLOW)  # next step grill, or closed
    assert set(re.findall(r"GATE (\S+)", capsys.readouterr().out)) == {"spec", "accept"}
    assert load(tmp_path)["stage"] == "closed"
    receipts = flow_dir(tmp_path) / "receipts"
    assert (receipts / "step-01.json").exists() and (receipts / "step-02.json").exists()


def test_hold_writes_no_receipt(tmp_path):
    to_accept(tmp_path)
    run(tmp_path, "gate", FLOW, "hold", "not yet")
    assert not (flow_dir(tmp_path) / "receipts").exists()


def test_park_and_rejected_gates_write_no_receipt(tmp_path):
    to_accept(tmp_path)
    run(tmp_path, "gate", FLOW, "park")
    assert not (flow_dir(tmp_path) / "receipts").exists()


def test_a_repeated_ship_does_not_write_a_second_receipt(tmp_path):
    to_accept(tmp_path)
    run(tmp_path, "gate", FLOW, "ship")
    first = (flow_dir(tmp_path) / "receipts" / "step-01.json").read_text(encoding="utf-8")
    run(tmp_path, "gate", FLOW, "ship", "again")
    again = (flow_dir(tmp_path) / "receipts" / "step-01.json").read_text(encoding="utf-8")
    assert first == again
    assert sorted(p.name for p in (flow_dir(tmp_path) / "receipts").iterdir()) == [
        "step-01.html", "step-01.json"]


def test_a_verdict_that_does_not_fit_the_gate_is_refused(tmp_path, capsys):
    to_accept(tmp_path)
    assert run(tmp_path, "gate", FLOW, "approve") == 1
    assert "refused" in capsys.readouterr().out
    assert not (flow_dir(tmp_path) / "receipts").exists()


def test_close_by_hand_and_status(tmp_path, capsys):
    assert run(tmp_path, "new", "demo", "add a login page") == 0
    assert run(tmp_path, "close", FLOW, "dropped") == 0
    assert load(tmp_path)["stage"] == "closed"
    run(tmp_path, "status")
    assert "demo/add-a-login-page" in capsys.readouterr().out


def test_close_needs_a_reason_and_is_safe_to_repeat(tmp_path, capsys):
    assert run(tmp_path, "new", "demo", "add a login page") == 0
    assert run(tmp_path, "close", FLOW, "  ") == 1
    assert load(tmp_path)["stage"] == "idea"
    assert run(tmp_path, "close", FLOW, "dropped") == 0
    assert run(tmp_path, "close", FLOW, "dropped") == 0
    assert not (flow_dir(tmp_path) / "receipts").exists()


def test_new_refuses_an_existing_flow(tmp_path, capsys):
    assert run(tmp_path, "new", "demo", "add a login page") == 0
    assert run(tmp_path, "new", "demo", "add a login page") == 1
    assert "already exists" in capsys.readouterr().out


def walk(root, *args, rc=0):
    """One public command: check the exit code, and let the engine validate every stored flow."""
    assert run(root, *args) == rc, args
    for path in pathlib.Path(root).glob("flows/*/*/flow.json"):
        assert gw.fs.validate(json.loads(path.read_text(encoding="utf-8"))) == [], args


def to_grill(root, steps="build the page"):
    """A fresh flow at the first step, before the spec gate, with two spec files."""
    root.mkdir(parents=True, exist_ok=True)
    write_spec(root)
    write_spec(root, "spec-2.md")
    walk(root, "new", "demo", "add a login page")
    walk(root, "advance", FLOW)
    walk(root, "advance", FLOW)
    walk(root, "advance", FLOW, "--steps", steps)


def to_work(root, steps="build the page"):
    to_grill(root, steps)
    walk(root, "advance", FLOW, "--spec", "spec.md")
    walk(root, "gate", FLOW, "approve")
    walk(root, "advance", FLOW)


def log_of(root):
    text = (flow_dir(root) / "flow-log.ndjson").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def finish(root):
    """From the work step: accept, ship, learn, closed."""
    walk(root, "advance", FLOW)
    walk(root, "gate", FLOW, "ship")
    walk(root, "advance", FLOW)
    walk(root, "advance", FLOW)
    assert load(root)["stage"] == "closed"


def refused(root, capsys, *args):
    """A refusal exits 1, says why, and leaves flow.json byte for byte as it was."""
    path = flow_dir(root) / "flow.json"
    before = path.read_bytes()
    capsys.readouterr()
    assert run(root, *args) == 1, args
    out = capsys.readouterr().out
    assert out.startswith("refused: "), out
    assert path.read_bytes() == before, args
    return out


def test_every_verdict_has_a_next_step(tmp_path, capsys):
    root = tmp_path / "approve"
    to_work(root)
    finish(root)

    root = tmp_path / "respec"
    to_grill(root)
    walk(root, "advance", FLOW, "--spec", "spec.md")
    walk(root, "gate", FLOW, "reject")
    out = refused(root, capsys, "advance", FLOW)
    assert "--respec" in out and "--skip" in out
    walk(root, "advance", FLOW, "--respec")
    assert "spec_path" not in load(root) and load(root)["current_step"]["index"] == 0
    assert "--spec" in refused(root, capsys, "advance", FLOW)
    walk(root, "advance", FLOW, "--spec", "spec-2.md")
    walk(root, "gate", FLOW, "approve")
    walk(root, "advance", FLOW)
    finish(root)
    assert "respec" in [e["action"] for e in log_of(root)]

    root = tmp_path / "skip"
    to_grill(root, "a;b")
    walk(root, "advance", FLOW, "--spec", "spec.md")
    walk(root, "gate", FLOW, "reject")
    walk(root, "advance", FLOW, "--skip", "not needed")
    flow = load(root)
    assert flow["steps"][0]["result"] == "skipped" and flow["current_step"]["index"] == 1
    assert "spec_path" not in flow
    walk(root, "advance", FLOW, "--spec", "spec-2.md")
    walk(root, "gate", FLOW, "reject")
    walk(root, "advance", FLOW, "--skip", "not needed either")
    assert load(root)["stage"] == "closed"
    skipped = [e for e in log_of(root) if e["action"] == "step_skipped"]
    assert [e["detail"] for e in skipped] == ["not needed", "not needed either"]

    for between in (True, False):
        root = tmp_path / ("park-spec-%s" % between)
        to_grill(root)
        walk(root, "advance", FLOW, "--spec", "spec.md")
        walk(root, "gate", FLOW, "park")
        if between:
            walk(root, "advance", FLOW)
            assert "resume" in refused(root, capsys, "advance", FLOW)
        walk(root, "resume", FLOW)
        assert load(root)["status"] == "running"
        walk(root, "advance", FLOW, "--spec", "spec.md")
        assert load(root)["gate"]["id"] == "spec"
        walk(root, "gate", FLOW, "approve")
        walk(root, "advance", FLOW)
        finish(root)

        root = tmp_path / ("park-accept-%s" % between)
        to_work(root)
        walk(root, "advance", FLOW)
        walk(root, "gate", FLOW, "park")
        if between:
            walk(root, "advance", FLOW)
        walk(root, "resume", FLOW)
        walk(root, "advance", FLOW)
        assert load(root)["gate"]["id"] == "accept"
        walk(root, "gate", FLOW, "ship")
        walk(root, "advance", FLOW)
        walk(root, "advance", FLOW)
        assert load(root)["stage"] == "closed"

    root = tmp_path / "hold"
    to_work(root)
    walk(root, "advance", FLOW)
    walk(root, "gate", FLOW, "hold")
    walk(root, "advance", FLOW)
    finish(root)


def test_hold_returns_to_work(tmp_path, capsys):
    to_work(tmp_path)
    walk(tmp_path, "advance", FLOW)
    walk(tmp_path, "gate", FLOW, "hold", "fix the title")
    capsys.readouterr()
    walk(tmp_path, "advance", FLOW)
    assert "work step ready" in capsys.readouterr().out
    flow = load(tmp_path)
    assert flow["gate"] is None and flow["current_step"]["phase"] == "sprint"
    assert not (flow_dir(tmp_path) / "receipts").exists()
    assert [e["detail"] for e in log_of(tmp_path) if e["action"] == "held"] == ["fix the title"]
    walk(tmp_path, "advance", FLOW)
    walk(tmp_path, "gate", FLOW, "ship")
    assert (flow_dir(tmp_path) / "receipts" / "step-01.json").exists()


def test_hold_owned_by_foreman(tmp_path, capsys):
    to_work(tmp_path)
    walk(tmp_path, "advance", FLOW)
    walk(tmp_path, "gate", FLOW, "hold")
    (flow_dir(tmp_path) / "foreman.json").write_text("{}", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in flow_dir(tmp_path).iterdir()}
    assert "Foreman" in refused(tmp_path, capsys, "advance", FLOW)
    assert {p.name: p.read_bytes() for p in flow_dir(tmp_path).iterdir()} == before


def test_spec_must_exist(tmp_path, capsys):
    root = tmp_path / "root"
    to_grill(root)
    write_spec(root, "empty.md", "  \n")
    write_spec(root, "spec.txt")
    write_spec(root, "UPPER.MD")
    write_spec(tmp_path, "outside.md")
    for bad in ("no.md", "empty.md", "spec.txt", "UPPER.MD", "../outside.md",
                str(tmp_path / "outside.md")):
        refused(root, capsys, "advance", FLOW, "--spec", bad)
    assert "--spec" in refused(root, capsys, "advance", FLOW)


def test_old_gate_without_spec(tmp_path, capsys):
    """0.9.1 opened the spec gate without a spec path."""
    to_grill(tmp_path)
    fdir = flow_dir(tmp_path)
    gw.ft.cmd_advance(fdir)
    walk(tmp_path, "gate", FLOW, "approve")
    assert "spec_path" not in load(tmp_path)
    assert "--spec" in refused(tmp_path, capsys, "advance", FLOW)
    walk(tmp_path, "advance", FLOW, "--spec", "spec.md")
    flow = load(tmp_path)
    assert flow["spec_path"] == "spec.md" and flow["current_step"]["phase"] == "sprint"


def test_steps_and_flags_at_the_wrong_moment(tmp_path, capsys):
    root = tmp_path / "root"
    root.mkdir()
    write_spec(root)
    write_spec(root, "spec-2.md")
    walk(root, "new", "demo", "add a login page")
    assert "idea" in refused(root, capsys, "advance", FLOW, "--steps", "a")
    walk(root, "advance", FLOW)
    walk(root, "advance", FLOW)
    assert "--steps" in refused(root, capsys, "advance", FLOW)
    refused(root, capsys, "advance", FLOW, "--steps", " ; ")
    refused(root, capsys, "advance", FLOW, "--spec", "spec.md")
    walk(root, "advance", FLOW, "--steps", "a")
    assert "grill" in refused(root, capsys, "advance", FLOW, "--steps", "b")
    refused(root, capsys, "advance", FLOW, "--skip", "r")
    refused(root, capsys, "advance", FLOW, "--respec")
    refused(root, capsys, "resume", FLOW)
    walk(root, "advance", FLOW, "--spec", "spec.md")
    refused(root, capsys, "advance", FLOW)
    refused(root, capsys, "advance", FLOW, "--spec", "spec.md")
    walk(root, "gate", FLOW, "reject")
    refused(root, capsys, "advance", FLOW, "--skip", "  ")
    refused(root, capsys, "advance", FLOW, "--skip", "r", "--respec")
    refused(root, capsys, "advance", FLOW, "--respec", "--spec", "spec-2.md")
    walk(root, "advance", FLOW, "--respec")
    walk(root, "advance", FLOW, "--spec", "spec.md")
    walk(root, "gate", FLOW, "approve")
    assert "spec.md" in refused(root, capsys, "advance", FLOW, "--spec", "spec-2.md")
    walk(root, "advance", FLOW)
    refused(root, capsys, "advance", FLOW, "--spec", "spec.md")
    capsys.readouterr()
    finish(root)
    assert "step=1/1" in capsys.readouterr().out
    walk(root, "status", FLOW)
    out = capsys.readouterr().out
    assert "step=1/1" in out and "step=2/1" not in out
    assert "closed" in refused(root, capsys, "advance", FLOW)


def test_plain_names_only(tmp_path, capsys):
    for bad in ("../../e", "..", ".", "a/b", "a\\b", "C:x", "a*b", "a?b", "a<b", "a|b", 'a"b', "",
                ".groundwork", ".GroundWork.", "GROUND~1"):
        assert run(tmp_path, "new", bad, "an idea") == 1, bad
    assert run(tmp_path, "new", "demo", "   ") == 1
    assert run(tmp_path, "status", "demo/../x") == 1
    assert run(tmp_path, "status", "../x") == 1
    assert not (tmp_path / "flows").exists()
    for good in ("My Project", "M\u00fcller"):
        walk(tmp_path, "new", good, "an idea")
        walk(tmp_path, "advance", good + "/an-idea")


def test_no_private_path_in_the_log(tmp_path, capsys):
    to_grill(tmp_path)
    spec = write_spec(tmp_path, "flows/" + FLOW + "/spec-1.md")
    walk(tmp_path, "advance", FLOW, "--spec", str(spec))
    assert load(tmp_path)["spec_path"] == "flows/" + FLOW + "/spec-1.md"
    walk(tmp_path, "gate", FLOW, "approve")
    walk(tmp_path, "advance", FLOW)
    finish(tmp_path)
    text = (flow_dir(tmp_path) / "flow-log.ndjson").read_text(encoding="utf-8")
    plain = text.replace("\\\\", "/").replace("\\", "/").lower()
    assert "c:/work" not in plain
    for form in (str(tmp_path), str(tmp_path.resolve())):
        assert form.replace("\\", "/").lower() not in plain
