---
name: self-host-service-deploy
description: Deploy self-hosted services on macOS — CLI install, Docker setup, port conflicts, headless OAuth, launchd auto-start. Also covers Python/uv container build patterns, air-gapped K8s deployment, macOS endpoint diagnostics, and Docker registry mirror troubleshooting.
version: 2.0.0
---

# Self-Hosted Service Deployment

Deploy a self-hosted service on macOS with Docker backend and launchd auto-start. Covers the full lifecycle: CLI install, server setup, auth, daemon management, and persistence across reboots.

## Trigger conditions

- User asks to install/deploy a self-hosted service locally
- User wants a service to auto-start on boot like another existing daemon
- User asks to "run X as a background service that starts on login"

## Prerequisites check

Before starting, verify:
```bash
which brew && brew --version      # For CLI install (may use direct download if slow)
which docker && docker --version  # For containerized backend
docker info --format '{{.ServerVersion}} running={{.ContainersRunning}}'
uname -m                          # ARM64 vs AMD64
```

## Workflow

### Phase 1: Install CLI

1. **Try Homebrew first** (fastest if images are cached):
   ```bash
   HOMEBREW_NO_AUTO_UPDATE=1 brew install <tap/formula>
   ```

2. **Fallback: direct binary download** (when GHCR is slow — common in China):
   - Query GitHub API for latest release assets
   - Match OS/arch (darwin-arm64 vs darwin-amd64)
   - Download with `-C -` resume support: `curl -C - -fSL -o /tmp/binary.tar.gz "<url>"`
   - Extract and install: `tar xzf`, copy to `/usr/local/bin/`, `chmod 755`

### Phase 2: Server Setup (Docker)

1. **Clone repo** (use `ghfast.top` mirror if GitHub direct is slow):
   ```bash
   git clone https://ghfast.top/https://github.com/<org>/<repo>.git
   ```

2. **Resolve port conflicts** BEFORE starting:
   ```bash
   lsof -i :<port> -P -n | grep LISTEN
   ```
   If occupied, change the port in `.env` or compose file before `up`.

3. **Start services**:
   ```bash
   cd <repo> && docker compose -f docker-compose.selfhost.yml up -d
   ```
   Verify: `curl -sf http://localhost:<port>/health`

4. **Ensure restart policy**: `grep 'restart:' docker-compose.selfhost.yml` should show `unless-stopped` on all services.

### Phase 3: Authentication (headless / remote)

When the user is remote (e.g., via Feishu), the OAuth browser flow must be automated:

1. **Start setup in background with PTY** (captures interactive prompts):
   ```bash
   # Use background=true + pty=true so we can submit interactively
   <cli> setup self-host --port <port>
   ```

2. **Handle interactive prompts** via `process submit`:
   ```
   Read output → if "[y/N]" appears → submit "y"
   ```

3. **Extract callback URL** from process output:
   ```
   http://localhost:<frontend_port>/login?cli_callback=...
   ```

4. **Automate browser login** with `browser_navigate` + `browser_type` + `browser_click`:
   - Navigate to the callback URL
   - Enter email, submit
   - Enter verification code, submit
   - Click "授权" (authorize) if session is already active
   - Create workspace if prompted

5. **If verification code is needed** without email configured:
   - Set `APP_ENV=development` and `MULTICA_DEV_VERIFICATION_CODE=888888` in `.env`
   - Recreate backend container: `docker compose up -d --force-recreate backend`
   - Use `888888` as the verification code

6. **Wait for process to complete** — it should show "Setup complete!"

### Phase 4: launchd Auto-Start

1. **Stop the setup-started daemon** (we want launchd to own it):
   ```bash
   <cli> daemon stop
   ```

2. **Create plist** at `~/Library/LaunchAgents/<label>.plist`:

   Key fields:
   - `ProgramArguments`: `<binary_path> daemon start --foreground` (launchd needs foreground)
   - `RunAtLoad`: `true`
   - `KeepAlive`: dict with `SuccessfulExit` → `false` (restart if it exits cleanly)
   - `WorkingDirectory`: project root
   - `EnvironmentVariables`: `PATH` including `/usr/local/bin`, `/opt/homebrew/bin`, and `HOME`
   - `StandardOutPath` / `StandardErrorPath`: log files
   - `ProcessType`: `Background`

