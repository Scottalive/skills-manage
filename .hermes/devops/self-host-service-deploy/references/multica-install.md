# Multica Self-Hosted Install (Session Notes)

## Instance Details

- **Version**: v0.3.15 (commit: 9c9afd4a, Go 1.26.1)
- **Install path**: `/usr/local/bin/multica`
- **Repo**: `~/hermes-workplace/multica/`
- **Config**: `~/.multica/config.json`
- **Daemon logs**: `~/.hermes/logs/multica-daemon.log` / `.err`
- **launchd plist**: `~/Library/LaunchAgents/ai.multica.daemon.plist`

## Server Layout

```
Backend:  localhost:9080 (Docker, Go/Chi + WS)
Frontend: localhost:3000 (Docker, Next.js 16)
Postgres: Docker internal (pgvector/pgvector:pg17)
```

### Why port 9080 instead of 8080

`llama-server` (local LLM) occupies 127.0.0.1:8080. Changed `PORT=9080` in `.env`. The `docker-compose.selfhost.yml` maps `${PORT}:8080` internally → host port is what changes.

### Docker images

| Image | Source |
|-------|--------|
| `pgvector/pgvector:pg17` | Docker Hub (uses mirror `docker.m.daocloud.io`) |
| `ghcr.io/multica-ai/multica-backend:latest` | GHCR |
| `ghcr.io/multica-ai/multica-web:latest` | GHCR |

GHCR is slow in China but the images aren't huge (~100MB combined). Pull once, cached locally.

### Auth config for dev

```env
APP_ENV=development
MULTICA_DEV_VERIFICATION_CODE=888888
```

Restart backend after changing: `docker compose -f docker-compose.selfhost.yml up -d --force-recreate backend`

## User / Workspace

- **Email**: luotaou@sina.com
- **Workspace**: Hermes小队 (6c547fea-8a96-4390-bb22-e93166641bc6)

### Account Isolation — CRITICAL

Multica runtimes are **per-user-account**, not per-machine. The daemon's auth token binds it to one user. If anyone logs into the Web UI with a **different email**, they will see zero runtimes — even though the daemon is running on the same machine with 4 runtimes detected.

**Symptoms of account mismatch:**
- Web UI → 运行时 page shows empty (no machines, no runtimes)
- Daemon health check (`curl localhost:19514/health`) confirms runtimes exist
- The logged-in email in the Web UI (top-right profile) does NOT match the daemon's account

**Fix**: Log into the Web UI with the same email the daemon was set up with. If a different account is needed, reconfigure the daemon with that account's token:
1. Web UI → 设置 → API Token → create token for the desired account
2. `multica login --token mul_...` to switch the daemon's auth
3. Restart daemon

## Detected Agents (auto-discovered on PATH)

Multica daemon scans `PATH` for known CLI tools on startup and registers each as a **runtime** (auto-detected, no config needed). However, detected runtimes are NOT automatically usable as agents — you must create an agent in the Web UI and bind it to a runtime.

| Runtime | CLI | Detected |
|---------|-----|----------|
| Claude | `claude` | Yes |
| Codex | `/Applications/Codex.app/Contents/Resources/codex` | Yes |
| Openclaw | `openclaw` | Yes |
| Hermes | `hermes` | Yes |

### Creating an Agent from a Runtime

**Important UX distinction**: The \"运行时\" (Runtimes) page shows detected CLI tools as rows in a table — these are NOT agents yet. The \"智能体\" (Agents) column shows `—` until you explicitly create an agent and bind it to a runtime. Users often land on the Runtimes page, see the rows, and ask \"why can't I use these agents?\" — it's because they haven't created agents yet.

1. **Web UI**: http://localhost:3000 → 登录 → 选择工作区 → **智能体** (not 运行时) → 新建智能体
2. Fill in name, description
3. **Runtime dropdown**: select the detected runtime (e.g. Hermes, Claude)
4. Set model, instructions, optional skills
5. Click 创建

After creation, the agent can be assigned issues and will execute tasks via the bound CLI on this machine.

### CLI Authentication (for `multica` terminal commands)

The CLI needs a token to talk to the self-hosted backend:
1. Web UI → 设置 → API Token → enter name → 创建
2. Copy the `mul_...` token
3. `multica login --token mul_...` — this stores auth in `~/.multica/config.json`
4. Verify: `multica workspace list`

## CLI Commands

```bash
multica daemon status          # Check daemon (may show "stopped" under launchd)
multica daemon start           # Start manually (launchd auto-starts)
multica daemon stop            # Stop
multica workspace list         # List workspaces
multica issue list             # List issues
multica issue create           # Create issue from CLI
pgrep -l multica               # Verify process is alive

## Exposing to LAN (cross-machine access)

By default, the docker-compose.selfhost.yml binds all ports to `127.0.0.1` — only the local Mac can reach them. To let another machine on the same LAN connect (e.g., a Windows laptop running a second daemon), modify three things:

### 1. Port bindings → 0.0.0.0

In `docker-compose.selfhost.yml`, change both port bindings:

```yaml
# backend (line ~43)
- "0.0.0.0:${BACKEND_PORT:-...}:8080"   # was 127.0.0.1

