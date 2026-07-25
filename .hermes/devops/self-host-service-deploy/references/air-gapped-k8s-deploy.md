# Air-Gapped K8s Deployment Recipe

Complete flow from internet-connected build machine to air-gapped K8s cluster.

## Prerequisites

- Build machine: macOS/Linux with Docker, internet access
- Target: Linux K8s cluster, no internet, Docker installed on nodes (or containerd)
- Image file size: ~500MB for a typical Python/uv app

## Step 1: Build image on internet-connected machine

```bash
# Cross-build for linux/amd64 if on Apple Silicon
docker buildx build --platform linux/amd64 \
  -f Dockerfile \
  -t myapp:local \
  --load \
  --progress=plain \
  .
```

Verify architecture:
```bash
docker image inspect myapp:local --format 'Architecture: {{.Architecture}}, OS: {{.Os}}'
# Expected: Architecture: amd64, OS: linux
```

## Step 2: Export as tar

```bash
docker save myapp:local -o myapp-image.tar
ls -lh myapp-image.tar  # ~500MB
```

## Step 3: Transfer to target

User handles the transfer (scp, USB, internal file share). The agent should not initiate transfers.

## Step 4: Load on target

```bash
docker load -i myapp-image.tar
docker images myapp:local  # verify
```

## Step 5: K8s deployment with env vars

### Pattern A: ConfigMap + Secret (recommended)

```yaml
# configmap.yaml — non-sensitive config (NO API KEYS)
apiVersion: v1
kind: ConfigMap
metadata:
  name: myapp-config
  namespace: myapp
data:
  LLM_PROVIDER: "requesty"
  REQUESTY_BASE_URL: "https://api.deepseek.com/v1"
  UV_NO_SYNC: "1"  # prevents uv run from rebuilding in air-gapped
---
# secret.yaml — API keys ONLY
apiVersion: v1
kind: Secret
metadata:
  name: myapp-secrets
  namespace: myapp
stringData:
  REQUESTY_API_KEY: "sk-xxx"
---
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: myapp
  namespace: myapp
spec:
  replicas: 1
  selector:
    matchLabels:
      app: myapp
  template:
    metadata:
      labels:
        app: myapp
    spec:
      containers:
      - name: myapp
        image: myapp:local
        imagePullPolicy: Never  # critical for air-gapped
        # For CLI tools (not long-running servers), keep the container alive:
        command: ["sleep", "infinity"]
        envFrom:
        - configMapRef:
            name: myapp-config
        - secretRef:
            name: myapp-secrets
```

**CLI vs Server containers:** If the app is a CLI tool (not a web server), the container exits immediately after start. Use `command: ["sleep", "infinity"]` to keep the pod running so you can `kubectl exec` into it. For server apps, omit this and use the app's own entrypoint.

Deploy:
```bash
kubectl apply -f configmap.yaml
kubectl apply -f secret.yaml
kubectl apply -f deployment.yaml
```

### Pattern B: Quick env injection (temporary, for testing)

```bash
# Only works on Deployment/StatefulSet — NOT on raw Pods
kubectl set env deployment/myapp -n myapp \
  LLM_PROVIDER=requesty \
  REQUESTY_BASE_URL=https://api.deepseek.com/v1
```

Note: `kubectl set env pod/name` will fail because Pod specs are immutable after creation.

## Verification

```bash
# Check pods
kubectl get pods -n myapp

# Check env vars in running pod
kubectl exec deploy/myapp -n myapp -- env | grep -E 'LLM|REQUEST'

# Test the app (CLI tool pattern)
kubectl exec deploy/myapp -n myapp -- uv run myapp-cli --help
```

## Common K8s failure modes

### Container exits immediately after deploy
**Symptom:** `kubectl get pods` shows `CrashLoopBackOff` or `Completed`.
**Cause:** The container's entrypoint is a CLI tool (not a server loop). The CLI runs, exits, and K8s restarts it repeatedly.
**Fix:** Add `command: ["sleep", "infinity"]` to the Deployment spec to keep the container alive for interactive use.

### kubectl set env fails on raw Pod
**Symptom:** `Forbidden: pod updates may not change fields other than...`
**Cause:** Pod specs are immutable after creation. `kubectl set env` only works on controllers (Deployment, StatefulSet), not raw Pods.
**Fix:** Always deploy via Deployment, never raw Pods.

### kubectl delete pod lost forever
**Symptom:** `kubectl delete pod name` removes the pod and nothing replaces it.
**Cause:** The pod was created as a raw Pod (not managed by a controller). Deletion is permanent.
**Fix:** Use Deployments. If you need to restart, use `kubectl rollout restart deployment/name`.

### kubectl exec can't find executable in $PATH
**Symptom:** `exec: "opensre": executable file not found in $PATH`
**Cause:** The tool was installed into a virtual environment whose `bin/` isn't on `$PATH`.
**Fix options:**
1. Activate the venv: `source .venv/bin/activate && opensre ...`
2. Use uv: `uv run opensre ...`
3. Use the full path: `/app/.venv/bin/opensre ...`
4. Add `ENV PATH="/app/.venv/bin:$PATH"` to the Dockerfile
Prefer `uv run` — it's the most portable across venv states.

### ConfigMap shows stale annotation from kubectl apply
**Symptom:** `kubectl describe configmap` shows `kubectl.kubernetes.io/last-applied-configuration` with old values that differ from the live data.
**Cause:** The ConfigMap was edited manually (via `kubectl edit`) after initial `kubectl apply`. The annotation preserves the *last applied* YAML — it's a tracking field, not truth.
**Risk:** If someone later runs `kubectl apply` with the old YAML source, values revert to the annotation version.
**Fix:** Update the source YAML to match the live state, then `kubectl apply` to sync the annotation.

### uv run rebuilds in air-gapped pod despite successful docker build
**Symptom:** `kubectl exec` into pod, run `uv run opensre ...`, get:
```
Failed to build `opensre @ file:///app`
Failed to resolve requirements from `build-system.requires`
No solution found when resolving: `setuptools>=68.0`, `wheel`
```
**Cause:** `uv run` detects source files and tries to re-sync the local package. In air-gapped containers, `setuptools`/`wheel` can't be downloaded.
**Fix:** Add `UV_NO_SYNC: "1"` to the ConfigMap (or use `UV_NO_SYNC=1` env var inline). This tells `uv run` to use the existing venv without attempting a re-sync.
