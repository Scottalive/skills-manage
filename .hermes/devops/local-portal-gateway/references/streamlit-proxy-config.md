# Streamlit Behind Reverse Proxy

Streamlit needs special configuration to work behind a reverse proxy like the portal.

## Required Streamlit Flags

```bash
streamlit run app.py \
  --server.port 8501 \
  --server.headless true \
  --server.baseUrlPath /proxy/rag \
  --server.enableCORS false \
  --server.enableXsrfProtection false
```

### Why each flag matters

- **`baseUrlPath=/proxy/rag`**: Tells Streamlit it's served at this sub-path. It generates all URLs (JS bundles, WebSocket, API calls) with this prefix. Without it, Streamlit generates absolute `/`-rooted URLs that bypass the proxy.

- **`enableCORS=false`**: Disables CORS origin checking. When accessed through natapp, the browser's Origin is `https://natapp-url.cc` but Streamlit sees `http://127.0.0.1:8501`. CORS would reject this cross-origin WebSocket.

- **`enableXsrfProtection=false`**: Disables XSRF token validation which can interfere with proxy scenarios.

## Portal target_url

Set the service's `target_url` in the portal to include the baseUrlPath:

```
target_url: http://127.0.0.1:8501/proxy/rag
```

NOT `http://127.0.0.1:8501` — Streamlit will redirect `/` to `/proxy/rag/` and requests without the prefix will 404.

## Portal proxy: COMPLETE bypass for Streamlit

**Streamlit must skip ALL proxy modifications.** The proxy normally does three things to proxied HTML:
1. Path rewriting (regex on src/href)
2. JS rewriter injection (fetch/XHR/WS/EventSource monkey-patch)
3. Content-Encoding stripping

For Streamlit, NONE of these should run. Streamlit uses `baseUrlPath` to generate correct paths natively. Injecting the JS rewriter overrides its native URL handling and breaks the app. The path rewriting regex would be a no-op (Streamlit uses relative paths), but it's safest to skip entirely.

**Detection**: check `"_stcore" in html or "streamlit" in html.lower()` on the upstream text. If true, return the raw `upstream.content` unchanged — no rewriting, no injection, no Content-Encoding changes.

```python
html = upstream.text
_is_streamlit = "_stcore" in html or "streamlit" in html.lower()
if _is_streamlit:
    # Pass through raw — no modifications
    pass
else:
    # Apply path rewriting, JS rewriter injection, etc.
    ...
```

## How it works with the portal proxy

1. Browser requests `/proxy/rag/` → portal → `http://127.0.0.1:8501/proxy/rag/`
2. Streamlit returns HTML with `baseUrlPath`-aware URLs: `./static/js/index.js`
3. Portal passes through raw (no rewriting needed — paths are already relative)
4. Browser resolves relative URL to `/proxy/rag/static/js/index.js`
5. Portal proxies to `http://127.0.0.1:8501/proxy/rag/static/js/index.js`
6. Streamlit serves the file ✅

For WebSocket:
1. Streamlit JS connects to `/proxy/rag/_stcore/stream`
2. Portal WS proxy accepts → connects to `ws://127.0.0.1:8501/proxy/rag/_stcore/stream`
3. Streamlit expects this path (baseUrlPath prefix) → accepts connection
4. Bidirectional relay works ✅

## Content-Length and Content-Encoding rules (CRITICAL)

The portal proxy has two universal rules for response headers:

1. **NEVER forward `content-length`** from upstream for ANY response. Filter it at header-building:
   ```python
   if kl != "content-length": response_headers[key] = value
   ```
   uvicorn computes correct content-length from actual body bytes. Forwarding upstream content-length
   causes `RuntimeError: Response content longer/shorter than Content-Length` when body is modified
   OR when encoding changes.

2. **Strip `content-encoding` when HTML is modified** (non-Streamlit services only):
   ```python
   content = html.encode("utf-8")
   response_headers.pop("content-encoding", None)
   # Do NOT set content-length — uvicorn handles it
   ```

For Streamlit (pass-through): neither rule's body-modification branch executes, and content-length
is already stripped at header-building stage. The raw upstream content is forwarded as-is.

## launchd Configuration

```xml
<!-- ~/Library/LaunchAgents/com.hermes.rag-webui.plist -->
<key>ProgramArguments</key>
<array>
    <string>/path/to/streamlit</string>
    <string>run</string>
    <string>/path/to/app.py</string>
    <string>--server.port</string>
    <string>8501</string>
    <string>--server.headless</string>
    <string>true</string>
    <string>--server.baseUrlPath</string>
    <string>/proxy/rag</string>
    <string>--server.enableCORS</string>
    <string>false</string>
    <string>--server.enableXsrfProtection</string>
    <string>false</string>
</array>
```

## Trade-off

With `baseUrlPath` set, Streamlit is ONLY accessible through the portal (at `/proxy/rag/`). Direct access to `http://127.0.0.1:8501/` will redirect to `/proxy/rag/` which the portal must serve. If this is unacceptable, run two Streamlit instances or accept local-only RAG access.
