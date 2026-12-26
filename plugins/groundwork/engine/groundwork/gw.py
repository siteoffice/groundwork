#!/usr/bin/env python3
"""gw.py - the Groundwork command line for one loop, idea to close.

A thin layer over the vendored Foreman engine (foreman\\flows\\_lib). It never edits state by
hand: every change goes through the engine's own functions. It adds one thing the engine does
not do: a local, unsigned receipt when a change is accepted at the accept gate.

  gw.py --root <folder> new <project> "<idea>"
  gw.py --root <folder> status [<project>/<slug>]
  gw.py --root <folder> advance <project>/<slug> [--steps "a;b;c"] [--spec <path>]
  gw.py --root <folder> advance <project>/<slug> [--skip "<reason>" | --respec]
  gw.py --root <folder> resume <project>/<slug>
  gw.py --root <folder> gate <project>/<slug> <verdict> [note]
  gw.py --root <folder> close <project>/<slug> "<reason>"

Records go to <folder>\\flows. Stdlib only. Python 3.9+.
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

_HERE = pathlib.Path(__file__).resolve().parent
_LIB = _HERE.parent / "foreman" / "flows" / "_lib"
for _p in (str(_LIB), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flow_state as fs  # noqa: E402
import flow_transition as ft  # noqa: E402
import receipt  # noqa: E402


def _safe(name, what):
    """One plain folder name: no separator, no dot name, no reserved character."""
    name = (name or "").strip()
    if not name or name.strip(".") == "" or re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
        raise ValueError("%s must be one plain folder name, got %r" % (what, name))
    # The policy folder, also as Windows reads it: trailing dots dropped, or its short name.
    if re.fullmatch(r"\.groundwork|ground~\d+", name.rstrip(". ").lower()):
        raise ValueError("%s may not be the policy folder, got %r" % (what, name))
    return name


def _flow_dir(root, ref):
    if ref.count("/") != 1:
        raise ValueError("flow reference must look like <project>/<slug>")
    project, slug = ref.split("/")
    return pathlib.Path(root) / "flows" / _safe(project, "project") / _safe(slug, "slug")


def _spec(root, given):
    """The spec as a path under root, in / form. It must exist, end in .md and hold text."""
    p = pathlib.Path(given)
    full = (p if p.is_absolute() else root / p).resolve()
    if full.suffix != ".md" or not full.is_file():
        raise ValueError("spec not found, or not a .md file: %s" % given)
    try:
        rel = full.relative_to(root.resolve())
    except ValueError:
        raise ValueError("the spec must be inside %s" % root)
    if not full.read_text(encoding="utf-8", errors="replace").strip():
        raise ValueError("the spec is empty: %s" % given)
    return rel.as_posix()


def _save(fdir, flow, action, detail):
    flow["updated_at"] = now = fs.iso_utc_now()
    ft.write_flow(fdir, flow)
    ft.append_log(fdir, ft._log_entry(now, flow["stage"], "session", action, detail=detail))
    return flow


def _verdict(flow, gate_id):
    """The verdict of a decided gate with this name, else None."""
    gate = flow.get("gate")
    if isinstance(gate, dict) and gate.get("status") == "decided" and fs.canonical_gate(gate.get("id")) == gate_id:
        return (gate.get("decision") or {}).get("verdict")
    return None


def _advance(root, a):
    fdir = _flow_dir(root, a.flow)
    flow = ft.load_flow(fdir)
    stage, cs = flow.get("stage"), flow.get("current_step") or {}
    phase = cs.get("phase") if stage == "execute" else None
    spec_v, accept_v = _verdict(flow, "spec"), _verdict(flow, "accept")
    steps = [s.strip() for s in a.steps.split(";") if s.strip()] if a.steps is not None else None
    if stage == "closed":
        raise ValueError("this flow is closed")
    if flow.get("status") == "paused":
        raise ValueError("this flow is parked; run resume %s to continue" % a.flow)
    if steps is not None and stage != "breakdown":
        raise ValueError("--steps is only read when the plan is made; this flow is at %s" % (phase or stage))
    if stage == "breakdown" and not steps and not flow.get("gate") and not flow.get("steps"):
        raise ValueError('name the steps: advance %s --steps "step one;step two"' % a.flow)
    if a.spec is not None and not (phase == "grill" and (not flow.get("gate") or spec_v == "approve")):
        raise ValueError("--spec is only read when the spec gate opens or after it is approved")
    if (a.skip is not None or a.respec) and not (phase == "grill" and spec_v == "reject"):
        raise ValueError("--skip and --respec only follow a rejected spec")
    if phase == "grill" and spec_v == "reject":
        if (a.skip is None) == (not a.respec):
            raise ValueError("this spec was rejected; use --respec to write a new spec for this step, "
                             'or --skip "<reason>" to leave the step out')
        if a.skip is not None:
            if not a.skip.strip():
                raise ValueError("--skip needs a reason")
            i = cs["index"]
            flow["steps"][i]["result"] = "skipped"
            cs["phase"] = "learn"
            flow["gate"], flow["status"] = None, "running"
            _save(fdir, flow, "step_skipped", a.skip.strip())
            return ft.cmd_advance(fdir)
        ft.clear_spec_path(flow)
        flow["gate"], flow["status"] = None, "running"
        return _save(fdir, flow, "respec", "a new spec is needed for this step"), None
    if phase == "sprint" and accept_v == "hold":
        if (fdir / "foreman.json").exists():
            raise ValueError("the Foreman driver owns this hold; continue the flow there")
        note = (flow["gate"]["decision"] or {}).get("note") or ""
        flow["gate"], flow["status"] = None, "running"
        return _save(fdir, flow, "held", note), "work"
    if phase == "grill" and not flow.get("gate"):
        if a.spec is None:
            raise ValueError("name the spec for this step: advance %s --spec <file.md>" % a.flow)
        ft.set_spec_path(flow, _spec(root, a.spec), fs.iso_utc_now())
        ft.write_flow(fdir, flow)
        return ft.cmd_advance(fdir)
    if phase == "grill" and spec_v == "approve":
        if flow.get("spec_path"):
            if a.spec is not None and _spec(root, a.spec) != flow["spec_path"]:
                raise ValueError("the approved spec is %s; reject it to name another" % flow["spec_path"])
            return ft.cmd_advance(fdir)
        if a.spec is None:
            raise ValueError("this gate was opened without a spec; name it: advance %s --spec <file.md>" % a.flow)
        return ft.cmd_advance(fdir, spec_path=_spec(root, a.spec))
    return ft.cmd_advance(fdir, steps=steps)


def _resume(root, ref):
    """Resume a parked flow. A park verdict that is not applied yet is applied first."""
    fdir = _flow_dir(root, ref)
    gate = ft.load_flow(fdir).get("gate")
    if (isinstance(gate, dict) and gate.get("status") == "decided"
            and (gate.get("decision") or {}).get("verdict") == "park"):
        ft.cmd_advance(fdir)
    return ft.cmd_resume(fdir)


def _summary(flow):
    gate = flow.get("gate")
    line = "stage=%s status=%s" % (flow.get("stage"), flow.get("status"))
    cs = flow.get("current_step") or {}
    if cs.get("phase"):
        line += " step=%s/%s phase=%s" % (min(cs.get("index", 0) + 1, cs.get("of") or 1), cs.get("of"), cs.get("phase"))
    if isinstance(gate, dict) and gate.get("status") == "awaiting-owner":
        line += " | GATE %s open, token %s, verdicts: %s" % (
            gate["id"], gate["token"], ", ".join(fs.valid_verdicts(gate["id"])))
    elif isinstance(gate, dict) and gate.get("status") == "decided":
        line = line.replace("status=awaiting-owner", "status=decided")
        line += " | GATE %s decided: %s. Run advance to apply it" % (
            gate["id"], (gate.get("decision") or {}).get("verdict"))
    return line


def _parser():
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True, help="folder that holds your flows records")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new", allow_abbrev=False)
    p.add_argument("project")
    p.add_argument("idea")
    p = sub.add_parser("status", allow_abbrev=False)
    p.add_argument("flow", nargs="?")
    p = sub.add_parser("advance", allow_abbrev=False)
    p.add_argument("flow")
    p.add_argument("--steps", help="semicolon-separated step titles, read when the flow crosses from breakdown to execute")
    p.add_argument("--spec", help="the spec of this step, a .md file inside the root; needed to open the spec gate")
    p.add_argument("--skip", metavar="REASON", help="after a rejected spec: leave this step out")
    p.add_argument("--respec", action="store_true", help="after a rejected spec: write a new spec for this step")
    p = sub.add_parser("resume", allow_abbrev=False)
    p.add_argument("flow")
    p = sub.add_parser("gate", allow_abbrev=False)
    p.add_argument("flow")
    p.add_argument("verdict")
    p.add_argument("note", nargs="?", default="")
    p = sub.add_parser("close", allow_abbrev=False)
    p.add_argument("flow")
    p.add_argument("reason")
    return ap


def _status(root, ref):
    if ref:
        print(_summary(ft.load_flow(_flow_dir(root, ref))))
        return
    found = sorted((root / "flows").glob("*/*/flow.json")) if (root / "flows").exists() else []
    for f in found:
        flow = ft.load_flow(f.parent)
        print("%s/%s: %s" % (flow["project"], flow["slug"], _summary(flow)))
    if not found:
        print("no flows yet")


def _gate(root, a):
    fdir = _flow_dir(root, a.flow)
    before = ft.load_flow(fdir).get("gate")
    flow = ft.cmd_gate(fdir, a.verdict, note=a.note, surface="session")
    print(_summary(flow))
    after = flow.get("gate")
    fresh = (isinstance(before, dict) and before.get("status") == "awaiting-owner"
             and isinstance(after, dict) and after.get("status") == "decided")
    if fresh and fs.canonical_gate(after.get("id")) == "accept" and a.verdict == "ship":
        j, h = receipt.write_receipt(flow, after, fdir)
        print("receipt (%s): %s" % (receipt.LABEL, h))
        print("receipt data: %s" % j)


def _close(root, a):
    """Close a flow by hand: it will never finish its last step. Not a gate verdict, so no receipt."""
    reason = (a.reason or "").strip()
    if not reason:
        raise ValueError("a reason is required to close a flow")
    fdir = _flow_dir(root, a.flow)
    flow = ft.load_flow(fdir)
    now = fs.iso_utc_now()
    if flow.get("stage") == "closed":
        ft.append_log(fdir, ft._log_entry(now, "closed", "session", "reply_ignored",
                                          outcome="info", detail="reply_ignored (already closed)"))
    else:
        flow["stage"] = "closed"
        flow["status"] = "closed"
        flow["gate"] = None
        flow["updated_at"] = now
        ft.write_flow(fdir, flow)
        ft.append_log(fdir, ft._log_entry(now, "closed", "session", "closed_manual",
                                          outcome="info", detail=reason))
    print(_summary(flow))


def main(argv=None):
    a = _parser().parse_args(argv)
    root = pathlib.Path(a.root)
    try:
        if a.cmd == "new":
            if not a.idea.strip():
                raise ValueError("an idea is required")
            flow_dir, flow = ft.cmd_new(root / "flows", _safe(a.project, "project"), a.idea)
            print("created %s" % flow_dir)
            print(_summary(flow))
        elif a.cmd == "status":
            _status(root, a.flow)
        elif a.cmd == "advance":
            flow, line = _advance(root, a)
            print(_summary(flow))
            if line:
                # The engine also builds a /sprint line for a sprint runner Groundwork does not
                # ship. The work step is done in the session, so say that instead.
                print("work step ready: do it now, then run advance to open the accept gate")
        elif a.cmd == "resume":
            print(_summary(_resume(root, a.flow)))
        elif a.cmd == "gate":
            _gate(root, a)
        elif a.cmd == "close":
            _close(root, a)
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print("refused: %s" % exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
