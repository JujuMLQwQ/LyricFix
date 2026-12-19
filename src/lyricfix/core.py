"""歌词清洗与批量处理核心库。无第三方依赖。"""

from __future__ import annotations

import difflib
import json
import logging
import os
import re
import shutil
import time
import unicodedata
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from .constants import (
    COMMON_HAN,
    DEFAULT_EXTS,
    MAX_FILE_SIZE,
    MAX_TIME_MS,
    PRIVATE_META_KEYS,
    PUNCTUATION,
    SOURCE_MARKERS,
    STANDARD_META_KEYS,
)
from .models import CleanInfo, ConvertResult, FileResult, RunOptions, RunSummary

LOGGER = logging.getLogger("lyricfix")

LEADING_TAG_RE = re.compile(r"^\[([^\]]+)\]\s*")
TAG_RE = re.compile(r"^\s*\[([A-Za-z0-9_-]+)\s*:\s*(.*?)\]\s*$")
LRC_TIME_RE = re.compile(
    r"\[(\d{1,3}):(\d{1,2})(?:[.,:](\d{1,3}))?(?:[.,:](\d{1,3}))?\]"
)
YRC_LINE_RE = re.compile(r"^\[(\d{1,9})\s*,\s*(\d{1,9})\]")
YRC_WORD_RE = re.compile(r"\((\d{1,9})\s*,\s*(\d{1,9})\s*,\s*\d+\)")
QRC_WORD_RE = re.compile(r"<\s*(\d{1,9})\s*,\s*(\d{1,9})\s*>")
JSON_YRC_RE = re.compile(r"^\s*\{.*\}\s*$")
BASE64_LINE_RE = re.compile(r"^[A-Za-z0-9+/=]{40,}$")
URL_RE = re.compile(r"(?:https?://|orpheus://|netease://|www\.)\S+", re.I)
NETEASE_ASSET_RE = re.compile(r"p\d+\.music\.126\.net\S*", re.I)
SOURCE_TAIL_RE = re.compile(
    r"\s*(?:网易云音乐|QQ音乐|酷狗音乐|酷我音乐|咪咕音乐)\s*$", re.I
)
CREDIT_RE = re.compile(
    r"^\s*(作词|作曲|编曲|制作人|监制|混音|母带|录音|吉他|贝斯|鼓|弦乐|和声|"
    r"音频编辑|录音师|混音师|出品|发行|词|曲|op|sp)\s*[:：]",
    re.I,
)

ProgressCallback = Callable[[int, int, Path, str], None]


def quality_score(text: str) -> int:
    score = 0
    for ch in text:
        if ch in COMMON_HAN:
            score += 3
        elif ch in PUNCTUATION:
            score += 2
        elif unicodedata.category(ch) in {"Cf", "Co", "Cs", "Cn"}:
            score -= 4
        elif ch == "\ufffd":
            score -= 5
    return score


def repair_mojibake(text: str) -> Tuple[str, bool]:
    """仅在高置信度时修复常见编码错配，避免误伤正常中文。"""
    best = text
    best_score = quality_score(text)
    candidates: List[bytes] = []

    for enc in ("gb18030", "gbk", "cp1252", "latin1"):
        try:
            candidates.append(text.encode(enc))
        except UnicodeEncodeError:
            continue

    for raw in candidates:
        for dec in ("utf-8-sig", "utf-8"):
            try:
                candidate = raw.decode(dec)
            except UnicodeDecodeError:
                continue
            score = quality_score(candidate)
            if score >= best_score + 12:
                best, best_score = candidate, score

    return best, best != text


def repair_mojibake_runs(text: str) -> Tuple[str, bool]:
    """修复夹杂在正常中文中的乱码片段。"""
    kept: List[str] = []
    changed = False
    i = 0

    def suspicious(ch: str) -> bool:
        return (
            unicodedata.category(ch) in {"Lo", "So"}
            and ch not in COMMON_HAN
            and ch not in PUNCTUATION
        )

    while i < len(text):
        if not suspicious(text[i]):
            kept.append(text[i])
            i += 1
            continue
        j = i
        while j < len(text) and suspicious(text[j]):
            j += 1
        run = text[i:j]
        fixed, run_changed = repair_mojibake(run)
        kept.append(fixed if run_changed else run)
        changed = changed or run_changed
        i = j

    return "".join(kept), changed


