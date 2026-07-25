---
name: multica-agent-config
description: Design and configure AI agents on the Multica platform — persona instructions, skills, MCP servers, automation triggers, and multi-agent collaboration patterns.
version: 1.0.0
author: Hermes Agent
metadata:
  hermes:
    tags: [multica, agent, platform, devops, collaboration]
    category: devops
    related_skills: [claude-code, hermes-agent]
---

# Multica Agent Configuration

How to design and configure effective AI agents on the self-hosted Multica platform (localhost:9080 backend, :3000 frontend).

## Platform Overview

Multica is a project management platform where AI agents act as team members — they can be assigned to issues, create comments, update statuses, and run autonomously. Agents run through "runtimes" (Claude Code, Hermes, Codex, etc.) and are configured with instructions, skills, MCP servers, and automation triggers.

### Agent Anatomy

| Component | Purpose |
|-----------|---------|
| **指令 (Instructions)** | System prompt — defines role, work style, constraints. Injected into every task. |
| **Skills** | Reusable capability packs (SKILL.md + supporting files). Shared across agents. |
| **MCP 服务器** | Model Context Protocol servers — give agents access to external tools (databases, APIs, filesystem). |
| **环境变量** | Secrets and config (API keys, DB URLs). Not exposed to other agents. |
| **自定义参数** | Key-value pairs injected at runtime. |
| **自动化** | Cron-like triggers — create issues, run agents on schedule. |
| **运行时** | Backend execution engine (Hermes, Claude Code, Codex, etc.). |

## Agent Design Patterns

### Pattern 1: Single-Role Specialist

One agent, one well-defined responsibility. Example: daily task coach, PR reviewer, deployment bot.

```
指令: Concise role definition (3-5 paragraphs)
Skills: 1-2 focused skills
自动化: Daily cron trigger
```

### Pattern 2: Orchestrator + Workers

A coordinator agent creates and assigns issues to worker agents. Workers have specialized skills. Orchestrator collects results and produces summaries.

```
学习教练 (Orchestrator) → 创建 Issue
    ├── 代码题 → 指派给 Claude (code review worker)
    ├── 架构题 → 指派给 Hermes (deep reasoning)
    └── 汇总评分 → 学习教练自己处理
```

### Pattern 3: Scheduled Reporter

Agent runs on cron, queries state (database/files), produces structured report as an Issue.

## Instruction Writing Guide

Good agent instructions are concise and constraint-driven:

```
你是一名 [角色]，专注于 [领域]。

## 工作风格
- [行为规则 1]
- [行为规则 2]

## 约束
- [硬性限制 1]
- [硬性限制 2]

## 输出格式
[期望的输出结构]
```

**Pitfalls**:
- Don't put business logic in instructions. Rules (scoring, state transitions, task generation logic) belong in skills or code.
- Instructions are for persona and workflow, not computation.

## Automation Triggers

Multica supports scheduled issue creation. Use for:
- Daily task generation (every morning)
- Weekly progress reports (every Sunday)
- Deadline reminders

The trigger creates an Issue; the agent's instructions determine whether it auto-claims and processes it.

### Web UI Pitfalls When Creating Automations (Programmatic)

When using browser automation (Playwright/CDP) to fill the Multica automation dialog:

1. **Hour input is a React controlled component.** Setting `input.value = '08'` alone does nothing — React owns the value. Must use `nativeInputValueSetter` + dispatch `input` event with `bubbles: true`:
   ```
   const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
   setter.call(input, '08');
   input.dispatchEvent(new Event('input', { bubbles: true }));
   ```

2. **Rich-text editor (tiptap/ProseMirror-like).** The automation prompt field is a contenteditable rich-text editor, not a plain textarea. Setting `editor.innerHTML = '<p>new content</p>'` followed by `editor.dispatchEvent(new Event('input', { bubbles: true }))` works and does survive save in the current Multica version. The DOM structure is simple HTML paragraphs and lists — no ProseMirror wrapper. Don't bother with ProseMirror API calls; plain `innerHTML` + event dispatch is sufficient.

3. **Time display is UTC internally.** The dialog shows "Shanghai GMT+8" as the label, but the value you enter is treated as UTC. After saving, the detail page shows the scheduled time in UTC (e.g., "下次：6月8日 00:00" = 08:00 Beijing time). This is correct behavior — do not try to fix it.

4. **Verify after save.** Always check the detail page's "下次：..." line after saving to confirm the time stuck. If it shows a wrong time, delete and recreate rather than editing (editing has the same React input issues).

## Common Pitfalls

- **Issue status defaults to "审核中" (in_review)**: When an agent creates an issue via automation, Multica places it in the "审核中" (Review) column by default — NOT "进行中" (In Progress). This means the issue may not be visible at a glance. **Fix**: in the automation prompt, explicitly instruct the agent to set the issue status to "In Progress" (进行中) after creation. Example: `**状态必须设为 In Progress（进行中），不要留在 Review**`. If an existing issue needs fixing, update the PostgreSQL `issue` table directly: `UPDATE issue SET status='in_progress' WHERE number=N AND workspace_id=(SELECT id FROM workspace WHERE slug='xxx');`.

