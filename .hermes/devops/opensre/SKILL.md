---
name: opensre
description: Deploy and configure OpenSRE AI SRE agent on K8s, integrate with Grafana/Prometheus/Loki monitoring stack, write investigation alerts, and run RCA investigations. For general Docker/K8s deployment patterns, see the self-host-service-deploy skill.
version: 1.2.0
triggers:
  - "opensre"
  - "prometheus grafana loki monitoring stack"
  - "Grafana Cloud integration"
  - "RCA investigation"
  - "SRE agent"
  - "docker python build dockerfile uv"
  - "air-gapped k8s deployment"
  - "colima macos docker"
---

# OpenSRE Deployment & Integration

OpenSRE is an open-source AI SRE agent that runs multi-node investigation pipelines (14 nodes on LangGraph) to perform root cause analysis on infrastructure alerts.

## Architecture Note

OpenSRE does **NOT** connect directly to standalone Prometheus/Loki instances. It accesses them **through Grafana** (Cloud or self-hosted) as a unified gateway:

```
OpenSRE → GrafanaClient → Grafana API
  ├── /api/datasources/proxy/uid/{mimir_uid}/api/v1/query   (Prometheus metrics)
  ├── /api/datasources/proxy/uid/{loki_uid}/loki/api/v1/query_range  (Loki logs)
  └── /api/datasources/proxy/uid/{tempo_uid}/...             (Tempo traces)
```

Data source UIDs are auto-discovered by GrafanaClient. Manual override available via `GRAFANA_MIMIR_DATASOURCE_UID` / `GRAFANA_LOKI_DATASOURCE_UID`.

---

## K8s Deployment (Current Setup)

The user runs OpenSRE on K8s at `10.251.251.253`, namespace `opensre`, deployment `opensre-agent`.

### ConfigMap: `opensre-config` (namespace: opensre)

```yaml
data:
  LLM_PROVIDER: "requesty"
  REQUESTY_BASE_URL: "https://newapi-ai.sangfor.com/v1"
  REQUESTY_REASONING_MODEL: "deepseek-chat"
  REQUESTY_TOOLCALL_MODEL: "deepseek-chat"
  OPENSRE_NO_TELEMETRY: "1"
  UV_NO_SYNC: "1"
  GRAFANA_INSTANCE_URL: "http://<grafana-host>:3000"
  GRAFANA_READ_TOKEN: "glsa_xxxxxxxxxx"
```

### Secret: `opensre-secrets`

```yaml
stringData:
  REQUESTY_API_KEY: "sk-xxx"
```

### Grafana Config

`GRAFANA_INSTANCE_URL` and `GRAFANA_READ_TOKEN` are **environment variables** added to the K8s ConfigMap. Token is created via Grafana UI → Administration → Service Accounts → Add service account (Viewer role is sufficient).

After editing ConfigMap, you MUST restart the pod:
```bash
kubectl delete pod -n opensre -l app=opensre-agent
```

**Pitfall — ConfigMap overwrite wipes datasource UIDs:** If you use `kubectl apply -f` to redeploy the entire ConfigMap, any manually added keys (like `GRAFANA_LOKI_DATASOURCE_UID`) are lost. Always verify after deployment updates:
```bash
kubectl get configmap opensre-config -n opensre -o yaml | grep -E "LOKI|MIMIR"
```
Grafana datasource UIDs are stable (created once, never change unless the datasource is deleted and recreated). The values can be retrieved from Grafana API:
```bash
kubectl exec -n opensre deploy/opensre-agent -- bash -c \
  "curl -s -H 'Authorization: Bearer \$GRAFANA_READ_TOKEN' \$GRAFANA_INSTANCE_URL/api/datasources"
```
Current UIDs (verify before use):
- Loki: `P8E80F9AEF21F6940`
- Prometheus: `PBFA97CFB590B2093`

---

## Grafana Integration Setup (CRITICAL)

**Env vars alone do NOT enable Grafana tools.** OpenSRE uses a LangGraph pipeline that only activates tools for registered integrations. Even with `GRAFANA_INSTANCE_URL`, `GRAFANA_READ_TOKEN`, `GRAFANA_LOKI_DATASOURCE_UID`, and `GRAFANA_MIMIR_DATASOURCE_UID` all set in the ConfigMap, `query_grafana_logs` and `query_grafana_metrics` will NOT be called — the AI planner falls back to `get_sre_guidance` only, producing thin reports like "Insufficient evidence available to validate root cause."

You MUST run `opensre integrations setup grafana` inside the pod:

```bash
kubectl exec -it deploy/opensre-agent -n opensre -- bash -c '
cd /app
UV_NO_SYNC=1 uv run --no-sync opensre integrations setup grafana
'
```

