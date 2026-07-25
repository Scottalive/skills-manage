# OpenClaw Device Identity Injection

**Status: ✅ RESOLVED** (May 2026)

## The Correct localStorage Format

From OpenClaw control UI source code analysis (`assets/index-DTbgMYT2.js`):

```javascript
// Control UI validation: field names are publicKey/privateKey (NOT Pem suffix)
if(n?.version===1 && typeof n.deviceId=='string' && 
   typeof n.publicKey=='string' && typeof n.privateKey=='string')
```

**CORRECT format** (this works):
```json
{
  "version": 1,
  "deviceId": "88e5f9508f74306cb6618518b7bfd38a67839fb81965efcea02262c21552ee02",
  "publicKey": "ZHBxvL95npFL2DwPb9dP8T1dMtOMPM-lt5fDC--QtkA",
  "privateKey": "53Tk9jFSQ0tyapooaUAQLgo7KhfqqydYXXD77e1E_YM",
  "createdAtMs": 1700000000000
}
```

- `publicKey` / `privateKey`: **base64url-encoded raw 32 bytes** (NOT PEM format)
- `deviceId`: **SHA-256(raw public key) → hex string** (64 hex chars)
- `version`: must be `1`
- `createdAtMs`: epoch milliseconds

## How to Generate

```python
import json, base64, hashlib
from cryptography.hazmat.primitives import serialization
from pathlib import Path

device_file = Path.home() / ".openclaw" / "identity" / "device.json"
data = json.loads(device_file.read_text())
key = serialization.load_pem_private_key(data["privateKeyPem"].encode(), password=None)

private_bytes = key.private_bytes_raw()      # 32 bytes
public_bytes = key.public_key().public_bytes_raw()  # 32 bytes
device_id = hashlib.sha256(public_bytes).hexdigest()

identity = {
    "version": 1,
    "deviceId": device_id,
    "publicKey": base64.urlsafe_b64encode(public_bytes).rstrip(b'=').decode(),
    "privateKey": base64.urlsafe_b64encode(private_bytes).rstrip(b'=').decode(),
    "createdAtMs": 1700000000000
}
```

## The Trick That Makes It Work

The portal must inject this identity via `<script>` in the proxied OpenClaw HTML page:

```javascript
localStorage.setItem("openclaw-device-identity-v1", JSON.stringify({...}))
```

**CRITICAL**: `JSON.stringify()` is mandatory. Without it, `localStorage.setItem()` calls `.toString()` on the JS object → stores `[object Object]` instead of valid JSON.

## Server-Side Challenge Handling (⚠️ ANTI-PATTERN — breaks control UI)

**⚠️ DO NOT use this approach when the actual OpenClaw browser control UI is the client.** Server-side challenge handling causes the control UI's state machine to fail: the UI opens a WebSocket expecting a `connect.challenge`, but receives `hello-ok` instead (because the portal already completed the handshake). The UI then either disconnects or sends a second `connect` message → double-handshake → gateway rejects.

**When server-side signing IS acceptable**: only when the client is a raw WebSocket connection (Python test, custom client) that doesn't implement the OpenClaw challenge-response protocol itself. Never use with the control UI.

**Correct approach for OpenClaw control UI → pure transparent relay**: see §"Transparent Relay (Preferred for Control UI)" below.

The historical server-side implementation is documented below for reference (useful for custom WS clients, not the control UI):

When the browser-based control UI fails to auto-sign (e.g., `crypto.subtle` unavailable, CSP blocking), the portal CAN handle the challenge-response transparently — but this ONLY works for non-UI clients. This approach intercepts the gateway's `connect.challenge` in the WS relay, signs server-side, and forwards only post-auth frames to the client.

**The portal's `_handle_oc_challenge(backend, challenge_msg, _log)` must:**

1. Accept the already-received challenge frame (do NOT call `backend.recv()` again)
2. Build the V3 signature payload with **lowercased** platform/deviceFamily
3. Sign with the Ed25519 private key from `device.json`
4. Send a `type: "req", method: "connect"` message to the backend
5. Wait for the post-auth response (welcome/state event)
6. Return that response to the relay loop for forwarding to client

**Critical: suppress client connect messages after server-side handshake**. The OpenClaw control UI auto-sends its own connect message ~750ms after WS open. The relay's `forward_to_backend()` must check a `challenge_done` flag and skip any client frames where `type == "connect"` or `method == "connect"`.

