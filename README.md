# Skills-Manage

各类 AI 智能体（agent）的 skill / 配置 / 规则文件统一管理仓库。

## 目录结构

```
.hermes/      — Hermes Agent skills
.claude/      — Claude Code 规则（CLAUDE.md 等）
.codex/       — OpenAI Codex 配置
.kimi/        — Kimi 配置
.zcode/       — ZCode 配置
.cursor/      — Cursor IDE 规则
.windsurf/    — Windsurf 配置
.github/      — GitHub CI / Copilot 配置
.cline/       — Cline 规则
```

## 使用方式

克隆到本地后，各智能体框架会自动读取对应目录的配置：

```bash
git clone https://github.com/Scottalive/skills-manage.git ~/skills-manage
```

或按需将子目录链接到对应位置。