3. **Load and verify**:
   ```bash
   launchctl load ~/Library/LaunchAgents/<label>.plist
   sleep 2
   pgrep -l <binary_name>
   launchctl list | grep <label>
   ```

4. **Note on status commands**: Some CLIs track daemon via PID files; `launchd`-managed processes may show "stopped" in their status command even when running. Trust `pgrep` and the daemon log file.

### Phase 5: Docker Auto-Start

Docker Desktop must auto-start for containers to come up on boot:
- Docker Desktop → Settings → General → "Start Docker Desktop when you sign in"
- Containers with `restart: unless-stopped` will auto-recover once Docker starts

### Phase 6: Troubleshooting After Reboot

When a Docker-dependent service isn't working after boot:

1. **Check launchd state** (more informative than `launchctl list`):
   ```bash
   launchctl print gui/$(id -u)/<label>
   ```
   Key fields: `state` (running vs spawn scheduled), `runs` count, `last exit code`.
   - High `runs` + `last exit code = 1` + `state = spawn scheduled` = restart loop — the daemon starts but fails immediately and launchd's KeepAlive keeps retrying.

2. **Check error logs** for the root cause:
   ```bash
   tail -20 ~/.hermes/logs/<service>.err
   ```
   - `connection refused` to `localhost:<port>` → Docker containers aren't running.
   - `no such file or directory` → binary path wrong or not installed.

3. **Verify Docker is running**:
   ```bash
   docker info >/dev/null 2>&1 && echo "Docker OK" || echo "Docker DOWN"
   ```
   If Docker Desktop isn't running, all Docker-dependent services will fail. The service's launchd plist is correct — the fix is to start Docker Desktop and set it to auto-start.

4. **Verify containers** are up:
   ```bash
   docker ps --filter name=<service> --format '{{.Names}} {{.Status}}'
   ```

5. **Recovery**: Start Docker Desktop → containers with `restart: unless-stopped` auto-recover → daemon's KeepAlive retry picks up on next cycle. No need to reload the plist.

**Dependency chain awareness**: A launchd daemon that connects to a Docker backend (e.g., Multica daemon → localhost:9080) will appear to start fine under launchd but immediately fail if Docker isn't up. The symptom is a silent restart loop — the plist is correct, but the dependency isn't met.

## Pitfalls

- **GHCR is slow in China**: Homebrew taps pulling from `ghcr.io` often timeout. Use direct binary download from GitHub Releases instead, with `-C -` resume.
- **Port conflicts are common**: `lsof` BEFORE starting, change `.env` port before first `up`. Don't try to fix after containers are created.
- **Auth callback timeout**: The CLI's local callback server only stays up for ~30s. Use background PTY to keep it alive while browser automation runs.
- **launchd plist misconfig**: Using `daemon start` without `--foreground` will cause launchd to lose track of the process. Always `--foreground` in launchd.
- **Never use `sudo launchctl load` for LaunchAgents**: LaunchAgents in `~/Library/LaunchAgents/` belong to the user domain (gui/UID). Running `sudo launchctl load` targets the system domain instead and fails with `Load failed: 5: Input/output error`. Always load as the current user: `launchctl load ~/Library/LaunchAgents/<label>.plist`. If you get \"already loaded\" errors, use `launchctl bootstrap gui/$(id -u)` or `launchctl enable gui/$(id -u)/<label>` instead.
- **PATH in launchd**: The daemon needs to find CLI tools. Include `/usr/local/bin`, `/opt/homebrew/bin`, and `HOME` in `EnvironmentVariables`.
- **Docker Desktop not in login items**: On macOS, Docker Desktop manages its own startup. Confirm via its Preferences GUI, not via `defaults read`. When Docker isn't auto-starting, Docker-dependent services enter a silent restart loop (high runs count, exit code 1, "connection refused" in logs) — the plist is fine, the fix is enabling Docker's auto-start, not modifying the plist.
- **LaunchAgents don't auto-load if created AFTER last boot**: If a plist file is created manually (not during system startup), it won't be loaded until next boot even with `RunAtLoad=true`. Use `launchctl load` to start it immediately. Verify with `launchctl print gui/$(id -u)/<label> | grep state`. Services that are currently running may still not auto-start next boot if they were loaded manually — check that the plist exists AND was loaded via `launchctl list`.
- **Python code patches need pycache cleared**: launchd-managed Python processes (uvicorn, streamlit) may use stale `.pyc` bytecode. After patching any imported module, clear all pycache before reloading: `find ~/.hermes -name "__pycache__" -type d -maxdepth 3 -exec rm -rf {} +`. Then `launchctl unload` + `sleep 2` + `launchctl load` to pick up changes. Failing to clear pycache causes "NameError: name '<class>' is not defined" for imports that were just added to the source file.

