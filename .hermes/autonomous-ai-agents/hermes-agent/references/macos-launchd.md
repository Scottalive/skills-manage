# macOS LaunchAgent 模式

Hermes 组件（gateway、dashboard、natapp 等）在 macOS 上通过用户级 LaunchAgent 实现开机自启和后台静默运行。

## plist 模板

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.example.service</string>

    <key>ProgramArguments</key>
    <array>
        <string>/path/to/binary</string>
        <string>--flag1</string>
        <string>--flag2</string>
    </array>

    <key>WorkingDirectory</key>
    <string>/path/to/workdir</string>

    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>...</string>
        <key>HERMES_HOME</key>
        <string>/Users/$USER/.hermes</string>
    </dict>

    <key>RunAtLoad</key>
    <true/>

    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
    </dict>

    <key>StandardOutPath</key>
    <string>/path/to/logs/out.log</string>

    <key>StandardErrorPath</key>
    <string>/path/to/logs/error.log</string>
</dict>
</plist>
```

## 关键字段

| 字段 | 值 | 说明 |
|------|-----|------|
| `RunAtLoad` | `true` | 登录时自动启动 |
| `KeepAlive.SuccessfulExit` | `false` | 崩溃/异常退出后自动重启。`true` = 正常退出也重启（不推荐） |
| `StandardOutPath` | 日志路径或 `/dev/null` | 标准输出。`/dev/null` 完全静默 |
| `StandardErrorPath` | 同上 | 错误输出 |

## 常用命令

```bash
# 加载（启动）
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.service.plist

# 卸载（停止）
launchctl bootout gui/$(id -u)/com.example.service

# 重启（kickstart = 停掉旧进程 + 立即启动新进程，保留 plist 不变）
launchctl kickstart gui/$(id -u)/com.example.service

# 查看状态
launchctl list | grep com.example

# 查看详细信息
launchctl print gui/$(id -u)/com.example.service

# 列出所有已加载的 Agent
launchctl list | grep -v "com.apple"
```

## 避免终端窗口弹出

LaunchAgent 默认在 Aqua session 运行，如果程序本身不创建窗口，就不会弹出终端。如果程序会创建终端（如 Python 脚本直接用 `python script.py` 启动），用以下方式避免：

```bash
# 方法 1：用 /bin/bash 调用 wrapper 脚本
<key>ProgramArguments</key>
<array>
    <string>/bin/bash</string>
    <string>/path/to/wrapper.sh</string>
</array>

# wrapper.sh 里用 exec 替换进程，不会留 bash 窗口
exec python -m my.module --arg
```

## caffeinate 防止休眠

如果需要在网关运行期间阻止 Mac 休眠，在 LaunchAgent 的 wrapper 脚本里加：

```bash
#!/bin/bash
caffeinate -i &
CAFFEINE_PID=$!

# 运行主程序
exec /path/to/binary --args

# 清理（如果程序不是用 exec 启动的）
kill $CAFFEINE_PID 2>/dev/null
```

`caffeinate -i` 防止空闲休眠，`-d` 防止显示器休眠。

## 调试

如果 LaunchAgent 一直重启（exit 1 → restart → exit 1 循环）：

```bash
# 1. 先卸载，防止反复重启刷日志
launchctl bootout gui/$(id -u)/com.example.service

# 2. 手动前台运行看实际错误
/path/to/binary --args

# 3. 查看错误日志
tail -50 ~/.hermes/logs/error.log

# 4. 修复后重新加载
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.service.plist
```

常见错误：
- `[Errno 48] address already in use` → 旧进程占着端口没死，先 `pkill` 再加载
- `permission denied` → plist 路径或日志目录权限不足
- 一直 `exit 1 → restart` → 手动前台运行看报错

## 实际部署的组件

| 组件 | plist | 端口 |
|------|-------|------|
| Hermes Gateway | `ai.hermes.gateway.plist` | — |
| Hermes Dashboard | `ai.hermes.dashboard.plist` | 9119 |
| natapp 隧道 | `com.natapp.client.plist` | — |
