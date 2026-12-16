"""Enumerate the work tree and reconcile every planned item with the evidence journal."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess

from validation import PHASES, digest, load, nonempty, require, validate_case

# Tracked files remain in scope even under one of these directories.
CACHES = {".git", ".hg", ".svn", ".venv", "node_modules", "__pycache__", ".pytest_cache",
          ".mypy_cache", ".ruff_cache", ".tox", ".next", ".nuxt"}
DISCOVERY = "Git tracked and non-ignored untracked paths"
FALLBACK = "Filesystem walk without following symbolic links"


def git_paths(project):
    cmd = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "ls-files",
           "-z", "--cached", "--others", "--exclude-standard"]
    cmd.extend(f"--exclude={part}/" for part in sorted(CACHES))
    proc = subprocess.run(cmd + ["--", "."], cwd=project, capture_output=True, timeout=120)
    require(proc.returncode == 0, f"Unable to enumerate the Git work tree at {project}")
    return sorted(set(os.fsdecode(x).rstrip("/") for x in proc.stdout.split(b"\0") if x))


def walk(project):
    def fail(error):
        raise error

    for folder, dirs, files in os.walk(project, onerror=fail, followlinks=False):
        for name in list(dirs):
            if name in CACHES or (Path(folder) / name).is_symlink():
                dirs.remove(name)
                if name not in CACHES:
                    files.append(name)
        for name in files:
            if name != ".git":
                yield (Path(folder) / name).relative_to(project).as_posix()


def discover(project):
    require(project.is_dir() and project.resolve() == project, "Original project root is unavailable")
    managed = (project / ".git").exists()
    paths = git_paths(project) if managed else walk(project)
    result = set()
    for name in paths:
        path = project / name
        # Treat links as reviewable entries, never as paths to traverse.
        if managed and path.is_dir() and not path.is_symlink() and (path / ".git").exists():
            require(path.resolve() == path, f"Refusing a linked work tree at {name}")
            children, _ = discover(path)
            result.update(f"{name}/{child}" for child in children)
            if children:
                continue
        result.add(name)
    return result, DISCOVERY if managed else FALLBACK


def inventory_hash(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def set_inventory(state, project, paths, method):
    require(paths, "No project paths found. Check the project root and ignore rules.")
    snapshot = {"root": str(project), "method": method, "files": sorted(paths)}
    state["inventory"] = snapshot
    state["inventory_sha256"] = inventory_hash(snapshot)


def verify_inventory(state):
    snapshot = state.get("inventory")
    require(isinstance(snapshot, dict) and inventory_hash(snapshot) == state.get("inventory_sha256"),
            "The project inventory is missing or changed. Restore the original state.json.")
    return snapshot


def changes(snapshot):
    paths, method = discover(Path(snapshot["root"]))
    require(method == snapshot["method"], "Project discovery method changed. Check the original work tree.")
    return paths.difference(snapshot["files"])


def areas(paths):
    return sorted({str(PurePosixPath(path).parent) for path in paths})


def extend_plan(plan, paths):
    for directory in areas(paths):
        plan.setdefault(directory, {"ui": None, "ux": None})
    return plan


def read_plan(root, paths, *, draft=False):
    """One explicit decision per directory and phase. A check ID has one owner."""
    plan = load(root / "plan.json")
    expected = set(areas(paths))
    extra = set(plan) - expected
    require(not extra, f"Unknown plan directories {sorted(extra)[:5]}")
    ids = {"ui": set(), "ux": set()}
    pending = []
    for directory in sorted(expected):
        entry = plan.get(directory, {})
        require(isinstance(entry, dict) and not (set(entry) - set(ids)),
                f"Invalid plan entry for {directory}")
        for phase in ids:
            choice = entry.get(phase)
            if choice is None:
                pending.append(f"{directory} ({phase})")
                continue
            if isinstance(choice, dict):
                require(set(choice) == {"na"} and nonempty(choice["na"]),
                        f"{directory} ({phase}) needs a specific reason for being inapplicable")
                continue
            require(isinstance(choice, list) and choice, f"{directory} ({phase}) needs check IDs or a reason")
            for key in choice:
                require(isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}", key),
                        f"Invalid planned {phase} ID in {directory}")
                require(key not in ids[phase], f"Duplicate planned {phase} ID {key}")
                ids[phase].add(key)
    if not draft:
        require(not pending, f"Unplanned areas in plan.json — {pending[:8]}")
    return plan, ids, pending


def remaining(root, snapshot, phase, checks):
    """Reject unknown references and return the obligations missing from these checks."""
    paths = snapshot["files"]
    if phase == "code":
        covered = {p for case in checks.values() for p in case["files"]}
        expected = set(paths)
        unknown = covered - expected
        require(not unknown, f"Unknown project paths — {sorted(unknown)[:8]}. Check paths or run sync.")
        return expected - covered
    _, ids, _ = read_plan(root, paths)
    extra = set(checks) - ids[phase]
    require(not extra, f"Unplanned {phase} checks — {sorted(extra)[:8]}. Reopen code and extend plan.json.")
    return ids[phase] - set(checks)


def reconcile(root, snapshot, phase, doc, hashes):
    missing = remaining(root, snapshot, phase, doc.get("checks", {}))
    if phase == "code":
        require(not missing, f"{len(missing)} unreviewed paths — {sorted(missing)[:8]}. Continue with status.")
        read_plan(root, snapshot["files"])
        hashes["plan.json"] = digest(root / "plan.json")
        return
    require(not missing, f"Missing planned {phase} checks — {sorted(missing)[:8]}")


def progress(root, snapshot, phase, mode, show_all):
    """Reconstruct the work queue from saved drafts, including incomplete checks."""
    paths = snapshot["files"]
    _, ids, unplanned = read_plan(root, paths, draft=True)
    doc = load(root / f"{phase}.json")
    checks = doc.get("checks", {})
    require(isinstance(checks, dict), f"{phase}.json needs a checks object")
    pending = set(paths) if phase == "code" else ids[phase].copy()
    expected = pending.copy()
    total = len(pending)
    invalid = []
    hashes = {}
    blocked = []
    for key, case in checks.items():
        try:
            validate_case(root, phase, key, case, mode, hashes, whole=True)
        except (ValueError, OSError) as exc:
            invalid.append(str(exc))
            continue
        items = case["files"] if phase == "code" else [key]
        unknown = set(items) - expected
        if unknown:
            invalid.append(f"{key} — unknown {phase} items {sorted(unknown)[:8]}")
            continue
        if case["status"] == "blocked":
            blocked.append(key)
        pending.difference_update(items)
    unit = "paths" if phase == "code" else "planned checks"
    print(f"{phase} — {total - len(pending)}/{total} {unit} recorded, {len(blocked)} blocked checks")
    for title, queue in (("Unfinished checks", invalid), ("Next items", sorted(pending)),
                         ("Missing plan decisions", unplanned), ("Retry blockers", blocked)):
        if queue:
            items = queue if show_all else queue[:8]
            print(f"{title} ({len(queue)}) — {json.dumps(items, ensure_ascii=False)}")
    if not pending and not invalid and not unplanned:
        print(f"Review the phase basis and seal {phase} when ready.")


def coverage(root, state, docs):
    snapshot = state["inventory"]
    plan, ids, _ = read_plan(root, snapshot["files"])
    stats = {}
    for phase in PHASES:
        valid, blocked = set(), set()
        for key, case in docs[phase].get("checks", {}).items():
            items = case["files"] if phase == "code" else [key]
            (blocked if case["status"] == "blocked" else valid).update(items)
        total = len(snapshot["files"]) if phase == "code" else len(ids[phase])
        stats[phase] = {"total": total, "reviewed": len(valid - blocked), "blocked": len(blocked)}
    return {"scope": "project", "method": snapshot["method"], "excluded_cache_names": sorted(CACHES),
            "directories": len(plan), "plan": plan, "stages": stats}
