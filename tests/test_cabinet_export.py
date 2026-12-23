"""单元测试：tools/cabinet_export.py"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import cabinet_export  # noqa: E402


def _make_writable_for_cleanup(root: Path) -> None:
    if not root.exists():
        return
    for p in root.rglob("*"):
        try:
            os.chmod(p, stat.S_IWUSR | stat.S_IREAD)
        except OSError:
            pass


class TestCabinetExport(unittest.TestCase):
    def test_factcheck_blocks_when_sources_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            out = base / "handoffs"
            proj.mkdir()
            draft = proj / "draft_v1.md"
            draft.write_text("活动周五截止报名。\n", encoding="utf-8")

            with self.assertRaises(cabinet_export.ExportError) as ctx:
                cabinet_export.export_handoff(
                    task_type="writing-factcheck",
                    title="club-notice",
                    drafts=[draft],
                    sources=[],
                    extras=[],
                    out_dir=out,
                    project_root=proj,
                )
            self.assertIn("缺少必要原始依据", str(ctx.exception))
            self.assertFalse(out.exists())

    def test_export_creates_readonly_copy_hashes_and_preserves_versions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            out = base / "handoffs"
            proj.mkdir()
            src = proj / "club_brochure.md"
            d1 = proj / "draft_v1.md"
            d2 = proj / "draft_v2.md"
            src.write_text("地点：校图书馆。\n", encoding="utf-8")
            d1.write_text("地点：校图书馆，周五截止报名。\n", encoding="utf-8")
            d2.write_text("地点：校图书馆，现场签到入场。\n", encoding="utf-8")

            try:
                res1 = cabinet_export.export_handoff(
                    task_type="writing-factcheck",
                    title="club-notice",
                    drafts=[d1],
                    sources=[src],
                    extras=[],
                    out_dir=out,
                    project_root=proj,
                )
                self.assertEqual(res1["version"], "v1")
                dir1 = Path(str(res1["export_dir"]))
                self.assertTrue((dir1 / "MANIFEST.json").exists())
                self.assertTrue((dir1 / "HANDOFF_SUMMARY.md").exists())
                self.assertTrue((dir1 / "checklist" / "writing-checklist.md").exists())

                # 校验只读副本已生效，原件保持可写未被改动
                exported_draft = dir1 / "draft" / "draft_v1.md"
                if os.name == "nt":
                    attrs = exported_draft.stat().st_file_attributes
                    self.assertTrue(bool(attrs & stat.FILE_ATTRIBUTE_READONLY))
                else:
                    self.assertFalse(bool(exported_draft.stat().st_mode & stat.S_IWUSR))

                manifest = json.loads((dir1 / "MANIFEST.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["version"], "v1")
                self.assertEqual(len(manifest["files"]), 3)

                # 改稿重导应自动生成 v2 且保留 v1
                res2 = cabinet_export.export_handoff(
                    task_type="writing-factcheck",
                    title="club-notice",
                    drafts=[d2],
                    sources=[src],
                    extras=[],
                    out_dir=out,
                    project_root=proj,
                )
                self.assertEqual(res2["version"], "v2")
                self.assertTrue(dir1.exists())
                self.assertTrue(Path(str(res2["export_dir"])).exists())
            finally:
                _make_writable_for_cleanup(out)

    def test_rejects_out_dir_inside_project_and_duplicate_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            sub_a = proj / "a"
            sub_b = proj / "b"
            sub_a.mkdir(parents=True)
            sub_b.mkdir(parents=True)
            f1 = sub_a / "same.md"
            f2 = sub_b / "same.md"
            f1.write_text("content 1\n", encoding="utf-8")
            f2.write_text("content 2\n", encoding="utf-8")

            # 1. 输出目录位于原项目内部 -> 拒绝
            with self.assertRaises(cabinet_export.ExportError) as ctx1:
                cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="inside-check",
                    drafts=[f1],
                    sources=[],
                    extras=[],
                    out_dir=proj / "inside_out",
                    project_root=proj,
                )
            self.assertIn("原项目之外", str(ctx1.exception))

            # 2. 同组内重名文件 -> 拒绝覆盖
            with self.assertRaises(cabinet_export.ExportError) as ctx2:
                cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="dup-check",
                    drafts=[f1, f2],
                    sources=[],
                    extras=[],
                    out_dir=base / "handoffs",
                    project_root=proj,
                )
            self.assertIn("重名文件", str(ctx2.exception))

    def test_learning_exam_blocks_lecture_or_answer_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "study"
            proj.mkdir()
            summary = proj / "my_summary.md"
            lecture = proj / "02_sol_lecture.md"
            summary.write_text("今天我学会了极限的定义。\n", encoding="utf-8")
            lecture.write_text("讲师推导过程。\n", encoding="utf-8")

            with self.assertRaises(cabinet_export.ExportError) as ctx:
                cabinet_export.export_handoff(
                    task_type="learning-exam",
                    title="limit-exam",
                    drafts=[summary],
                    sources=[lecture],
                    extras=[],
                    out_dir=base / "handoffs",
                    project_root=proj,
                )
            self.assertIn("学习考核模式拦截", str(ctx.exception))

    def test_readonly_failure_aborts_and_cleans_up_partial_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            out = base / "handoffs"
            proj.mkdir()
            draft = proj / "draft.md"
            draft.write_text("正文内容\n", encoding="utf-8")

            def _failing_readonly(_p: Path) -> None:
                raise cabinet_export.ExportError("模拟只读设置失败")

            with self.assertRaises(cabinet_export.ExportError) as ctx:
                cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="ro-fail",
                    drafts=[draft],
                    sources=[],
                    extras=[],
                    out_dir=out,
                    project_root=proj,
                    readonly_fn=_failing_readonly,
                )
            self.assertIn("模拟只读设置失败", str(ctx.exception))
            # 确保没有留下任何半成品目录
            if out.exists():
                self.assertEqual(list(out.iterdir()), [])

    def test_blocks_out_of_bounds_markdown_link_and_sensitive_content(self) -> None:
        fake_key = "sk-" + "XyZ1234567890AbCdEf12345"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            sub = proj / "sub"
            sub.mkdir(parents=True)

            oob = sub / "oob.md"
            oob.write_text("参考 [外部文件](../secret_not_selected.md)\n", encoding="utf-8")
            with self.assertRaises(cabinet_export.ExportError) as ctx1:
                cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="oob-link",
                    drafts=[oob],
                    sources=[],
                    extras=[],
                    out_dir=base / "handoffs",
                    project_root=proj,
                )
            self.assertIn("外部相对路径", str(ctx1.exception))

            dirty = sub / "dirty.md"
            dirty.write_text(f"误贴密钥：{fake_key}\n", encoding="utf-8")
            with self.assertRaises(cabinet_export.ExportError) as ctx2:
                cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="dirty-draft",
                    drafts=[dirty],
                    sources=[],
                    extras=[],
                    out_dir=base / "handoffs",
                    project_root=proj,
                )
            self.assertIn("脱敏扫描未通过", str(ctx2.exception))
            self.assertNotIn(fake_key, str(ctx2.exception))

    def test_collects_all_out_of_bounds_links_in_single_error(self) -> None:
        uri_prefix = "file" + ":///"
        user_seg = "Users"
        abs_uri = f"{uri_prefix}C:/{user_seg}/demo_user/private.md"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            sub = proj / "sub"
            sub.mkdir(parents=True)
            (proj / "existing_ref.md").write_text("ref\n", encoding="utf-8")

            draft = sub / "multi_oob.md"
            draft.write_text(
                f"第一处 [存在外部](../existing_ref.md)\n"
                f"第二处 [死链](../missing_ref.md)\n"
                f"第三处 [本地绝对]({abs_uri})\n",
                encoding="utf-8",
            )

            with self.assertRaises(cabinet_export.ExportError) as ctx:
                cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="multi-oob",
                    drafts=[draft],
                    sources=[],
                    extras=[],
                    out_dir=base / "handoffs",
                    project_root=proj,
                )
            msg = str(ctx.exception)
            self.assertIn("发现 3 处越界或未纳入导出的外部链接", msg)
            self.assertIn("line 1", msg)
            self.assertIn("line 2", msg)
            self.assertIn("line 3", msg)
            self.assertIn("目标存在，可补入 --source", msg)
            self.assertIn("疑似历史死链", msg)
            # 绝对路径原值绝不能泄露到报错里
            self.assertNotIn(abs_uri, msg)

    def test_allow_external_links_permits_export_and_records_in_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            sub = proj / "sub"
            out = base / "handoffs"
            sub.mkdir(parents=True)

            draft = sub / "legacy.md"
            draft.write_text(
                "历史链接1 [旧稿](../old_a.md)\n历史链接2 [旧表](../old_b.md)\n",
                encoding="utf-8",
            )
            try:
                res = cabinet_export.export_handoff(
                    task_type="writing-critique",
                    title="legacy-ok",
                    drafts=[draft],
                    sources=[],
                    extras=[],
                    out_dir=out,
                    project_root=proj,
                    allow_external_links=True,
                )
                self.assertTrue(res["allow_external_links"])
                self.assertEqual(res["external_link_warnings"], 2)
                self.assertIn("--allow-external-links", str(res["handoff_message"]))

                dir1 = Path(str(res["export_dir"]))
                manifest = json.loads((dir1 / "MANIFEST.json").read_text(encoding="utf-8"))
                self.assertTrue(manifest["allow_external_links"])
                self.assertEqual(manifest["external_link_warnings"], 2)
                self.assertFalse(manifest["blind_mode"])
            finally:
                _make_writable_for_cleanup(out)

    def test_blind_mode_anonymizes_drafts_without_leaking_original_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            out = base / "handoffs"
            proj.mkdir()

            d1 = proj / "01_claude_opus_draft.md"
            d2 = proj / "02_gemini_neon_alt.md"
            extra = proj / "gpt_appendix.txt"
            src = proj / "club_brochure.md"
            d1.write_text("版本甲正文。\n", encoding="utf-8")
            d2.write_text("版本乙正文。\n", encoding="utf-8")
            extra.write_text("附注信息。\n", encoding="utf-8")
            src.write_text("原始简章依据。\n", encoding="utf-8")

            try:
                res = cabinet_export.export_handoff(
                    task_type="writing-factcheck",
                    title="club-notice",
                    drafts=[d1, d2],
                    sources=[src],
                    extras=[extra],
                    out_dir=out,
                    project_root=proj,
                    blind=True,
                )
                self.assertTrue(res["blind_mode"])
                self.assertEqual(len(res["blind_mapping"]), 3)  # type: ignore[arg-type]

                dir1 = Path(str(res["export_dir"]))
                # draft/ 与 extra/ 匿名化，sources/ 保留原名便于核对引文
                self.assertTrue((dir1 / "draft" / "draft_01.md").exists())
                self.assertTrue((dir1 / "draft" / "draft_02.md").exists())
                self.assertTrue((dir1 / "extra" / "extra_01.txt").exists())
                self.assertTrue((dir1 / "sources" / "club_brochure.md").exists())
                self.assertFalse((dir1 / "draft" / d1.name).exists())
                self.assertFalse((dir1 / "extra" / extra.name).exists())

                # 导出目录内的 MANIFEST、SUMMARY 与交接语绝不能泄露原文件名
                manifest_text = (dir1 / "MANIFEST.json").read_text(encoding="utf-8")
                summary_text = (dir1 / "HANDOFF_SUMMARY.md").read_text(encoding="utf-8")
                handoff_text = str(res["handoff_message"])
                for secret_name in (d1.name, d2.name, extra.name):
                    self.assertNotIn(secret_name, manifest_text)
                    self.assertNotIn(secret_name, summary_text)
                    self.assertNotIn(secret_name, handoff_text)

                manifest = json.loads(manifest_text)
                self.assertTrue(manifest["blind_mode"])
                self.assertIn("--blind", handoff_text)

                # SHA-256 与原文件严格一致，用户可在本地对照核验
                hashes = {item["relative_path"]: item["sha256"] for item in manifest["files"]}
                self.assertEqual(hashes["draft/draft_01.md"], cabinet_export.sha256_file(d1))
                self.assertEqual(hashes["draft/draft_02.md"], cabinet_export.sha256_file(d2))
                self.assertEqual(hashes["extra/extra_01.txt"], cabinet_export.sha256_file(extra))
            finally:
                _make_writable_for_cleanup(out)

    def test_cli_dry_run_supports_optional_blind_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            proj = base / "proj"
            out = base / "handoffs"
            proj.mkdir()
            d1 = proj / "sol_draft.md"
            d1.write_text("待审内容。\n", encoding="utf-8")

            rc_default = cabinet_export.main(
                [
                    "--task-type",
                    "writing-critique",
                    "--title",
                    "default-check",
                    "--draft",
                    str(d1),
                    "--out-dir",
                    str(out),
                    "--project-root",
                    str(proj),
                    "--dry-run",
                ]
            )
            self.assertEqual(rc_default, 0)

            rc_blind = cabinet_export.main(
                [
                    "--task-type",
                    "writing-critique",
                    "--title",
                    "blind-check",
                    "--draft",
                    str(d1),
                    "--out-dir",
                    str(out),
                    "--project-root",
                    str(proj),
                    "--blind",
                    "--dry-run",
                ]
            )
            self.assertEqual(rc_blind, 0)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
