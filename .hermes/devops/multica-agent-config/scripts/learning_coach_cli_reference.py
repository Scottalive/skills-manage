#!/usr/bin/env python3
"""
学习教练 CLI v2 — Canonical reference implementation.
See multica-agent-config skill for full design doc.

This file is the living reference. The deployed copy lives at:
  ~/.hermes/learning_coach.py
"""

import sqlite3, json, sys, os, random
from datetime import datetime, date

DB = os.path.expanduser("~/.hermes/learning_coach.db")
SYLLABUS = os.path.expanduser("~/.hermes/learning_syllabus.yaml")

RANK_SCORES = {"青铜": 0, "白银": 300, "黄金": 600, "钻石": 850}
LEVEL_UP = 300

DOMAIN_NAMES = {
    "python": "Python 工程", "llm": "LLM 原理", "agent": "Agent 设计",
    "engineering": "工程实战", "tools": "AI 工具链", "comprehensive": "综合挑战"
}
DOMAIN_ICONS = {
    "python": "🐍", "llm": "🧠", "agent": "🤖",
    "engineering": "🔧", "tools": "🛠", "comprehensive": "⚔️"
}

def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def _next_rank(current):
    order = ["青铜", "白银", "黄金", "钻石"]
    try:
        idx = order.index(current)
        return order[idx + 1] if idx < len(order) - 1 else "钻石"
    except ValueError:
        return "白银"

# ============================================================
# COMMANDS
# ============================================================

def cmd_daily_plan():
    """Output full daily learning plan with resources + challenge prompt."""
    today = date.today().isoformat()
    weekday = date.today().weekday()
    
    conn = _conn()
    c = conn.cursor()
    
    existing = c.execute("SELECT id FROM daily_tasks WHERE date=?", (today,)).fetchone()
    if existing:
        row = c.execute("SELECT * FROM daily_tasks WHERE id=?", (existing[0],)).fetchone()
        conn.close()
        plan = {
            "status": "exists", "id": row["id"], "date": row["date"],
            "domain": row["domain"], "description": row["task_description"],
            "detail_json": json.loads(row["detail_json"]) if row["detail_json"] else {},
            "status": row["status"],
        }
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    
    # Plan type by weekday
    if weekday in [0, 1, 3]:   # Mon, Tue, Thu
        plan_type, time_budget = "light", 30
    elif weekday in [2, 4]:    # Wed, Fri
        plan_type, time_budget = "deep", 60
    else:                      # Sat, Sun
        plan_type, time_budget = "weekend", 90
    
    # Find next uncompleted module — weakest domain, matching rank
    skill = c.execute("SELECT domain, rank, score FROM skill_tree ORDER BY score ASC LIMIT 1").fetchone()
    domain = skill["domain"] if skill else "python"
    rank = skill["rank"] if skill else "青铜"
    
    module = c.execute(
        "SELECT * FROM learning_modules WHERE domain=? AND rank=? AND completed=0 ORDER BY id LIMIT 1",
        (domain, rank)
    ).fetchone()
    if not module:
        module = c.execute("SELECT * FROM learning_modules WHERE completed=0 ORDER BY id LIMIT 1").fetchone()
    
    if not module:
        conn.close()
        print(json.dumps({"status": "all_done", "message": "所有现有模块已完成！"}, ensure_ascii=False))
        return
    
    resources = json.loads(module["resources"])
    domain_name = DOMAIN_NAMES.get(module["domain"], module["domain"])
    
    # Build resource links
    resource_lines = []
    for r in resources:
        icon = "🎬" if r["type"] == "video" else "📄"
        resource_lines.append(f"- {icon} [{r['title']}]({r['url']}) （约 {r['minutes']} 分钟）")
    
    plan = {
        "status": "new_plan",
        "date": today, "plan_type": plan_type,
        "time_budget_minutes": time_budget,
        "module_id": module["id"],
        "domain": module["domain"], "domain_name": domain_name,
        "domain_icon": DOMAIN_ICONS.get(module["domain"], "📚"),
        "rank": module["rank"], "topic": module["topic"],
        "estimated_minutes": module["estimated_total_minutes"],
        "resources": resources,
        "challenge_prompt": (
            f"用户刚学习了「{module['topic']}」"
            f"（{domain_name}，段位 {module['rank']}）。"
            f"请出一道检验题：编程题、概念辨析题或场景应用题。"
            f"题目应与刚学的内容直接相关。难度适配 {module['rank']} 段位。"
        ),
        "learning_guide": (
            "## 📖 今日学习：" + module["topic"] + "\n\n"
            "**领域**：" + DOMAIN_ICONS.get(module["domain"], "") + " " + domain_name + " | "
            "**段位**：" + module["rank"] + " | "
            "**预计耗时**：" + str(module["estimated_total_minutes"]) + " 分钟\n\n"
            "### 学习材料\n\n"
            + "\n".join(resource_lines)
            + "\n\n### ✅ 学习检查\n"
            "学完后，回复「挑战 " + domain_name + "」开始检验。"
        ),
    }
    
    now = datetime.now().isoformat()
    c.execute(
        "INSERT INTO daily_tasks (date, domain, module_id, plan_type, task_description, detail_json, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (today, module["domain"], module["id"], plan_type,
         f"📖 {module['topic']}", json.dumps(plan, ensure_ascii=False), now)
    )
    conn.commit(); conn.close()
    print(json.dumps(plan, ensure_ascii=False, indent=2))


