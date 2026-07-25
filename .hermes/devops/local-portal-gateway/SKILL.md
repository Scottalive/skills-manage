---
name: local-portal-gateway
description: "Build a unified reverse-proxy portal (FastAPI) to expose multiple local services through a single natapp/ngrok tunnel. Includes auth, service management, access logging, and admin panel."
version: 1.5.0
tags: [portal, proxy, natapp, ngrok, gateway, reverse-proxy, auth]
---

# Local Portal Gateway

When you have multiple internal services (dashboards, UIs, APIs) on different local ports but only one free natapp/ngrok tunnel, build a unified reverse-proxy portal with its own authentication layer.

## Architecture

```
Internet → natapp(:PORTAL_PORT) → Portal(FastAPI) → ┬─ /proxy/service-a/ → 127.0.0.1:XXXX
                                                      ├─ /proxy/service-b/ → 127.0.0.1:YYYY
                                                      └─ /proxy/service-c/ → 127.0.0.1:ZZZZ
```

The portal handles:
- **Authentication** (JWT + cookie, with its own login page)
- **Reverse proxy** to internal services (strips prefix, forwards with optional BasicAuth)
- **Access logging** (SQLite: who accessed what service, when, from which IP)
- **Admin panel** (log viewer, stats, service CRUD)
- **Service registry** (add/remove/enable/disable internal services via admin UI)

## Key Design Decisions

### iframe mode (default)
Services open in an iframe inside the portal. The proxy rewrites absolute paths in HTML responses to go through the proxy. Works for pure-HTTP SPAs and dashboards (like Hermes).

### newtab mode
Opens the proxied URL (`/proxy/{service-name}/`) in a new browser tab. Used for services that need native WebSocket (OpenClaw). Browser handles cookies/WebSocket natively, and the portal's WS proxy endpoint handles authentication.

### app mode
Opens `/app/{service-name}` in a new browser tab. Used for fully custom applications served directly by the portal (NOT proxied to an internal service). The application frontend is a static HTML file in the portal's `static/` directory, and the backend is portal-side API endpoints. This mode completely bypasses the reverse-proxy machinery — no HTML rewriting, no WS relay, no dependency on upstream service reachability. Ideal for pure-HTTP applications (no WebSocket needed) like REST-based RAG chat.

Example: RAG knowledge base — `rag.html` in `static/`, API endpoint at `/api/rag/query` (SSE streaming), dashboard entry at `/app/rag`.

### direct mode
Opens the service's raw internal URL (`http://127.0.0.1:PORT`) in a new tab, completely bypassing the portal proxy. Use ONLY for localhost access — does NOT work through natapp/ngrok. Last resort.

### HTML path rewriting (NOT base tag)
**Do NOT rely on `<base href="/proxy/<service>/">` for reverse-proxying SPAs.** The `<base>` tag only affects **relative** URLs (`./style.css`, `assets/app.js`). Vite-built SPAs (Hermes Dashboard) and many others use **absolute** paths (`/assets/index-xxx.js`, `/favicon.ico`), which `<base>` does NOT touch. These absolute paths go to the portal root and return 404.

**Correct approach**: regex-rewrite `src="/..."` and `href="/..."` attributes in HTML responses, but skip already-prefixed paths (`/proxy/...`) and external URLs (`https://...`, `//...`):

```python
prefix = f"/proxy/{service_name}"
attr_pattern = re.compile(
    r'\b(src|href|action|content)\s*=\s*"/((?!proxy/|https?://|//)[^"]*)"',
    re.IGNORECASE
)
html = attr_pattern.sub(f'\\1="{prefix}/\\2"', html)
```

Also handle `srcset` attributes (image srcsets with descriptors). Inject this rewrite into the proxy response handler for all `text/html` responses.

### Authentication layering
- Portal handles ALL external auth (JWT tokens, cookies)
- Internal services can have their own auth disabled (e.g., Hermes Dashboard BasicAuth)
- Optional: portal can forward BasicAuth to internal services that still need it (set `auth_username`/`auth_password` in service config)

## Disabling Hermes Dashboard Auth

Hermes Dashboard has **two separate auth layers**:

1. **BasicAuth middleware** (page-level): gated by `HERMES_DASHBOARD_PASSWORD` env var in `~/.hermes/.env`. Unset = NO auth. Controls access to the HTML page itself.
2. **Session token middleware** (API-level): Hermes embeds `window.__HERMES_SESSION_TOKEN__` in the HTML. The JS sends this via `Authorization: Bearer <token>` on all `/api/*` calls. Active regardless of BasicAuth.

**When behind a portal proxy** that already handles login/auth, the simplest approach is to **remove `HERMES_DASHBOARD_PASSWORD` from `.env`** and restart the dashboard:

```bash
sed -i.bak 's/^HERMES_DASHBOARD_PASSWORD=/#HERMES_DASHBOARD_PASSWORD=/' ~/.hermes/.env
# Then restart: kill dashboard PID + relaunch with --insecure
```

The dashboard serves the HTML with the session token embedded. Browser JS reads it and sends it with API calls. The portal proxy must NOT overwrite the `Authorization` header on these calls (see Authorization pitfall).

