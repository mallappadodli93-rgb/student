"""SQLite repository and Smart Scheduler engine for Smart Timetable."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
import sqlite3
from typing import Any

from .db import get_db
from . import tasks_repo
from .tasks_repo import (
    TaskValidationError,
    VALID_PRIORITIES,
    _parse_date,
    _parse_time,
    _time_minutes,
)


PRIORITY_RANK = {"High": 0, "Medium": 1, "Low": 2}
PRIORITY_WEIGHT = {"High": 3, "Medium": 2, "Low": 1}


def _minutes_to_hhmm(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    return f"{hours:02d}:{mins:02d}"


def _break_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    duration = round(
        max(0.0, (_time_minutes(row["end_time"]) - _time_minutes(row["start_time"])) / 60.0),
        2,
    )
    return {
        "id": row["id"],
        "title": row["title"],
        "break_date": row["break_date"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "duration_hours": duration,
        "item_type": "break",
        "created_at": row["created_at"],
    }


def list_breaks(break_date: str = "", start_date: str = "", end_date: str = "") -> list[dict[str, Any]]:
    """List scheduled break blocks chronologically."""
    db = get_db()
    clauses: list[str] = []
    params: list[Any] = []

    if break_date:
        clauses.append("break_date = ?")
        params.append(break_date)
    if start_date:
        clauses.append("break_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("break_date <= ?")
        params.append(end_date)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = db.execute(
        f"""
        SELECT *
        FROM timetable_breaks
        {where_sql}
        ORDER BY break_date ASC, start_time ASC, end_time ASC, id ASC
        """,
        params,
    ).fetchall()
    return [_break_row_to_dict(row) for row in rows]


def find_overlapping_break(
    target_date: str, start_time: str, end_time: str
) -> dict[str, Any] | None:
    """Return the first break block on target_date that overlaps [start_time, end_time)."""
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
        (target_date, end_time, start_time),
    ).fetchone()
    return _break_row_to_dict(row) if row else None


def delete_break(break_id: int) -> bool:
    """Delete a scheduled break block by ID."""
    db = get_db()
    cursor = db.execute("DELETE FROM timetable_breaks WHERE id = ?", (break_id,))
    db.commit()
    return cursor.rowcount > 0


def reschedule_task(
    task_id: int,
    new_date: str,
    new_start_time: str | None = None,
    new_end_time: str | None = None,
) -> dict[str, Any] | None:
    """Reschedule a task to a new date/time while checking task & break overlaps."""
    existing = tasks_repo.get_task_by_id(task_id)
    if existing is None:
        return None

    parsed_date = _parse_date(new_date, "Task date", required=True)
    if new_start_time and not new_end_time:
        parsed_start = _parse_time(new_start_time, "Start time")
        orig_duration = _time_minutes(existing["end_time"]) - _time_minutes(existing["start_time"])
        end_minutes = _time_minutes(parsed_start) + orig_duration
        if end_minutes > 23 * 60 + 59:
            raise TaskValidationError("Rescheduled task extends past 23:59 on that day.")
        parsed_end = _minutes_to_hhmm(end_minutes)
    else:
        parsed_start = _parse_time(new_start_time or existing["start_time"], "Start time")
        parsed_end = _parse_time(new_end_time or existing["end_time"], "End time")

    if _time_minutes(parsed_end) <= _time_minutes(parsed_start):
        raise TaskValidationError("End time must be strictly after start time.")

    break_conflict = find_overlapping_break(parsed_date, parsed_start, parsed_end)
    if break_conflict:
        raise TaskValidationError(
            (
                f"Time slot overlaps with reserved break '{break_conflict['title']}' "
                f"({break_conflict['start_time']}–{break_conflict['end_time']}) on {parsed_date}."
            ),
            status_code=409,
            conflict=break_conflict,
        )

    return tasks_repo.update_task(
        task_id,
        {
            "task_date": parsed_date,
            "start_time": parsed_start,
            "end_time": parsed_end,
        },
    )


def detect_all_overlaps(tasks: list[dict[str, Any]], breaks: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Inspect scheduled tasks and breaks and return any overlapping pairs."""
    by_date: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        by_date.setdefault(task["task_date"], []).append(
            {
                "title": task["title"],
                "start": task["start_time"],
                "end": task["end_time"],
                "kind": "Task",
            }
        )
    for brk in breaks:
        by_date.setdefault(brk["break_date"], []).append(
            {
                "title": brk["title"],
                "start": brk["start_time"],
                "end": brk["end_time"],
                "kind": "Break",
            }
        )

    conflicts: list[dict[str, str]] = []
    for day_str, items in sorted(by_date.items()):
        sorted_items = sorted(items, key=lambda x: (x["start"], x["end"]))
        for idx in range(len(sorted_items) - 1):
            curr = sorted_items[idx]
            nxt = sorted_items[idx + 1]
            if curr["end"] > nxt["start"]:
                conflicts.append(
                    {
                        "date": day_str,
                        "message": (
                            f"{day_str}: '{curr['title']}' ({curr['start']}–{curr['end']}) "
                            f"overlaps with '{nxt['title']}' ({nxt['start']}–{nxt['end']})."
                        ),
                    }
                )
    return conflicts


