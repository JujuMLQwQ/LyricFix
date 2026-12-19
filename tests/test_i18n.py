"""双语与统计文案测试。"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lyricfix.i18n import TEXTS, tr  # noqa: E402
from lyricfix.models import RunSummary  # noqa: E402


class I18nTests(unittest.TestCase):
    def test_required_keys_present(self) -> None:
        required = {
            "app_title", "paths_title", "input_dir", "output_dir", "backup_dir",
            "preview", "inplace", "copy", "options_title", "precision", "encoding",
            "line_ending", "drop_credits", "keep_source_meta", "overwrite_output",
            "preview_button", "run_button", "self_test", "clear_output",
            "tab_result", "tab_preview", "tab_log", "tab_about", "tab_changelog",
            "refresh_log", "open_log", "app_subtitle", "about_desc",
            "stat_title", "stat_scanned", "stat_need_fix", "stat_report",
        }
        self.assertTrue(required <= set(TEXTS["zh"]))
        self.assertTrue(required <= set(TEXTS["en"]))

    def test_english_has_no_han(self) -> None:
        han = re.compile(r"[\u4e00-\u9fff]")
        for key, value in TEXTS["en"].items():
            self.assertIsNone(han.search(value), f"English key {key} contains Han")

    def test_tr_fallback(self) -> None:
        self.assertEqual(tr("app_title", "zh"), TEXTS["zh"]["app_title"])
        self.assertEqual(tr("app_title", "en"), TEXTS["en"]["app_title"])
        self.assertEqual(tr("missing_key", "xx"), "missing_key")

    def test_summary_render_bilingual(self) -> None:
        summary = RunSummary(
            generated_at="2026-12-19T00:00:00",
            input_dir="in",
            mode="preview",
            output_dir="",
            backup_dir="",
            counts={"scanned": 1},
            change_totals={"private_tags_removed": 2},
            results=[],
        )
        zh = summary.render_text("zh")
        en = summary.render_text("en")
        self.assertIn("扫描文件：1", zh)
        self.assertIn("Scanned files: 1", en)
        self.assertNotIn("扫描文件", en)


if __name__ == "__main__":
    unittest.main()
