# Learning Coach Agent — Implemented System

> Status: Phase 2 implemented 2026-06-07. Running on Multica.
> v1→v2: Added full learning resources (articles, videos, links) per module. Not just topic names.

## Goal

A gamified AI learning coach on Multica that manages the user's AI engineering skill training — daily structured learning plans (with actual resources), on-demand challenges, automated scoring, rank-up exams, and module-level progress tracking.

## Architecture

```
Multica Agent "AI工程师每日学习计划提醒智能体"
    │
    │ 指令 (persona + workflow)
    │ 运行时: Hermes (Mac)
    │ 模型: DeepSeek V4 Pro (cloud API)
    │
    ├── 每日 08:00 自动化触发 → 创建 Issue
    └── 用户说"挑战" → 出题 → 评分 → 记录
         │
         ▼
    learning_coach.py v2 (CLI bridge)
         │
         ▼
    learning_coach.db (SQLite — 7 tables)
    learning_syllabus.yaml (curriculum outline)
```

**Key design decision**: The CLI tool is a state-management bridge. Learning resources (URLs) are stored in SQLite. Question generation and scoring happen in the LLM layer. The CLI handles deterministic CRUD only — no AI logic in Python.

## File Inventory

| File | Purpose |
|------|---------|
| `~/.hermes/learning_coach.db` | SQLite — 7 tables (see schema below) |
| `~/.hermes/learning_syllabus.yaml` | 6 domains × 4 ranks curriculum outline |
| `~/.hermes/learning_coach.py` | CLI v2 — 12 commands for all operations |

## Database Schema

### learning_modules — Real learning resources per topic (NEW in v2)
```
domain TEXT NOT NULL
rank TEXT NOT NULL       (青铜/白银/黄金/钻石)
topic TEXT NOT NULL      (e.g. "文件读写与路径处理")
resources TEXT NOT NULL  (JSON array: [{type:"article"|"video", title, url, minutes}])
estimated_total_minutes INTEGER
completed INTEGER DEFAULT 0
completed_at TEXT
```

Each module has actual, functional, free learning resources — RealPython articles, official docs, YouTube videos, etc. No placeholder links.

### skill_tree — Per-domain ranking and score
```
domain TEXT PK           ('python','llm','agent','engineering','tools','comprehensive')
rank TEXT                (青铜/白银/黄金/钻石)
score INTEGER            (0-1000, 300 points per rank tier)
total_challenges INTEGER
total_passed INTEGER
```

### daily_tasks — Daily task tracking (updated in v2)
```
date TEXT, domain TEXT,
task_description TEXT,
status TEXT              ('pending'|'completed'|'skipped'),
score INTEGER,
module_id INTEGER        (NEW: links to learning_modules)
plan_type TEXT           (NEW: 'light'|'deep'|'weekend')
detail_json TEXT         (NEW: full plan as JSON)
```

### challenge_log — Every challenge attempt
```
domain, challenge_type   ('daily'|'free'|'exam'),
rank_at_time, score (0-100), max_score,
passed (0/1), feedback, created_at, completed_at
```

### learning_roadmap — 13 modules across 4 phases
```
phase (0-3), module, title,
status ('locked'|'active'|'completed'), prerequisite
```

### exam_results — Rank-up exam history
```
domain, from_rank, to_rank, total_score,
detail (JSON), passed
```

### user_profile — Key-value metadata
```
key: name, age, role, learning_start, schedule (JSON)
```

## CLI v2 Commands

```
python3 ~/.hermes/learning_coach.py daily-plan          # Full daily learning plan (resources + challenge)
python3 ~/.hermes/learning_coach.py next-module          # List upcoming uncompleted modules
python3 ~/.hermes/learning_coach.py complete <id>        # Mark module as completed
python3 ~/.hermes/learning_coach.py progress             # Full progress (modules + skills + week stats)
python3 ~/.hermes/learning_coach.py challenge <domain> [rank]  # Generate challenge prompt (for LLM)
python3 ~/.hermes/learning_coach.py score <d> <t> <s> <m> <p> <feedback>  # Record score
python3 ~/.hermes/learning_coach.py exam-check <domain>  # Check if rank-up exam triggered
python3 ~/.hermes/learning_coach.py exam-pass <d> <from> <to> <score> <detail>
python3 ~/.hermes/learning_coach.py weekly-report        # Week stats
python3 ~/.hermes/learning_coach.py syllabus             # Output YAML as JSON
python3 ~/.hermes/learning_coach.py roadmap              # Phase/module progress
```

