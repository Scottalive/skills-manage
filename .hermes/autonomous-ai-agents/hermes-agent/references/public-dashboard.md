# 通过 natapp 公网暴露 Dashboard

## 场景

需要从公网访问本地 Hermes Dashboard（端口 9119），实现远程管理。

## 架构

```
公网 → natapp 隧道(y4e26d28.natappfree.cc) → 本地 Dashboard(0.0.0.0:9119)
```

## 步骤

### 1. 安装 natapp

```bash
# 下载到 /opt/natapp/
# 配置 authtoken（natapp.cn 获取）
```

### 2. 创建 natapp LaunchAgent

`~/Library/LaunchAgents/com.natapp.client.plist`:

```xml
<key>ProgramArguments</key>
<array>
    <string>/opt/natapp/natapp</string>
    <string>-authtoken=YOUR_TOKEN</string>
    <string>-log=none</string>
    <string>-loglevel=ERROR</string>
</array>
```

### 3. 配置 natapp.cn 隧道

- natapp.cn → 我的隧道 → 编辑
- 本地端口：`9119`
- 保存后客户端自动重连

### 4. 修改 Dashboard 绑定

Dashboard 默认只绑 `127.0.0.1`，需要改为 `0.0.0.0` 并加 `--insecure`：

```bash
# LaunchAgent 里加这些参数
hermes dashboard --no-open --host 0.0.0.0 --insecure
```

**`--host 0.0.0.0` 必须搭配 `--insecure`**，否则 `web_server.py` 的 `start_server()` 会拒绝启动（line 4033-4037）。

### 5. Host 头校验

Dashboard 的 `_is_accepted_host()` 函数（web_server.py line 150-183）：
- 绑定 `127.0.0.1` → 只接受 localhost/127.0.0.1/::1 的 Host 头
- 绑定 `0.0.0.0` → 接受任意 Host 头（`line 182: return True`）

如果收到 `Invalid Host header` 错误，检查 LaunchAgent 是否确实绑定了 `0.0.0.0` 且加了 `--insecure`。

### 6. 验证

```bash
curl -s http://y4e26d28.natappfree.cc/api/status
```

## 安全警告

Dashboard BasicAuth 已被 Local Portal Gateway 替代。Dashboard 本身不再有认证（注释掉 `HERMES_DASHBOARD_PASSWORD`），所有认证由 Portal(:9188) 统一处理。

**旧缓解措施（已废弃）**：
- natapp.cn 隧道配置里加 IP 白名单
- 临时关闭 public bind：`launchctl bootout gui/$(id -u)/ai.hermes.dashboard` 然后手动启动 `hermes dashboard`（不加 --host 0.0.0.0）
- 用完即关