### V3 Signature Payload — THE NORMALIZATION PITFALL

The gateway's `normalizeDeviceMetadataForAuth()` **lowercases and trims** platform/deviceFamily values before building the verification payload. YOUR signature payload MUST use the normalized values:

```
v3|{deviceId}|{clientId}|{clientMode}|{role}|{scopes}|{signedAtMs}|{token}|{nonce}|{platform_lowercase}|{deviceFamily_lowercase}
```

**WRONG**: `...|macOS|desktop` → verification payload uses `macos|desktop` → signature mismatch ❌  
**CORRECT**: `...|macos|desktop` → matches normalized payload ✅

```python
# CORRECT V3 signature payload (platform/deviceFamily MUST be lowercase)
gateway_token = "EbGU_IYDK4ozlBhnySG08V5K4C2CS6E_mcir8_0N0To"
sign_payload = f"v3|{computed_did}|openclaw-control-ui|webchat|operator|{scopes_csv}|{now_ms}|{gateway_token}|{nonce}|macos|desktop"

signature = key.sign(sign_payload.encode())
sig_b64 = base64.urlsafe_b64encode(signature).rstrip(b'=').decode()
```

The connect request params CAN use any case (`"platform": "macOS"` is fine) — the gateway normalizes during verification. Only the signature payload must match the normalized form.

### Gateway Token in Signature Payload

When the gateway runs with `--auth token`, the token MUST be included in both:
1. The V3 signature payload (field 7: `|<token>|`)
2. The connect request params: `"auth": {"token": "EbGU_IYD..."}`

The gateway's `resolveSignatureToken()` extracts `connectParams.auth?.token`. Omitting the token from the signature payload → `DEVICE_AUTH_SIGNATURE_INVALID`.

### Pairing State — "device identity changed and must be re-approved"

After successful signature verification, the gateway may reject with `NOT_PAIRED / PAIRING_REQUIRED` if the device's metadata changed since the last approved pairing. The pairing state is PERSISTENT (survives gateway restart). Device metadata includes: `deviceId`, `publicKey`, `platform`, `deviceFamily`, `clientId`, `clientMode`, `role`, `scopes`.

**Clear pairing state**: find and delete/clear the device pairing files. The pairing data is stored via `device-pairing-DvXRUAsF.js` which uses `readDurableJsonFile`/`writeJsonAtomic` — look in `~/.openclaw/` for JSON files containing the device ID or request ID. Common locations:
- `~/.openclaw/nodes/paired.json`
- `~/.openclaw/nodes/pending.json`
- Device pairing state directory (check `resolvePairingPaths(baseDir, "devices")` in source)

After clearing, restart the gateway and reconnect. The device will be treated as a new pairing request.

### Full connect request (V3, with auth token)

### Reference: _handle_oc_challenge Implementation

This function is called from the WS relay's `forward_to_client()` loop when the first backend frame is received:

```python
async def _handle_oc_challenge(backend, challenge_msg: str, _log):
    """Sign a connect.challenge received from backend, send response.
    challenge_msg: the raw JSON challenge frame already received.
    Does NOT call backend.recv() — caller already consumed the challenge frame.
    Returns the next backend frame (welcome/state/event) or None if failed."""
    import json, base64, hashlib

    try:
        data = json.loads(challenge_msg)
    except json.JSONDecodeError:
        return challenge_msg  # Not a challenge, forward as-is

    event = data.get("event", "")
    if event != "connect.challenge":
        return challenge_msg  # Not a challenge, forward as-is

    nonce = data["payload"]["nonce"]
    ts = data["payload"]["ts"]

    key, device_id = _get_oc_device_key()
    if key is None:
        _log.error("[WS:openclaw] No device key to sign challenge")
        return None

    public_bytes = key.public_key().public_bytes_raw()
    computed_did = hashlib.sha256(public_bytes).hexdigest()

    # V3 payload with LOWERCASED platform/deviceFamily
    gateway_token = "EbGU_IYDK4ozlBhnySG08V5K4C2CS6E_mcir8_0N0To"
    now_ms = int(ts)
    scopes = "operator.admin,operator.read,operator.write,operator.approvals,operator.pairing"
    sign_payload = f"v3|{computed_did}|openclaw-control-ui|webchat|operator|{scopes}|{now_ms}|{gateway_token}|{nonce}|macos|desktop"

    signature = key.sign(sign_payload.encode())
    sig_b64 = base64.urlsafe_b64encode(signature).rstrip(b'=').decode()

    connect_resp = json.dumps({
        "type": "req", "id": "hermes-portal-1", "method": "connect",
        "params": {
            "minProtocol": 3, "maxProtocol": 3,
            "client": {
                "id": "openclaw-control-ui", "version": "control-ui",
                "mode": "webchat", "platform": "macOS",
                "deviceFamily": "desktop",
                "instanceId": f"hermes-portal-{computed_did[:8]}",
            },
            "role": "operator",
            "scopes": ["operator.admin","operator.read","operator.write","operator.approvals","operator.pairing"],
            "device": {
                "id": computed_did,
                "publicKey": base64.urlsafe_b64encode(public_bytes).rstrip(b'=').decode(),
                "signature": sig_b64,
                "signedAt": now_ms,
                "nonce": nonce,
            },
            "caps": ["tool-events"],
            "auth": {"token": gateway_token},
        }
    })

    await backend.send(connect_resp)

    # Receive post-auth response (welcome/state event)
    try:
        next_msg = await asyncio.wait_for(backend.recv(), timeout=5)
        return next_msg
    except asyncio.TimeoutError:
        return None
```