def clean_text(text: str) -> Tuple[str, int]:
    text = unicodedata.normalize("NFC", text).replace("\ufeff", "")
    kept: List[str] = []
    removed = 0
    for ch in text:
        category = unicodedata.category(ch)
        if category == "Cc" and ch not in "\n\t":
            removed += 1
            continue
        if category in {"Cf", "Co", "Cs", "Cn"} or ch == "\ufffd":
            removed += 1
            continue
        kept.append(ch)
    text = "".join(kept)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    text = NETEASE_ASSET_RE.sub("", text)
    text = URL_RE.sub("", text)
    text = SOURCE_TAIL_RE.sub("", text).strip()
    return text, removed


def decode_bytes(data: bytes) -> Tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    for enc in ("utf-8", "gb18030", "big5", "cp1252"):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            continue
        return text, enc
    return data.decode("utf-8", errors="replace"), "utf-8/replace"


def frac_to_ms(frac: Optional[str]) -> int:
    if not frac:
        return 0
    return int(frac[:3].ljust(3, "0"))


def parse_time_token(token: str) -> Optional[int]:
    match = LRC_TIME_RE.fullmatch(token)
    if not match:
        return None
    try:
        total = (
            int(match.group(1)) * 60000
            + int(match.group(2)) * 1000
            + frac_to_ms(match.group(3))
        )
    except ValueError:
        return None
    if total < 0 or total > MAX_TIME_MS:
        return None
    return total


def format_lrc_time(ms: int, precision: int) -> str:
    ms = max(0, min(ms, MAX_TIME_MS))
    total_seconds, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(total_seconds, 60)
    if precision == 2:
        hundredths = int(round(fraction / 10.0))
        if hundredths >= 100:
            hundredths -= 100
            seconds += 1
            if seconds >= 60:
                seconds -= 60
                minutes += 1
        return f"[{minutes:02d}:{seconds:02d}.{hundredths:02d}]"
    return f"[{minutes:02d}:{seconds:02d}.{fraction:03d}]"


def parse_lrc_times(line: str, precision: int) -> Tuple[List[int], bool]:
    times: List[int] = []
    abnormal = False
    for match in LRC_TIME_RE.finditer(line):
        token = match.group(0)
        ms = parse_time_token(token)
        if ms is None:
            abnormal = True
            continue
        times.append(ms)
        if token != format_lrc_time(ms, precision):
            abnormal = True
    return times, abnormal


def split_leading_tags(line: str) -> Tuple[List[Tuple[str, str]], str]:
    tags: List[Tuple[str, str]] = []
    rest = line.strip()
    while True:
        match = LEADING_TAG_RE.match(rest)
        if not match:
            break
        inner = match.group(1)
        if ":" not in inner:
            break
        key, value = inner.split(":", 1)
        tags.append((key.strip().lower(), value.strip()))
        rest = rest[match.end():].lstrip()
    return tags, rest


def strip_leading_metadata_tags(text: str) -> Tuple[str, int]:
    """删除时间标签之后再出现的残留 [key:value] 私有或元数据标签。"""
    removed = 0
    while True:
        match = LEADING_TAG_RE.match(text)
        if not match:
            break
        inner = match.group(1)
        if ":" not in inner:
            break
        text = text[match.end():].lstrip()
        removed += 1
    return text, removed


def normalize_meta(key: str, value: str, keep_source_meta: bool) -> Optional[str]:
    value, _ = clean_text(value)
    if not value:
        return None
    if key in {"ti", "ar", "al", "length"}:
        return f"[{key}:{value}]"
    if key == "by":
        if not keep_source_meta and any(marker in value.lower() for marker in SOURCE_MARKERS):
            return None
        return f"[by:{value}]"
    if key == "offset":
        match = re.fullmatch(r"([+-]?\d+)", value)
        if not match:
            return None
        offset = int(match.group(1))
        if abs(offset) > 600000:
            return None
        return f"[offset:{offset:+d}]"
    return None