- **Docker Desktop China mirror debugging** (⚠️ 2026 update — all free public mirrors unreliable): When Docker image pulls fail in China, the root cause is typically broken registry mirrors in `~/.docker/daemon.json`. Current state: `docker.m.daocloud.io` (502/TLS timeout), `hub-mirror.c.163.com` (timeout), `dockerproxy.com` (timeout), `mirror.ccs.tencentyun.com` (timeout). `docker.1ms.run` and `registry.cn-hangzhou.aliyuncs.com` require authentication (401). 

  **Critical finding:** Docker Desktop on Apple Silicon may fail to start (engine hangs/crashes) when `daemon.json` has **no** `registry-mirrors` key. You MUST keep at least one mirror entry, even if broken, to prevent Docker Engine from crashing on startup. The broken mirror will timeout on pulls, but Docker itself stays running.

  **Quick mirror health check:**
  ```bash
  for url in "https://docker.1ms.run" "https://dockerproxy.com" \
    "https://mirror.ccs.tencentyun.com" "https://registry.cn-hangzhou.aliyuncs.com" \
    "https://hub-mirror.c.163.com" "https://docker.m.daocloud.io"; do
    code=$(curl -sLo /dev/null -w "%{http_code}" --connect-timeout 5 --max-time 10 "$url/v2/" 2>/dev/null)
    echo "[$code] $url"
  done
  ```

  **Restart procedure for daemon.json changes:**
  ```bash
  osascript -e 'quit app "Docker"'  # quit Docker Desktop
  sleep 5
  open /Applications/Docker.app      # restart
  # Wait for engine to be ready:
  for i in $(seq 1 20); do docker ps > /dev/null 2>&1 && echo "ready" && break; sleep 4; done
  ```

  **K8s with broken mirrors:** When Docker mirrors are unreliable, skip `kind` (requires Docker image pull) and use `k3s` direct install via ghfast.top mirror (no Docker needed): `curl -fsSL -o /tmp/k3s https://ghfast.top/https://github.com/k3s-io/k3s/releases/download/v1.32.2%2Bk3s1/k3s-arm64 && sudo install /tmp/k3s /usr/local/bin/k3s`. Docker Desktop's built-in Kubernetes (Settings → Kubernetes → Enable) is another option that avoids image pulls entirely.