**No need for double auth.** The portal's login page + JWT cookie is sufficient. Disabling BasicAuth avoids the proxy having to forward credentials for the initial page load.

## Portal Location & Management

**⚠️ Before presenting results to user — test first**: Always verify locally with `curl` or a Python WS test script before telling the user "try it now." The user access path (ngrok → portal → backend) has many failure modes (CORS, cookies, HTTPS context, WS rewriter, ngrok interstitial) that don't appear in local-only testing. Use `execute_code` to simulate a full WS handshake through the portal, and check logs for errors. Only present when the local test passes.

The reference implementation lives at `~/.hermes/portal/`:

```
~/.hermes/portal/
├── server.py              # FastAPI backend (auth, proxy, admin APIs)
├── portal.db              # SQLite (auto-created: users, services, access_logs)
├── .secret                # Random JWT signing key (auto-generated on first run)
└── static/
    ├── login.html         # Glassmorphism dark login page
    ├── dashboard.html     # Service launcher with cards
    ├── admin.html         # Admin panel (logs, stats, service CRUD)
    ├── preview.html       # iframe wrapper for proxied services
    ├── css/style.css      # Modern dark theme
    └── js/*.js            # Login, dashboard, admin, preview logic
```

### Startup

**Dashboard newtab mode MUST pass auth token**: `window.open('/proxy/svc/', '_blank')` doesn't share cookies → 401. Fix in `dashboard.js`: `window.open('/proxy/${name}/?token=' + encodeURIComponent(getToken()), '_blank')`.

**WS "failed" in console — check close code first**: After 101, reconnect noise is often normal (OpenClaw sends challenge, no response, closes code=1000). 1000=normal, 1008=protocol, 4001=auth. See `references/ws-diagnostics.md`.

Reference `templates/launchd-portal.plist` for the macOS LaunchAgent template (replace `USER` with actual username).

```bash
# Manual
/Users/smitheric/.hermes/hermes-agent/venv/bin/python ~/.hermes/portal/server.py

# launchd (auto-start, crash restart)
# plist: ~/Library/LaunchAgents/ai.hermes.portal.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.portal.plist

# Full restart (preferred — kills old, starts fresh)
launchctl kickstart -k gui/$(id -u)/ai.hermes.portal

# Hard restart (if kickstart doesn't work)
launchctl bootout gui/$(id -u)/ai.hermes.portal
pkill -9 -f "server.py"  # belt and suspenders
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.portal.plist
```

### Default account
See `server.py` → `seed_defaults()`. Default admin: user's preferred email/password.

## Adding a New Service

Via admin UI: `/admin` → 服务管理 → 添加服务

Fields:
- **name**: short identifier (e.g., `grafana`)
- **display_name**: human readable
- **target_url**: `http://127.0.0.1:PORT`
- **icon**: emoji
- **open_mode**: `iframe` or `newtab`
- **auth_username/password**: optional BasicAuth to forward

Or via API:
```bash
curl -X POST http://127.0.0.1:9188/api/admin/services \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"myservice","display_name":"My Service","target_url":"http://127.0.0.1:3000","icon":"🛠️","open_mode":"iframe"}'
```

## Pitfalls

- **natapp free tier does NOT support WebSocket**: This is the root cause of Streamlit and OpenClaw real-time features failing over natapp. natapp's HTTP-only tunnel silently drops WebSocket upgrade headers. Services that rely on WebSocket (Streamlit's `_stcore/stream`, OpenClaw gateway events) will fail or have degraded functionality when accessed through natapp. **Two solutions**: (a) add ngrok as complementary tunnel (ngrok free tier supports WebSocket), documented in `references/dual-tunnel-ngrok.md`; (b) for services where a WebSocket-free alternative is feasible, replace the WS-dependent frontend with pure REST + SSE — see `references/rest-sse-pattern.md`.

- **Streamlit WebSocket proxy is LOCAL-ONLY**: Streamlit builds WebSocket URLs in JS. The approach of running Streamlit with `--server.baseUrlPath=/proxy/{service_name}` + portal WS relay works on localhost but fails through natapp because the WS upgrade never reaches the portal. The WS relay is sound, but the tunnel is the bottleneck. For public access, either use ngrok (which proxies WS) or replace Streamlit with a REST+SSE frontend (see `references/rest-sse-pattern.md`).

- **WebSocket Origin header for CORS-gated services (e.g., OpenClaw)**: When proxying WebSocket connections, the browser sends `Origin: https://natapp-url.cc` which the backend may reject. **Fix**: set `Origin` header to the target service's own URL before forwarding the WS connection — the service sees its own origin and accepts it. Add `fwd_headers["Origin"] = svc["target_url"].rstrip("/")` in the WS proxy handler.

### JS absolute-path routing — inject the monkey-patcher for NON-STREAMLIT proxied HTML

HTML attribute rewriting handles `<link>`, `<script>`, `<img>` etc. But SPAs construct URLs in JavaScript — `fetch('/api/sessions')`, `new WebSocket('/ws')`, `new EventSource('/events')`, `xhr.open('GET', '/data')`. These absolute paths hit the portal root and 404/401.