def cmd_next_modules():
    conn = _conn()
    modules = conn.execute(
        """SELECT m.*, s.rank as current_rank 
           FROM learning_modules m LEFT JOIN skill_tree s ON m.domain = s.domain
           WHERE m.completed=0 
           ORDER BY CASE m.rank WHEN '青铜' THEN 0 WHEN '白银' THEN 1 
                    WHEN '黄金' THEN 2 WHEN '钻石' THEN 3 END, m.id LIMIT 10"""
    ).fetchall()
    conn.close()
    print(json.dumps([{
        "id": m["id"], "domain": m["domain"],
        "domain_name": DOMAIN_NAMES.get(m["domain"], m["domain"]),
        "icon": DOMAIN_ICONS.get(m["domain"], "📚"),
        "rank": m["rank"], "current_rank": m["current_rank"],
        "topic": m["topic"], "estimated_minutes": m["estimated_total_minutes"],
    } for m in modules], ensure_ascii=False, indent=2))


def cmd_complete(module_id):
    conn = _conn(); c = conn.cursor(); now = datetime.now().isoformat()
    module = c.execute("SELECT * FROM learning_modules WHERE id=?", (module_id,)).fetchone()
    if not module:
        print(json.dumps({"error": f"模块 {module_id} 不存在"}, ensure_ascii=False)); conn.close(); return
    c.execute("UPDATE learning_modules SET completed=1, completed_at=? WHERE id=?", (now, module_id))
    conn.commit(); conn.close()
    print(json.dumps({"status": "completed", "module_id": module_id,
                       "topic": module["topic"], "domain": DOMAIN_NAMES.get(module["domain"], module["domain"]),
                       "completed_at": now}, ensure_ascii=False))


def cmd_progress():
    conn = _conn(); c = conn.cursor()
    total = c.execute("SELECT COUNT(*) as cnt FROM learning_modules").fetchone()["cnt"]
    completed = c.execute("SELECT COUNT(*) as cnt FROM learning_modules WHERE completed=1").fetchone()["cnt"]
    skills = c.execute("SELECT domain, rank, score, total_challenges, total_passed FROM skill_tree ORDER BY score DESC").fetchall()
    ws = date.today().replace(day=date.today().day - date.today().weekday()).isoformat()
    week = c.execute("SELECT COUNT(*) as cnt, AVG(score) as avg FROM challenge_log WHERE created_at >= ?", (ws,)).fetchone()
    recent = c.execute("SELECT date, task_description, status FROM daily_tasks ORDER BY date DESC LIMIT 7").fetchall()
    conn.close()
    print(json.dumps({
        "module_progress": f"{completed}/{total}",
        "completion_rate": round(completed/total*100,1) if total else 0,
        "skill_tree": [{"domain": s["domain"], "name": DOMAIN_NAMES.get(s["domain"], s["domain"]),
                         "icon": DOMAIN_ICONS.get(s["domain"], "📚"), "rank": s["rank"],
                         "score": s["score"], "challenges": s["total_challenges"], "passed": s["total_passed"]} for s in skills],
        "week_stats": {"challenge_count": week["cnt"] or 0, "average_score": round(week["avg"],1) if week["avg"] else 0},
        "recent_days": [{"date": d["date"], "task": d["task_description"], "status": d["status"]} for d in recent],
    }, ensure_ascii=False, indent=2))