- **postMessage bridge to hidden Streamlit textarea**: The Streamlit iframe approach (see `local-rag-knowledge-base` skill) uses `Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set` to bypass React's virtual DOM. This is fragile — if it becomes unreliable, the fallback is to use `st.session_state` polling: have the iframe write to a hidden textarea that Streamlit reads on next re-render. Test after each Streamlit version upgrade.
- **LAN exposure breaks 127.0.0.1 security**: Self-hosted compose files typically bind to 127.0.0.1 for security (Docker bypasses host firewalls). Changing to 0.0.0.0 exposes raw ports to the entire LAN. Only do this on trusted networks, and always set CORS_ALLOWED_ORIGINS to the specific LAN IP(s) — never use `*`.
- **WSL has its own network namespace**: `localhost` in WSL points to the Windows host, not the Mac. Always use the Mac's LAN IP. Verify connectivity with `curl --connect-timeout 5` before running setup commands — `multica setup self-host` has its own reachability check that will fail silently if the network path is broken.
- **`--server-url` is NOT the frontend port**: `multica setup self-host` takes two URLs: `--server-url` for the backend API (e.g. `:9080`) and `--app-url` for the web UI (`:3000`). Pointing `--server-url` at the frontend port will fail with "Server not reachable" even though `curl` to that port returns 200 — the daemon needs the backend's Go API, not the Next.js frontend.
- **WSL browserless auth requires `--token`**: When the remote machine has no browser (WSL, SSH, Docker), the interactive OAuth flow fails because the callback URL uses the machine's internal IP. Use `multica setup self-host --token mul_...` to bypass the browser flow entirely. Create the token on the Mac via Web UI → 设置 → API Token.\n- **WSL detects wrong npm global prefix**: npm packages installed on Windows (`/mnt/c/Users/.../AppData/Roaming/npm/`) are visible in WSL but contain Windows-native binaries that won't run. After `npm install -g` in WSL, the binary lands in `~/.hermes/node/bin/` (or wherever `npm root -g` points), but the Windows version in `/mnt/c/...` shadows it in PATH. Fix: `export PATH=\"$HOME/.hermes/node/bin:$PATH\"` before starting the daemon, and persist in `~/.bashrc`. Verify with `which <binary> && <binary> --version` — if it still points to `/mnt/c/...`, the PATH order is wrong.\n- **Device name for daemon**: Use `--device-name` flag on `daemon start` to give the machine a readable name in the Multica web UI. Without it, WSL machines default to \"localhost\". Example: `multica daemon start --device-name \"Windows-WSL\"`.

## Container Build Patterns (Python/uv)

When deploying Python services using uv (common for AI/ML projects), use these patterns for Docker builds and air-gapped environments. See `references/docker-python-uv-build.md` for the full reference.

**Summary:**
- Single-layer Dockerfile: install uv + setuptools + wheel, copy all source, `uv sync --frozen --no-dev`
- Set `UV_NO_SYNC=1` in Dockerfile `ENV` to prevent re-sync in air-gapped pods
- Cross-build: `docker buildx build --platform linux/amd64 --load .` on Apple Silicon
- Always check `.dockerignore` against `COPY` commands (matches silently produce empty dirs)

## K8s Deployment Patterns

For deploying containerized services to K8s (especially air-gapped clusters), see `references/air-gapped-k8s-deploy.md` for the full recipe with common failure modes.

Key patterns: ConfigMap + Secret for env vars, `command: ["sleep", "infinity"]` for CLI tool containers, `imagePullPolicy: Never` for air-gapped, and `kubectl set env` vs immutable pods.

## macOS Service Diagnostics

### Colima (Docker runtime on Chinese networks)
See `references/colima-cn-pitfalls.md` — covers the `"waiting 5 secs for VM"` hang loop, workarounds (Docker Desktop, manual VM image download, build on target), and cleanup.

### Sangfor/深信服 macOS Endpoint Diagnostics
See `references/sangfor-diagnostics.md` — covers saio_agent/eaio_service process tree, `saioDiagnosisTool` JSON report interpretation, macOS login item status checks (`sfltool dumpbtm`), common failure modes (Rosetta, launchd plist, disabled login items).

## References

- `references/multica-install.md` — Multica-specific install details, port config, docker layout
- `references/ngrok-reverse-proxy.md` — Ngrok reverse proxy pattern: merge frontend+backend onto one port for single-domain free-tier ngrok
- `references/docker-python-uv-build.md` — Python/uv Docker build patterns: standard Dockerfile template, architecture cross-build, air-gapped image export, common pitfalls
- `references/air-gapped-k8s-deploy.md` — Full air-gapped K8s deployment recipe: tar export/load, ConfigMap/Secret/Deployment YAML, common K8s failure modes
- `references/colima-cn-pitfalls.md` — Colima Docker runtime on Chinese networks: failure modes and workarounds
- `references/sangfor-diagnostics.md` — 深信服 macOS endpoint diagnostics (saio_agent, aTrustDaemon troubleshooting)
