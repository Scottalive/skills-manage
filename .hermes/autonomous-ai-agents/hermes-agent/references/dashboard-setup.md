# Hermes Dashboard 配置手册

## 开机自启（macOS LaunchAgent）

```bash
# 创建 LaunchAgent plist
cat > ~/Library/LaunchAgents/ai.hermes.dashboard.plist << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>ai.hermes.dashboard</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/venv/bin/python</string>
        <string>-m</string>
        <string>hermes_cli.main</string>
        <string>dashboard</string>
        <string>--no-open</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key>
    <dict><key>SuccessfulExit</key><false/></dict>
    <key>StandardOutPath</key><string>/Users/USER/.hermes/logs/dashboard.log</string>
    <key>StandardErrorPath</key><string>/Users/USER/.hermes/logs/dashboard.error.log</string>
</dict>
</plist>
EOF

launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.dashboard.plist
```

## 公网暴露（natapp 内网穿透）

### natapp 隧道配置

1. natapp.cn 网站 → 我的隧道 → 修改 **本地端口** 为 9119
2. natapp 客户端会自动重连

### Dashboard 绑定改造

natapp 转发时，Host header 会变成 natapp 域名，但 Dashboard 默认只接受 localhost。

**必须添加 `--host 0.0.0.0 --insecure`：**

```xml
<string>dashboard</string>
<string>--no-open</string>
<string>--host</string>
<string>0.0.0.0</string>
<string>--insecure</string>
```

### 重启方式

不能用 `launchctl kickstart`（Python/FastAPI 不响应 SIGHUP）：

```bash
# 正确：硬重启
launchctl bootout gui/$(id -u)/ai.hermes.dashboard
pkill -9 -f "hermes_cli.main dashboard"
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.dashboard.plist
```

## HTTP Basic Auth 认证

Dashboard 本身无认证机制，暴露公网需加密码保护。

### 设置密码

```bash
echo 'HERMES_DASHBOARD_PASSWORD=你的密码' >> ~/.hermes/.env
```

### 代码实现

在 `hermes_cli/web_server.py` 添加 Basic Auth 中间件（已内置在 0.12.0+）：

```python
_DASHBOARD_PASSWORD: Optional[str] = None  # lazy-loaded from .env

def _get_dashboard_password() -> str:
    global _DASHBOARD_PASSWORD
    if _DASHBOARD_PASSWORD is None:
        from hermes_cli.config import load_env
        load_env()
        _DASHBOARD_PASSWORD = os.environ.get("HERMES_DASHBOARD_PASSWORD", "")
    return _DASHBOARD_PASSWORD

@app.middleware("http")
async def dashboard_basic_auth_middleware(request, call_next):
    password_required = _get_dashboard_password()
    if not password_required:
        return await call_next(request)
    if request.url.path == "/api/pty":
        return await call_next(request)
    auth = request.headers.get("authorization", "")
    if auth.startswith("Basic "):
        creds = base64.b64decode(auth[6:]).decode("utf-8")
        _, _, password = creds.partition(":")
        if secrets.compare_digest(password, password_required):
            return await call_next(request)
    return JSONResponse(status_code=401,
        content={"detail": "Authentication required"},
        headers={"WWW-Authenticate": 'Basic realm="Hermes Dashboard"'})
```

### 改密码

```bash
sed -i '' 's/HERMES_DASHBOARD_PASSWORD=.*/HERMES_DASHBOARD_PASSWORD=新密码/' ~/.hermes/.env
# 然后硬重启 Dashboard
```

### 关闭认证

当 Dashboard 前面有反向代理网关（如 Portal）负责认证时，可关闭 Dashboard 自身的 BasicAuth：

```bash
# 注释掉密码（或删除该行）
sed -i '' 's/^HERMES_DASHBOARD_PASSWORD=/#HERMES_DASHBOARD_PASSWORD=/' ~/.hermes/.env

# 硬重启 Dashboard（FastAPI 不响应 SIGHUP）
launchctl bootout gui/$(id -u)/ai.hermes.dashboard
pkill -9 -f "hermes_cli.main dashboard"
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.hermes.dashboard.plist

# 验证 200 而非 401
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:9119/api/status
```

### 验证

```bash
# 无密码 → 401
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:9119/api/status
# 正确密码 → 200
curl -s -o /dev/null -w "%{http_code}" -u "admin:密码" http://127.0.0.1:9119/api/status
```

## natapp 客户端自启

natapp 内建 `-service install` 需要 sudo 写入系统 LaunchDaemon。推荐用用户级 LaunchAgent：

```bash
cat > ~/Library/LaunchAgents/com.natapp.client.plist << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.natapp.client</string>
    <key>ProgramArguments</key>
    <array>
        <string>/opt/natapp/natapp</string>
        <string>-authtoken=YOUR_TOKEN</string>
        <string>-log=none</string>
        <string>-loglevel=ERROR</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key>
    <dict><key>SuccessfulExit</key><false/></dict>
    <key>StandardOutPath</key><string>/dev/null</string>
    <key>StandardErrorPath</key><string>/dev/null</string>
</dict>
</plist>
EOF

launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.natapp.client.plist
```

重启用 `launchctl kickstart gui/$(id -u)/com.natapp.client`。
