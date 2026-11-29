"""SQLite repositories for Attendance, Exam Prep, Assignments, Notes, and Revisions."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import math
import sqlite3
from typing import Any

from .db import get_db
from . import tasks_repo, timetable_repo
from .tasks_repo import TaskValidationError, _parse_date, _parse_time, _time_minutes


# ==========================================================================
# 1. Attendance Manager
# ==========================================================================


def list_attendance_subjects() -> list[dict[str, Any]]:
    db = get_db()
    subjects = db.execute(
        "SELECT * FROM attendance_subjects ORDER BY subject_name ASC"
    ).fetchall()

    results: list[dict[str, Any]] = []
    for subj in subjects:
        sid = subj["id"]
        counts = db.execute(
            """
            SELECT
                COUNT(*) AS total_classes,
                COALESCE(SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END), 0) AS present_classes
            FROM attendance_records
            WHERE subject_id = ?
            """,
            (sid,),
        ).fetchone()
        total = int(counts["total_classes"])
        present = int(counts["present_classes"])
        absent = total - present
        min_pct = float(subj["min_percentage"])
        pct = round((present / total) * 100.0, 1) if total > 0 else 0.0
        has_warning = total > 0 and pct < min_pct

        classes_needed = 0
        if has_warning and min_pct < 100.0:
            req = min_pct / 100.0
            classes_needed = max(
                0, int(math.ceil((req * total - present) / (1.0 - req)))
            )

        recent_rows = db.execute(
            """
            SELECT * FROM attendance_records
            WHERE subject_id = ?
            ORDER BY attendance_date DESC, id DESC
            LIMIT 8
            """,
            (sid,),
        ).fetchall()

        results.append(
            {
                "id": sid,
                "subject_name": subj["subject_name"],
                "min_percentage": min_pct,
                "total_classes": total,
                "present_classes": present,
                "absent_classes": absent,
                "percentage": pct,
                "warning": has_warning,
                "warning_message": (
                    f"Below {min_pct:.0f}% target! Attend the next {classes_needed} class(es) consecutively to recover."
                    if has_warning
                    else ""
                ),
                "recent_records": [
                    {
                        "id": r["id"],
                        "attendance_date": r["attendance_date"],
                        "status": r["status"],
                        "note": r["note"],
                    }
                    for r in recent_rows
                ],
            }
        )
    return results


def create_attendance_subject(subject_name: str, min_percentage: float = 75.0) -> dict[str, Any]:
    name = (subject_name or "").strip()
    if not name:
        raise TaskValidationError("Subject name is required.")
    try:
        min_pct = float(min_percentage)
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Minimum percentage must be a number.") from exc
    if min_pct < 1 or min_pct > 100:
        raise TaskValidationError("Minimum percentage must be between 1 and 100.")

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO attendance_subjects (subject_name, min_percentage) VALUES (?, ?)",
            (name, min_pct),
        )
        db.commit()
    except sqlite3.IntegrityError as exc:
        raise TaskValidationError(f"Subject '{name}' already exists.", status_code=409) from exc

    created_id = int(cur.lastrowid)
    for item in list_attendance_subjects():
        if item["id"] == created_id:
            return item
    raise RuntimeError("Failed to fetch created subject.")


def record_attendance(
    subject_id: int,
    status: str,
    attendance_date: str = "",
    note: str = "",
) -> dict[str, Any] | None:
    db = get_db()
    subj = db.execute(
        "SELECT id FROM attendance_subjects WHERE id = ?", (subject_id,)
    ).fetchone()
    if subj is None:
        return None

    clean_status = (status or "").strip().title()
    if clean_status not in ("Present", "Absent"):
        raise TaskValidationError("Attendance status must be Present or Absent.")

    clean_date = _parse_date(attendance_date or date.today().isoformat(), "Attendance date", required=True)
    clean_note = (note or "").strip()[:200]

    db.execute(
        """
        INSERT INTO attendance_records (subject_id, attendance_date, status, note)
        VALUES (?, ?, ?, ?)
        """,
        (subject_id, clean_date, clean_status, clean_note),
    )
    db.commit()
    for item in list_attendance_subjects():
        if item["id"] == subject_id:
            return item
    return None


def delete_attendance_subject(subject_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM attendance_subjects WHERE id = ?", (subject_id,))
    db.commit()
    return cur.rowcount > 0


# ==========================================================================
# 2. Exam Preparation
# ==========================================================================


def list_exams(today: date | None = None) -> list[dict[str, Any]]:
    ref_today = today or date.today()
    db = get_db()
    rows = db.execute(
        "SELECT * FROM exams ORDER BY exam_date ASC, exam_time ASC, id ASC"
    ).fetchall()

    results: list[dict[str, Any]] = []
    for row in rows:
        eid = row["id"]
        topics = db.execute(
            "SELECT * FROM exam_topics WHERE exam_id = ? ORDER BY is_completed ASC, id ASC",
            (eid,),
        ).fetchall()
        total_topics = len(topics)
        completed_topics = sum(1 for t in topics if t["is_completed"])
        progress_pct = round((completed_topics / total_topics) * 100) if total_topics else 0

        exam_dt = datetime.strptime(row["exam_date"], "%Y-%m-%d").date()
        days_left = (exam_dt - ref_today).days
        if days_left > 1:
            countdown_label = f"{days_left} days left"
        elif days_left == 1:
            countdown_label = "Tomorrow (1 day left)"
        elif days_left == 0:
            countdown_label = "Today"
        else:
            countdown_label = f"Passed ({abs(days_left)}d ago)"

        results.append(
            {
                "id": eid,
                "title": row["title"],
                "subject": row["subject"],
                "exam_date": row["exam_date"],
                "exam_time": row["exam_time"],
                "notes": row["notes"],
                "days_left": days_left,
                "countdown_label": countdown_label,
                "total_topics": total_topics,
                "completed_topics": completed_topics,
                "progress_pct": progress_pct,
                "topics": [
                    {
                        "id": t["id"],
                        "topic_name": t["topic_name"],
                        "is_completed": bool(t["is_completed"]),
                    }
                    for t in topics
                ],
            }
        )
    return results


def create_exam(payload: dict[str, Any]) -> dict[str, Any]:
    title = str(payload.get("title", "")).strip()
    subject = str(payload.get("subject", "")).strip()
    if not title:
        raise TaskValidationError("Exam title is required.")
    if not subject:
        raise TaskValidationError("Subject is required.")
    exam_date = _parse_date(str(payload.get("exam_date", "")), "Exam date", required=True)
    exam_time = _parse_time(str(payload.get("exam_time", "09:00") or "09:00"), "Exam time")
    notes = str(payload.get("notes", "")).strip()

    db = get_db()
    cur = db.execute(
        "INSERT INTO exams (title, subject, exam_date, exam_time, notes) VALUES (?, ?, ?, ?, ?)",
        (title, subject, exam_date, exam_time, notes),
    )
    db.commit()
    eid = int(cur.lastrowid)
    for exam in list_exams():
        if exam["id"] == eid:
            return exam
    raise RuntimeError("Failed to fetch created exam.")


def delete_exam(exam_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM exams WHERE id = ?", (exam_id,))
    db.commit()
    return cur.rowcount > 0


def add_exam_topic(exam_id: int, topic_name: str) -> dict[str, Any] | None:
    db = get_db()
    if db.execute("SELECT id FROM exams WHERE id = ?", (exam_id,)).fetchone() is None:
        return None
    name = (topic_name or "").strip()
    if not name:
        raise TaskValidationError("Syllabus topic name is required.")
    db.execute(
        "INSERT INTO exam_topics (exam_id, topic_name, is_completed) VALUES (?, ?, 0)",
        (exam_id, name),
    )
    db.commit()
    for exam in list_exams():
        if exam["id"] == exam_id:
            return exam
    return None


def toggle_exam_topic(topic_id: int) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute("SELECT * FROM exam_topics WHERE id = ?", (topic_id,)).fetchone()
    if row is None:
        return None
    next_val = 0 if row["is_completed"] else 1
    db.execute("UPDATE exam_topics SET is_completed = ? WHERE id = ?", (next_val, topic_id))
    db.commit()
    for exam in list_exams():
        if exam["id"] == row["exam_id"]:
            return exam
    return None


def generate_exam_revision_timetable(
    exam_id: int,
    start_hour: str = "17:00",
    duration_minutes: int = 60,
) -> dict[str, Any] | None:
    """Schedule uncompleted syllabus topics into non-overlapping tasks before exam_date."""
    db = get_db()
    exam_row = db.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
    if exam_row is None:
        return None

    pending_topics = db.execute(
        "SELECT * FROM exam_topics WHERE exam_id = ? AND is_completed = 0 ORDER BY id ASC",
        (exam_id,),
    ).fetchall()
    if not pending_topics:
        raise TaskValidationError("Add uncompleted syllabus topics first to generate a revision timetable.")

    parsed_start = _parse_time(start_hour, "Preferred start time")
    start_min = _time_minutes(parsed_start)
    dur_mins = max(25, min(180, int(duration_minutes)))

    today_dt = date.today()
    exam_dt = datetime.strptime(exam_row["exam_date"], "%Y-%m-%d").date()
    days_span = max(1, (exam_dt - today_dt).days)

    created_tasks: list[dict[str, Any]] = []
    for idx, topic in enumerate(pending_topics):
        target_day = today_dt + timedelta(days=idx % days_span)
        placed = False

        # Try target day and subsequent days up to exam_dt, shifting hours if needed
        for day_offset in range(max(1, days_span)):
            cand_date = (today_dt + timedelta(days=(idx + day_offset) % days_span)).isoformat()
            for hour_shift in range(0, 6):
                s_min = start_min + hour_shift * 60
                e_min = s_min + dur_mins
                if e_min > 22 * 60:
                    continue
                s_str = f"{s_min // 60:02d}:{s_min % 60:02d}"
                e_str = f"{e_min // 60:02d}:{e_min % 60:02d}"
                if (
                    tasks_repo.find_overlapping_task(cand_date, s_str, e_str) is None
                    and timetable_repo.find_overlapping_break(cand_date, s_str, e_str) is None
                ):
                    task = tasks_repo.create_task(
                        {
                            "title": f"Revise: {topic['topic_name']}",
                            "subject": exam_row["subject"],
                            "description": f"Exam prep for {exam_row['title']} ({exam_row['exam_date']}).",
                            "task_date": cand_date,
                            "start_time": s_str,
                            "end_time": e_str,
                            "priority": "High",
                            "deadline": exam_row["exam_date"],
                        }
                    )
                    created_tasks.append(task)
                    placed = True
                    break
            if placed:
                break

    if not created_tasks:
        raise TaskValidationError(
            "Could not find free non-overlapping slots before the exam date.",
            status_code=409,
        )

    return {
        "exam_id": exam_id,
        "scheduled_count": len(created_tasks),
        "created_tasks": created_tasks,
    }


# ==========================================================================
# 3. Assignment Manager
# ==========================================================================


def list_assignments(status: str = "all") -> list[dict[str, Any]]:
    db = get_db()
    clean_status = (status or "all").strip().lower()
    where_sql = ""
    if clean_status == "completed":
        where_sql = "WHERE is_completed = 1"
    elif clean_status == "pending":
        where_sql = "WHERE is_completed = 0"

    rows = db.execute(
        f"""
        SELECT * FROM assignments
        {where_sql}
        ORDER BY is_completed ASC, due_date ASC, due_time ASC, id ASC
        """
    ).fetchall()
    return [
        {
            "id": r["id"],
            "title": r["title"],
            "subject": r["subject"],
            "description": r["description"],
            "due_date": r["due_date"],
            "due_time": r["due_time"],
            "is_completed": bool(r["is_completed"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def create_assignment(payload: dict[str, Any]) -> dict[str, Any]:
    title = str(payload.get("title", "")).strip()
    subject = str(payload.get("subject", "")).strip()
    if not title:
        raise TaskValidationError("Assignment title is required.")
    if not subject:
        raise TaskValidationError("Subject is required.")

    due_date = _parse_date(str(payload.get("due_date", "")), "Submission deadline date", required=True)
    due_time = _parse_time(str(payload.get("due_time", "23:59") or "23:59"), "Submission deadline time")
    description = str(payload.get("description", "")).strip()

    db = get_db()
    cur = db.execute(
        """
        INSERT INTO assignments (title, subject, description, due_date, due_time, is_completed)
        VALUES (?, ?, ?, ?, ?, 0)
        """,
        (title, subject, description, due_date, due_time),
    )
    db.commit()
    row = db.execute("SELECT * FROM assignments WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    assert row is not None
    return {
        "id": row["id"],
        "title": row["title"],
        "subject": row["subject"],
        "description": row["description"],
        "due_date": row["due_date"],
        "due_time": row["due_time"],
        "is_completed": bool(row["is_completed"]),
        "created_at": row["created_at"],
    }


def toggle_assignment(assignment_id: int) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
    if row is None:
        return None
    next_val = 0 if row["is_completed"] else 1
    db.execute(
        "UPDATE assignments SET is_completed = ?, updated_at = datetime('now') WHERE id = ?",
        (next_val, assignment_id),
    )
    if next_val == 1:
        db.execute(
            """
            UPDATE notification_events
            SET status = 'completed', updated_at = datetime('now')
            WHERE dedupe_key LIKE ? AND status IN ('active', 'snoozed')
            """,
            (f"deadline:assignment_mgr:{assignment_id}:%",),
        )
    db.commit()
    updated = db.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
    assert updated is not None
    return {
        "id": updated["id"],
        "title": updated["title"],
        "subject": updated["subject"],
        "description": updated["description"],
        "due_date": updated["due_date"],
        "due_time": updated["due_time"],
        "is_completed": bool(updated["is_completed"]),
        "created_at": updated["created_at"],
    }


def delete_assignment(assignment_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM assignments WHERE id = ?", (assignment_id,))
    db.execute(
        "DELETE FROM notification_events WHERE dedupe_key LIKE ?",
        (f"deadline:assignment_mgr:{assignment_id}:%",),
    )
    db.commit()
    return cur.rowcount > 0


# ==========================================================================
# 4. Notes Manager
# ==========================================================================


def list_notes(search: str = "", subject: str = "all") -> dict[str, Any]:
    db = get_db()
    clauses: list[str] = []
    params: list[Any] = []

    q = (search or "").strip()
    if q:
        like = f"%{q}%"
        clauses.append("(title LIKE ? OR subject LIKE ? OR content LIKE ?)")
        params.extend([like, like, like])

    subj = (subject or "all").strip()
    if subj and subj.lower() != "all":
        clauses.append("subject = ?")
        params.append(subj)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.execute(
        f"SELECT * FROM notes {where_sql} ORDER BY updated_at DESC, id DESC",
        params,
    ).fetchall()
    subj_rows = db.execute(
        "SELECT DISTINCT subject FROM notes ORDER BY subject ASC"
    ).fetchall()

    return {
        "notes": [
            {
                "id": r["id"],
                "title": r["title"],
                "subject": r["subject"],
                "content": r["content"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ],
        "subjects": [r["subject"] for r in subj_rows],
    }


def create_note(payload: dict[str, Any]) -> dict[str, Any]:
    title = str(payload.get("title", "")).strip()
    subject = str(payload.get("subject", "")).strip()
    content = str(payload.get("content", "")).strip()
    if not title:
        raise TaskValidationError("Note title is required.")
    if not subject:
        raise TaskValidationError("Subject is required.")

    db = get_db()
    cur = db.execute(
        "INSERT INTO notes (title, subject, content) VALUES (?, ?, ?)",
        (title, subject, content),
    )
    db.commit()
    r = db.execute("SELECT * FROM notes WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    assert r is not None
    return {
        "id": r["id"],
        "title": r["title"],
        "subject": r["subject"],
        "content": r["content"],
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


def update_note(note_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    db = get_db()
    existing = db.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if existing is None:
        return None
    title = str(payload.get("title", existing["title"])).strip()
    subject = str(payload.get("subject", existing["subject"])).strip()
    content = str(payload.get("content", existing["content"])).strip()
    if not title:
        raise TaskValidationError("Note title is required.")
    if not subject:
        raise TaskValidationError("Subject is required.")

    db.execute(
        """
        UPDATE notes
        SET title = ?, subject = ?, content = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (title, subject, content, note_id),
    )
    db.commit()
    r = db.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    assert r is not None
    return {
        "id": r["id"],
        "title": r["title"],
        "subject": r["subject"],
        "content": r["content"],
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    }


