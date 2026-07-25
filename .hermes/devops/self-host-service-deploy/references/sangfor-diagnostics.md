# 深信服 (Sangfor) macOS 端点诊断备忘

## 组件架构

```
办公安全助手.app (Omnipoint Secure Client, x86_64)
  └── aTrust.app (aTrustAgent, 零信任代理)
        ├── eaio_service (AIO 基础底座 v16.x)
        │     ├── saio_agent (核心代理进程)
        │     └── saio_xtunnel (RPC 隧道)
        ├── CSMonitor / CSAgent (VDI 客户端)
        └── saio_permguard (权限守护)
```

所有组件通过 `/Library/LaunchDaemons/` 下的 plist 注册为系统级守护进程。

## 诊断工具

自带诊断工具 `saioDiagnosisTool`，输出 JSON 报告。

### 报告关键字段解读

```json
{
  "allCategories": {
    "value": [{
      "id": 20000,           // 类别ID
      "name": "客户端健康检查",
      "diagnosisErrorItemids": [  // 失败的检查项
        "ItemAIOProcessRunningCheck",   // saio_agent 进程
        "ItemAIOServiceRunningCheck",   // 后台登录项
        "ItemHttpSrvCheck",             // HTTPS 服务
        "ItemRpcSrvCheck",              // RPC 服务
        "ItemSwgLoginStatus"            // SWG 认证
      ],
      "status": 2  // 0=未运行, 1=通过, 2=有错误
    }]
  }
}
```

### 常见故障链

| 根因 | 症状 | 修复 |
|------|------|------|
| macOS 登录项中 SANGFOR 被禁用 | 所有子进程标记 `disallowed`，saio_agent 起不来 | 系统设置→通用→登录项与扩展→启用 |
| Rosetta 未安装 | x86_64 二进制 (Omnipoint) 无法启动 | `softwareupdate --install-rosetta` |
| launchd plist 未加载 | 服务不存在 | `sudo launchctl bootstrap system <plist>` |

### macOS 登录项状态检查

```bash
# 查看 SANGFOR 相关登录项状态
sudo sfltool dumpbtm 2>/dev/null | grep -A10 -i sangfor

# 关键字段:
# Disposition: [disabled, allowed, not notified] → 被禁用
# Disposition: [enabled, allowed, notified]     → 正常
# Disposition: [enabled, disallowed, notified]  → 被系统拦截
```

### 进程验证

```bash
ps aux | grep -E 'saio_agent|saio_xtunnel|eaio_service|aTrustAgent|CSMonitor|Omnipoint'
```

## 注意事项

- **不要主动持久化**：用户明确不想让 agent 自动配置 launchd 守护。只在排查时临时启动。
- 安装路径固定为 `/Library/sangfor/` 和 `/Applications/办公安全助手.app`
- 诊断报告 JSON 的 `solution` 字段通常包含可直接执行的操作步骤