Interactive prompts — answer:
| Question | Answer |
|----------|--------|
| Endpoint/URL | `http://grafana-service:3000` |
| API key | `glsa_...` (from `GRAFANA_READ_TOKEN` env) |

Verify integration is active:
```bash
kubectl exec -n opensre deploy/opensre-agent -- bash -c '
cd /app && UV_NO_SYNC=1 uv run --no-sync opensre integrations list
'
# Should show: grafana  local store  passed  Connected to ... and discovered loki, prometheus datasources
```

After setup, investigate reports will actually query Loki and Prometheus through Grafana, producing detailed RCA with real evidence.

**Pitfall — integration setup is stateful but pod-reboot-safe:** The integration config is stored in a local file (`~/.opensre/` or `/app/`), NOT in environment variables. It survives pod restarts as long as the container image isn't rebuilt. If the image is rebuilt from scratch, re-run `opensre integrations setup grafana`.

## Execution Inside K8s Pod

Because `opensre` is not a global binary and must run via `uv`:

```bash
kubectl exec -it deploy/opensre-agent -n opensre -- bash
cd /app

# Health check
UV_NO_SYNC=1 uv run --no-sync opensre health

# Run investigation
UV_NO_SYNC=1 uv run --no-sync opensre investigate \
  -i tests/synthetic/rds_postgres/001-replication-lag/alert.json
```

`UV_NO_SYNC=1` is critical — without it, `uv run` tries to download dependencies from PyPI (blocked in internal network).

---

## Docker Build & K8s Deployment (General Patterns)

For general Docker build patterns (Python/uv Dockerfile, architecture cross-build, `.dockerignore` pitfalls, air-gapped image export) and K8s deployment patterns (ConfigMap + Secret, immutable pods, CLI container keepalive), see the **self-host-service-deploy** skill:

- [`references/docker-python-uv-build.md`](../self-host-service-deploy/references/docker-python-uv-build.md) — Standard Dockerfile template, build pitfalls
- [`references/air-gapped-k8s-deploy.md`](../self-host-service-deploy/references/air-gapped-k8s-deploy.md) — Full air-gapped K8s deploy recipe, common failure modes

---

## Monitoring Stack Setup

Two deployment modes — choose one:

### Mode A: K8s-native (recommended when OpenSRE is on K8s)

Deploy Prometheus, Loki, Grafana as K8s resources in the same namespace. Full YAML: `references/k8s-monitoring-stack.yaml`.

Key architecture:
```
Prometheus (Deployment + NodePort 30909) → scrapes Pulsar + itself
Loki (Deployment + ClusterIP) ← Promtail (DaemonSet) pushes logs
Grafana (Deployment + NodePort 30300) → auto-provisioned Prometheus + Loki datasources
```

**Loki single-instance pitfall:** Loki 3.x single-instance mode REQUIRES `common.ring.instance_addr: 127.0.0.1` explicitly set, or it panics with `no useable address found for interfaces`. See config in reference YAML.

**K8s hostPath permissions:** Prometheus and Grafana containers run non-root. HostPath directories must be writable:
```bash
mkdir -p /data/k8s/{prometheus,loki,grafana}
chmod 777 /data/k8s/{prometheus,loki,grafana}
```

**Prometheus hot reload** (no pod restart needed after ConfigMap change):
```bash
kubectl exec -n opensre deploy/prometheus -- wget -qO- --post-data="" http://localhost:9090/-/reload
```

**External access** (user on internal network Windows → jump host):
- Grafana UI: `http://10.251.251.253:30300` (NodePort)
- Prometheus UI: `http://10.251.251.253:30909` (NodePort)
- Loki: no UI, ClusterIP internal only

### Mode B: Docker (no compose)

For servers without docker-compose, use individual `docker run` commands. See `references/monitoring-stack-docker.md` for the full setup and **pitfall checklist**.

### Critical Docker Mount Pitfalls

1. **Absolute paths only** — `-v` does NOT accept relative paths (Docker interprets them as volume names)
2. **No `~` in `-v`** — tilde expansion is unreliable in `-v`; use `/root/...` or `/home/...` explicitly
3. **File must be a file, not a directory** — if Docker says `not a directory`, check `ls -la` — a mis-created directory with the same name as the config file is the culprit
4. **Clean overlay2 state** — after a failed mount, `docker rm -f` the container before retrying

Quick verification before starting any container:
```bash
file /path/to/config.yml    # Must say "ASCII text", NOT "directory"
cat /path/to/config.yml     # Confirm content is correct
```

---

## Test Workload: Pulsar Standalone