**Integration in WS relay** (`forward_to_client` in `proxy_websocket_with_path`):

**⚠️ CRITICAL — `challenge_done` MUST be set BEFORE `await`**: The `forward_to_backend()` coroutine runs concurrently in `asyncio.gather`. The OpenClaw control UI auto-sends its connect message ~750ms after WebSocket open. If `challenge_done` is set AFTER `await _handle_oc_challenge(...)`, the client's connect message arrives during the async operation and gets forwarded to the backend → double-handshake → gateway rejects. The fix: set `challenge_done = True` IMMEDIATELY upon detecting a challenge, before any `await`:

```python
# After receiving first backend frame:
if service_name == "openclaw" and isinstance(msg, str):
    challenge_done = True  # ⚠️ MUST be set BEFORE await — blocks concurrent client connect
    post_auth = await _handle_oc_challenge(backend, msg, _log)
    if post_auth is None:
        await websocket.close(code=4000)
        return
    if isinstance(post_auth, str):
        await websocket.send_text(post_auth)
    continue  # Resume normal relay
```

**Why this matters**: Without the early `challenge_done`, the log shows `CLIENT DISCONNECT code=1001` followed by `RuntimeError: Unexpected ASGI message 'websocket.send', after sending 'websocket.close'` — the client disconnected because its auto-connect timer fired mid-handshake, gateway saw a second connect after authentication, closed with 1008, and the relay tried to send to an already-closed WebSocket.

**Client connect suppression** (`forward_to_backend`):

```python
challenge_done = False  # Set before relay starts

# In forward_to_backend, when client sends first frame:
if challenge_done:
    cdata = json.loads(txt)
    ctype = cdata.get("type", cdata.get("method", ""))
    if ctype in ("connect", "reset"):
        _log.info(f"Skipping client {ctype} — handshake handled by portal")
        continue  # Do NOT forward to backend
```
## ⚠️ Safari Web Crypto Ed25519 Limitation (May 2026)

**Safari cannot export or import Ed25519 private keys as raw bytes.** This is a fundamental browser limitation:

```javascript
const kp = await crypto.subtle.generateKey('Ed25519', true, ['sign','verify']);
await crypto.subtle.exportKey('raw', kp.privateKey);   // ❌ "The key is not of the expected type"
await crypto.subtle.importKey('raw', bytes, 'Ed25519', false, ['sign']);  // ❌ "Cannot create a key using the specified key usages"
await crypto.subtle.exportKey('pkcs8', kp.privateKey);  // ✅ OK
await crypto.subtle.importKey('pkcs8', pkcs8Bytes, 'Ed25519', false, ['sign']);  // ✅ OK
```

**Impact on OpenClaw control UI**:
- The control UI stores device identity with `privateKey` as raw base64url bytes
- On page load, it tries `importKey('raw', ...)` → fails silently on Safari
- Control UI cannot sign `connect.challenge` → connection fails with no error
- Even direct `http://127.0.0.1:18789/` access generates identity IN-MEMORY (key exists in JS context), but `exportKey('raw', ...)` still fails when persisting → identity is never stored → next page load has no key