def delete_note(note_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    db.commit()
    return cur.rowcount > 0


# ==========================================================================
# 5. Revision Manager (1-day, 3-day, 7-day Spaced Repetition)
# ==========================================================================


def list_revisions(status: str = "all") -> list[dict[str, Any]]:
    db = get_db()
    clean_status = (status or "all").strip().lower()
    where_sql = ""
    if clean_status == "pending":
        where_sql = "WHERE s.is_completed = 0"
    elif clean_status == "completed":
        where_sql = "WHERE s.is_completed = 1"

    rows = db.execute(
        f"""
        SELECT
            s.id AS schedule_id,
            s.topic_id,
            s.interval_days,
            s.scheduled_date,
            s.is_completed,
            s.completed_at,
            t.topic,
            t.subject,
            t.studied_date
        FROM revision_schedules s
        JOIN revision_topics t ON t.id = s.topic_id
        {where_sql}
        ORDER BY s.is_completed ASC, s.scheduled_date ASC, s.interval_days ASC, s.id ASC
        """
    ).fetchall()

    today_iso = date.today().isoformat()
    return [
        {
            "id": r["schedule_id"],
            "topic_id": r["topic_id"],
            "topic": r["topic"],
            "subject": r["subject"],
            "studied_date": r["studied_date"],
            "interval_days": int(r["interval_days"]),
            "scheduled_date": r["scheduled_date"],
            "is_completed": bool(r["is_completed"]),
            "is_due": (not bool(r["is_completed"])) and r["scheduled_date"] <= today_iso,
            "completed_at": r["completed_at"],
        }
        for r in rows
    ]


def schedule_spaced_revisions(
    topic: str,
    subject: str,
    studied_date: str = "",
) -> list[dict[str, Any]]:
    """Create a study topic and automatically schedule +1, +3, and +7 day revisions."""
    clean_topic = (topic or "").strip()
    clean_subject = (subject or "").strip()
    if not clean_topic:
        raise TaskValidationError("Topic name is required.")
    if not clean_subject:
        raise TaskValidationError("Subject is required.")

    base_date_str = _parse_date(studied_date or date.today().isoformat(), "Studied date", required=True)
    base_dt = datetime.strptime(base_date_str, "%Y-%m-%d").date()

    db = get_db()
    cur = db.execute(
        "INSERT INTO revision_topics (topic, subject, studied_date) VALUES (?, ?, ?)",
        (clean_topic, clean_subject, base_date_str),
    )
    topic_id = int(cur.lastrowid)

    for days in (1, 3, 7):
        sched_date = (base_dt + timedelta(days=days)).isoformat()
        db.execute(
            """
            INSERT INTO revision_schedules (topic_id, interval_days, scheduled_date, is_completed)
            VALUES (?, ?, ?, 0)
            """,
            (topic_id, days, sched_date),
        )
    db.commit()
    return [item for item in list_revisions() if item["topic_id"] == topic_id]


def toggle_revision(schedule_id: int) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute(
        "SELECT * FROM revision_schedules WHERE id = ?", (schedule_id,)
    ).fetchone()
    if row is None:
        return None
    next_val = 0 if row["is_completed"] else 1
    db.execute(
        """
        UPDATE revision_schedules
        SET is_completed = ?,
            completed_at = CASE WHEN ? = 1 THEN datetime('now') ELSE NULL END
        WHERE id = ?
        """,
        (next_val, next_val, schedule_id),
    )
    db.commit()
    for item in list_revisions():
        if item["id"] == schedule_id:
            return item
    return None


def delete_revision_topic(topic_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM revision_topics WHERE id = ?", (topic_id,))
    db.commit()
    return cur.rowcount > 0