**Additionally, some SPAs construct WebSocket/fetch URLs with the hardcoded internal address** like `ws://127.0.0.1:18789/ws` or `http://127.0.0.1:18789/api/status`. On external access (mobile via natapp/ngrok), these point to the client device's localhost, not the server. The monkeypatch must also detect and rewrite these:

```javascript
var RE=/^wss?:\/\/(?:127\.0\.0\.1|localhost)(:\d+)?(\/|$)/;
var HR=/^https?:\/\/(?:127\.0\.0\.1|localhost)(:\d+)?(\/|$)/;
// WebSocket: if localhost URL, rewrite host to proxy path
if(RE.test(u))u=u.replace(/^wss?:\/\/[^\/]+/,"/proxy/"+S);
// fetch/XHR: same for HTTP localhost URLs
if(HR.test(u))u="/proxy/"+S+u.replace(/^https?:\/\/[^\/]+/,"");
```

**Inject the enhanced monkey-patcher into every proxied HTML page EXCEPT Streamlit** (Streamlit uses `baseUrlPath` to generate correct paths natively; injecting the patcher overrides its native URL handling and breaks the app).

Detection: check `"_stcore" in html or "streamlit" in html.lower()` before injecting. If true, skip ALL modifications (pass through raw upstream content).

For non-Streamlit services, inject before `</head>`:

```javascript
<script>(function(){
var O=window.WebSocket;var S="SERVICE_NAME";
var RE=/^wss?:\/\/(?:127\.0\.0\.1|localhost)(:\d+)?(\/|$)/;
var HR=/^https?:\/\/(?:127\.0\.0\.1|localhost)(:\d+)?(\/|$)/;
window.WebSocket=function(u,p){
  if(typeof u==="string"){
    if(u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
    else if(RE.test(u))u=u.replace(/^wss?:\/\/[^\/]+/,"/proxy/"+S);
  }
  return new O(u,p)};window.WebSocket.prototype=O.prototype;
var OE=window.EventSource;
window.EventSource=function(u,c){
  if(typeof u==="string"&&u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
  return new OE(u,c)};window.EventSource.prototype=OE.prototype;
var OF=window.fetch;
window.fetch=function(u,o){
  if(typeof u==="string"){
    if(u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
    else if(HR.test(u))u="/proxy/"+S+u.replace(/^https?:\/\/[^\/]+/,"");
  }else if(u instanceof Request){
    var nu="/proxy/"+S+u.url.replace(/^https?:\/\/[^/]+/,"");
    u=new Request(nu,u)}
  return OF.call(this,u,o)};
var OX=XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open=function(m,u){
  if(typeof u==="string"){
    if(u[0]==="/"&&!u.startsWith("/proxy/"))u="/proxy/"+S+u;
    else if(HR.test(u))u="/proxy/"+S+u.replace(/^https?:\/\/[^\/]+/,"");
  }
  return OX.call(this,m,u)};
})();</script>
```
```

**Do NOT gate this on `_stcore` or `streamlit` detection.** Every non-Streamlit SPA behind the proxy needs it — Hermes uses `fetch('/api/sessions')`, OpenClaw uses `fetch()` and `WebSocket()`, etc. The skip check `!u.startsWith("/proxy/")` prevents double-prefixing. Streamlit is the ONLY exception — see note above (it uses baseUrlPath, must skip ALL modifications including this patcher).

The `XMLHttpRequest.prototype.open` patch is critical — some libraries (especially older ones) use XHR instead of fetch.

- **CSP headers**: 
  - `frame-ancestors 'none'` blocks iframe embedding. Use newtab mode.
  - `script-src 'self'` with specific hashes (no `unsafe-inline`) blocks the portal's injected JS monkey-patcher. **Fix**: strip the entire `content-security-policy` header from upstream responses when proxying non-Streamlit services. The portal's auth layer replaces the security boundary — the restrictive CSP is counterproductive behind a proxy. Location: in `proxy_request()`, after building `response_headers`, add `if kl == \"content-security-policy\": continue` in the header-copy loop. Also strip `content-security-policy-report-only` if present.
  - Verification: `curl -s -I http://localhost:9188/proxy/service/ | grep -i content-security` should return empty.

- **natapp port/domain change**: after building the portal, update natapp.cn tunnel settings to point to the portal port (not the original service port). **When the natapp tunnel is recreated, the public domain changes** (e.g., `y4e26d28` → `hfc4fb69`). All cookies are domain-scoped — the user MUST re-login on the new domain. The portal's login page handles this automatically, but cached 401 responses from the old domain may persist in browser cache. Always instruct the user to clear cache + re-login after a natapp tunnel change.

- **Content-Encoding after HTML modification (ERR_CONTENT_DECODING_FAILED / ERR_CONTENT_LENGTH_MISMATCH)**: `httpx` auto-decompresses gzip/brotli responses by default. This means `upstream.content` is ALWAYS decompressed — even for non-HTML responses (JS, CSS, JSON). However, the original `Content-Encoding: gzip` header is still present from upstream. If forwarded, the browser tries to decompress already-decompressed content → `ERR_CONTENT_DECODING_FAILED` or `ERR_CONTENT_LENGTH_MISMATCH`. **Fix**: ALWAYS strip `content-encoding` for EVERY proxied response, not just HTML. Add `response_headers.pop("content-encoding", None)` unconditionally right before `return Response(...)`, outside any content-type check. This affected OpenClaw JS/CSS assets where the browser reported `net::ERR_CONTENT_LENGTH_MISMATCH 200` — the response was 200 but the decoded body length didn't match the compressed Content-Length header.

