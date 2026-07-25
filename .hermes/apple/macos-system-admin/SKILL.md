---
name: macos-system-admin
description: macOS system administration — app installation with China-network fallbacks, and battery charging threshold management via SMC on Apple Silicon.
category: apple
tags: [macOS, system-admin, battery, SMC, app-install, DMG, brew, network, gatekeeper, China]
version: 1.0.0
created: 2026-05-26
---

# macOS System Administration

Unified guide for common macOS system administration workflows that recur in this environment: installing desktop applications (with China-network limitations) and managing battery charge thresholds on an always-plugged-in MacBook.

---

## 1. macOS App Installation

Comprehensive guide for installing macOS applications, with special handling for China-network environments where GitHub and other external sources may be unreachable or slow.

**Trigger**: User asks to "install X app", "download X for Mac", "get me X software", or similar.

### 1.1 Determine Distribution Method

| Method | Command | Notes |
|--------|---------|-------|
| **brew cask** | `brew search --cask <name>` | Downloads from GitHub releases — same network issues |
| **Direct DMG** | Check official site for `.dmg` download | Most common for GUI apps |
| **zip/tar** | Check GitHub releases or official site | Less common |

### 1.2 Network Strategy

Always test connectivity first:

```bash
for url in "https://github.com" "https://ghfast.top" "https://gh.con.sh"; do
  code=$(curl -sI --connect-timeout 5 --max-time 8 "$url" 2>/dev/null | head -1)
  echo "$url → ${code:-failed}"
done
```

**Mirror priority** (for GitHub-hosted downloads):
1. Direct GitHub — try first
2. `https://ghfast.top/<original-github-url>` — reliable
3. `https://gh.con.sh` — alternative
4. Others: `ghproxy.com`, `mirror.ghproxy.com`

**brew cask pitfall**: Casks download from original GitHub release URLs, not brew's CDN. `HOMEBREW_BOTTLE_DOMAIN` won't help. Always use `HOMEBREW_NO_AUTO_UPDATE=1`.

### 1.3 Download & Install from DMG

```bash
# Get the actual redirect URL (GitHub release links redirect)
REDIRECT_URL=$(curl -sI -L --connect-timeout 15 --max-time 30 \
  "https://github.com/<owner>/<repo>/releases/latest/download/<file>" \
  2>/dev/null | grep -i '^location:' | tail -1 | tr -d '\r' | sed 's/Location: //i')

# Download via mirror
curl -L --connect-timeout 15 --max-time 300 -o /tmp/file.dmg \
  "https://ghfast.top/${REDIRECT_URL}"

# Install
hdiutil attach /tmp/AppName.dmg -nobrowse -quiet
cp -R "/Volumes/$(ls /Volumes/ | grep -i appname)/AppName.app" /Applications/
hdiutil detach "/Volumes/$(ls /Volumes/ | grep -i appname)" -quiet
rm /tmp/AppName.dmg
```

### 1.4 Gatekeeper Bypass

For non-App Store apps: tell user **"按住 Control 键点应用图标 → 选'打开'"** — avoids `xattr` manipulation unless explicitly requested.

### 1.5 Pitfalls

1. **brew cask = GitHub downloads**: Go straight to mirror if GitHub is down
2. **Homebrew auto-update**: Always `HOMEBREW_NO_AUTO_UPDATE=1`
3. **DMG mount name varies**: Use `ls /Volumes/ | grep` instead of hardcoding
4. **Large file timeouts**: `--max-time` ~30s per 10MB minimum
5. **Multiple `Location:` headers**: GitHub chains redirects — use `tail -1`

### 1.6 Reference: Free Markdown Editors (Typora alternatives)

| App | Dist | Size | Notes |
|-----|------|------|-------|
| **MarkText** | GitHub DMG | ~110MB | WYSIWYG, MIT, best Typora clone |
| **MacDown** | GitHub DMG | ~20MB | Split-pane, lighter weight |
| **Zettlr** | GitHub DMG | ~120MB | Academic-focused, open source |
| **Obsidian** | Website DMG | ~200MB | Free personal, plugin ecosystem |

---

## 2. Battery Management via SMC

Control charging on Apple Silicon MacBooks by manipulating SMC keys. For machines plugged in 24/7 where battery should stay within custom bounds (e.g., start charging below 30%, stop at 90%).

**Trigger**: "battery health / charge limit / MacBook always plugged in", "SMC / stop charging", "AlDente / bclm / battery CLI".

### 2.1 Tool Comparison

| Tool | Free | Lower Threshold | Install Complexity |
|------|------|-----------------|--------------------|
| **AlDente** | Free: limit only; Pro: sailing mode | Pro only | `.dmg` drag-install |
| **battery CLI** (actuallymentor/battery) | Yes (visudo+smc) | Yes | `setup.sh` needs interactive sudo |
| **bclm** (zackelia/bclm) | Yes | No (limit only) | Single binary, needs sudo |
| **smc raw** (from battery dist/) | Yes | Yes (via daemon script) | Manual binary + sudo |

**Preferred**: smc raw + daemon script for full control without Pro licenses.

### 2.2 The `smc` Binary