def get_timetable_payload(ref_date_str: str = "") -> dict[str, Any]:
    """Assemble Daily, Weekly, Calendar, Upcoming, and Unfinished data from SQLite."""
    today_date = date.today()
    if ref_date_str:
        try:
            selected_date = datetime.strptime(ref_date_str, "%Y-%m-%d").date()
        except ValueError:
            selected_date = today_date
    else:
        selected_date = today_date

    selected_iso = selected_date.isoformat()
    today_iso = today_date.isoformat()

    all_tasks = tasks_repo.list_tasks()
    all_breaks = list_breaks()

    # Daily items
    daily_tasks = [t for t in all_tasks if t["task_date"] == selected_iso]
    daily_breaks = [b for b in all_breaks if b["break_date"] == selected_iso]

    # Weekly range (Mon..Sun containing selected_date)
    week_start = selected_date - timedelta(days=selected_date.weekday())
    week_days = []
    for offset in range(7):
        day_obj = week_start + timedelta(days=offset)
        day_iso = day_obj.isoformat()
        week_days.append(
            {
                "date": day_iso,
                "label": day_obj.strftime("%a"),
                "short_date": day_obj.strftime("%b %d"),
                "is_today": day_iso == today_iso,
                "tasks": [t for t in all_tasks if t["task_date"] == day_iso],
                "breaks": [b for b in all_breaks if b["break_date"] == day_iso],
            }
        )

    # Calendar month grid (Mon..Sun rows covering selected_date's month)
    cal = calendar.Calendar(firstweekday=0)
    month_dates = cal.monthdatescalendar(selected_date.year, selected_date.month)
    calendar_weeks = []
    for week in month_dates:
        row_cells = []
        for cell_date in week:
            cell_iso = cell_date.isoformat()
            row_cells.append(
                {
                    "date": cell_iso,
                    "day": cell_date.day,
                    "in_month": cell_date.month == selected_date.month,
                    "is_today": cell_iso == today_iso,
                    "is_selected": cell_iso == selected_iso,
                    "tasks": [t for t in all_tasks if t["task_date"] == cell_iso],
                    "breaks": [b for b in all_breaks if b["break_date"] == cell_iso],
                }
            )
        calendar_weeks.append(row_cells)

    upcoming_tasks = [
        t for t in all_tasks if (not t["is_completed"]) and t["task_date"] >= today_iso
    ]
    unfinished_tasks = [t for t in all_tasks if not t["is_completed"]]
    conflicts = detect_all_overlaps(all_tasks, all_breaks)

    distinct_subjects = sorted(
        {t["subject"] for t in all_tasks if t["subject"].strip()}
    )

    return {
        "today_iso": today_iso,
        "selected_date": selected_iso,
        "selected_label": selected_date.strftime("%A, %b %d, %Y"),
        "week_label": f"{week_start.strftime('%b %d')} – {(week_start + timedelta(days=6)).strftime('%b %d, %Y')}",
        "month_label": selected_date.strftime("%B %Y"),
        "daily_tasks": daily_tasks,
        "daily_breaks": daily_breaks,
        "week_days": week_days,
        "calendar_weeks": calendar_weeks,
        "all_tasks": all_tasks,
        "all_breaks": all_breaks,
        "upcoming_tasks": upcoming_tasks,
        "unfinished_tasks": unfinished_tasks,
        "conflicts": conflicts,
        "subjects": distinct_subjects,
    }


