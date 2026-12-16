"""Validate the evidence for one AFI phase offline."""

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

PHASES = ("code", "ui", "ux")
STATUSES = ("pass", "fixed", "open", "blocked")
PRIORITIES = ("P0", "P1", "P2", "P3")
BASE = {"target", "expect", "observed", "status"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def unique_keys(pairs):
    data = {}
    for key, value in pairs:
        require(key not in data, f"Duplicate JSON key {key!r}")
        data[key] = value
    return data


def load(path):
    require(path.is_file() and not path.is_symlink(), f"Missing file or disallowed symbolic link {path}")
    limit = 128 if path.name in {"state.json", "plan.json", "code.json", "ui.json", "ux.json"} else 8
    require(path.stat().st_size <= limit * 1024**2, f"JSON file too large {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except ValueError as exc:
        raise ValueError(f"{path.name} — {exc}") from exc
    require(isinstance(data, dict), f"{path.name} must contain an object")
    return data


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 256), b""):
            sha.update(chunk)
    return sha.hexdigest()


def proof(root, name):
    require(nonempty(name) and "\\" not in name and ":" not in name,
            f"Invalid evidence path {name!r}")
    parts = name.split("/")
    require(parts[0] == "evidence" and all(p not in ("", ".", "..") for p in parts),
            f"Expected a path under evidence/ — {name!r}")
    path = root
    for part in parts:
        path = path / part
        require(not path.is_symlink(), f"Symbolic links are not allowed {name}")
    require(path.is_file() and path.stat().st_size > 0, f"Missing or empty evidence file {name}")
    ext = path.suffix.lower()
    require(ext in IMAGE_TYPES | {".log", ".txt", ".json", ".md", ".diff"},
            f"Unsupported evidence file type {name}")
    if ext in IMAGE_TYPES:
        with path.open("rb") as stream:
            head = stream.read(32)
        valid = {
            ".png": head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR",
            ".jpg": head.startswith(b"\xff\xd8\xff"),
            ".jpeg": head.startswith(b"\xff\xd8\xff"),
            ".webp": head.startswith(b"RIFF") and head[8:12] == b"WEBP",
        }
        require(len(head) == 32 and valid[ext], f"Invalid image header {name}")
    return digest(path)


def validate_case(root, phase, key, case, mode, hashes, *, whole=False):
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}", key), f"Invalid check ID {key!r}")
    label = f"{phase}/{key}"
    require(isinstance(case, dict), f"{label} must be an object")
    missing = [k for k in sorted(BASE) if not nonempty(case.get(k))]
    require(not missing, f"{label} — missing or empty fields {missing}")
    status = case["status"]
    require(status in STATUSES, f"{label} — unknown status {status}")
    require(mode != "audit" or status != "fixed", f"{label} — audit mode cannot mark a check as fixed")
    allowed = BASE | {"evidence", "source"}
    if whole and phase == "code":
        allowed.add("files")
        files = case.get("files")
        require(isinstance(files, list) and files and all(map(nonempty, files))
                and len(files) == len(set(files)), f"{label} — list the exact files reviewed")
        require(len({PurePosixPath(p).parent for p in files}) == 1,
                f"{label} — separate checks by directory")
    if "source" in case:
        require(nonempty(case["source"]), f"{label} — empty source")
    if status in ("fixed", "open"):
        allowed.update(("priority", "action"))
        require(case.get("priority") in PRIORITIES and nonempty(case.get("action")),
                f"{label} — priority and action are required")
        require(nonempty(case.get("source")), f"{label} — source is required")
    if status == "fixed":
        allowed.add("before")
    if phase == "ux":
        allowed.add("steps")
        steps = case.get("steps", [])
        require(isinstance(steps, list) and all(map(nonempty, steps))
                and (steps or status == "blocked"), f"{label} — journey steps are required")
    extra = sorted(set(case) - allowed)
    require(not extra, f"{label} — unexpected fields {extra}")
    for field in (["before", "evidence"] if status == "fixed" else ["evidence"]):
        paths = case.get(field, [])
        require(isinstance(paths, list) and all(map(nonempty, paths)) and len(paths) == len(set(paths)),
                f"{label} — invalid {field} list")
        for path in paths:
            if path not in hashes:
                hashes[path] = proof(root, path)
            if field == "evidence" and status in ("fixed", "pass") and Path(path).name == "trace.json":
                trace = load(root / path)
                if {"steps", "environment", "complete"} <= trace.keys():
                    require(trace["complete"] is True and isinstance(trace["steps"], list)
                            and trace["steps"] and all(isinstance(s, dict) and s.get("ok") is True
                                                      for s in trace["steps"]),
                            f"{label} — incomplete scenario in {path}")
        if status != "blocked":
            require(paths, f"{label} — {field} is required")
            if phase == "ui":
                require(any(Path(p).suffix.lower() in IMAGE_TYPES for p in paths),
                        f"{label} — screenshot required in {field}")
            if phase == "code":
                require(any(Path(p).suffix.lower() in {".log", ".txt", ".json", ".md"} for p in paths),
                        f"{label} — test log required in {field}")
    if status == "fixed":
        require(set(case["before"]).isdisjoint(case["evidence"]),
                f"{label} — use separate files for before and after evidence")


def validate_phase(root, phase, mode, *, whole=False):
    path = root / f"{phase}.json"
    doc = load(path)
    hashes = {path.name: digest(path)}
    if "na" in doc:
        require(phase != "code" and set(doc) == {"na"} and nonempty(doc["na"]),
                f"{phase} — invalid reason for marking a phase inapplicable")
    else:
        require(set(doc) == {"basis", "checks"} and nonempty(doc["basis"]),
                f"{phase} — provide basis and checks")
        checks = doc["checks"]
        require(isinstance(checks, dict) and checks, f"{phase} — no checks recorded")
        for key, case in checks.items():
            validate_case(root, phase, key, case, mode, hashes, whole=whole)
    return doc, hashes
