#!/usr/bin/env python3
"""AFI — Track and verify the code, UI and UX stages of a project review."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import inventory
from report import render, summarize
from validation import PHASES, digest, load, nonempty, require, validate_case, validate_phase

VERSION = "1.2.0"


def save(path, data):
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def git(project, *args):
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            cwd=project, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=15, encoding="utf-8", errors="replace", check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def project_root(project):
    project = project.resolve(strict=True)
    top = git(project, "rev-parse", "--show-toplevel")
    return Path(top).resolve(strict=True) if top else project


def init(root, project, scope, mode, focused):
    project = project.resolve(strict=True)
    if focused:
        require(nonempty(scope), "Use --scope to describe the explicitly limited request")
    elif scope is None:
        scope = "Whole project"
    if not focused:
        project = project_root(project)
    require(project.is_dir() and nonempty(scope), "Invalid project or scope")
    require(not root.is_relative_to(project), "Choose a new run directory outside the target project")
    state = git(project, "status", "--porcelain=v1", "--untracked-files=normal", "--", ".")
    meta = {
        "version": VERSION, "mode": mode, "scope": scope, "project": project.name,
        "coverage": "focused" if focused else "project",
        "revision": git(project, "rev-parse", "--verify", "HEAD"),
        "dirty": None if state is None else bool(state),
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    record = {"sealed": {}}
    if not focused:
        paths, method = inventory.discover(project)
        inventory.set_inventory(record, project, paths, method)
        plan = inventory.extend_plan({}, paths)
        print(f"Project root — {project}\nInventory — {len(paths)} paths in {len(plan)} directories")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    (root / "evidence").mkdir(mode=0o700)
    save(root / "run.json", meta)
    record["run"] = digest(root / "run.json")
    if not focused:
        save(root / "plan.json", plan)
    for phase in PHASES:
        save(root / f"{phase}.json", {"basis": "", "checks": {}})
    save(root / "state.json", record)
    print(f"Created run directory {root}\nNext step — code")


def read_state(root):
    meta = load(root / "run.json")
    state = load(root / "state.json")
    require(meta.get("version") in (VERSION, "1.1.0") and meta.get("mode") in ("audit", "improve")
            and digest(root / "run.json") == state.get("run"), "Run metadata has changed or is incompatible")
    if meta.get("coverage") == "project":
        inventory.verify_inventory(state)
    sealed = state.get("sealed")
    require(isinstance(sealed, dict) and list(sealed) == list(PHASES[:len(sealed)]),
            "Invalid phase order")
    return meta, state


def check_phase(root, meta, state, phase):
    whole = meta.get("coverage") == "project"
    doc, hashes = validate_phase(root, phase, meta["mode"], whole=whole)
    if whole:
        inventory.reconcile(root, state["inventory"], phase, doc, hashes)
    return doc, hashes


def verify(root, meta, state):
    docs = {}
    for phase, saved in state["sealed"].items():
        doc, hashes = check_phase(root, meta, state, phase)
        require(saved == hashes, f"Evidence changed after sealing. Use reopen to review {phase} again.")
        docs[phase] = doc
    return docs


def next_action(root, state):
    count = len(state["sealed"])
    if count < len(PHASES):
        return PHASES[count]
    if not all((root / name).is_file() for name in ("report.html", "summary.json")):
        return "report"
    if state.get("retry"):
        return f"reopen {state['retry']} to retry blockers"
    return None


def pending(project, runs_dir):
    original = str(project_root(project))
    if not runs_dir.is_dir():
        return 0
    for root in sorted(runs_dir.iterdir()):
        if root.is_symlink() or not (root / "state.json").is_file():
            continue
        try:
            meta, state = read_state(root)
        except (ValueError, OSError):
            continue
        if state.get("inventory", {}).get("root") != original:
            continue
        step = next_action(root, state)
        if step:
            print(f"{root} · {meta['mode']} · {meta['scope']} · next {step}")
    return 0


def invalidate_report(root):
    for name in ("report.html", "summary.json"):
        (root / name).unlink(missing_ok=True)


def record_batch(root, meta, phase, batch, snapshot):
    """Append completed checks atomically without overwriting earlier batches."""
    path = root / f"{phase}.json"
    doc = load(path)
    checks = doc.get("checks")
    require(isinstance(checks, dict), f"Invalid draft in {path.name}")
    new = load(batch)
    require(new, "Empty batch")
    hashes = {}
    for key, case in new.items():
        require(key not in checks, f"{key} already exists. Edit the existing check to revise it.")
        validate_case(root, phase, key, case, meta["mode"], hashes, whole=snapshot is not None)
    if snapshot:
        inventory.remaining(root, snapshot, phase, new)
    checks.update(new)
    save(path, doc)
    print(f"Recorded {len(new)} checks. Continue with status.")


def process(args):
    if args.command == "pending":
        return pending(args.project, args.runs_dir)
    require(not args.run.is_symlink(), "The run directory cannot be a symbolic link")
    root = args.run.resolve()
    if args.command == "init":
        init(root, args.project, args.scope, args.mode, args.focused)
        return 0
    meta, state = read_state(root)
    sealed = state["sealed"]
    whole = meta.get("coverage") == "project"
    if args.command == "sync":
        require(whole, "Only whole-project runs have an inventory")
        snapshot = state["inventory"]
        added = inventory.changes(snapshot)
        if not added:
            print("No new paths")
            return 0
        paths = set(snapshot["files"]) | added
        inventory.set_inventory(state, Path(snapshot["root"]), paths, snapshot["method"])
        plan = inventory.extend_plan(load(root / "plan.json"), paths)
        sealed.clear()
        invalidate_report(root)
        save(root / "plan.json", plan)
        save(root / "state.json", state)
        print(f"Added {len(added)} paths. Resume at code. Drafts and evidence are intact.")
        return 0
    if args.command == "reopen":
        require(args.phase in sealed, f"Phase has not been sealed — {args.phase}")
        for phase in PHASES[PHASES.index(args.phase):]:
            sealed.pop(phase, None)
        verify(root, meta, state)
        save(root / "state.json", state)
        invalidate_report(root)
        print(f"Resume verification at {args.phase}. Drafts and evidence are intact.")
        return 0
    if whole:
        added = inventory.changes(state["inventory"])
        require(not added, f"New paths — {sorted(added)[:8]}. Run sync to extend the inventory.")
    docs = verify(root, meta, state)
    current = PHASES[len(sealed)] if len(sealed) < len(PHASES) else None
    if args.command == "record":
        require(current == args.phase, f"Expected phase — {current or 'none, all phases complete'}")
        record_batch(root, meta, current, args.batch, state.get("inventory"))
        return 0
    if args.command == "seal":
        require(current == args.phase, f"Expected phase — {current or 'none, all phases complete'}")
        doc, hashes = check_phase(root, meta, state, current)
        sealed[current] = hashes
        docs[current] = doc
        state["retry"] = next((name for name, result in docs.items()
                               if any(c["status"] == "blocked" for c in result.get("checks", {}).values())), None)
        save(root / "state.json", state)
        print(f"Sealed {current}. " + summarize(meta, docs)["verdict"])
    if args.command == "report":
        require(current is None, f"Incomplete phase — {current}")
        coverage = inventory.coverage(root, state, docs) if whole else {"scope": meta.get("coverage", "legacy")}
        summary = summarize(meta, docs)
        summary["coverage"] = coverage
        save(root / "summary.json", summary)
        save(root / "report.html", render(summary))
        print(f"{summary['verdict']} — {root / 'report.html'}")
        return int(args.strict and not summary["clean"])
    next_step = next_action(root, state)
    if args.command == "status":
        print(f"{meta['project']} · {meta['mode']} · {meta['scope']}")
        print(f"Coverage — {meta.get('coverage', 'legacy')}")
        print(f"Sealed phases — {', '.join(sealed) or 'none'}")
        print(summarize(meta, docs)["verdict"])
        if whole and current:
            inventory.progress(root, state["inventory"], current, meta["mode"], args.all)
    print(f"Next step — {next_step}" if next_step else f"Report available — {root / 'report.html'}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("pending", help="Find unfinished whole-project runs for this work tree")
    find.add_argument("--project", type=Path, default=Path.cwd())
    find.add_argument("--runs-dir", type=Path, default=Path.home() / ".afi" / "runs")
    for name, description in (
        ("init", "Create a private run directory outside the project"),
        ("status", "Verify sealed evidence and show progress"),
        ("record", "Append a JSON object of completed checks to the current phase"),
        ("sync", "Add newly discovered paths and reopen the review without losing drafts"),
        ("seal", "Validate and seal the next phase"),
        ("reopen", "Reopen a phase and all subsequent phases"),
        ("report", "Generate report.html and summary.json"),
    ):
        sub = commands.add_parser(name, help=description)
        sub.add_argument("run", type=Path, help="AFI run directory")
        if name == "init":
            sub.add_argument("--project", type=Path, default=Path.cwd())
            sub.add_argument("--scope", help="Describe the goal. Defaults to the whole project.")
            sub.add_argument("--focused", action="store_true", help="Limit review to an explicit user request")
            sub.add_argument("--mode", choices=("improve", "audit"), default="improve")
        elif name == "status":
            sub.add_argument("--all", action="store_true", help="List all remaining items in the current phase")
        elif name in ("seal", "reopen", "record"):
            sub.add_argument("phase", choices=PHASES)
            if name == "record":
                sub.add_argument("batch", type=Path, help="JSON file mapping new check IDs to completed checks")
        elif name == "report":
            sub.add_argument("--strict", action="store_true", help="Exit with status 1 for any open or blocked checks")
    args = parser.parse_args()
    try:
        return process(args)
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired) as exc:
        print(f"AFI — {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
