# AI Cabinet

[简体中文](README.md) | **English**

> You decide who drafts, who reviews, and which suggestions to accept. **AI Cabinet** turns separation-of-powers collaboration across multiple AI sessions into reusable charter templates and zero-dependency verification tools.

[![CI](https://github.com/howardfantasy149-del/ai-cabinet/actions/workflows/ci.yml/badge.svg)](https://github.com/howardfantasy149-del/ai-cabinet/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B%20(Zero%20Deps)-green)](#requirements)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

---

## Why AI Cabinet?

When working across multiple AI models or sessions for serious writing and studying, the biggest bottleneck is rarely raw model intelligence—it is **handoff distortion and evaluator bias**:

- A notice is already on `v2`, yet the reviewer accidentally receives `v1`;
- A draft states an unverified deadline, while the original source document was forgotten during handoff;
- Multiple sessions share the same workspace and read the drafter's reasoning or teacher's lecture notes, turning independent review into sycophantic agreement (*anchoring* and *self-preference bias*);
- Extracting public templates or handoff bundles from a personal workspace leaks local file paths, session IDs, or API keys.

**AI Cabinet** distills multi-AI governance into **reusable templates + two lightweight Python stdlib scripts + an external tool guide**:

1. **Constitutional & Seat Templates** (`charter/`, `checklists/`): Clear separation between the Monarch (User), Drafter/Teacher, Reviewer/Examiner, and Organizer, backed by conflict-of-interest recusal rules and active checklists (<= 10 precedent items each).
2. **One-Command Read-Only Export** (`tools/cabinet_export.py`): Enforces required source attachments for fact-checks, blocks lecture/answer files during learning exams, aggregates out-of-bounds links in one pass, supports an optional `--blind` anonymization mode (off by default), and creates an **external, versioned, read-only directory** with SHA-256 manifests and a ready-to-paste handoff prompt.
3. **Zero-Leakage Sanitize Scanner** (`tools/sanitize_scan.py`): Scans filenames and text content for secret patterns, local personal paths, session UUIDs, custom private keywords, and unparseable binary attachments—**reporting only relative paths, categories, rule IDs, and line numbers without ever printing the matched sensitive string**.
4. **Agent HUD Integration Guide** (`docs/AGENT_HUD_GUIDE.md`): Connects cleanly with [Agent HUD](https://github.com/jazzenchen/agent-hud-open) (Apache-2.0) as an optional external bridge without copying upstream code, bundling clients, or reinventing a transport layer.

---

## How It Works

![AI Cabinet Separation-of-Powers Workflow](docs/images/workflow-en.svg)

---

## How It Compares to Other Multi-Agent Projects

Most multi-agent repositories focus on API-driven autonomous coding pipelines or AI-chaired voting panels. **AI Cabinet** is purpose-built for **human-sovereign writing and deep learning**:

| Dimension | Manual Copy-Paste | Heavy API Frameworks (LangGraph / CrewAI) | Multi-LLM Councils (LLM Council, etc.) | **AI Cabinet** |
| --- | --- | --- | --- | --- |
| **Cost & Setup** | Zero setup, high human error | Requires paid multi-vendor API keys | Typically requires aggregator APIs | **Zero pip dependencies**; works directly with your existing desktop AI clients (+ optional Agent HUD) |
| **Primary Domain** | Ad-hoc Q&A | Automated coding & backend pipelines | Single-turn parallel Q&A | **Iterative writing (source verification) & deep learning (cognitive sovereignty)** |
| **Bias Mitigation** | Context bleed & anchoring | Shared workspace state | Anonymous peer ranking, AI Chairman synthesis | **Writer != Reviewer + stripped reasoning/lectures + external read-only isolation + opt-in `--blind` mode** |
| **Final Authority** | Human (untracked versions) | Automated state machine | AI Chairman model | **No AI Prime Minister/Chairman; 100% human verdict with versioned SHA-256 audit trails** |

---

## Product Boundaries (v0.2 Scope)

| Area | Included in v0.2 | Explicitly Excluded |
| --- | --- | --- |
| External Tooling | Placeholder config examples, pickup protocol & troubleshooting for Agent HUD | Forking upstream source code, bundling clients, custom IPC transport |
| Handoff Workflow | Generic charter/seat templates, read-only exporter, automated sanitize scanner | High-friction 6+1 manual task files or manual JSON state machines |
| Validation | Fictional `club-notice` example, unit tests, real-document dogfooding | Artificial external control-group timing experiments |

---

## Repository Structure

```text
ai-cabinet/
├── README.md                         # Project overview (Simplified Chinese)
├── README_EN.md                      # Project overview (English)
├── CHANGELOG.md                      # Release history
├── LICENSE                           # MIT License (code and documentation)
├── THIRD_PARTY_NOTICES.md            # Third-party notices and design references
├── charter/
│   ├── CHARTER_TEMPLATE.md           # Generic AI Cabinet Charter template
│   └── seats/                        # Seat templates (identical preamble verified automatically)
│       ├── DRAFTER_TEACHER.md        # Drafter / Teacher
│       ├── REVIEWER_EXAMINER.md      # Reviewer / Examiner
│       └── ORGANIZER.md              # Organizer
├── checklists/
│   ├── writing-checklist.md          # Writing precedent checklist (active <= 10 items)
│   └── learning-checklist.md         # Learning precedent checklist (active <= 10 items)
├── docs/
│   ├── images/                       # Bilingual SVG workflow diagrams
│   ├── QUICKSTART.md                 # 10-minute walkthrough
│   ├── AGENT_HUD_GUIDE.md            # Agent HUD setup and troubleshooting guide
│   └── PUBLISHING_CHECKLIST.md       # Pre-publish sanitization & compliance checklist
├── examples/
│   └── club-notice/                  # Fictional example: campus club event notice (v1, v2 & brochure)
├── tools/
│   ├── cabinet_export.py             # One-command external read-only handoff exporter
│   ├── sanitize_scan.py              # Zero-leakage pre-handoff / pre-publish scanner
│   └── constitution_check.py         # Preamble consistency & checklist cap checker
└── tests/                            # Unit test suite (unittest, zero external deps)
```

---

## Requirements

- **Python 3.10+** (100% Python standard library, zero external packages; tested on Windows, macOS, and Linux)
- *(Optional)* [Agent HUD](https://github.com/jazzenchen/agent-hud-open) for passing read-only export paths across desktop AI clients; manual path handoff works identically when offline.

---

## Quickstart

```bash
# 1. Verify preamble consistency across seats and checklist item caps (<= 10)
python tools/constitution_check.py

# 2. Run zero-leakage sanitize scan on the repository
python tools/sanitize_scan.py .

# 3. Trigger the missing-source guard on a fact-check task (expected to block with exit code 2)
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --out-dir ../_cabinet_handoffs

# 4. Attach the original source brochure and export a read-only v1 bundle outside the project
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --source examples/club-notice/sources/club_brochure.md \
  --out-dir ../_cabinet_handoffs
```

> Tips:
> - Pass `--blind` if you want **optional blind review**: `draft/` and `extra/` files are exported with neutral names (`draft_01.md`, etc.) without recording original filenames inside the reviewer bundle (`sources/` keep their names for citation checks). Off by default so you decide per handoff.
> - For private local handoffs involving legacy reference documents with historical relative links, pass `--allow-external-links` to record link warnings in `MANIFEST.json` without modifying your original files.

---

## Isolation Capability Boundaries

To prevent a false sense of security, AI Cabinet explicitly distinguishes two isolation tiers:

- **Soft Isolation (separate sessions in the same workspace + seat prompts)**: Prevents accidental role confusion during routine tasks, but **cannot stop** an agent client with full workspace access from reading sibling files or draft notes.
- **Hard Isolation (external read-only export directory + clean session/client)**: `cabinet_export.py` copies only explicitly selected files to a new directory *outside* your project root and marks every file read-only. Open **only** the exported directory in a fresh reviewer session and save feedback elsewhere. If the reviewer client still mounts the original project workspace, directory separation alone cannot guarantee context isolation.
- **Scanner Boundary**: A clean `sanitize_scan.py` run **does not replace** human review of copyright and source authorization; unparseable binary attachments pause execution by default for manual inspection.

---

## Automated Checks & Unit Tests

```bash
python -m unittest discover -s tests -v
python tools/constitution_check.py
python tools/sanitize_scan.py .
```

---

## Authors & Credits

- **Cartethy** — Project creator, governance charter & product boundary decisions
- **Gemini (via Google Antigravity)** — Co-architect, zero-dependency tooling implementation, dogfooding verification & independent review

---

## License

All code, templates, checklists, and documentation in this repository are released under the **MIT License** ([LICENSE](LICENSE)). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for external tool references and notices.
