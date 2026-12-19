"""核心清洗与批量处理测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lyricfix.core import convert_text, process_directory, self_check  # noqa: E402
from lyricfix.models import RunOptions  # noqa: E402


class ConvertTextTests(unittest.TestCase):
    def test_self_check(self) -> None:
        self.assertTrue(self_check())

    def test_yrc_word_tags_to_lrc(self) -> None:
        source = "[16140,3480](16140,480,0)久(16620,420,0)未\n"
        result = convert_text(source)
        self.assertIn("[00:16.14]久未", result.text)
        self.assertEqual(result.info.format, "yrc")

    def test_yrc_json_strips_private_urls(self) -> None:
        source = '{"t":30000,"c":[{"tx":"作词: "},{"tx":"乙","li":"http://p1.music.126.net/x"}]}\n'
        result = convert_text(source)
        self.assertIn("[00:30.00]作词: 乙", result.text)
        self.assertNotIn("http", result.text)

    def test_qrc_inline_word_tags(self) -> None:
        source = "[00:01.00]我<0,100>爱<100,200>你\n"
        result = convert_text(source)
        self.assertIn("[00:01.00]我爱你", result.text)
        self.assertEqual(result.info.format, "qrc")

    def test_mixed_mojibake_is_repaired(self) -> None:
        source = "[00:00.00]正常文本 鎴戠殑鏃ュ織\n"
        result = convert_text(source)
        self.assertIn("我的日志", result.text)
        self.assertTrue(result.info.mojibake_repaired)

    def test_abnormal_time_and_private_meta(self) -> None:
        source = (
            "[ti:样例]\n[by:网易云音乐]\n[k:secret]\n"
            "[00:75.00]异常时间\n"
        )
        result = convert_text(source)
        self.assertIn("[ti:样例]", result.text)
        self.assertNotIn("[by:", result.text)
        self.assertNotIn("[k:", result.text)
        self.assertIn("[01:15.00]异常时间", result.text)

    def test_inline_private_tag_after_time_is_removed(self) -> None:
        source = "[k:inline][00:40.00]行内私有标记\n"
        result = convert_text(source)
        self.assertIn("[00:40.00]行内私有标记", result.text)
        self.assertNotIn("[k:", result.text)
        self.assertGreaterEqual(result.info.private_tags_removed, 1)

    def test_encrypted_content_is_detected(self) -> None:
        source = (
            "[id:123]\n[ti:加密]\n[ar:测试]\n[al:测试]\n[k:abc]\n"
            + ("QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=" * 2) + "\n"
        )
        result = convert_text(source)
        self.assertEqual(result.info.format, "encrypted")
        self.assertEqual(result.text, "")


class ProcessDirectoryTests(unittest.TestCase):
    def test_inplace_backup_and_copy_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            input_dir = root / "in"
            output_dir = root / "out"
            (input_dir / "sub").mkdir(parents=True)
            (input_dir / "a.lrc").write_text(
                "[ti:样例]\n[by:网易云音乐]\n[00:00.00]鎴戠殑鏃ュ織\n",
                encoding="utf-8",
            )
            (input_dir / "sub" / "b.lrc").write_text(
                "[00:01.00]我<0,100>爱<100,200>你\n",
                encoding="utf-8",
            )

            inplace = process_directory(RunOptions(
                input_dir=input_dir,
                mode="inplace",
                timestamp="test_inplace",
            ))
            self.assertEqual(inplace.counts.get("fixed_inplace"), 2)
            self.assertEqual(inplace.counts.get("errors"), 0)
            backups = list((input_dir / ".lyric_backup_test_inplace").rglob("*.lrc"))
            self.assertEqual(len(backups), 2)

            copied = process_directory(RunOptions(
                input_dir=input_dir,
                mode="copy",
                output_dir=output_dir,
                timestamp="test_copy",
            ))
            self.assertEqual(copied.counts.get("fixed_copy"), 0)
            self.assertEqual(copied.counts.get("unchanged"), 2)
            self.assertIn("我的日志", (input_dir / "a.lrc").read_text(encoding="utf-8"))

            # 用未修复的原始样例验证 copy 模式
            original_dir = root / "original"
            original_dir.mkdir()
            (original_dir / "c.lrc").write_text(
                "[00:02.00]我<0,100>爱<100,200>你\n",
                encoding="utf-8",
            )
            copy_summary = process_directory(RunOptions(
                input_dir=original_dir,
                mode="copy",
                output_dir=output_dir,
                timestamp="test_copy",
            ))
            self.assertEqual(copy_summary.counts.get("fixed_copy"), 1)
            self.assertIn("我爱你", (output_dir / "c.lrc").read_text(encoding="utf-8"))

    def test_conflict_without_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            input_dir = root / "in"
            output_dir = root / "out"
            input_dir.mkdir()
            output_dir.mkdir()
            (input_dir / "a.lrc").write_text("[00:01.00]测试\n", encoding="utf-8")
            (input_dir / "a.lrc").write_text("[00:01.0]测试\n", encoding="utf-8")
            (output_dir / "a.lrc").write_text("已存在\n", encoding="utf-8")

            summary = process_directory(RunOptions(
                input_dir=input_dir,
                mode="copy",
                output_dir=output_dir,
            ))
            self.assertEqual(summary.counts.get("conflict"), 1)
            self.assertEqual((output_dir / "a.lrc").read_text(encoding="utf-8"), "已存在\n")

    def test_preview_result_keeps_before_and_after(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            input_dir = Path(tmp) / "in"
            input_dir.mkdir()
            (input_dir / "a.lrc").write_text("[00:01.0]测试\n", encoding="utf-8")
            summary = process_directory(RunOptions(input_dir=input_dir, mode="preview"))
            preview = next(item for item in summary.results if item.status == "preview")
            self.assertIn("[00:01.0]测试", preview.original)
            self.assertIn("[00:01.00]测试", preview.converted)


if __name__ == "__main__":
    unittest.main()
