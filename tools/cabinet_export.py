#!/usr/bin/env python3
"""AI Cabinet 一键只读交接导出工具（零第三方依赖）

核心设计（依据项目计划书 v0.2）：
1. 选择材料：按任务类型自动附带适用检查清单；事实/引文/发布复核缺少原始依据时硬阻断；
   学习考核模式自动拦截疑似讲师讲稿或未公开答案的文件名。
2. 检查范围：仅处理显式选中的普通文件，拒绝符号链接、目录吞入、越界本地引用与同名覆盖。
3. 建立副本：强制在原项目外新建带版本号的独立目录，复制文件、记录 SHA-256 哈希、
   设置只读权限；只读设置失败即停止并清理半成品，绝不改动原件或交接半成品。
4. 预览交接：支持 --dry-run 预览目录、版本、材料清单与简短交接语；改稿后导出新版本，旧版保留。
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path
from typing import Callable, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sanitize_scan  # noqa: E402

TASK_TYPES = ("writing-critique", "writing-factcheck", "learning-exam", "custom")

DEFAULT_CHECKLISTS: dict[str, Path] = {
    "writing-critique": REPO_ROOT / "checklists" / "writing-checklist.md",
    "writing-factcheck": REPO_ROOT / "checklists" / "writing-checklist.md",
    "learning-exam": REPO_ROOT / "checklists" / "learning-checklist.md",
}

LEARNING_RESTRICTED_PATTERNS = (
    re.compile(r"(?i)(?:lecture|solution|answer|sol[_-]?draft|sol[_-]?notes|teacher[_-]?notes)"),
    re.compile(r"(?:讲稿|讲义|答案|解析|起草思路)"),
)

MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
ABS_LOCAL_LINK_RE = re.compile(
    r"^(?:[A-Za-z]:[\\/]|/(?:Users|home|etc|var|tmp)/|file:///)",
    re.IGNORECASE,
)


class ExportError(RuntimeError):
    """导出门禁或安全校验失败。"""


def slugify(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "-", text.strip()).strip("-")
    return cleaned or "handoff"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def enforce_readonly(path: Path) -> None:
    """移除文件写权限并校验只读生效；失败时抛出 ExportError。"""
    try:
        current_mode = path.stat().st_mode
        readonly_mode = current_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
        os.chmod(path, readonly_mode)
    except OSError as exc:
        raise ExportError(f"无法将导出副本设为只读（{path.name}）：{exc}") from exc

    # 校验只读属性确实已生效
    try:
        st = path.stat()
        if os.name == "nt":
            attrs = getattr(st, "st_file_attributes", 0)
            if not (attrs & stat.FILE_ATTRIBUTE_READONLY):
                raise ExportError(f"Windows 只读属性校验未通过：{path.name}")
        else:
            if st.st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH):
                raise ExportError(f"POSIX 只读权限校验未通过：{path.name}")
    except OSError as exc:
        raise ExportError(f"无法校验只读属性（{path.name}）：{exc}") from exc


def _cleanup_failed_dir(path: Path) -> None:
    if not path.exists():
        return

    def _onerror(func: Callable[..., object], target: str, _exc: object) -> None:
        try:
            os.chmod(target, stat.S_IWUSR | stat.S_IREAD)
            func(target)
        except OSError:
            pass

    shutil.rmtree(path, onerror=_onerror)


def validate_input_files(
    buckets: dict[str, list[Path]],
    *,
    task_type: str,
    allow_restricted_names: bool,
    allow_external_links: bool = False,
) -> tuple[dict[str, list[Path]], list[str]]:
    """校验输入存在性、非目录、非符号链接、无重名覆盖、无学习隔离违规及无越界链接。"""
    resolved_buckets: dict[str, list[Path]] = {}
    all_selected_resolved: set[Path] = set()

    for bucket, paths in buckets.items():
        seen_names: set[str] = set()
        resolved_list: list[Path] = []
        for raw_p in paths:
            if raw_p.is_symlink():
                raise ExportError(f"拒绝导出符号链接（防止越界泄露）：{raw_p}")
            if not raw_p.exists():
                raise ExportError(f"选中的文件不存在：{raw_p}")
            if not raw_p.is_file():
                raise ExportError(f"仅支持显式选中的普通文件，不支持直接传入目录：{raw_p}")

            # 检查目录内同名覆盖（大小写不敏感以兼容 Windows/macOS）
            key = raw_p.name.casefold()
            if key in seen_names:
                raise ExportError(f"同一分组 `{bucket}/` 内存在重名文件（拒绝静默覆盖）：{raw_p.name}")
            seen_names.add(key)

            # 学习考核场景防误选讲稿或未公开答案
            if task_type == "learning-exam" and not allow_restricted_names:
                for pat in LEARNING_RESTRICTED_PATTERNS:
                    if pat.search(raw_p.name):
                        raise ExportError(
                            f"学习考核模式拦截疑似讲师讲稿或未公开答案文件：{raw_p.name}。"
                            "如确需导出，请显式重命名或传入 --allow-restricted-names。"
                        )

            rp = raw_p.resolve()
            resolved_list.append(rp)
            all_selected_resolved.add(rp)
        resolved_buckets[bucket] = resolved_list

    # 汇总检查选中 Markdown/文本中的全部越界引用（一次性列出，避免逐条打地鼠）
    link_issues: list[str] = []
    for _bucket, files in resolved_buckets.items():
        for fp in files:
            if fp.suffix.lower() not in {".md", ".markdown", ".txt"}:
                continue
            try:
                content = fp.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for lineno, line in enumerate(content.splitlines(), 1):
                for m in MD_LINK_RE.finditer(line):
                    raw_target = m.group(1).strip().strip("<>").split()[0]
                    if not raw_target or raw_target.startswith(("#", "http://", "https://", "mailto:")):
                        continue
                    if ABS_LOCAL_LINK_RE.match(raw_target):
                        link_issues.append(
                            f"  - {fp.name} (line {lineno}): 包含本地绝对路径链接（越界风险，已隐去原路径）"
                        )
                        continue
                    link_path_str = raw_target.split("#", 1)[0]
                    if not link_path_str:
                        continue
                    if ".." in Path(link_path_str).parts:
                        target_resolved = (fp.parent / link_path_str).resolve()
                        if target_resolved not in all_selected_resolved:
                            hint = "目标存在，可补入 --source" if target_resolved.exists() else "目标不存在，疑似历史死链"
                            link_issues.append(
                                f"  - {fp.name} (line {lineno}): 引用未纳入导出的外部相对路径 `{link_path_str}`（{hint}）"
                            )

    if link_issues and not allow_external_links:
        joined = "\n".join(link_issues)
        raise ExportError(
            f"发现 {len(link_issues)} 处越界或未纳入导出的外部链接，已停止导出：\n"
            f"{joined}\n"
            "处理建议：请补选对应依据文件或清理链接；若仅用于本地私用交接且不改动历史原件，可显式传入 --allow-external-links。"
        )

    return resolved_buckets, link_issues


def infer_project_roots(files: Sequence[Path], explicit_root: Path | None) -> list[Path]:
    if explicit_root is not None:
        return [explicit_root.resolve()]
    parents = [f.parent.resolve() for f in files]
    if not parents:
        return [Path.cwd().resolve()]
    try:
        common = Path(os.path.commonpath([str(p) for p in parents])).resolve()
    except ValueError:
        return parents
    return [common]


def validate_external_out_dir(out_dir: Path, project_roots: Sequence[Path]) -> Path:
    resolved_out = out_dir.resolve()
    for root in project_roots:
        if resolved_out == root or is_subpath(resolved_out, root):
            raise ExportError(
                f"导出目录必须位于原项目之外，不能放在源文件所在目录内部（当前 --out-dir 落入受保护目录内）。"
                "请指定项目外的独立目录（例如 ../_cabinet_handoffs）。"
            )
    return resolved_out


def resolve_version_dir(out_root: Path, date_str: str, title_slug: str, explicit_version: str | None) -> tuple[str, Path]:
    prefix = f"{date_str}-{title_slug}-"
    if explicit_version:
        ver = explicit_version.strip()
        if not re.match(r"^[A-Za-z0-9._-]+$", ver):
            raise ExportError(f"版本号格式无效：{ver}")
        target = out_root / f"{prefix}{ver}"
        if target.exists():
            raise ExportError(f"版本目录已存在，拒绝覆盖旧版：{target.name}（请改用新版本号或省略 --version 自动递增）")
        return ver, target

    n = 1
    while True:
        ver = f"v{n}"
        target = out_root / f"{prefix}{ver}"
        if not target.exists():
            return ver, target
        n += 1


def build_handoff_message(
    *,
    task_type: str,
    title: str,
    version: str,
    draft_names: Sequence[str],
    source_names: Sequence[str],
    has_checklist: bool,
    review_note: str | None,
    allow_no_source: bool,
    allow_external_links: bool = False,
    external_link_warnings: int = 0,
    blind: bool = False,
) -> str:
    draft_str = "、".join(draft_names)
    source_str = "、".join(source_names) if source_names else "（无外部原始依据）"

    if task_type == "writing-factcheck":
        action = "请逐句对照 `sources/` 中的原始依据核对事实、日期、数字与引文，列出缺乏依据的表述并标注`已核实`/`未核实`/`推测`。"
    elif task_type == "writing-critique":
        action = "请只基于本目录中的正文与依据做独立挑刺（建议不超过 5 条，至少含 1 条反例或依据），不索取起草官思路。"
    elif task_type == "learning-exam":
        action = "请只依据本目录中的学习目标、用户闭卷总结与《学习清单》独立命题与批改，不依赖讲师讲稿，并输出明确结论与纠偏记录。"
    else:
        action = "请按目录内材料与附带清单完成独立复核。"

    extra_line = f"\n补充要求：{review_note.strip()}" if review_note and review_note.strip() else ""
    no_src_warn = (
        "\n提示：本次由用户显式允许未附原始依据（--allow-no-source），凡涉及外部事实的表述一律不得标为`已核实`。"
        if allow_no_source and not source_names
        else ""
    )
    ext_link_warn = (
        f"\n提示：本次由用户显式允许保留 {external_link_warnings} 处历史外部链接（--allow-external-links），"
        "复核者仅以本目录内已交付文件为准，切勿顺藤访问原项目。"
        if allow_external_links and external_link_warnings > 0
        else ""
    )
    blind_note = (
        "\n提示：本次由用户主动启用盲审模式（--blind），待审与辅助文件名已匿名化；"
        "请仅基于文本质量与原始依据独立评判，不要推测起草模型或作者身份。"
        if blind
        else ""
    )
    checklist_line = "已附适用检查清单（见 `checklist/`）。" if has_checklist else "本次未附检查清单。"

    return (
        f"请在新会话中仅打开只读导出目录 `<EXPORT_DIR>`，复核 `{title}`（版本 `{version}`）。\n"
        f"- 待审文件（`draft/`）：{draft_str}\n"
        f"- 原始依据（`sources/`）：{source_str}\n"
        f"- 清单状态：{checklist_line}\n"
        f"- 复核要求：{action}此轮只回传问题、依据和建议，不修改原稿；复核意见请另存至 `<REVIEW_OUTPUT_PATH>`。"
        f"{extra_line}{no_src_warn}{ext_link_warn}{blind_note}"
    )


def export_handoff(
    *,
    task_type: str,
    title: str,
    drafts: Sequence[Path],
    sources: Sequence[Path],
    extras: Sequence[Path],
    out_dir: Path,
    version: str | None = None,
    checklist_path: Path | None = None,
    no_checklist: bool = False,
    require_sources: bool = False,
    allow_no_source: bool = False,
    allow_restricted_names: bool = False,
    allow_external_links: bool = False,
    blind: bool = False,
    skip_scan: bool = False,
    keywords_file: Path | None = None,
    extra_keywords: Sequence[str] = (),
    allow_binary: bool = False,
    dry_run: bool = False,
    review_note: str | None = None,
    project_root: Path | None = None,
    readonly_fn: Callable[[Path], None] = enforce_readonly,
) -> dict[str, object]:
    if task_type not in TASK_TYPES:
        raise ExportError(f"不支持的任务类型：{task_type}")
    if not drafts:
        raise ExportError("至少需要通过 --draft 指定一个待审文件。")

    # 1. 事实/引文/发布复核漏件硬拦截
    must_have_source = require_sources or task_type == "writing-factcheck"
    if must_have_source and not sources and not allow_no_source:
        raise ExportError(
            "事实/引文/发布复核缺少必要原始依据（--source 为空），已停止导出。"
            "请通过 --source 补齐依据文件；若确无外部依据，请显式传入 --allow-no-source。"
        )

    # 2. 解析检查清单
    resolved_checklist: Path | None = None
    if not no_checklist:
        candidate = checklist_path or DEFAULT_CHECKLISTS.get(task_type)
        if candidate is not None:
            if not candidate.exists() or not candidate.is_file():
                raise ExportError(f"指定的检查清单不存在：{candidate}")
            resolved_checklist = candidate.resolve()

    # 3. 校验输入文件、重名、隔离边界与越界引用
    buckets, link_issues = validate_input_files(
        {
            "draft": list(drafts),
            "sources": list(sources),
            "extra": list(extras),
        },
        task_type=task_type,
        allow_restricted_names=allow_restricted_names,
        allow_external_links=allow_external_links,
    )

    all_user_files = buckets["draft"] + buckets["sources"] + buckets["extra"]
    roots = infer_project_roots(all_user_files, project_root)
    resolved_out_root = validate_external_out_dir(out_dir, roots)

    # 4. 交接前自动脱敏扫描
    scan_status = "skipped"
    if not skip_scan:
        keywords = sanitize_scan.load_keywords(keywords_file, extra_keywords)
        findings, _ = sanitize_scan.scan_paths(all_user_files, base_dir=roots[0], keywords=keywords)
        if sanitize_scan.has_blocking_findings(findings, allow_binary=allow_binary):
            report = sanitize_scan.format_report_text(findings, len(all_user_files))
            raise ExportError(f"交接前脱敏扫描未通过，已中止导出：\n{report}")
        scan_status = "pass"

    # 5. 规划版本号、导出文件名（可选盲审匿名化）与独立目录
    today = datetime.date.today().strftime("%Y%m%d")
    title_slug = slugify(title)
    ver, target_dir = resolve_version_dir(resolved_out_root, today, title_slug, version)

    export_plan: dict[str, list[tuple[Path, str]]] = {}
    blind_mapping: list[dict[str, str]] = []
    for bucket_name in ("draft", "sources", "extra"):
        bucket_items: list[tuple[Path, str]] = []
        for idx, src in enumerate(buckets[bucket_name], 1):
            if blind and bucket_name in ("draft", "extra"):
                export_name = f"{bucket_name}_{idx:02d}{src.suffix}"
                blind_mapping.append(
                    {
                        "bucket": bucket_name,
                        "original_filename": src.name,
                        "exported_path": f"{bucket_name}/{export_name}",
                    }
                )
            else:
                export_name = src.name
            bucket_items.append((src, export_name))
        export_plan[bucket_name] = bucket_items

    handoff_message = build_handoff_message(
        task_type=task_type,
        title=title,
        version=ver,
        draft_names=[name for _, name in export_plan["draft"]],
        source_names=[name for _, name in export_plan["sources"]],
        has_checklist=resolved_checklist is not None,
        review_note=review_note,
        allow_no_source=allow_no_source,
        allow_external_links=allow_external_links,
        external_link_warnings=len(link_issues),
        blind=blind,
    )

    planned_entries: list[dict[str, str]] = []
    for bucket_name in ("draft", "sources", "extra"):
        for src, export_name in export_plan[bucket_name]:
            planned_entries.append(
                {
                    "bucket": bucket_name,
                    "filename": export_name,
                    "relative_path": f"{bucket_name}/{export_name}",
                    "sha256": sha256_file(src),
                }
            )
    if resolved_checklist is not None:
        planned_entries.append(
            {
                "bucket": "checklist",
                "filename": resolved_checklist.name,
                "relative_path": f"checklist/{resolved_checklist.name}",
                "sha256": sha256_file(resolved_checklist),
            }
        )

    result: dict[str, object] = {
        "dry_run": dry_run,
        "task_type": task_type,
        "title": title,
        "version": ver,
        "export_dir": str(target_dir),
        "sanitize_scan": scan_status,
        "blind_mode": blind,
        "blind_mapping": blind_mapping,
        "allow_no_source": allow_no_source,
        "allow_external_links": allow_external_links,
        "external_link_warnings": len(link_issues),
        "files": planned_entries,
        "handoff_message": handoff_message,
    }

    if dry_run:
        return result

    # 6. 复制文件并强制只读；任何步骤失败立刻清理半成品
    created_files: list[Path] = []
    try:
        target_dir.mkdir(parents=True, exist_ok=False)

        for bucket_name in ("draft", "sources", "extra"):
            if not export_plan[bucket_name]:
                continue
            sub_dir = target_dir / bucket_name
            sub_dir.mkdir(parents=True, exist_ok=True)
            for src, export_name in export_plan[bucket_name]:
                dst = sub_dir / export_name
                shutil.copy2(src, dst)
                created_files.append(dst)

        if resolved_checklist is not None:
            chk_dir = target_dir / "checklist"
            chk_dir.mkdir(parents=True, exist_ok=True)
            dst_chk = chk_dir / resolved_checklist.name
            shutil.copy2(resolved_checklist, dst_chk)
            created_files.append(dst_chk)

        manifest = {
            "schema_version": "0.3",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "task_type": task_type,
            "title": title,
            "version": ver,
            "sanitize_scan": scan_status,
            "blind_mode": blind,
            "allow_no_source": allow_no_source,
            "allow_external_links": allow_external_links,
            "external_link_warnings": len(link_issues),
            "files": planned_entries,
        }
        manifest_path = target_dir / "MANIFEST.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        created_files.append(manifest_path)

        file_rows = "\n".join(
            f"| `{item['relative_path']}` | `{item['sha256'][:16]}...` |" for item in planned_entries
        )
        blind_line = "已启用（待审与辅助文件名已匿名化）" if blind else "未启用（保留原文件名）"
        summary_md = (
            f"# 只读交接摘要：{title}（{ver}）\n\n"
            f"- **任务类型**：`{task_type}`\n"
            f"- **版本号**：`{ver}`\n"
            f"- **脱敏预检**：`{scan_status}`\n"
            f"- **盲审模式**：{blind_line}\n"
            f"- **边界提示**：本目录为只读副本；复核者请在新会话中仅打开本目录，不要修改原件。\n\n"
            f"## 交付文件清单与 SHA-256\n\n"
            f"| 文件 | SHA-256（前 16 位） |\n"
            f"| --- | --- |\n"
            f"{file_rows}\n\n"
            f"## 可直接复制的交接语\n\n"
            f"```text\n{handoff_message}\n```\n"
        )
        summary_path = target_dir / "HANDOFF_SUMMARY.md"
        summary_path.write_text(summary_md, encoding="utf-8", newline="\n")
        created_files.append(summary_path)

        # 严格对所有导出文件设置只读；若任何文件失败立即中止并清理半成品
        for fp in created_files:
            readonly_fn(fp)

    except Exception:
        _cleanup_failed_dir(target_dir)
        raise

    return result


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
    parser = argparse.ArgumentParser(
        description="AI Cabinet 一键只读交接导出工具（在原项目外生成只读副本、哈希清单与交接语）"
    )
    parser.add_argument("--task-type", required=True, choices=TASK_TYPES, help="复核/考核任务类型")
    parser.add_argument("--title", required=True, help="任务简短标题（用于目录命名）")
    parser.add_argument("--draft", action="append", type=Path, required=True, help="待审正文或用户总结文件（可重复）")
    parser.add_argument("--source", action="append", type=Path, default=[], help="原始依据或学习目标文件（可重复）")
    parser.add_argument("--extra", action="append", type=Path, default=[], help="其他批准交付的辅助文件（可重复）")
    parser.add_argument("--out-dir", required=True, type=Path, help="原项目外的导出根目录")
    parser.add_argument("--version", default=None, help="显式指定版本号（如 v1）；省略时自动递增保留旧版")
    parser.add_argument("--checklist", type=Path, default=None, help="自定义检查清单路径")
    parser.add_argument("--no-checklist", action="store_true", help="不附带检查清单")
    parser.add_argument("--require-sources", action="store_true", help="强制要求至少提供一份 --source")
    parser.add_argument("--allow-no-source", action="store_true", help="显式允许本次不附原始依据（将写入清单提示）")
    parser.add_argument("--allow-restricted-names", action="store_true", help="允许学习考核模式导出含受限关键词的文件名")
    parser.add_argument("--allow-external-links", action="store_true", help="本地私用交接时允许保留未纳入的外部链接（将记入清单并提示复核者不越界）")
    parser.add_argument("--blind", action="store_true", help="可选盲审模式：导出副本中将 draft/ 与 extra/ 文件匿名重命名（不写入导出包内清单），以减轻模型品牌/作者身份偏见")
    parser.add_argument("--skip-scan", action="store_true", help="跳过交接前脱敏扫描（不推荐）")
    parser.add_argument("--keywords-file", type=Path, default=None, help="脱敏扫描自定义私密词表")
    parser.add_argument("--keyword", action="append", default=[], help="脱敏扫描额外私密词（可重复）")
    parser.add_argument("--allow-binary", action="store_true", help="允许已人工确认的二进制附件通过预检")
    parser.add_argument("--project-root", type=Path, default=None, help="显式指定原项目根目录，用于校验 --out-dir 在项目外")
    parser.add_argument("--review-note", default=None, help="附加到交接语中的具体复核重点")
    parser.add_argument("--dry-run", action="store_true", help="仅预览检查结果与交接语，不落盘写入")
    parser.add_argument("--json", dest="as_json", action="store_true", help="以 JSON 格式输出结果")

    args = parser.parse_args(argv)

    default_kw = Path(".sanitize-words.txt")
    kw_file = args.keywords_file or (default_kw if default_kw.exists() else None)

    try:
        res = export_handoff(
            task_type=args.task_type,
            title=args.title,
            drafts=args.draft,
            sources=args.source,
            extras=args.extra,
            out_dir=args.out_dir,
            version=args.version,
            checklist_path=args.checklist,
            no_checklist=args.no_checklist,
            require_sources=args.require_sources,
            allow_no_source=args.allow_no_source,
            allow_restricted_names=args.allow_restricted_names,
            allow_external_links=args.allow_external_links,
            blind=args.blind,
            skip_scan=args.skip_scan,
            keywords_file=kw_file,
            extra_keywords=args.keyword,
            allow_binary=args.allow_binary,
            dry_run=args.dry_run,
            review_note=args.review_note,
            project_root=args.project_root,
        )
    except ExportError as err:
        print(f"[BLOCKED] {err}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        tag = "[DRY-RUN 预览]" if res["dry_run"] else "[EXPORT 完成]"
        blind_label = "开启" if res["blind_mode"] else "关闭"
        print(f"{tag} 版本：{res['version']} | 任务类型：{res['task_type']} | 脱敏预检：{res['sanitize_scan']} | 盲审：{blind_label}")
        print(f"导出目录：{res['export_dir']}")
        print("交付文件：")
        for item in res["files"]:  # type: ignore[union-attr]
            print(f"  - {item['relative_path']} (sha256: {item['sha256'][:16]}...)")
        if res["blind_mapping"]:
            print("本地盲审对照（仅显示于本终端，未写入导出目录）：")
            for m in res["blind_mapping"]:  # type: ignore[union-attr]
                print(f"  - {m['original_filename']} -> {m['exported_path']}")
        print("\n--- 建议交接语 ---")
        print(res["handoff_message"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
