# Feishu (飞书) 接入指南

## 环境变量

在 `~/.hermes/.env` 中添加：

```
FEISHU_APP_ID=cli_xxxxxxxxxxxxxxxx
FEISHU_APP_SECRET=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

可选：
- `FEISHU_DOMAIN` — 默认 `feishu`，国际版用 `lark`
- `FEISHU_CONNECTION_MODE` — 默认 `websocket`，也可 `webhook`
- `FEISHU_ENCRYPT_KEY` — 飞书开放平台的事件加密 Key（可选）
- `FEISHU_VERIFICATION_TOKEN` — 飞书开放平台的 Verification Token（可选）
- `FEISHU_HOME_CHANNEL` — 设置默认回复频道（可选）

## 连接模式

### WebSocket 模式（默认，推荐）

Hermes 主动连接飞书服务器，**不需要公网回调 URL**。适合无法暴露公网端口的本地环境。

### Webhook 模式

飞书服务器推送事件到 Hermes。需要公网可访问的回调地址。

## 依赖安装

```bash
pip install 'lark-oapi>=1.5.3,<2' websockets qrcode
# 或
pip install 'hermes-agent[feishu]'
```

## 飞书开放平台配置

### 1. 创建应用

飞书开放平台 → 创建企业自建应用 → 获取 App ID 和 App Secret

### 2. 添加应用能力（机器人）

⚠️ **关键步骤，极易遗漏！** 仅创建应用 ≠ 拥有机器人。

飞书开放平台 → 你的应用 → 左侧「添加应用能力」→ 找到「**机器人**」→ 点击添加。

添加后，确认「权限管理」里自动开通了 `im:message` 和 `im:message:send_as_bot`。

API 验证：添加机器人前后，调用 `GET /open-apis/bot/v3/info` 的结果不同：
- 未添加：`{"code":11205,"msg":"app do not have bot"}`
- 已添加：返回 bot 的 open_id、activate_status、app_name 等信息

### 3. 权限配置

进入应用 → 权限管理，搜索并开通：

| 权限 | 用途 | 必需 |
|------|------|------|
| `im:message` | 读取用户消息 | ✅ |
| `im:message:send_as_bot` | 以机器人身份发送消息 | ✅ |
| `im:chat:read` | 读取群信息 | 推荐 |
| `admin:app.info:readonly` 或 `application:application:self_manage` | 获取机器人名称（群聊 @ 检测用） | 推荐 |

### 4. 事件订阅（WebSocket 模式）

⚠️ **关键步骤，极易遗漏！** 即使使用 WebSocket 模式（不需要回调 URL），也**必须**订阅事件。

飞书开放平台 → 你的应用 → 事件订阅：
1. 添加事件：**`im.message.receive_v1`**（接收消息）
2. 添加事件：**`card.action.trigger`**（卡片按钮回调）— 交互式审批卡片依赖此事件
3. **请求网址（Request URL）留空不填** — WebSocket 模式不需要回调地址
4. 保存

不订阅 `im.message.receive_v1` = 飞书不会推送任何消息到 WebSocket，Gateway 日志里永远看不到入站消息。
不订阅 `card.action.trigger` = 审批卡片的按钮可以显示但点击后飞书不推送回调，用户被迫使用 `/approve` 文本命令代替按钮。

### 5. 发布应用

权限和事件配置完成后 → 创建版本 → 发布。确认「可用范围」包含目标用户（企业自建应用默认仅管理员可见，需手动改为全员或指定范围）。

## 启动

```bash
hermes gateway run        # 前台测试
### clarify() 工具不可用

**`clarify()` 在飞书网关中完全不可用**，调用会返回 `Clarify tool is not available in this execution context`。需要用户确认时，直接用自然语言提问，让用户回复即可。

### 危险命令审批：支持交互卡片按钮

飞书网关已实现交互卡片审批（send_exec_approval -> _on_card_action_trigger），用户看到 4 个按钮而非必须输入 /approve。

前提条件：必须订阅 card.action.trigger 事件（见上方事件订阅步骤），否则按钮展示正常但点击无响应。

