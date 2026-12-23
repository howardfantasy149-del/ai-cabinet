# 公开前脱敏与合规检查清单

> 原则：**从空目录整理公开候选文件，先扫描再首次提交；任何命中项或不可解析附件均先暂停，人工确认处理后再继续。**

---

## 1. 准备公开候选目录

- [ ] 新建独立空目录整理待公开文件，**不直接**在包含私人学习笔记或聊天记录的个人工作区执行 `git init`。
- [ ] 检查 `.gitignore` 已排除本地交接目录（`_cabinet_handoffs/`、`.handoff/`）与自定义私密词表（`.sanitize-words.txt`）。
- [ ] 仓库根目录已放入维护者拍板的正式 `LICENSE` 文件，且 `THIRD_PARTY_NOTICES.md` 已登记所有外部依赖与参考出处。

## 2. 自动化脱敏扫描

如果个人环境中存在特定的私有项目名、网名、账号前缀或专有目录名，先在本地创建 `.sanitize-words.txt`（每行一个词，已加入 `.gitignore`，切勿提交）：

```bash
# 扫描整个公开候选目录（严格模式：命中敏感规则或存在不可解析附件均返回非零状态码）
python tools/sanitize_scan.py . --keywords-file .sanitize-words.txt

# 若本机已初始化 Git 仓库，提交前可仅复核已暂存文件
python tools/sanitize_scan.py --staged --keywords-file .sanitize-words.txt
```

核对要求：
- [ ] 扫描结果 `0` 条敏感命中（无密钥特征、无本地绝对路径、无内部会话 ID、无私有关键词）。
- [ ] 如存在 `UNPARSEABLE_ATTACHMENT`（如 `.pdf` / `.png` / `.docx` 等二进制附件），已逐个人工核对元数据与内容授权，确认安全后再决定保留或移除。
- [ ] 确认扫描报告本身未向日志或终端写入敏感原文（脚本默认仅输出相对路径、问题类型与行号）。

## 3. 制度一致性与测试回归

```bash
python tools/constitution_check.py
python -m unittest discover -s tests -v
```

- [ ] 席位模板总纲一致性核对通过，检查清单常驻区均未超限。
- [ ] 全部单元测试通过。

## 4. 非当事席位复核与最终发布裁决

- [ ] 请非当事席位检查公开候选目录的结构、能力边界说明与第三方声明，确认无夸大宣传或授权模糊项。
- [ ] 如仍存在敏感残留、许可疑问或误交接风险，保留本地版本、暂缓推送。
- [ ] **是否公开推送至 GitHub，由维护者（君主）最终决定。**