- **natapp free-tier 1MB response truncation**: natapp free tier silently truncates HTTP responses at ~1,048,576 bytes (1MB). OpenClaw's JS bundles are typically 1MB+ → natapp delivers truncated content → browser detects Content-Length mismatch → `ERR_CONTENT_LENGTH_MISMATCH` even after content-encoding is properly handled. **Diagnosis**: compare `curl -s -o direct.js http://127.0.0.1:PORT/asset.js` with `curl -s -o tunnel.js http://NATAPP_URL/proxy/svc/asset.js` — natapp returns fewer bytes. **Fix**: gzip-compress large text responses (JS/CSS/JSON/XML/SVG/HTML >10KB) before returning through the proxy. This brings 1MB+ bundles down to ~300KB, well below natapp's limit. Add after content-encoding strip and before `return Response(...)`:

```python
# Gzip compress large text assets to stay under natapp free-tier 1MB limit
ct = response_headers.get("content-type", "")
text_types = ("javascript", "css", "json", "xml", "svg", "html", "text")
is_text = any(t in ct.lower() for t in text_types)
if is_text and len(content) > 10240:
    import gzip as gzip_mod
    content = gzip_mod.compress(content)
    response_headers["content-encoding"] = "gzip"
```

Browsers auto-decompress gzip transparently; curl with `--compressed` does the same. The compressed response body is much smaller → natapp doesn't truncate → no mismatch. Verify with `md5` on the decompressed content: `curl --compressed ... | md5` should match `md5 direct.js`.\n\n- **Content-Length mismatch after body modification**: When the proxy modifies response bodies (HTML rewriting, JS injection), the upstream `Content-Length` no longer matches. uvicorn raises `RuntimeError: Response content longer/shorter than Content-Length`. **Fix**: NEVER forward `content-length` from upstream for ANY response — filter it out at the header-building stage: `if kl != \"content-length\": response_headers[key] = value`. Whether the body is modified or passed through, uvicorn computes the correct content-length from the actual body bytes. This avoids both \"longer than\" and \"shorter than\" errors.

- **Authorization header override destroys service session tokens**: When the portal adds BasicAuth for a service (`auth_username`/`auth_password`), it unconditionally set `forward_headers["authorization"] = f"Basic {creds}"`. This **replaces** the browser's own `Authorization` header, which may contain the service's session token (e.g., Hermes embeds `__HERMES_SESSION_TOKEN__` in HTML, JS reads it and sends it as `Authorization: Bearer <token>`). **Fix**: only add BasicAuth if the browser didn't send its own Authorization header: check `has_auth = any(k.lower() == "authorization" for k in forward_headers)` before setting it.

- **Leftover processes block restart**: always `pkill -9` old portal processes before `launchctl bootstrap`. If `bootstrap` fails with "Input/output error", an old process is still bound to the port.

