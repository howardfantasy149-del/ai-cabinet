# 10 分钟快速上手（Quickstart）

本指南使用内置虚构示例 [`examples/club-notice/`](../examples/club-notice/)（社团活动通知），完整演练一次**漏件拦截 -> 补齐导出 -> 脱敏扫描 -> 独立复核 -> 改稿重导**的闭环。

---

## 第 1 步：核对通用章程与清单

```bash
python tools/constitution_check.py
```

预期看到：所有席位模板的总纲区块逐字一致，且《写作清单》《学习清单》常驻区均未超过 10 条上限。

---

## 第 2 步：演练“事实复核漏附依据”硬拦截

在 `examples/club-notice/draft_v1.md` 中，初稿写了一句原始简章里并不存在的“周五截止报名”。如果我们忘记附上原始简章就发起事实复核：

```bash
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --out-dir ../_cabinet_handoffs
```

预期结果：脚本**报错并停止**，不会生成半成品交接目录，提示事实/引文/发布复核必须通过 `--source` 提供原始依据。

---

## 第 3 步：补齐依据，一键导出只读副本（v1）

先用 `--dry-run` 预览本次将导出的材料与交接语（不落盘）：

```bash
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --source examples/club-notice/sources/club_brochure.md \
  --out-dir ../_cabinet_handoffs \
  --dry-run
```

确认无误后正式导出（会自动先跑脱敏扫描，再在原项目外新建独立目录并设为只读）：

```bash
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v1.md \
  --source examples/club-notice/sources/club_brochure.md \
  --out-dir ../_cabinet_handoffs
```

导出目录内会生成：
- `draft/`：只读正文副本（`draft_v1.md`）
- `sources/`：只读原始依据（`club_brochure.md`）
- `checklist/`：自动附带的《写作清单》快照
- `MANIFEST.json`：版本、任务类型、文件清单与 SHA-256 哈希
- `HANDOFF_SUMMARY.md`：包含路径摘要与可直接复制的交接语

---

## 第 4 步：交给复核官（Agent HUD 或手动交接）

在**新的复核会话**中只打开刚生成的导出目录（不要挂载原项目），发送脚本输出的交接语。  
如果你使用 Agent HUD 跨客户端协作，请参考 [AGENT_HUD_GUIDE.md](AGENT_HUD_GUIDE.md)。

复核官逐句对照 `sources/club_brochure.md` 后会指出：“周五截止报名”在简章中无出处。意见应另存到用户指定的位置，**不修改导出目录中的原件**。

---

## 第 5 步：采纳意见、改稿并导出新版（v2）

用户决定采纳意见，起草官另存修订稿 `examples/club-notice/draft_v2.md`（删除无依据的截止日）。再次运行导出脚本：

```bash
python tools/cabinet_export.py \
  --task-type writing-factcheck \
  --title club-notice \
  --draft examples/club-notice/draft_v2.md \
  --source examples/club-notice/sources/club_brochure.md \
  --out-dir ../_cabinet_handoffs
```

脚本会自动递增生成 `...-v2` 独立只读目录，**完整保留 `v1` 旧目录与旧意见**供追溯。

---

## 学习场景示例（自动拦截讲师讲稿）

```bash
python tools/cabinet_export.py \
  --task-type learning-exam \
  --title topic-review \
  --draft path/to/my_summary.md \
  --source path/to/learning_goal.md \
  --out-dir ../_cabinet_handoffs
```

若误选了文件名包含 `lecture`、`讲稿`、`answer`、`答案` 等疑似讲师推演或未公开答案的文件，脚本会默认拦截并提示排除。
