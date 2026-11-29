"""SQLite repository for balanced Points, Streaks, Goals, Badges, Records & Leaderboard."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import sqlite3
from typing import Any

from . import analytics_repo
from .analytics_repo import format_hm
from .db import get_db
from .tasks_repo import TaskValidationError


PRIORITY_POINTS = {"High": 30, "Medium": 20, "Low": 10}
DAILY_FOCUS_POINT_CAP = 4  # Max 4 focus sessions/day earn points to reward consistency over cramming


def get_productivity_goals() -> dict[str, Any]:
    """Return persisted weekly study goals and optional leaderboard setting."""
    db = get_db()
    db.execute("INSERT OR IGNORE INTO productivity_goals (id) VALUES (1)")
    db.commit()
    row = db.execute("SELECT * FROM productivity_goals WHERE id = 1").fetchone()
    assert row is not None
    return {
        "weekly_study_hours_goal": float(row["weekly_study_hours_goal"]),
        "weekly_tasks_goal": int(row["weekly_tasks_goal"]),
        "weekly_active_days_goal": int(row["weekly_active_days_goal"]),
        "leaderboard_enabled": bool(row["leaderboard_enabled"]),
        "display_name": row["display_name"],
        "updated_at": row["updated_at"],
    }


def update_productivity_goals(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and persist personal weekly goals and leaderboard opt-in."""
    if not isinstance(payload, dict):
        raise TaskValidationError("Invalid JSON request body.")

    current = get_productivity_goals()
    try:
        hours_goal = float(payload.get("weekly_study_hours_goal", current["weekly_study_hours_goal"]))
        tasks_goal = int(payload.get("weekly_tasks_goal", current["weekly_tasks_goal"]))
        days_goal = int(payload.get("weekly_active_days_goal", current["weekly_active_days_goal"]))
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Weekly goals must be valid numbers.") from exc

    if hours_goal < 1 or hours_goal > 80:
        raise TaskValidationError("Weekly study hours goal must be between 1 and 80 hours.")
    if tasks_goal < 1 or tasks_goal > 200:
        raise TaskValidationError("Weekly tasks goal must be between 1 and 200.")
    if days_goal < 1 or days_goal > 7:
        raise TaskValidationError("Weekly active days goal must be between 1 and 7.")

    leaderboard_enabled = (
        1 if bool(payload.get("leaderboard_enabled", current["leaderboard_enabled"])) else 0
    )
    display_name = str(payload.get("display_name", current["display_name"])).strip() or "You"

    db = get_db()
    db.execute(
        """
        UPDATE productivity_goals
        SET weekly_study_hours_goal = ?,
            weekly_tasks_goal = ?,
            weekly_active_days_goal = ?,
            leaderboard_enabled = ?,
            display_name = ?,
            updated_at = datetime('now')
        WHERE id = 1
        """,
        (hours_goal, tasks_goal, days_goal, leaderboard_enabled, display_name[:40]),
    )
    db.commit()
    return get_productivity_goals()


def _compute_streaks(active_dates: set[str], ref_date: date) -> tuple[int, int, bool]:
    """Compute (current_streak, longest_streak, active_today) from sorted ISO dates."""
    if not active_dates:
        return 0, 0, False

    parsed_dates = sorted(datetime.strptime(d, "%Y-%m-%d").date() for d in active_dates)
    longest = 1
    run = 1
    for i in range(1, len(parsed_dates)):
        if (parsed_dates[i] - parsed_dates[i - 1]).days == 1:
            run += 1
            longest = max(longest, run)
        else:
            run = 1

    today_active = ref_date in parsed_dates
    anchor = ref_date if today_active else (ref_date - timedelta(days=1))
    current = 0
    cursor = anchor
    date_set = set(parsed_dates)
    while cursor in date_set:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest, today_active


def list_friends() -> list[dict[str, Any]]:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM friend_leaderboard ORDER BY points DESC, streak_days DESC, friend_name ASC"
    ).fetchall()
    return [
        {
            "id": r["id"],
            "friend_name": r["friend_name"],
            "points": int(r["points"]),
            "streak_days": int(r["streak_days"]),
            "tasks_completed": int(r["tasks_completed"]),
        }
        for r in rows
    ]


