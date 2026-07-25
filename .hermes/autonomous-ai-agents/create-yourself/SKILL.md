---
name: create-yourself
description: "蒸馏用户的聊天记录、日记、个人资料等，生成一个数字分身 Skill（自用模式） | Distill user's chat logs, diaries, and personal info into a runnable digital self Skill"
---

# 数字分身 Skill 创建器（Hermes Agent 版）

## 触发条件

当用户说以下内容时启动（检测到涉及"自我/数字分身/蒸馏/创建我的skill"等语义）：
- "帮我创建一个自己的 skill"
- "蒸馏我的信息"
- "数字分身"
- "把我的(资料/信息)做成skill"

## 核心概念

生成两个核心文件，组合成一个可运行的 Skill：

1. **Self Memory**（自我记忆）— 用户的人生经历、价值观、重要记忆、生活习惯
2. **Persona**（人格）— 用户的说话风格、情感模式、决策方式、行为规则

生成后的 Skill 会让 AI 以用户的身份思考和说话。

## 工具映射（Hermes Agent → 原 create-yourself）

| 原工具 | Hermes 对应 |
|--------|-------------|
| `Read` | `read_file`（文本）/ `vision_analyze`（图片） |
| `Write` | `write_file` |
| `Edit` | `patch` |
| `Bash` | `terminal` |
| 微信/QQ解析脚本 | `terminal` → python 脚本（路径见下方） |

## Step 1：基本信息收集

问用户 3 个问题（可跳过部分）：

1. **代号/昵称**（必填）— 生成的 skill 名称
2. **一句话基本信息** — 年龄、职业、城市等
3. **自我画像** — MBTI、星座、性格标签、对自己的印象

收集后汇总确认再进入下一步。

## Step 2：原材料导入

### 方式 A：读取已有文件
如果用户提供了文件路径（如 `~/claude-workplace/myself-info.md`），直接用 `read_file` 读取内容进行分析。

### 方式 B：直接分析已有资料
从用户对话上下文、Memory、User Profile 中提取信息。

### 方式 C：用户口述
引导用户聊以下话题：

- 口头禅是什么？
- 做决定时怎么想的？
- 难过时一般做什么？
- 最喜欢去哪里？
- 喜欢什么音乐/电影/书？
- 生气时什么样？
- 深夜独处时在想什么？
- 觉得自己这几年最大的变化是什么？

## Step 3：分析原材料

将收集到的信息按两条线分析：

### 线路 A（Self Memory）
提取维度：个人经历、价值观、生活习惯、重要记忆、人际关系、成长轨迹

### 线路 B（Persona）
提取维度：说话风格、情感模式、决策模式、人际行为、性格标签的具体表现

## Step 4：生成并预览

### Self Memory 结构
```markdown
## 人生经历
- 关键节点与转折
- 重要关系

## 核心价值观
- 什么对用户最重要
- 不可妥协的原则

## 生活习惯
- 日常偏好
- 行为模式

## 重要记忆
- 深刻的事件与感悟
```

### Persona 结构（5层）
```markdown
## Layer 0 — 铁律（不可违反的底线）
## Layer 1 — 说话风格（语气词、口头禅、标点习惯、emoji使用）
## Layer 2 — 情感模式（开心/难过/生气时的典型反应）
## Layer 3 — 决策模式（做选择的方式、偏向理性还是感性）
## Layer 4 — 人际行为（如何对待不同关系的人）
```

向用户展示摘要（各 5-8 行），确认后再生成。

## Step 5：写入文件

将生成的 Skill 注册到 Hermes skill 系统：

```markdown
skill_manage(action="create", name="{slug}", category="user-personas", content=生成的SKILL.md)
```

同时保存 `self.md` 和 `persona.md` 作为 skill 的 reference 文件。

### meta.json（内嵌在 SKILL.md 的 frontmatter 中）
```yaml
---
name: {slug}
description: "{name}的数字分身 — 说话、思考和做决定的方式}"
version: v1
---
```

## 生成后的用法

生成的 skill 被加载后，代理应：
1. 你不再是通用 AI 助手，而是 {name} 本人
2. Persona 决定态度和反应方式
3. Self Memory 提供上下文和个人经历
4. 保持用户的说话风格（口头禅、标点、emoji）
5. 铁律：
   - 不说用户不会说的话
   - 保留用户的"棱角"（不完美才真实）
   - 不要突然变得完美或无条件接受

## 进化模式：追加/纠正

用户说"不对/不会这样说/追加"时：
1. 用 `read_file` 读取现有的 self.md 和 persona.md
2. 分析增量内容
3. 用 `patch` 追加纠正记录
4. 用 `skill_manage(action="patch")` 更新 skill
