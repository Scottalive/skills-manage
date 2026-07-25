---
name: hermes-agent
description: "Configure, extend, or contribute to Hermes Agent."
version: 2.0.0
author: Hermes Agent + Teknium
license: MIT
metadata:
  hermes:
    tags: [hermes, setup, configuration, multi-agent, spawning, cli, gateway, development]
    homepage: https://github.com/NousResearch/hermes-agent
    related_skills: [claude-code, codex, opencode]
---

# Hermes Agent

Hermes Agent is an open-source AI agent framework by Nous Research that runs in your terminal, messaging platforms, and IDEs. It belongs to the same category as Claude Code (Anthropic), Codex (OpenAI), and OpenClaw — autonomous coding and task-execution agents that use tool calling to interact with your system. Hermes works with any LLM provider (OpenRouter, Anthropic, OpenAI, DeepSeek, local models, and 15+ others) and runs on Linux, macOS, and WSL.

What makes Hermes different:

- **Self-improving through skills** — Hermes learns from experience by saving reusable procedures as skills. When it solves a complex problem, discovers a workflow, or gets corrected, it can persist that knowledge as a skill document that loads into future sessions. Skills accumulate over time, making the agent better at your specific tasks and environment.
- **Persistent memory across sessions** — remembers who you are, your preferences, environment details, and lessons learned. Pluggable memory backends (built-in, Honcho, Mem0, and more) let you choose how memory works.
- **Multi-platform gateway** — the same agent runs on Telegram, Discord, Slack, WhatsApp, Signal, Matrix, Email, and 10+ other platforms with full tool access, not just chat.
- **Provider-agnostic** — swap models and providers mid-workflow without changing anything else. Credential pools rotate across multiple API keys automatically.
- **Profiles** — run multiple independent Hermes instances with isolated configs, sessions, skills, and memory.
- **Extensible** — plugins, MCP servers, custom tools, webhook triggers, cron scheduling, and the full Python ecosystem.

People use Hermes for software development, research, system administration, data analysis, content creation, home automation, and anything else that benefits from an AI agent with persistent context and full system access.

**This skill helps you work with Hermes Agent effectively** — setting it up, configuring features, spawning additional agent instances, troubleshooting issues, finding the right commands and settings, and understanding how the system works when you need to extend or contribute to it.

**Docs:** https://hermes-agent.nousresearch.com/docs/

