# Natapp Tunnel Port Mismatch Fix

## Root Cause

The natapp tunnel's target port is configured on the **natapp.cn web dashboard** (not in local config.ini). If the tunnel was created pointing to a different port (e.g., `:80`) but the portal moved or was deployed on `:9188`, the tunnel forwards to a dead port.

## Diagnosis

```bash
curl -sv --max-time 5 http://HOST.natappfree.cc/ 2>&1 | grep "connect to"
# "connect to 127.0.0.1 port 80" → forwarding to :80, but portal is on :9188
```

## Fix: TCP Proxy (Python asyncio)

Since natapp free tier tunnels can't be reconfigured without recreating them (and losing the domain), use a lightweight TCP proxy to forward traffic.

**Proxy script** (`~/.hermes/scripts/natapp-proxy.py`):

```python
#!/usr/bin/env python3
"""TCP proxy: 0.0.0.0:80 → 127.0.0.1:9188"""
import asyncio

async def pipe(reader, writer):
    try:
        while data := await reader.read(8192):
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()

async def handle(client_r, client_w):
    try:
        remote_r, remote_w = await asyncio.open_connection('127.0.0.1', 9188)
        await asyncio.gather(
            pipe(client_r, remote_w),
            pipe(remote_r, client_w),
        )
    except Exception:
        pass
    finally:
        try:
            client_w.close()
        except Exception:
            pass

async def main():
    server = await asyncio.start_server(handle, '0.0.0.0', 80)
    async with server:
        await server.serve_forever()

if __name__ == '__main__':
    asyncio.run(main())
```

**LaunchAgent** (`~/Library/LaunchAgents/ai.hermes.natapp-proxy.plist`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>ai.hermes.natapp-proxy</string>
    <key>ProgramArguments</key>
    <array>
        <string>/Users/USER/.hermes/hermes-agent/venv/bin/python3</string>
        <string>/Users/USER/.hermes/scripts/natapp-proxy.py</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/Users/USER/.hermes/logs/natapp-proxy.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/USER/.hermes/logs/natapp-proxy.error.log</string>
</dict>
</plist>
```

Deploy:
```bash
sudo launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.natapp-proxy.plist
# Verify
curl -s --max-time 5 http://HOST.natappfree.cc/ | head -3
```

## Why Not config.ini?

natapp's `config.ini` only supports `lport`, `lhost`, `log`, and `loglevel` keys. The actual tunnel routing (which public hostname maps to which local port) is controlled entirely on natapp.cn. The `-lport` CLI flag does NOT exist:

```bash
/opt/natapp/natapp -lport=9188
# flag provided but not defined: -lport
```
