# macOS LaunchAgent 管理

## 基本操作

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/<name>.plist   # 加载
launchctl bootout gui/$(id -u)/<label>    # 卸载
launchctl list | grep <label>             # 查看状态
```

## Plist 模板

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "...">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.example.service</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/binary</string>
        <string>--flag</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key>
    <dict><key>SuccessfulExit</key><false/></dict>
    <key>StandardOutPath</key><string>/path/to/stdout.log</string>
    <key>StandardErrorPath</key><string>/path/to/stderr.log</string>
</dict>
</plist>
```

## 关键陷阱

1. **kickstart 不重载代码**：`launchctl kickstart` 给进程发 SIGHUP，Python 进程不响应。改代码后必须 `bootout` → `sleep` → `bootstrap` 硬重启。

2. **.env 不自动注入**：launchd 不 source `.env`。需 `EnvironmentVariables` 显式传递，或代码延迟读取 .env 文件。

3. **Aqua session**：用户级 Agent 在 `~/Library/LaunchAgents/`，登录后运行，登出后停止。不需要 sudo。

## 本机已配置

| Label | 功能 |
|-------|------|
| `ai.hermes.gateway` | Hermes 飞书网关含 caffeinate 防休眠 |
| `ai.hermes.dashboard` | Dashboard :9119 |
| `com.natapp.client` | natapp 隧道 |
