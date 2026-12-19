"""PyInstaller 入口：无参数启动 GUI，带 CLI 参数时走命令行。"""

from __future__ import annotations

import sys

from lyricfix.cli import main as cli_main
from lyricfix.gui import main as gui_main

CLI_FLAGS = {
    "--version", "--self-test", "--input", "--preview", "--inplace",
    "--output-dir", "--help", "--backup-dir", "--extensions", "--exclude",
    "--precision", "--encoding", "--line-ending", "--drop-credits",
    "--keep-source-meta", "--overwrite-output", "--max-file-size",
    "--diff-lines", "--log", "--report", "--no-report", "--log-level",
}


def main() -> int:
    args = sys.argv[1:]
    if any(arg in CLI_FLAGS for arg in args):
        return cli_main(args)
    return gui_main(args)


if __name__ == "__main__":
    sys.exit(main())
