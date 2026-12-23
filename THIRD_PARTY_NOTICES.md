# Third-Party Notices & References（第三方声明与参考）

本项目（**AI Cabinet**）自身的代码与文档均采用 **MIT License**（见 [LICENSE](LICENSE)），仅包含通用章程模板、检查清单、独立编写的轻量校验脚本及外部工具配置说明。

- **不包含**任何第三方客户端本体或上游源码；
- **不包含**任何模型 API 密钥、个人会话记录、本机配置文件或私人学习资料；
- 任何授权状态不明确的材料均**不得**纳入本公开仓库。

---

## 1. 可选外部对接工具

### Agent HUD (`jazzenchen/agent-hud-open`)

- **关系**：可选外部依赖（用户自行安装），本仓库仅提供基于占位符的配置说明与排障指南，**不复制、不捆绑**其源代码或二进制发行包。
- **上游仓库**：<https://github.com/jazzenchen/agent-hud-open>
- **上游许可证**：Apache License 2.0（[上游 LICENSE](https://github.com/jazzenchen/agent-hud-open/blob/main/LICENSE)）
- **参考文档**：[Agent Messages 说明](https://github.com/jazzenchen/agent-hud-open/blob/main/docs/agent-messages.md)
- **说明**：不同客户端与 Agent HUD 版本的实际兼容范围请以上游发布说明为准。

---

## 2. 制度设计参考

### julian-constitution (`jinming4869/julian-constitution`)

- **关系**：设计思路借鉴（多 AI 角色分权、判例化检查清单、总纲一致性自动核对的理念）。
- **上游仓库**：<https://github.com/jinming4869/julian-constitution>
- **上游许可说明**：上游仓库代码采用 MIT，文本采用 CC BY 4.0。本项目未直接复制其宪法原文与脚本源码，全部模板与脚本均为面向“不设首相、用户直调、学习与写作”场景的独立重写。

---

## 3. 维护提醒

每当引入新的外部工具说明、第三方脚本或引用材料时，必须先核实其许可证并同步登记在本文件中。