def looks_encrypted(text: str) -> bool:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    header_count = sum(1 for line in lines if TAG_RE.match(line))
    if header_count < 3:
        return False
    body = [
        line for line in lines
        if not TAG_RE.match(line) and not LRC_TIME_RE.search(line)
    ]
    if not body:
        return False
    base64_count = sum(1 for line in body if BASE64_LINE_RE.fullmatch(line))
    return base64_count / len(body) >= 0.6


def parse_yrc_line(line: str) -> Optional[Tuple[int, str]]:
    match = YRC_LINE_RE.match(line)
    if not match:
        return None
    try:
        start_ms = int(match.group(1))
    except ValueError:
        return None
    if start_ms < 0 or start_ms > MAX_TIME_MS:
        return None
    text = YRC_WORD_RE.sub("", line[match.end():])
    text, _ = clean_text(text)
    return (start_ms, text) if text else None


def parse_json_yrc_line(line: str) -> Optional[Tuple[int, str]]:
    if not JSON_YRC_RE.match(line):
        return None
    try:
        obj = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(obj, dict) or "c" not in obj or not isinstance(obj["c"], list):
        return None
    try:
        start_ms = int(obj.get("t"))
    except (TypeError, ValueError):
        return None
    if start_ms < 0 or start_ms > MAX_TIME_MS:
        return None
    pieces: List[str] = []
    for item in obj["c"]:
        if isinstance(item, dict):
            pieces.append(str(item.get("tx", "")))
        elif isinstance(item, str):
            pieces.append(item)
    text, _ = clean_text("".join(pieces))
    return (start_ms, text) if text else None


def detect_format(text: str, lines: Sequence[str]) -> str:
    if looks_encrypted(text):
        return "encrypted"
    if any(YRC_LINE_RE.match(line) or JSON_YRC_RE.match(line) for line in lines):
        return "yrc"
    if any(QRC_WORD_RE.search(line) for line in lines):
        return "qrc"
    if any(LRC_TIME_RE.search(line) for line in lines):
        return "lrc"
    return "plain"