Deploy a Pulsar standalone pod to generate metrics and logs for end-to-end testing. Full YAML: `references/pulsar-promtail-k8s.yaml`.

Pulsar exposes `/metrics` on port 8080. Prometheus scrape config addition:
```yaml
- job_name: "pulsar"
  metrics_path: /metrics
  static_configs:
    - targets: ["pulsar-service:8080"]
```

### Pulsar Metric Names (verified against Pulsar 3.3.2)

Actual Prometheus metric names (use these in alert JSONs and Grafana queries):

| Metric | Meaning |
|--------|---------|
| `pulsar_broker_rate_in` | Message rate in (msg/s, counter rate) |
| `pulsar_broker_rate_out` | Message rate out (msg/s) |
| `pulsar_broker_throughput_in` | Throughput in (bytes/s) |
| `pulsar_broker_throughput_out` | Throughput out (bytes/s) |
| `pulsar_broker_msg_backlog` | Backlog message count |
| `pulsar_broker_consumer_count` | Active consumer count |
| `pulsar_broker_storage_write_rate` | Storage write rate |
| `pulsar_web_executor_current_threads` | Web executor thread count |
| `pulsar_metadata_store_ops_latency_ms_count` | Metadata store operation count |

**Pitfall:** `rate_in` requires sustained message flow to show non-zero. Single `pulsar-client produce` messages (JVM cold-start per message) produce <0.3 msg/s, rounding to 0 in Prometheus 15s scrape windows. Use `pulsar-perf produce -r 200` for continuous load. The `WARNING: Failed to export metrics. Server responded with gRPC status code 2` is non-fatal (OpenTelemetry export blocked internally) — ignore it.

**Pitfall:** All rate metrics are zero until topics have active producers and consumers. `pulsar_broker_consumer_count` and `pulsar_web_executor_current_threads` are gauges always available — use them for initial link verification.

## Promtail DaemonSet (Log Collection)

Promtail runs as a DaemonSet in the `opensre` namespace, mounts host `/var/log` and `/var/lib/docker/containers`, and pushes to `http://loki-service:3100/loki/api/v1/push`.

### Required RBAC

Promtail's Kubernetes service discovery needs ClusterRole to list/watch pods:

```bash
kubectl apply -f references/promtail-rbac.yaml
```

Without this, Promtail logs: `pods is forbidden: User "system:serviceaccount:opensre:default" cannot list resource "pods"` and `/ready` returns 500 with `Unable to find any logs to tail`.

### Promtail Config (promtail-config ConfigMap)

Use `kubernetes_sd_configs` with `role: pod`. Relabel to keep only `opensre` namespace, extract `pod`/`container`/`service_name` labels, and build `__path__` from pod UID.

### Promtail `service_name` Label Per-Service (Critical for OpenSRE)

OpenSRE queries Loki using `{service_name="pulsar"}`. If all logs are labeled `service_name="unknown_service"`, the AI falls back to `{namespace="opensre"}` (via the GrafanaLogsTool patch) and grabs ALL namespace logs — etcd, kube-apiserver, Promtail, anything — producing irrelevant RCA.

**Each service needs its own `service_name` label.** For Docker-based K8s (containerd uses different paths), add a dedicated `scrape_configs` entry per container:

```bash
# 1. Get container ID
kubectl exec deploy/pulsar -n opensre -- cat /proc/1/cgroup | grep -o '[a-f0-9]\{64\}' | head -1

# 2. Add a job in promtail-config ConfigMap BEFORE the generic catch-all:
#    - job_name: pulsar_logs
#      static_configs:
#      - targets: [localhost]
#        labels:
#          namespace: opensre
#          service_name: pulsar
#          __path__: /data/base/docker/lib/docker/containers/<container-id>/*-json.log
```

Full Promtail config example with service-specific labels:

```yaml
scrape_configs:
  - job_name: pulsar_logs
    static_configs:
      - targets: [localhost]
        labels:
          namespace: opensre
          service_name: pulsar
          __path__: /data/base/docker/lib/docker/containers/84ca82d5.../*-json.log
  - job_name: opensre_logs
    static_configs:
      - targets: [localhost]
        labels:
          namespace: opensre
          service_name: unknown_service
          __path__: /data/base/docker/lib/docker/containers/*/*-json.log
```

**Pitfall — all logs labeled "unknown_service":** OpenSRE searches for `{service_name="pulsar"}` and finds nothing, consuming irrelevant logs from other containers. Fix by adding per-service labels.

**Pitfall — Promtail duplicates logs if two jobs match the same path:** Put service-specific jobs BEFORE the wildcard catch-all so matching is deterministic (first match wins).

