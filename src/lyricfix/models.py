"""数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class CleanInfo:
    format: str = "plain"
    mojibake_repaired: bool = False
    private_tags_removed: int = 0
    promo_lines_removed: int = 0
    garbage_chars_removed: int = 0
    time_tags_normalized: int = 0
    credit_lines_removed: int = 0
    untimed_lines_removed: int = 0
    notes: List[str] = field(default_factory=list)

    def changes(self) -> Dict[str, int]:
        return {
            "private_tags_removed": self.private_tags_removed,
            "promo_lines_removed": self.promo_lines_removed,
            "garbage_chars_removed": self.garbage_chars_removed,
            "time_tags_normalized": self.time_tags_normalized,
            "credit_lines_removed": self.credit_lines_removed,
            "untimed_lines_removed": self.untimed_lines_removed,
            "mojibake_repaired": int(self.mojibake_repaired),
        }


@dataclass
class ConvertResult:
    text: str
    info: CleanInfo


@dataclass
class FileResult:
    path: str
    status: str
    format: str = ""
    reason: str = ""
    backup: str = ""
    output: str = ""
    preview: str = ""
    original: str = ""
    converted: str = ""
    changes: Dict[str, int] = field(default_factory=dict)


@dataclass
class RunOptions:
    input_dir: Path
    mode: str = "preview"
    output_dir: Optional[Path] = None
    backup_dir: Optional[Path] = None
    extensions: Tuple[str, ...] = ()
    exclude_dirs: Tuple[Path, ...] = ()
    precision: int = 2
    encoding: str = "utf-8"
    line_ending: str = "lf"
    drop_credits: bool = False
    keep_source_meta: bool = False
    overwrite_output: bool = False
    max_file_size: int = 5 * 1024 * 1024
    preview_diff_lines: int = 40
    report_path: Optional[Path] = None
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d_%H%M%S"))


@dataclass
class RunSummary:
    generated_at: str
    input_dir: str
    mode: str
    output_dir: str
    backup_dir: str
    counts: Dict[str, int]
    change_totals: Dict[str, int]
    results: List[FileResult]
    report_path: str = ""

    def render_text(self, lang: str = "zh") -> str:
        from .i18n import tr

        counts = self.counts
        changes = self.change_totals
        colon = "：" if lang == "zh" else ": "
        comma = "，" if lang == "zh" else ", "
        semi = "；" if lang == "zh" else "; "
        lines = [
            tr("stat_title", lang),
            f"{tr('stat_scanned', lang)}{colon}{counts.get('scanned', 0)}",
            f"{tr('stat_need_fix', lang)}{colon}{counts.get('need_fix', 0)}",
            f"{tr('stat_previewed', lang)}{colon}{counts.get('previewed', 0)}",
            f"{tr('stat_fixed_inplace', lang)}{colon}{counts.get('fixed_inplace', 0)}",
            f"{tr('stat_fixed_copy', lang)}{colon}{counts.get('fixed_copy', 0)}",
            f"{tr('stat_unchanged', lang)}{colon}{counts.get('unchanged', 0)}",
            (
                f"{tr('stat_skipped', lang)}{colon}{counts.get('skipped', 0)}{semi}"
                f"{tr('stat_conflict', lang)}{colon}{counts.get('conflict', 0)}{semi}"
                f"{tr('stat_errors', lang)}{colon}{counts.get('errors', 0)}"
            ),
            (
                f"{tr('stat_changes', lang)}{colon}"
                f"{tr('chg_private', lang)} {changes.get('private_tags_removed', 0)}{comma}"
                f"{tr('chg_promo', lang)} {changes.get('promo_lines_removed', 0)}{comma}"
                f"{tr('chg_garbage', lang)} {changes.get('garbage_chars_removed', 0)}{comma}"
                f"{tr('chg_time', lang)} {changes.get('time_tags_normalized', 0)}{comma}"
                f"{tr('chg_credit', lang)} {changes.get('credit_lines_removed', 0)}{comma}"
                f"{tr('chg_untimed', lang)} {changes.get('untimed_lines_removed', 0)}{comma}"
                f"{tr('chg_mojibake', lang)} {changes.get('mojibake_repaired', 0)}"
            ),
        ]
        if self.report_path:
            lines.append(f"{tr('stat_report', lang)}{colon}{self.report_path}")
        return "\n".join(lines)
