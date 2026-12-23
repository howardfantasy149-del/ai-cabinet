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


if __name__ == "__main__":
    unittest.main()
