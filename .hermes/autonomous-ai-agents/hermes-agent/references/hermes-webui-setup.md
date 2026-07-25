# Hermes WebUI Setup (macOS)

[nesquena/hermes-webui](https://github.com/nesquena/hermes-webui) — 13K+ stars.
Lightweight dark-themed web UI for Hermes Agent. Python backend + vanilla JS frontend.
No build step, no Docker required (optional Docker support available).

Default port: `8787`.

## Quick Install (native Python, no Docker)

```bash
cd ~/hermes-workplace
git clone https://ghfast.top/https://github.com/nesquena/hermes-webui.git
cd hermes-webui
python3 bootstrap.py --no-browser   # auto-detects Hermes agent venv
```

`bootstrap.py` auto-discovers:
- Hermes agent dir: `$HERMES_HOME/hermes-agent`
- Python: agent venv first, then `.venv`, then system `python3`
- State dir: `$HERMES_HOME/webui`
- Workspace: `~/workspace`

No dependency install needed — reuses the agent's venv which already has `openai`, `httpx`, etc.

## Environment Variables

| Variable | Default | Note |
|---|---|---|
| `HERMES_WEBUI_AGENT_DIR` | auto-discovered | Agent checkout path |
| `HERMES_WEBUI_PORT` | 8787 | Web server port |
| `HERMES_WEBUI_HOST` | 127.0.0.1 | Bind address |
| `HERMES_WEBUI_STATE_DIR` | `~/.hermes/webui` | Sessions, settings |
| `HERMES_WEBUI_PASSWORD` | unset | Enable auth (recommended for non-localhost) |

## launchd Auto-Start

The WebUI runs `server.py` directly — no Docker, no `bootstrap.py` wrapper needed for launchd.

```xml
<!-- ~/Library/LaunchAgents/com.hermes.webui.plist -->
<key>ProgramArguments</key>
<array>
    <string>/Users/$USER/.hermes/hermes-agent/venv/bin/python</string>
    <string>/Users/$USER/hermes-workplace/hermes-webui/server.py</string>
</array>
<key>WorkingDirectory</key>
<string>/Users/$USER/hermes-workplace/hermes-webui</string>
<key>EnvironmentVariables</key>
<dict>
    <key>HERMES_HOME</key>
    <string>/Users/$USER/.hermes</string>
    <key>HERMES_WEBUI_PORT</key>
    <string>8787</string>
    <key>HERMES_WEBUI_HOST</key>
    <string>127.0.0.1</string>
    <key>HERMES_WEBUI_AGENT_DIR</key>
    <string>/Users/$USER/.hermes/hermes-agent</string>
</dict>
```

Full template: use the general launchd pattern — `RunAtLoad=true`, `KeepAlive` with `SuccessfulExit=false`, `ProcessType=Background`, `StandardOutPath`/`StandardErrorPath` to log files. Include full `PATH` with `/usr/local/bin`, `/opt/homebrew/bin`, and the agent venv bin.

## ctl.sh (alternative lifecycle)

The repo ships `ctl.sh` for daemon lifecycle management without launchd:

```bash
./ctl.sh start              # background daemon
./ctl.sh status             # PID, uptime, bound host:port, /health
./ctl.sh logs --lines 100
./ctl.sh stop
```

`ctl.sh` uses PID file at `~/.hermes/webui.pid` — not compatible with launchd-managed processes.

## Pitfalls

- **Server is tied to Python process** — no Docker isolation. If Python or venv breaks, WebUI is down.
- **Port conflict**: check with `lsof -i :8787` before starting.
- **Version coupling**: WebUI imports agent Python modules directly (`api/config.py`, `api/providers.py`). Upgrade both together.
- **No password by default**: any local process can read sessions via `localhost:8787`. Set `HERMES_WEBUI_PASSWORD` if exposing outside `127.0.0.1`.
- **`bootstrap.py` vs `server.py`**: bootstrap is for first-run setup + start. For launchd, run `server.py` directly (bootstrap would restart unnecessarily).

## Comparison: Dashboard vs WebUI

| | Hermes Dashboard (built-in) | Hermes WebUI (nesquena) |
|---|---|---|
| Port | 8123 (configurable) | 8787 |
| Install | `hermes dashboard` | Separate repo clone |
| Features | Status, logs, config | Full chat UI, sessions, workspace browser, voice, profiles |
| Docker | No | Optional (3 compose variants) |
| Launch mode | `hermes dashboard --no-open --host 0.0.0.0 --insecure` | `python server.py` |
