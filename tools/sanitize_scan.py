#!/usr/bin/env python3
"""AI Cabinet 自动化脱敏扫描工具（零第三方依赖）

用于交接前与公开前扫描文件名、可解析正文与不可解析附件：
- 检测类别：密钥特征（SECRET_PATTERN）、个人本地路径（PERSONAL_PATH）、
  会话标识（SESSION_ID）、用户自定义私密词（CUSTOM_KEYWORD）、
  不可解析二进制附件（UNPARSEABLE_ATTACHMENT）。
- 零泄露报告原则：输出中仅包含相对位置、问题类型、规则 ID 与行号，
  绝不将命中的敏感原文写入终端输出或 JSON 报告。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".venv",
    "venv",
    "node_modules",
}

BINARY_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ppt",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".bmp",
    ".ico",
    ".zip",
    ".7z",
    ".rar",
    ".tar",
    ".gz",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".mp4",
    ".mov",
    ".avi",
    ".mp3",
    ".wav",
    ".sqlite",
    ".db",
    ".pyc",
}

PLACEHOLDER_TOKENS = (
    "<",
    ">",
    "placeholder",
    "example",
    "redacted",
    "your_",
    "changeme",
    "dummy",
    "xxxx",
)


@dataclass(frozen=True)
class Finding:
    """单条扫描发现。严格禁止包含任何命中的原始敏感文本。"""

    path: str
    category: str
    rule_id: str
    target: str  # "filename" | "content" | "file"
    line: int | None = None


# 正则设计注意避免脚本源码自身触发误报
CONTENT_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "SECRET_PATTERN",
        "openai_or_anthropic_key",
        re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b"),
    ),
    (
        "SECRET_PATTERN",
        "github_classic_token",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b"),
    ),
    (
        "SECRET_PATTERN",
        "github_fine_grained_token",
        re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ),
    (
        "SECRET_PATTERN",
        "google_api_key",
        re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ),
    (
        "SECRET_PATTERN",
        "aws_access_key_id",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "SECRET_PATTERN",
        "private_key_block",
        re.compile(r"-{5}BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-{5}"),
    ),
    (
        "SECRET_PATTERN",
        "generic_secret_assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|access[_-]?token|secret[_-]?key|client[_-]?secret|password|passwd)"
            r"\s*[:=]\s*['\"]?([A-Za-z0-9_./+=-]{12,})['\"]?"
        ),
    ),
    (
        "PERSONAL_PATH",
        "windows_drive_backslash_path",
        re.compile(r"(?<![A-Za-z0-9_:/\\])[A-Za-z]:\\[^\s\"'`<>|()]+"),
    ),
    (
        "PERSONAL_PATH",
        "windows_user_slash_path",
        re.compile(r"(?<![A-Za-z0-9_:/\\])[A-Za-z]:/(?:Users|Documents and Settings)/[^\s\"'`<>|()]+", re.IGNORECASE),
    ),
    (
        "PERSONAL_PATH",
        "unix_home_path",
        re.compile(r"(?<![A-Za-z0-9_.:/-])/(?:Users|home)/[A-Za-z0-9._-]+(?:/[^\s\"'`<>|()]*)?"),
    ),
    (
        "PERSONAL_PATH",
        "local_file_uri",
        re.compile(r"file:///(?:[A-Za-z]:/|Users/|home/)[^\s\"'`<>|()]+", re.IGNORECASE),
    ),
    (
        "SESSION_ID",
        "conversation_uri",
        re.compile(r"\bconversation://[A-Za-z0-9_-]{8,}\b"),
    ),
    (
        "SESSION_ID",
        "hud_message_id",
        re.compile(r"\bm-[0-9a-f]{10,}\b"),
    ),
    (
        "SESSION_ID",
        "explicit_session_id",
        re.compile(r"(?i)\b(?:session_id|conversation_id|thread_id)\s*[:=]\s*['\"]?[0-9a-f-]{12,}['\"]?"),
    ),
    (
        "SESSION_ID",
        "uuid_identifier",
        re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
    ),
]

FILENAME_RULES: list[tuple[str, str, re.Pattern[str]]] = [
    (
        "SESSION_ID",
        "uuid_in_filename",
        re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"),
    ),
    (
        "SECRET_PATTERN",
        "sensitive_env_or_key_filename",
        re.compile(r"(?i)(?:^|/)(?:\.env(?:\.[^/]+)?|id_rsa|id_ed25519|.*\.pem|.*\.key|.*\.p12)$"),
    ),
]


def load_keywords(keywords_file: Path | None, extra_keywords: Sequence[str] = ()) -> list[str]:
    words: list[str] = []
    if keywords_file and keywords_file.exists():
        for raw in keywords_file.read_text(encoding="utf-8").splitlines():
            w = raw.strip()
            if w and not w.startswith("#"):
                words.append(w)
    for w in extra_keywords:
        cleaned = w.strip()
        if cleaned:
            words.append(cleaned)
    # 去重保持顺序
    seen: set[str] = set()
    unique: list[str] = []
    for w in words:
        key = w.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(w)
    return unique


def _looks_like_placeholder(value: str) -> bool:
    low = value.casefold()
    return any(tok in low for tok in PLACEHOLDER_TOKENS)


def _to_rel_posix(path: Path, base_dir: Path | None) -> str:
    if base_dir is not None:
        try:
            return path.resolve().relative_to(base_dir.resolve()).as_posix()
        except ValueError:
            pass
    return path.name


def scan_file(
    file_path: Path,
    *,
    base_dir: Path | None = None,
    keywords: Sequence[str] = (),
) -> list[Finding]:
    """扫描单个文件（文件名 + 内容或不可解析标记）。"""
    findings: list[Finding] = []
    rel = _to_rel_posix(file_path, base_dir)

    # 1. 文件名规则
    for category, rule_id, pattern in FILENAME_RULES:
        if pattern.search(rel):
            findings.append(Finding(path=rel, category=category, rule_id=rule_id, target="filename"))

    rel_fold = rel.casefold()
    for idx, word in enumerate(keywords, 1):
        if word.casefold() in rel_fold:
            findings.append(
                Finding(path=rel, category="CUSTOM_KEYWORD", rule_id=f"custom_keyword_{idx}", target="filename")
            )

    # 2. 二进制扩展名直接标记为不可解析附件
    if file_path.suffix.lower() in BINARY_EXTENSIONS:
        findings.append(
            Finding(path=rel, category="UNPARSEABLE_ATTACHMENT", rule_id="binary_extension", target="file")
        )
        return findings

    # 3. 读取字节并尝试 UTF-8 解码
    try:
        raw_bytes = file_path.read_bytes()
    except OSError:
        findings.append(
            Finding(path=rel, category="UNPARSEABLE_ATTACHMENT", rule_id="unreadable_file", target="file")
        )
        return findings

    if b"\x00" in raw_bytes:
        findings.append(
            Finding(path=rel, category="UNPARSEABLE_ATTACHMENT", rule_id="nul_byte_binary", target="file")
        )
        return findings

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        findings.append(
            Finding(path=rel, category="UNPARSEABLE_ATTACHMENT", rule_id="non_utf8_content", target="file")
        )
        return findings

    # 4. 逐行正则与自定义私密词扫描（不保存任何匹配原文）
    for lineno, line in enumerate(text.splitlines(), 1):
        for category, rule_id, pattern in CONTENT_RULES:
            m = pattern.search(line)
            if not m:
                continue
            if rule_id == "generic_secret_assignment":
                captured = m.group(1)
                if _looks_like_placeholder(captured):
                    continue
            findings.append(
                Finding(path=rel, category=category, rule_id=rule_id, target="content", line=lineno)
            )

        line_fold = line.casefold()
        for idx, word in enumerate(keywords, 1):
            if word.casefold() in line_fold:
                findings.append(
                    Finding(
                        path=rel,
                        category="CUSTOM_KEYWORD",
                        rule_id=f"custom_keyword_{idx}",
                        target="content",
                        line=lineno,
                    )
                )

    return findings


def iter_directory_files(root: Path) -> Iterable[Path]:
    for item in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in item.relative_to(root).parts):
            continue
        if item.is_file() and not item.is_symlink():
            yield item


def scan_paths(
    paths: Sequence[Path],
    *,
    base_dir: Path | None = None,
    keywords: Sequence[str] = (),
) -> tuple[list[Finding], int]:
    """扫描一组文件或目录，返回 (findings, scanned_file_count)。"""
    all_findings: list[Finding] = []
    scanned = 0
    for p in paths:
        if p.is_dir():
            dir_base = base_dir or p
            for fp in iter_directory_files(p):
                scanned += 1
                all_findings.extend(scan_file(fp, base_dir=dir_base, keywords=keywords))
        elif p.is_file():
            scanned += 1
            all_findings.extend(scan_file(p, base_dir=base_dir, keywords=keywords))
    return all_findings, scanned


def get_staged_files(repo_dir: Path) -> list[Path]:
    try:
        proc = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("未检测到 git 命令，无法执行 --staged 扫描；请直接传入目录路径扫描。") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"获取 git 暂存区文件失败：{exc.stderr.strip() or exc}") from exc

    files: list[Path] = []
    for rel in proc.stdout.splitlines():
        rel_clean = rel.strip()
        if rel_clean:
            candidate = repo_dir / rel_clean
            if candidate.exists() and candidate.is_file():
                files.append(candidate)
    return files


def format_report_text(findings: Sequence[Finding], scanned_count: int) -> str:
    if not findings:
        return f"[PASS] 脱敏扫描通过：共检查 {scanned_count} 个文件，0 处敏感命中，0 个不可解析附件。"

    lines = [
        f"[BLOCKED] 脱敏扫描发现 {len(findings)} 处需处理项（共检查 {scanned_count} 个文件；报告已隐去原文）：",
    ]
    for f in findings:
        loc = f"line {f.line}" if f.line is not None else f.target
        lines.append(f"  - [{f.category}] {f.path} ({loc}, rule={f.rule_id})")
    lines.append("处理建议：请人工核对上述相对位置与行号，生成脱敏副本或移除风险附件后重新扫描。")
    return "\n".join(lines)


def has_blocking_findings(findings: Sequence[Finding], *, allow_binary: bool = False) -> bool:
    for f in findings:
        if f.category == "UNPARSEABLE_ATTACHMENT" and allow_binary:
            continue
        return True
    return False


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
        description="AI Cabinet 自动化脱敏扫描工具（仅报告相对路径、问题类型与行号，绝不输出敏感原文）"
    )
    parser.add_argument("targets", nargs="*", type=Path, help="要扫描的文件或目录路径（--staged 模式下可省略）")
    parser.add_argument("--staged", action="store_true", help="仅扫描当前 git 仓库的暂存文件")
    parser.add_argument("--keywords-file", type=Path, default=None, help="自定义私密词表文件（每行一词，# 开头为注释）")
    parser.add_argument("--keyword", action="append", default=[], help="追加单个自定义私密词（可重复传入）")
    parser.add_argument("--allow-binary", action="store_true", help="对不可解析附件仅提示而不阻断退出码（默认严格阻断）")
    parser.add_argument("--json", dest="as_json", action="store_true", help="以 JSON 格式输出脱敏报告")

    args = parser.parse_args(argv)

    default_kw_file = Path(".sanitize-words.txt")
    kw_file = args.keywords_file or (default_kw_file if default_kw_file.exists() else None)
    keywords = load_keywords(kw_file, args.keyword)

    if args.staged:
        repo_root = args.targets[0].resolve() if args.targets else Path.cwd().resolve()
        try:
            staged = get_staged_files(repo_root)
        except RuntimeError as err:
            print(f"[ERROR] {err}", file=sys.stderr)
            return 2
        findings, scanned = scan_paths(staged, base_dir=repo_root, keywords=keywords)
    else:
        if not args.targets:
            parser.error("请提供至少一个文件或目录路径，或使用 --staged。")
        missing = [str(p) for p in args.targets if not p.exists()]
        if missing:
            print(f"[ERROR] 路径不存在：{', '.join(missing)}", file=sys.stderr)
            return 2
        base_dir = args.targets[0].resolve() if len(args.targets) == 1 and args.targets[0].is_dir() else Path.cwd().resolve()
        findings, scanned = scan_paths(args.targets, base_dir=base_dir, keywords=keywords)

    blocked = has_blocking_findings(findings, allow_binary=args.allow_binary)

    if args.as_json:
        payload = {
            "status": "blocked" if blocked else "pass",
            "scanned_files": scanned,
            "finding_count": len(findings),
            "findings": [asdict(f) for f in findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_report_text(findings, scanned))

    return 2 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
