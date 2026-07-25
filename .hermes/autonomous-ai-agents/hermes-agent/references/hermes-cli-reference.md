# Hermes CLI Reference

> Loaded on demand. Full docs: https://hermes-agent.nousresearch.com/docs/

## Quick Start

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash
hermes                          # Interactive chat
hermes chat -q "query"          # Single query
hermes setup                    # Setup wizard
hermes model                    # Change model/provider
hermes doctor                   # Check health
```

## CLI Reference

### Global Flags
```
hermes [flags] [command]
  --version, -V             Show version
  --resume, -r SESSION      Resume session by ID or title
  --continue, -c [NAME]     Resume by name, or most recent
  --worktree, -w            Isolated git worktree mode
  --skills, -s SKILL        Preload skills
  --profile, -p NAME        Use a named profile
  --yolo                    Skip dangerous command approval
  --pass-session-id         Include session ID in system prompt
```

### Chat
```
hermes chat [flags]
  -q, --query TEXT          Single query, non-interactive
  -m, --model MODEL         Model
  -t, --toolsets LIST       Comma-separated toolsets
  --provider PROVIDER       Force provider
  -v, --verbose             Verbose output
  -Q, --quiet               Suppress banner/spinner
  --checkpoints             Enable /rollback
  --source TAG              Session source tag
```

### Configuration
```
hermes setup [section]      Interactive wizard
hermes model                Interactive model picker
hermes config               View current config
hermes config edit          Open config.yaml in $EDITOR
hermes config set KEY VAL   Set a config value
hermes config path          Print config.yaml path
hermes config check         Check for missing/outdated config
hermes config migrate       Update config with new options
hermes login [--provider P] OAuth login
hermes logout               Clear stored auth
hermes doctor [--fix]       Check dependencies
hermes status [--all]       Show component status
```

### Tools & Skills
```
hermes tools                Interactive enable/disable (curses UI)
hermes tools list           Show all tools and status
hermes tools enable NAME    Enable a toolset
hermes tools disable NAME   Disable a toolset

