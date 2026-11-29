"""SQLite repository and deduplicated reminder evaluation engine."""

from __future__ import annotations

from datetime import datetime
import sqlite3
import time
from typing import Any

from .db import get_db
from . import focus_repo, tasks_repo
from .tasks_repo import TaskValidationError, _parse_date, _parse_time


VALID_SOUND_TYPES = ("chime", "bell", "alarm", "soft")
VALID_DEADLINE_KINDS = ("Exam", "Assignment")


def _serialize_settings(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "sound_enabled": bool(row["sound_enabled"]),
        "sound_type": row["sound_type"],
        "vibration_enabled": bool(row["vibration_enabled"]),
        "browser_notifications_enabled": bool(row["browser_notifications_enabled"]),
        "alarm_repeat_enabled": bool(row["alarm_repeat_enabled"]),
        "repeat_interval_minutes": int(row["repeat_interval_minutes"]),
        "lead_minutes_before_task": int(row["lead_minutes_before_task"]),
        "missed_task_alerts": bool(row["missed_task_alerts"]),
        "break_alerts": bool(row["break_alerts"]),
        "deadline_alerts": bool(row["deadline_alerts"]),
        "deadline_lead_hours": int(row["deadline_lead_hours"]),
        "updated_at": row["updated_at"],
    }


def get_notification_settings() -> dict[str, Any]:
    """Return persisted notification settings, ensuring default row exists."""
    db = get_db()
    db.execute("INSERT OR IGNORE INTO notification_settings (id) VALUES (1)")
    db.commit()
    row = db.execute("SELECT * FROM notification_settings WHERE id = 1").fetchone()
    assert row is not None
    return _serialize_settings(row)