def convert_text(
    text: str,
    precision: int = 2,
    drop_credits: bool = False,
    keep_source_meta: bool = False,
) -> ConvertResult:
    info = CleanInfo()
    repaired, changed = repair_mojibake(text)
    if changed:
        info.mojibake_repaired = True
        text = repaired

    lines = text.splitlines()
    info.format = detect_format(text, lines)
    if info.format == "encrypted":
        info.notes.append("疑似加密歌词正文，无法可靠还原，已跳过")
        return ConvertResult(text="", info=info)

    meta_out: List[str] = []
    timed: List[Tuple[int, str, int]] = []
    seen = set()

    for raw in lines:
        line = raw.strip()
        if not line:
            continue

        fixed_line, line_changed = repair_mojibake_runs(line)
        if line_changed:
            info.mojibake_repaired = True
            line = fixed_line

        tags, rest = split_leading_tags(line)
        if tags and not LRC_TIME_RE.search(line):
            for key, value in tags:
                if key in PRIVATE_META_KEYS or key not in STANDARD_META_KEYS:
                    info.private_tags_removed += 1
                    continue
                normalized = normalize_meta(key, value, keep_source_meta)
                if normalized:
                    if normalized not in meta_out:
                        meta_out.append(normalized)
                else:
                    info.private_tags_removed += 1
            if not rest:
                continue
            line = rest

        if not line:
            continue

        promo_stripped, _ = clean_text(line)
        if not promo_stripped:
            info.promo_lines_removed += 1
            continue

        json_yrc = parse_json_yrc_line(line)
        if json_yrc:
            start_ms, lyric_text = json_yrc
            if drop_credits and CREDIT_RE.match(lyric_text):
                info.credit_lines_removed += 1
            else:
                key = (start_ms, lyric_text)
                if key not in seen:
                    seen.add(key)
                    timed.append((start_ms, lyric_text, 0))
            info.time_tags_normalized += 1
            continue

        yrc = parse_yrc_line(line)
        if yrc:
            start_ms, lyric_text = yrc
            if drop_credits and CREDIT_RE.match(lyric_text):
                info.credit_lines_removed += 1
            else:
                key = (start_ms, lyric_text)
                if key not in seen:
                    seen.add(key)
                    timed.append((start_ms, lyric_text, 0))
            info.time_tags_normalized += 1
            continue

        times, abnormal = parse_lrc_times(line, precision)
        if times:
            lyric_text = LRC_TIME_RE.sub("", line)
            lyric_text, removed_tags = strip_leading_metadata_tags(lyric_text)
            info.private_tags_removed += removed_tags
            lyric_text = QRC_WORD_RE.sub("", lyric_text)
            lyric_text, garbage_removed = clean_text(lyric_text)
            info.garbage_chars_removed += garbage_removed
            if abnormal:
                info.time_tags_normalized += 1
            if not lyric_text:
                continue
            if drop_credits and CREDIT_RE.match(lyric_text):
                info.credit_lines_removed += 1
                continue
            for start_ms in times:
                key = (start_ms, lyric_text)
                if key not in seen:
                    seen.add(key)
                    timed.append((start_ms, lyric_text, 0))
            continue

        info.untimed_lines_removed += 1

    if not meta_out and not timed:
        info.notes.append("清洗后无有效歌词内容")
        return ConvertResult(text="", info=info)

    output: List[str] = list(meta_out)
    if meta_out and timed:
        output.append("")
    for start_ms, lyric_text, order in sorted(timed, key=lambda item: (item[0], item[2])):
        output.append(f"{format_lrc_time(start_ms, precision)}{lyric_text}")

    if info.mojibake_repaired:
        info.notes.append("已修复常见编码错配/乱码片段")
    info.notes.append(
        f"私有标记 {info.private_tags_removed}；推广行 {info.promo_lines_removed}；"
        f"时间标签转换/修正 {info.time_tags_normalized}；乱码字符 {info.garbage_chars_removed}"
    )
    return ConvertResult(text="\n".join(output).rstrip() + "\n", info=info)


SELF_CHECK_SAMPLE = (
    "[ti:测试]\n"
    "[by:网易云音乐]\n"
    "[offset:abc]\n"
    "[k:private-key]\n"
    "[00:00.00]作词 : 甲\n"
    "[16140,3480](16140,480,0)久(16620,420,0)未\n"
    "[00:75.00]异常时间\n"
    "[00:20.00]我<0,100>爱<100,200>你\n"
    '{"t":30000,"c":[{"tx":"作曲: "},{"tx":"乙","li":"http://p1.music.126.net/x"}]}\n'
    "[00:00.00]鎴戠殑鏃ュ織\n"
    "[k:inline][00:40.00]行内私有标记\n"
    "网易云音乐\n"
)


def self_check() -> bool:
    result = convert_text(
        SELF_CHECK_SAMPLE,
        precision=2,
        drop_credits=False,
        keep_source_meta=False,
    )
    text = result.text
    checks = [
        "[ti:测试]" in text,
        "[by:" not in text,
        "[offset:" not in text,
        "[k:" not in text,
        "[00:00.00]我的日志" in text,
        "[00:16.14]久未" in text,
        "[01:15.00]异常时间" in text,
        "[00:20.00]我爱你" in text,
        "[00:30.00]作曲:" in text,
        "[00:40.00]行内私有标记" in text,
        "网易云音乐" not in text,
        result.info.private_tags_removed >= 4,
        result.info.time_tags_normalized >= 3,
    ]
    return all(checks)