- **Agent stuck in 404 loop — `provider=custom` fallback (⚠️ critical)**: When Multica starts Hermes via ACP, it passes `provider=custom` to the runtime. If Hermes's `config.yaml` has no provider named `custom` and `base_url` is empty, Hermes falls back to MiniMax's legacy endpoint (`api.minimax.io/anthropic`) which may return 404. The agent retries 3 times per task, fails, and the daemon creates a new task — causing an endless loop. **Symptoms**: Multica UI shows agent status cycling, `agent_task_queue` accumulates `failed` entries with error `hermes provider error: HTTP 404: 404 page not found`, and `~/.hermes/logs/agent.log` shows `provider=custom` + `api.minimax.io/anthropic`. **Fix in two steps**: (1) Add a `custom` provider to Hermes's `custom_providers` pointing to a working endpoint (e.g. `api.deepseek.com/v1`), (2) set the agent's `model` in the Multica DB to a plain model name (e.g. `deepseek-v4-pro`) — not `provider:model` format, since Multica handles provider routing separately. Then retrigger: set `issue.status='todo'` and INSERT into `agent_task_queue` with `status='queued'`.

- **Retrigger a failed agent task via PostgreSQL**: When a task failed due to a configuration error that's now fixed, the fastest way to retrigger is through direct DB manipulation:
  ```bash
  # 1. Reset issue to triggerable state
  docker exec multica-postgres-1 psql -U multica -d multica \
    -c "UPDATE issue SET status='todo' WHERE id='<issue-uuid>';"
  # 2. Insert a new queued task (the daemon polls for queued tasks)
  docker exec multica-postgres-1 psql -U multica -d multica \
    -c "INSERT INTO agent_task_queue (agent_id, issue_id, status, runtime_id)
        VALUES ('<agent-uuid>', '<issue-uuid>', 'queued',
        (SELECT runtime_id FROM agent WHERE id='<agent-uuid>'));"
  # 3. Monitor: status transitions queued→dispatched→running→completed/failed
  ```
  The daemon polls `agent_task_queue` for `status='queued'` entries matching its runtime. No restart needed.

- **Bypass CSRF/API for direct state changes**: When Multica's Web UI or REST API is blocked (CSRF validation, session expiry, browser sandbox issues), bypass both by directly updating the PostgreSQL database inside the Docker container:
  ```bash
  docker exec multica-postgres-1 psql -U multica -d multica \
    -c "UPDATE issue SET status='in_progress' WHERE number=1;"
  ```
  Key tables: `issue` (status, title, description), `autopilot` (description=prompt, title), `workspace` (slug→id mapping), `agent` (instructions). Use `\dt` to list all tables and `information_schema.columns` to explore schema.

- **Over-engineering early**: Start with one agent and one instruction. Add skills and automation only when the single-agent workflow is stable.
- **Prompt as database**: Don't store state in prompts. Use a real store (SQLite, files) for learning progress, scores, history.
- **Silent failures**: Agents that fail silently are worse than no agent. Always include a "report failure" step.
- **Concurrency**: Max parallel tasks setting controls how many issues an agent can work on simultaneously. Set conservatively (1-3) unless tasks are fully independent.
- **Quality bar for learning systems**: When building a learning coach or any educational tool, never stop at topic names or skeleton outlines. Users expect concrete, actionable resources — exact article links, video URLs, estimated time per resource. A learning plan without actual resources is a todo list, not a learning system. The user's feedback "直接给我个题目太拉了" means the gap between expectation and delivery is unacceptable — fix it immediately, don't defend it.
- **Python f-string quoting with dict access**: `f"... {module['topic']} ..."` causes `SyntaxError: unterminated f-string literal` when the outer string uses single quotes, because the f-string parser sees `'` and thinks the string ended. Use double quotes: `f"... {module[\"topic\"]} ..."` or string concatenation: `"..." + module["topic"] + "..."`.

### Real-World Example: Learning Coach Agent

A fully implemented gamified learning coach deployed on Multica. The agent manages a 6-domain skill tree with tiered rankings (青铜→钻石), generates daily tasks and on-demand challenges, auto-scores answers, tracks progress in SQLite, and triggers rank-up exams.

**Architecture**: Multica agent (instructions) → Hermes CLI (runtime) → `learning_coach.py` (CLI tool) → `learning_coach.db` (SQLite). The CLI tool is the bridge — the agent calls it to query state and record results. Question generation and scoring happen in the LLM layer; database operations are deterministic Python.

See `references/learning-coach-design.md` for full schema, agent instructions, syllabus format, and implementation details. See `scripts/learning_coach_cli_reference.py` for the canonical CLI tool reference.