def add_friend(payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("friend_name", "")).strip()
    if not name:
        raise TaskValidationError("Friend name is required.")
    try:
        points = max(0, int(payload.get("points", 0)))
        streak_days = max(0, int(payload.get("streak_days", 0)))
        tasks_completed = max(0, int(payload.get("tasks_completed", 0)))
    except (TypeError, ValueError) as exc:
        raise TaskValidationError("Points, streak, and tasks must be whole numbers.") from exc

    db = get_db()
    try:
        cur = db.execute(
            """
            INSERT INTO friend_leaderboard (friend_name, points, streak_days, tasks_completed)
            VALUES (?, ?, ?, ?)
            """,
            (name[:40], points, streak_days, tasks_completed),
        )
        db.commit()
    except sqlite3.IntegrityError as exc:
        raise TaskValidationError(f"Friend '{name}' is already on your leaderboard.", status_code=409) from exc

    row = db.execute("SELECT * FROM friend_leaderboard WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    assert row is not None
    return {
        "id": row["id"],
        "friend_name": row["friend_name"],
        "points": int(row["points"]),
        "streak_days": int(row["streak_days"]),
        "tasks_completed": int(row["tasks_completed"]),
    }


def delete_friend(friend_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM friend_leaderboard WHERE id = ?", (friend_id,))
    db.commit()
    return cur.rowcount > 0


def _pick_motivational_message(
    current_streak: int,
    active_today: bool,
    goals_met_count: int,
    completed_tasks_today: int,
    total_points: int,
) -> dict[str, str]:
    if goals_met_count == 3:
        return {
            "headline": "Weekly Goals Achieved!",
            "message": "You hit your study hours, task completion, and consistency targets this week. Keep the momentum balanced with proper breaks.",
        }
    if current_streak >= 7:
        return {
            "headline": f"{current_streak}-Day Consistency Streak!",
            "message": "Your daily discipline is paying off. Steady progress beats last-minute cramming every time.",
        }
    if current_streak >= 2 and not active_today:
        return {
            "headline": f"Protect Your {current_streak}-Day Streak",
            "message": "Complete one task or a short 25-minute Focus Room session today to extend your study streak.",
        }
    if completed_tasks_today >= 1:
        return {
            "headline": "Strong Progress Today",
            "message": f"You already completed {completed_tasks_today} task(s) today and earned {total_points} total points. Keep going one block at a time.",
        }
    return {
        "headline": "Start Small, Stay Consistent",
        "message": "Consistency and completed goals earn more rewards than marathon hours. Start with one priority task or a 25-minute session.",
    }


def get_motivation_summary(today: date | None = None) -> dict[str, Any]:
    """Compute points, streaks, goals, badges, personal records, comparisons & leaderboard."""
    ref_date = today or date.today()
    today_iso = ref_date.isoformat()
    goals = get_productivity_goals()
    db = get_db()

    # 1. Task points (High=30, Medium=20, Low=10) + active dates
    completed_tasks = db.execute(
        "SELECT id, priority, task_date FROM tasks WHERE is_completed = 1"
    ).fetchall()
    task_points = sum(PRIORITY_POINTS.get(r["priority"], 10) for r in completed_tasks)
    completed_tasks_count = len(completed_tasks)
    completed_tasks_today = sum(1 for r in completed_tasks if r["task_date"] == today_iso)

    tasks_per_day: dict[str, int] = {}
    for r in completed_tasks:
        d = r["task_date"]
        tasks_per_day[d] = tasks_per_day.get(d, 0) + 1

    # 2. Assignment & Revision points
    completed_assignments_count = int(
        db.execute("SELECT COUNT(*) AS c FROM assignments WHERE is_completed = 1").fetchone()["c"]
    )
    assignment_points = completed_assignments_count * 25

    completed_revisions = db.execute(
        "SELECT scheduled_date FROM revision_schedules WHERE is_completed = 1"
    ).fetchall()
    completed_revisions_count = len(completed_revisions)
    revision_points = completed_revisions_count * 15

    # 3. Focus sessions points (capped at DAILY_FOCUS_POINT_CAP per day to discourage unhealthy cramming)
    focus_rows = db.execute(
        """
        SELECT session_date, active_seconds
        FROM focus_sessions
        WHERE status IN ('completed', 'stopped')
        ORDER BY session_date ASC, id ASC
        """
    ).fetchall()

    focus_days_counts: dict[str, int] = {}
    focus_secs_by_day: dict[str, int] = {}
    qualifying_focus_count = 0
    for r in focus_rows:
        day = r["session_date"]
        secs = int(r["active_seconds"])
        focus_secs_by_day[day] = focus_secs_by_day.get(day, 0) + secs
        if secs >= 600:
            qualifying_focus_count += 1
            focus_days_counts[day] = min(DAILY_FOCUS_POINT_CAP, focus_days_counts.get(day, 0) + 1)

    focus_points = sum(cnt * 20 for cnt in focus_days_counts.values())

    # 4. Break wellness count (for Balanced Scholar badge)
    wellness_breaks_count = int(
        db.execute(
            "SELECT COUNT(*) AS c FROM break_sessions WHERE hydration_done = 1 OR stretch_done = 1"
        ).fetchone()["c"]
    )

    # 5. Active dates & Daily Streak
    active_dates = (
        {r["task_date"] for r in completed_tasks}
        | {day for day, secs in focus_secs_by_day.items() if secs >= 300}
        | {r["scheduled_date"] for r in completed_revisions}
    )
    current_streak, longest_streak, active_today = _compute_streaks(active_dates, ref_date)
    streak_points = current_streak * 15

    # 6. Weekly Study Goals & Weekly Comparison (This Week vs Last Week)
    this_week_start = ref_date - timedelta(days=ref_date.weekday())
    this_week_end = this_week_start + timedelta(days=6)
    last_week_start = this_week_start - timedelta(days=7)
    last_week_end = this_week_start - timedelta(days=1)

    this_analytics = analytics_repo.get_analytics_payload(date_str=today_iso, subject_scope="week")
    last_analytics = analytics_repo.get_analytics_payload(
        date_str=last_week_start.isoformat(), subject_scope="week"
    )

    this_week_hours = float(this_analytics["weekly"]["total_study_hours"])
    this_week_tasks = int(this_analytics["weekly"]["completed_tasks"])
    this_week_active_days = sum(
        1
        for d in range(7)
        if (this_week_start + timedelta(days=d)).isoformat() in active_dates
    )

    last_week_hours = float(last_analytics["weekly"]["total_study_hours"])
    last_week_tasks = int(last_analytics["weekly"]["completed_tasks"])
    last_week_active_days = sum(
        1
        for d in range(7)
        if (last_week_start + timedelta(days=d)).isoformat() in active_dates
    )

    hours_goal_met = this_week_hours >= goals["weekly_study_hours_goal"]
    tasks_goal_met = this_week_tasks >= goals["weekly_tasks_goal"]
    days_goal_met = this_week_active_days >= goals["weekly_active_days_goal"]
    goals_met_count = int(hours_goal_met) + int(tasks_goal_met) + int(days_goal_met)
    goal_bonus_points = (50 if hours_goal_met else 0) + (50 if tasks_goal_met else 0) + (50 if days_goal_met else 0)

    total_points = (
        task_points
        + assignment_points
        + revision_points
        + focus_points
        + streak_points
        + goal_bonus_points
    )

    # 7. Achievement Badges (multi-dimensional: tasks, consistency, goals, focus, revisions, balance)
    badge_specs = [
        {
            "id": "first_task",
            "title": "First Step",
            "description": "Complete your first study task.",
            "unlocked": completed_tasks_count >= 1,
            "category": "Tasks",
        },
        {
            "id": "task_finisher",
            "title": "Task Finisher",
            "description": "Complete 5 or more scheduled tasks.",
            "unlocked": completed_tasks_count >= 5,
            "category": "Tasks",
        },
        {
            "id": "streak_3",
            "title": "3-Day Rhythm",
            "description": "Maintain a 3-day consecutive study streak.",
            "unlocked": longest_streak >= 3,
            "category": "Consistency",
        },
        {
            "id": "streak_7",
            "title": "7-Day Momentum",
            "description": "Maintain a 7-day consecutive study streak.",
            "unlocked": longest_streak >= 7,
            "category": "Consistency",
        },
        {
            "id": "goal_getter",
            "title": "Goal Getter",
            "description": "Meet all 3 weekly goals (hours, tasks, and active days).",
            "unlocked": goals_met_count == 3,
            "category": "Goals",
        },
        {
            "id": "focus_builder",
            "title": "Deep Focus Builder",
            "description": "Complete 3 or more Focus Room sessions (10+ mins each).",
            "unlocked": qualifying_focus_count >= 3,
            "category": "Focus",
        },
        {
            "id": "revision_pro",
            "title": "Spaced Reviewer",
            "description": "Complete 3 or more spaced-repetition revisions.",
            "unlocked": completed_revisions_count >= 3,
            "category": "Revision",
        },
        {
            "id": "balanced_scholar",
            "title": "Balanced Scholar",
            "description": "Complete a task, a focus session, and a break wellness check.",
            "unlocked": (completed_tasks_count >= 1 and qualifying_focus_count >= 1 and wellness_breaks_count >= 1),
            "category": "Balance",
        },
    ]

    # 8. Personal Study Records
    if focus_secs_by_day:
        best_day_iso, best_day_secs = max(focus_secs_by_day.items(), key=lambda kv: kv[1])
        best_day_record = f"{format_hm(best_day_secs)} ({best_day_iso})"
    else:
        best_day_record = "No focus records yet"

    if tasks_per_day:
        best_task_day_iso, best_task_cnt = max(tasks_per_day.items(), key=lambda kv: kv[1])
        best_tasks_day_record = f"{best_task_cnt} task(s) ({best_task_day_iso})"
    else:
        best_tasks_day_record = "No completed tasks yet"

    records = {
        "longest_streak": f"{longest_streak} day(s)",
        "best_study_day": best_day_record,
        "most_tasks_day": best_tasks_day_record,
        "total_completed_tasks": completed_tasks_count,
        "total_points": total_points,
    }

    # 9. Weekly Comparison & Monthly Report
    weekly_comparison = {
        "this_week_label": this_analytics["weekly"]["week_label"],
        "this_week_hours": this_analytics["weekly"]["total_study_formatted"],
        "this_week_tasks": this_week_tasks,
        "this_week_active_days": this_week_active_days,
        "last_week_label": last_analytics["weekly"]["week_label"],
        "last_week_hours": last_analytics["weekly"]["total_study_formatted"],
        "last_week_tasks": last_week_tasks,
        "last_week_active_days": last_week_active_days,
        "hours_delta": round(this_week_hours - last_week_hours, 2),
        "tasks_delta": this_week_tasks - last_week_tasks,
    }

    monthly_data = this_analytics["monthly"]
    month_prefix = today_iso[:7]
    month_completed_tasks = sum(
        1 for r in completed_tasks if str(r["task_date"]).startswith(month_prefix)
    )
    monthly_active_days = sum(1 for d in active_dates if d.startswith(month_prefix))
    monthly_report = {
        "month_label": monthly_data["month_label"],
        "total_study_formatted": monthly_data["total_study_formatted"],
        "average_daily_formatted": monthly_data["average_daily_formatted"],
        "best_day_label": monthly_data["best_day_label"],
        "comparison_label": monthly_data["comparison_label"],
        "completed_tasks": month_completed_tasks,
        "active_days": monthly_active_days,
    }

    # 10. Optional Friends Leaderboard (sorted descending by points)
    friends = list_friends()
    leaderboard_entries = [
        {
            "id": None,
            "name": goals["display_name"],
            "points": total_points,
            "streak_days": current_streak,
            "tasks_completed": completed_tasks_count,
            "is_self": True,
        }
    ] + [
        {
            "id": f["id"],
            "name": f["friend_name"],
            "points": f["points"],
            "streak_days": f["streak_days"],
            "tasks_completed": f["tasks_completed"],
            "is_self": False,
        }
        for f in friends
    ]
    leaderboard_entries.sort(key=lambda e: (-e["points"], -e["streak_days"], e["name"]))

    motivational = _pick_motivational_message(
        current_streak=current_streak,
        active_today=active_today,
        goals_met_count=goals_met_count,
        completed_tasks_today=completed_tasks_today,
        total_points=total_points,
    )

    unlocked_badges = [b for b in badge_specs if b["unlocked"]]

    return {
        "points": {
            "total": total_points,
            "breakdown": {
                "tasks": task_points,
                "assignments": assignment_points,
                "revisions": revision_points,
                "focus_consistency": focus_points,
                "streak_bonus": streak_points,
                "goal_bonus": goal_bonus_points,
            },
        },
        "streak": {
            "current": current_streak,
            "longest": longest_streak,
            "active_today": active_today,
        },
        "goals": {
            **goals,
            "current_hours": this_week_hours,
            "current_tasks": this_week_tasks,
            "current_active_days": this_week_active_days,
            "hours_pct": min(100, round((this_week_hours / goals["weekly_study_hours_goal"]) * 100)),
            "tasks_pct": min(100, round((this_week_tasks / goals["weekly_tasks_goal"]) * 100)),
            "days_pct": min(100, round((this_week_active_days / goals["weekly_active_days_goal"]) * 100)),
            "goals_met_count": goals_met_count,
        },
        "badges": badge_specs,
        "unlocked_count": len(unlocked_badges),
        "total_badges": len(badge_specs),
        "records": records,
        "weekly_comparison": weekly_comparison,
        "monthly_report": monthly_report,
        "motivational": motivational,
        "leaderboard": leaderboard_entries,
    }
