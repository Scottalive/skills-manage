# Frontend+Backend Merge Proxy for ngrok

When a self-hosted web app has separate frontend and backend ports (e.g., Multica: frontend :3000, backend :9080), a single ngrok tunnel can't expose both. The browser SPA loads from the frontend port but its JS makes API calls to the backend — if ngrok only tunnels one port, the other is unreachable.

**Solution**: A lightweight Python reverse proxy that merges both onto one port, routing by path prefix.

## Pattern

```python
#!/usr/bin/env python3
"""
Merge proxy — frontend + backend → single port.
  /api/*  /auth/*  /ws  → backend port
  其他                   → frontend port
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
        upstream = BACKEND if any(self.path.startswith(p) for p in API_PREFIXES) else FRONTEND
        url = upstream + self.path
        body = None
        content_len = self.headers.get("Content-Length")
        if content_len:
            body = self.rfile.read(int(content_len))
        req = urllib.request.Request(url, data=body, method=method)
        for k, v in self.headers.items():
            if k.lower() in ("host",): continue
            req.add_header(k, v)
        try:
            resp = urllib.request.urlopen(req, timeout=60)
            self.send_response(resp.status)
            for k, v in resp.headers.items():
                if k.lower() in ("transfer-encoding", "connection"): continue
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(resp.read())
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            self.end_headers()
            self.wfile.write(e.read())

    def log_message(self, fmt, *args): pass  # silent

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(LISTEN, ProxyHandler).serve_forever()
```

## Configuration Updates

After setting up the merge proxy and ngrok tunnel, update the app's `.env`:

```bash
CORS_ALLOWED_ORIGINS=...,https://your-ngrok-url.ngrok-free.dev
FRONTEND_ORIGIN=https://your-ngrok-url.ngrok-free.dev
MULTICA_APP_URL=https://your-ngrok-url.ngrok-free.dev
```

Then restart containers: `docker compose -f docker-compose.selfhost.yml restart backend frontend`

## launchd Auto-Start

Two plists: one for the merge proxy, one for ngrok.

**Merge proxy** (`ai.multica.proxy`):
```xml
<key>ProgramArguments</key>
<array>
    <string>/usr/bin/python3</string>
    <string>/Users/smitheric/.hermes/scripts/multica-ngrok-proxy.py</string>
</array>
```

**ngrok** (`ai.multica.ngrok`):
```xml
<key>ProgramArguments</key>
<array>
    <string>/opt/homebrew/bin/ngrok</string>
    <string>http</string>
    <string>9081</string>
    <string>--log=stdout</string>
</array>
```

## Pitfalls

- **This proxy does NOT handle WebSocket.** The standard library `http.server` is HTTP-only. If the backend uses WebSocket (e.g., real-time features), the WS connection will fail. For WS support, use the full portal architecture (`local-portal-gateway`) instead.
- **`Transfer-Encoding: chunked` must be stripped** from response headers — the proxy reads the full body before responding, so chunked encoding is inaccurate.
- **Single-domain limitation**: ngrok free tier gives one URL. If multiple tunnels are started (`ngrok start --all`), they all share the same URL, which breaks routing. Use `ngrok http <PORT>` with a single port.
