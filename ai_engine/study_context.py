"""Aggregate student productivity context from SQLite for the AI Study Assistant."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from database import academics_repo, analytics_repo, focus_repo, notifications_repo, tasks_repo, timetable_repo
from database.db import get_db


def build_student_context(
    available_hours: float = 3.0,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Collect current time, pending tasks, deadlines, timetable, and study history."""
    now = now_dt or datetime.now()
    today_iso = now.strftime("%Y-%m-%d")

    pending_tasks = tasks_repo.list_tasks(status="pending")
    completed_tasks = tasks_repo.list_tasks(status="completed")
    today_tasks = [t for t in pending_tasks if t["task_date"] == today_iso]
    overdue_tasks = [
        t
        for t in pending_tasks
        if (t["task_date"] < today_iso)
        or (t["task_date"] == today_iso and t["end_time"] <= now.strftime("%H:%M"))
    ]

    deadlines = [
        d for d in notifications_repo.list_deadlines() if not d["is_completed"]
    ] + [
        {
            "kind": "Assignment",
            "title": a["title"],
            "subject": a["subject"],
            "due_date": a["due_date"],
            "due_time": a["due_time"],
        }
        for a in academics_repo.list_assignments(status="pending")
    ] + [
        {
            "kind": "Exam",
            "title": e["title"],
            "subject": e["subject"],
            "due_date": e["exam_date"],
            "due_time": e["exam_time"],
        }
        for e in academics_repo.list_exams()
        if e["days_left"] >= 0
    ]
    task_deadlines = [
        {
            "kind": "Task Deadline",
            "title": t["title"],
            "subject": t["subject"],
            "due_date": t["deadline"],
            "priority": t["priority"],
        }
        for t in pending_tasks
        if t.get("deadline")
    ]

    today_breaks = timetable_repo.list_breaks(break_date=today_iso)
    analytics = analytics_repo.get_analytics_payload(date_str=today_iso, subject_scope="week")
    recent_focus = focus_repo.list_focus_history(limit=10)

    return {
        "current_datetime": now.strftime("%Y-%m-%d %H:%M (%A)"),
        "today_date": today_iso,
        "current_time_hhmm": now.strftime("%H:%M"),
        "available_hours": round(max(0.5, min(16.0, float(available_hours))), 1),
        "pending_tasks": pending_tasks,
        "completed_tasks_count": len(completed_tasks),
        "today_pending_tasks": today_tasks,
        "overdue_tasks": overdue_tasks,
        "today_breaks": today_breaks,
        "deadlines": deadlines,
        "task_deadlines": task_deadlines,
        "recent_focus_sessions": recent_focus,
        "analytics": analytics,
    }


def save_ai_message(
    feature_type: str,
    user_prompt: str,
    ai_response: str,
    source: str,
    warning: str = "",
) -> dict[str, Any]:
    """Persist an AI interaction in SQLite."""
    db = get_db()
    cur = db.execute(
        """
        INSERT INTO ai_conversations (feature_type, user_prompt, ai_response, source, warning)
        VALUES (?, ?, ?, ?, ?)
        """,
        (feature_type, user_prompt, ai_response, source, warning),
    )
    db.commit()
    row = db.execute(
        "SELECT * FROM ai_conversations WHERE id = ?", (int(cur.lastrowid),)
    ).fetchone()
    assert row is not None
    return {
        "id": row["id"],
        "feature_type": row["feature_type"],
        "user_prompt": row["user_prompt"],
        "ai_response": row["ai_response"],
        "source": row["source"],
        "warning": row["warning"],
        "created_at": row["created_at"],
    }


def list_ai_history(limit: int = 20) -> list[dict[str, Any]]:
    """Fetch recent AI Study Assistant conversation records."""
    db = get_db()
    rows = db.execute(
        """
        SELECT *
        FROM ai_conversations
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "feature_type": r["feature_type"],
            "user_prompt": r["user_prompt"],
            "ai_response": r["ai_response"],
            "source": r["source"],
            "warning": r["warning"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def clear_ai_history() -> None:
    """Clear stored AI conversation history."""
    db = get_db()
    db.execute("DELETE FROM ai_conversations")
    db.commit()
