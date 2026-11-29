"""Focus Room and Break Manager blueprint: pages and timestamp-persisted REST APIs."""

from datetime import datetime
import time
from flask import Blueprint, jsonify, render_template, request

from database import db as database
from database import focus_repo
from database.tasks_repo import TaskValidationError


focus_bp = Blueprint("focus", __name__)


def _build_focus_state_payload() -> dict:
    now_epoch = time.time()
    active_focus, auto_completed_focus = focus_repo.get_active_focus_session(now_epoch)
    active_break, auto_completed_break = focus_repo.get_active_break_session(now_epoch)
    return {
        "server_epoch": now_epoch,
        "active_focus": active_focus,
        "auto_completed_focus": auto_completed_focus,
        "active_break": active_break,
        "auto_completed_break": auto_completed_break,
        "today_summary": focus_repo.get_focus_today_summary(now_epoch),
        "focus_history": focus_repo.list_focus_history(limit=20),
        "break_history": focus_repo.list_break_history(limit=15),
    }


@focus_bp.route("/focus")
def focus_page():
    """Render the Focus Room page with restored SQLite timer state."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    state_payload = _build_focus_state_payload()
    return render_template(
        "focus.html",
        page_title="Focus Room",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        focus_state=state_payload,
        db_ok=db_ok,
        db_message=db_message,
    )


@focus_bp.route("/breaks")
def breaks_page():
    """Render the Break Manager page with restored break countdown & wellness reminders."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    state_payload = _build_focus_state_payload()
    return render_template(
        "breaks.html",
        page_title="Break Manager",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        focus_state=state_payload,
        db_ok=db_ok,
        db_message=db_message,
    )


@focus_bp.route("/api/focus/state", methods=["GET"])
def api_focus_state():
    """Return current active focus/break timers, server timestamp, and session history."""
    return jsonify(_build_focus_state_payload())


@focus_bp.route("/api/focus/start", methods=["POST"])
def api_focus_start():
    """Start a focus study session and save start timestamp in SQLite."""
    payload = request.get_json(silent=True) or {}
    duration_minutes = payload.get("duration_minutes", 25)
    subject = payload.get("subject", "General Study")
    mode_label = payload.get("mode_label", "")

    try:
        session = focus_repo.start_focus_session(
            duration_minutes=duration_minutes,
            subject=subject,
            mode_label=mode_label,
        )
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"session": session, "state": _build_focus_state_payload()}), 201


@focus_bp.route("/api/focus/<int:session_id>/pause", methods=["POST", "PATCH"])
def api_focus_pause(session_id: int):
    """Pause a running focus session and log pause timestamp."""
    try:
        session = focus_repo.pause_focus_session(session_id)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    if session is None:
        return jsonify({"error": "Focus session not found."}), 404

    return jsonify({"session": session, "state": _build_focus_state_payload()})


@focus_bp.route("/api/focus/<int:session_id>/resume", methods=["POST", "PATCH"])
def api_focus_resume(session_id: int):
    """Resume a paused focus session and record pause duration."""
    try:
        session = focus_repo.resume_focus_session(session_id)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    if session is None:
        return jsonify({"error": "Focus session not found."}), 404

    return jsonify({"session": session, "state": _build_focus_state_payload()})


@focus_bp.route("/api/focus/<int:session_id>/finish", methods=["POST", "PATCH"])
def api_focus_finish(session_id: int):
    """Complete, stop early, or reset a focus session and record end timestamp."""
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "complete")).strip().lower()
    if action not in ("complete", "stop", "reset"):
        return jsonify({"error": "Invalid action. Use complete, stop, or reset."}), 400

    result = focus_repo.finish_focus_session(session_id, action=action)
    if result is None:
        return jsonify({"error": "Focus session not found."}), 404

    return jsonify(
        {
            "session": result["session"],
            "suggested_break": result["suggested_break"],
            "state": _build_focus_state_payload(),
        }
    )


# ==========================================================================
# Break Manager API Endpoints
# ==========================================================================


@focus_bp.route("/api/breaks/start", methods=["POST"])
def api_break_start():
    """Start a 5, 10, or 15 minute break countdown persisted in SQLite."""
    payload = request.get_json(silent=True) or {}
    duration_minutes = payload.get("duration_minutes", 5)
    break_type = payload.get("break_type", "")

    try:
        brk = focus_repo.start_break_session(
            duration_minutes=duration_minutes,
            break_type=break_type,
        )
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"break_session": brk, "state": _build_focus_state_payload()}), 201


@focus_bp.route("/api/breaks/<int:break_id>/pause", methods=["POST", "PATCH"])
def api_break_pause(break_id: int):
    try:
        brk = focus_repo.pause_break_session(break_id)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    if brk is None:
        return jsonify({"error": "Break session not found."}), 404
    return jsonify({"break_session": brk, "state": _build_focus_state_payload()})


@focus_bp.route("/api/breaks/<int:break_id>/resume", methods=["POST", "PATCH"])
def api_break_resume(break_id: int):
    try:
        brk = focus_repo.resume_break_session(break_id)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    if brk is None:
        return jsonify({"error": "Break session not found."}), 404
    return jsonify({"break_session": brk, "state": _build_focus_state_payload()})


@focus_bp.route("/api/breaks/<int:break_id>/finish", methods=["POST", "PATCH"])
def api_break_finish(break_id: int):
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "complete")).strip().lower()
    if action not in ("complete", "reset"):
        return jsonify({"error": "Invalid action. Use complete or reset."}), 400

    brk = focus_repo.finish_break_session(break_id, action=action)
    if brk is None:
        return jsonify({"error": "Break session not found."}), 404
    return jsonify({"break_session": brk, "state": _build_focus_state_payload()})


@focus_bp.route("/api/breaks/<int:break_id>/wellness", methods=["PATCH", "POST"])
def api_break_wellness(break_id: int):
    """Update water hydration & stretching reminder completion flags."""
    payload = request.get_json(silent=True) or {}
    hydration_done = payload.get("hydration_done") if "hydration_done" in payload else None
    stretch_done = payload.get("stretch_done") if "stretch_done" in payload else None

    brk = focus_repo.update_break_wellness(
        break_id,
        hydration_done=hydration_done,
        stretch_done=stretch_done,
    )
    if brk is None:
        return jsonify({"error": "Break session not found."}), 404
    return jsonify({"break_session": brk, "state": _build_focus_state_payload()})