# frontend (line ~103)
- "0.0.0.0:${FRONTEND_PORT:-3000}:3000"  # was 127.0.0.1
```

> **Warning**: The compose file header explicitly warns against this — Docker bypasses host firewalls by default, so the raw ports become reachable by anyone on the LAN. Only do this on trusted networks.

### 2. CORS and origin settings in `.env`

The backend needs to accept requests from the LAN IP:

```env
CORS_ALLOWED_ORIGINS=http://192.168.31.19:3000
FRONTEND_ORIGIN=http://192.168.31.19:3000
MULTICA_APP_URL=http://192.168.31.19:3000
```

### 3. Restart containers

```bash
cd ~/hermes-workplace/multica
docker compose -f docker-compose.selfhost.yml up -d
```

Verify: `curl http://<mac-lan-ip>:9080/health` should return `{"status":"ok"}` and `curl -o /dev/null -w '%{http_code}' http://<mac-lan-ip>:3000` should return `200`.

### 4. Remote daemon connection

On the remote machine (e.g., Windows WSL):

```bash
multica setup self-host --server-url http://<mac-lan-ip>:9080 --app-url http://<mac-lan-ip>:3000
multica login --token mul_...   # token from Mac Web UI → 设置 → API Token
multica daemon start
```

**CRITICAL**: `--server-url` must point to the **backend API port (9080)**, NOT the frontend (3000). The daemon communicates with the backend Go API, not the Next.js frontend. Using `:3000` for `--server-url` will fail with "Server at … is not reachable" even though `curl http://<ip>:3000` returns 200. The `--app-url` correctly points to the frontend at `:3000`.

The remote daemon will auto-scan its own PATH, register its CLI tools as runtimes on the Mac Multica server, and they'll appear in the Web UI under 运行时.

#### Token-based auth (bypass interactive browser flow)

When the remote machine has no browser (WSL headless, SSH server, Docker container), the interactive OAuth callback flow fails because the callback URL uses the machine's internal IP which the Mac browser can't reach. Use `--token` instead:

```bash
# On Mac: Web UI → 设置 → API Token → create token → copy mul_xxx
# On remote machine:
multica setup self-host --server-url http://<mac-lan-ip>:9080 --app-url http://<mac-lan-ip>:3000 --token mul_xxx
```

This skips the browser-based OAuth entirely and authenticates directly with the PAT.

#### Cross-account runtime isolation (merging runtimes)

If the remote daemon authenticates as a **different user** (e.g., `luotaouc@sina.com` vs `luotaou@sina.com`), its runtimes will appear in a **separate workspace** and be invisible from the original account's workspace. To see all runtimes in one workspace:

1. All daemons must use the **same account's token**
2. Stop the remote daemon: `multica daemon stop`
3. Re-setup with the original account's token: `multica setup self-host --token <original-account-token>`
4. Start daemon: `multica daemon start`

### WSL networking caveat

WSL (Windows Subsystem for Linux) has its own network namespace. `localhost` inside WSL points to Windows, not the Mac. Even `192.168.x.x` may fail if Windows Firewall blocks WSL-to-LAN traffic. Before running `multica setup self-host`, verify connectivity:

```bash
# In WSL
curl -v --connect-timeout 5 http://192.168.31.19:3000
```

If that times out, test from Windows PowerShell first:

```powershell
Test-NetConnection 192.168.31.19 -Port 3000
```

If PowerShell works but WSL doesn't → Windows Firewall rule needed for WSL's virtual adapter. If both fail → Mac firewall or network isolation (check Mac firewall: `sudo /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate`).

## Reboot Diagnostics

After reboot, Docker Desktop must be running for Multica to work. The dependency chain:

```
Docker Desktop → containers (postgres, backend:9080, frontend:3000) → multica daemon
```

**Symptoms when Docker isn't auto-starting:**
- `launchctl print gui/<uid>/ai.multica.daemon` shows `runs = 15+`, `last exit code = 1`, `state = spawn scheduled`
- `~/.hermes/logs/multica-daemon.err` contains: `dial tcp 127.0.0.1:9080: connect: connection refused`
- Daemon starts → tries to connect to backend → fails → exits with code 1 → KeepAlive retries → loop

**Fix:** Start Docker Desktop. Containers with `restart: unless-stopped` auto-recover. Daemon picks up on next retry cycle. No need to modify or reload the plist — the plist is correct.

**Root cause fix:** Docker Desktop → Settings → General → "Start Docker Desktop when you sign in". This is a GUI-only setting, cannot be toggled via CLI.
```
