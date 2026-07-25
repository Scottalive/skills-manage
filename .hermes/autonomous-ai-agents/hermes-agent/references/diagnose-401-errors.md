# Diagnosing 401 Authentication Errors in Hermes Gateway

When the gateway logs `HTTP 401: Authentication Fails, Your api key: ****d73a is invalid` but the key works fine moments later, use this pattern to diagnose.

## Pattern Recognition

**Intermittent 401 with correct key** → provider resolution ambiguity (empty base_url).

The telltale sign in gateway logs:
```
⚠️  API call failed (attempt 1/3): AuthenticationError [HTTP 401]
   🔌 Provider: custom  Model: deepseek-v4-pro
   🌐 Endpoint: https://api.deepseek.com/v1
   📝 Error: HTTP 401: Authentication Fails, Your api key: ****d73a is invalid
⚠️ Non-retryable error (HTTP 401) — trying fallback...
❌ Non-retryable error (HTTP 401): ... Aborting.
```

Key observations:
- `Provider: custom` when the main model config says `provider: dee-seek` — the empty base_url causes non-deterministic resolution
- `Endpoint: https://api.deepseek.com/v1` — the endpoint IS correct, so it's hitting the right API
- The request dump confirms URL: `https://api.deepseek.com/v1/chat/completions` with `Authorization: Bearer sk-28e...d73a`

## Request Dump Inspection

Failed requests are dumped to `~/.hermes/sessions/request_dump_*.json`. To inspect:
```python
import json, glob, os
files = glob.glob('~/.hermes/sessions/request_dump_*.json')
latest = max(files, key=os.path.getmtime)
d = json.load(open(latest))
print('URL:', d['request'].get('url',''))
print('Auth header:', d['request'].get('headers',{}).get('Authorization','')[:30])
```

If the URL and auth header are correct but the API returns 401, it's **not** a key issue — it's a provider resolution problem.

## Root Cause Comparison

| Pattern | Provider | base_url | Symptom |
|---------|----------|----------|---------|
| **Scenario B** (existing) | `custom` | `''` → MiniMax 404 | Persistent failure, all requests |
| **Scenario C** (new) | `dee-seek` | `''` → intermittent 401 | Sporadic, same key works later |

**Fix for both:** Set explicit `base_url` on the main model and every auxiliary model. Empty base_url is never harmless — always set it explicitly.
