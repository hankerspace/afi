import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


RELEASE = Path(__file__).resolve().parents[1] / "tools/release.py"


class Release(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_isolated_installation_and_collision(self):
        dest = self.root / "my skills"
        cmd = [sys.executable, RELEASE, "install", "--dest", dest]
        subprocess.run(cmd, check=True, capture_output=True)
        skill = dest / "afi"
        subprocess.run(cmd, check=True, capture_output=True)
        result = subprocess.check_output(
            [sys.executable, skill / "scripts/afi.py", "--help"], cwd=self.root, encoding="utf-8"
        )
        self.assertIn("seal", result)
        marker = skill / "SKILL.md"
        marker.write_text("custom")
        self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        self.assertEqual(marker.read_text(), "custom")

    def test_deterministic_archives_and_rebuild_from_source(self):
        cmd = [sys.executable, RELEASE, "build", "--out", self.root]
        subprocess.run(cmd, check=True, capture_output=True)
        first = (self.root / "SHA256SUMS").read_text()
        self.assertEqual(len(first.splitlines()), 2)
        for line in first.splitlines():
            digest, name = line.split()
            archive = self.root / name
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), digest)
            with zipfile.ZipFile(archive) as package:
                files = package.namelist()
                self.assertFalse(any("node_modules" in f or "__pycache__" in f or ".git/" in f for f in files))
                if "project-" in name:
                    self.assertIn("AFI/action.yml", files)
                    self.assertIn("AFI/.github/workflows/release.yml", files)
                    package.extractall(self.root)
                else:
                    self.assertIn("afi/SKILL.md", files)
                    self.assertIn("afi/agents/openai.yaml", files)
                    self.assertTrue(all(f.startswith("afi/") for f in files))
        cmd[1] = self.root / "AFI/tools/release.py"
        subprocess.run(cmd, check=True, capture_output=True)
        self.assertEqual((self.root / "SHA256SUMS").read_text(), first)


if __name__ == "__main__":
    unittest.main()
