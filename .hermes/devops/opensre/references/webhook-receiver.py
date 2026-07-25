#!/usr/bin/env python3
"""Alertmanager webhook -> OpenSRE investigate bridge.

Runs as a background process inside the opensre-agent pod.
Receives Alertmanager webhook POST at /alert, converts to alert.json,
and launches opensre investigate via subprocess.
"""
import json, subprocess, threading, os
from http.server import HTTPServer, BaseHTTPRequestHandler

SEVERITY_MAP = {"critical": "critical", "warning": "warning", "info": "info"}


def build_alert_json(payload: dict) -> str | None:
    """Convert Alertmanager webhook payload to OpenSRE alert.json."""
    alerts = payload.get("alerts", [])
    if not alerts:
        return None
    first = alerts[0]
    labels = first.get("labels", {})
    annotations = first.get("annotations", {})

    title = labels.get("alertname", "Unknown Alert")
    severity = SEVERITY_MAP.get(labels.get("severity", "warning"), "warning")
    service = labels.get("service", "unknown")

    # Parse metrics from annotations.description (e.g., "backlog=5000, namespace=opensre")
    metrics = {}
    desc = annotations.get("description", "")
    for part in desc.split(","):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            try:
                metrics[k.strip()] = float(v.strip())
            except ValueError:
                metrics[k.strip()] = v.strip()

    alert = {
        "title": title,
        "severity": severity,
        "service": service,
        "environment": "production",
        "metrics": metrics,
        "timeframe": "last 15 minutes",
        "links": {"generatorURL": first.get("generatorURL", "")},
    }
    return json.dumps(alert, ensure_ascii=False)


def run_investigate(alert_json_str: str):
    """Launch opensre investigate in the pod."""
    print("=== INVESTIGATE START ===", flush=True)
    result = subprocess.run(
        ["uv", "run", "--no-sync", "opensre", "investigate", "-i", "/dev/stdin"],
        input=alert_json_str,
        text=True,
        timeout=300,
        cwd="/app",
        env={**os.environ, "UV_NO_SYNC": "1"},
    )
    print(f"=== INVESTIGATE DONE exit={result.returncode} ===", flush=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # suppress access log noise

    def do_POST(self):
        if self.path != "/alert":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)

        try:
            payload = json.loads(body)
            alert_json = build_alert_json(payload)
            if alert_json is None:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error":"no alerts"}')
                return
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error":"bad json"}')
            return

        # Respond immediately, investigate in background thread
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"accepted"}')
        threading.Thread(target=run_investigate, args=(alert_json,), daemon=True).start()

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")


if __name__ == "__main__":
    print("[webhook] Starting on :8080", flush=True)
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
