# Prometheus + Loki + Grafana — Docker Setup (no compose)

For servers without `docker-compose`. All commands use absolute paths — replace paths as needed.

## Prerequisites

- Docker installed and running
- Directory structure:
  ```
  ~/monitoring-stack/
  ├── prometheus/prometheus.yml
  ├── loki/loki-config.yaml
  └── grafana/  (optional, for datasource provisioning)
  ```

---

## Step 1: Prometheus

```bash
mkdir -p ~/monitoring-stack/prometheus

cat > ~/monitoring-stack/prometheus/prometheus.yml << 'EOF'
global:
  scrape_interval: 15s
scrape_configs:
  - job_name: "prometheus"
    static_configs:
      - targets: ["localhost:9090"]
EOF

# VERIFY: file must be a regular file, NOT a directory
file ~/monitoring-stack/prometheus/prometheus.yml
# Expected output: "ASCII text"

docker run -d --name prometheus --restart unless-stopped \
  -p 9090:9090 \
  -v /absolute/path/to/monitoring-stack/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml \
  prom/prometheus:v2.55.0 \
  --config.file=/etc/prometheus/prometheus.yml --web.enable-lifecycle
```

Verify: `curl http://localhost:9090/-/healthy`

---

## Step 2: Loki

```bash
mkdir -p ~/monitoring-stack/loki

cat > ~/monitoring-stack/loki/loki-config.yaml << 'EOF'
auth_enabled: false
server:
  http_listen_port: 3100
common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    instance_addr: 127.0.0.1
    kvstore:
      store: inmemory
schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h
EOF

docker run -d --name loki --restart unless-stopped \
  -p 3100:3100 \
  -v /absolute/path/to/monitoring-stack/loki/loki-config.yaml:/etc/loki/loki-config.yaml \
  grafana/loki:3.2.0 \
  -config.file=/etc/loki/loki-config.yaml
```

Verify: `curl http://localhost:3100/ready` → should return `ready`

---

## Step 3: Grafana

```bash
docker run -d --name grafana --restart unless-stopped \
  -p 3000:3000 \
  -e GF_SECURITY_ADMIN_USER=admin \
  -e GF_SECURITY_ADMIN_PASSWORD=admin \
  grafana/grafana:11.3.0
```

Manual setup in Grafana UI (`http://<host>:3000`, admin/admin):
1. Connections → Data sources → Add data source
2. Prometheus: URL `http://<host>:9090`
3. Loki: URL `http://<host>:3100`

---

## Step 4: Create Grafana Service Account Token (for OpenSRE)

1. Grafana UI → Administration → Service accounts
2. Add service account → Role: **Viewer** (read-only is sufficient)
3. Add token → copy the `glsa_...` token

---

## Step 5: Wire into OpenSRE K8s ConfigMap

```bash
kubectl edit configmap opensre-config -n opensre
```

Add under `data:`:
```yaml
  GRAFANA_INSTANCE_URL: "http://<grafana-host>:3000"
  GRAFANA_READ_TOKEN: "glsa_xxxxxxxxxx"
```

Then restart:
```bash
kubectl delete pod -n opensre -l app=opensre-agent
```

---

## PITFALLS (from real failures)

### Pitfall 1: Relative path in `-v`
```
❌ docker run -v prometheus/prometheus.yml:/etc/prometheus/prometheus.yml ...
   Error: "includes invalid characters for a local volume name"
✅ docker run -v /absolute/path/to/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml ...
```

### Pitfall 2: Tilde in `-v`
```
❌ docker run -v ~/monitoring-stack/prometheus/prometheus.yml:...
   May fail silently or produce "not a directory"
✅ docker run -v /root/monitoring-stack/prometheus/prometheus.yml:...
   Or use $(pwd) if already in the right directory
```

### Pitfall 3: Config file is actually a directory
```
❌ Error: "not a directory" — Are you trying to mount a directory onto a file?
   Cause: `prometheus.yml` was accidentally created as a directory (mkdir)
   Fix: rm -rf the directory, recreate as a file with cat >
   Verify: file prometheus.yml → must say "ASCII text", NOT "directory"
```

### Pitfall 4: Overlay2 residue after failed mount
Always `docker rm -f <container>` before retrying a failed `docker run`. Old overlay2 layers can cause spurious mount errors.
