"""SQLite-backed Study Time Analytics calculations (Daily, Weekly, Monthly, Subject)."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
import re
from typing import Any

from .db import get_db
from .tasks_repo import _time_minutes


def format_hm(total_seconds: int | float) -> str:
    """Format seconds into readable 'Xh Ym' string."""
    secs = max(0, int(round(total_seconds)))
    total_minutes = secs // 60
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours}h {minutes}m"


def _seconds_to_hours(total_seconds: int | float) -> float:
    return round(max(0.0, float(total_seconds)) / 3600.0, 2)


def _categorize_subject(subject: str) -> str:
    """Map raw subject string into Java, Python, DSA, OS, or Other."""
    cleaned = (subject or "").strip().lower()
    if "java" in cleaned and "javascript" not in cleaned:
        return "Java"
    if "python" in cleaned:
        return "Python"
    if "dsa" in cleaned or "data structure" in cleaned or "algorithm" in cleaned:
        return "DSA"
    if re.search(r"\bos\b", cleaned) or "operating system" in cleaned:
        return "OS"
    return "Other"


def _parse_ref_date(date_str: str | None) -> date:
    if date_str:
        try:
            return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            pass
    return date.today()


def _break_seconds_for_range(start_iso: str, end_iso: str) -> dict[str, int]:
    """Sum actual break seconds per break_date in [start_iso, end_iso]."""
    db = get_db()
    rows = db.execute(
        """
        SELECT break_date, target_duration_seconds, status,
               started_epoch, ended_epoch, accumulated_paused_seconds
        FROM break_sessions
        WHERE break_date >= ? AND break_date <= ?
          AND status = 'completed'
        """,
        (start_iso, end_iso),
    ).fetchall()

    by_day: dict[str, int] = {}
    for row in rows:
        target = int(row["target_duration_seconds"])
        if row["ended_epoch"] is not None:
            raw = max(
                0.0,
                (float(row["ended_epoch"]) - float(row["started_epoch"]))
                - float(row["accumulated_paused_seconds"]),
            )
            dur = min(target, int(round(raw)))
        else:
            dur = target
        day = row["break_date"]
        by_day[day] = by_day.get(day, 0) + dur
    return by_day


def _focus_seconds_by_day(start_iso: str, end_iso: str) -> dict[str, int]:
    """Sum active focus seconds per session_date in [start_iso, end_iso]."""
    db = get_db()
    rows = db.execute(
        """
        SELECT session_date, COALESCE(SUM(active_seconds), 0) AS total_secs
        FROM focus_sessions
        WHERE session_date >= ? AND session_date <= ?
          AND status IN ('completed', 'stopped')
        GROUP BY session_date
        """,
        (start_iso, end_iso),
    ).fetchall()
    return {row["session_date"]: int(row["total_secs"]) for row in rows}


def _tasks_stats_by_day(start_iso: str, end_iso: str) -> dict[str, dict[str, Any]]:
    """Aggregate completed count, pending count, and planned seconds per task_date."""
    db = get_db()
    rows = db.execute(
        """
        SELECT task_date, start_time, end_time, is_completed
        FROM tasks
        WHERE task_date >= ? AND task_date <= ?
        """,
        (start_iso, end_iso),
    ).fetchall()

    stats: dict[str, dict[str, Any]] = {}
    for row in rows:
        day = row["task_date"]
        entry = stats.setdefault(
            day, {"completed": 0, "pending": 0, "total": 0, "planned_seconds": 0}
        )
        entry["total"] += 1
        if row["is_completed"]:
            entry["completed"] += 1
        else:
            entry["pending"] += 1
        dur_mins = max(0, _time_minutes(row["end_time"]) - _time_minutes(row["start_time"]))
        entry["planned_seconds"] += dur_mins * 60
    return stats


def _compute_subject_breakdown(start_iso: str | None, end_iso: str | None) -> dict[str, Any]:
    """Compute exact subject study time + Java/Python/DSA/OS/Other buckets."""
    db = get_db()
    if start_iso and end_iso:
        rows = db.execute(
            """
            SELECT subject, COALESCE(SUM(active_seconds), 0) AS total_secs
            FROM focus_sessions
            WHERE session_date >= ? AND session_date <= ?
              AND status IN ('completed', 'stopped')
            GROUP BY subject
            ORDER BY total_secs DESC, subject ASC
            """,
            (start_iso, end_iso),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT subject, COALESCE(SUM(active_seconds), 0) AS total_secs
            FROM focus_sessions
            WHERE status IN ('completed', 'stopped')
            GROUP BY subject
            ORDER BY total_secs DESC, subject ASC
            """
        ).fetchall()

    buckets = {"Java": 0, "Python": 0, "DSA": 0, "OS": 0, "Other": 0}
    raw_subjects: list[dict[str, Any]] = []
    other_details: list[dict[str, Any]] = []

    for row in rows:
        subj = row["subject"]
        secs = int(row["total_secs"])
        bucket = _categorize_subject(subj)
        buckets[bucket] += secs
        item = {
            "subject": subj,
            "category": bucket,
            "seconds": secs,
            "hours": _seconds_to_hours(secs),
            "formatted": format_hm(secs),
        }
        raw_subjects.append(item)
        if bucket == "Other":
            other_details.append(item)

    core_cards = [
        {
            "name": name,
            "seconds": buckets[name],
            "hours": _seconds_to_hours(buckets[name]),
            "formatted": format_hm(buckets[name]),
        }
        for name in ("Java", "Python", "DSA", "OS", "Other")
    ]

    return {
        "buckets": core_cards,
        "raw_subjects": raw_subjects,
        "other_subjects": other_details,
        "chart": {
            "labels": [c["name"] for c in core_cards],
            "hours": [c["hours"] for c in core_cards],
            "formatted": [c["formatted"] for c in core_cards],
        },
    }