**Hard restart sequence (when `launchctl bootout` alone doesn't work):**
```bash
# 1. Kick out from launchd
launchctl bootout gui/$(id -u)/ai.hermes.portal 2>/dev/null
sleep 1
# 2. Kill all remaining processes
lsof -ti :9188 | xargs kill -9 2>/dev/null
pkill -9 -f "portal/server" 2>/dev/null
sleep 2
# 3. Clear Python bytecode cache (stale .pyc can survive restarts)
find ~/.hermes/portal/__pycache__ -delete 2>/dev/null
# 4. Confirm port is free
lsof -i :9188 2>/dev/null && echo "PORT STILL IN USE - check manually" || echo "port free"
# 5. Bootstrap
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.portal.plist
```

**Verifying new code is actually running:** After a restart, test with a unique string that only exists in the new code (e.g., change an error message, add a debug endpoint). `curl` the endpoint to confirm. If the old response returns, the process didn't pick up the new code — try the hard restart sequence with `__pycache__` cleanup.

- **WebSocket relay parameter name**: `websockets` library v15+ uses `additional_headers`, NOT `extra_headers`. Using the wrong name causes `TypeError: create_connection() got an unexpected keyword argument`.

- **Local browser testing is a trap for natapp workflows**: When the user accesses services through natapp from their phone, local `127.0.0.1:9188` browser testing proves nothing. The real test is through the natapp/ngrok URL. Key differences: HTTPS vs HTTP, Origin header values, cookie domain, WebSocket `wss://` vs `ws://`. After any proxy change, verify with `curl` against the actual tunnel URL, not localhost.

- **Cookie `secure` flag MUST be HTTPS-adaptive**: When accessed through ngrok (HTTPS → HTTP tunnel), browsers (Chrome, Safari, Firefox) silently drop cookies with `secure=False` set from an HTTPS origin. The portal's `set_cookie` must detect the actual transport: check `request.headers.get("x-forwarded-proto") == "https"` OR `request.url.scheme == "https"` and set `secure=True` accordingly. **Without this fix, login appears to succeed (token returned in JSON body) but the cookie is rejected → every subsequent request returns 401 "Authentication required".** After fixing, users must log out and log back in to get the Secure cookie. Fix location: `api_login()` in server.py.

- **HTTP tunnels (natapp) reject HttpOnly cookies**: Some browsers refuse to store `HttpOnly` cookies on plain HTTP connections (non-HTTPS). natapp free tier is HTTP-only → the primary `portal_token` (HttpOnly) cookie is silently dropped. **Fix**: set a fallback non-HttpOnly cookie (`portal_token_fb`) on HTTP connections, and check both in `get_current_user()`:
  ```python
  # In api_login():
  if not is_https:
      response.set_cookie("portal_token_fb", token, httponly=False, ...)
  
  # In get_current_user():
  token = request.cookies.get("portal_token") or request.cookies.get("portal_token_fb")
  ```
  Also update `api_logout()` to delete both cookies. This fallback is unnecessary on HTTPS (ngrok) — the `Secure` flag adaptation above handles that path.

  **Chrome HTTP subresource cookie refusal**: Even with non-HttpOnly cookies, Chrome may refuse to send cookies on HTTP connections for certain subresource requests (e.g., `<link rel="manifest">`, favicon, some fetch/XHR). The cookie appears in DevTools > Application but is absent from request headers. **This is a Chrome security behavior for non-HTTPS origins — the cookie is stored but not attached to subresource requests.**

  **Fix — token-in-URL fallback**: Inject JS that reads `localStorage.getItem("portal_token")` (set by the login JS) and appends `?token=xxx` to manifest links before the browser fetches them. Server-side `get_current_user()` must also check `request.query_params.get("token")` as a third fallback (after Authorization header, after cookies). The injected JS goes in `<head>` BEFORE the ws_rewriter JS:

  ```javascript
  // manifest_fix_js — inject in <head> for early execution:
  (function(){
    var T=localStorage.getItem("portal_token");
    if(T){
      document.querySelectorAll("link[rel=manifest]").forEach(function(l){
        var u=l.getAttribute("href")||"";
        if(u&&u.indexOf("token=")===-1)l.setAttribute("href",u+(u.indexOf("?")>-1?"&":"?")+"token="+encodeURIComponent(T));
      });
    }
  })();
  ```

  Server-side fallback (in `get_current_user()`):
  ```python
  if not token:
      token = request.query_params.get("token")
  ```

  This ensures manifest.webmanifest (and similar HTTP subresources) carry auth even when Chrome refuses to send cookies.

- **SSE generator: yield BEFORE blocking calls**:When the SSE stream has a blocking operation (like a subprocess call taking 10+ seconds), the operation MUST be inside the generator function, AFTER yielding initial padding + status events. If the blocking call completes BEFORE the generator starts (e.g., in the endpoint handler before returning `StreamingResponse`), the client sees a 10+ second silent gap → proxy/tunnel timeouts → connection dropped. Pattern: `async def generate(): yield padding; yield status; result = await blocking_op(); yield data_from_result; ...`. See `references/rest-sse-pattern.md` for the full RAG SSE generator template.

- **httpx IPv6 default on macOS → 502 for IPv4-only services**: `httpx.AsyncClient` on macOS defaults to IPv6 connections. Many local services (Hermes, llama-server) bind `0.0.0.0` which only listens on IPv4. httpx connects via `::1` → the service rejects/returns 502. `curl` works because it defaults to IPv4. **Fix**: pass `transport=httpx.AsyncHTTPTransport(local_address=\"0.0.0.0\")` to every `httpx.AsyncClient()` used for local proxy forwarding. **Do NOT** pass `local_address` directly to `AsyncClient()` — it's an `AsyncHTTPTransport` parameter only, and passing it to the client raises `TypeError: AsyncClient.__init__() got an unexpected keyword argument 'local_address'`. Verification: `lsof -i :PORT -P -n` shows `IPv4 TCP *:PORT (LISTEN)` → service is IPv4-only.\n\n- **Diagnostic: `proxy-connection: keep-alive` header signals system proxy interference**: When browser DevTools show `proxy-connection: keep-alive` OR `Remote Address: 127.0.0.1:PORT` (local proxy port like 10808) in proxied request headers, the browser is routing through a system proxy (Clash, V2Ray, etc.). System proxies often strip/modify cookies → mysterious 401 despite cookie appearing set in DevTools. Fix: add the tunnel domain to the system proxy bypass list and retest. The real natapp remote address is a public IP (e.g., `114.215.255.18:80`), never `127.0.0.1`.

- **Static resource auth bypass (PREFERRED over token-in-URL for manifest/icons)**: Browsers do not send cookies on HTTP subresource requests (manifest, icons, service workers) — this is Chrome security behavior for non-HTTPS origins. **The cleanest fix is to exclude these static resources from auth entirely** — they are public metadata with no sensitive content. Define a whitelist and check in the proxy route handler:

  ```python
  PUBLIC_STATIC = {"manifest.webmanifest", "manifest.json", "sw.js", "favicon.ico", "favicon.svg"}

  def _is_public_path(path: str) -> bool:
      path = path.lstrip("/")
      if path in PUBLIC_STATIC:
          return True
      if "icon" in path.lower() and any(path.endswith(ext) for ext in (".png", ".ico", ".svg", ".webp")):
          return True
      if path.endswith("sw.js") or path.endswith("service-worker.js"):
          return True
      # OpenClaw internal paths — config, control UI loaded by JS before user auth
      # These go through to OpenClaw's own auth system
      if path.startswith("__openclaw/") or path.startswith("api/status") or path.startswith("api/sessions"):
          return True
      return False
  ```

  In the proxy route, use `get_current_user` (returns None, doesn't raise) instead of `require_auth` (raises 401 before function body runs):
  ```python
  @app.api_route("/proxy/{service_name}/{path:path}", ...)
  async def proxy_with_path(service_name: str, path: str, request: Request,
                             user: dict | None = Depends(get_current_user)):
      if not user and _is_public_path(path):
          user = {"email": "anonymous", "is_admin": False}  # let it through
      if not user:
          raise HTTPException(status_code=401, detail="Authentication required")
  ```

  **This is simpler AND more correct than the token-in-URL approach** — manifest content (app name, icons, theme color) shouldn't be gated behind auth. The token-in-URL fallback in `get_current_user()` remains as a third fallback for edge cases, but the bypass is the primary solution.

  **⚠️ Do NOT inject `?token=xxx` into manifest `<link>` URLs.** This was attempted as a workaround for Chrome's HTTP cookie refusal, but it causes `Manifest: Syntax error` because the upstream service (OpenClaw) receives the token query parameter and returns HTML or error JSON instead of valid manifest. The static bypass approach completely avoids this problem.

- **OpenClaw gateway has its own token auth by default → `__openclaw/*` returns 401 even through portal bypass**: The OpenClaw gateway defaults to `--auth token`. The portal's `_is_public_path` bypass forwards `__openclaw/*` to OpenClaw, but OpenClaw returns `{"error":{"message":"Unauthorized","type":"unauthorized"}}` (its own 401 format, NOT the portal's). **Error format is the diagnostic key**: OpenClaw 401 = `{"error":{"message":"Unauthorized"...}}` (portal bypass IS working, OpenClaw rejecting). Portal 401 = `{"detail":"Authentication required"}` (portal bypass NOT working). **Fix**: add `--auth none` to OpenClaw gateway launchd plist. Portal handles auth; double-auth unnecessary behind proxy.

  Verify: `curl http://127.0.0.1:18789/__openclaw/control-ui-config.json` should return 200 with JSON config.

  plist update (add to `ProgramArguments`):
  ```xml
  <string>--auth</string>
  <string>none</string>
  ```

- **OpenClaw Ed25519 challenge-response — SERVER-SIDE POSSIBLE, PAIRING REQUIRED (May 2026)**: The browser-based control UI requires correct localStorage device identity in `openclaw-device-identity-v1`. See `references/openclaw-identity-injection.md` for the exact format: field names are `publicKey`/`privateKey` (NOT `publicKeyPem`/`privateKeyPem`), values are **base64url-encoded raw 32 bytes** (NOT PEM), `deviceId` = SHA-256(raw public key) → hex, wrapped in `JSON.stringify()`. The portal injects this via a `<script>` tag in the proxied OpenClaw HTML.

**⚠️ Server-side challenge handling DOES NOT WORK with the OpenClaw control UI.** The UI's state machine expects to receive the `connect.challenge` event and handle it itself. If the portal intercepts and signs the challenge, the UI receives `hello-ok` unexpectedly → state mismatch → disconnect. **Correct approach: pure transparent WS relay + public proxy path (no portal auth).** The OpenClaw gateway handles its own auth; the portal should NOT add a second auth layer for OpenClaw. See `references/openclaw-identity-injection.md` §"Transparent Relay (Preferred for Control UI)".

**⚠️ Safari Web Crypto limitation breaks transparent relay**: Safari cannot `exportKey('raw', privateKey)` or `importKey('raw', ..., 'Ed25519', ..., ['sign'])`. The OpenClaw control UI stores identity as raw bytes → Safari can't import → signing fails silently → "disconnected (1000): no reason" with no console error. PKCS8 export works but the control UI doesn't use that format. **On Safari, only server-side challenge handling works** — but that breaks the control UI state machine. The practical workaround: use Chrome/Firefox for OpenClaw access through the proxy, or accept that Safari requires the portal to handle challenges (with possible UI glitches).

**Gateway token MUST be in injected settings**: The `token` field in `openclaw.control.settings.v1:default` must contain the gateway token (not empty). Without it, the control UI sends connect requests without `auth.token` → gateway rejects → "unauthorized: gateway token missing" or "disconnected (1000)". The portal's injection script must set `token: "EbGU_IYD..."` in both `:default` and the bare fallback key.

This supersedes the earlier "Server-Side Challenge Handling" section in the reference — that approach is valid ONLY for raw WS clients (Python tests, custom backends) but BREAKS the browser control UI. The reference file now leads with the transparent relay approach and marks server-side handling as an anti-pattern.

- **OpenClaw V3 signature: `macOS` vs `macos`**: The gateway's `normalizeDeviceMetadataForAuth()` lowercases platform/deviceFamily → signature payload MUST use `macos|desktop` (lowercase), NOT `macOS|desktop`. Connect params can use either case. See `references/openclaw-identity-injection.md` §V3 Signature Payload.

- **localStorage.setItem JSON.stringify trap**: When injecting `<script>localStorage.setItem("key", VALUE)</script>` into HTML and VALUE is a Python JSON string like `{"version": 1, ...}`, the resulting JavaScript is `localStorage.setItem("key", {"version": 1, ...})`. JavaScript treats `{"version": 1}` as an object literal and calls `.toString()` on it → stores `[object Object]` instead of JSON. **Fix**: wrap in `JSON.stringify()`: `localStorage.setItem("key", JSON.stringify({"version": 1, ...}))`. Or ensure VALUE is already a JSON string literal with surrounding quotes.

- **Restart may not pick up code changes**: When the portal process is restarted with `launchctl bootout/bootstrap`, the new process may import stale `.pyc` bytecode. **Always run `rm -rf ~/.hermes/portal/__pycache__` before restarting.** After restart, verify with `curl` against an endpoint that only exists in the new code — if the old response returns, the process didn't pick up changes. A hard kill (`pkill -9 -f "server.py"`) + `__pycache__` cleanup before bootstrap is reliable.

- **WS relay `_safe_send` — ignore disconnect errors**: When the client disconnects mid-relay (control UI 750ms timer, browser tab close), `websocket.send_text()` raises `RuntimeError: Unexpected ASGI message 'websocket.send', after sending 'websocket.close'`. This crashes the `forward_to_client()` coroutine and may leave the backend connection dangling. **Fix**: wrap all client-facing sends in a `_safe_send()` helper that catches ALL exceptions:

```python
async def _safe_send(ws, data, is_bytes=False):
    try:
        if is_bytes: await ws.send_bytes(data)
        else: await ws.send_text(data)
    except Exception: pass
```

Use `_safe_send(websocket, msg)` and `_safe_send(websocket, msg, is_bytes=True)` everywhere in `forward_to_client()`. This prevents a client disconnect from crashing the relay and ensures the backend close is propagated cleanly through the `ConnectionClosed` exception handler.

- **PYTHONDONTWRITEBYTECODE=1 prevents stale .pyc**: Always start the portal with `PYTHONDONTWRITEBYTECODE=1 python server.py`. Combined with `rm -rf __pycache__`, this guarantees the running code is the actual source file.

- **OpenClaw WS URL field — user may type token instead of URL**: The control UI's WebSocket URL input has placeholder `ws://127.0.0.1:18789`. Users unfamiliar with the architecture may paste the gateway token there. The portal then tries to connect to `ws://127.0.0.1:18789/TOKEN_STRING` → gateway returns HTTP 400. **Fix**: auto-inject the correct gateway URL into localStorage `openclaw.control.settings.v1:default` before the OpenClaw app initializes (see `references/openclaw-identity-injection.md` for the full injection script). This way the WS URL is pre-filled and the user clicks "Connect" without typing anything.\n\n- **ngrok free-tier browser warning interstitial — blocks ALL initial requests**: ngrok free tier injects a "You are about to visit" interstitial page on the first visit from a new browser session. This page intercepts EVERY request — HTML, JS, CSS, manifest, API calls — and returns ngrok's HTML instead of the portal's response. Symptoms: login page appears blank, manifest returns "Syntax error" because ngrok's HTML is not JSON, API calls fail, "no response" to button clicks.

**Root cause**: ngrok shows the interstitial BEFORE forwarding the request to the browser. The `ngrok-skip-browser-warning` mechanism requires a REQUEST header (`ngrok-skip-browser-warning: true`) — without it, ngrok returns its interstitial HTML instead of the actual response. `curl` works because it can send arbitrary headers; browsers block FORBIDDEN headers (Host, User-Agent, Origin) but `ngrok-skip-browser-warning` is NOT forbidden.

**JavaScript-side fix (fetch() API calls)**: Browsers CAN set this header via `fetch()`. Inject a global interceptor that wraps `window.fetch` to add the header to every request. This fixes ALL API calls (login, services, admin, /api/auth/me) but does NOT fix initial HTML/CSS/JS asset loads — those are `<link>` and `<script>` tags that the browser requests directly without going through JS:

```javascript
// static/js/ngrok-fix.js — include BEFORE any other JS in all HTML pages
(function() {
  const _fetch = window.fetch;
  window.fetch = function(url, options = {}) {
    options.headers = options.headers || {};
    if (options.headers instanceof Headers) {
      options.headers.set('ngrok-skip-browser-warning', 'true');
    } else {
      options.headers['ngrok-skip-browser-warning'] = 'true';
    }
    return _fetch.call(this, url, options);
  };
})();
```

Inject this script in ALL HTML pages (`login.html`, `dashboard.html`, `admin.html`, `preview.html`) as the FIRST `<script>` tag, before any page-specific JS. This ensures API calls succeed on the first visit without requiring the user to click "Visit Site".

**Initial page load still requires click-through**: The first HTML page request (e.g., `/login`) is a direct browser navigation, not a `fetch()` call → ngrok still shows the interstitial. The user must click "Visit Site" once to load the portal's first HTML page. After that, the fetch interceptor handles all subsequent API traffic. The "Visit Site" cookie persists across sessions.

Reference: `references/ngrok-browser-warning-bypass.js` — drop-in script for all HTML pages.

**Mitigation**: add the middleware anyway (it may help ngrok skip interstitials on redirects or subrequests after the initial cookie is set):

```python
@app.middleware("http")
async def add_ngrok_skip_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["ngrok-skip-browser-warning"] = "true"
    return response
```

**Critical**: all tunnel-proxy responses MUST include `Cache-Control: no-store, no-cache, must-revalidate` — ngrok (and browsers) can cache the interstitial as the manifest/JS/HTML response. Without no-cache, the user sees stale 401 errors or ngrok HTML as JSON even after clicking through.

- **Proxy response caching (natapp/ngrok may cache stale 401)**: Tunnel providers may cache HTTP responses based on URL. A 401 response for `manifest.webmanifest` during development gets cached → the browser keeps getting 401 even after the fix is deployed and cookies are set. The user clears their cache and hard-refreshes but the tunnel serves the cached 401. **Fix**: add `Cache-Control: no-store, no-cache, must-revalidate` to ALL proxy responses unconditionally. Add after the header-building loop in `proxy_request()`: `response_headers["cache-control"] = "no-store, no-cache, must-revalidate"`.

- **Debug endpoint pattern for remote auth diagnostics**: When cookie/auth issues are hard to reproduce locally (curl works but browser doesn't), add a diagnostic endpoint that simulates the full auth flow and returns every intermediate step. Template: `GET /api/debug/auth` → reads cookies, extracts token, calls `verify_token()`, returns `{cookies_received, token_source, token_found, verify_result, user}`. This confirms whether cookies actually reach the server and whether the token validates. More effective than log-grepping because it runs in the exact request context (same headers, same cookie parsing). Place before `if __name__ == \"__main__\"` block.

- **ChromaDB subprocess latency (~13s)**: Each `query_knowledge()` call starts a fresh Python subprocess that loads `sentence-transformers` + `BAAI/bge-small-zh-v1.5` model (~13s cold). This is inherent to the subprocess approach. Mitigation: send a status event before the subprocess so the frontend shows \"检索中…\" during the wait. A long-term optimization would be to keep a persistent worker process, but the subprocess approach is acceptable for infrequent queries.

- **Portal not running → "Request failed" or blank login page (DIAGNOSTIC)**: When the user reports the login page shows "Request failed" or is blank, the FIRST check is whether the portal process is alive. `pgrep -la server.py | grep portal` should return a PID. If not, ngrok/natapp is forwarding to a dead port. Common causes: (a) portal process died (crash, accidental kill), launchd didn't respawn due to port conflict from a zombie process; (b) port 9188 held by an old background process started with `&`, blocking launchd from binding. Fix: `lsof -ti :9188 | xargs kill -9` then `launchctl kickstart -k gui/$(id -u)/ai.hermes.portal`. Always verify with `curl -s -o /dev/null -w "%{http_code}" http://localhost:9188/` before debugging auth/cookies/ngrok issues.

- **natapp tunnel forwarding to wrong port (common)**: The natapp tunnel target port is configured on natapp.cn's web dashboard, NOT locally. If the tunnel forwards to `:80` but portal is on `:9188`, all traffic hits a dead port. See `references/natapp-tunnel-fix.md` for the TCP proxy pattern (Python asyncio proxy + LaunchAgent).

- **launchctl load/unload "Input/output error" on natapp**: Standard `launchctl load/unload` commands fail on natapp's plist. Use `sudo launchctl bootout gui/UID/LABEL` and `sudo launchctl bootstrap gui/UID PATH` instead.

## Reference Files

- `references/feishu-gateway-troubleshooting.md` — Feishu gateway "no response" diagnostic workflow: dual-app architecture (Hermes vs OpenClaw), log paths, WebSocket validation, restart commands, API testing through proxy
- `references/streamlit-proxy-config.md` — Streamlit baseUrlPath + launchd config (LOCAL-ONLY, not for natapp tunnels)
- `references/openclaw-identity-injection.md` — OpenClaw Ed25519 device identity localStorage structure: correct field names, base64url raw byte format, SHA-256 deviceId, JSON.stringify requirement, crypto.subtle HTTPS context
- `references/spa-proxy-monkeypatch.md` — JS injection for SPA fetch/WebSocket/XHR path rewriting
- `references/ws-diagnostics.md` — WebSocket proxy frame-level debugging workflow, close codes, symptom→root cause map
- `references/rest-sse-pattern.md` — Pure REST + SSE alternative for WS-dependent services (RAG chat example)
- `references/natapp-tunnel-fix.md` — natapp tunnel forwarding to wrong port: diagnosis + TCP proxy + LaunchAgent
- `references/dual-tunnel-ngrok.md` — natapp + ngrok simultaneous tunnels for WS support
- `templates/launchd-ngrok.plist` — macOS LaunchAgent for ngrok auto-start (port 9188)
- `templates/launchd-portal.plist` — macOS LaunchAgent template for the portal itself<｜end▁of▁thinking｜>

<｜｜DSML｜｜parameter name="file_path" string="true">references/launchd-plist.xml