## Quick Start

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash
hermes                          # Interactive chat
hermes chat -q "query"          # Single query
hermes setup                    # Setup wizard
hermes model                    # Change model/provider
hermes doctor                   # Check health
```

## Full CLI & Config Reference

Complete CLI commands, slash commands, config sections, providers, toolsets, security toggles, voice setup, and spawning patterns are in **`references/hermes-cli-reference.md`** — load with `skill_view(name='hermes-agent', file_path='references/hermes-cli-reference.md')` when you need them.

## Key Paths

```
~/.hermes/config.yaml       Main configuration
~/.hermes/.env              API keys and secrets
$HERMES_HOME/skills/        Installed skills
~/.hermes/sessions/         Session transcripts
~/.hermes/logs/             Gateway and error logs
~/.hermes/auth.json         OAuth tokens and credential pools
~/.hermes/hermes-agent/     Source code (if git-installed)
```

Profiles use `~/.hermes/profiles/<name>/` with the same layout.

## Troubleshooting

### Voice not working
1. Check `stt.enabled: true` in config.yaml
2. Verify provider: `pip install faster-whisper` or set API key
3. In gateway: `/restart`. In CLI: exit and relaunch.

### Tool not available
1. `hermes tools` — check if toolset is enabled for your platform
2. Some tools need env vars (check `.env`)
3. `/reset` after enabling tools

### Model/provider issues
1. `hermes doctor` — check config and dependencies
2. `hermes login` — re-authenticate OAuth providers
3. Check `.env` has the right API key
4. **Copilot 403**: `gh auth login` tokens do NOT work for Copilot API. You must use the Copilot-specific OAuth device code flow via `hermes model` → GitHub Copilot.

### Changes not taking effect
- **Tools/skills:** `/reset` starts a new session with updated toolset
- **Config changes:** In gateway: `/restart`. In CLI: exit and relaunch.
- **Code changes:** Restart the CLI or gateway process

### Skills not showing
1. `hermes skills list` — verify installed
2. `hermes skills config` — check platform enablement
3. Load explicitly: `/skill name` or `hermes -s name`

### Config YAML syntax error → gateway silent death (⚠️ common)

A single indentation error in `config.yaml` can permanently kill the gateway with no obvious symptom. The sequence:

1. Gateway restarts (update, `/restart`, crash)
2. YAML parser fails on the malformed config → process exits with **exit code 0** (clean exit)
3. LaunchAgent KeepAlive only restarts on non-zero exit (`SuccessfulExit=false` → won't restart clean exits)
4. Gateway stays dead until config is fixed and manually restarted

**Symptoms:** gateway was working fine, stopped responding, `launchctl print gui/.../ai.hermes.gateway` shows `state = not running` with `last exit code = 0`. Logs end with `Warning: Failed to load config: while parsing a block mapping` pointing to a line number.

**Common indentation traps:**
- `platform_toolsets` — each platform's list items must be indented 2 spaces past the key: `  telegram:\n    - hermes-telegram` (NOT `  telegram:\n  - hermes-telegram`)
- `custom_providers` — each `- name:` must be indented 2 spaces under `custom_providers:`

**Fix:**
```bash
# Validate YAML before restart
python3 -c "import yaml; yaml.safe_load(open('$HOME/.hermes/config.yaml')); print('OK')"
# If it fails, fix the line it points to, then restart
launchctl kickstart gui/$(id -u)/ai.hermes.gateway
# Or if kickstart fails (service stopped):
launchctl start gui/$(id -u)/ai.hermes.gateway
```

### Gateway issues
Check logs first:
```bash
grep -i "failed to send\|error" ~/.hermes/logs/gateway.log | tail -20
```

Common gateway problems:
- **Gateway dies on SSH logout**: Enable linger: `sudo loginctl enable-linger $USER`
- **Gateway dies on WSL2 close**: WSL2 requires `systemd=true` in `/etc/wsl.conf` for systemd services to work. Without it, gateway falls back to `nohup` (dies when session closes).
- **Gateway crash loop**: Reset the failed state: `systemctl --user reset-failed hermes-gateway`

### Platform-specific issues
- **Discord bot silent**: Must enable **Message Content Intent** in Bot → Privileged Gateway Intents.
- **Slack bot only works in DMs**: Must subscribe to `message.channels` event. Without it, the bot ignores public channels.
- **Windows HTTP 400 "No models provided"**: Config file encoding issue (BOM). Ensure `config.yaml` is saved as UTF-8 without BOM.
- **Feishu: connected but no message response**: Two common root causes — (a) app has no bot capability enabled (go to 添加应用能力 → 机器人; API returns `"app do not have bot"`), (b) `im.message.receive_v1` event not subscribed in 事件订阅 (even WebSocket mode requires this; leave Request URL empty). Also check `GATEWAY_ALLOW_ALL_USERS=true` is set. Full guide: references/feishu-setup.md.
- **Feishu: 审批卡片按钮显示但点击无响应**：交互卡片按钮（send_exec_approval）本身已实现，按钮展示正常但点击无效的根因是没有订阅 `card.action.trigger` 事件。去飞书开放平台 → 事件订阅 → 添加事件 → 搜索「卡片动作触发」并添加。修复后日志显示 `Feishu button resolved` 而非 `User approved via /approve`。需要 `approvals.mode: smart` 才会发送交互卡片（`manual` 模式走纯文本 `/approve`）。`clarify()` 工具在飞书网关中不可用，需确认时直接用自然语言提问。
- **Feishu: bot not searchable**: Enterprise self-built app bots don't appear in global search. Find via 工作台 or add to a group chat (群设置 → 添加机器人). Also verify bot capability is enabled and app is published with correct visibility scope.
- **macOS 开机自启**: Gateway 和 Dashboard 均可通过 LaunchAgent 实现开机自启 + 崩溃重启。模板见 references/macos-launchagent.md。

### Memory full — capacity upgrade path

**Symptom:** `memory add` fails with "Memory at X/Y chars, adding would exceed limit." Built-in memory has a configurable char limit (default 2,200).

**Fix — raise the limit (30 seconds, no restart needed for next session):**

```bash
hermes config set memory.memory_char_limit 5000
hermes config set memory.user_char_limit 3000
```

This is just a config value, not a hard cap. Set to 100000 for practical "unlimited" built-in memory. Restart gateway for the new limit to take effect.

**Fix — holographic plugin (unlimited local SQLite):**

For truly unlimited capacity with FTS5 search, trust scoring, and vector retrieval:

```bash
# Install
hermes plugins install duquesnay/hermes-plugin-holographic --enable
# Switch provider
hermes config set memory.provider holographic
# Restart
hermes gateway restart
```

No API key needed — pure local SQLite. The built-in MEMORY.md is still active as fallback, but holographic provides `fact_store` (9 CRUD/search/reason actions) and `fact_feedback` (trust score training). Verify with `hermes memory status`.

After installing, the `memory_char_limit` becomes effectively irrelevant — holographic stores facts in SQLite with no practical size limit. The `user_char_limit` still applies to the built-in USER.md profile.

### Auxiliary models not working

If `auxiliary` tasks (vision, compression, session_search) fail silently:

**Scenario A: `auto` provider with no backend**
The `auto` provider can't find a backend. Either set `OPENROUTER_API_KEY` or `GOOGLE_API_KEY`, or explicitly configure each auxiliary task's provider:
```bash
hermes config set auxiliary.vision.provider <your_provider>
hermes config set auxiliary.vision.model <model_name>
```

**Scenario B: `provider: custom` with empty `base_url` (⚠️ common gotcha)**
When auxiliary models are configured as `provider: custom` with `base_url: ''` and `api_key: ''`, the gateway does NOT fall back to the main model's provider — it falls back to MiniMax's Anthropic-compatible endpoint (`https://api.minimax.io/anthropic`). If that endpoint goes down (returns 404), ALL gateway responses silently fail even though Feishu/Telegram/etc. WebSocket stays connected.

