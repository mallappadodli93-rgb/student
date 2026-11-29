"""SQLite repository and timestamp-driven state engine for Focus Room & Break Manager."""

from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
import time
from typing import Any

from .db import get_db
from .tasks_repo import TaskValidationError


def _now_pair(now_epoch: float | None = None) -> tuple[float, str]:
    epoch = float(time.time() if now_epoch is None else now_epoch)
    iso = datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return epoch, iso


def _local_today_str(now_epoch: float | None = None) -> str:
    epoch = float(time.time() if now_epoch is None else now_epoch)
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d")


def _suggest_break_for_session(active_seconds: int, today_completed_count: int) -> dict[str, Any]:
    """Recommend an automatic break duration based on session length and cycle count."""
    active_minutes = active_seconds / 60.0
    if today_completed_count > 0 and today_completed_count % 3 == 0:
        return {
            "minutes": 15,
            "label": "15-Minute Long Break",
            "reason": "You completed 3 focus sessions today — take a full 15-minute recharge.",
            "reminders": [
                "Drink a full glass of water to rehydrate.",
                "Stand up and do a 60-second shoulder, neck, and back stretch.",
                "Step away from the screen and rest your eyes.",
            ],
        }
    if active_minutes >= 45:
        return {
            "minutes": 10,
            "label": "10-Minute Break",
            "reason": "Great deep-work session! Take a 10-minute break to reset your focus.",
            "reminders": [
                "Sip water and stretch your wrists and neck.",
                "Look at an object 20 feet away for 20 seconds.",
            ],
        }
    return {
        "minutes": 5,
        "label": "5-Minute Short Break",
        "reason": "Nice focus block! Take a quick 5-minute short break before continuing.",
        "reminders": [
            "Take 3 sips of water.",
            "Roll your shoulders back and stretch your arms overhead.",
        ],
    }


def _fetch_pauses(session_id: int) -> list[dict[str, Any]]:
    db = get_db()
    rows = db.execute(
        """
        SELECT id, paused_at, paused_epoch, resumed_at, resumed_epoch, duration_seconds
        FROM focus_pauses
        WHERE session_id = ?
        ORDER BY id ASC
        """,
        (session_id,),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "paused_at": row["paused_at"],
            "paused_epoch": row["paused_epoch"],
            "resumed_at": row["resumed_at"],
            "resumed_epoch": row["resumed_epoch"],
            "duration_seconds": round(float(row["duration_seconds"]), 1),
        }
        for row in rows
    ]


def _compute_elapsed_and_remaining(row: sqlite3.Row, now_epoch: float) -> tuple[int, int]:
    """Compute active elapsed seconds and remaining countdown seconds from saved timestamps."""
    target = int(row["target_duration_seconds"])
    started = float(row["started_epoch"])
    accumulated_pause = float(row["accumulated_paused_seconds"])

    if row["status"] == "running":
        elapsed_raw = max(0.0, (now_epoch - started) - accumulated_pause)
        elapsed = min(target, int(round(elapsed_raw)))
        remaining = max(0, target - int(elapsed_raw))
        return elapsed, remaining

    if row["status"] == "paused":
        paused_at = float(row["last_paused_epoch"] or now_epoch)
        elapsed_raw = max(0.0, (paused_at - started) - accumulated_pause)
        elapsed = min(target, int(round(elapsed_raw)))
        remaining = max(0, target - int(elapsed_raw))
        return elapsed, remaining

    if "active_seconds" in row.keys():
        elapsed = int(row["active_seconds"])
    else:
        ended = float(row["ended_epoch"] or started)
        elapsed = min(target, max(0, int(round((ended - started) - accumulated_pause))))
    return elapsed, max(0, target - elapsed)


def _serialize_focus_row(row: sqlite3.Row, now_epoch: float, include_pauses: bool = True) -> dict[str, Any]:
    elapsed, remaining = _compute_elapsed_and_remaining(row, now_epoch)
    target = int(row["target_duration_seconds"])
    return {
        "id": row["id"],
        "subject": row["subject"],
        "mode_label": row["mode_label"],
        "target_duration_seconds": target,
        "target_minutes": round(target / 60.0, 1),
        "status": row["status"],
        "started_at": row["started_at"],
        "started_epoch": row["started_epoch"],
        "last_paused_epoch": row["last_paused_epoch"],
        "accumulated_paused_seconds": round(float(row["accumulated_paused_seconds"]), 2),
        "ended_at": row["ended_at"],
        "ended_epoch": row["ended_epoch"],
        "active_seconds": int(row["active_seconds"]) if row["status"] in ("completed", "stopped", "reset") else elapsed,
        "remaining_seconds": remaining,
        "session_date": row["session_date"],
        "pauses": _fetch_pauses(row["id"]) if include_pauses else [],
    }


