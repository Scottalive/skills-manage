# Dual Tunnel: natapp + ngrok

natapp free tier tunnels only one port and does NOT support WebSocket upgrades. ngrok free tier supports WebSocket but shows an interstitial warning page on first visit. Running both tunnels simultaneously gives you the best of both.

## Why Dual Tunnel

| Feature | natapp free | ngrok free |
|---------|-------------|------------|
| WebSocket support | ❌ | ✅ |
| Interstitial/warning page | ❌ | ✅ (first visit per session) |
| Chinese network speed | ✅ | Slower |
| Custom subdomain | ✅ (free) | Random (free tier) |
| Max tunnels | 1 | 1 |

Having both means: natapp for HTTP-only services (Hermes dashboard, REST APIs), ngrok for WebSocket-dependent services (OpenClaw gateway).

## Setup

```bash
# Install
brew install ngrok

# Authenticate (get token from https://dashboard.ngrok.com/signup)
ngrok config add-authtoken YOUR_TOKEN

# Start tunnel to portal port
ngrok http 9188 --log=stdout &

# Get public URL
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys,json; tunnels=json.load(sys.stdin)['tunnels']; [print(t['public_url']) for t in tunnels]"
# → https://untaxed-large-hankie.ngrok-free.dev
```

## ngrok Interstitial Page

ngrok free tier shows a "You are about to visit..." warning page before forwarding to your app. Browsers need to click "Visit Site" once per session. API calls (curl) can bypass with header:

```bash
curl -H 'ngrok-skip-browser-warning: true' https://your-url.ngrok-free.dev/...
```

The interstitial sets a cookie after click-through, so subsequent browser visits in the same session don't show it.

## launchd Auto-Start

Save to `~/Library/LaunchAgents/ai.hermes.ngrok.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>ai.hermes.ngrok</string>
    <key>ProgramArguments</key>
    <array>
        <string>/opt/homebrew/bin/ngrok</string>
        <string>http</string>
        <string>9188</string>
        <string>--log=stdout</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
    </dict>
    <key>StandardOutPath</key>
    <string>/Users/smitheric/.hermes/logs/ngrok.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/smitheric/.hermes/logs/ngrok.error.log</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>HOME</key>
        <string>/Users/smitheric</string>
    </dict>
</dict>
</plist>
```

Then:
```bash
launchctl load ~/Library/LaunchAgents/ai.hermes.ngrok.plist
# Get current public URL
curl -s http://127.0.0.1:4040/api/tunnels | python3 -c "import sys,json; tunnels=json.load(sys.stdin)['tunnels']; [print(t['public_url']) for t in tunnels]"
```

The ngrok public URL changes on restart (free tier). Query the ngrok API to get the current URL programmatically.

## WebSocket Verification

Test WS support through ngrok:

```bash
# Login first to get cookie
TOKEN=$(curl -s -X POST https://your-url.ngrok-free.dev/api/auth/login ...)

# Test WS upgrade
curl -sv --max-time 8 \
  -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
  -H 'Sec-WebSocket-Version: 13' \
  -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' \
  -H 'ngrok-skip-browser-warning: true' \
  -b "portal_token=$TOKEN" \
  'https://your-url.ngrok-free.dev/proxy/openclaw/some-ws-path'
# Should return HTTP/1.1 101 Switching Protocols
```

## Pitfalls

- ngrok free tier URL changes on every restart (unless you pay for a reserved domain).
- Chinese network sometimes throttles ngrok (it routes through US/Japan servers).
- The interstitial page can confuse first-time users — tell them to click "Visit Site".
- Running two tunnels on the same port is fine — they don't conflict. Start both, use whichever URL is appropriate for the service.
