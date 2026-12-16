import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "skills/afi/scripts/afi.py"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
BASE = {"target": "Cart", "expect": "1 item", "observed": "1 visible item", "status": "pass"}
FIX = {"status": "fixed", "action": "Extract the calculation", "priority": "P2", "source": "store.js:23",
       "before": ["evidence/initial.log"], "evidence": ["evidence/final.log"]}


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "app"
        self.project.mkdir()
        (self.project / "before.txt").write_text("untouched")
        self.run_dir = self.root / "AFI results"
        self.init()

    def call(self, cmd, *args, exitcode=0):
        proc = subprocess.run([sys.executable, CLI, cmd, self.run_dir, *args], cwd=self.project,
                              capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, exitcode, proc.stderr + proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout + proc.stderr

    def init(self, mode="improve"):
        self.call("init", "--focused", "--scope", "Cart", "--mode", mode)
        ev = self.run_dir / "evidence"
        (ev / "initial.log").write_text("initial output", encoding="utf-8")
        (ev / "final.log").write_text("final output", encoding="utf-8")
        (ev / "image #1.png").write_bytes(PNG)

    def write(self, phase, data):
        (self.run_dir / (phase + ".json")).write_text(json.dumps(data), encoding="utf-8")

    def case(self, phase, **changes):
        self.write(phase, {"basis": "Local scenario", "checks": {"cart": {**BASE, **changes}}})

    def code(self):
        self.case("code", **FIX)
        self.call("seal", "code")

    def ui(self):
        self.case("ui", evidence=["evidence/image #1.png"])
        self.call("seal", "ui")

    def ux(self):
        self.case("ux", steps=["Add", "Open"], evidence=["evidence/final.log"])
        self.call("seal", "ux")

    def test_in_order_and_report(self):
        self.call("seal", "ui", exitcode=2)
        self.call("report", exitcode=2)
        self.code()
        self.call("seal", "code", exitcode=2)
        self.ui()
        self.ux()
        self.call("report", "--strict")
        data = json.loads((self.run_dir / "summary.json").read_text())
        self.assertTrue(data["clean"])
        self.assertEqual(data["counts"], {"pass": 2, "fixed": 1, "open": 0, "blocked": 0})
        report = (self.run_dir / "report.html").read_text(encoding="utf-8")
        self.assertIn("image%20%231.png", report)
        self.assertIn('<html lang="en">', report)
        self.assertIn("All checks · 3", report)
        self.assertIn("1 check</small>", report)
        self.assertIn("User journeys", report)
        self.assertEqual([p.name for p in self.project.iterdir()], ["before.txt"])
        self.assertEqual((self.project / "before.txt").read_text(), "untouched")

    def test_no_overwrite_and_external_folder(self):
        self.call("init", "--scope", "Test", exitcode=2)
        self.run_dir = self.project / "run"
        self.call("init", "--scope", "Test", exitcode=2)
        self.assertFalse(self.run_dir.exists())

    def test_before_and_after_cannot_share_a_path(self):
        self.case("code", **{**FIX, "before": FIX["evidence"]})
        self.call("seal", "code", exitcode=2)

    def test_group_actions_while_retaining_check_coverage(self):
        self.write("code", {"basis": "Two cases", "checks": {
            "a": {**BASE, **FIX}, "b": {**BASE, **FIX, "priority": "P1"},
        }})
        self.call("seal", "code")
        self.ui()
        self.ux()
        self.call("report", "--strict")
        data = json.loads((self.run_dir / "summary.json").read_text())
        self.assertEqual(len(data["actions"]), 1)
        self.assertEqual(data["actions"][0]["priority"], "P1")
        self.assertEqual(data["actions"][0]["checks"], ["code-a", "code-b"])
        self.assertEqual(data["counts"]["fixed"], 2)

    def test_audit_cannot_claim_an_edit(self):
        self.run_dir = self.root / "audit"
        self.init("audit")
        self.case("code", **FIX)
        self.call("seal", "code", exitcode=2)
        self.case("code", status="open", action="Extract", source="f:12", priority="P2",
                  evidence=FIX["evidence"])
        self.call("seal", "code")
        for phase in ("ui", "ux"):
            self.write(phase, {"na": "Library with no user interface"})
            self.call("seal", phase)
        self.call("report", "--strict", exitcode=1)
        self.assertFalse(json.loads((self.run_dir / "summary.json").read_text())["clean"])

    def test_blocker_visible_and_output_escaped(self):
        self.code()
        payload = '</script><img src=x onerror="bad()">'
        self.case("ui", status="blocked", observed=payload)
        self.call("seal", "ui")
        self.ux()
        self.call("report", "--strict", exitcode=1)
        html = (self.run_dir / "report.html").read_text()
        self.assertNotIn(payload, html)
        self.assertIn("&lt;/script&gt;", html)
        self.assertEqual(json.loads((self.run_dir / "summary.json").read_text())["counts"]["blocked"], 1)

    def test_incomplete_or_ambiguous_documents(self):
        self.call("seal", "code", exitcode=2)
        for doc in ({"na": "reason"}, {"checks": {}, "basis": "Initial"}, {"basis": "", "checks": []}):
            self.write("code", doc)
            self.call("seal", "code", exitcode=2)
        self.case("code", evidence=FIX["evidence"], status="unknown")
        self.call("seal", "code", exitcode=2)
        self.case("code", evidence=FIX["evidence"], priorty="P2")
        self.call("seal", "code", exitcode=2)
        (self.run_dir / "code.json").write_text('{"same":1,"same":2}')
        self.assertIn("Duplicate", self.call("seal", "code", exitcode=2))

    def test_fake_or_missing_images(self):
        self.code()
        (self.run_dir / "evidence/bad.png").write_text("not an image")
        for proof in ("evidence/bad.png", "evidence/initial.log", "evidence/gone.png"):
            self.case("ui", evidence=[proof])
            self.call("seal", "ui", exitcode=2)
        self.ui()
        self.case("ux", evidence=FIX["evidence"])
        self.call("seal", "ux", exitcode=2)

    def test_interrupted_capture_cannot_prove_success(self):
        self.code()
        self.ui()
        self.write("evidence/trace", {"environment": {}, "complete": False, "steps": [{"ok": False}]})
        self.case("ux", steps=["Search"], evidence=["evidence/trace.json"])
        self.call("seal", "ux", exitcode=2)
        self.case("ux", steps=["Search"], status="blocked", evidence=["evidence/trace.json"])
        self.call("seal", "ux")
        self.call("report", "--strict", exitcode=1)

    def test_outside_files_and_symlinks_refused(self):
        (self.run_dir / "evidence/out").symlink_to(self.project, target_is_directory=True)
        for path in ("evidence/out/before.txt", "evidence/../../app/before.txt", "https://example.org/a.log",
                     str(self.project / "before.txt"), "evidence", "evidence/none.log"):
            self.case("code", evidence=[path])
            self.call("seal", "code", exitcode=2)

    def test_tampering_and_resume(self):
        self.code()
        self.ui()
        self.ux()
        self.call("report")
        (self.run_dir / "evidence/image #1.png").write_bytes(PNG + b"changed")
        self.call("report", exitcode=2)
        self.call("status", exitcode=2)
        self.call("reopen", "ui")
        self.assertFalse((self.run_dir / "report.html").exists())
        self.assertFalse((self.run_dir / "summary.json").exists())
        self.call("seal", "ux", exitcode=2)
        self.ui()
        self.ux()
        self.call("report", "--strict")
        self.case("code", evidence=FIX["evidence"])
        self.call("status", exitcode=2)

    def test_modified_metadata_refused(self):
        self.write("run", {"mode": "audit", "version": "1.0.0"})
        self.call("status", exitcode=2)


if __name__ == "__main__":
    unittest.main()