**Only viable approach on Safari**: server-side challenge handling in the portal (see §"Server-Side Challenge Handling" below). The OpenClaw control UI will receive post-auth events and may function, but its own challenge handling is non-functional.

## Transparent Relay (PREFERRED for Chrome/Firefox — BROKEN on Safari)

**This is the correct approach for proxying the OpenClaw browser control UI through the portal.**

The portal's WS relay MUST NOT intercept or handle any messages. All frames (including `connect.challenge`) are forwarded transparently in both directions. The OpenClaw control UI reads device identity from localStorage and handles the challenge-response itself using `crypto.subtle.sign("Ed25519", ...)`.

### Requirements for transparent relay to work

1. **Device identity in localStorage** — injected via `<script>` before page load (see §The Correct localStorage Format above)
2. **Gateway URL auto-configured** — injected into `openclaw.control.settings.v1:default` (see §Gateway URL Auto-Configuration above)
3. **HTTPS context** — `crypto.subtle` requires HTTPS (ngrok provides this) or localhost
4. **Pure transparent WS relay** — no message interception, no `challenge_done` flag, no connect suppression
5. **OpenClaw proxy path is PUBLIC** (no portal auth) — the gateway handles its own auth

### Portal code for transparent relay

The WS relay loop (`forward_to_client`) should be a simple forward with NO special handling for OpenClaw:

```python
async def forward_to_client():
    nonlocal backend_first_frame
    try:
        while True:
            msg = await backend.recv()
            if backend_first_frame:
                _log.info(f"BACKEND FIRST FRAME: {preview}")
                backend_first_frame = False
            if isinstance(msg, str):
                await websocket.send_text(msg)
            else:
                await websocket.send_bytes(msg)
    except websockets.exceptions.ConnectionClosed as ex:
        # Propagate close to client
        await websocket.close(code=ex.code or 1000)
```

**No `challenge_done` flag, no `_handle_oc_challenge()` call, no connect suppression.** The `forward_to_backend()` forwards ALL client frames without filtering.

### Making OpenClaw public (no portal login)

The portal's proxy routes should skip auth for OpenClaw:

```python
@app.api_route("/proxy/{service_name}/{path:path}", ...)
async def proxy_with_path(service_name, path, request, user=Depends(get_current_user)):
    if service_name == "openclaw":
        user = {"email": "anonymous", "is_admin": False}  # Skip portal auth
    # ... rest of auth logic
```

Same for the WS endpoint:

```python
@app.websocket("/proxy/{service_name}/{path:path}")
async def proxy_websocket_with_path(websocket, service_name, path):
    if service_name == "openclaw":
        user = {"email": "anonymous", "is_admin": False}
    else:
        user = await _get_service_auth(websocket)
    # ...
```

### Why this works

1. Browser loads page from `https://ngrok-url/proxy/openclaw/` (no login required)
2. Injected `<script>` sets localStorage with device identity + gateway URL
3. OpenClaw app initializes, reads settings, opens WebSocket to gateway URL
4. Gateway sends `connect.challenge` → portal relays to browser
5. Browser signs with `crypto.subtle.sign("Ed25519", ...)` → sends `connect.response` → portal relays to gateway
6. Gateway verifies → sends `hello-ok` → portal relays to browser
7. Connection established, application events flow bidirectionally

The control UI uses `crypto.subtle.sign("Ed25519", ...)` which is only available in secure contexts:
- ✅ HTTPS (ngrok tunnel)
- ✅ localhost
- ❌ Plain HTTP to remote IP

ngrok provides HTTPS, so this is satisfied automatically.

### OpenClaw Connect Protocol (V3, from source)

