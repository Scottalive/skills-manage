# Ngrok Multi-Port Reverse Proxy Pattern

> Use case: Expose a multi-service app (frontend + backend on separate ports) through a single ngrok free-tier domain.

## Problem

Ngrok free tier gives one random domain. Self-hosted apps often split into frontend (e.g., Next.js on 3000) and backend (e.g., Go API on 9080). Exposing both as separate ngrok tunnels puts them on the same URL, causing routing chaos. Ngrok free tier doesn't support subdomain routing.

## Solution: Python Reverse Proxy Merger

Create a lightweight Python HTTP reverse proxy that merges both services onto a single port, then point ngrok at that port.

### Step 1: Write the proxy script

```python
#!/usr/bin/env python3
"""
Reverse proxy — merges frontend :3000 + backend :9080 → :9081
  /api/*  /auth/*  /ws  → backend
  everything else       → frontend
"""
import http.server, urllib.request, urllib.error

BACKEND = "http://127.0.0.1:9080"
FRONTEND = "http://127.0.0.1:3000"
LISTEN = ("0.0.0.0", 9081)
API_PREFIXES = ("/api/", "/auth/", "/ws")

class ProxyHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):    self._proxy("GET")
    def do_POST(self):   self._proxy("POST")
    def do_PUT(self):    self._proxy("PUT")
    def do_DELETE(self): self._proxy("DELETE")
    def do_PATCH(self):  self._proxy("PATCH")
    def do_OPTIONS(self): self._proxy("OPTIONS")

    def _proxy(self, method):
        path = self.path
        upstream = BACKEND if any(path.startswith(p) for p in API_PREFIXES) else FRONTEND
        url = upstream + path

        body = None
        content_len = self.headers.get("Content-Length")
        if content_len:
            body = self.rfile.read(int(content_len))

        req = urllib.request.Request(url, data=body, method=method)
        for k, v in self.headers.items():
            if k.lower() == "host":
                continue
            req.add_header(k, v)

        try:
            resp = urllib.request.urlopen(req, timeout=60)
            self.send_response(resp.status)
            for k, v in resp.headers.items():
                if k.lower() in ("transfer-encoding", "connection"):
                    continue
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(resp.read())
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            for k, v in e.headers.items():
                if k.lower() in ("transfer-encoding", "connection"):
                    continue
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(e.read())
        except Exception as e:
            self.send_response(502)
            self.end_headers()
            self.wfile.write(f"Proxy error: {e}".encode())

    def log_message(self, fmt, *args):
        pass  # Quiet

def main():
    server = http.server.ThreadingHTTPServer(LISTEN, ProxyHandler)
    print(f"Proxy → {LISTEN[0]}:{LISTEN[1]}")
    server.serve_forever()

if __name__ == "__main__":
    main()
```

### Step 2: Configure the upstream app

Update the app's CORS and origin settings to include the ngrok URL:

```bash
# In app's .env
CORS_ALLOWED_ORIGINS=http://192.168.31.19:3000,https://<ngrok-domain>
FRONTEND_ORIGIN=https://<ngrok-domain>
MULTICA_APP_URL=https://<ngrok-domain>
```

Then restart containers: `docker compose restart backend frontend`

### Step 3: Start ngrok tunnel

```bash
# Single tunnel to the proxy port
ngrok http 9081 --log=stdout
```

### Step 4: Verify

```bash
# Frontend
curl -s -o /dev/null -w "%{http_code}" https://<ngrok-domain>/
# Backend API
curl -s https://<ngrok-domain>/api/config
```

## launchd Auto-Start (both proxy + ngrok)

**Proxy plist** (`ai.<service>.proxy`):
```xml
<key>ProgramArguments</key>
<array>
    <string>/usr/bin/python3</string>
    <string>/path/to/proxy.py</string>
</array>
```

**Ngrok plist** (`ai.<service>.ngrok`):
```xml
<key>ProgramArguments</key>
<array>
    <string>/opt/homebrew/bin/ngrok</string>
    <string>http</string>
    <string>9081</string>
    <string>--log=stdout</string>
</array>
```

Load both: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/<plist>`

## Pitfalls

- **Ngrok free tier = one domain**: `ngrok start --all` puts all tunnels on the same URL, breaking multi-service routing. The reverse proxy pattern is the workaround.
- **501 on HEAD requests**: The Python `http.server` proxy may return 501 for HTTP/2 HEAD requests from ngrok. GET works fine. Ignore the 501 on curl -I.
- **WebSocket**: This proxy uses `http.server` which doesn't handle WebSocket upgrades. If the backend needs WS, use an async proxy (aiohttp) or accept that WS features (real-time updates) won't work through ngrok.
- **Ngrok interstitial**: Free tier shows a "Visit Site" warning page. Users must click through once per session.
- **COPY the proxy script** to a stable location (e.g., `~/.hermes/scripts/`) before referencing in launchd. Don't reference from temp or project directories.