def is_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def validate_options(options: RunOptions) -> None:
    if not options.input_dir.is_dir():
        raise ValueError(f"输入目录不存在：{options.input_dir}")
    if options.mode not in {"preview", "inplace", "copy"}:
        raise ValueError(f"未知模式：{options.mode}")
    if options.mode == "copy" and not options.output_dir:
        raise ValueError("copy 模式必须指定 output_dir")
    if options.output_dir and is_under(options.output_dir, options.input_dir):
        raise ValueError("输出目录不能位于输入目录内部")
    if options.precision not in {2, 3}:
        raise ValueError("precision 只能是 2 或 3")
    if options.encoding not in {"utf-8", "utf-8-sig", "gb18030"}:
        raise ValueError("不支持的输出编码")
    if options.line_ending not in {"lf", "crlf"}:
        raise ValueError("line_ending 只能是 lf 或 crlf")
    if options.max_file_size <= 0:
        raise ValueError("max_file_size 必须为正数")


def collect_files(
    root: Path,
    extensions: Sequence[str],
    exclude_roots: Sequence[Path],
) -> List[Path]:
    files: List[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in extensions:
            continue
        if any(part.startswith(".lyric_backup_") for part in path.relative_to(root).parts[:-1]):
            continue
        if any(is_under(path, excluded) for excluded in exclude_roots):
            continue
        files.append(path)
    return sorted(files)


def make_backup(src: Path, backup_root: Path, base_root: Path) -> Path:
    rel = src.relative_to(base_root)
    dest = backup_root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        dest = dest.with_name(f"{dest.stem}_{stamp}{dest.suffix}")
    shutil.copy2(src, dest)
    return dest


def atomic_write(path: Path, text: str, encoding: str, line_ending: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    newline = "\r\n" if line_ending == "crlf" else "\n"
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{time.time_ns()}")
    try:
        with open(tmp, "w", encoding=encoding, newline="") as handle:
            handle.write(text.replace("\n", newline))
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def build_diff(original: str, converted: str, rel: Path, max_lines: int) -> str:
    diff = difflib.unified_diff(
        original.splitlines(),
        converted.splitlines(),
        fromfile=f"{rel} (原文件)",
        tofile=f"{rel} (修复后)",
        lineterm="",
        n=1,
    )
    lines = list(diff)
    if not lines:
        return "(内容无变化)"
    if len(lines) > max_lines:
        lines = lines[:max_lines] + [f"... 已省略 {len(lines) - max_lines} 行 diff ..."]
    return "\n".join(lines)


def write_report(summary: RunSummary, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(summary), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def process_directory(
    options: RunOptions,
    progress: Optional[ProgressCallback] = None,
) -> RunSummary:
    validate_options(options)
    input_root = options.input_dir.resolve()
    extensions = tuple(options.extensions or DEFAULT_EXTS)
    exclude_roots = [path.resolve() for path in options.exclude_dirs]

    output_root = options.output_dir.resolve() if options.output_dir else None
    backup_root: Optional[Path] = None
    if options.backup_dir:
        backup_root = options.backup_dir.resolve()
    elif options.mode == "inplace":
        backup_root = input_root / f".lyric_backup_{options.timestamp}"
    elif options.mode == "copy" and output_root:
        backup_root = output_root / f".lyric_backup_{options.timestamp}"

    if output_root:
        exclude_roots.append(output_root)
    if backup_root:
        exclude_roots.append(backup_root)

    files = collect_files(input_root, extensions, exclude_roots)
    LOGGER.info("扫描完成：%d 个候选文件，根目录=%s", len(files), input_root)

    counts: Counter = Counter({
        key: 0 for key in (
            "scanned", "need_fix", "previewed", "fixed_inplace", "fixed_copy",
            "unchanged", "skipped", "conflict", "errors",
        )
    })
    change_totals: Counter = Counter({
        key: 0 for key in (
            "private_tags_removed", "promo_lines_removed", "garbage_chars_removed",
            "time_tags_normalized", "credit_lines_removed", "untimed_lines_removed",
            "mojibake_repaired",
        )
    })
    results: List[FileResult] = []

    for index, path in enumerate(files, start=1):
        rel = path.relative_to(input_root)
        current_status = "unknown"
        counts["scanned"] += 1
        try:
            size = path.stat().st_size
            if size > options.max_file_size:
                counts["skipped"] += 1
                current_status = "skipped"
                results.append(FileResult(str(rel), "skipped", reason=f"文件过大 {size} bytes"))
                LOGGER.warning("跳过（文件过大）：%s (%d bytes)", rel, size)
                continue

            data = path.read_bytes()
            original, _encoding = decode_bytes(data)
            converted = convert_text(
                original,
                precision=options.precision,
                drop_credits=options.drop_credits,
                keep_source_meta=options.keep_source_meta,
            )
            info = converted.info

            if converted.info.format == "encrypted":
                counts["skipped"] += 1
                current_status = "skipped"
                results.append(FileResult(str(rel), "skipped", format=info.format, reason="疑似加密歌词正文，未改写"))
                LOGGER.warning("跳过（疑似加密）：%s", rel)
                continue

            if not converted.text.strip():
                counts["skipped"] += 1
                current_status = "skipped"
                results.append(FileResult(str(rel), "skipped", format=info.format, reason="清洗后无有效内容"))
                LOGGER.warning("跳过（无有效内容）：%s", rel)
                continue

            if converted.text == original:
                counts["unchanged"] += 1
                current_status = "unchanged"
                results.append(FileResult(str(rel), "unchanged", format=info.format))
                continue

            counts["need_fix"] += 1
            change_totals.update(info.changes())

            if options.mode == "preview":
                counts["previewed"] += 1
                current_status = "preview"
                results.append(FileResult(
                    str(rel), "preview", format=info.format,
                    preview=build_diff(original, converted.text, rel, options.preview_diff_lines),
                    original=original,
                    converted=converted.text,
                    changes=info.changes(),
                ))
                LOGGER.info("%s：%s", rel, "；".join(info.notes))
                continue

            if options.mode == "inplace":
                if backup_root is None:
                    raise RuntimeError("备份目录未初始化")
                backup = make_backup(path, backup_root, input_root)
                atomic_write(path, converted.text, options.encoding, options.line_ending)
                counts["fixed_inplace"] += 1
                current_status = "fixed_inplace"
                results.append(FileResult(
                    str(rel), "fixed_inplace", format=info.format,
                    backup=str(backup), changes=info.changes(),
                ))
                LOGGER.info("已原地修复：%s；备份：%s", rel, backup)
                continue

            if output_root is None:
                raise RuntimeError("输出目录未初始化")
            dest = output_root / rel
            dest_exists = dest.exists()
            if dest_exists and not options.overwrite_output:
                counts["conflict"] += 1
                current_status = "conflict"
                results.append(FileResult(str(rel), "conflict", reason="目标文件已存在"))
                LOGGER.warning("跳过（目标已存在）：%s -> %s", rel, dest)
                continue

            backup = ""
            if dest_exists and backup_root is not None:
                backup = str(make_backup(dest, backup_root, output_root))
            atomic_write(dest, converted.text, options.encoding, options.line_ending)
            counts["fixed_copy"] += 1
            current_status = "fixed_copy"
            results.append(FileResult(
                str(rel), "fixed_copy", format=info.format,
                backup=backup, output=str(dest), changes=info.changes(),
            ))
            LOGGER.info("已输出：%s -> %s%s", rel, dest, f"；备份：{backup}" if backup else "")

        except Exception as exc:  # noqa: BLE001 - 单文件失败不中断整批
            counts["errors"] += 1
            current_status = "error"
            results.append(FileResult(str(rel), "error", reason=f"{type(exc).__name__}: {exc}"))
            LOGGER.exception("处理失败：%s", rel)
        finally:
            if progress:
                progress(index, len(files), path, current_status)

    summary = RunSummary(
        generated_at=datetime.now().isoformat(timespec="seconds"),
        input_dir=str(input_root),
        mode=options.mode,
        output_dir=str(output_root) if output_root else "",
        backup_dir=str(backup_root) if backup_root else "",
        counts=dict(counts),
        change_totals=dict(change_totals),
        results=results,
    )
    if options.report_path:
        resolved_report = options.report_path.resolve()
        summary.report_path = str(resolved_report)
        write_report(summary, resolved_report)

    return summary
