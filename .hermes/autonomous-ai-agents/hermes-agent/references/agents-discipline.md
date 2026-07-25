# Agent 强制开发纪律配置

将以下文件保存为 `~/.hermes/AGENTS.md` 以启用强制开发流程。

核心武器库（需提前配置）：
- `hermes skills tap add obra/superpowers`
- `hermes skills tap add forrestchang/andrej-karpathy-skills`
- 安装技能：brainstorming、karpathy-guidelines
- 内置技能：test-driven-development、systematic-debugging、writing-plans、subagent-driven-development、requesting-code-review

## 预期效果

配合 AGENTS.md 后，Agent 交付流程变为：
```
用户需求 → brainstorming 澄清 → writing-plans 拆 task
→ 子 Agent TDD 实现 → 审查 Agent 检查 → 测试全通过 → 交付
```

关键防回退机制：
- 反例清单（9 条常见捷径思维 + 对应真相）
- 三振出局（3 次修复失败 → 质疑架构）
- 交付检查清单（6 项全部满足才算完成）