def get_analytics_payload(
    date_str: str | None = None,
    subject_scope: str = "month",
) -> dict[str, Any]:
    """Compute Daily, Weekly, Monthly, and Subject analytics from SQLite records."""
    ref_date = _parse_ref_date(date_str)
    ref_iso = ref_date.isoformat()

    # ------------------------------------------------------------------
    # 1. DAILY REPORT (for ref_date)
    # ------------------------------------------------------------------
    daily_focus_map = _focus_seconds_by_day(ref_iso, ref_iso)
    daily_study_secs = daily_focus_map.get(ref_iso, 0)

    daily_break_map = _break_seconds_for_range(ref_iso, ref_iso)
    daily_break_secs = daily_break_map.get(ref_iso, 0)

    daily_task_map = _tasks_stats_by_day(ref_iso, ref_iso)
    day_task = daily_task_map.get(
        ref_iso, {"completed": 0, "pending": 0, "total": 0, "planned_seconds": 0}
    )
    daily_prod_pct = (
        round((day_task["completed"] / day_task["total"]) * 100)
        if day_task["total"] > 0
        else 0
    )

    daily_subjects = _compute_subject_breakdown(ref_iso, ref_iso)

    daily_report = {
        "date": ref_iso,
        "date_label": ref_date.strftime("%A, %b %d, %Y"),
        "total_study_seconds": daily_study_secs,
        "total_study_hours": _seconds_to_hours(daily_study_secs),
        "total_study_formatted": format_hm(daily_study_secs),
        "total_break_seconds": daily_break_secs,
        "total_break_hours": _seconds_to_hours(daily_break_secs),
        "total_break_formatted": format_hm(daily_break_secs),
        "completed_tasks": day_task["completed"],
        "pending_tasks": day_task["pending"],
        "total_tasks": day_task["total"],
        "productivity_pct": daily_prod_pct,
        "subjects": daily_subjects["raw_subjects"],
    }

    # ------------------------------------------------------------------
    # 2. WEEKLY REPORT (Monday .. Sunday containing ref_date)
    # ------------------------------------------------------------------
    week_start = ref_date - timedelta(days=ref_date.weekday())
    week_end = week_start + timedelta(days=6)
    week_start_iso = week_start.isoformat()
    week_end_iso = week_end.isoformat()

    week_focus_map = _focus_seconds_by_day(week_start_iso, week_end_iso)
    week_task_map = _tasks_stats_by_day(week_start_iso, week_end_iso)

    week_days_list = []
    weekly_study_secs = 0
    weekly_planned_secs = 0
    weekly_completed_tasks = 0
    weekly_total_tasks = 0

    for offset in range(7):
        day_obj = week_start + timedelta(days=offset)
        day_iso = day_obj.isoformat()
        actual_secs = week_focus_map.get(day_iso, 0)
        t_info = week_task_map.get(
            day_iso, {"completed": 0, "pending": 0, "total": 0, "planned_seconds": 0}
        )
        planned_secs = t_info["planned_seconds"]

        weekly_study_secs += actual_secs
        weekly_planned_secs += planned_secs
        weekly_completed_tasks += t_info["completed"]
        weekly_total_tasks += t_info["total"]

        week_days_list.append(
            {
                "date": day_iso,
                "label": day_obj.strftime("%a"),
                "short_date": day_obj.strftime("%b %d"),
                "actual_seconds": actual_secs,
                "actual_hours": _seconds_to_hours(actual_secs),
                "actual_formatted": format_hm(actual_secs),
                "planned_seconds": planned_secs,
                "planned_hours": _seconds_to_hours(planned_secs),
                "planned_formatted": format_hm(planned_secs),
            }
        )

    weekly_avg_secs = weekly_study_secs / 7.0

    if weekly_study_secs > 0:
        best_day = max(week_days_list, key=lambda d: d["actual_seconds"])
        least_day = min(week_days_list, key=lambda d: d["actual_seconds"])
        best_day_label = f"{best_day['label']} ({best_day['short_date']}) · {best_day['actual_formatted']}"
        least_day_label = f"{least_day['label']} ({least_day['short_date']}) · {least_day['actual_formatted']}"
    else:
        best_day_label = "No study sessions logged this week"
        least_day_label = "No study sessions logged this week"

    planned_vs_actual_pct = (
        round((weekly_study_secs / weekly_planned_secs) * 100)
        if weekly_planned_secs > 0
        else 0
    )

    weekly_report = {
        "week_label": f"{week_start.strftime('%b %d')} – {week_end.strftime('%b %d, %Y')}",
        "total_study_seconds": weekly_study_secs,
        "total_study_hours": _seconds_to_hours(weekly_study_secs),
        "total_study_formatted": format_hm(weekly_study_secs),
        "average_daily_seconds": round(weekly_avg_secs),
        "average_daily_hours": _seconds_to_hours(weekly_avg_secs),
        "average_daily_formatted": format_hm(weekly_avg_secs),
        "best_day_label": best_day_label,
        "least_day_label": least_day_label,
        "completed_tasks": weekly_completed_tasks,
        "total_tasks": weekly_total_tasks,
        "planned_seconds": weekly_planned_secs,
        "planned_hours": _seconds_to_hours(weekly_planned_secs),
        "planned_formatted": format_hm(weekly_planned_secs),
        "planned_vs_actual_pct": planned_vs_actual_pct,
        "days": week_days_list,
        "chart": {
            "labels": [f"{d['label']} ({d['short_date']})" for d in week_days_list],
            "actual_hours": [d["actual_hours"] for d in week_days_list],
            "planned_hours": [d["planned_hours"] for d in week_days_list],
        },
    }

    # ------------------------------------------------------------------
    # 3. MONTHLY REPORT (calendar month of ref_date + previous month)
    # ------------------------------------------------------------------
    days_in_month = calendar.monthrange(ref_date.year, ref_date.month)[1]
    month_start = ref_date.replace(day=1)
    month_end = ref_date.replace(day=days_in_month)
    month_start_iso = month_start.isoformat()
    month_end_iso = month_end.isoformat()

    month_focus_map = _focus_seconds_by_day(month_start_iso, month_end_iso)
    month_days_list = []
    monthly_study_secs = 0

    for day_num in range(1, days_in_month + 1):
        d_obj = ref_date.replace(day=day_num)
        d_iso = d_obj.isoformat()
        secs = month_focus_map.get(d_iso, 0)
        monthly_study_secs += secs
        month_days_list.append(
            {
                "day": day_num,
                "date": d_iso,
                "seconds": secs,
                "hours": _seconds_to_hours(secs),
                "formatted": format_hm(secs),
            }
        )

    monthly_avg_secs = monthly_study_secs / float(days_in_month)
    if monthly_study_secs > 0:
        best_month_day = max(month_days_list, key=lambda d: d["seconds"])
        best_month_label = f"{ref_date.strftime('%b')} {best_month_day['day']} · {best_month_day['formatted']}"
    else:
        best_month_label = "No study sessions logged this month"

    # Previous month comparison
    prev_month_end = month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    prev_focus_map = _focus_seconds_by_day(
        prev_month_start.isoformat(), prev_month_end.isoformat()
    )
    prev_month_secs = sum(prev_focus_map.values())
    diff_secs = monthly_study_secs - prev_month_secs

    if prev_month_secs > 0:
        change_pct = round(((monthly_study_secs - prev_month_secs) / prev_month_secs) * 100)
        sign = "+" if diff_secs >= 0 else "-"
        comparison_label = f"{sign}{format_hm(abs(diff_secs))} ({change_pct:+d}% vs {prev_month_start.strftime('%b %Y')})"
    elif monthly_study_secs > 0:
        comparison_label = f"+{format_hm(monthly_study_secs)} (0h 0m in {prev_month_start.strftime('%b %Y')})"
    else:
        comparison_label = f"No sessions in {ref_date.strftime('%b %Y')} or {prev_month_start.strftime('%b %Y')}"

    monthly_report = {
        "month_label": ref_date.strftime("%B %Y"),
        "days_in_month": days_in_month,
        "total_study_seconds": monthly_study_secs,
        "total_study_hours": _seconds_to_hours(monthly_study_secs),
        "total_study_formatted": format_hm(monthly_study_secs),
        "average_daily_seconds": round(monthly_avg_secs),
        "average_daily_hours": _seconds_to_hours(monthly_avg_secs),
        "average_daily_formatted": format_hm(monthly_avg_secs),
        "best_day_label": best_month_label,
        "prev_month_label": prev_month_start.strftime("%B %Y"),
        "prev_month_seconds": prev_month_secs,
        "prev_month_formatted": format_hm(prev_month_secs),
        "comparison_label": comparison_label,
        "diff_seconds": diff_secs,
        "chart": {
            "labels": [str(d["day"]) for d in month_days_list],
            "hours": [d["hours"] for d in month_days_list],
        },
    }

    # ------------------------------------------------------------------
    # 4. SUBJECT ANALYSIS (scoped by day, week, month, or all-time)
    # ------------------------------------------------------------------
    normalized_scope = (subject_scope or "month").strip().lower()
    if normalized_scope == "day":
        subj_start, subj_end = ref_iso, ref_iso
        scope_label = f"Daily ({ref_date.strftime('%b %d, %Y')})"
    elif normalized_scope == "week":
        subj_start, subj_end = week_start_iso, week_end_iso
        scope_label = f"Weekly ({week_start.strftime('%b %d')}–{week_end.strftime('%b %d')})"
    elif normalized_scope == "all":
        subj_start, subj_end = None, None
        scope_label = "All Recorded Sessions"
    else:
        normalized_scope = "month"
        subj_start, subj_end = month_start_iso, month_end_iso
        scope_label = f"Monthly ({ref_date.strftime('%B %Y')})"

    subject_analysis = _compute_subject_breakdown(subj_start, subj_end)
    subject_analysis["scope"] = normalized_scope
    subject_analysis["scope_label"] = scope_label

    return {
        "selected_date": ref_iso,
        "daily": daily_report,
        "weekly": weekly_report,
        "monthly": monthly_report,
        "subject_analysis": subject_analysis,
    }
