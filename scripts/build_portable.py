#!/usr/bin/env python3
"""构建单文件 zipapp 便携包。"""

from __future__ import annotations

import shutil
import sys
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "lyricfix"
DIST = ROOT / "dist"

MAIN_PY = '''"""LyricFix zipapp 入口。"""
import sys

from lyricfix.cli import main as cli_main

if len(sys.argv) > 1 and sys.argv[1] == "gui":
    from lyricfix.gui import main as gui_main
    sys.exit(gui_main(sys.argv[2:]))
sys.exit(cli_main())
'''


def main() -> int:
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / "lyricfix.pyz"
    with tempfile.TemporaryDirectory(prefix="lyricfix-build-") as tmp_name:
        staging = Path(tmp_name)
        (staging / "__main__.py").write_text(MAIN_PY, encoding="utf-8")
        shutil.copytree(
            SRC,
            staging / "lyricfix",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        zipapp.create_archive(
            staging,
            target=target,
            interpreter="/usr/bin/env python3",
            compressed=True,
        )
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
