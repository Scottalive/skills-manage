# OpenSRE TUI → WebSocket PTY Bridge Pattern

Embed OpenSRE's interactive TUI in a web platform (DFX dashboard, internal portal) via WebSocket + pseudo-terminal session pool.

## Architecture

```
DFX Web Platform (Browser)
    │  xterm.js (handles ANSI escape codes natively)
    │  ws://<gateway>:8081/ws/session
    ▼
┌─ opensre-agent Pod ───────────────────────┐
│                                            │
│  ┌─ tui_gateway.py ────────────────────┐  │
│  │  WS   /ws/session     实时 I/O       │  │
│  │  ┌ session pool ─────────────────┐  │  │
│  │  │ sid-1 → PTY → opensre进程     │  │  │
│  │  │ sid-2 → PTY → opensre进程     │  │  │
│  │  │ ...  (max 5, TTL 30min)       │  │  │
│  │  └───────────────────────────────┘  │  │
│  └────────────────────────────────────┘  │
│                                            │
│  receiver.py (8080) — Alertmanager webhook │
│  sleep infinity                            │
└────────────────────────────────────────────┘
```

## Why PTY (not direct LangGraph API)

| Approach | Pros | Cons |
|----------|------|------|
| **PTY bridge (recommended)** | Zero OpenSRE source changes; all TUI features work; session state naturally managed by opensre process | Output contains ANSI codes; frontend needs xterm.js |
| Direct LangGraph API | Clean output; controllable | Need to reverse-engineer OpenSRE internal StateGraph; fragile on upgrades |

## Implementation

### Gateway (tui_gateway.py)

```python
import asyncio, json, os, pty, signal, time, uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import uvicorn

app = FastAPI()
sessions = {}
MAX_SESSIONS = 5
SESSION_TTL = 1800  # 30 min

@app.websocket("/ws/session")
async def ws_session(ws: WebSocket):
    await ws.accept()
    active = {k: v for k, v in sessions.items() if v.get("ws")}
    if len(active) >= MAX_SESSIONS:
        await ws.send_json({"type": "error", "msg": "max sessions"})
        await ws.close(); return

    master_fd, slave_fd = pty.openpty()
    pid = os.fork()
    if pid == 0:  # child
        os.close(master_fd); os.setsid()
        os.dup2(slave_fd, 0); os.dup2(slave_fd, 1); os.dup2(slave_fd, 2)
        os.close(slave_fd)
        env = os.environ.copy()
        env["UV_NO_SYNC"] = "1"; env["TERM"] = "xterm-256color"
        os.chdir("/app")
        os.execve("/app/.venv/bin/opensre", ["opensre"], env)

    os.close(slave_fd)
    sid = str(uuid.uuid4())[:8]
    sessions[sid] = {"pid": pid, "master_fd": master_fd, "ws": ws, "created_at": time.time()}

    await ws.send_json({"type": "ready", "sid": sid})
    try:
        # Read PTY → WebSocket in background
        async def read_pty():
            loop = asyncio.get_event_loop()
            while sid in sessions:
                try:
                    chunk = await loop.run_in_executor(None, os.read, master_fd, 4096)
                    if not chunk: break
                    await ws.send_bytes(chunk)  # raw bytes, xterm.js renders ANSI
                except: break
        read_task = asyncio.create_task(read_pty())
        # WebSocket input → PTY
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.receive":
                if "text" in msg:
                    os.write(master_fd, (msg["text"] + "\n").encode())
        read_task.cancel()
    except WebSocketDisconnect:
        pass
    finally:
        s = sessions.pop(sid, None)
        if s:
            try: os.kill(s["pid"], signal.SIGTERM)
            except: pass
            try: os.close(s["master_fd"])
            except: pass
```

### K8s Deployment Changes

Add to opensre-agent pod command:
```yaml
command:
  - "/bin/bash"
  - "-c"
  - "python3 /scripts/patch.py && python3 /scripts/receiver.py & python3 /scripts/tui_gateway.py & exec sleep infinity"
ports:
  - containerPort: 8080  # webhook
  - containerPort: 8081  # TUI gateway
```

Expose via NodePort for internal access:
```bash
kubectl expose deploy opensre-agent -n opensre --port=8081 --target-port=8081 --name=opensre-tui --type=NodePort
```

### Frontend Integration (xterm.js)

```javascript
import { Terminal } from 'xterm';
import 'xterm/css/xterm.css';

const term = new Terminal({ rows: 30, cols: 100 });
term.open(document.getElementById('terminal'));

const ws = new WebSocket('ws://10.251.253:30081/ws/session');
ws.binaryType = 'arraybuffer';

ws.onmessage = (event) => {
  if (event.data instanceof ArrayBuffer) {
    term.write(new Uint8Array(event.data));
  } else {
    const msg = JSON.parse(event.data);
    if (msg.type === 'ready') term.write(`Session: ${msg.sid}\r\n`);
  }
};

term.onData((data) => ws.send(data));
```

## TUI Testing Methods

| Method | How | Best for |
|--------|-----|----------|
| Natural language | Type: "Pulsar backlog is 5000+, namespace opensre, investigate" | Interactive exploration |
| Reference test file | Type: "Read tests/fixtures/alert.json and investigate" | Quick smoke test |
| WebSocket pre-inject | Send command via JS after connect | Automated regression in CI |

For automated testing, CLI mode (`opensre investigate -i file.json`) is preferred over TUI.

## Session Lifecycle

```
User clicks "Open OpenSRE Console" in DFX
  → WebSocket connects → fork opensre in PTY
  → User interacts: /investigate, /status, natural language...
  → User closes tab → WebSocket disconnect → SIGTERM → cleanup
  → or 30min idle → auto-cleanup
```

Each session is an independent opensre process — no shared state, no cross-user interference. Pod restart kills all sessions (acceptable for ephemeral console use).
