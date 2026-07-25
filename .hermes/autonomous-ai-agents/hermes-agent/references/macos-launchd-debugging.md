# macOS launchd Service Debugging

Systematic pattern for diagnosing why a launchd service (LaunchAgent or LaunchDaemon) isn't running. Applies to Hermes gateway, OpenClaw, Sangfor, and any other background service.

## Step 1: Check service state

```bash
# User agents (gui/501)
launchctl list <label>
launchctl list | grep <keyword>

# System daemons
sudo launchctl list <label>
```

**Key signals in output:**
- `PID` present → running ✅, skip to step 5 to see if it's healthy
- No output / "not found" → not loaded at all → step 2
- `LastExitStatus` ≠ 0 → ran and crashed → step 3
- `LastExitStatus` = 0 but no PID → ran, exited cleanly, not running now (KeepAlive may be disabled/failed)

## Step 2: Check if plist is enabled

```bash
# User
launchctl print-disabled gui/501 | grep <label>

# System
sudo launchctl print-disabled system | grep <label>

# Check if plist exists
ls ~/Library/LaunchAgents/<label>.plist
ls /Library/LaunchDaemons/<label>.plist
```

## Step 3: Read the error log (MOST IMPORTANT)

Find the log paths from the plist:
```bash
plutil -p <plist> | grep -E "Standard(Out|Error)Path"
```

Read the error log — this is where the real failure message lives:
```bash
tail -50 <StandardErrorPath>
```

**Common error patterns:**
- `env: node: No such file or directory` → PATH not set in plist EnvironmentVariables
- `env: python: No such file or directory` → same, need PATH
- `Killed: 9` → OOM or resource limit, check memory/ulimit
- `Segmentation fault` → native crash, check architecture (x86_64 on ARM?)
- `ModuleNotFoundError` / npm errors → working dir wrong or deps not installed
- Permission errors → check file ownership and SIP

## Step 4: Fix and reload

```bash
# Unload old
launchctl bootout gui/501/<label>

# Load new
launchctl bootstrap gui/501 <path-to-plist>

# Verify
launchctl list <label>
```

## Step 5: Verify it's actually working

```bash
# Check process is running
ps aux | grep -i <keyword> | grep -v grep

# Check port (for network services)
lsof -i :<port>

# Test connectivity
curl -s http://localhost:<port>/health || echo "No response"
```

## Pitfalls

### PATH is empty in launchd environment
**Most common root cause.** launchd does NOT inherit shell PATH. The `#!/usr/bin/env <binary>` shebang fails.
**Fix:** Add `EnvironmentVariables` dict with PATH to plist:
```xml
<key>EnvironmentVariables</key>
<dict>
    <key>PATH</key>
    <string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string>
    <key>HOME</key>
    <string>/Users/<username></string>
</dict>
```

### x86_64 binary on Apple Silicon
Check architecture first: `file <binary>` or `codesign -dv <app>.app`
If x86_64, Rosetta 2 must be installed: `/usr/bin/arch -x86_64 /usr/bin/true`

### Service enabled in launchctl but not loaded
The plist exists but the service was never bootstrapped after install. Manual bootstrap needed:
`launchctl bootstrap gui/501 <plist>`

### System daemon requires sudo
For LaunchDaemons (system-wide services), all operations need sudo:
`sudo launchctl bootstrap system <plist>`

### KeepAlive not enough
`KeepAlive: true` restarts on crash, but doesn't fix the underlying error. Always read the error log first — don't just keep restarting.