def _merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _compute_free_gaps(
    window_start: int, window_end: int, occupied: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    clipped = [
        (max(window_start, s), min(window_end, e))
        for s, e in occupied
        if e > window_start and s < window_end
    ]
    merged = _merge_intervals(clipped)
    gaps: list[tuple[int, int]] = []
    cursor = window_start
    for occ_start, occ_end in merged:
        if occ_start > cursor:
            gaps.append((cursor, occ_start))
        cursor = max(cursor, occ_end)
    if cursor < window_end:
        gaps.append((cursor, window_end))
    return gaps


def generate_smart_schedule(payload: dict[str, Any]) -> dict[str, Any]:
    """Generate a non-overlapping study schedule with reserved breaks in SQLite."""
    if not isinstance(payload, dict):
        raise TaskValidationError("Invalid JSON request body.")

    target_date = _parse_date(str(payload.get("target_date", "")), "Target date", required=True)
    day_start = _parse_time(str(payload.get("day_start", "08:00")), "Day start time")
    day_end = _parse_time(str(payload.get("day_end", "22:00")), "Day end time")

    win_start_min = _time_minutes(day_start)
    win_end_min = _time_minutes(day_end)
    if win_end_min <= win_start_min:
        raise TaskValidationError("Available window end time must be after start time.")

    try:
        available_hours = float(payload.get("available_hours", 0))
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Available study hours must be a valid number.") from exc

    if available_hours <= 0 or available_hours > 16:
        raise TaskValidationError("Available study hours must be between 0.5 and 16 hours.")

    try:
        session_minutes = int(payload.get("session_minutes", 60))
        break_minutes = int(payload.get("break_minutes", 15))
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Session and break durations must be whole numbers.") from exc

    if session_minutes < 15 or session_minutes > 180:
        raise TaskValidationError("Study session length must be between 15 and 180 minutes.")
    if break_minutes < 0 or break_minutes > 60:
        raise TaskValidationError("Break duration must be between 0 and 60 minutes.")

    raw_subjects = payload.get("subjects")
    if not isinstance(raw_subjects, list) or not raw_subjects:
        raise TaskValidationError("Select at least one subject with priority to schedule.")

    subjects: list[dict[str, str]] = []
    for item in raw_subjects:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        prio = str(item.get("priority", "Medium")).strip().title()
        if prio not in VALID_PRIORITIES:
            raise TaskValidationError(f"Invalid priority '{prio}' for subject '{name}'.")
        focus_note = str(item.get("title", "")).strip()
        subjects.append({"name": name, "priority": prio, "title": focus_note})

    if not subjects:
        raise TaskValidationError("Provide at least one valid subject name.")

    # Sort subjects strictly by priority (High -> Medium -> Low), keeping user order on ties
    subjects.sort(key=lambda s: PRIORITY_RANK[s["priority"]])

    overwrite_existing = bool(payload.get("overwrite_existing", False))
    confirmed = bool(payload.get("confirmed", False))

    existing_tasks = tasks_repo.list_tasks(task_date=target_date)
    existing_breaks = list_breaks(break_date=target_date)
    existing_count = len(existing_tasks) + len(existing_breaks)

    if overwrite_existing and existing_count > 0 and not confirmed:
        return {
            "requires_confirmation": True,
            "existing_count": existing_count,
            "target_date": target_date,
            "message": (
                f"{target_date} already has {len(existing_tasks)} task(s) and "
                f"{len(existing_breaks)} break(s). Please confirm before overwriting."
            ),
        }

    db = get_db()

    if overwrite_existing and confirmed and existing_count > 0:
        db.execute("DELETE FROM tasks WHERE task_date = ?", (target_date,))
        db.execute("DELETE FROM timetable_breaks WHERE break_date = ?", (target_date,))
        occupied: list[tuple[int, int]] = []
    else:
        occupied = [
            (_time_minutes(t["start_time"]), _time_minutes(t["end_time"]))
            for t in existing_tasks
        ] + [
            (_time_minutes(b["start_time"]), _time_minutes(b["end_time"]))
            for b in existing_breaks
        ]

    gaps = _compute_free_gaps(win_start_min, win_end_min, occupied)
    total_free_minutes = sum(end - start for start, end in gaps)
    requested_minutes = int(round(available_hours * 60))

    if total_free_minutes < 15:
        raise TaskValidationError(
            f"No free study window (at least 15 mins) available on {target_date} between {day_start} and {day_end}.",
            status_code=409,
        )

    # Distribute requested study minutes across prioritized subjects in session-sized blocks
    target_study_minutes = min(requested_minutes, total_free_minutes)
    total_weight = sum(PRIORITY_WEIGHT[s["priority"]] for s in subjects)

    subject_remaining = {}
    allocated = 0
    for idx, subj in enumerate(subjects):
        if idx == len(subjects) - 1:
            mins = max(0, target_study_minutes - allocated)
        else:
            mins = int(round(target_study_minutes * (PRIORITY_WEIGHT[subj["priority"]] / total_weight)))
            mins = (mins // 5) * 5
            allocated += mins
        subject_remaining[idx] = mins

    # Build ordered queue of session chunks prioritizing High -> Medium -> Low
    session_queue: list[tuple[dict[str, str], int]] = []
    while any(v >= 15 for v in subject_remaining.values()):
        progressed = False
        for idx, subj in enumerate(subjects):
            rem = subject_remaining[idx]
            if rem >= 15:
                chunk = min(session_minutes, rem)
                session_queue.append((subj, chunk))
                subject_remaining[idx] = rem - chunk
                progressed = True
        if not progressed:
            break

    created_tasks: list[dict[str, Any]] = []
    created_breaks: list[dict[str, Any]] = []

    gap_idx = 0
    cursor = gaps[0][0] if gaps else win_end_min

    for queue_pos, (subj, desired_mins) in enumerate(session_queue):
        remaining_chunk = desired_mins
        placed = False

        while gap_idx < len(gaps):
            gap_start, gap_end = gaps[gap_idx]
            cursor = max(cursor, gap_start)
            avail_in_gap = gap_end - cursor

            if avail_in_gap >= 15:
                alloc = min(remaining_chunk, avail_in_gap)
                s_start = cursor
                s_end = cursor + alloc
                title = subj["title"] or f"{subj['name']} Study Session"

                cur = db.execute(
                    """
                    INSERT INTO tasks (
                        title, subject, description, task_date, start_time, end_time,
                        priority, deadline, is_completed
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, '', 0)
                    """,
                    (
                        title,
                        subj["name"],
                        f"Auto-scheduled {subj['priority']} priority study block ({alloc} mins).",
                        target_date,
                        _minutes_to_hhmm(s_start),
                        _minutes_to_hhmm(s_end),
                        subj["priority"],
                    ),
                )
                created_tasks.append(
                    {
                        "id": int(cur.lastrowid),
                        "title": title,
                        "subject": subj["name"],
                        "task_date": target_date,
                        "start_time": _minutes_to_hhmm(s_start),
                        "end_time": _minutes_to_hhmm(s_end),
                        "priority": subj["priority"],
                    }
                )
                cursor = s_end
                placed = True

                # Reserve break time after session if break fits before gap ends & more sessions follow
                has_more_sessions = queue_pos < len(session_queue) - 1
                if break_minutes > 0 and has_more_sessions and (gap_end - cursor) >= (break_minutes + 15):
                    b_start = cursor
                    b_end = cursor + break_minutes
                    b_cur = db.execute(
                        """
                        INSERT INTO timetable_breaks (title, break_date, start_time, end_time)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            "Reserved Break",
                            target_date,
                            _minutes_to_hhmm(b_start),
                            _minutes_to_hhmm(b_end),
                        ),
                    )
                    created_breaks.append(
                        {
                            "id": int(b_cur.lastrowid),
                            "title": "Reserved Break",
                            "break_date": target_date,
                            "start_time": _minutes_to_hhmm(b_start),
                            "end_time": _minutes_to_hhmm(b_end),
                        }
                    )
                    cursor = b_end
                break

            gap_idx += 1
            if gap_idx < len(gaps):
                cursor = gaps[gap_idx][0]

        if not placed:
            break

    db.commit()

    scheduled_minutes = sum(
        _time_minutes(t["end_time"]) - _time_minutes(t["start_time"])
        for t in created_tasks
    )
    return {
        "requires_confirmation": False,
        "target_date": target_date,
        "scheduled_hours": round(scheduled_minutes / 60.0, 2),
        "created_tasks": created_tasks,
        "created_breaks": created_breaks,
        "overwrote_existing": bool(overwrite_existing and confirmed and existing_count > 0),
    }
