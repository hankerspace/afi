"""Exercise the public CLI on multi-directory work trees and interrupted reviews."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_pipeline import CLI, PNG

NA = {"na": "Internal API with no direct user interface"}
PLAN = {
    "api": {"ui": NA, "ux": NA},
    "web": {"ui": ["home", "settings"], "ux": ["browse", "save"]},
}
BASE = {"target": "Example", "expect": "Works", "observed": "Works", "status": "pass"}
CODE = {**BASE, "evidence": ["evidence/log.txt"]}
UI = {**BASE, "evidence": ["evidence/screen.png"]}
UX = {**BASE, "steps": ["Navigate", "Verify"], "evidence": ["evidence/log.txt"]}


class Coverage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.app = self.root / "example"
        self.run_dir = self.root / "runs" / "review"
        for path in ["api/data.py", "web/home.html", "web/settings.html"]:
            self.make(path)
        self.code = {
            "api": {**CODE, "files": ["api/data.py"]},
            "pages": {**CODE, "files": ["web/home.html", "web/settings.html"]},
        }

    def make(self, path, text="example"):
        file = self.app / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], check=True, capture_output=True, cwd=cwd or self.app)

    def cli(self, cmd, *args, expect=0, cwd=None):
        prefix = [] if cmd == "pending" else [self.run_dir]
        result = subprocess.run([sys.executable, CLI, cmd, *prefix, *args], cwd=cwd or self.app,
                                capture_output=True, text=True)
        output = result.stdout + result.stderr
        self.assertNotIn("Traceback", output)
        self.assertEqual(result.returncode, expect, output)
        return output

    def init(self, cwd=None):
        self.cli("init", "--scope", "Start with the API", cwd=cwd)
        (self.run_dir / "evidence/log.txt").write_text("real test output")
        (self.run_dir / "evidence/screen.png").write_bytes(PNG)

    def write(self, name, data):
        (self.run_dir / name).write_text(json.dumps(data), encoding="utf-8")

    def load(self, name):
        return json.loads((self.run_dir / name).read_text(encoding="utf-8"))

    def write_checks(self, phase, checks):
        self.write(f"{phase}.json", {"basis": "Local run", "checks": checks})

    def seal_code(self):
        self.write("plan.json", PLAN)
        self.write_checks("code", self.code)
        self.cli("seal", "code")

    def seal_ui(self):
        self.write_checks("ui", {"home": UI, "settings": UI})
        self.cli("seal", "ui")

    def seal_ux(self):
        self.write_checks("ux", {"browse": UX, "save": UX})
        self.cli("seal", "ux")

    def test_git_root_untracked_hidden_ignored_and_nested(self):
        self.git("init", "-q")
        self.git("add", "api")
        self.make(".gitignore", "secrets/\n")
        self.make("secrets/test.txt")
        self.make(".github/workflows/test.yml")
        self.make("node_modules/thirdparty/name.js")
        self.make("tools/worker/start.py")
        self.git("init", "-q", cwd=self.app / "tools/worker")
        self.git("add", ".", cwd=self.app / "tools/worker")
        self.git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "test",
                 cwd=self.app / "tools/worker")
        self.git("add", "tools/worker")
        self.init(cwd=self.app / "api")
        state = self.load("state.json")
        self.assertEqual(state["inventory"]["files"], [
            ".github/workflows/test.yml", ".gitignore", "api/data.py", "tools/worker/start.py",
            "web/home.html", "web/settings.html",
        ])
        self.assertIn("web", self.load("plan.json"))
        self.assertIn("tools/worker", self.load("plan.json"))

    def test_non_git_paths_links_and_progress(self):
        self.make(".venv/lib/foo.py")
        self.make("web/admin/file with spaces.ts")
        (self.app / "other").symlink_to(self.root, target_is_directory=True)
        self.init()
        paths = self.load("state.json")["inventory"]["files"]
        self.assertEqual(len(paths), 5)
        self.assertIn("other", paths)
        self.assertIn("web/admin/file with spaces.ts", paths)
        self.assertIn("0/5 paths", self.cli("status", "--all"))

    def test_single_feature_or_blanket_check_cannot_finish_code(self):
        self.init()
        self.write("plan.json", PLAN)
        self.write_checks("code", {"just-api": self.code["api"]})
        self.assertIn("web/settings.html", self.cli("seal", "code", expect=2))
        self.assertIn("1/3 paths", self.cli("status"))
        self.write_checks("code", {"generic": {**CODE, "files": self.load("state.json")["inventory"]["files"]}})
        self.assertIn("separate checks", self.cli("seal", "code", expect=2))
        self.write_checks("code", {**self.code, "unknown": {**CODE, "files": ["lib/unknown.py"]}})
        self.assertIn("Unknown project paths", self.cli("seal", "code", expect=2))
        self.cli("report", "--strict", expect=2)
        self.assertFalse((self.run_dir / "summary.json").exists())

    def test_plan_requires_every_directory_and_unique_ids(self):
        self.init()
        self.write_checks("code", self.code)
        self.cli("seal", "code", expect=2)
        for incomplete in ({"web": PLAN["web"]}, {"api": {"ui": [], "ux": NA}, "web": PLAN["web"]},
                           {"api": {"ui": ["home"], "ux": NA}, "web": PLAN["web"]}):
            self.write("plan.json", incomplete)
            self.cli("seal", "code", expect=2)
        self.seal_code()
        altered = self.load("plan.json")
        altered["web"]["ui"].remove("settings")
        self.write("plan.json", altered)
        self.assertIn("Evidence changed", self.cli("status", expect=2))

    def test_missing_ui_and_ux_cannot_be_waived(self):
        self.init()
        self.seal_code()
        self.write("ui.json", NA)
        self.assertIn("Missing planned ui", self.cli("seal", "ui", expect=2))
        self.write_checks("ui", {"home": UI})
        self.assertIn("settings", self.cli("status"))
        self.cli("seal", "ui", expect=2)
        self.seal_ui()
        self.write("ux.json", NA)
        self.cli("seal", "ux", expect=2)
        self.write_checks("ux", {"browse": UX})
        self.assertIn("save", self.cli("seal", "ux", expect=2))
        self.assertIn("1/2 planned checks", self.cli("status"))
        self.seal_ux()
        self.cli("report", "--strict")
        data = self.load("summary.json")
        self.assertTrue(data["clean"])
        self.assertEqual(data["coverage"]["stages"]["code"]["reviewed"], 3)
        self.assertEqual(data["coverage"]["directories"], 2)
        self.assertNotIn(str(self.app), json.dumps(data))
        self.assertIn("3/3 paths reviewed", (self.run_dir / "report.html").read_text())

    def test_blocked_counts_as_accounted_for_but_stays_partial(self):
        self.init()
        self.seal_code()
        self.write_checks("ui", {"home": UI, "settings": {**BASE, "status": "blocked", "observed": "No test login"}})
        self.cli("seal", "ui")
        self.seal_ux()
        self.cli("report", "--strict", expect=1)
        data = self.load("summary.json")
        self.assertFalse(data["clean"])
        self.assertEqual(data["coverage"]["stages"]["ui"], {"total": 2, "reviewed": 1, "blocked": 1})
        pending = ("pending", "--runs-dir", self.run_dir.parent)
        self.assertIn("reopen ui", self.cli(*pending))
        self.cli("reopen", "ui")
        self.seal_ui()
        self.seal_ux()
        self.cli("report", "--strict")
        self.assertEqual("", self.cli(*pending))

    def test_record_resume_and_atomic_rejection(self):
        self.init()
        self.write("plan.json", PLAN)
        self.write_checks("code", {})
        batch = self.run_dir / "batch.json"
        self.write(batch.name, {"other": {**CODE, "files": ["not-in-project.txt"]}})
        self.cli("record", "code", batch, expect=2)
        self.assertEqual({}, self.load("code.json")["checks"])
        self.write(batch.name, {"api": self.code["api"]})
        self.cli("record", "code", batch)
        self.assertIn("1/3 paths", self.cli("status"))
        self.write(batch.name, {"pages": self.code["pages"], "api": self.code["api"]})
        self.cli("record", "code", batch, expect=2)
        self.assertNotIn("pages", self.load("code.json")["checks"])
        self.write(batch.name, {"pages": self.code["pages"]})
        self.cli("record", "code", batch)
        self.cli("seal", "code")
        pending = ("pending", "--runs-dir", self.run_dir.parent)
        self.assertIn("next ui", self.cli(*pending))
        self.assertEqual("", self.cli(*pending, cwd=self.root))
        self.seal_ui()
        self.seal_ux()
        self.assertIn("next report", self.cli(*pending))
        self.cli("report", "--strict")
        self.assertEqual("", self.cli(*pending))

    def test_new_paths_require_sync_and_cannot_erase_prior_obligations(self):
        self.init()
        self.seal_code()
        self.seal_ui()
        self.seal_ux()
        self.make("worker/job.py")
        (self.app / "api/data.py").unlink()
        self.assertIn("sync", self.cli("report", "--strict", expect=2))
        self.cli("sync")
        self.assertEqual({}, self.load("state.json")["sealed"])
        self.assertIn("api/data.py", self.load("state.json")["inventory"]["files"])
        self.assertIn("worker/job.py", self.cli("status"))
        self.assertEqual(self.code, self.load("code.json")["checks"])
        self.write("plan.json", {**PLAN, "worker": PLAN["api"]})
        self.cli("seal", "code", expect=2)
        self.write_checks("code", {**self.code, "worker": {**CODE, "files": ["worker/job.py"]}})
        for phase in ("code", "ui", "ux"):
            self.cli("seal", phase)
        self.cli("report", "--strict")

    def test_inventory_removal_is_detected(self):
        self.init()
        state = self.load("state.json")
        state["inventory"]["files"].pop()
        self.write("state.json", state)
        self.assertIn("inventory", self.cli("status", expect=2))

    def test_api_only_with_explicit_inapplicability_can_finish(self):
        (self.app / "web/home.html").unlink()
        (self.app / "web/settings.html").unlink()
        self.init()
        self.write("plan.json", {"api": PLAN["api"]})
        self.write_checks("code", {"api": self.code["api"]})
        self.cli("seal", "code")
        for phase in ("ui", "ux"):
            self.write(f"{phase}.json", NA)
            self.cli("seal", phase)
        self.cli("report", "--strict")
        self.assertIn("Report available", self.cli("status"))
        self.assertEqual(self.load("summary.json")["coverage"]["stages"]["ux"]["total"], 0)

    def test_explicitly_focused_has_no_project_coverage_claim(self):
        self.cli("init", "--focused", expect=2)
        self.cli("init", "--focused", "--scope", "Only the API")
        self.assertEqual("focused", self.load("run.json")["coverage"])
        self.assertFalse((self.run_dir / "plan.json").exists())


if __name__ == "__main__":
    unittest.main()
