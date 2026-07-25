# OpenSRE Evaluation Results (2026-05-09)

## Project Summary
- **Repo**: https://github.com/Tracer-Cloud/OpenSRE
- **Version**: 2026.4.5 (Apache 2.0, Python >=3.12)
- **What it does**: AI SRE Agent — automated incident investigation & root cause analysis via LangGraph multi-node pipeline with 60+ tools.
- **Key deps**: langgraph, langchain, openai, anthropic, boto3, kubernetes, fastapi, pydantic

## Architecture
- 14-node LangGraph StateGraph pipeline
- Two modes: Investigation (alert→extract→plan→investigate→diagnose→publish) and Chat
- 60+ tools across observability, K8s, databases, message queues, incident mgmt, CI/CD
- 36 integrations supported (all env-var or local-store configured)
- Chaos engineering lab (Chaos Mesh + kind + Datadog)
- Synthetic RCA tests with mock backends (no real cloud needed)
- Deployment: LangGraph Platform (official), Railway (self-hosted), local CLI

## Configuration Notes

### LLM Provider Setup
| Provider | How to Configure |
|----------|-----------------|
| Ollama (local) | `LLM_PROVIDER=ollama`, `OLLAMA_HOST=http://localhost:8080`, `OLLAMA_MODEL=active.gguf` |
| DeepSeek (cloud) | Use `requesty` gateway: `LLM_PROVIDER=requesty`, `REQUESTY_BASE_URL=https://api.deepseek.com/v1`, `REQUESTY_API_KEY=sk-...`, `REQUESTY_REASONING_MODEL=deepseek-v4-pro`, `REQUESTY_TOOLCALL_MODEL=deepseek-v4-pro` |

### Critical Bug: load_dotenv() ordering (FIXED 2026-05-10)
**Symptom**: `opensre investigate` fails with `PermissionDeniedError: 403 Invalid authorization token`, but `curl` to the same endpoint with the same key works fine.

**Root cause**: `app/config.py` was already patched to `os.getenv("REQUESTY_BASE_URL", "https://router.requesty.ai/v1")` (2026-05-09). However, `load_dotenv()` was called inside `main()` — AFTER all `app.*` imports had already evaluated the config constants. So `os.getenv("REQUESTY_BASE_URL")` returned empty, and the default `https://router.requesty.ai/v1` was used. The DeepSeek API key was being sent to the Requesty router, which returned 403.

**Fix applied**: Moved `load_dotenv(override=False)` to the top of each entry-point module, BEFORE any `from app.*` imports. Files changed:
- `app/cli/__main__.py` — CLI entry point (`opensre` command)
- `app/entrypoints/mcp.py` — MCP server entry point
- `app/remote/server.py` — FastAPI web server entry point
- `app/integrations/__main__.py` — Integrations manager entry point
- `app/cli/wizard/__main__.py` — Onboarding wizard entry point

**Verification** (2026-05-10): Investigate pipeline ran successfully end-to-end with `deepseek-chat` model (27s, exit code 0). The pipeline produced a valid RCA report for `tests/synthetic/rds_postgres/001-replication-lag/alert.json` — correctly identifying the lack of metric data and recommending CloudWatch/Performance Insights configuration.

### llama.cpp as Ollama
llama.cpp's OpenAI-compatible `/v1` endpoint works as an Ollama drop-in. Set `OLLAMA_HOST=http://localhost:8080` and `OLLAMA_MODEL=<model name from /v1/models>`. Verified working for both `/v1/models` and `/v1/chat/completions`.

## Model Comparison

Test input: `tests/chaos_engineering/experiments/network-partition/network-partition-alert.json`
(Network partition between client and server in K8s — no real integrations configured)

| Metric | Qwen2.5-7B (local) | DeepSeek v4-pro (cloud) |
|--------|--------------------|--------------------------|
| extract_alert | 15.5s | 25.8s |
| plan_actions | 17.6s | 42.4s |
| diagnose (round 1) | 22.6s, confidence 36% | 37.0s, confidence 12% |
| diagnose (round 2) | 13.0s, confidence 25% | 51.3s, confidence 33% |
| Total time | 69s | 157s |
| Root cause | ❌ "RDS connection limit exceeded" (hallucinated) | ✅ "Network partition / connectivity disruption" (correct) |
| Evidence cited | ❌ Fabricated: lambda_logs, aws_rds_events | ✅ Honest: "Non-Validated Claims" with missing evidence noted |
| Recommendations | ❌ Scale RDS, optimize connections | ✅ Check NetworkPolicy, CNI, DNS, node conditions, netflow |