def update_notification_settings(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and save user notification settings in SQLite."""
    if not isinstance(payload, dict):
        raise TaskValidationError("Invalid JSON request body.")

    current = get_notification_settings()
    sound_type = str(payload.get("sound_type", current["sound_type"])).strip().lower()
    if sound_type not in VALID_SOUND_TYPES:
        raise TaskValidationError(f"Sound type must be one of: {', '.join(VALID_SOUND_TYPES)}.")

    try:
        repeat_mins = int(payload.get("repeat_interval_minutes", current["repeat_interval_minutes"]))
        lead_mins = int(payload.get("lead_minutes_before_task", current["lead_minutes_before_task"]))
        deadline_hours = int(payload.get("deadline_lead_hours", current["deadline_lead_hours"]))
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Reminder intervals must be whole numbers.") from exc

    if repeat_mins < 1 or repeat_mins > 60:
        raise TaskValidationError("Repeat reminder interval must be between 1 and 60 minutes.")
    if lead_mins < 0 or lead_mins > 60:
        raise TaskValidationError("Task lead time must be between 0 and 60 minutes.")
    if deadline_hours < 1 or deadline_hours > 168:
        raise TaskValidationError("Deadline lead time must be between 1 and 168 hours.")

    def _flag(key: str) -> int:
        return 1 if bool(payload.get(key, current[key])) else 0

    db = get_db()
    db.execute(
        """
        UPDATE notification_settings
        SET sound_enabled = ?,
            sound_type = ?,
            vibration_enabled = ?,
            browser_notifications_enabled = ?,
            alarm_repeat_enabled = ?,
            repeat_interval_minutes = ?,
            lead_minutes_before_task = ?,
            missed_task_alerts = ?,
            break_alerts = ?,
            deadline_alerts = ?,
            deadline_lead_hours = ?,
            updated_at = datetime('now')
        WHERE id = 1
        """,
        (
            _flag("sound_enabled"),
            sound_type,
            _flag("vibration_enabled"),
            _flag("browser_notifications_enabled"),
            _flag("alarm_repeat_enabled"),
            repeat_mins,
            lead_mins,
            _flag("missed_task_alerts"),
            _flag("break_alerts"),
            _flag("deadline_alerts"),
            deadline_hours,
        ),
    )
    db.commit()
    return get_notification_settings()


# ==========================================================================
# Exam & Assignment Deadlines
# ==========================================================================


def _serialize_deadline(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "subject": row["subject"],
        "due_date": row["due_date"],
        "due_time": row["due_time"],
        "is_completed": bool(row["is_completed"]),
        "created_at": row["created_at"],
    }


def list_deadlines() -> list[dict[str, Any]]:
    db = get_db()
    rows = db.execute(
        """
        SELECT *
        FROM deadline_items
        ORDER BY is_completed ASC, due_date ASC, due_time ASC, id ASC
        """
    ).fetchall()
    return [_serialize_deadline(r) for r in rows]


def create_deadline(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise TaskValidationError("Invalid JSON request body.")
    kind = str(payload.get("kind", "Assignment")).strip().title()
    if kind not in VALID_DEADLINE_KINDS:
        raise TaskValidationError("Deadline kind must be Exam or Assignment.")

    title = str(payload.get("title", "")).strip()
    subject = str(payload.get("subject", "")).strip()
    if not title:
        raise TaskValidationError("Title is required.")
    if not subject:
        raise TaskValidationError("Subject is required.")

    due_date = _parse_date(str(payload.get("due_date", "")), "Due date", required=True)
    due_time = _parse_time(str(payload.get("due_time", "23:59") or "23:59"), "Due time")

    db = get_db()
    cur = db.execute(
        """
        INSERT INTO deadline_items (kind, title, subject, due_date, due_time, is_completed)
        VALUES (?, ?, ?, ?, ?, 0)
        """,
        (kind, title, subject, due_date, due_time),
    )
    db.commit()
    row = db.execute("SELECT * FROM deadline_items WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    assert row is not None
    return _serialize_deadline(row)


def toggle_deadline(deadline_id: int) -> dict[str, Any] | None:
    db = get_db()
    row = db.execute("SELECT * FROM deadline_items WHERE id = ?", (deadline_id,)).fetchone()
    if row is None:
        return None
    next_state = 0 if row["is_completed"] else 1
    db.execute("UPDATE deadline_items SET is_completed = ? WHERE id = ?", (next_state, deadline_id))
    if next_state == 1:
        db.execute(
            """
            UPDATE notification_events
            SET status = 'completed', updated_at = datetime('now')
            WHERE related_deadline_id = ? AND status IN ('active', 'snoozed')
            """,
            (deadline_id,),
        )
    db.commit()
    updated = db.execute("SELECT * FROM deadline_items WHERE id = ?", (deadline_id,)).fetchone()
    assert updated is not None
    return _serialize_deadline(updated)


def delete_deadline(deadline_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM deadline_items WHERE id = ?", (deadline_id,))
    db.execute("DELETE FROM notification_events WHERE related_deadline_id = ?", (deadline_id,))
    db.commit()
    return cur.rowcount > 0


# ==========================================================================
# Notification Events & Deduplicated Evaluation Engine
# ==========================================================================


def _serialize_event(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "dedupe_key": row["dedupe_key"],
        "category": row["category"],
        "title": row["title"],
        "body": row["body"],
        "related_task_id": row["related_task_id"],
        "related_deadline_id": row["related_deadline_id"],
        "related_break_id": row["related_break_id"],
        "status": row["status"],
        "snoozed_until_epoch": row["snoozed_until_epoch"],
        "repeat_count": int(row["repeat_count"]),
        "last_notified_epoch": row["last_notified_epoch"],
        "created_at": row["created_at"],
    }


def _local_dt_to_epoch(date_str: str, time_str: str) -> float:
    dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    return dt.timestamp()


def _upsert_deduped_event(
    dedupe_key: str,
    category: str,
    title: str,
    body: str,
    now_epoch: float,
    settings: dict[str, Any],
    related_task_id: int | None = None,
    related_deadline_id: int | None = None,
    related_break_id: int | None = None,
) -> tuple[dict[str, Any] | None, bool]:
    """
    Create an alert once per dedupe_key.
    Returns (event_dict, should_trigger_now) where should_trigger_now is True only
    for newly created events or when alarm repeat / snooze expiry is due.
    """
    db = get_db()
    existing = db.execute(
        "SELECT * FROM notification_events WHERE dedupe_key = ?", (dedupe_key,)
    ).fetchone()

    if existing is None:
        try:
            cur = db.execute(
                """
                INSERT INTO notification_events (
                    dedupe_key, category, title, body,
                    related_task_id, related_deadline_id, related_break_id,
                    status, repeat_count, last_notified_epoch
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active', 1, ?)
                """,
                (
                    dedupe_key,
                    category,
                    title,
                    body,
                    related_task_id,
                    related_deadline_id,
                    related_break_id,
                    now_epoch,
                ),
            )
            db.commit()
            created = db.execute(
                "SELECT * FROM notification_events WHERE id = ?", (int(cur.lastrowid),)
            ).fetchone()
            assert created is not None
            return _serialize_event(created), True
        except sqlite3.IntegrityError:
            existing = db.execute(
                "SELECT * FROM notification_events WHERE dedupe_key = ?", (dedupe_key,)
            ).fetchone()

    assert existing is not None
    if existing["status"] in ("completed", "started", "dismissed"):
        return None, False

    if existing["status"] == "snoozed":
        snoozed_until = float(existing["snoozed_until_epoch"] or 0)
        if now_epoch >= snoozed_until:
            db.execute(
                """
                UPDATE notification_events
                SET status = 'active',
                    snoozed_until_epoch = NULL,
                    repeat_count = repeat_count + 1,
                    last_notified_epoch = ?,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (now_epoch, existing["id"]),
            )
            db.commit()
            refreshed = db.execute(
                "SELECT * FROM notification_events WHERE id = ?", (existing["id"],)
            ).fetchone()
            assert refreshed is not None
            return _serialize_event(refreshed), True
        return None, False

    # Status is 'active' — check alarm-style repeated reminder interval
    if settings["alarm_repeat_enabled"]:
        interval_secs = max(60, int(settings["repeat_interval_minutes"]) * 60)
        last_epoch = float(existing["last_notified_epoch"])
        if (now_epoch - last_epoch) >= interval_secs:
            db.execute(
                """
                UPDATE notification_events
                SET repeat_count = repeat_count + 1,
                    last_notified_epoch = ?,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (now_epoch, existing["id"]),
            )
            db.commit()
            refreshed = db.execute(
                "SELECT * FROM notification_events WHERE id = ?", (existing["id"],)
            ).fetchone()
            assert refreshed is not None
            return _serialize_event(refreshed), True

    return _serialize_event(existing), False


def evaluate_and_poll_notifications(now_epoch: float | None = None) -> dict[str, Any]:
    """
    Evaluate tasks, missed tasks, active/ended breaks, and exam/assignment deadlines.
    Returns active alerts, newly triggered alerts (deduped), and recent history.
    """
    epoch = float(time.time() if now_epoch is None else now_epoch)
    settings = get_notification_settings()
    db = get_db()

    # Auto-resolve any active task alerts whose task was marked completed externally
    db.execute(
        """
        UPDATE notification_events
        SET status = 'completed', updated_at = datetime('now')
        WHERE related_task_id IN (SELECT id FROM tasks WHERE is_completed = 1)
          AND status IN ('active', 'snoozed')
        """
    )
    db.commit()

    newly_triggered: list[dict[str, Any]] = []
    lead_seconds = int(settings["lead_minutes_before_task"]) * 60

    # 1. Task start & missed-task checks
    pending_tasks = tasks_repo.list_tasks(status="pending")
    for task in pending_tasks:
        start_epoch = _local_dt_to_epoch(task["task_date"], task["start_time"])
        end_epoch = _local_dt_to_epoch(task["task_date"], task["end_time"])

        # Task Start window: between (start - lead) and end_time
        if (start_epoch - lead_seconds) <= epoch < end_epoch:
            dedupe = f"task_start:{task['id']}:{task['task_date']}:{task['start_time']}"
            ev, should_fire = _upsert_deduped_event(
                dedupe_key=dedupe,
                category="task_start",
                title=f"Task Starting: {task['title']}",
                body=f"{task['subject']} ({task['start_time']}–{task['end_time']}) · {task['priority']} priority",
                now_epoch=epoch,
                settings=settings,
                related_task_id=task["id"],
            )
            if ev and should_fire:
                newly_triggered.append(ev)

        # Missed Task: end_time passed while still pending (within last 7 days)
        if settings["missed_task_alerts"] and end_epoch <= epoch <= (end_epoch + 7 * 86400):
            # Mark any earlier task_start alert as dismissed/superseded so user doesn't see two alerts
            db.execute(
                """
                UPDATE notification_events
                SET status = 'dismissed', updated_at = datetime('now')
                WHERE related_task_id = ? AND category = 'task_start' AND status IN ('active', 'snoozed')
                """,
                (task["id"],),
            )
            db.commit()

            dedupe = f"task_missed:{task['id']}:{task['task_date']}:{task['end_time']}"
            ev, should_fire = _upsert_deduped_event(
                dedupe_key=dedupe,
                category="task_missed",
                title=f"Missed Task: {task['title']}",
                body=f"{task['subject']} was scheduled {task['task_date']} ({task['start_time']}–{task['end_time']}). Mark done, snooze, or start now.",
                now_epoch=epoch,
                settings=settings,
                related_task_id=task["id"],
            )
            if ev and should_fire:
                newly_triggered.append(ev)

        # Task deadline check (if task has explicit deadline date)
        if settings["deadline_alerts"] and task.get("deadline"):
            dl_epoch = _local_dt_to_epoch(task["deadline"], "23:59")
            dl_lead = int(settings["deadline_lead_hours"]) * 3600
            if (dl_epoch - dl_lead) <= epoch <= (dl_epoch + 86400):
                dedupe = f"deadline:task:{task['id']}:{task['deadline']}"
                ev, should_fire = _upsert_deduped_event(
                    dedupe_key=dedupe,
                    category="deadline",
                    title=f"Task Deadline Approaching: {task['title']}",
                    body=f"{task['subject']} is due on {task['deadline']}.",
                    now_epoch=epoch,
                    settings=settings,
                    related_task_id=task["id"],
                )
                if ev and should_fire:
                    newly_triggered.append(ev)

    # 2. Break completion reminders
    if settings["break_alerts"]:
        _active_brk, newly_ended_brk = focus_repo.get_active_break_session(epoch)
        if newly_ended_brk:
            dedupe = f"break_end:{newly_ended_brk['id']}"
            ev, should_fire = _upsert_deduped_event(
                dedupe_key=dedupe,
                category="break_end",
                title=f"Break Finished: {newly_ended_brk['break_type']}",
                body="Your break countdown is complete. Ready to return to Focus Room!",
                now_epoch=epoch,
                settings=settings,
                related_break_id=newly_ended_brk["id"],
            )
            if ev and should_fire:
                newly_triggered.append(ev)

    # 3. Exam & Assignment Deadlines
    if settings["deadline_alerts"]:
        dl_lead_secs = int(settings["deadline_lead_hours"]) * 3600
        dl_rows = db.execute(
            "SELECT * FROM deadline_items WHERE is_completed = 0"
        ).fetchall()
        for dl in dl_rows:
            due_epoch = _local_dt_to_epoch(dl["due_date"], dl["due_time"])
            if (due_epoch - dl_lead_secs) <= epoch <= (due_epoch + 2 * 86400):
                dedupe = f"deadline:{dl['kind'].lower()}:{dl['id']}:{dl['due_date']}:{dl['due_time']}"
                ev, should_fire = _upsert_deduped_event(
                    dedupe_key=dedupe,
                    category="deadline",
                    title=f"{dl['kind']} Deadline: {dl['title']}",
                    body=f"{dl['subject']} due {dl['due_date']} at {dl['due_time']}.",
                    now_epoch=epoch,
                    settings=settings,
                    related_deadline_id=dl["id"],
                )
                if ev and should_fire:
                    newly_triggered.append(ev)

        # Assignment Manager deadlines
        asg_rows = db.execute(
            "SELECT * FROM assignments WHERE is_completed = 0"
        ).fetchall()
        for asg in asg_rows:
            due_epoch = _local_dt_to_epoch(asg["due_date"], asg["due_time"])
            if (due_epoch - dl_lead_secs) <= epoch <= (due_epoch + 2 * 86400):
                dedupe = f"deadline:assignment_mgr:{asg['id']}:{asg['due_date']}:{asg['due_time']}"
                ev, should_fire = _upsert_deduped_event(
                    dedupe_key=dedupe,
                    category="deadline",
                    title=f"Assignment Deadline: {asg['title']}",
                    body=f"{asg['subject']} assignment due {asg['due_date']} at {asg['due_time']}.",
                    now_epoch=epoch,
                    settings=settings,
                )
                if ev and should_fire:
                    newly_triggered.append(ev)

        # Exam Preparation dates
        exam_rows = db.execute("SELECT * FROM exams").fetchall()
        for ex in exam_rows:
            due_epoch = _local_dt_to_epoch(ex["exam_date"], ex["exam_time"])
            if (due_epoch - dl_lead_secs) <= epoch <= (due_epoch + 86400):
                dedupe = f"deadline:exam_prep:{ex['id']}:{ex['exam_date']}:{ex['exam_time']}"
                ev, should_fire = _upsert_deduped_event(
                    dedupe_key=dedupe,
                    category="deadline",
                    title=f"Upcoming Exam: {ex['title']}",
                    body=f"{ex['subject']} exam on {ex['exam_date']} at {ex['exam_time']}.",
                    now_epoch=epoch,
                    settings=settings,
                )
                if ev and should_fire:
                    newly_triggered.append(ev)

    active_rows = db.execute(
        """
        SELECT *
        FROM notification_events
        WHERE status = 'active'
        ORDER BY last_notified_epoch DESC, id DESC
        """
    ).fetchall()
    history_rows = db.execute(
        """
        SELECT *
        FROM notification_events
        ORDER BY id DESC
        LIMIT 30
        """
    ).fetchall()

    return {
        "server_epoch": epoch,
        "settings": settings,
        "active_alerts": [_serialize_event(r) for r in active_rows],
        "trigger_alerts": newly_triggered,
        "history": [_serialize_event(r) for r in history_rows],
    }


def handle_notification_action(
    event_id: int,
    action: str,
    now_epoch: float | None = None,
) -> dict[str, Any] | None:
    """Handle Snooze (5m), Mark as Completed, Start Task, or Dismiss."""
    epoch = float(time.time() if now_epoch is None else now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM notification_events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        return None

    clean_action = (action or "").strip().lower()
    if clean_action not in ("snooze", "complete", "start", "dismiss"):
        raise TaskValidationError("Action must be snooze, complete, start, or dismiss.")

    started_focus_session = None

    if clean_action == "snooze":
        snooze_until = epoch + 5 * 60
        db.execute(
            """
            UPDATE notification_events
            SET status = 'snoozed',
                snoozed_until_epoch = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (snooze_until, event_id),
        )
    elif clean_action == "complete":
        if row["related_task_id"] is not None:
            tasks_repo.toggle_task_completion(int(row["related_task_id"]), explicit_state=True)
        if row["related_deadline_id"] is not None:
            db.execute(
                "UPDATE deadline_items SET is_completed = 1 WHERE id = ?",
                (int(row["related_deadline_id"]),),
            )
        if str(row["dedupe_key"]).startswith("deadline:assignment_mgr:"):
            parts = str(row["dedupe_key"]).split(":")
            if len(parts) >= 3 and parts[2].isdigit():
                db.execute(
                    "UPDATE assignments SET is_completed = 1, updated_at = datetime('now') WHERE id = ?",
                    (int(parts[2]),),
                )
        db.execute(
            """
            UPDATE notification_events
            SET status = 'completed', updated_at = datetime('now')
            WHERE id = ?
            """,
            (event_id,),
        )
    elif clean_action == "start":
        if row["related_task_id"] is not None:
            task = tasks_repo.get_task_by_id(int(row["related_task_id"]))
            if task:
                active_focus, _ = focus_repo.get_active_focus_session(epoch)
                if active_focus is None:
                    mins = max(1, int(round(float(task["duration_hours"]) * 60)))
                    started_focus_session = focus_repo.start_focus_session(
                        duration_minutes=min(180, mins),
                        subject=task["subject"],
                        mode_label=f"Task: {task['title'][:40]}",
                        now_epoch=epoch,
                    )
        db.execute(
            """
            UPDATE notification_events
            SET status = 'started', updated_at = datetime('now')
            WHERE id = ?
            """,
            (event_id,),
        )
    else:  # dismiss
        db.execute(
            """
            UPDATE notification_events
            SET status = 'dismissed', updated_at = datetime('now')
            WHERE id = ?
            """,
            (event_id,),
        )

    db.commit()
    updated = db.execute("SELECT * FROM notification_events WHERE id = ?", (event_id,)).fetchone()
    assert updated is not None
    return {
        "event": _serialize_event(updated),
        "started_focus_session": started_focus_session,
    }