**Verification:** After updating promtail-config and restarting Promtail, verify the label appears:

```bash
kubectl delete pod -n opensre -l app=promtail
# Wait 30s
kubectl exec -n opensre deploy/opensre-agent -- bash -c '
curl -s -H "Authorization: Bearer $GRAFANA_READ_TOKEN" \
  $GRAFANA_INSTANCE_URL/api/datasources/proxy/uid/P8E80F9AEF21F6940/loki/api/v1/label/service_name/values | python3 -m json.tool
'
# Should show ["pulsar", "unknown_service"]
```

### Promtail Debugging: Empty Loki Despite Running Promtail

If `curl loki:3100/loki/api/v1/query_range?query={namespace="opensre"}` returns zero results:

1. Check RBAC: `kubectl logs -n opensre -l app=promtail | grep -i "forbidden\|cannot list"`
2. Check targets discovered: `kubectl exec -n opensre -l app=promtail -- wget -qO- http://localhost:9080/targets`
3. Verify log paths exist on host: `ls -la /var/log/pods/opensre_*/`
4. If paths don't match, adjust `__path__` relabel in promtail-config ConfigMap

Common mismatch: the relabel config assumes `/var/log/pods/*<uid>/*.log` but the actual K8s log path structure may differ by container runtime. Check actual paths first, then tune.

## Prometheus Deployment Update Pitfalls

**Pitfall — two Prometheus pods after `kubectl apply`:** When updating the Prometheus Deployment with `kubectl apply -f`, K8s creates a new ReplicaSet while the old pod is still terminating. If both mount the same hostPath (`/data/k8s/prometheus`), the new pod crashes with:
```
err="opening storage failed: lock DB directory: resource temporarily unavailable"
```
**Fix:** Always delete the old Deployment before applying the updated one.
```bash
kubectl delete deploy prometheus -n opensre
kubectl apply -f alerting-prometheus-update.yaml
```
After the new pod is Running, verify the old ReplicaSet pods are gone:
```bash
kubectl get pods -n opensre -l app=prometheus  # should show exactly 1
```

**Pitfall — ConfigMap overwrite wipes datasource UIDs:** Using `kubectl apply -f` to redeploy the entire `opensre-config` ConfigMap drops any manually-added keys. Verify after any deployment update:
```bash
kubectl get configmap opensre-config -n opensre -o yaml | grep -E "LOKI|MIMIR"
```
Current verified UIDs (retrieve fresh from Grafana if you ever see empty):

## Alerting Pipeline (Prometheus → Alertmanager → OpenSRE)

Automated alert-driven investigation: Prometheus rules trigger → Alertmanager pushes webhook → in-pod receiver converts to alert.json → `opensre investigate`.

```
Pulsar ──metrics──▶ Prometheus ──alert──▶ Alertmanager ──POST──▶ opensre-agent:8080/alert
                       │                      │                       │
                  rule_files             webhook_configs          in-pod Python
                  rules/*.yml            → opensre-webhook:8080   listener → investigate
```

**Architecture decision — webhook runs INSIDE opensre-agent pod, NOT as separate deployment**: The initial design used a separate `opensre-webhook` Deployment with an initContainer downloading kubectl → `kubectl exec` into opensre-agent. This failed because the jump host can't reach `dl.k8s.io` to download the kubectl binary. The working solution embeds a lightweight Python HTTP server as a background process in the opensre-agent container via `command: ["/bin/bash", "-c", "python3 /scripts/receiver.py & exec sleep infinity"]`. The receiver listens on `:8080` and directly calls `uv run opensre investigate` via subprocess — no kubectl, no extra pods, no RBAC.

**Webhook receiver script:** `references/webhook-receiver.py` — the working in-pod version.

**Deploy steps:**
```bash
# 1. Prometheus rules ConfigMap
kubectl create configmap prometheus-rules -n opensre --from-file=pulsar.rules.yml=path/to/rules.yml
## OR use template: templates/alerting-prometheus-rules.yaml

# 2. Alertmanager (ConfigMap + Deployment + Service)
kubectl apply -f templates/alerting-alertmanager.yaml

# 3. Webhook script ConfigMap + patch opensre-agent
kubectl create configmap webhook-script -n opensre --from-file=receiver.py=references/webhook-receiver.py
kubectl patch deploy opensre-agent -n opensre --type=json -p='[
  {"op":"replace","path":"/spec/template/spec/containers/0/command","value":["/bin/bash","-c","python3 /scripts/receiver.py & exec sleep infinity"]},
  {"op":"add","path":"/spec/template/spec/containers/0/ports","value":[{"containerPort":8080}]},
  {"op":"add","path":"/spec/template/spec/volumes","value":[{"name":"script","configMap":{"name":"webhook-script"}}]},
  {"op":"add","path":"/spec/template/spec/containers/0/volumeMounts","value":[{"name":"script","mountPath":"/scripts"}]}
]'
kubectl expose deploy opensre-agent -n opensre --port=8080 --target-port=8080 --name=opensre-webhook

# 4. Update Prometheus (rules volume mount + alertmanager target)
kubectl apply -f templates/alerting-prometheus-update.yaml
```

