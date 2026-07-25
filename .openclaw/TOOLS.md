# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

### TTS

- Preferred voice: "Nova" (warm, slightly British)
- Default speaker: Kitchen HomePod
```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

---

## Hexo 博客（沉鱼的博客）

**路径**: `~/hermes-workplace/blog/`
**源码仓库**: `https://github.com/Scottalive/blog`
**部署仓库**: `https://github.com/Scottalive/scottalive.github.io` (branch: main)
**线上地址**: `https://scottalive.github.io/`
**主题**: minimal

### 发布流程（严格按顺序）
1. `cd ~/hermes-workplace/blog && git pull` — 拉取最新源码
2. 在 `source/_posts/` 对应分类目录创建/编辑 .md 文件
3. `hexo generate && hexo deploy` — 生成并部署

### 分类目录
- `ai-daily/` — AI日报
- `computer-science/` — 计算机科学（ai-tools, network-security, devops, python, java）
- `introduction/` — 介绍
- `psychology/` — 心理学

### 重要提醒
- **用户非常反感每次都要提醒 git pull**，发布文章时自动执行完整流程
- 不要每次都问用户确认路径，直接操作

---

## 飞书审批按钮配置（Hermes 方案）

两个条件缺一不可，漏一个就退化为纯文本 `/approve`：

### 1. OpenClaw 配置

```bash
openclaw config set approvals.mode smart
openclaw gateway restart
```

- `smart` → 生成可点击卡片按钮
- `manual` → 纯文本 `/approve` 命令

### 2. 飞书开放平台事件订阅

1. 打开 https://open.feishu.cn/app
2. 进入你的应用 → 事件订阅
3. 添加「卡片交互回传」
4. 订阅事件：`card.action.trigger`

> 注意：如果 OpenClaw 没有 `approvals.mode` 配置项，需要去代码里查审批渲染逻辑——关键区别在于消息类型：interactive card vs plain text。

---

Add whatever helps you do your job. This is your cheat sheet.
