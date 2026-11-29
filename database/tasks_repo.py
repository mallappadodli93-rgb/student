"""SQLite repository, validation, and scheduling helpers for tasks."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import sqlite3
from typing import Any

from .db import get_db


VALID_PRIORITIES = ("High", "Medium", "Low")


class TaskValidationError(ValueError):
    """Raised when task input fields or time ranges are invalid."""

    def __init__(self, message: str, status_code: int = 400, conflict: dict | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.conflict = conflict


def _parse_date(value: str, field_label: str, required: bool = True) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        if required:
            raise TaskValidationError(f"{field_label} is required.")
        return ""
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise TaskValidationError(f"{field_label} must use YYYY-MM-DD format.") from exc
    return cleaned


def _parse_time(value: str, field_label: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise TaskValidationError(f"{field_label} is required.")
    try:
        parsed = datetime.strptime(cleaned, "%H:%M")
    except ValueError as exc:
        raise TaskValidationError(f"{field_label} must use HH:MM (24-hour) format.") from exc
    return parsed.strftime("%H:%M")


def _time_minutes(time_str: str) -> int:
    hours, minutes = map(int, time_str.split(":"))
    return hours * 60 + minutes


def _duration_hours(start_time: str, end_time: str) -> float:
    return max(0.0, (_time_minutes(end_time) - _time_minutes(start_time)) / 60.0)


def validate_task_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize incoming task JSON payload."""
    if not isinstance(payload, dict):
        raise TaskValidationError("Invalid JSON request body.")

    title = str(payload.get("title", "")).strip()
    if not title:
        raise TaskValidationError("Task title is required.")
    if len(title) > 140:
        raise TaskValidationError("Task title must be 140 characters or fewer.")

    subject = str(payload.get("subject", "")).strip()
    if not subject:
        raise TaskValidationError("Subject name is required.")
    if len(subject) > 80:
        raise TaskValidationError("Subject name must be 80 characters or fewer.")

    description = str(payload.get("description", "")).strip()
    if len(description) > 1000:
        raise TaskValidationError("Task description must be 1000 characters or fewer.")

    task_date = _parse_date(str(payload.get("task_date", "")), "Task date", required=True)
    start_time = _parse_time(str(payload.get("start_time", "")), "Start time")
    end_time = _parse_time(str(payload.get("end_time", "")), "End time")

    if _time_minutes(end_time) <= _time_minutes(start_time):
        raise TaskValidationError("End time must be strictly after start time.")

    priority = str(payload.get("priority", "Medium")).strip().title()
    if priority not in VALID_PRIORITIES:
        raise TaskValidationError("Priority must be High, Medium, or Low.")

    deadline = _parse_date(str(payload.get("deadline", "")), "Deadline", required=False)

    raw_completed = payload.get("is_completed", False)
    is_completed = 1 if bool(raw_completed) else 0

    return {
        "title": title,
        "subject": subject,
        "description": description,
        "task_date": task_date,
        "start_time": start_time,
        "end_time": end_time,
        "priority": priority,
        "deadline": deadline,
        "is_completed": is_completed,
    }


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    duration = round(_duration_hours(row["start_time"], row["end_time"]), 2)
    return {
        "id": row["id"],
        "title": row["title"],
        "subject": row["subject"],
        "description": row["description"],
        "task_date": row["task_date"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "duration_hours": duration,
        "priority": row["priority"],
        "deadline": row["deadline"],
        "is_completed": bool(row["is_completed"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def find_overlapping_task(
    task_date: str,
    start_time: str,
    end_time: str,
    exclude_task_id: int | None = None,
) -> dict[str, Any] | None:
    """Return the first task on the same date whose [start, end) overlaps."""
    db = get_db()
    query = """
        SELECT *
        FROM tasks
        WHERE task_date = ?
          AND start_time < ?
          AND end_time > ?
    """
    params: list[Any] = [task_date, end_time, start_time]
    if exclude_task_id is not None:
        query += " AND id != ?"
        params.append(exclude_task_id)
    query += " ORDER BY start_time ASC LIMIT 1"

    row = db.execute(query, params).fetchone()
    return _row_to_dict(row) if row else None


def list_tasks(
    search: str = "",
    status: str = "all",
    priority: str = "all",
    task_date: str = "",
) -> list[dict[str, Any]]:
    """Fetch tasks in chronological order with optional search and filters."""
    db = get_db()
    clauses: list[str] = []
    params: list[Any] = []

    cleaned_search = search.strip()
    if cleaned_search:
        like_term = f"%{cleaned_search}%"
        clauses.append("(title LIKE ? OR subject LIKE ? OR description LIKE ?)")
        params.extend([like_term, like_term, like_term])

    normalized_status = status.strip().lower()
    if normalized_status == "completed":
        clauses.append("is_completed = 1")
    elif normalized_status == "pending":
        clauses.append("is_completed = 0")

    normalized_priority = priority.strip().title()
    if normalized_priority in VALID_PRIORITIES:
        clauses.append("priority = ?")
        params.append(normalized_priority)

    cleaned_date = task_date.strip()
    if cleaned_date:
        clauses.append("task_date = ?")
        params.append(cleaned_date)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT *
        FROM tasks
        {where_sql}
        ORDER BY task_date ASC, start_time ASC, end_time ASC, id ASC
    """
    rows = db.execute(query, params).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_task_by_id(task_id: int) -> dict[str, Any] | None:
    """Return a single task dictionary by ID, or None if missing."""
    db = get_db()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _row_to_dict(row) if row else None


def find_overlapping_break(
    task_date: str,
    start_time: str,
    end_time: str,
) -> dict[str, Any] | None:
    """Return the first reserved break block on the same date that overlaps."""
    db = get_db()
    row = db.execute(
        """
        SELECT *
        FROM timetable_breaks
        WHERE break_date = ?
          AND start_time < ?
          AND end_time > ?
        ORDER BY start_time ASC
        LIMIT 1
        """,
        (task_date, end_time, start_time),
    ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "title": row["title"],
        "break_date": row["break_date"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
    }


def create_task(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate, check overlaps, insert into SQLite, and return created task."""
    data = validate_task_payload(payload)
    conflict = find_overlapping_task(
        task_date=data["task_date"],
        start_time=data["start_time"],
        end_time=data["end_time"],
    )
    if conflict:
        raise TaskValidationError(
            (
                f"Time slot overlaps with '{conflict['title']}' "
                f"({conflict['start_time']}–{conflict['end_time']}) on {conflict['task_date']}."
            ),
            status_code=409,
            conflict=conflict,
        )

    break_conflict = find_overlapping_break(
        task_date=data["task_date"],
        start_time=data["start_time"],
        end_time=data["end_time"],
    )
    if break_conflict:
        raise TaskValidationError(
            (
                f"Time slot overlaps with '{break_conflict['title']}' "
                f"({break_conflict['start_time']}–{break_conflict['end_time']}) on {break_conflict['break_date']}."
            ),
            status_code=409,
            conflict=break_conflict,
        )

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO tasks (
            title, subject, description, task_date, start_time, end_time,
            priority, deadline, is_completed
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["title"],
            data["subject"],
            data["description"],
            data["task_date"],
            data["start_time"],
            data["end_time"],
            data["priority"],
            data["deadline"],
            data["is_completed"],
        ),
    )
    db.commit()
    created = get_task_by_id(int(cursor.lastrowid))
    assert created is not None
    return created


def update_task(task_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Update an existing task after validating fields and time overlaps."""
    existing = get_task_by_id(task_id)
    if existing is None:
        return None

    merged = {
        "title": payload.get("title", existing["title"]),
        "subject": payload.get("subject", existing["subject"]),
        "description": payload.get("description", existing["description"]),
        "task_date": payload.get("task_date", existing["task_date"]),
        "start_time": payload.get("start_time", existing["start_time"]),
        "end_time": payload.get("end_time", existing["end_time"]),
        "priority": payload.get("priority", existing["priority"]),
        "deadline": payload.get("deadline", existing["deadline"]),
        "is_completed": payload.get("is_completed", existing["is_completed"]),
    }
    data = validate_task_payload(merged)

    conflict = find_overlapping_task(
        task_date=data["task_date"],
        start_time=data["start_time"],
        end_time=data["end_time"],
        exclude_task_id=task_id,
    )
    if conflict:
        raise TaskValidationError(
            (
                f"Time slot overlaps with '{conflict['title']}' "
                f"({conflict['start_time']}–{conflict['end_time']}) on {conflict['task_date']}."
            ),
            status_code=409,
            conflict=conflict,
        )

    break_conflict = find_overlapping_break(
        task_date=data["task_date"],
        start_time=data["start_time"],
        end_time=data["end_time"],
    )
    if break_conflict:
        raise TaskValidationError(
            (
                f"Time slot overlaps with '{break_conflict['title']}' "
                f"({break_conflict['start_time']}–{break_conflict['end_time']}) on {break_conflict['break_date']}."
            ),
            status_code=409,
            conflict=break_conflict,
        )

    db = get_db()
    db.execute(
        """
        UPDATE tasks
        SET title = ?,
            subject = ?,
            description = ?,
            task_date = ?,
            start_time = ?,
            end_time = ?,
            priority = ?,
            deadline = ?,
            is_completed = ?,
            updated_at = datetime('now')
        WHERE id = ?
        """,
        (
            data["title"],
            data["subject"],
            data["description"],
            data["task_date"],
            data["start_time"],
            data["end_time"],
            data["priority"],
            data["deadline"],
            data["is_completed"],
            task_id,
        ),
    )
    db.commit()
    return get_task_by_id(task_id)


def toggle_task_completion(
    task_id: int, explicit_state: bool | None = None
) -> dict[str, Any] | None:
    """Toggle or set a task's completion status."""
    existing = get_task_by_id(task_id)
    if existing is None:
        return None

    next_state = (not existing["is_completed"]) if explicit_state is None else bool(explicit_state)
    db = get_db()
    db.execute(
        """
        UPDATE tasks
        SET is_completed = ?,
            updated_at = datetime('now')
        WHERE id = ?
        """,
        (1 if next_state else 0, task_id),
    )
    db.commit()
    return get_task_by_id(task_id)


def delete_task(task_id: int) -> bool:
    """Delete a task by ID. Return True if a row was removed."""
    db = get_db()
    cursor = db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    return cursor.rowcount > 0


def get_task_summary() -> dict[str, int]:
    """Return aggregate total, completed, and pending task counts."""
    db = get_db()
    row = db.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            COALESCE(SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END), 0) AS completed_count,
            COALESCE(SUM(CASE WHEN is_completed = 0 THEN 1 ELSE 0 END), 0) AS pending_count
        FROM tasks
        """
    ).fetchone()
    return {
        "total": int(row["total_count"]),
        "completed": int(row["completed_count"]),
        "pending": int(row["pending_count"]),
    }


def get_dashboard_task_metrics(today: date | None = None) -> dict[str, Any]:
    """Compute live dashboard metrics and chronological task lists from SQLite."""
    ref_date = today or date.today()
    today_iso = ref_date.isoformat()
    all_tasks = list_tasks()

    total_tasks = len(all_tasks)
    completed_tasks = sum(1 for t in all_tasks if t["is_completed"])
    pending_tasks = total_tasks - completed_tasks

    today_tasks = [t for t in all_tasks if t["task_date"] == today_iso]
    today_completed_hours = sum(
        t["duration_hours"] for t in today_tasks if t["is_completed"]
    )
    today_planned_hours = sum(t["duration_hours"] for t in today_tasks)

    upcoming_tasks = [
        t for t in all_tasks if (not t["is_completed"]) and t["task_date"] >= today_iso
    ][:5]

    week_start = ref_date - timedelta(days=ref_date.weekday())
    week_days = [(week_start + timedelta(days=i)) for i in range(7)]
    day_hours_map = {d.isoformat(): 0.0 for d in week_days}

    for t in all_tasks:
        if t["task_date"] in day_hours_map and t["is_completed"]:
            day_hours_map[t["task_date"]] = round(
                day_hours_map[t["task_date"]] + t["duration_hours"], 2
            )

    db = get_db()
    focus_rows = db.execute(
        """
        SELECT session_date, COALESCE(SUM(active_seconds), 0) AS active_secs
        FROM focus_sessions
        WHERE status IN ('completed', 'stopped')
          AND session_date >= ?
          AND session_date <= ?
        GROUP BY session_date
        """,
        (week_days[0].isoformat(), week_days[-1].isoformat()),
    ).fetchall()

    focus_hours_by_day = {
        row["session_date"]: round(int(row["active_secs"]) / 3600.0, 2)
        for row in focus_rows
    }
    for day_key, focus_hrs in focus_hours_by_day.items():
        if day_key in day_hours_map:
            day_hours_map[day_key] = round(day_hours_map[day_key] + focus_hrs, 2)

    today_focus_hours = focus_hours_by_day.get(today_iso, 0.0)
    today_total_study_hours = round(today_completed_hours + today_focus_hours, 1)

    weekly_hours_list = [day_hours_map[d.isoformat()] for d in week_days]
    weekly_total = round(sum(weekly_hours_list), 1)
    progress_pct = round((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0

    today_breaks_rows = db.execute(
        """
        SELECT *
        FROM timetable_breaks
        WHERE break_date = ?
        ORDER BY start_time ASC, end_time ASC
        """,
        (today_iso,),
    ).fetchall()

    today_timetable = [
        {**t, "item_type": "task"} for t in today_tasks
    ] + [
        {
            "id": row["id"],
            "title": row["title"],
            "subject": "Reserved Break",
            "task_date": row["break_date"],
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "priority": "Break",
            "is_completed": False,
            "item_type": "break",
        }
        for row in today_breaks_rows
    ]
    today_timetable.sort(key=lambda item: (item["start_time"], item["end_time"]))

    return {
        "today_iso": today_iso,
        "today_study_hours": f"{today_total_study_hours:.1f}",
        "daily_goal_hours": "4.0",
        "study_hours_meta": (
            f"{today_focus_hours:.1f}h active Focus Room + {today_completed_hours:.1f}h tasks ({today_planned_hours:.1f}h planned)"
            if (today_tasks or today_focus_hours > 0)
            else "No study sessions or tasks logged today yet"
        ),
        "completed_tasks": completed_tasks,
        "completed_tasks_meta": (
            f"{completed_tasks} of {total_tasks} total task(s) finished"
            if total_tasks
            else "No completed tasks recorded yet"
        ),
        "pending_tasks": pending_tasks,
        "pending_tasks_meta": (
            f"{pending_tasks} task(s) waiting to be completed"
            if pending_tasks
            else "All caught up on tasks"
        ),
        "total_tasks": total_tasks,
        "study_progress_pct": progress_pct,
        "progress_meta": f"{completed_tasks} of {total_tasks} tasks completed" if total_tasks else "Add tasks to track progress",
        "weekly_summary": f"{weekly_total:.1f} completed study hours logged this week",
        "weekly_chart": {
            "labels": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "hours": weekly_hours_list,
        },
        "upcoming_tasks": upcoming_tasks,
        "today_timetable": today_timetable,
    }
