# Hermes RAG MySQL 管理命令

## 启动确认
```bash
mysql -u root -p12345678 -e "USE hermes_rag; SHOW TABLES;"
```

## 常用查询
```bash
# 会话列表
mysql -u root -p12345678 hermes_rag -e "SELECT id, LEFT(session_key,8) AS skey, title, type, msg_count FROM (SELECT s.*, (SELECT COUNT(*) FROM chat_messages WHERE session_id=s.id) AS msg_count FROM chat_sessions s ORDER BY s.updated_at DESC LIMIT 20) t;"

# 某会话的消息
mysql -u root -p12345678 hermes_rag -e "SELECT role, LEFT(content,60) AS content, created_at FROM chat_messages WHERE session_id=(SELECT id FROM chat_sessions WHERE session_key='<KEY>') ORDER BY created_at;"

# 清理旧会话（30天前）
mysql -u root -p12345678 hermes_rag -e "DELETE FROM chat_sessions WHERE updated_at < DATE_SUB(NOW(), INTERVAL 30 DAY);"
```