The connect message the browser SHOULD send (but doesn't):
```json
{
  "type": "connect",
  "minProtocol": 3,
  "maxProtocol": 3,
  "client": {"id": "...", "platform": "...", "mode": "backend"},
  "caps": [],
  "auth": {"token": "EbGU_IYDK4ozlBhnySG08V5K4C2CS6E_mcir8_0N0To"},
  "role": "operator.admin",
  "scopes": [],
  "device": {
    "id": "88e5f9508f...",
    "publicKey": "ZHBxvL...",
    "signature": "<base64url Ed25519 signature of pipe-delimited payload>",
    "signedAt": 1778112240000,
    "nonce": "f9411a1b-..."
  }
}
```

Signing payload format:
```
v3|deviceId|clientId|clientMode|role|scopes|signedAtMs|token|nonce|platform|deviceFamily
```

## Generating Identity from device.json

```python
import json, base64
from cryptography.hazmat.primitives import serialization

with open('.openclaw/identity/device.json') as f:
    device = json.load(f)

private_key = serialization.load_pem_private_key(
    device['privateKeyPem'].encode(), password=None
)
public_key = private_key.public_key()

# Option A: base64url format (for control UI v1)
private_bytes = private_key.private_bytes_raw()
public_bytes = public_key.public_bytes_raw()
private_b64url = base64.urlsafe_b64encode(private_bytes).rstrip(b'=').decode()
public_b64url = base64.urlsafe_b64encode(public_bytes).rstrip(b'=').decode()

# Option B: PEM format (for gateway client)
private_pem = private_key.private_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption()
).decode()
public_pem = public_key.public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo
).decode()
```

## Gateway Token MUST Be in Settings

**The `token` field in `openclaw.control.settings.v1:default` must contain the gateway token**, NOT be empty. When the gateway runs with `--auth token`, the control UI reads this token and passes it in the WS connect request's `auth.token` field. Without it:

- Direct localhost access: shows "unauthorized: gateway token missing"
- Via proxy: connect.challenge is received, but the connect request lacks auth → gateway rejects → "disconnected (1000): no reason"

**Correct injection:**
```javascript
localStorage.setItem("openclaw.control.settings.v1:default", JSON.stringify({
    gatewayUrl: gw,
    token: "EbGU_IYDK4ozlBhnySG08V5K4C2CS6E_mcir8_0N0To",  // ⚠️ NOT empty
    theme: "dark",
    themeMode: "system"
}));
```

**Also set the fallback bare key** (control UI reads this if `:default` not found):
```javascript
var ex = JSON.parse(localStorage.getItem("openclaw.control.settings.v1") || "{}");
ex.gatewayUrl = gw;
ex.token = "EbGU_IYDK4ozlBhnySG08V5K4C2CS6E_mcir8_0N0To";
localStorage.setItem("openclaw.control.settings.v1", JSON.stringify(ex));
```

The control UI reads its WebSocket URL from `openclaw.control.settings.v1:default` (key constructed by normalizing the gateway URL and prepending `openclaw.control.settings.v1:`). The portal must inject this alongside the device identity so the user doesn't have to type anything:

```javascript
// Full injection script — both identity AND settings
(function(){
  // Device identity
  localStorage.setItem("openclaw-device-identity-v1", JSON.stringify({
    "version": 1,
    "deviceId": "88e5f9508f...",
    "publicKey": "ZHBxvL...",
    "privateKey": "53Tk9j...",
    "createdAtMs": 1700000000000
  }));
  // Gateway URL — use same origin via WSS to portal proxy
  var gw = "wss://" + location.host + "/proxy/openclaw";
  localStorage.setItem("openclaw.control.settings.v1:default", JSON.stringify({
    gatewayUrl: gw, token: "", theme: "dark", themeMode: "system"
  }));
  // Fallback bare key (control UI reads this if :default not found)
  try {
    var ex = JSON.parse(localStorage.getItem("openclaw.control.settings.v1") || "{}");
    ex.gatewayUrl = gw;
    localStorage.setItem("openclaw.control.settings.v1", JSON.stringify(ex));
  } catch(e) {}
})();
```

The gateway URL is constructed dynamically from `location.host` — no hardcoded ngrok domain. This survives tunnel domain changes.

After injection, the OpenClaw page loads with the WS URL input pre-filled. The user clicks "Connect" and the browser:
1. Reads device identity from localStorage → builds Ed25519 keypair
2. Opens `wss://ngrok-url/proxy/openclaw` → portal WS proxy → local gateway
3. Gateway sends `connect.challenge` → browser signs with `crypto.subtle.sign("Ed25519", ...)` → sends `connect.response`
4. Gateway verifies → connection established

## JSON.stringify is REQUIRED

When injecting into `<script>localStorage.setItem("key", VALUE)</script>`, if VALUE is a JSON object literal like `{"version": 1, ...}`, JavaScript's `localStorage.setItem()` calls `.toString()` on it → `[object Object]`.

**Correct**: `localStorage.setItem("key", JSON.stringify({"version": 1, ...}))`

**Also correct**: `localStorage.setItem("key", '{"version": 1, ...}')` (if VALUE is already a JSON string)

The Python injection must produce the JSON.stringify variant OR embed a pre-escaped JSON string.