def cmd_challenge(domain, rank=None):
    conn = _conn(); c = conn.cursor()
    if not rank:
        skill = c.execute("SELECT rank FROM skill_tree WHERE domain=?", (domain,)).fetchone()
        rank = skill["rank"] if skill else "青铜"
    modules = c.execute("SELECT topic FROM learning_modules WHERE domain=? AND rank=? AND completed=0 LIMIT 5", (domain, rank)).fetchall()
    if not modules:
        modules = c.execute("SELECT topic FROM learning_modules WHERE domain=? LIMIT 5", (domain,)).fetchall()
    topics = [m["topic"] for m in modules] if modules else ["基础知识"]
    conn.close()
    print(json.dumps({
        "domain": domain, "domain_name": DOMAIN_NAMES.get(domain, domain),
        "domain_icon": DOMAIN_ICONS.get(domain, "📚"), "rank": rank,
        "topics_covered": topics,
        "prompt": f"用户正在挑战「{DOMAIN_NAMES.get(domain, domain)}」领域（段位 {rank}）。"
                  f"已学/在学主题：{', '.join(topics)}。"
                  f"请出一道 {rank} 段位的题目。可以是编程题、概念辨析题、或场景应用题。"
    }, ensure_ascii=False, indent=2))


def cmd_record_score(domain, challenge_type, score, max_score, passed, feedback):
    score, max_score, passed = int(score), int(max_score), int(passed)
    conn = _conn(); c = conn.cursor()
    skill = c.execute("SELECT * FROM skill_tree WHERE domain=?", (domain,)).fetchone()
    if not skill:
        print(json.dumps({"error": f"未知领域: {domain}"}, ensure_ascii=False)); conn.close(); return
    now = datetime.now().isoformat()
    c.execute("INSERT INTO challenge_log (domain, challenge_type, rank_at_time, score, max_score, passed, feedback, created_at, completed_at) VALUES (?,?,?,?,?,?,?,?,?)",
              (domain, challenge_type, skill["rank"], score, max_score, passed, feedback, now, now))
    new_score = skill["score"] + score
    old_rank, new_rank = skill["rank"], skill["rank"]
    for rn, th in sorted(RANK_SCORES.items(), key=lambda x: x[1], reverse=True):
        if new_score >= th: new_rank = rn; break
    c.execute("UPDATE skill_tree SET score=?, rank=?, total_challenges=total_challenges+1, total_passed=total_passed+?, updated_at=? WHERE domain=?",
              (new_score, new_rank, passed, now, domain))
    today = date.today().isoformat()
    c.execute("UPDATE daily_tasks SET status='completed', score=?, completed_at=? WHERE date=? AND domain=? AND status='pending'",
              (score, now, today, domain))
    conn.commit(); conn.close()
    print(json.dumps({
        "status": "recorded", "domain": domain, "score_added": score, "total_score": new_score,
        "old_rank": old_rank, "new_rank": new_rank, "rank_up": new_rank != old_rank,
        "to_next": LEVEL_UP - (new_score % LEVEL_UP),
    }, ensure_ascii=False))


# ... exam-check, exam-pass, weekly-report, syllabus, roadmap follow same pattern ...


# ============================================================
# MAIN DISPATCH
# ============================================================
if __name__ == "__main__":
    COMMANDS = {
        "daily-plan": cmd_daily_plan,
        "next-module": cmd_next_modules,
        "progress": cmd_progress,
    }
    if len(sys.argv) < 2:
        print("Commands: daily-plan | next-module | complete <id> | progress | challenge <domain> [rank] | score ... | exam-check ... | exam-pass ... | weekly-report | syllabus | roadmap")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "complete":
        cmd_complete(int(sys.argv[2]))
    elif cmd == "challenge":
        cmd_challenge(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == "score":
        cmd_record_score(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], " ".join(sys.argv[7:]))
    elif cmd in ("exam-check", "exam-pass", "weekly-report", "syllabus", "roadmap"):
        globals()[f"cmd_{cmd.replace('-','_')}"](sys.argv[2:] if len(sys.argv) > 2 else ())
    elif cmd in COMMANDS:
        COMMANDS[cmd]()
    else:
        print(json.dumps({"error": f"未知命令: {cmd}"}, ensure_ascii=False))
