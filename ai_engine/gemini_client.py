"""Gemini API backend client and SQLite-grounded offline fallback engine."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from typing import Any
import urllib.error
import urllib.request

from database import tasks_repo


GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

FEATURE_LABELS = {
    "chat": "Ask AI Study Buddy",
    "next_task": "What Should I Study Now?",
    "daily_timetable": "AI Daily Timetable",
    "weekly_timetable": "AI Weekly Timetable",
    "unfinished_analysis": "Analyze Unfinished Tasks",
    "reschedule": "Suggest Rescheduling",
    "divide_task": "Divide Large Task",
    "revision": "Recommend Revision Sessions",
    "exam_prep": "Exam Preparation Schedule",
    "weekly_productivity": "Analyze Weekly Productivity",
    "personalized_tips": "Personalized Study Suggestions",
}

PRIORITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


@dataclass
class GeminiStudyAssistant:
    """Backend-only Gemini API client with graceful error and offline fallback."""

    api_key: str = ""
    model_name: str = "gemini-2.5-flash"
    timeout_seconds: int = 20

    @property
    def is_configured(self) -> bool:
        """Return True when a Gemini API key is configured in environment."""
        return bool(self.api_key and self.api_key.strip())

    def get_status(self) -> dict[str, Any]:
        """Return public readiness metadata without ever exposing the API key."""
        return {
            "configured": self.is_configured,
            "model": self.model_name,
            "message": (
                "Gemini API configured on backend (environment variable)."
                if self.is_configured
                else "GEMINI_API_KEY not set. Using SQLite local analysis fallback until configured."
            ),
        }

    def _call_gemini_api(self, system_instruction: str, prompt_text: str) -> str:
        """Call Gemini generateContent endpoint using x-goog-api-key header."""
        url = GEMINI_ENDPOINT_TEMPLATE.format(model=self.model_name)
        body = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": prompt_text}]}],
            "generationConfig": {
                "temperature": 0.4,
                "maxOutputTokens": 1024,
            },
        }
        encoded = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=encoded,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key.strip(),
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw)

        candidates = parsed.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini API returned no response candidates.")

        parts = (candidates[0].get("content") or {}).get("parts") or []
        text_chunks = [str(p.get("text", "")) for p in parts if p.get("text")]
        reply = "\n".join(text_chunks).strip()
        if not reply:
            raise ValueError("Gemini API returned an empty response.")
        return reply

    def _compact_context_text(self, ctx: dict[str, Any]) -> str:
        """Format SQLite student records into concise, factual prompt context."""
        pending_lines = [
            (
                f"- [ID {t['id']}] {t['title']} | Subject: {t['subject']} | "
                f"{t['task_date']} {t['start_time']}-{t['end_time']} ({t['duration_hours']}h) | "
                f"Priority: {t['priority']}"
                + (f" | Deadline: {t['deadline']}" if t.get("deadline") else "")
            )
            for t in ctx["pending_tasks"][:15]
        ]
        deadline_lines = [
            f"- {d['kind']}: {d['title']} ({d['subject']}) due {d['due_date']} {d['due_time']}"
            for d in ctx["deadlines"][:10]
        ] + [
            f"- {td['kind']}: {td['title']} ({td['subject']}) due {td['due_date']} ({td['priority']})"
            for td in ctx["task_deadlines"][:10]
        ]
        focus_lines = [
            f"- {f['session_date']} | {f['subject']} | {round(f['active_seconds'] / 60, 1)} mins active ({f['status']})"
            for f in ctx["recent_focus_sessions"][:8]
        ]

        weekly = ctx["analytics"]["weekly"]
        daily = ctx["analytics"]["daily"]
        subjects = ctx["analytics"]["subject_analysis"]["buckets"]
        subj_summary = ", ".join(f"{b['name']}: {b['formatted']}" for b in subjects)

        return (
            f"Current Local Time: {ctx['current_datetime']}\n"
            f"Student Available Study Hours: {ctx['available_hours']} hrs\n"
            f"Today's Study So Far: {daily['total_study_formatted']} | Break: {daily['total_break_formatted']} | "
            f"Productivity: {daily['productivity_pct']}% ({daily['completed_tasks']}/{daily['total_tasks']} tasks)\n"
            f"Weekly Study Total: {weekly['total_study_formatted']} (Avg {weekly['average_daily_formatted']}/day, "
            f"Planned {weekly['planned_formatted']}, Completed Tasks {weekly['completed_tasks']}/{weekly['total_tasks']})\n"
            f"Subject Totals This Week: {subj_summary}\n\n"
            f"Pending Tasks ({len(ctx['pending_tasks'])} total, {len(ctx['overdue_tasks'])} overdue):\n"
            + ("\n".join(pending_lines) if pending_lines else "- None")
            + "\n\nUpcoming Deadlines:\n"
            + ("\n".join(deadline_lines) if deadline_lines else "- None")
            + "\n\nRecent Focus Sessions:\n"
            + ("\n".join(focus_lines) if focus_lines else "- None")
        )

    def _build_prompt(
        self,
        feature_type: str,
        user_query: str,
        ctx: dict[str, Any],
        target_task: dict[str, Any] | None = None,
    ) -> tuple[str, str]:
        system_instruction = (
            "You are Smart Student Buddy AI, a practical academic productivity coach. "
            "Always base advice strictly on the student's provided schedule, deadlines, available hours, "
            "and study records. Never invent fake tasks or fake statistics. Use clear headings and bullet points."
        )

        directives = {
            "next_task": (
                "Recommend the single best task or study action to start right now based on current time, "
                "pending tasks, upcoming deadlines, available hours, and recent study records. Explain why."
            ),
            "daily_timetable": (
                "Generate a realistic, non-overlapping daily study timetable for today starting after the current time "
                "using the student's available study hours, pending tasks, deadlines, and short breaks."
            ),
            "weekly_timetable": (
                "Generate a balanced Monday-to-Sunday weekly study timetable based on pending tasks, deadlines, "
                "weakest subject coverage, and the student's daily available hours."
            ),
            "unfinished_analysis": (
                "Analyze all unfinished and overdue tasks, identify bottlenecks or priority mismatches, "
                "and suggest a clear triage order."
            ),
            "reschedule": (
                "Identify overdue, congested, or suboptimal pending tasks and suggest concrete new dates "
                "and non-overlapping time slots."
            ),
            "divide_task": (
                "Divide the specified large task into 3 to 5 focused, chronological 25-50 minute subtasks "
                "with clear deliverables."
            ),
            "revision": (
                "Recommend targeted spaced-repetition revision sessions based on recent study history "
                "and upcoming exam/assignment deadlines."
            ),
            "exam_prep": (
                "Generate a structured exam preparation schedule prioritized by exam dates, subject coverage gaps, "
                "and available study hours."
            ),
            "weekly_productivity": (
                "Analyze the student's weekly productivity using actual vs planned hours, daily averages, "
                "task completion rate, and subject balance, then give 3 concrete improvements."
            ),
            "personalized_tips": (
                "Give personalized study recommendations tailored to the student's current workload, "
                "study patterns, and upcoming deadlines."
            ),
            "chat": f"Answer the student's request directly and actionably: {user_query}",
        }

        directive = directives.get(feature_type, directives["chat"])
        extra_task_block = ""
        if target_task:
            extra_task_block = (
                f"\nTarget Task to Divide:\n"
                f"- Title: {target_task['title']}\n"
                f"- Subject: {target_task['subject']}\n"
                f"- Scheduled: {target_task['task_date']} {target_task['start_time']}-{target_task['end_time']} ({target_task['duration_hours']}h)\n"
                f"- Description: {target_task['description'] or 'None'}\n"
            )

        prompt_text = (
            f"Task: {directive}\n"
            f"Student Message: {user_query}\n"
            f"{extra_task_block}\n"
            f"Student SQLite Context:\n{self._compact_context_text(ctx)}"
        )
        return system_instruction, prompt_text

    def _score_pending_task(self, task: dict[str, Any], ctx: dict[str, Any]) -> tuple[int, str]:
        """Rank pending tasks by deadline proximity, priority, and overdue status."""
        today = ctx["today_date"]
        score = 0
        reasons: list[str] = []

        if task["task_date"] < today:
            score += 50
            reasons.append("overdue from an earlier day")
        elif task["task_date"] == today:
            score += 30
            if task["start_time"] <= ctx["current_time_hhmm"] < task["end_time"]:
                score += 25
                reasons.append("scheduled right now")
            elif task["end_time"] <= ctx["current_time_hhmm"]:
                score += 35
                reasons.append("overdue from earlier today")
            else:
                reasons.append(f"scheduled today at {task['start_time']}")

        prio_bonus = {"High": 30, "Medium": 15, "Low": 5}.get(task["priority"], 10)
        score += prio_bonus
        reasons.append(f"{task['priority']} priority")

        if task.get("deadline"):
            try:
                dl_dt = datetime.strptime(task["deadline"], "%Y-%m-%d").date()
                today_dt = datetime.strptime(today, "%Y-%m-%d").date()
                days_left = (dl_dt - today_dt).days
                if days_left <= 1:
                    score += 40
                    reasons.append(f"deadline {task['deadline']} is imminent")
                elif days_left <= 3:
                    score += 25
                    reasons.append(f"deadline {task['deadline']} in {days_left} days")
            except ValueError:
                pass

        return score, ", ".join(reasons)

    def _local_fallback_response(
        self,
        feature_type: str,
        user_query: str,
        ctx: dict[str, Any],
        target_task: dict[str, Any] | None = None,
    ) -> str:
        """Deterministic SQLite-based recommendation when Gemini API is unavailable."""
        pending = ctx["pending_tasks"]
        deadlines = ctx["deadlines"]
        weekly = ctx["analytics"]["weekly"]
        daily = ctx["analytics"]["daily"]
        avail = ctx["available_hours"]

        ranked = sorted(
            pending,
            key=lambda t: self._score_pending_task(t, ctx)[0],
            reverse=True,
        )

        if feature_type in ("next_task", "chat") and ("study now" in user_query.lower() or feature_type == "next_task"):
            if ranked:
                top = ranked[0]
                _, why = self._score_pending_task(top, ctx)
                dl_line = f"- Upcoming Deadline: {deadlines[0]['kind']} '{deadlines[0]['title']}' ({deadlines[0]['due_date']})\n" if deadlines else ""
                return (
                    f"### Recommended Next Task (Offline SQLite Analysis)\n"
                    f"- **Study Now:** {top['title']} ({top['subject']})\n"
                    f"- **Why:** {why}.\n"
                    f"- **Time Fit:** {top['duration_hours']} hrs fits within your {avail} hrs available today (Current time: {ctx['current_time_hhmm']}).\n"
                    f"- **Your Recent Study:** {daily['total_study_formatted']} logged today; {weekly['total_study_formatted']} this week.\n"
                    f"{dl_line}"
                    f"- **Action:** Open **Focus Room** and start a 25m or 50m session for **{top['subject']}**."
                )
            if deadlines:
                dl = deadlines[0]
                return (
                    f"### Recommended Next Focus (Offline SQLite Analysis)\n"
                    f"- **Focus On:** Prepare for **{dl['kind']}: {dl['title']}** ({dl['subject']}), due **{dl['due_date']} {dl['due_time']}**.\n"
                    f"- **Why:** You have no pending tasks in My Tasks, and this is your earliest upcoming deadline."
                )
            return (
                f"### What to Study Now (Offline SQLite Analysis)\n"
                f"- Current time: {ctx['current_datetime']}, Available hours: {avail} hrs.\n"
                f"- You currently have **0 pending tasks** and **0 upcoming deadlines**.\n"
                f"- Add a task in **My Tasks** or start a 25-minute **Focus Room** review session on a core subject."
            )

        if feature_type == "daily_timetable":
            now_dt = datetime.strptime(ctx["current_time_hhmm"], "%H:%M")
            start_min = ((now_dt.hour * 60 + now_dt.minute + 14) // 15) * 15
            if start_min < 8 * 60:
                start_min = 8 * 60
            total_mins = int(avail * 60)
            lines = [f"### Suggested Daily Timetable ({ctx['today_date']}, {avail} hrs available)"]
            items = ranked[:4]
            if not items:
                items = [{"title": f"{b['name']} Practice", "subject": b["name"], "priority": "Medium"} for b in ctx["analytics"]["subject_analysis"]["buckets"][:2]]
            cursor = start_min
            used = 0
            for item in items:
                if used >= total_mins:
                    break
                block = min(50, total_mins - used)
                if block < 20:
                    break
                s_h, s_m = divmod(cursor, 60)
                e_h, e_m = divmod(cursor + block, 60)
                if e_h >= 23:
                    break
                lines.append(f"- **{s_h:02d}:{s_m:02d}–{e_h:02d}:{e_m:02d}** — {item['title']} ({item['subject']}, {item['priority']})")
                cursor += block + 10
                used += block
                if used < total_mins and e_h < 23:
                    b_s_h, b_s_m = divmod(cursor - 10, 60)
                    b_e_h, b_e_m = divmod(cursor, 60)
                    lines.append(f"- **{b_s_h:02d}:{b_s_m:02d}–{b_e_h:02d}:{b_e_m:02d}** — Short Break (water & stretch)")
            return "\n".join(lines)

        if feature_type == "weekly_timetable":
            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            subjects = sorted({t["subject"] for t in pending}) or [d["subject"] for d in deadlines] or ["Core Subject", "Revision"]
            lines = [f"### Suggested Weekly Study Plan ({avail} hrs/day target)"]
            for idx, day_name in enumerate(days):
                subj = subjects[idx % len(subjects)]
                lines.append(f"- **{day_name}:** {avail} hrs focused on **{subj}** + 15m review")
            return "\n".join(lines)

        if feature_type == "unfinished_analysis":
            if not pending:
                return "### Unfinished Task Analysis\n- Great news: you have **0 unfinished tasks** in SQLite right now."
            overdue = ctx["overdue_tasks"]
            high_cnt = sum(1 for t in pending if t["priority"] == "High")
            lines = [
                "### Unfinished Task Analysis",
                f"- **Total Pending:** {len(pending)} task(s) ({len(overdue)} overdue, {high_cnt} High priority).",
            ]
            for t in ranked[:5]:
                _, why = self._score_pending_task(t, ctx)
                lines.append(f"- **{t['title']}** ({t['subject']}) — {why}")
            return "\n".join(lines)

        if feature_type == "reschedule":
            targets = ctx["overdue_tasks"] or ranked[:3]
            if not targets:
                return "### Rescheduling Suggestions\n- No overdue or pending tasks currently need rescheduling."
            tomorrow = (datetime.strptime(ctx["today_date"], "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
            lines = ["### Rescheduling Suggestions (Offline SQLite Analysis)"]
            hour = 9
            for t in targets[:4]:
                lines.append(f"- Move **{t['title']}** ({t['subject']}) from {t['task_date']} {t['start_time']} to **{tomorrow} {hour:02d}:00–{hour+1:02d}:00**.")
                hour += 2
            return "\n".join(lines)

        if feature_type == "divide_task":
            if target_task:
                total_mins = max(60, int(round(target_task["duration_hours"] * 60)))
                step_mins = max(25, min(45, total_mins // 3))
                return (
                    f"### Task Breakdown: {target_task['title']} ({target_task['subject']})\n"
                    f"- **Part 1 ({step_mins}m):** Review core concepts and outline requirements.\n"
                    f"- **Part 2 ({step_mins}m):** Complete primary problem set / main draft.\n"
                    f"- **Part 3 ({step_mins}m):** Verify edge cases, summarize notes, and self-test."
                )
            return (
                "### How to Divide a Large Task\n"
                "- Select a task from the dropdown above (or add one in My Tasks) to break it into 3 focused 25–45 minute blocks."
            )

        if feature_type == "revision":
            buckets = ctx["analytics"]["subject_analysis"]["buckets"]
            lowest = min(buckets, key=lambda b: b["seconds"])
            recent = ctx["recent_focus_sessions"]
            recent_subj = recent[0]["subject"] if recent else "your primary course"
            return (
                "### Recommended Revision Sessions\n"
                f"- **Spaced Recall (25m):** Review **{recent_subj}** from your recent Focus Room session.\n"
                f"- **Coverage Boost (30m):** **{lowest['name']}** currently has {lowest['formatted']} this week — schedule a practice block.\n"
                + (
                    f"- **Deadline Prep:** Revise **{deadlines[0]['subject']}** ahead of **{deadlines[0]['title']}** ({deadlines[0]['due_date']})."
                    if deadlines
                    else "- Add upcoming exams in Notifications to align revision automatically."
                )
            )

        if feature_type == "exam_prep":
            exams = [d for d in deadlines if d["kind"] == "Exam"] or deadlines
            if not exams:
                return "### Exam Preparation Schedule\n- No upcoming Exams found in SQLite. Add your exam dates in **Notifications -> Exam & Assignment Deadlines** to generate a targeted schedule."
            lines = ["### Exam Preparation Schedule"]
            for ex in exams[:5]:
                lines.append(f"- **{ex['title']} ({ex['subject']}) — Due {ex['due_date']} {ex['due_time']}:** Allocate {min(avail, 2.0)}h/day split into 50m concept review + 30m past-paper practice.")
            return "\n".join(lines)

        if feature_type == "weekly_productivity":
            return (
                "### Weekly Productivity Analysis\n"
                f"- **Actual Study:** {weekly['total_study_formatted']} (Avg **{weekly['average_daily_formatted']}/day**)\n"
                f"- **Planned Task Hours:** {weekly['planned_formatted']} (**{weekly['planned_vs_actual_pct']}%** alignment)\n"
                f"- **Task Completion:** {weekly['completed_tasks']} of {weekly['total_tasks']} completed\n"
                f"- **Best Day:** {weekly['best_day_label']}\n"
                f"- **Tip:** Protect your highest-focus window each day and keep blocks under 50 minutes with 10-minute breaks."
            )

        # Default personalized tips / general chat fallback
        return (
            "### Personalized Study Suggestions (Offline SQLite Analysis)\n"
            f"- **Today's Progress:** {daily['total_study_formatted']} active study, {daily['completed_tasks']} completed / {daily['pending_tasks']} pending tasks.\n"
            f"- **Top Priority:** "
            + (f"Start **{ranked[0]['title']}** ({ranked[0]['subject']})." if ranked else "Schedule a focused 25m session in Focus Room.")
            + "\n- **Weekly Consistency:** Aim for steady daily blocks rather than cramming; your weekly average is "
            + f"{weekly['average_daily_formatted']}/day."
        )

    def generate_advice(
        self,
        feature_type: str,
        user_query: str,
        ctx: dict[str, Any],
        target_task_id: int | None = None,
    ) -> dict[str, Any]:
        """Call Gemini API through backend; fall back gracefully on missing key or network/API error."""
        clean_feature = feature_type if feature_type in FEATURE_LABELS else "chat"
        clean_query = (user_query or "").strip() or FEATURE_LABELS[clean_feature]

        target_task = None
        if target_task_id is not None:
            target_task = tasks_repo.get_task_by_id(target_task_id)

        if not self.is_configured:
            fallback_text = self._local_fallback_response(clean_feature, clean_query, ctx, target_task)
            return {
                "response": fallback_text,
                "source": "local_fallback",
                "used_gemini": False,
                "warning": "GEMINI_API_KEY environment variable is not set. Showing local SQLite analysis instead.",
            }

        system_instruction, prompt_text = self._build_prompt(
            clean_feature, clean_query, ctx, target_task
        )

        try:
            reply = self._call_gemini_api(system_instruction, prompt_text)
            return {
                "response": reply,
                "source": "gemini",
                "used_gemini": True,
                "warning": "",
            }
        except urllib.error.HTTPError as exc:
            err_detail = f"Gemini API returned HTTP {exc.code}."
            if exc.code in (401, 403):
                err_detail = f"Gemini API authentication failed (HTTP {exc.code}). Check GEMINI_API_KEY."
            elif exc.code == 429:
                err_detail = "Gemini API rate limit or quota exceeded (HTTP 429). Please retry shortly."
            fallback_text = self._local_fallback_response(clean_feature, clean_query, ctx, target_task)
            return {
                "response": fallback_text,
                "source": "local_fallback",
                "used_gemini": False,
                "warning": f"{err_detail} Showing offline SQLite analysis.",
            }
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            fallback_text = self._local_fallback_response(clean_feature, clean_query, ctx, target_task)
            return {
                "response": fallback_text,
                "source": "local_fallback",
                "used_gemini": False,
                "warning": f"Gemini API unreachable or unavailable ({exc}). Showing offline SQLite analysis.",
            }