**Pitfall — Alertmanager single-instance requires `--cluster.listen-address=""`:** Without this flag, Alertmanager 0.27.0 crashes with:
```
err="create memberlist: Failed to get final advertise address: No private IP address found, and explicit IP not provided"
```
The template (`templates/alerting-alertmanager.yaml`) already includes this flag. If deploying manually, always add `--cluster.listen-address=` to the args.
```bash
# Rules loaded
kubectl exec -n opensre deploy/prometheus -- wget -qO- http://localhost:9090/api/v1/rules 2>/dev/null | python3 -m json.tool | grep '"alert"'

# Alertmanager healthy
kubectl exec -n opensre deploy/prometheus -- wget -qO- http://alertmanager-service:9093/-/healthy

# Webhook test (bypass Alertmanager)
kubectl exec -n opensre deploy/opensre-agent -- curl -s -X POST http://localhost:8080/alert \
  -H 'Content-Type: application/json' \
  -d '{"alerts":[{"labels":{"alertname":"Test","severity":"warning","service":"pulsar"},"annotations":{"description":"test=1"},"generatorURL":""}]}'

# Trigger real Pulsar alerts
kubectl exec -n opensre deploy/pulsar -- bin/pulsar-perf produce -r 200 persistent://public/default/test -u http://localhost:8080 --num-messages 10000
```

**Pitfall — two Prometheus pods after `kubectl apply`:** The updated Deployment creates a new ReplicaSet while the old one is still running. If both mount the same hostPath (`/data/k8s/prometheus`), the new pod crashes with `lock DB directory: resource temporarily unavailable`. Fix: delete the old Deployment first, then apply the new one.
```bash
kubectl delete deploy prometheus -n opensre
kubectl apply -f alerting-prometheus-update.yaml
```

**Pitfall — ConfigMap overwrite wipes datasource UIDs:** If you use `kubectl apply -f` to redeploy `opensre-config`, any manually added keys (like `GRAFANA_LOKI_DATASOURCE_UID`) are lost. Always verify:
```bash
kubectl get configmap opensre-config -n opensre -o yaml | grep -E "LOKI|MIMIR"
```
Current verified UIDs: Loki=`P8E80F9AEF21F6940`, Prometheus=`PBFA97CFB590B2093` (retrieve via `GET /api/datasources` if they change).

## Loki query_range 400 Error Troubleshooting

The `query_grafana_logs` tool proxies through Grafana to Loki. A 400 error can mean different things:

**Diagnostic flow:**
```bash
# Step 1: Check UIDs are set in pod env
kubectl exec -n opensre deploy/opensre-agent -- env | grep -E "LOKI|MIMIR"

# Step 2: Verify UIDs against Grafana
kubectl exec -it deploy/opensre-agent -n opensre -- bash
curl -s -H "Authorization: Bearer $GRAFANA_READ_TOKEN" \
  $GRAFANA_INSTANCE_URL/api/datasources | python3 -m json.tool | grep -E '"uid"|"type"|"name"'

# Step 3: Test Loki directly (LogQL needs URL encoding!)
curl -s -w "\nHTTP_CODE:%{http_code}\n" \
  -H "Authorization: Bearer $GRAFANA_READ_TOKEN" \
  --get \
  --data-urlencode 'query={namespace="opensre"}' \
  --data-urlencode 'limit=1' \
  "$GRAFANA_INSTANCE_URL/api/datasources/proxy/uid/<loki-uid>/loki/api/v1/query_range"
```

**400 error meanings:**
| Response | Root cause |
|----------|-----------|
| `{"message":"UID is invalid"}` | Wrong or missing `GRAFANA_LOKI_DATASOURCE_UID` env var |
| `parse error ... syntax error` | LogQL query not URL-encoded — use `--data-urlencode` in curl |
| `{"message":"error":...}` | Data source exists but query is malformed |

**Pitfall:** Manual curl with `?query={namespace="opensre"}` in the URL will fail with parse error because `{} ` are not encoded. Always use `--data-urlencode`.

## Loki query_grafana_logs 400 Error — Root Cause & Fix