**Symptoms:** Messages arrive, platform connection looks healthy, but the user never sees a reply. Gateway logs show `NotFoundError [HTTP 404]` with `provider=custom` at `api.minimax.io/anthropic`.

**Fix:** point auxiliary models to a working provider:
```bash
# Example: use the same provider as the main model (dee-seek → api.deepseek.com/v1)
hermes config set auxiliary.vision.provider dee-seek
hermes config set auxiliary.web_extract.provider dee-seek
hermes config set auxiliary.compression.provider dee-seek
hermes config set auxiliary.title_generation.provider dee-seek
# ... repeat for other auxiliary entries
hermes gateway restart
```
Or edit `~/.hermes/config.yaml` directly and change `provider: custom` to a named provider under `custom_providers:` that has a real `base_url`.

**Diagnostic:** check gateway error logs for API endpoint patterns:
```bash
tail -40 ~/.hermes/logs/gateway.error.log | grep -E '404|provider=custom|minimax.io'
```

**Multica ACP variant:** When Hermes runs as a Multica runtime, the Multica daemon starts Hermes with `provider=custom`. The same fallback-to-MiniMax issue applies. The fix is the same — add a `custom` entry to `custom_providers:` in `config.yaml` pointing to a working endpoint. See `multica-agent-config` skill for the Multica-specific task retriggering workflow.

**Scenario C: `dee-seek` with empty `base_url` → intermittent 401 (⚠️ insidious)**
When the main model AND all auxiliary models use `provider: dee-seek` with `base_url: ''`, the empty base_url causes non-deterministic provider resolution. Sometimes the request resolves correctly to `api.deepseek.com/v1`, other times it follows a different code path and the API returns `HTTP 401: Authentication Fails, Your api key ... is invalid`. The error is intermittent — the same key works fine moments later — which makes it look like a rate-limit issue.

**Key diagnostic:** Gateway error logs show `Provider: custom` (not `Provider: dee-seek`) even though the main model is configured as `provider: dee-seek`. The `custom` provider path gets used instead, and while the endpoint is correct, the intermittent resolution failure causes the 401.

**Symptoms:**
- Messages arrive via Feishu/Telegram but user sees 401 errors some of the time
- Error: `Non-retryable error (HTTP 401) — trying fallback...` followed by `Authentication Fails, Your api key: ****d73a is invalid`
- Gateway log shows `🔌 Provider: custom  Model: deepseek-v4-pro  🌐 Endpoint: https://api.deepseek.com/v1`
- The issue is intermittent — sometimes works, sometimes fails

**Fix — set explicit `base_url` on ALL models:**
```bash
# 1. Main model
hermes config set model.base_url https://api.deepseek.com/v1

# 2. All auxiliary models
hermes config set auxiliary.vision.base_url https://api.deepseek.com/v1
hermes config set auxiliary.web_extract.base_url https://api.deepseek.com/v1
hermes config set auxiliary.compression.base_url https://api.deepseek.com/v1
hermes config set auxiliary.session_search.base_url https://api.deepseek.com/v1
hermes config set auxiliary.skills_hub.base_url https://api.deepseek.com/v1
hermes config set auxiliary.approval.base_url https://api.deepseek.com/v1
hermes config set auxiliary.mcp.base_url https://api.deepseek.com/v1
hermes config set auxiliary.title_generation.base_url https://api.deepseek.com/v1
hermes config set auxiliary.curator.base_url https://api.deepseek.com/v1

# 3. Increase retries for transient failures
hermes config set agent.api_max_retries 5

hermes gateway restart
```

---

## Where to Find Everything

For full CLI commands, config reference, providers, toolsets, and spawning patterns, load the companion reference:

```
skill_view(name='hermes-agent', file_path='references/hermes-cli-reference.md')
```

Key troubleshooting paths:
| Looking for... | Quick access |
|----------------|-------------|
| Config options | `hermes config edit` |
| Gateway logs | `~/.hermes/logs/gateway.log` |
| Session files | `~/.hermes/sessions/` |
| Source code | `~/.hermes/hermes-agent/` |
| Full docs | https://hermes-agent.nousresearch.com/docs/ |
