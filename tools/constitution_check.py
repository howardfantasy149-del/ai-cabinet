#!/usr/bin/env python3
"""AI Cabinet 通用章程总纲一致性与检查清单上限核对工具（零第三方依赖）

核对项：
1. charter/CHARTER_TEMPLATE.md 与 charter/seats/*.md 中的总纲区块逐字一致。
2. checklists/*.md 中的常驻区条目数量均不超过 10 条。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Sequence

START_MARK = "<!-- 总纲·开始"
END_MARK = "<!-- 总纲·结束 -->"

ACTIVE_START = "<!-- 常驻区·开始 -->"
ACTIVE_END = "<!-- 常驻区·结束 -->"
MAX_CHECKLIST_ITEMS = 10


def normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def extract_block(path: Path, start: str, end: str) -> str | None:
    text = normalize_text(path.read_text(encoding="utf-8"))
    i = text.find(start)
    j = text.find(end)
    if i < 0 or j < 0 or text.count(start) != 1 or text.count(end) != 1 or j < i:
        return None
    return text[i : j + len(end)]


def count_checklist_items(path: Path) -> tuple[int | None, str | None]:
    if not path.exists():
        return None, f"缺少检查清单：{path.name}"
    blk = extract_block(path, ACTIVE_START, ACTIVE_END)
    if blk is None:
        return None, f"{path.name} 缺少恰好一段“{ACTIVE_START} ... {ACTIVE_END}”常驻区标记"
    items = [line for line in blk.splitlines() if re.match(r"^\s*\d+\.\s+", line)]
    return len(items), None


def check_repo(root: Path) -> tuple[bool, list[str], dict[str, int]]:
    errs: list[str] = []
    checklist_counts: dict[str, int] = {}

    charter_file = root / "charter" / "CHARTER_TEMPLATE.md"
    seats_dir = root / "charter" / "seats"
    checklists_dir = root / "checklists"

    # 1. 核对章程模板与全部席位模板总纲逐字一致
    targets: list[Path] = []
    if charter_file.exists():
        targets.append(charter_file)
    else:
        errs.append("缺少章程模板：charter/CHARTER_TEMPLATE.md")

    if seats_dir.exists():
        seat_files = sorted(seats_dir.glob("*.md"))
        if not seat_files:
            errs.append("charter/seats/ 目录下未找到任何席位模板文件。")
        targets.extend(seat_files)
    else:
        errs.append("缺少席位模板目录：charter/seats/")

    blocks: dict[str, str] = {}
    for p in targets:
        rel = p.relative_to(root).as_posix()
        blk = extract_block(p, START_MARK, END_MARK)
        if blk is None:
            errs.append(f"{rel} 缺少恰好一段“{START_MARK} ... {END_MARK}”总纲区块")
        else:
            blocks[rel] = blk

    if len(set(blocks.values())) > 1:
        base_key = "charter/CHARTER_TEMPLATE.md" if "charter/CHARTER_TEMPLATE.md" in blocks else next(iter(blocks))
        base_blk = blocks[base_key]
        diff_files = [k for k, v in blocks.items() if v != base_blk]
        errs.append(f"总纲区块不一致：{', '.join(diff_files)} 与 {base_key} 不同。")

    # 2. 核对 checklists/*.md 常驻区条数 <= 10
    if not checklists_dir.exists():
        errs.append("缺少检查清单目录：checklists/")
    else:
        chk_files = sorted(checklists_dir.glob("*.md"))
        if not chk_files:
            errs.append("checklists/ 目录下未找到检查清单文件。")
        for cp in chk_files:
            cnt, cerr = count_checklist_items(cp)
            if cerr:
                errs.append(cerr)
            elif cnt is not None:
                checklist_counts[cp.name] = cnt
                if cnt > MAX_CHECKLIST_ITEMS:
                    errs.append(
                        f"checklists/{cp.name} 常驻区已有 {cnt} 条，超过上限（{MAX_CHECKLIST_ITEMS} 条）。"
                    )

    return len(errs) == 0, errs, checklist_counts


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: Sequence[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="AI Cabinet 通用章程总纲一致性与检查清单上限核对工具")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="仓库根目录路径（默认自动推断）",
    )
    args = parser.parse_args(argv)

    ok, errs, counts = check_repo(args.root.resolve())
    if not ok:
        print("宪章核对未通过：\n- " + "\n- ".join(errs), file=sys.stderr)
        return 2

    summary = "；".join(f"{name} {cnt}/{MAX_CHECKLIST_ITEMS} 条" for name, cnt in counts.items())
    print(f"[PASS] 宪章核对通过：总纲区块逐字一致；检查清单常驻区（{summary}）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