**Root cause:** OpenSRE's `GrafanaLogsTool/__init__.py` constructs LogQL as `{service_name="$service_name}"`. When the AI planner doesn't populate `service_name` (empty string), the generated query becomes `{service_name=""}` — Loki rejects empty label values with HTTP 400. Manual API tests succeeded because they used `{namespace="opensre"}`, sidestepping the issue.

This was discovered via systematic elimination:
1. ✅ Verified UIDs correct & Grafana proxy reachable (plain curl → 200)
2. ✅ Verified `start`/`end` params don't cause 400 (curl with timestamps → 200)
3. ❌ Empty `service_name` → `{service_name=""}` → 400
4. ✅ `{service_name="pulsar"}` → 200, `{service_name="unknown_service"}` → 200
5. ✅ `{service_name=pulsar}` (no quotes) → 400 (different parse error)

**Fix — patch GrafanaLogsTool to fallback when value is empty:**

```python
# In /app/app/tools/GrafanaLogsTool/__init__.py, _build_query function:
def _build_query(label: str, value: str) -> str:
    if not value:
        return '{namespace="opensre"}'  # fallback to namespace query
    if execution_run_id:
        return f'{{{label}="{value}"}} |= "{execution_run_id}"'
    return f'{{{label}="{value}"}}'
```

**Permanent in-pod startup patch** (survives pod restart):

```bash
# Put both receiver.py and patch.py in the SAME ConfigMap — do NOT use subPath mounts
# (subPath mounts to a directory that already has other ConfigMap files → "not a directory" crash)
kubectl create configmap webhook-script -n opensre \
  --from-literal=receiver.py="$(kubectl get configmap webhook-script -n opensre -o jsonpath='{.data.receiver\.py}')" \
  --from-literal=patch.py='import re
p="/app/app/tools/GrafanaLogsTool/__init__.py"
with open(p) as f: c=f.read()
old="        def _build_query(label: str, value: str) -> str:\n            if execution_run_id:"
new="        def _build_query(label: str, value: str) -> str:\n            if not value:\n                return \"{namespace=\\\"opensre\\\"}\"\n            if execution_run_id:"
c=c.replace(old, new)
with open(p,"w") as f: f.write(c)
print("GrafanaLogsTool patched")' \
  --dry-run=client -o yaml | kubectl replace -f -

# Use && NOT \n in bash -c — K8s YAML command arrays treat \n as literal backslash-n
kubectl patch deploy opensre-agent -n opensre --type=json -p='[
  {"op":"replace","path":"/spec/template/spec/containers/0/command","value":["/bin/bash","-c","python3 /scripts/patch.py && python3 /scripts/receiver.py & exec sleep infinity"]}
]'
kubectl delete pod -n opensre -l app=opensre-agent
```

**Pitfall — bash -c with `\n` in K8s YAML command arrays doesn't work:** Within `command: ["/bin/bash","-c","cmd1\ncmd2"]`, the `\n` is stored as a literal backslash-n, not a newline. Bash sees it as a single-line command with embedded `\n` characters, which fails silently. Always use `&&` to chain commands: `"cmd1 && cmd2 && cmd3 & exec sleep infinity"`.

**Pitfall — NEVER use subPath for multiple ConfigMap files in the same directory:** Mounting a second ConfigMap via `subPath: file.py` into `/scripts/` (which already has `receiver.py` from another ConfigMap) causes `container init caused "not a directory"`. The `subPath` mount tries to create a file at `/scripts/` but K8s replaced that directory with a symlink. Fix: combine all scripts into ONE ConfigMap, mount it as a single volume directory — no subPath.

## GrafanaMetricsTool Hardcoded `metric_name` Bug

**Root cause:** `query_grafana_metrics` always queries `pipeline_runs_total` regardless of what the alert contains. This is a two-part bug in OpenSRE source (confirmed v2026.4.5):

### Part 1: `extract_params` hardcodes the metric name

`app/tools/GrafanaMetricsTool/__init__.py:15-22`:
```python
def _query_grafana_metrics_extract_params(sources):
    grafana = sources.get("grafana", {})
    return {
        "metric_name": "pipeline_runs_total",  # ← hardcoded
        ...
    }
```

### Part 2: `detect_sources` never injects metric_name

`app/nodes/plan_actions/detect_sources.py:547-563` constructs `grafana_params` with `service_name`, `pipeline_name`, `endpoint`, etc. — but never reads `raw_alert["metrics"]` to extract `metric_name`. The alert's metrics field is parsed by `receiver.py` but discarded by `detect_sources`.

### Architecture: LLM only chooses the action, not parameters

