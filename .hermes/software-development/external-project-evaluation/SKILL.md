---
name: external-project-evaluation
description: Clone, analyze, install, configure, and benchmark external AI/infrastructure projects. Use when the user asks to "pull down and analyze", "try out", "test how it works", or "evaluate" a third-party open-source project — especially AI agents, SRE tools, or LangGraph-based frameworks.
---

# External Project Evaluation

Trigger: user asks to clone, analyze, install, or test an external open-source project (especially AI/infra tools).

## Workflow

### Phase 1: Clone + Structural Analysis
1. Clone to `~/hermes-workplace/<project>` — the user's designated workspace. Do NOT create `~/github/` or other top-level project directories.
2. Read `README.md`, `AGENTS.md` (if exists), `pyproject.toml` / `package.json`, and key config files.
3. Map the directory tree: identify core modules, test suites, deployment configs, entry points.
4. Present a structured analysis: tech stack, architecture diagram, key modules, test layers, deployment options.

### Phase 2: Install + Configure
1. Follow the project's own install instructions (`make install`, `uv sync`, `pip install`, etc.).
2. Configure the minimum viable setup — usually an `.env` file with LLM provider and API key.
3. For local LLMs: prefer Ollama provider if available; llama.cpp servers with OpenAI-compatible `/v1` endpoints can masquerade as Ollama by setting `OLLAMA_HOST=http://localhost:PORT`.
4. Run the project's health check or smoke test to verify connectivity.

### Phase 3: Benchmark / Demo
1. Pick a representative input (the project usually ships test fixtures under `tests/`).
2. Run end-to-end and observe: success/failure, output quality, timing.
3. If the user asks to compare models, re-run with different LLM providers and contrast results.
4. Report honestly — flag hallucinations, missing integrations, quality gaps.

### Phase 4: Clean Up or Persist
1. If the user explicitly asks to keep/install: ensure it's launchd-persisted if needed.
2. Otherwise: leave the cloned repo in place (user may want to revisit). Do NOT uninstall or delete unless asked.

## Pitfalls

### .env vs module-import timing (CRITICAL)
Many Python projects call `load_dotenv()` inside `main()`, but module-level constants (provider base URLs, API keys, flags) are evaluated at **import time** — before `main()` ever runs. Even if the config already uses `os.getenv("VAR", "default")`, the `.env` values won't be in `os.environ` yet. The fix is NOT to patch every constant to `os.getenv()` — it's to move `load_dotenv()` to the **top of the file, before any `app.*` imports**.

**Symptom**: curl works, direct `openai.Client` works, but the project's CLI fails with 401/403/not-found. The API key is valid but being sent to the wrong endpoint (the default, not the `.env` override).

**Fix pattern**: In every entry-point module (`__main__.py`, `main.py`, `server.py`):
1. `from dotenv import load_dotenv`
2. `load_dotenv(override=False)`
3. THEN all `from app.*` imports

Check ALL entry points — projects often have multiple (CLI, MCP server, web server, integrations wizard). Each one that imports from the project before loading `.env` will silently use defaults.

**Verification**: After fixing, use the project's own LLM client directly:
```python
from dotenv import load_dotenv; load_dotenv(override=False)
from app.config import REQUESTY_BASE_URL
assert 'deepseek' in REQUESTY_BASE_URL, f'Still using default: {REQUESTY_BASE_URL}'
```

### Provider masquerading
When a project doesn't natively support a provider (e.g., DeepSeek):
1. Check if it has an OpenAI-compatible gateway provider (like `requesty` in OpenSRE).
2. Point that provider's base URL at the target API.
3. Set the model name to what the target API expects.
4. Verify with a direct `curl` call before running the full pipeline.

### Local LLM quality gap
7B-class local models (Qwen2.5-7B, Llama-3.2) are insufficient for multi-step agent pipelines that require structured tool calling and evidence-based reasoning. They hallucinate extensively when no real data sources are connected. Always flag this gap to the user.

## Verification
After running a demo:
- [ ] Did the pipeline execute all stages without crashing?
- [ ] Was the root cause diagnosis directionally correct (even if unvalidated)?
- [ ] Did the LLM fabricate evidence that was never queried? If yes → model too weak.
- [ ] Were confidence scores appropriately conservative when data sources were missing?

## Air-Gapped / K8s Deployment

When deploying evaluated projects to air-gapped K8s clusters, see the **self-host-service-deploy** skill for full details on Docker builds, tar export/load, ConfigMap/Secret patterns, and deployment YAML templates.