def _auto_finalize_expired_focus(row: sqlite3.Row, now_epoch: float) -> sqlite3.Row:
    """If a running focus session reached 00:00 while browser was away, finalize it cleanly."""
    if row["status"] != "running":
        return row

    target = int(row["target_duration_seconds"])
    started = float(row["started_epoch"])
    accumulated_pause = float(row["accumulated_paused_seconds"])
    expected_end_epoch = started + accumulated_pause + target

    if now_epoch < expected_end_epoch:
        return row

    end_epoch, end_iso = _now_pair(expected_end_epoch)
    db = get_db()
    db.execute(
        """
        UPDATE focus_sessions
        SET status = 'completed',
            ended_at = ?,
            ended_epoch = ?,
            active_seconds = ?
        WHERE id = ?
        """,
        (end_iso, end_epoch, target, row["id"]),
    )
    db.commit()
    refreshed = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (row["id"],)).fetchone()
    assert refreshed is not None
    return refreshed


def get_active_focus_session(now_epoch: float | None = None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return active running/paused focus session, or auto-finalized completion + break suggestion."""
    epoch, _ = _now_pair(now_epoch)
    db = get_db()
    row = db.execute(
        """
        SELECT *
        FROM focus_sessions
        WHERE status IN ('running', 'paused')
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()

    if row is None:
        return None, None

    checked = _auto_finalize_expired_focus(row, epoch)
    serialized = _serialize_focus_row(checked, epoch)

    if checked["status"] == "completed":
        today = checked["session_date"]
        cnt_row = db.execute(
            "SELECT COUNT(*) AS cnt FROM focus_sessions WHERE session_date = ? AND status IN ('completed', 'stopped')",
            (today,),
        ).fetchone()
        suggestion = _suggest_break_for_session(serialized["active_seconds"], int(cnt_row["cnt"]))
        return None, {"completed_session": serialized, "suggested_break": suggestion}

    return serialized, None


def start_focus_session(
    duration_minutes: float,
    subject: str = "General Study",
    mode_label: str = "",
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Start and persist a new focus session in SQLite."""
    try:
        mins = float(duration_minutes)
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Focus duration must be a valid number of minutes.") from exc

    if mins < 1 or mins > 180:
        raise TaskValidationError("Focus duration must be between 1 and 180 minutes.")

    target_seconds = int(round(mins * 60))
    clean_subject = (subject or "").strip() or "General Study"
    if len(clean_subject) > 80:
        raise TaskValidationError("Subject name must be 80 characters or fewer.")

    clean_mode = (mode_label or "").strip() or f"{int(mins) if mins.is_integer() else mins} min Focus"
    epoch, iso = _now_pair(now_epoch)
    today_str = _local_today_str(epoch)

    active, _ = get_active_focus_session(epoch)
    if active is not None:
        raise TaskValidationError(
            "A focus session is already in progress. Finish or reset it before starting a new one.",
            status_code=409,
        )

    db = get_db()
    cur = db.execute(
        """
        INSERT INTO focus_sessions (
            subject, mode_label, target_duration_seconds, status,
            started_at, started_epoch, accumulated_paused_seconds, session_date
        )
        VALUES (?, ?, ?, 'running', ?, ?, 0, ?)
        """,
        (clean_subject, clean_mode, target_seconds, iso, epoch, today_str),
    )
    db.commit()
    row = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    assert row is not None
    return _serialize_focus_row(row, epoch)


def pause_focus_session(session_id: int, now_epoch: float | None = None) -> dict[str, Any] | None:
    """Pause a running focus session and record pause timestamp in SQLite."""
    epoch, iso = _now_pair(now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        return None

    row = _auto_finalize_expired_focus(row, epoch)
    if row["status"] != "running":
        raise TaskValidationError("Only a running focus session can be paused.", status_code=409)

    db.execute(
        """
        UPDATE focus_sessions
        SET status = 'paused',
            last_paused_epoch = ?
        WHERE id = ?
        """,
        (epoch, session_id),
    )
    db.execute(
        """
        INSERT INTO focus_pauses (session_id, paused_at, paused_epoch)
        VALUES (?, ?, ?)
        """,
        (session_id, iso, epoch),
    )
    db.commit()
    updated = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    assert updated is not None
    return _serialize_focus_row(updated, epoch)


def resume_focus_session(session_id: int, now_epoch: float | None = None) -> dict[str, Any] | None:
    """Resume a paused focus session, recording resume timestamp and paused duration."""
    epoch, iso = _now_pair(now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        return None
    if row["status"] != "paused":
        raise TaskValidationError("Only a paused focus session can be resumed.", status_code=409)

    paused_epoch = float(row["last_paused_epoch"] or epoch)
    pause_delta = max(0.0, epoch - paused_epoch)
    total_paused = float(row["accumulated_paused_seconds"]) + pause_delta

    db.execute(
        """
        UPDATE focus_sessions
        SET status = 'running',
            last_paused_epoch = NULL,
            accumulated_paused_seconds = ?
        WHERE id = ?
        """,
        (total_paused, session_id),
    )
    open_pause = db.execute(
        """
        SELECT id FROM focus_pauses
        WHERE session_id = ? AND resumed_at IS NULL
        ORDER BY id DESC LIMIT 1
        """,
        (session_id,),
    ).fetchone()
    if open_pause:
        db.execute(
            """
            UPDATE focus_pauses
            SET resumed_at = ?,
                resumed_epoch = ?,
                duration_seconds = ?
            WHERE id = ?
            """,
            (iso, epoch, pause_delta, open_pause["id"]),
        )
    db.commit()
    updated = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    assert updated is not None
    return _serialize_focus_row(updated, epoch)


def finish_focus_session(
    session_id: int,
    action: str = "complete",
    now_epoch: float | None = None,
) -> dict[str, Any] | None:
    """Complete, stop early, or reset a focus session and record end timestamp & active seconds."""
    epoch, iso = _now_pair(now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        return None

    if row["status"] in ("completed", "stopped", "reset"):
        return {
            "session": _serialize_focus_row(row, epoch),
            "suggested_break": None,
        }

    accumulated_pause = float(row["accumulated_paused_seconds"])
    if row["status"] == "paused" and row["last_paused_epoch"] is not None:
        pause_delta = max(0.0, epoch - float(row["last_paused_epoch"]))
        accumulated_pause += pause_delta
        open_pause = db.execute(
            """
            SELECT id FROM focus_pauses
            WHERE session_id = ? AND resumed_at IS NULL
            ORDER BY id DESC LIMIT 1
            """,
            (session_id,),
        ).fetchone()
        if open_pause:
            db.execute(
                """
                UPDATE focus_pauses
                SET resumed_at = ?, resumed_epoch = ?, duration_seconds = ?
                WHERE id = ?
                """,
                (iso, epoch, pause_delta, open_pause["id"]),
            )

    target = int(row["target_duration_seconds"])
    started = float(row["started_epoch"])
    elapsed_active = max(0, int(round((epoch - started) - accumulated_pause)))
    active_seconds = min(target, elapsed_active)

    if action == "reset":
        next_status = "reset"
        recorded_active = 0
        end_epoch, end_iso = epoch, iso
    elif action == "complete":
        if active_seconds >= target:
            next_status = "completed"
            capped_end = started + accumulated_pause + target
            end_epoch, end_iso = _now_pair(min(epoch, capped_end))
            recorded_active = target
        else:
            next_status = "stopped"
            end_epoch, end_iso = epoch, iso
            recorded_active = active_seconds
    else:
        next_status = "stopped"
        end_epoch, end_iso = epoch, iso
        recorded_active = active_seconds

    db.execute(
        """
        UPDATE focus_sessions
        SET status = ?,
            last_paused_epoch = NULL,
            accumulated_paused_seconds = ?,
            ended_at = ?,
            ended_epoch = ?,
            active_seconds = ?
        WHERE id = ?
        """,
        (next_status, accumulated_pause, end_iso, end_epoch, recorded_active, session_id),
    )
    db.commit()

    updated = db.execute("SELECT * FROM focus_sessions WHERE id = ?", (session_id,)).fetchone()
    assert updated is not None
    serialized = _serialize_focus_row(updated, epoch)

    suggestion = None
    if next_status in ("completed", "stopped") and recorded_active >= 60:
        cnt_row = db.execute(
            "SELECT COUNT(*) AS cnt FROM focus_sessions WHERE session_date = ? AND status IN ('completed', 'stopped')",
            (row["session_date"],),
        ).fetchone()
        suggestion = _suggest_break_for_session(recorded_active, int(cnt_row["cnt"]))

    return {
        "session": serialized,
        "suggested_break": suggestion,
    }


def list_focus_history(limit: int = 20) -> list[dict[str, Any]]:
    """Return recent focus sessions from SQLite with pause logs."""
    epoch, _ = _now_pair()
    db = get_db()
    rows = db.execute(
        """
        SELECT *
        FROM focus_sessions
        WHERE status IN ('completed', 'stopped', 'reset')
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [_serialize_focus_row(row, epoch) for row in rows]


def get_focus_today_summary(now_epoch: float | None = None) -> dict[str, Any]:
    """Return today's active focus minutes, completed count, and hours."""
    epoch, _ = _now_pair(now_epoch)
    today_str = _local_today_str(epoch)
    db = get_db()
    row = db.execute(
        """
        SELECT
            COALESCE(SUM(active_seconds), 0) AS total_active_seconds,
            COUNT(*) AS session_count
        FROM focus_sessions
        WHERE session_date = ?
          AND status IN ('completed', 'stopped')
        """,
        (today_str,),
    ).fetchone()
    active_secs = int(row["total_active_seconds"])
    return {
        "today_date": today_str,
        "active_seconds": active_secs,
        "active_minutes": round(active_secs / 60.0, 1),
        "active_hours": round(active_secs / 3600.0, 2),
        "completed_sessions": int(row["session_count"]),
    }


# ==========================================================================
# Break Manager Functions (Timestamp-Restored & Stored in SQLite)
# ==========================================================================


def _serialize_break_session(row: sqlite3.Row, now_epoch: float) -> dict[str, Any]:
    elapsed, remaining = _compute_elapsed_and_remaining(row, now_epoch)
    target = int(row["target_duration_seconds"])
    return {
        "id": row["id"],
        "break_type": row["break_type"],
        "target_duration_seconds": target,
        "target_minutes": round(target / 60.0, 1),
        "status": row["status"],
        "started_at": row["started_at"],
        "started_epoch": row["started_epoch"],
        "last_paused_epoch": row["last_paused_epoch"],
        "accumulated_paused_seconds": round(float(row["accumulated_paused_seconds"]), 2),
        "ended_at": row["ended_at"],
        "ended_epoch": row["ended_epoch"],
        "elapsed_seconds": elapsed,
        "remaining_seconds": remaining,
        "hydration_done": bool(row["hydration_done"]),
        "stretch_done": bool(row["stretch_done"]),
        "break_date": row["break_date"],
    }


def _auto_finalize_expired_break(row: sqlite3.Row, now_epoch: float) -> sqlite3.Row:
    if row["status"] != "running":
        return row
    target = int(row["target_duration_seconds"])
    expected_end = float(row["started_epoch"]) + float(row["accumulated_paused_seconds"]) + target
    if now_epoch < expected_end:
        return row

    end_epoch, end_iso = _now_pair(expected_end)
    db = get_db()
    db.execute(
        """
        UPDATE break_sessions
        SET status = 'completed',
            ended_at = ?,
            ended_epoch = ?
        WHERE id = ?
        """,
        (end_iso, end_epoch, row["id"]),
    )
    db.commit()
    refreshed = db.execute("SELECT * FROM break_sessions WHERE id = ?", (row["id"],)).fetchone()
    assert refreshed is not None
    return refreshed


def get_active_break_session(now_epoch: float | None = None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return active running/paused break session, or newly completed break."""
    epoch, _ = _now_pair(now_epoch)
    db = get_db()
    row = db.execute(
        """
        SELECT *
        FROM break_sessions
        WHERE status IN ('running', 'paused')
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return None, None

    checked = _auto_finalize_expired_break(row, epoch)
    serialized = _serialize_break_session(checked, epoch)
    if checked["status"] == "completed":
        return None, serialized
    return serialized, None


def start_break_session(
    duration_minutes: float,
    break_type: str = "",
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Start and persist a break countdown in SQLite."""
    try:
        mins = float(duration_minutes)
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Break duration must be a valid number of minutes.") from exc

    if mins < 1 or mins > 60:
        raise TaskValidationError("Break duration must be between 1 and 60 minutes.")

    target_seconds = int(round(mins * 60))
    label = (break_type or "").strip()
    if not label:
        if mins <= 5:
            label = "Short Break (5 min)"
        elif mins <= 10:
            label = "Standard Break (10 min)"
        else:
            label = "Long Break (15 min)"

    epoch, iso = _now_pair(now_epoch)
    today_str = _local_today_str(epoch)

    active, _ = get_active_break_session(epoch)
    if active is not None:
        raise TaskValidationError(
            "A break timer is already active. Complete or reset it first.",
            status_code=409,
        )

    db = get_db()
    cur = db.execute(
        """
        INSERT INTO break_sessions (
            break_type, target_duration_seconds, status,
            started_at, started_epoch, accumulated_paused_seconds, break_date
        )
        VALUES (?, ?, 'running', ?, ?, 0, ?)
        """,
        (label, target_seconds, iso, epoch, today_str),
    )
    db.commit()
    row = db.execute("SELECT * FROM break_sessions WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    assert row is not None
    return _serialize_break_session(row, epoch)


def pause_break_session(break_id: int, now_epoch: float | None = None) -> dict[str, Any] | None:
    epoch, _ = _now_pair(now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    if row is None:
        return None
    row = _auto_finalize_expired_break(row, epoch)
    if row["status"] != "running":
        raise TaskValidationError("Only a running break can be paused.", status_code=409)

    db.execute(
        "UPDATE break_sessions SET status = 'paused', last_paused_epoch = ? WHERE id = ?",
        (epoch, break_id),
    )
    db.commit()
    updated = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    assert updated is not None
    return _serialize_break_session(updated, epoch)


def resume_break_session(break_id: int, now_epoch: float | None = None) -> dict[str, Any] | None:
    epoch, _ = _now_pair(now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    if row is None:
        return None
    if row["status"] != "paused":
        raise TaskValidationError("Only a paused break can be resumed.", status_code=409)

    paused_epoch = float(row["last_paused_epoch"] or epoch)
    total_paused = float(row["accumulated_paused_seconds"]) + max(0.0, epoch - paused_epoch)
    db.execute(
        """
        UPDATE break_sessions
        SET status = 'running', last_paused_epoch = NULL, accumulated_paused_seconds = ?
        WHERE id = ?
        """,
        (total_paused, break_id),
    )
    db.commit()
    updated = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    assert updated is not None
    return _serialize_break_session(updated, epoch)


def finish_break_session(
    break_id: int, action: str = "complete", now_epoch: float | None = None
) -> dict[str, Any] | None:
    epoch, iso = _now_pair(now_epoch)
    db = get_db()
    row = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    if row is None:
        return None

    next_status = "reset" if action == "reset" else "completed"
    accumulated_pause = float(row["accumulated_paused_seconds"])
    if row["status"] == "paused" and row["last_paused_epoch"] is not None:
        accumulated_pause += max(0.0, epoch - float(row["last_paused_epoch"]))

    db.execute(
        """
        UPDATE break_sessions
        SET status = ?,
            last_paused_epoch = NULL,
            accumulated_paused_seconds = ?,
            ended_at = ?,
            ended_epoch = ?
        WHERE id = ?
        """,
        (next_status, accumulated_pause, iso, epoch, break_id),
    )
    db.commit()
    updated = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    assert updated is not None
    return _serialize_break_session(updated, epoch)


def update_break_wellness(
    break_id: int,
    hydration_done: bool | None = None,
    stretch_done: bool | None = None,
) -> dict[str, Any] | None:
    """Persist water & stretching reminder checkboxes on a break session."""
    epoch, _ = _now_pair()
    db = get_db()
    row = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    if row is None:
        return None

    next_hydration = row["hydration_done"] if hydration_done is None else (1 if hydration_done else 0)
    next_stretch = row["stretch_done"] if stretch_done is None else (1 if stretch_done else 0)

    db.execute(
        "UPDATE break_sessions SET hydration_done = ?, stretch_done = ? WHERE id = ?",
        (next_hydration, next_stretch, break_id),
    )
    db.commit()
    updated = db.execute("SELECT * FROM break_sessions WHERE id = ?", (break_id,)).fetchone()
    assert updated is not None
    return _serialize_break_session(updated, epoch)


def list_break_history(limit: int = 15) -> list[dict[str, Any]]:
    epoch, _ = _now_pair()
    db = get_db()
    rows = db.execute(
        """
        SELECT *
        FROM break_sessions
        WHERE status IN ('completed', 'reset')
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [_serialize_break_session(row, epoch) for row in rows]