```
LLM (plan_actions):    "Should I call query_grafana_metrics? → Yes"
extract_params layer:  "What params? → metric_name=pipeline_runs_total" (always)
```

The LLM's decision is binary: select or don't select the tool. Parameters come entirely from `extract_params`, which reads from `sources["grafana"]` — and that dict has no `metric_name`. Injecting metric info into annotations/description doesn't help.

### Fix (2 files, <10 lines)

**1. `detect_sources.py`** — add to `grafana_params` dict (line ~550):
```python
"metric_name": (
    raw_alert.get("metrics", {}).get("metric")
    or annotations.get("metric_name")
),
```

**2. `GrafanaMetricsTool/__init__.py`** — replace hardcoded string (line 18):
```python
# OLD:
"metric_name": "pipeline_runs_total",
# NEW:
"metric_name": grafana.get("metric_name", ""),
```

**3. Prometheus alert rules** — add `metric=<name>` to `annotations.description` in `key=value` format so `receiver.py` parses it:
```yaml
annotations:
  description: "backlog={{ $value }}, metric=pulsar_broker_msg_backlog, threshold=100"
```

This is acknowledged by OpenSRE's own test suite:
> `tests/synthetic/rds_postgres/README.md:77`: "the current action registry hardcodes `metric_name="pipeline_runs_total"` for all `query_grafana_metrics` calls"

### In-pod hotfix

```bash
kubectl exec -n opensre deploy/opensre-agent -- bash -c '
# Patch extract_params
sed -i "s/\"metric_name\": \"pipeline_runs_total\"/\"metric_name\": grafana.get(\"metric_name\", \"\")/" \
  /app/app/tools/GrafanaMetricsTool/__init__.py
'
kubectl delete pod -n opensre -l app=opensre-agent
```

Full fix (detect_sources.py + extract_params) needs a patch script or image rebuild. The in-pod sed is a quick workaround for testing.

---

## Alertmanager Integration: Built-in vs Custom

OpenSRE has a **built-in Alertmanager integration**, but its purpose is fundamentally different from the Alertmanager → webhook → `receiver.py` setup:

| | Built-in Integration | Custom Webhook Receiver |
|---|---|---|
| **Direction** | OpenSRE → Alertmanager (READ) | Alertmanager → OpenSRE (PUSH) |
| **Purpose** | Query alerts/silences during investigation | Trigger investigation on new alerts |
| **APIs** | `GET /api/v2/alerts`, `GET /api/v2/silences` | `POST /alert` |
| **Tools exposed** | `alertmanager_alerts`, `alertmanager_silences` | None (external trigger) |
| **Config** | `ALERTMANAGER_URL` env var or `integrations setup` | Separate Alertmanager Deployment + webhook_configs |

### What the built-in integration does

During an investigation, the AI agent uses two tools:
- **`alertmanager_alerts`** — "Are there other concurrent firing alerts?" Helps distinguish single-point failure from cascading failure.
- **`alertmanager_silences`** — "Is this alert already silenced?" Avoids investigating known maintenance windows.

These are READ-ONLY correlation tools. They do NOT receive alerts or trigger investigations.

### Configuration

Add to K8s ConfigMap:
```yaml
ALERTMANAGER_URL: "http://alertmanager-service:9093"
# No auth needed for internal deployments
```

Or via CLI:
```bash
opensre integrations setup alertmanager
# → URL: http://alertmanager-service:9093
# → Auth: None
```

The integration is complementary to the custom webhook receiver — add it to get concurrent-alert correlation during investigations.

---

## TUI Mode: Session & Memory Limitations

OpenSRE's interactive TUI (`opensre` command) has **no persistent memory or cross-session state** comparable to Hermes Agent:

| Capability | Hermes Agent | OpenSRE TUI |
|---|---|---|
| Current-session context | ✅ | ✅ (until `/clear` or `/reset`) |
| Cross-session memory | ✅ `memory` tool | ❌ |
| Session search | ✅ `session_search` | ❌ |
| User preferences | ✅ auto-injected | ❌ |
| Skills/procedural memory | ✅ Skills system | ❌ |

The TUI is a stateful LangGraph conversation within a single terminal session. Every `opensre investigate -i file.json` is an independent run. `/clear` and `/reset` only wipe the current conversation state — there is no durable storage.

### Web Platform Integration: WebSocket PTY Bridge

To embed OpenSRE TUI in a web platform (e.g., DFX dashboard), use a WebSocket + PTY session pool pattern:

```
Browser (xterm.js) ←→ WebSocket ←→ PTY ←→ opensre process
```

