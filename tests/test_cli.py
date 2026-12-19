"""CLI 冒烟测试。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


class CliTests(unittest.TestCase):
    def run_cli(self, args: List[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, "-m", "lyricfix", *args],
            cwd=str(cwd),
            env=env,
            text=True,
            capture_output=True,
        )

    def test_version_and_self_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            version = self.run_cli(["--version"], cwd)
            self.assertEqual(version.returncode, 0)
            self.assertIn("LyricFix", version.stdout)

            self_test = self.run_cli(["--self-test"], cwd)
            self.assertEqual(self_test.returncode, 0)
            self.assertIn("self-test OK", self_test.stdout)

    def test_preview_mode_reports_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            input_dir = root / "music"
            input_dir.mkdir()
            (input_dir / "a.lrc").write_text(
                "[by:网易云音乐]\n[00:01.0]测试\n",
                encoding="utf-8",
            )
            result = self.run_cli([
                "--input", str(input_dir),
                "--preview",
                "--no-report",
                "--log", str(root / "run.log"),
            ], root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("需修复：1", result.stdout)
            self.assertIn("已预览：1", result.stdout)
            self.assertIn("[00:01.00]测试", result.stdout)


if __name__ == "__main__":
    unittest.main()
