"""命令行入口。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .constants import DEFAULT_EXTS, DEFAULT_INPUT, MAX_FILE_SIZE
from .core import self_check, process_directory
from .logging_utils import configure_logging
from .models import RunOptions
from .version import APP_NAME, APP_NAME_EN, VERSION


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lyricfix",
        description=f"{APP_NAME} — 批量修复网易云歌词为标准 LRC。默认仅预览。",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME_EN} v{VERSION}")
    parser.add_argument("--gui", action="store_true", help="启动图形界面")
    parser.add_argument("--self-test", action="store_true", help="运行内置样例自检后退出")
    parser.add_argument("--input", default=DEFAULT_INPUT, help="待扫描根目录")

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="仅预览，不写文件（默认）")
    mode.add_argument("--inplace", action="store_true", help="原地覆盖，覆盖前自动备份")
    mode.add_argument("--output-dir", help="输出到新目录，保留相对目录结构")

    parser.add_argument("--backup-dir", help="备份目录；覆盖时使用")
    parser.add_argument("--extensions", default=",".join(DEFAULT_EXTS), help="扫描扩展名，逗号分隔")
    parser.add_argument("--exclude", action="append", default=[], help="排除目录，可重复")
    parser.add_argument("--precision", type=int, choices=(2, 3), default=2, help="时间戳小数位")
    parser.add_argument("--encoding", choices=("utf-8", "utf-8-sig", "gb18030"), default="utf-8")
    parser.add_argument("--line-ending", choices=("lf", "crlf"), default="lf")
    parser.add_argument("--drop-credits", action="store_true", help="删除作词/作曲等制作信息行")
    parser.add_argument("--keep-source-meta", action="store_true", help="保留来源标记")
    parser.add_argument("--overwrite-output", action="store_true", help="允许覆盖输出目录已有文件")
    parser.add_argument("--max-file-size", type=int, default=MAX_FILE_SIZE, help="单文件最大字节数")
    parser.add_argument("--diff-lines", type=int, default=40, help="每文件最多显示 diff 行数")
    parser.add_argument("--log", default="lyricfix.log", help="日志文件路径")
    parser.add_argument("--report", default="lyricfix_report.json", help="JSON 报告路径")
    parser.add_argument("--no-report", action="store_true", help="不写 JSON 报告")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
    )
    return parser


def build_options(args: argparse.Namespace) -> RunOptions:
    if args.inplace:
        mode = "inplace"
    elif args.output_dir:
        mode = "copy"
    else:
        mode = "preview"

    extensions = tuple(
        ext.strip().lower() for ext in args.extensions.split(",") if ext.strip()
    )
    return RunOptions(
        input_dir=Path(args.input),
        mode=mode,
        output_dir=Path(args.output_dir) if args.output_dir else None,
        backup_dir=Path(args.backup_dir) if args.backup_dir else None,
        extensions=extensions,
        exclude_dirs=tuple(Path(item) for item in args.exclude),
        precision=args.precision,
        encoding=args.encoding,
        line_ending=args.line_ending,
        drop_credits=args.drop_credits,
        keep_source_meta=args.keep_source_meta,
        overwrite_output=args.overwrite_output,
        max_file_size=args.max_file_size,
        preview_diff_lines=args.diff_lines,
        report_path=None if args.no_report else Path(args.report),
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        ok = self_check()
        print("self-test OK" if ok else "self-test FAILED")
        return 0 if ok else 1

    if args.gui:
        try:
            from .gui import main as gui_main
        except ImportError as exc:
            print(f"图形界面不可用：{exc}", file=sys.stderr)
            return 2
        return gui_main()

    configure_logging(Path(args.log), args.log_level)

    try:
        options = build_options(args)
        summary = process_directory(options)
    except (ValueError, OSError) as exc:
        print(f"参数或路径错误：{exc}", file=sys.stderr)
        return 2

    for result in summary.results:
        if result.status == "preview":
            print(f"\n===== {result.path} [{result.format}] =====")
            print(result.preview)

    print(summary.render_text())
    return 1 if summary.counts.get("errors", 0) else 0


if __name__ == "__main__":
    sys.exit(main())