hermes skills list          List installed skills
hermes skills search QUERY  Search the skills hub
hermes skills install ID    Install a skill
hermes skills inspect ID    Preview without installing
hermes skills config        Enable/disable per platform
hermes skills check         Check for updates
hermes skills update        Update outdated skills
hermes skills uninstall N   Remove a hub skill
hermes skills browse        Browse all available skills
```

### MCP Servers
```bash
hermes mcp serve            Run Hermes as an MCP server
hermes mcp add NAME         Add an MCP server
hermes mcp remove NAME      Remove an MCP server
hermes mcp list             List configured servers
hermes mcp test NAME        Test connection
```

### Gateway (Messaging Platforms)
```
hermes gateway run          Start gateway foreground
hermes gateway install      Install as background service
hermes gateway start/stop   Control the service
hermes gateway restart      Restart
hermes gateway status       Check status
hermes gateway setup        Configure platforms
```

### Sessions
```
hermes sessions list        List recent sessions
hermes sessions browse      Interactive picker
hermes sessions export OUT  Export to JSONL
hermes sessions rename ID T Rename
hermes sessions delete ID   Delete
hermes sessions prune       Clean up old sessions
hermes sessions stats       Session store statistics
```

### Cron Jobs
```
hermes cron list            List jobs
hermes cron create SCHED    Create job
hermes cron edit ID         Edit job
hermes cron pause/resume ID Control state
hermes cron run ID          Trigger on next tick
hermes cron remove ID       Delete
hermes cron status          Scheduler status
```

### Webhooks
```
hermes webhook subscribe N  Create route
hermes webhook list         List subscriptions
hermes webhook remove NAME  Remove
hermes webhook test NAME    Send test POST
```

### Profiles
```
hermes profile list         List all profiles
hermes profile create NAME  Create
hermes profile use NAME     Set sticky default
hermes profile delete NAME  Delete
hermes profile show NAME    Show details
hermes profile rename A B   Rename
hermes profile export NAME  Export to tar.gz
hermes profile import FILE  Import from archive
```

### Credential Pools
```
hermes auth add             Interactive wizard
hermes auth list [PROVIDER] List pooled credentials
hermes auth remove P INDEX  Remove
hermes auth reset PROVIDER  Clear exhaustion status
```

### Other
```
hermes insights [--days N]  Usage analytics
hermes update               Update to latest
hermes pairing list/approve/revoke  DM authorization
hermes plugins list/install/remove  Plugin management
hermes memory setup/status/off  Memory provider config
hermes completion bash|zsh  Shell completions
hermes acp                  ACP server (IDE integration)
hermes uninstall            Uninstall Hermes
```

## Slash Commands (In-Session)

### Session Control
```
/new (/reset)        Fresh session
/clear               Clear screen + new session
/retry               Resend last message
/undo                Remove last exchange
/title [name]        Name the session
/compress            Manually compress context
/stop                Kill background processes
/rollback [N]        Restore filesystem checkpoint
/background <prompt> Run prompt in background
/queue <prompt>      Queue for next turn
/resume [name]       Resume a named session
```

### Configuration
```
/config              Show config
/model [name]        Show or change model
/personality [name]  Set personality
/reasoning [level]   Set reasoning
/verbose             Cycle: off → new → all → verbose
/voice [on|off|tts]  Voice mode
/yolo                Toggle approval bypass
/skin [name]         Change theme
```

### Tools & Skills
```
/tools               Manage tools
/toolsets            List toolsets
/skills              Search/install skills
/skill <name>        Load a skill
/cron                Manage cron jobs
/reload-mcp          Reload MCP servers
/plugins             List plugins
```

### Utility
```
/branch (/fork)      Branch current session
/fast                Toggle priority processing
/browser             Open CDP browser
/history             Show conversation history
/save                Save conversation to file
/paste               Attach clipboard image
/image               Attach local image file
```

### Info
```
/help                Show commands
/usage               Token usage
/insights [days]     Usage analytics
/status              Session info
/profile             Active profile info
```

### Exit
```
/quit (/exit, /q)    Exit CLI
```

## Key Paths

```
~/.hermes/config.yaml       Main configuration
~/.hermes/.env              API keys and secrets
$HERMES_HOME/skills/        Installed skills
~/.hermes/sessions/         Session transcripts
~/.hermes/logs/             Gateway and error logs
~/.hermes/auth.json         OAuth tokens and credential pools
```

## Config Sections

| Section | Key options |
|---------|-------------|
| `model` | `default`, `provider`, `base_url`, `api_key`, `context_length` |
| `agent` | `max_turns` (90), `tool_use_enforcement` |
| `terminal` | `backend` (local/docker/ssh/modal), `cwd`, `timeout` (180) |
| `compression` | `enabled`, `threshold` (0.50), `target_ratio` (0.20) |
| `display` | `skin`, `tool_progress`, `show_reasoning`, `show_cost` |
| `stt` | `enabled`, `provider` (local/groq/openai/mistral) |
| `tts` | `provider` (edge/elevenlabs/openai/minimax/mistral/neutts) |
| `memory` | `memory_enabled`, `user_profile_enabled`, `provider` |
| `security` | `tirith_enabled`, `website_blocklist` |
| `delegation` | `model`, `provider`, `base_url`, `api_key`, `max_iterations` (50) |
| `checkpoints` | `enabled`, `max_snapshots` (50) |

## Providers

| Provider | Auth | Key env var |
|----------|------|-------------|
| OpenRouter | API key | `OPENROUTER_API_KEY` |
| Anthropic | API key | `ANTHROPIC_API_KEY` |
| Nous Portal | OAuth | `hermes auth` |
| OpenAI Codex | OAuth | `hermes auth` |
| GitHub Copilot | Token | `COPILOT_GITHUB_TOKEN` |
| Google Gemini | API key | `GOOGLE_API_KEY` or `GEMINI_API_KEY` |
| DeepSeek | API key | `DEEPSEEK_API_KEY` |
| xAI / Grok | API key | `XAI_API_KEY` |
| Hugging Face | Token | `HF_TOKEN` |
| Z.AI / GLM | API key | `GLM_API_KEY` |
| MiniMax | API key | `MINIMAX_API_KEY` |
| Kimi / Moonshot | API key | `KIMI_API_KEY` |
| Alibaba / DashScope | API key | `DASHSCOPE_API_KEY` |
| Custom endpoint | Config | `model.base_url` + `model.api_key` |

## Toolsets

| Toolset | What it provides |
|---------|-----------------|
| `web` | Web search and content extraction |
| `browser` | Browser automation |
| `terminal` | Shell commands and process management |
| `file` | File read/write/search/patch |
| `code_execution` | Sandboxed Python execution |
| `vision` | Image analysis |
| `image_gen` | AI image generation |
| `tts` | Text-to-speech |
| `skills` | Skill browsing and management |
| `memory` | Persistent cross-session memory |
| `session_search` | Search past conversations |
| `delegation` | Subagent task delegation |
| `cronjob` | Scheduled task management |
| `clarify` | Ask user clarifying questions |
| `messaging` | Cross-platform message sending |
| `search` | Web search only |
| `todo` | In-session task planning |

## Where to Find Things

| Looking for... | Location |
|----------------|----------|
| Config options | `hermes config edit` |
| Available tools | `hermes tools list` |
| Slash commands | `/help` in session |
| Skills catalog | `hermes skills browse` |
| Provider setup | `hermes model` |
| Platform setup | `hermes gateway setup` |
| MCP servers | `hermes mcp list` |
| Profiles | `hermes profile list` |
| Cron jobs | `hermes cron list` |
| Memory | `hermes memory status` |
| Env variables | `hermes config env-path` |
| CLI commands | `hermes --help` |
| Gateway logs | `~/.hermes/logs/gateway.log` |
| Session files | `~/.hermes/sessions/` |

## Spawning Additional Hermes Instances

### One-Shot Mode
```
terminal(command="hermes chat -q 'Research GRPO papers'", timeout=300)
terminal(command="hermes chat -q 'Set up CI/CD'", background=true)
```

### Interactive PTY Mode (via tmux)
```
terminal(command="tmux new-session -d -s agent1 -x 120 -y 40 'hermes'")
terminal(command="sleep 8 && tmux send-keys -t agent1 'Build a FastAPI auth service' Enter")
terminal(command="sleep 20 && tmux capture-pane -t agent1 -p")
```

### Multi-Agent Coordination
```
# Agent A: backend
terminal(command="tmux new-session -d -s backend -x 120 -y 40 'hermes -w'")
# Agent B: frontend
terminal(command="tmux new-session -d -s frontend -x 120 -y 40 'hermes -w'")
```

### Session Resume
```
terminal(command="tmux new-session -d -s resumed 'hermes --continue'")
terminal(command="tmux new-session -d -s resumed 'hermes --resume 20260225_143052_a1b2c3'")
```