```bash
# Download (arm64 Mach-O, ~30KB) — use mirror if GitHub blocked
curl -fsSL -o /tmp/smc \
  "https://raw.githubusercontent.com/actuallymentor/battery/main/dist/smc"
sudo cp /tmp/smc /usr/local/bin/smc && sudo chmod 755 /usr/local/bin/smc

# Usage
smc -l              # List all keys (no sudo needed for read)
smc -k <KEY> -r     # Read one key
sudo smc -k <KEY> -w <VALUE>  # Write (REQUIRES sudo)
```

### 2.3 SMC Keys for Battery Control

**CRITICAL ON M4 APPLE SILICON** — see full catalog in `references/smc-keys.md`:

| Key | Type | Function | M4 Behaviour |
|-----|------|----------|-------------|
| **`CHIE`** | hex | Force discharge control | `00`=normal, `08`=force battery drain on AC. **Primary M4 control key.** |
| `CHTE` | ui32 | Tahoe charge enable | `00000000`=allow charging. CANNOT stop charging on M4 (returns success, keeps charging). |
| `CBCL` | ui32 | Charge limit % | **READ-ONLY** on Apple Silicon (`e00002bc`). Do not use. |

**Intel keys NOT on Apple Silicon**: `BCLM`, `CH0B`, `CH0C`, `CH0I` (return "no data").

### 2.4 Write Strategy: Charge Bound Daemon

On M4, charge control is asymmetric:
- **CHIE=08** → force battery discharge even with AC plugged in
- **CHIE=00 + CHTE=00000000** → restore normal charging

Logic:
1. **Battery >= HIGH (90%)**: `sudo smc -k CHIE -w 08` → drain
2. **Battery <= LOW (30%)**: `sudo smc -k CHIE -w 00` + `sudo smc -k CHTE -w 00000000` → charge
3. **Between thresholds**: maintain current state (hysteresis)

The daemon script at `scripts/battery_guard.py` implements this with:
- Configurable LOW/HIGH thresholds
- Startup self-check (reads CHIE on init — if force-discharge active but battery < HIGH, immediately restores charging)
- State tracking to avoid redundant SMC writes
- Robust `pmset -g batt` parsing (requires `"%" in line` to avoid header match)

LaunchAgent template: see `templates/battery-guard.plist` (under the umbrella skill directory).

### 2.5 visudo Configuration

```bash
sudo tee /etc/sudoers.d/battery-guard << 'EOF'
ALL ALL = NOPASSWD: /usr/local/bin/smc -k CHTE -w 01000000
ALL ALL = NOPASSWD: /usr/local/bin/smc -k CHTE -w 00000000
ALL ALL = NOPASSWD: /usr/local/bin/smc -k CHIE -w 08
ALL ALL = NOPASSWD: /usr/local/bin/smc -k CHIE -w 00
EOF
sudo chmod 0440 /etc/sudoers.d/battery-guard
```

### 2.6 Pitfalls (Battery)

1. **Apple Silicon vs Intel key names differ** — run `smc -l` to discover actual keys. M4 uses CHIE for discharge; pre-M4 may use CHTE bidirectionally.
2. **Sudo in non-interactive terminals** — use `sudo -S` with piped password, or visudo NOPASSWD.
3. **bclm can only set an upper limit** — useless alone for sailing mode; needs a wrapper daemon.
4. **CBCL is READ-ONLY on Apple Silicon** — `sudo smc -k CBCL -w 90` returns `e00002bc`.
5. **M4 CHTE asymmetry** — `CHTE=01000000` reports success but doesn't stop charging. Use CHIE=08.
6. **CHIE=08 forces true battery drain** — 90%→30% takes 8-15 hours depending on load. Normal.
7. **Python output buffering in background** — use `python3 -u` or `PYTHONUNBUFFERED=1`.
8. **`pmset -g batt` header contains "Battery"** — always require `"%" in line` in filters to avoid `ValueError`.
9. **Guard restart loses SMC state** — startup must read CHIE first and sync (already in battery_guard.py v2).
10. **"not charging" after CHIE restore is macOS's own decision** — optimized battery charging may delay transition. Wait 3-5 minutes.
11. **LaunchAgent kickstart needs `-k`** — `launchctl kickstart -k ...` to force kill-and-restart.
13. **Stopping battery_guard alone does NOT restore charging** — the SMC keys (CHIE, CHTE) retain their last-written state in hardware. After killing/unloading the daemon, you MUST manually reset both keys: `sudo smc -k CHIE -w 00 && sudo smc -k CHTE -w 00000000`. Simply unloading the launchd job leaves the Mac in force-discharge mode.

### 2.7 Verification

```bash
smc -k CHIE -r              # 08 = force discharge, 00 = normal
smc -k CHTE -r              # 00000000 = charge allowed
pmset -g batt               # "discharging" or "not charging"
tail -f ~/.hermes/logs/battery-guard.log  # Daemon log
```

---

## Supporting Files

- `scripts/battery_guard.py` — Battery charge guard daemon (self-contained Python, M4-specific)
- `references/smc-keys.md` — Full SMC key catalog for Apple Silicon MacBook Pro
- (Template for launchd plist available on request)
