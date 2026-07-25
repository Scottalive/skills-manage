# Multica PostgreSQL Schema Quick Reference

When the Web UI or REST API is unavailable (CSRF protection, session expiry, browser sandbox), bypass them by directly modifying the PostgreSQL database.

## Connection

```bash
docker exec multica-postgres-1 psql -U multica -d multica
```

## Key Tables

| Table | Purpose | Key columns |
|-------|---------|------------|
| `issue` | All issues/tasks | `number`, `status`, `title`, `description`, `workspace_id`, `assignee_id` |
| `autopilot` | Automation definitions | `title`, `description` (prompt), `status`, `assignee_id` |
| `autopilot_trigger` | Trigger schedules | Foreign key to `autopilot` |
| `agent` | Agent definitions | `name`, `instructions`, `workspace_id` |
| `workspace` | Workspace registry | `id`, `slug`, `name`, `issue_prefix` |

## Common Operations

### Move issue to different status
```sql
UPDATE issue SET status='in_progress'
WHERE number=1
AND workspace_id=(SELECT id FROM workspace WHERE slug='hermes');
```

Status values: `in_review`, `in_progress`, `todo`, `backlog`, `done`, `blocked`

### Update automation prompt
```sql
UPDATE autopilot SET description='new prompt text'
WHERE title='每日学习任务推送';
```
Restart backend container after updating: `docker compose -f docker-compose.selfhost.yml restart backend`

### List all tables
```sql
\dt
```

### Explore table columns
```sql
SELECT column_name FROM information_schema.columns WHERE table_name='issue';
```