A lightweight gateway (FastAPI + `os.forkpty`) runs inside the opensre-agent pod. Each WebSocket connection spawns an independent `opensre` process in a pseudo-terminal. The browser renders output via xterm.js (handles ANSI escape codes natively). See `references/tui-websocket-bridge.md` for the full implementation pattern.

Key considerations:
- Max 3-5 concurrent sessions (each `opensre` process ≈ 500MB+)
- 30-minute TTL per session, auto-cleanup on disconnect
- TUI mode testing: describe alert in natural language, or use `/investigate tests/fixtures/alert.json`
- CLI mode (`opensre investigate -i file.json`) is better for automated regression testing

---

## End-to-End Test Pipeline

---

## CLI Commands Reference

| Command | Purpose |
|---------|---------|
| `opensre` | Interactive TUI shell (needs TTY) |
| `opensre onboard` | Configuration wizard |
| `opensre investigate -i <file>` | One-shot investigation |
| `opensre health` | LLM + integration health check |
| `opensre integrations list/setup/verify <name>` | Integration management |
| `opensre update/uninstall` | Version management |

### investigate Options

```
-i <file>           Alert JSON (required)
--print-template    Print template structure only
--service <name>    Override service name
--slack-thread <id> Associate Slack thread
--evaluate          Evaluation mode with scoring
```

### Interactive Shell Commands

`/help`, `/status`, `/clear`, `/reset`, `/trust`, `/effort low|medium|high|xhigh|max`, `/exit`

---

## Alert JSON Format

```json
{
  "title": "CPU throttling on payment-service",
  "severity": "critical",
  "service": "payment-service",
  "environment": "production",
  "metrics": {"cpu_throttle_pct": 85},
  "timeframe": "last 15 minutes",
  "links": {
    "dashboard": "https://grafana.example.com/d/...",
    "runbook": "https://wiki.example.com/runbooks/payment-cpu"
  }
}
```

Key: `service` maps to Loki label, `links.runbook` is read by OpenSRE and its steps are executed.

---

## Key References

- `references/monitoring-stack-docker.md` — Docker-based Prometheus + Loki + Grafana setup with pitfalls
- `references/k8s-monitoring-stack.yaml` — K8s-native Prometheus + Loki + Grafana deployment (ConfigMaps, Deployments, Services, NodePorts)
- `references/promtail-rbac.yaml` — ClusterRole + ClusterRoleBinding for Promtail pod discovery
- `references/pulsar-promtail-k8s.yaml` — Pulsar standalone + Promtail DaemonSet + Prometheus scrape config
- `references/pulsar-alert.json` — Example alert JSON with real Pulsar metric names
- `references/webhook-receiver.py` — In-pod Python webhook receiver (Alertmanager → OpenSRE bridge)
- `references/opensre-findings.md` — OpenSRE evaluation results, model comparison, load_dotenv fix history
- `references/opensre-air-gapped-k8s.md` — OpenSRE-specific air-gapped K8s deployment recipe with Chinese output patch notes
- `templates/alerting-prometheus-rules.yaml` — Pulsar alert rules (backlog, consumer count, rate drop)
- `templates/alerting-alertmanager.yaml` — Alertmanager ConfigMap + Deployment + Service
- `templates/alerting-prometheus-update.yaml` — Prometheus ConfigMap + Deployment with rules mount and alertmanager target
- Deploy YAML: `~/hermes-workplace/OpenSRE/k8s-deploy.yaml`
- Docker image tar: `~/hermes-workplace/OpenSRE/opensre-image.tar` (485MB)

## Pulsar Consumer Persistence Pitfall

**Pulsar consumers survive `kubectl exec` session disconnects.** If you run `pulsar-client consume` in a background process and exit the shell, the JVM process keeps running inside the container. Subsequent produce operations will have their messages consumed immediately → backlog stays at 0 → Prometheus alerts never fire.

```bash
# Check for zombie consumers
kubectl exec deploy/pulsar -n opensre -- bin/pulsar-admin topics stats persistent://public/default/test 2>/dev/null | python3 -c "
import sys,json; s=json.load(sys.stdin)
for n,sub in s.get('subscriptions',{}).items():
    print(f'{n}: backlog={sub[\"msgBacklog\"]} consumers={len(sub[\"consumers\"])}')
"

# Kill all Pulsar client processes
kubectl exec deploy/pulsar -n opensre -- bash -c "kill \$(jps | grep PulsarClientTool | awk '{print \$1}')" 2>/dev/null

# Verify consumer count = 0, then produce for backlog accumulation
kubectl exec deploy/pulsar -n opensre -- bin/pulsar-perf produce -r 500 -u http://localhost:8080 persistent://public/default/test --num-messages 50000 &
```


