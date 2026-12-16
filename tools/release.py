#!/usr/bin/env python3
"""Build reproducible release archives or install AFI without replacing existing files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/afi"
FILES = (
    "SKILL.md", "agents/openai.yaml",
    "references/capture.md", "references/code.md", "references/journal.md",
    "references/ui.md", "references/ux.md",
    "references/coverage.md", "scripts/afi.py", "scripts/capture.mjs", "scripts/report.py",
    "scripts/inventory.py", "scripts/validation.py",
)
PROJECT = (
    "README.md", ".gitignore", "action.yml", ".github/workflows/test.yml",
    ".github/workflows/release.yml", "package.json", "package-lock.json",
    "tests/test_pipeline.py", "tests/test_coverage.py", "tests/test_release.py", "tests/capture.test.mjs",
    "tools/release.py",
)


def validate():
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid version")
    actual = subprocess.check_output(
        [sys.executable, "-B", SKILL / "scripts/afi.py", "--version"], encoding="utf-8",
    ).strip()
    if version != actual:
        raise ValueError("CLI version does not match package.json")
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    if lock["version"] != version or lock["packages"][""]["version"] != version:
        raise ValueError("Lockfile version does not match package.json")
    for item in FILES:
        path = SKILL / item
        if not path.is_file() or path.resolve() != path or not path.stat().st_size:
            raise ValueError(f"Missing, empty or linked file — {item}")
        if path.suffix == ".md":
            body = path.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)]+)\)", body):
                dest = (path.parent / target).resolve().relative_to(SKILL)
                if dest.as_posix() not in FILES:
                    raise ValueError(f"Reference missing from the package — {dest}")
    return version


def archive(out, name, entries):
    dest = out / (name + ".zip")
    with tempfile.TemporaryDirectory(dir=out) as folder:
        tmp = Path(folder) / dest.name
        with zipfile.ZipFile(tmp, "w") as package:
            for filename, path in sorted(entries):
                info = zipfile.ZipInfo(filename, date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                package.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as package:
            if package.testzip() is not None:
                raise ValueError("Invalid archive")
        checksum = hashlib.sha256(tmp.read_bytes()).hexdigest()
        tmp.replace(dest)
    print(dest)
    return f"{checksum}  {dest.name}\n"


def build(out, version):
    out.mkdir(exist_ok=True, parents=True)
    skill = [("afi/" + name, SKILL / name) for name in FILES]
    project = [("AFI/" + name, ROOT / name) for name in PROJECT]
    project += [("AFI/skills/" + name, path) for name, path in skill]
    hashes = archive(out, f"afi-{version}", skill)
    hashes += archive(out, f"afi-project-{version}", project)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        path = Path(folder) / "SHA256SUMS"
        path.write_text(hashes, encoding="utf-8")
        path.replace(out / path.name)
    print(out / "SHA256SUMS")


def install(parent):
    parent = parent.expanduser().resolve()
    dest = parent / "afi"
    parent.mkdir(exist_ok=True, parents=True)
    if dest.exists() or dest.is_symlink():
        if dest.is_dir() and not dest.is_symlink() and all(
            (dest / item).is_file() and (dest / item).resolve() == dest / item
            and (dest / item).read_bytes() == (SKILL / item).read_bytes()
            for item in FILES
        ):
            print(f"AFI is already installed in {dest}")
            return
        raise FileExistsError(f"Existing installation left intact — {dest}")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        staged = Path(tmp) / "afi"
        for item in FILES:
            target = staged / item
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SKILL / item, target)
        staged.rename(dest)
    print(f"Installed $afi in {dest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    builder = sub.add_parser("build", help="Build the skill and project archives")
    builder.add_argument("--out", type=Path, default=ROOT / "dist")
    installer = sub.add_parser("install", help="Install into a skills directory")
    default = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "skills"
    installer.add_argument("--dest", type=Path, default=default, help="Parent directory of afi/")
    args = parser.parse_args()
    version = validate()
    if args.cmd == "build":
        build(args.out, version)
    else:
        install(args.dest)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"AFI — {error}")
