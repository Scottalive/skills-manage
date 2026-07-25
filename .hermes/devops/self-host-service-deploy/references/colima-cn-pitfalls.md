# Colima on Chinese Networks — Failure Modes & Workarounds

## First-start hang: "waiting 5 secs for VM" loop

### Symptoms

```log
time="2026-05-10T23:01:50+08:00" level=info msg="waiting 5 secs for VM" context=inotify
time="2026-05-10T23:01:55+08:00" level=info msg="waiting 5 secs for VM" context=inotify
# ... repeats indefinitely, no progress
```

### Root cause

Colima's `colima start` spawns a lima VM. On first run, lima downloads an Ubuntu cloud image from:
- `https://cloud-images.ubuntu.com/releases/...` (or GitHub releases mirror)

On Chinese networks (especially without a proxy), this download:
- Starts but stalls due to low bandwidth / packet loss
- Never completes within a reasonable time
- lima never reports the VM as "ready" → colima daemon loops forever

### Diagnosis

```bash
# Check if VM image download is in progress
ls -lh ~/.colima/_lima/_disks/colima/
# If empty or very small → download not started or stalled

# Check colima daemon log
cat ~/.colima/default/daemon/daemon.log | tail -30

# Check running processes
ps aux | grep -E "[l]imactl|[c]olima"
```

### Workaround 1: Docker Desktop (reliable but heavy)

```bash
brew install --cask docker
# Launch Docker Desktop.app, wait for engine to start
docker version  # verify
```

Pro: Works reliably on Chinese networks (uses its own VM download mechanism)
Con: ~1GB install, resource-heavy, commercial license restrictions

### Workaround 2: Manual VM image download

```bash
# Kill existing colima
colima stop 2>/dev/null
colima delete 2>/dev/null

# Download the Ubuntu cloud image manually (with proxy or faster connection)
# The exact URL depends on colima version; check:
colima version
# For colima 0.10.x, typically:
# https://cloud-images.ubuntu.com/releases/24.04/release/ubuntu-24.04-server-cloudimg-arm64.img

# Place it in lima's cache
# (paths vary — check colima source for exact location)
```

### Workaround 3: Build on target machine (pragmatic)

If the project's target is a Linux x86_64 machine that already has Docker:
- Build directly there with `docker build --network host`
- Avoids macOS Docker entirely
- No cross-architecture issues

## Cleanup

```bash
# Kill hung colima
pkill -f "colima daemon"
pkill -f "colima start"
colima delete -f 2>/dev/null

# Remove leftover files
rm -rf ~/.colima/_lima/_disks/colima/
```
