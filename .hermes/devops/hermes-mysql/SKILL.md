---
name: hermes-mysql
description: Hermes 知识库的 MySQL 会话管理 — 数据库位置、表结构、连接配置
version: 1.0.0
---

# Hermes MySQL 会话存储

## 依赖

**`cryptography` 包必须安装**。MySQL 8.0+ 默认使用 `caching_sha2_password` 认证，pymysql 需要此包。缺失时报错：

```
RuntimeError: 'cryptography' package is required for sha256_password or caching_sha2_password auth methods
```

修复: `pip3 install cryptography`，重启服务。系统 Python 升级版本后会丢失，需重装。

## 数据库

- 库名: `hermes_rag`
- 字符集: `utf8mb4` / `utf8mb4_unicode_ci`
- 连接: `pymysql`，配置写在 `~/.hermes/model_config.json`

### 连接信息

```json
{
  "mysql_host": "127.0.0.1",
  "mysql_port": 3306,
  "mysql_user": "root",
  "mysql_password": "12345678"
}
```

若 config 中没有则使用上述默认值。

用户: root / 12345678，允许在 hermes_rag 库内自由操作。

## 表结构

```sql
CREATE TABLE chat_sessions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_key VARCHAR(36) UNIQUE NOT NULL,  -- UUID
    title VARCHAR(200),
    type VARCHAR(10) DEFAULT 'chat',          -- 'chat' 或 'rag'
    model VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE chat_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    role VARCHAR(20) NOT NULL,                -- user / assistant
    content LONGTEXT,                       -- 4GB for very long responses
    thinking LONGTEXT,                      -- 4GB for reasoning content
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE,
    INDEX idx_session (session_id, created_at)
);
```

## Python 接口

`~/.hermes/chat_store.py` 提供：

```python
from chat_store import *

# 会话
key = create_session("chat", model="deepseek-chat", title="测试")
sessions = list_sessions("chat", limit=50)
get_session(key)
update_session_title(key, "新标题")
touch_session(key)      # 更新时间戳
delete_session(key)     # CASCADE 删除消息

# 消息
add_message(key, "user", "你好")
add_message(key, "assistant", "你好！", thinking="思考中...")
messages = get_messages(key)         # 全部消息
messages = get_last_n_messages(key, 5)  # 最后5条
```

## 管理命令

```bash
# 测试连接
python3 ~/.hermes/chat_store.py test

# 列出会话
python3 ~/.hermes/chat_store.py list

# 直连 MySQL
mysql -u root -p12345678 hermes_rag
```