All commands output JSON. No arguments means no required arguments beyond what's shown.

### Key command: `daily-plan` output

Returns a full learning plan with:
- `learning_guide`: Markdown with topic, domain, rank, estimated time, and **resource links with minutes**
- `challenge_prompt`: Prompt for the LLM to generate a quiz tailored to today's topic and rank
- `plan_type`: `light` (30min, Mon/Tue/Thu), `deep` (60min, Wed/Fri), `weekend` (90min, Sat/Sun)
- `resources`: Structured JSON array of articles/videos with titles, URLs, and estimated minutes

## Syllabus Structure

6 domains with learning resources embedded in `learning_modules` table:
- 🐍 Python 工程 (5 bronze modules: file I/O, collections, decorators, exceptions, venv)
- 🧠 LLM 原理 (4 bronze + 3 silver modules: tokenizer, embeddings, sampling, context, transformer, attention, model families)
- 🤖 Agent 设计 (2 bronze modules: tool calling, function schema)
- 🔧 工程实战 (3 bronze modules: git, lint, env config)
- 🛠 AI 工具链 (3 bronze modules: Claude Code, Cursor, GitHub)
- ⚔️ 综合挑战 (cross-domain, no static modules yet)

Each domain has 4 ranks (青铜/白银/黄金/钻石). The `learning_modules` table stores actual resources for all implemented modules (20 total as of 2026-06-07).

## Quality Rule: Resources, Not Just Topics

**Critical lesson from v1→v2**: When building a learning system, never give users just topic names (e.g., "Python 基础巩固"). Users need concrete, actionable resources — exact articles, videos, docs with links and time estimates. A learning plan without resources is a todo list, not a learning system.

The user's feedback "直接给我个题目太拉了" was about the v1 daily task that only gave a topic name with no learning materials. This drove the complete redesign.

**Domestic resource requirement**: Resources must be accessible from China without VPN. Prefer 廖雪峰、菜鸟教程、B站(李沐等)、知乎、掘金、CSDN、Python官方中文文档. Avoid RealPython, YouTube, Anthropic docs, and other blocked sites. All 20 modules updated to domestic-only resources on 2026-06-07.

## Multica Automation Prompt (v2)

```
请执行以下操作创建今日学习计划：

1. 运行 python3 ~/.hermes/learning_coach.py daily-plan
2. 解析输出的 JSON，提取 learning_guide 和 challenge_prompt
3. 在 Issue 中展示完整的 learning_guide（包含学习材料链接）
4. 在 Issue 末尾展示 challenge_prompt 作为今日检验
5. Issue 标题格式：📖 今日学习 - 日期 - 主题名称
6. 将 Issue 分配给「AI工程师每日学习计划提醒智能体」

如果今日计划已存在（status=exists），直接展示已有计划即可。
```

## Agent Instructions (abbreviated — stored in Multica agent config)

The agent persona instructs it to:
1. On daily trigger: run `daily-plan`, create Issue with full learning guide + challenge
2. On challenge request: run `challenge <domain>`, generate and score quiz, record with `score`
3. On completion: `complete <id>` to mark module done
4. On exam trigger: `exam-check` → 4-question exam → `exam-pass`

Constraints: always run CLI before generating questions, adapt difficulty to current rank, every attempt must be scored and recorded, Chinese interaction.

## Pitfalls

- **CLI tool is a bridge, not a question generator**: The LLM generates questions and scores. The CLI handles database CRUD only.
- **`daily-plan` not `create-daily-task`**: v1 used `create-daily-task`. v2 uses `daily-plan` which outputs structured learning resources.
- **F-string quoting with dict access**: In Python f-strings, `f"... {module['topic']} ..."` causes SyntaxError when the outer string uses single quotes. Use `f"... {module[\"topic\"]} ..."` or string concatenation: `"..." + module["topic"] + "..."`.
- **record-score arg order**: `domain type score max_score passed feedback` — feedback takes all remaining args.
- **Daily plan dedup**: `daily-plan` checks for existing tasks on same date and returns `{"status": "exists"}` rather than creating duplicates.
- **Plan type scheduling**: Light days (Mon/Tue/Thu) = 30min budget. Deep days (Wed/Fri) = 60min. Weekend = 90min. The CLI handles this automatically based on Python `date.weekday()`.
- **Multica time display**: 00:00 UTC = 08:00 Beijing time. The detail page shows UTC — this is correct, don't try to "fix" it.
- **React controlled hour input**: Setting `input.value` via JS doesn't update React state. Use `nativeInputValueSetter` + dispatch `input` event with `bubbles: true`.