诊断方法：审批通过按钮点击时日志显示 Feishu button resolved 1 approval(s)...(choice=once)。若只有 User approved via /approve 而无 button resolved，说明 card.action.trigger 未订阅。

### 消息格式限制

飞书消息有长度上限，过长的表格会被截断。回复时优先用**精简表格**（列少、行少），或改用纯文本列表。关键信息不要依赖宽表格传达。

### 减少审批打断\n\n将审批模式改为 `smart`（自动放行低风险命令）：\n\n```bash\nhermes config set approvals.mode smart\nhermes gateway restart\n```\n\n## 常见问题

### "app do not have bot" (API 错误 11205)

机器人能力未启用。去飞书开放平台 → 应用 → 添加应用能力 → 添加「机器人」。

### "Unable to hydrate bot name"

未开通 `admin:app.info:readonly` 或 `application:application:self_manage` 权限。
不影响私聊，只影响群聊中精确检测 @提及。开通权限后重启 Gateway 即可。

### Gateway 重启后配置不生效

飞书配置通过环境变量加载，Gateway 启动时读取。修改 `.env` 后必须 `hermes gateway restart`。

### WebSocket 连接成功但在飞书发消息无响应

检查（按优先级）：
1. **是否订阅了 `im.message.receive_v1` 事件** — 事件订阅页面确认已添加，请求 URL 留空。这是最常见的遗漏，WebSocket 日志显示连接成功但没有任何事件推送就是因为没订阅。
2. 机器人能力是否已启用（应用→添加应用能力→机器人）
3. 应用是否已发布且可用范围包含当前用户
4. 权限 `im:message` 和 `im:message:send_as_bot` 是否已开通
5. `GATEWAY_ALLOW_ALL_USERS=true` 是否已设置（否则所有用户被拒绝）
6. Gateway 日志中是否有 `[Feishu] Connected in websocket mode`
7. **（⚠️ 2026-05 新增）Auxiliary 模型 API 端点失效** — 即使 WebSocket 正常、消息入站正常，辅助子模型（vision/title_generation 等）如果配置为 `provider: custom` + 空 `base_url`，会回退到 MiniMax 的 `api.minimax.io/anthropic`，该端点可能 404。诊断：`tail -40 ~/.hermes/logs/gateway.error.log | grep -E '404|provider=custom'`。修复：将 auxiliary 模型的 provider 改为与主模型一致的命名提供者（如 `dee-seek`），详细见 SKILL.md → Troubleshooting → Auxiliary models not working.

8. **（⚠️ 2026-05 新增）OpenClaw 飞书 WebSocket 静默断开** — 进程还在运行、HTTP 端口正常监听、/health 返回 200，但网关日志在最后一次 `[ws] reconnect` 后停止写入，飞书消息不再入站。这是 WebSocket 重连循环卡死的典型表现。

   诊断方法：
   ```bash
   # 检查进程存活但日志停滞
   ps aux | grep openclaw | grep gateway
   tail -30 ~/.openclaw/logs/gateway.log  # 最后一条是 [ws] reconnect 且无后续
   stat -f "%Sm" ~/.openclaw/logs/gateway.log  # 文件修改时间远晚于最后日志时间
   curl -s http://localhost:18789/health  # 返回 200 但不代表飞书连接正常
   ```

   修复：
   ```bash
   launchctl stop ai.openclaw.gateway
   sleep 2
   launchctl start ai.openclaw.gateway
   # 等待 8 秒后检查日志确认 WebSocket 重连成功
   tail -20 ~/.openclaw/logs/gateway.log | grep 'ws client ready'
   ```

   注意：OpenClaw 网关与 Hermes 网关是两套独立系统：
   - **OpenClaw**: 配置在 `~/.openclaw/openclaw.json`（appId 存储在 `channels.feishu.accounts.default`），日志在 `~/.openclaw/logs/gateway.log`，launchd 服务名 `ai.openclaw.gateway`
   - **Hermes**: 配置在 `~/.hermes/.env`（`FEISHU_APP_ID`），日志在 `~/.hermes/logs/gateway.log`，launchd 服务名 `ai.hermes.gateway`
   - 两者使用**不同的飞书应用**，不要混淆 appId 来排查
