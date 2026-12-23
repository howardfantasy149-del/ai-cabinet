# Changelog

All notable changes to **AI Cabinet** are documented in this file.

## [v0.3.0] - 2026-12-23

### Added
- **Optional blind-review export mode (`--blind`)** in `tools/cabinet_export.py` (off by default, user-selectable per handoff):
  - Anonymizes `draft/` (`draft_01.*`, ...) and `extra/` (`extra_01.*`, ...) filenames in the exported read-only copy to help mitigate model identity/brand bias during review.
  - Preserves `sources/` filenames so fact-checkers can cite source documents accurately.
  - Guarantees original filenames are omitted from `MANIFEST.json`, `HANDOFF_SUMMARY.md`, and the handoff prompt inside the exported directory, while displaying local mapping in the caller's terminal and preserving exact SHA-256 hashes for verification.
- Unit tests covering `--blind` anonymization, zero filename leakage inside the bundle, SHA-256 integrity, and CLI `--dry-run` compatibility.
- Documentation updates in `README.md`, `README_EN.md`, and `docs/QUICKSTART.md`.

## [v0.2.0] - 2026-12-23

### Added
- Generic governance templates (`charter/CHARTER_TEMPLATE.md` and seat templates under `charter/seats/`) and active precedent checklists (`checklists/writing-checklist.md`, `checklists/learning-checklist.md`).
- Zero-dependency Python stdlib tooling:
  - `tools/cabinet_export.py`: external read-only versioned handoff exporter with missing-source guard, learning lecture/answer filename blocking, single-pass aggregated out-of-bounds link detection, `--allow-external-links`, pre-export sanitization, SHA-256 `MANIFEST.json`, and automatic rollback on read-only enforcement failure.
  - `tools/sanitize_scan.py`: zero-leakage pre-handoff / pre-publish scanner (`SECRET_PATTERN`, `PERSONAL_PATH`, `SESSION_ID`, `CUSTOM_KEYWORD`, `UNPARSEABLE_ATTACHMENT`).
  - `tools/constitution_check.py`: verifies identical preamble blocks across charter + seat templates and active checklist item caps (`<= 10`).
- Bilingual documentation (`README.md`, `README_EN.md`), vector SVG workflow diagrams (`docs/images/workflow-zh.svg`, `docs/images/workflow-en.svg`), `docs/QUICKSTART.md`, `docs/AGENT_HUD_GUIDE.md`, `docs/PUBLISHING_CHECKLIST.md`, and fictional example `examples/club-notice/`.
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) and full `unittest` suite.