**Conclusion**: DeepSeek v4-pro is viable for SRE agent tasks — honest about uncertainty, directionally correct. Qwen2.5-7B is dangerously unreliable for this workload (hallucinates both root cause and evidence). However, without ANY configured integrations (Grafana/Datadog/etc.), even DeepSeek can only guess — the agent only executed `get_sre_guidance` (a generic runbook tool), producing no real data-driven evidence.

## Integration Status
All 36 integrations report MISSING. To make the agent useful, at minimum configure one of:
- Grafana (Loki for logs, Mimir for metrics)
- Datadog (logs + metrics + events)
- AWS (CloudWatch, EKS, Lambda, RDS)

## Installation
```bash
cd ~/hermes-workplace/OpenSRE
make install  # uv sync + analytics helper
```
Location on this machine: `~/hermes-workplace/OpenSRE` (moved 2026-05-10 per user preference: all projects under ~/hermes-workplace/)
.venv: `~/hermes-workplace/OpenSRE/.venv`

## Usage Guide

Comprehensive guide written at `~/hermes-workplace/OpenSRE/USAGE_GUIDE.md` covering:
- CLI commands (`investigate`, `health`, `integrations setup`, etc.)
- Alert JSON format (simplified + Datadog/Prometheus standard)
- Make targets (test-synthetic, test-k8s-synthetic, chaos-lab-up, etc.)
- DFX testing: 16 RDS + 14 K8s synthetic scenarios with difficulty ratings
- 17 chaos engineering experiments (pod-failure, dns-error, io-latency, etc.)
- K8s troubleshooting: fast path (synthetic, zero-deps), chaos path (kind), real-cluster path (AWS)
- Debugging: LLM API failures, stuck investigations, chaos lab startup issues

## K8s Synthetic Scenarios (14 total)
Located at `tests/synthetic/eks/`:
| ID | Name | Difficulty |
|----|------|-----------|
| 000 | healthy | 0 |
| 001 | oomkilled-crashloop | 1 |
| 002 | image-pull-backoff | 1 |
| 003 | pending-insufficient-resources | 1 |
| 004 | liveness-probe-killing | 1 |
| 005 | resource-quota-exceeded | 2 |
| 006 | dns-resolution-failure | 2 |
| 007 | node-not-ready | 2 |
| 008 | deployment-rollout-stuck | 2 |
| 009 | noisy-healthy-restart-recovered | 3 |
| 010 | red-herring-old-rollout | 3 |
| 011 | recovered-rollout | 3 |
| 012 | pending-recovered | 3 |
| 013 | spurious-alert-storm | 3 |

## Guides Written

- `~/hermes-workplace/OpenSRE/USAGE_GUIDE.md` — Full usage manual (CLI, DFX, chaos, troubleshooting)
- `~/hermes-workplace/OpenSRE/INSTALL_GUIDE.md` — Installation across macOS/Windows/Linux + K8s deployment manifests
- `~/hermes-workplace/OpenSRE/K8S_DEPLOY_GUIDE.md` — Step-by-step K8s pod deployment for beginners

## K8s / Air-Gapped Deployment (2026-05-10)

### Dockerfile templates
- `templates/Dockerfile.opensre` — online build (full internet required)
- `templates/Dockerfile.opensre.offline` — offline build (base image cached, pre-built venv tar)

### Common pitfalls
- **Container DNS failure**: `docker build --network host` bypasses Docker's internal DNS
- **Cross-architecture**: macOS ARM64 can't build Linux x86_64 images without emulation. Build on the target architecture.
- **Air-gapped**: `docker save opensre:local -o opensre-image.tar` on internet machine → transfer → `docker load -i opensre-image.tar` on air-gapped machine
- **imagePullPolicy**: use `Never` for local images in K8s; use `IfNotPresent` only if the image exists in a reachable registry

### K8s Pod deployment pattern
1. `kubectl create namespace opensre`
2. `kubectl create secret generic opensre-secrets -n opensre --from-literal=REQUESTY_API_KEY=...`
3. Apply ConfigMap + Pod YAML (see K8S_DEPLOY_GUIDE.md for full manifests)
4. `kubectl exec -it -n opensre opensre-agent -- uv run opensre health`
