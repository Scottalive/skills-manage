# WebSocket Proxy Diagnostics

Systematic WS debugging workflow when proxying WebSocket through the portal.

## Tier 1: HTTP layer confirmation

```bash
# Confirm WS upgrade works
curl -v -H "Connection: Upgrade" -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" \
  -H "Sec-WebSocket-Version: 13" \
  "http://127.0.0.1:9188/proxy/svc_name?token=..."
# Expect: 101 Switching Protocols
```

If 101 received → problem is at the WS frame layer, not HTTP. Stop staring at HTTP headers.

## Tier 2: Frame-level logging (portal instrumentation)

Add framed logging to the WS proxy handler in `server.py`. Key log points:

```python
_log.info(f"[WS:{service_name}] ✔ ACCEPTED (101 sent to client)")
_log.info(f"[WS:{service_name}] ⏳ connecting to backend -> {target_ws_url}")
_log.info(f"[WS:{service_name}] ✔ BACKEND CONNECTED, starting relay")

# First frame from client
_log.info(f"[WS:{service_name}] ← CLIENT FIRST FRAME ({len(txt)} chars): {txt[:300]}")

# First frame from backend
_log.info(f"[WS:{service_name}] → BACKEND FIRST FRAME: {preview}")

# Close events — CRITICAL diagnostic
_log.info(f"[WS:{service_name}] ✗ BACKEND CLOSED code={ex.code} reason={ex.reason!r}")
_log.info(f"[WS:{service_name}] ✗ CLIENT DISCONNECT code={code}")
```

## Tier 3: Close code interpretation

| Close code | Meaning | Action |
|---|---|---|
| 1000 | Normal closure (timeout, client disconnect) | **Check context**: (A) idle timeout (no session active, reconnect expected — NOT an error); (B) **OpenClaw challenge-response failed: private key not injected**. If `✗ BACKEND CLOSED code=1000` appears right after `✔ BACKEND CONNECTED` with NO `← CLIENT FIRST FRAME`, the browser can't sign the challenge → gateway closes. Check `window.openclawPrivateKeyHex` in page source. |
| 1006 | Abnormal closure (connection dropped) | Network issue — tunnel dropped, proxy crash, backend crash. |
| 1008 | Policy violation | Protocol mismatch. Often means the backend received an unexpected message format. |
| 1011 | Server error | Backend crashed or hit an internal error. Check backend logs. |
| 4000 | Custom (portal: connection failed) | Portal couldn't connect to backend or backend rejected. |
| 4001 | Custom (portal: auth required) | Portal WS auth check failed. Token missing or invalid. |
| 4004 | Custom (portal: service not found) | Service name doesn't match any configured service. |

## Symptom → Root Cause Map

### OpenClaw: BACKEND CLOSED code=1000, no CLIENT FIRST FRAME

**ROOT CAUSE: Ed25519 private key not injected into the page.** Gateway sends challenge after 101 connect; browser JS must sign with private key. Without `window.openclawPrivateKeyHex`, no response → gateway times out → closes 1000.

**Diagnostic:** portal error log: `[WS:openclaw] ✔ BACKEND CONNECTED` then immediately `✗ BACKEND CLOSED code=1000` with NO `← CLIENT FIRST FRAME` in between. Verify: `curl ... | grep openclawPrivateKeyHex` returns empty.

**Fix:** Inject `window.openclawPrivateKeyHex` + `window.openclawDeviceId` from `~/.openclaw/identity/device.json` before module scripts. See SKILL.md pitfall: "OpenClaw Ed25519 challenge-response".

### "WebSocket failed" in console, but WS shows 101 and challenge received

**ROOT CAUSE: Normal idle-timeout behavior.** OpenClaw gateway sends `connect.challenge` → waits for `connect.response` → no session active → closes with code=1000 → browser reconnects. This cycle creates console noise but is NOT a failure.

**Fix:** Connect a session to the gateway (paste agent URL) to complete the challenge-response. Or ignore — the page renders fine without a connected session.

### Backend closed code=1008 reason='invalid request frame'

**ROOT CAUSE:** Client sent a message the backend doesn't understand. Common causes:
- Client sent malformed JSON
- Client used wrong protocol version
- Client didn't complete the challenge-response handshake before sending other messages

### Client sends first frame, backend never responds

**ROOT CAUSE:** Relay is broken in one direction. Check:
- `forward_to_backend()` is sending the message (add debug log after `await backend.send()`)
- Backend logs show the message was received

### Client never sends first frame (no ← CLIENT FIRST FRAME logged)

**ROOT CAUSE:** The browser's JavaScript isn't initiating the protocol. Common causes:
- Page isn't fully loaded (JS error, missing dependency)
- The proxy's injected WebSocket monkeypatcher broke the WS URL
- The page's WebSocket constructor call was intercepted but the URL rewrite resulted in a broken endpoint
- The challenge event reached the browser but the JS handler isn't running (CORS, CSP, or iframe restriction)

**Check:** DevTools → Console for JS errors. Try: `ws = new WebSocket('wss://...')` in console to manually test the relay.

## Instrumentation template

Full framed logging for `proxy_websocket_with_path()` in `server.py`:

```python
async def forward_to_backend():
    nonlocal client_first_frame
    try:
        while True:
            data = await websocket.receive()
            if data["type"] == "websocket.receive":
                if "text" in data:
                    txt = data["text"]
                    if client_first_frame:
                        _log.info(f"[WS:{service_name}] ← CLIENT FIRST FRAME ({len(txt)} chars): {txt[:300]}")
                        client_first_frame = False
                    await backend.send(txt)
                elif "bytes" in data:
                    b = data["bytes"]
                    if client_first_frame:
                        _log.info(f"[WS:{service_name}] ← CLIENT FIRST FRAME (binary, {len(b)} bytes)")
                        client_first_frame = False
                    await backend.send(b)
            elif data["type"] == "websocket.disconnect":
                code = data.get("code", "?")
                _log.info(f"[WS:{service_name}] ✗ CLIENT DISCONNECT code={code}")
                break
    except WebSocketDisconnect:
        _log.info(f"[WS:{service_name}] ✗ CLIENT WebSocketDisconnect")
        pass

async def forward_to_client():
    nonlocal backend_first_frame
    try:
        while True:
            msg = await backend.recv()
            if backend_first_frame:
                preview = msg[:300] if isinstance(msg, str) else f"<binary {len(msg)} bytes>"
                _log.info(f"[WS:{service_name}] → BACKEND FIRST FRAME: {preview}")
                backend_first_frame = False
            if isinstance(msg, str):
                await websocket.send_text(msg)
            else:
                await websocket.send_bytes(msg)
    except websockets.exceptions.ConnectionClosed as ex:
        _log.info(f"[WS:{service_name}] ✗ BACKEND CLOSED code={ex.code} reason={ex.reason!r}")
        try:
            await websocket.close(code=ex.code or 1000)
        except Exception:
            pass
```

**Remove this instrumentation after debugging** — the `nonlocal` variables and per-frame logging add overhead.
