"""单元测试：tools/constitution_check.py"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import constitution_check  # noqa: E402


class TestConstitutionCheck(unittest.TestCase):
    def test_current_repository_passes(self) -> None:
        ok, errs, counts = constitution_check.check_repo(REPO_ROOT)
        self.assertTrue(ok, f"当前仓库宪章核对失败：{errs}")
        self.assertIn("writing-checklist.md", counts)
        self.assertIn("learning-checklist.md", counts)

    def test_detects_mismatched_preamble_and_overflow_checklist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "charter" / "seats").mkdir(parents=True)
            (root / "checklists").mkdir(parents=True)

            (root / "charter" / "CHARTER_TEMPLATE.md").write_text(
                "<!-- 总纲·开始 -->\n1. A\n<!-- 总纲·结束 -->\n",
                encoding="utf-8",
            )
            (root / "charter" / "seats" / "SEAT_A.md").write_text(
                "<!-- 总纲·开始 -->\n1. B\n<!-- 总纲·结束 -->\n",
                encoding="utf-8",
            )
            items = "\n".join(f"{i}. 条目 {i}" for i in range(1, 12))
            (root / "checklists" / "writing-checklist.md").write_text(
                f"<!-- 常驻区·开始 -->\n{items}\n<!-- 常驻区·结束 -->\n",
                encoding="utf-8",
            )

            ok, errs, _ = constitution_check.check_repo(root)
            self.assertFalse(ok)
            joined = "\n".join(errs)
            self.assertIn("总纲区块不一致", joined)
            self.assertIn("超过上限", joined)


if __name__ == "__main__":
    unittest.main()
