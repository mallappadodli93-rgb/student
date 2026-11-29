"""Smart Timetable blueprint: Daily/Weekly/Calendar views, drag-drop reschedule, and Smart Scheduler."""

from datetime import datetime
from flask import Blueprint, jsonify, render_template, request

from database import db as database
from database import timetable_repo
from database.tasks_repo import TaskValidationError


timetable_bp = Blueprint("timetable", __name__)


@timetable_bp.route("/timetable")
def timetable_page():
    """Render the Smart Timetable page."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    ref_date = request.args.get("date", "")
    timetable_data = timetable_repo.get_timetable_payload(ref_date_str=ref_date)

    return render_template(
        "timetable.html",
        page_title="Smart Timetable",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        timetable=timetable_data,
        today_iso=timetable_data["today_iso"],
        db_ok=db_ok,
        db_message=db_message,
    )


@timetable_bp.route("/api/timetable/data", methods=["GET"])
def api_timetable_data():
    """Return full Daily, Weekly, Calendar, Upcoming, and Unfinished data."""
    ref_date = request.args.get("date", "")
    return jsonify(timetable_repo.get_timetable_payload(ref_date_str=ref_date))


@timetable_bp.route("/api/timetable/reschedule/<int:task_id>", methods=["PATCH", "PUT"])
def api_reschedule_task(task_id: int):
    """Reschedule a task (used by drag-and-drop and manual move controls)."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    new_date = str(payload.get("task_date", "")).strip()
    new_start = payload.get("start_time")
    new_end = payload.get("end_time")

    try:
        updated = timetable_repo.reschedule_task(
            task_id=task_id,
            new_date=new_date,
            new_start_time=new_start,
            new_end_time=new_end,
        )
    except TaskValidationError as exc:
        body = {"error": exc.message}
        if exc.conflict:
            body["conflict"] = exc.conflict
        return jsonify(body), exc.status_code

    if updated is None:
        return jsonify({"error": "Task not found."}), 404

    return jsonify({"task": updated})


@timetable_bp.route("/api/timetable/breaks/<int:break_id>", methods=["DELETE"])
def api_delete_break(break_id: int):
    """Delete a reserved break block from SQLite."""
    deleted = timetable_repo.delete_break(break_id)
    if not deleted:
        return jsonify({"error": "Break block not found."}), 404
    return jsonify({"deleted": True, "id": break_id})


@timetable_bp.route("/api/timetable/smart-schedule", methods=["POST"])
def api_smart_schedule():
    """Generate a non-overlapping study schedule with reserved breaks."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    try:
        result = timetable_repo.generate_smart_schedule(payload)
    except TaskValidationError as exc:
        body = {"error": exc.message}
        if exc.conflict:
            body["conflict"] = exc.conflict
        return jsonify(body), exc.status_code

    if result.get("requires_confirmation"):
        return jsonify(result), 409

    return jsonify(result), 201
