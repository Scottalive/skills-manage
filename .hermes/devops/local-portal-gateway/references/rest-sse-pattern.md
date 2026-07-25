# REST + SSE Pattern for WebSocket-Dependent Services

When a service uses WebSocket (Streamlit, real-time dashboards) and the tunnel (natapp free) doesn't support WS, replace the WebSocket-dependent frontend with a pure REST API + SSE streaming approach.

## When to Use

- The internal service requires WebSocket (Streamlit, Socket.io, custom WS protocols)
- The tunnel (natapp free, some corporate proxies) blocks or drops WebSocket upgrades
- Adding a second tunnel (ngrok) is undesirable or not feasible
- The service's core functionality can be exposed via REST calls

## Architecture Pattern

```
Browser → Portal /app/{name} (static HTML + JS)
  ↓ POST /api/{name}/query (SSE streaming)
Portal → subprocess or HTTP call → internal service backend
  ↓ response
Portal → SSE stream → Browser (real-time token display)
```

## RAG Example (Streamlit → REST)

Streamlit's RAG chat UI uses WebSocket at `/_stcore/stream` for real-time token streaming. The REST alternative:

### Backend (portal server.py)

**Key pattern: put slow operations (subprocess, LLM inference) INSIDE the async generator, and yield status/padding events BEFORE awaiting them.** This gives the client immediate feedback during the ~13s ChromaDB model-loading delay.

```python
@app.post("/api/rag/query")
async def api_rag_query(body: RAGQueryRequest, user: dict = Depends(require_auth)):
    async def generate():
        # 1. Padding to force proxy/tunnel buffers to flush immediately
        #    (natapp/ngrok may buffer SSE until enough data accumulates)
        yield ": padding\n" * 10
        yield f"data: {json.dumps({'type': 'status', 'message': '检索知识库中…'})}\\n\\n"

        # 2. Retrieve docs via subprocess (system Python has chromadb)
        #    THIS IS SLOW (~13s cold start for sentence-transformers)
        proc = await asyncio.create_subprocess_exec(
            SYSTEM_PYTHON, "-c", f"""
import sys; sys.path.insert(0, '{HERMES_DIR}')
from rag_engine import query_knowledge
docs = query_knowledge({json.dumps(body.question)}, top_k={body.top_k})
print(json.dumps(docs, ensure_ascii=False))
""", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=90)
        if proc.returncode != 0:
            yield f"data: {json.dumps({'type': 'error', 'message': f'检索失败: {stderr.decode()[:300]}'})}\\n\\n"
            return
        docs = json.loads(stdout.decode())

        # 3. Send retrieved docs to frontend
        yield f"data: {json.dumps({'type': 'docs', 'docs': [...]})}\\n\\n"

        # 4. Build context + prompt
        context = "\\n\\n".join(f"[{d['source']}]\\n{d['text']}" for d in docs)
        prompt = f"<|im_start|>system\\n...\\n{context}<|im_end|>\\n..."

        yield f"data: {json.dumps({'type': 'status', 'message': '生成回答中…'})}\\n\\n"

        # 5. Stream LLM response (force IPv4 — llama-server is IPv4-only)
        async with httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(local_address=\"0.0.0.0\"),
            timeout=120
        ) as client:
            async with client.stream("POST", "http://127.0.0.1:8080/v1/completions",
                                     json={"prompt": prompt, "stream": True, ...}) as resp:
                if resp.status_code != 200:
                    yield f"data: {json.dumps({'type': 'error', ...})}\\n\\n"
                    return
                async for line in resp.aiter_lines():
                    if line.startswith("data: "):
                        chunk = json.loads(line[6:])
                        yield f"data: {json.dumps({'type': 'token', 'content': chunk_text})}\\n\\n"
        yield f"data: {json.dumps({'type': 'done'})}\\n\\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
```

### Frontend (static HTML + vanilla JS)

```javascript
const resp = await fetch('/api/rag/query', {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ question })
});
const reader = resp.body.getReader();
while (true) {
    const { done, value } = await reader.read();
    // Parse SSE lines: "data: {...}\n\n"
    for (const line of buffer.split('\n')) {
        if (!line.startsWith('data: ')) continue;
        const data = JSON.parse(line.slice(6));
        if (data.type === 'status') showStatus(data.message);  // "检索知识库中…", "生成回答中…"
        if (data.type === 'token') displayStream(data.content);
        if (data.type === 'done') finishStream();
        if (data.type === 'docs') showRetrievedDocs(data.docs);
        if (data.type === 'error') showError(data.message);
    }
}
```

Status events provide user-visible feedback during long operations (model loading, document retrieval). The frontend should display these inline (e.g., replace the typing dots with the status message) rather than leaving the user staring at a blank loading indicator.

### venv Dependency Gap (subprocess workaround)

Portal runs in its own venv (`~/.hermes/hermes-agent/venv/`). venv often lacks heavy deps (chromadb, torch, sentence-transformers). Use subprocess to call the system Python which has them:

```python
proc = await asyncio.create_subprocess_exec(
    SYSTEM_PYTHON,  # /Library/Frameworks/Python.framework/Versions/3.13/bin/python3
    "-c", inline_script,
    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
)
stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
```

## Key Advantages

- Zero WebSocket dependency — works through any HTTP tunnel/proxy
- SSE (`text/event-stream`) is standard HTTP, universally supported
- Frontend is a single static HTML file — no build step, no framework
- Backend can use subprocess to bridge venv dependency gaps
- Full access to session auth (cookies, tokens) since it's same-origin

## Pitfalls

- **SSE streaming can hang if the upstream LLM takes >30s for first token.** Set generous timeouts (90s for subprocess, 120s for LLM). Always yield padding `: padding\n` × 10 before any await — this forces proxy/tunnel buffers (natapp, ngrok, corporate proxies) to flush immediately rather than buffering until the full response completes.
- **Do NOT await the slow operation BEFORE entering the generator.** If you await the subprocess/LLM call in the endpoint function and only call `generate()` afterward, the client sees a blank 13-second gap with zero data. Put ALL awaits INSIDE the generator and yield status events before each slow step.
- **The subprocess approach adds overhead (~13s cold start) for ChromaDB import + sentence-transformers model loading on first call.** Subsequent calls are faster (~3-5s for incremental queries). Consider keeping a long-running worker process if query volume demands it, but for single-user portals the subprocess-per-request approach is acceptable.
- **Always yield an error SSE event (not just raise HTTPException) inside the generator.** Once streaming has started, HTTP status codes can't change — errors must be communicated via SSE data events with `type: 'error'`.
- **httpx IPv6 default on macOS → LLM 502**: `httpx.AsyncClient` defaults to IPv6, but llama-server on `127.0.0.1:8080` is IPv4-only. Use `transport=httpx.AsyncHTTPTransport(local_address=\"0.0.0.0\")` to force IPv4. **Do NOT** pass `local_address` directly to `AsyncClient()` — it's an `AsyncHTTPTransport` parameter only. Symptom: SSE stream shows `{\"type\": \"error\", \"message\": \"LLM error: 502\"}` after successful document retrieval.\n\n- Don't use `asyncio.to_thread()` for ChromaDB calls from venv — the dependency is simply absent. Subprocess is the only reliable path.
