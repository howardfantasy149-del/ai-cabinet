"""单元测试：tools/sanitize_scan.py

所有模拟敏感样本均在运行时动态拼接生成，确保测试源码本身不残留敏感字面量。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import sanitize_scan  # noqa: E402


class TestSanitizeScan(unittest.TestCase):
    def test_detects_secrets_paths_session_ids_and_keywords_without_leaking_values(self) -> None:
        fake_openai = "sk-" + "AbCdEf1234567890" * 2
        fake_gh = "ghp_" + "Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4"
        fake_win_path = "D:" + "\\" + "PrivateWork" + "\\" + "secret_notes.md"
        fake_unix_path = "/" + "Users" + "/demo_user/notes/private.md"
        fake_uuid = "-".join(["12345678", "90ab", "4cde", "8f01", "23456789abcd"])
        fake_custom = "ProjectCodenameOrion"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dirty = root / "sample.md"
            dirty.write_text(
                "\n".join(
                    [
                        "正常标题",
                        f"key = {fake_openai}",
                        f"token = {fake_gh}",
                        f"win = {fake_win_path}",
                        f"mac = {fake_unix_path}",
                        f"sid = {fake_uuid}",
                        f"note about {fake_custom}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            findings, count = sanitize_scan.scan_paths([root], base_dir=root, keywords=[fake_custom])
            self.assertEqual(count, 1)

            categories = {f.category for f in findings}
            self.assertIn("SECRET_PATTERN", categories)
            self.assertIn("PERSONAL_PATH", categories)
            self.assertIn("SESSION_ID", categories)
            self.assertIn("CUSTOM_KEYWORD", categories)

            # 核心铁律：无论是文本报告还是 JSON 报告，都绝不能暴露任何敏感原值
            text_report = sanitize_scan.format_report_text(findings, count)
            json_report = json.dumps([f.__dict__ for f in findings], ensure_ascii=False)
            for raw_secret in (fake_openai, fake_gh, fake_win_path, fake_unix_path, fake_uuid, fake_custom):
                self.assertNotIn(raw_secret, text_report)
                self.assertNotIn(raw_secret, json_report)

    def test_detects_sensitive_filename_and_binary_attachment(self) -> None:
        fake_uuid = "-".join(["abcdef12", "3456", "4789", "abcd", "ef1234567890"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / f"note-{fake_uuid}.md").write_text("clean body\n", encoding="utf-8")
            (root / "attachment.pdf").write_bytes(b"%PDF-1.4\x00binary")

            findings, count = sanitize_scan.scan_paths([root], base_dir=root)
            self.assertEqual(count, 2)
            cats = {f.category for f in findings}
            self.assertIn("SESSION_ID", cats)
            self.assertIn("UNPARSEABLE_ATTACHMENT", cats)

            # 默认严格阻断二进制附件；显式 allow_binary 仅跳过二进制阻断，仍阻断 SESSION_ID
            self.assertTrue(sanitize_scan.has_blocking_findings(findings, allow_binary=False))
            bin_only = [f for f in findings if f.category == "UNPARSEABLE_ATTACHMENT"]
            self.assertTrue(sanitize_scan.has_blocking_findings(bin_only, allow_binary=False))
            self.assertFalse(sanitize_scan.has_blocking_findings(bin_only, allow_binary=True))

    def test_placeholders_do_not_false_positive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root / "config_example.md"
            clean.write_text(
                "api_key = <YOUR_API_KEY_PLACEHOLDER>\n"
                "参考链接：https://github.com/jazzenchen/agent-hud-open\n",
                encoding="utf-8",
            )
            findings, count = sanitize_scan.scan_paths([root], base_dir=root)
            self.assertEqual(count, 1)
            self.assertEqual(findings, [])

    def test_file_uri_and_windows_slash_path_do_not_double_count(self) -> None:
        uri_prefix = "file" + ":///"
        user_seg = "Users"
        win_file_uri = f"{uri_prefix}C:/{user_seg}/demo_user/doc.md"
        unix_file_uri = f"{uri_prefix}{user_seg}/demo_user/doc.md"
        win_slash = f"C:/{user_seg}/demo_user/doc.md"
        unix_plain = f"/{user_seg}/demo_user/doc.md"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample = root / "paths.md"
            sample.write_text(
                "\n".join([win_file_uri, unix_file_uri, win_slash, unix_plain]) + "\n",
                encoding="utf-8",
            )
            findings, _ = sanitize_scan.scan_paths([root], base_dir=root)
            by_line = {f.line: [x.rule_id for x in findings if x.line == f.line] for f in findings}
            self.assertEqual(by_line[1], ["local_file_uri"])
            self.assertEqual(by_line[2], ["local_file_uri"])
            self.assertEqual(by_line[3], ["windows_user_slash_path"])
            self.assertEqual(by_line[4], ["unix_home_path"])

            report = sanitize_scan.format_report_text(findings, 1)
            for raw in (win_file_uri, unix_file_uri, win_slash, unix_plain):
                self.assertNotIn(raw, report)


if __name__ == "__main__":
    unittest.main()
