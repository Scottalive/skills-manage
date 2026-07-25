# Feishu Gateway Troubleshooting

When the user reports "飞书没响应" (Feishu not responding), follow this diagnostic flow.

## 1. Which gateway is running?

There are TWO gateway systems, each with its own Feishu app:

| Gateway | Type | Feishu App ID | Bot Name | Launchd | Port |
|---------|------|---------------|----------|---------|------|
| Hermes (Python) | `~/.hermes/` | `cli_a9731f1fd6a3dbb3` | hermes-cli | `ai.hermes.gateway` | config.yaml (no --port flag) |
| OpenClaw (Node.js) | `~/.openclaw/` | `cli_a973662e04789bd6` | openclaw | `ai.openclaw.gateway` | 18789 |

Both can run simultaneously — they use DIFFERENT Feishu apps with different App IDs, so no WebSocket conflict. The user has BOTH bots in their contacts.

**Critical first question**: which bot is the user messaging? "hermes-cli" or "openclaw"? If they say "Hermes" they mean the Python one.

Check which is running:
```bash
ps aux | grep -E '(gateway|openclaw)' | grep -v grep
launchctl list | grep -E '(gateway|openclaw)'
```

## 2. Log file locations

**OpenClaw** (Node.js, current):
- `~/.openclaw/logs/gateway.log` — stdout (human-readable)
- `~/.openclaw/logs/gateway.err.log` — stderr
- `/tmp/openclaw/openclaw-YYYY-MM-DD.log` — JSON structured log

**Hermes** (Python):
- `~/.hermes/logs/gateway.log`
- `~/.hermes/logs/gateway.error.log`

Do NOT confuse the two. Log paths are completely different.

## 3. Check WebSocket connection

OpenClaw uses Feishu WebSocket long connection (not webhook). After restart, the log should show:
```
[feishu] feishu[default]: starting WebSocket connection...
[feishu] feishu[default]: WebSocket client started
[ws] ws client ready
```

Verify TCP connection:
```bash
# Find PID
PID=$(pgrep -f "openclaw.*gateway")
# Check outbound Feishu connection (typically to 112.90.43.x)
sudo lsof -p $PID -i TCP | grep -v LISTEN | grep https
```

Should show an ESTABLISHED connection to a Feishu IP (e.g., `112.90.43.132:https`).

## 4. Message reception check

Tail the log and ask user to send a test message:
```bash
tail -f ~/.openclaw/logs/gateway.log
```

Expected: `[feishu] received message from <user_id> in <chat_id>`

If nothing appears:
- User is messaging the WRONG bot → tell them to search "openclaw"
- WebSocket silently disconnected → restart gateway

## 5. Gateway restart

### OpenClaw (launchd)
```bash
launchctl stop ai.openclaw.gateway
sleep 2
launchctl start ai.openclaw.gateway
# Verify
sleep 5
tail -20 ~/.openclaw/logs/gateway.log | grep "ws client ready"
```
Launchd will auto-restart on crash (KeepAlive=true).

### Hermes (Python, manual — launchd plist has KeepAlive:false)
The plist at `~/Library/LaunchAgents/ai.hermes.gateway.plist` runs a caffeinate wrapper script. It's configured with `SuccessfulExit: false` for KeepAlive — only restarts on crash, not clean exit.

```bash
# Manual start (foreground, for debugging):
cd ~/.hermes/hermes-agent && \
  PYTHONPATH=~/.hermes/hermes-agent \
  venv/bin/python -m hermes_cli.main gateway run --replace

# Manual start (background):
cd ~/.hermes/hermes-agent && \
  nohup venv/bin/python -m hermes_cli.main gateway run --replace \
  > ~/.hermes/logs/gateway.log 2>&1 &

# launchd (auto-start at boot):
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.gateway.plist
```

**⚠️ `hermes gateway run` does NOT accept `--port`**. Port is set in `config.yaml`. Use `python -m hermes_cli.main gateway run --replace` from the hermes-agent directory.

Verify Hermes is up:
```bash
tail -5 ~/.hermes/logs/gateway.log
# Should show: ✓ feishu connected
```

## 6. Feishu API testing (through proxy)

The system uses Clash proxy (`127.0.0.1:7897`). All API calls must go through it:

```bash
# Get tenant access token
TOKEN=$(curl -s -x http://127.0.0.1:7897 \
  https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal \
  -H 'Content-Type: application/json' \
  -d '{"app_id":"cli_a973662e04789bd6","app_secret":"<secret>"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['tenant_access_token'])")

# Get bot info
curl -s -x http://127.0.0.1:7897 \
  "https://open.feishu.cn/open-apis/bot/v3/info" \
  -H "Authorization: Bearer $TOKEN"

# Send message to a chat
curl -s -x http://127.0.0.1:7897 \
  "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"receive_id":"<chat_id>","msg_type":"text","content":"{\"text\":\"test\"}"}'
```

## 7. Common failure modes

| Symptom | Root Cause | Fix |
|---------|-----------|-----|
| User says "Hermes没响应", you fixed OpenClaw | User means the Python Hermes gateway | **Confirm which bot first**: ask "hermes-cli or openclaw?" |
| No messages in log, WebSocket connected | User messaging wrong bot (different Feishu app) | Cross-check which bot name user searched for vs running gateways |
| Log stopped at `[ws] reconnect` | WebSocket silent disconnect, reconnection failed | Restart gateway |
| Log shows messages but no response | Agent dispatch issue | Check agent model config, API key validity |
| `permission scope error` in log | App missing contact permissions | Ignored by OpenClaw (non-fatal) |
| Gateway not running, launchd shows status 0 | Process died, launchd keeping label | `launchctl stop/start` cycle |
| "hermes gateway run" says "unrecognized arguments: --port" | Hermes doesn't accept --port flag | Use `python -m hermes_cli.main gateway run --replace` instead |
| `python -m hermes gateway run` fails with "No module named hermes" | Wrong PYTHONPATH or working directory | cd to hermes-agent dir, set PYTHONPATH, use `hermes_cli.main` |
| AI configured API key then gateway died | Previous agent modified config + restarted, gateway didn't come back up | Restart gateway; check which config received the key (Hermes vs OpenClaw) |

## 8. OpenClaw Config

Config lives at `~/.openclaw/openclaw.json`:
- Feishu channel config: `channels.feishu.accounts.default`
- Model config: `agents.defaults.model`
- Auth profiles: `auth.profiles`

Model is `dee-seek/deepseek-v4-pro` (same as CLI agent).
