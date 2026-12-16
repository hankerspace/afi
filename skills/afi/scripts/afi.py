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

from report import render, summarize
from validation import PHASES, digest, load, nonempty, require, validate_phase

VERSION = "1.1.0"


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


def init(root, project, scope, mode):
    project = project.resolve(strict=True)
    require(project.is_dir() and nonempty(scope), "Invalid project or scope")
    require(not root.is_relative_to(project), "Choose a new run directory outside the target project")
    state = git(project, "status", "--porcelain=v1", "--untracked-files=normal", "--", ".")
    meta = {
        "version": VERSION, "mode": mode, "scope": scope, "project": project.name,
        "revision": git(project, "rev-parse", "--verify", "HEAD"),
        "dirty": None if state is None else bool(state),
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    (root / "evidence").mkdir(mode=0o700)
    save(root / "run.json", meta)
    save(root / "state.json", {"run": digest(root / "run.json"), "sealed": {}})
    for phase in PHASES:
        save(root / f"{phase}.json", {"basis": "", "checks": {}})
    print(f"Created run directory {root}\nNext step — code")


def read_state(root):
    meta = load(root / "run.json")
    state = load(root / "state.json")
    require(meta.get("version") == VERSION and meta.get("mode") in ("audit", "improve")
            and digest(root / "run.json") == state.get("run"), "Run metadata has changed or is incompatible")
    sealed = state.get("sealed")
    require(isinstance(sealed, dict) and list(sealed) == list(PHASES[:len(sealed)]),
            "Invalid phase order")
    return meta, state


def verify(root, meta, sealed):
    docs = {}
    for phase, saved in sealed.items():
        doc, hashes = validate_phase(root, phase, meta["mode"])
        require(saved == hashes, f"Evidence changed after sealing. Use reopen to review {phase} again.")
        docs[phase] = doc
    return docs


def process(args):
    require(not args.run.is_symlink(), "The run directory cannot be a symbolic link")
    root = args.run.resolve()
    if args.command == "init":
        init(root, args.project, args.scope, args.mode)
        return 0
    meta, state = read_state(root)
    sealed = state["sealed"]
    if args.command == "reopen":
        require(args.phase in sealed, f"Phase has not been sealed — {args.phase}")
        for phase in PHASES[PHASES.index(args.phase):]:
            sealed.pop(phase, None)
        verify(root, meta, sealed)
        save(root / "state.json", state)
        for name in ("report.html", "summary.json"):
            (root / name).unlink(missing_ok=True)
        print(f"Resume verification at {args.phase}. Drafts and evidence are intact.")
        return 0
    docs = verify(root, meta, sealed)
    current = PHASES[len(sealed)] if len(sealed) < len(PHASES) else None
    if args.command == "seal":
        require(current == args.phase, f"Expected phase — {current or 'none, all phases complete'}")
        doc, hashes = validate_phase(root, current, meta["mode"])
        sealed[current] = hashes
        save(root / "state.json", state)
        docs[current] = doc
        print(f"Sealed {current}. " + summarize(meta, docs)["verdict"])
    if args.command == "report":
        require(current is None, f"Incomplete phase — {current}")
        summary = summarize(meta, docs)
        save(root / "summary.json", summary)
        save(root / "report.html", render(summary))
        print(f"{summary['verdict']} — {root / 'report.html'}")
        return int(args.strict and not summary["clean"])
    next_step = PHASES[len(sealed)] if len(sealed) < len(PHASES) else "report"
    if args.command == "status":
        print(f"{meta['project']} · {meta['mode']} · {meta['scope']}")
        print(f"Sealed phases — {', '.join(sealed) or 'none'}")
        print(summarize(meta, docs)["verdict"])
    print(f"Next step — {next_step}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("init", "Create a private run directory outside the project"),
        ("status", "Verify sealed evidence and show progress"),
        ("seal", "Validate and seal the next phase"),
        ("reopen", "Reopen a phase and all subsequent phases"),
        ("report", "Generate report.html and summary.json"),
    ):
        sub = commands.add_parser(name, help=description)
        sub.add_argument("run", type=Path, help="AFI run directory")
        if name == "init":
            sub.add_argument("--project", type=Path, default=Path.cwd())
            sub.add_argument("--scope", required=True)
            sub.add_argument("--mode", choices=("improve", "audit"), default="improve")
        elif name in ("seal", "reopen"):
            sub.add_argument("phase", choices=PHASES)
        elif name == "report":
            sub.add_argument("--strict", action="store_true", help="Exit with status 1 for any open or blocked checks")
    args = parser.parse_args()
    try:
        return process(args)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"AFI — {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
