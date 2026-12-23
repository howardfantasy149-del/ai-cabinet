# AI Cabinet（AI 内阁）

**简体中文** | [English](README_EN.md)

> 用户指定谁起草、谁复核、采纳哪些意见。本项目把多 AI 分权协作做成可复用的通用模板与轻量校验工具。

[![CI](https://github.com/howardfantasy149-del/ai-cabinet/actions/workflows/ci.yml/badge.svg)](https://github.com/howardfantasy149-del/ai-cabinet/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B%20(Zero%20Deps)-green)](#环境要求)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

---

## 为什么做这个项目

在日常写作与学习中，多会话或多模型协作最常见的摩擦不是“模型不够聪明”，而是**交接失真**：

- 社团通知已经改到第二稿，发给复核者的却是第一稿；
- 正文写了一个未经确认的截止日期，但漏附了原始依据，复核者无从核对；
- 同一工作区里多个会话混读了起草思路或参考答案，“写的人不审、教的人不考”流于形式；
- 从个人工作区抽离公开内容时，容易意外夹带本地路径、密钥或私密草稿。

**AI 内阁**将这套分工收束为“**模板 + 两个轻量脚本 + 外部工具对接指南**”：

1. **通用章程与席位模板**（`charter/`、`checklists/`）：明确君主（用户）、起草官／讲师、复核官／考官、整理席位的权责边界与利益回避规则。
2. **一键只读导出**（`tools/cabinet_export.py`）：按任务类型检查必需依据、拒绝越界与重名覆盖，在原项目外生成只读副本、记录 SHA-256 哈希并输出简短交接语。
3. **自动化脱敏扫描**（`tools/sanitize_scan.py`）：在交接前与公开前扫描密钥特征、本地路径、会话标识、自定义私密词及不可解析附件，**报告仅输出相对位置、类型与行号，不泄露敏感原文**。
4. **Agent HUD 外部对接指南**（`docs/AGENT_HUD_GUIDE.md`）：仅对接现有第三方工具 [Agent HUD](https://github.com/jazzenchen/agent-hud-open)（Apache-2.0），不复制上游源码、不捆绑客户端、不自研通信层。

---

## 一图看懂协作流程

```mermaid
flowchart LR
    U["君主 (用户)<br/>定目标 · 选依据 · 最终裁决"] --> D["起草官 / 讲师<br/>出初稿或讲解 (思路与正文分离)"]
    D --> G["cabinet_export + sanitize_scan<br/>漏件硬拦截 · 脱敏预检 · 越界链接汇总"]
    G --> R["项目外只读副本 (v1, v2...)<br/>SHA-256 清单 · 适用检查清单"]
    R --> E["复核官 / 考官 (新会话只读打开)<br/>对照依据挑刺 / 独立命题批改"]
    E -->|"只回传意见与反例，不改原稿"| U
    U -->|"采纳意见后另存新版"| D
```

---

## 与其他多智能体方案有什么不同

GitHub 上多数多智能体项目集中在“调 API 自动写代码”或“让 AI 主席替人投票拍板”，而 **AI Cabinet** 专门面向**严肃写作与深度学习**中的认知主权与反偏见校验：

| 维度 | 手工复制粘贴 | 重型 API 编排框架 (LangGraph / CrewAI 等) | 多模型议会 (LLM Council 等) | **AI Cabinet（本项目）** |
| --- | --- | --- | --- | --- |
| **使用成本** | 零配置，但易错版漏件 | 需配齐多家 API Key 按量计费 | 通常依赖聚合 API | **零第三方依赖**，直接复用现成桌面客户端（+ 可选 Agent HUD） |
| **核心场景** | 临时零散问答 | 自动写代码 / 企业后端流水线 | 单轮问答并发互评 | **多轮返工写作（依据核查）+ 深度学习（闭卷总结与教考分离）** |
| **防模型偏见** | 易串台、易顺从附和 | 同工作区易共享上下文 | 匿名互评，但常由 AI 主席定夺 | **跨席写审分离 + 剥离起草思路/讲稿 + 项目外只读目录隔离** |
| **最终拍板权** | 人（但缺乏版本留痕） | 自动化状态机 | AI 主席（Chairman）汇总 | **不设 AI 首相/主席，100% 由用户裁决，旧版与哈希完整留痕** |

---

## 产品边界（v0.2 裁决）

| 维度 | 首版包含 | 明确排除 |
| --- | --- | --- |
| 外部工具对接 | Agent HUD 配置样例（占位符）、通信约定与排障指南 | 复制上游源码、捆绑客户端、自研通信适配器 |
| 交接方式 | 通用章程、席位模板、一键只读导出、自动化脱敏扫描 | 6+1 文件手工任务包、手工维护复杂状态机 |
| 检验方式 | 内置虚构示例、单元测试与维护者真实任务自测 | 招募外部对照组、设置伪量化耗时门槛 |

---

## 目录结构

```text
ai-cabinet/
├── README.md                         # 项目总览与能力边界（简体中文）
├── README_EN.md                      # 英文版项目说明（English）
├── LICENSE                           # MIT 开源许可证（适用于本仓库代码与文档）
├── THIRD_PARTY_NOTICES.md            # 第三方依赖与参考说明
├── charter/
│   ├── CHARTER_TEMPLATE.md           # 通用 AI 内阁章程模板
│   └── seats/                        # 通用席位模板（总纲区块逐字一致）
│       ├── DRAFTER_TEACHER.md        # 起草官 / 讲师
│       ├── REVIEWER_EXAMINER.md      # 复核官 / 考官
│       └── ORGANIZER.md              # 整理席位
├── checklists/
│   ├── writing-checklist.md          # 《写作清单》（常驻区 <= 10 条）
│   └── learning-checklist.md         # 《学习清单》（常驻区 <= 10 条）
├── docs/
│   ├── QUICKSTART.md                 # 10 分钟快速上手（基于社团通知虚构示例）
│   ├── AGENT_HUD_GUIDE.md            # Agent HUD 对接与排障指南
│   └── PUBLISHING_CHECKLIST.md       # 公开前脱敏与合规复核清单
├── examples/
│   └── club-notice/                  # 虚构示例：社团活动通知（含依据与两版草稿）
├── tools/
│   ├── cabinet_export.py             # 一键只读交接导出脚本
│   ├── sanitize_scan.py              # 自动化脱敏扫描脚本
│   └── constitution_check.py         # 总纲一致性与清单上限核对脚本
└── tests/                            # 单元测试套件
```

---

## 环境要求

- **Python 3.10+**（纯标准库实现，零第三方依赖，支持 Windows / macOS / Linux）
- （可选）[Agent HUD](https://github.com/jazzenchen/agent-hud-open) 用于跨客户端传递导出目录与交接语；无此工具时可直接手动交付同一份只读目录。

---

## 快速体验

完整操作见 [docs/QUICKSTART.md](docs/QUICKSTART.md)。以下以内置虚构示例 `examples/club-notice/` 演示核心命令：

```bash
# 1. 核对通用席位模板总纲一致性与检查清单条数上限
python tools/constitution_check.py

# 2. 对公开候选目录执行脱敏扫描（报告不暴露敏感原文）
python tools/sanitize_scan.py .

# 3. 演练“事实复核漏附依据”硬拦截（预期失败并提示补齐 --source）
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --out-dir ../_cabinet_handoffs

# 4. 补齐原始依据并导出只读交接副本（原项目外独立目录 + SHA-256 清单 + 简短交接语）
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --source examples/club-notice/sources/club_brochure.md \
  --out-dir ../_cabinet_handoffs
```

---

## 隔离能力边界（请务必阅读）

为了避免产生“工具通过即绝对安全”的错觉，本项目显式区分两层隔离：

- **软隔离（同工作区不同会话 + 模板约束）**：用于防止日常无意串台，**无法阻止**客户端扫描同一项目目录下的其他文件或历史草稿。
- **硬隔离（原项目外只读导出目录 + 独立会话/客户端）**：`cabinet_export.py` 将用户显式选中的文件复制到原项目之外的新目录并设为只读。复核者应在**新的会话中只打开该导出目录**，意见另存至用户指定位置。若复核客户端仍挂载原项目，目录分开仍不能保证上下文隔离。
- **扫描边界**：`sanitize_scan.py` 无命中**不能替代**人工确认资料来源与授权；遇到无法解析的二进制附件时，默认暂停并交由人工复核。

---

## 自动化检查与测试

```bash
python -m unittest discover -s tests -v
python tools/constitution_check.py
python tools/sanitize_scan.py .
```

---

## 创作者与协作（Authors & Credits）

- **Cartethy** — 项目发起人、治理章程与产品边界裁决
- **Gemini (via Google Antigravity)** — 协作架构搭建、零依赖工具实现、真稿测试与独立复核

---

## 许可协议

本仓库中的代码脚本、通用章程模板、检查清单与使用文档均采用 **MIT License** 开源，全文见 [LICENSE](LICENSE)。第三方项目声明与参考出处见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
