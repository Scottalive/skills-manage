# OpenSRE Air-Gapped K8s Deployment Recipe

Complete guide for deploying OpenSRE on an air-gapped K8s cluster.

## Build (internet-connected machine)

```bash
cd ~/hermes-workplace/OpenSRE

# Dockerfile key points:
# - Single COPY layer (avoid uv sync double-attempt trap)
# - Pre-install setuptools/wheel via system pip
# - UV_NO_SYNC=1 + --no-sync to prevent rebuilds in air-gapped containers

docker build --platform linux/amd64 -f Dockerfile.opensre -t opensre:local .
docker save opensre:local -o opensre-image.tar
```

## Transfer & Load (air-gapped machine)

```bash
scp opensre-image.tar user@10.251.251.253:/lt/opensre/
ssh user@10.251.251.253
docker load -i /lt/opensre/opensre-image.tar
```

## K8s Deploy

Deployment mode (recommended) — survives pod deletion:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: opensre-secrets
  namespace: opensre
type: Opaque
stringData:
  REQUESTY_API_KEY: "sk-xxx"
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: opensre-config
  namespace: opensre
data:
  LLM_PROVIDER: "requesty"
  REQUESTY_BASE_URL: "https://newapi-ai.sangfor.com/v1"  # MUST include /v1
  REQUESTY_REASONING_MODEL: "deepseek-chat"
  REQUESTY_TOOLCALL_MODEL: "deepseek-chat"
  OPENSRE_NO_TELEMETRY: "1"
  UV_NO_SYNC: "1"  # Critical for air-gapped: prevents uv run from trying to rebuild
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: opensre-agent
  namespace: opensre
spec:
  replicas: 1
  selector:
    matchLabels:
      app: opensre-agent
  template:
    metadata:
      labels:
        app: opensre-agent
    spec:
      containers:
        - name: opensre
          image: opensre:local
          command: ["sleep", "infinity"]
          envFrom:
            - configMapRef:
                name: opensre-config
            - secretRef:
                name: opensre-secrets
```

Apply: `kubectl apply -f k8s-deploy.yaml`

## Run Investigation

```bash
kubectl exec -it deploy/opensre-agent -n opensre -- bash
cd /app && UV_NO_SYNC=1 uv run --no-sync opensre investigate -i tests/synthetic/rds_postgres/001-replication-lag/alert.json
```

Or one-shot from host:
```bash
kubectl exec -n opensre deploy/opensre-agent -- sh -c \
  "cd /app && UV_NO_SYNC=1 uv run --no-sync opensre investigate --json -i tests/synthetic/rds_postgres/001-replication-lag/alert.json 2>/dev/null" \
  > /root/lt/report/report.json
```

## Common Pitfalls

### Gateway returns HTML (missing /v1)

Symptom: `'str' object has no attribute 'choices'` or silent failure.

Root cause: `base_url` lacks `/v1` — `https://newapi-ai.sangfor.com/chat/completions` returns the React SPA homepage instead of JSON API.

Fix: Add `/v1`: `REQUESTY_BASE_URL: "https://newapi-ai.sangfor.com/v1"`

### deepseek-v4-pro incompatible format

Some gateways return non-standard responses for `deepseek-v4-pro`. Use `deepseek-chat` instead — it's the universal fallback model.

### uv run rebuilds package

`uv run` detects source files at `/app/` and tries to re-sync. Must set `UV_NO_SYNC=1` in either Dockerfile or ConfigMap.

### kubectl set env pod fails

Bare Pods are immutable. Only Deployments support `kubectl set env`. When using bare pods, edit ConfigMap then delete pod for recreation.

## Chinese Output

To get Chinese responses, patch the prompts before building:

```bash
# In OpenSRE source, add to app/constants/prompts.py:
#   "请始终用中文回复。Respond in Chinese."
# And to app/nodes/plan_actions/build_prompt.py line 392:
#   "Please respond in Chinese（请用中文回复）."
# And to app/nodes/root_cause_diagnosis/prompt_builder.py line 81:
#   "Please respond in Chinese（请用中文回复）."
```
