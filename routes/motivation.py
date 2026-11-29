"""Student Motivation & Productivity blueprint: points, streaks, goals, badges & leaderboard."""

from datetime import datetime
from flask import Blueprint, jsonify, render_template, request

from database import db as database
from database import motivation_repo
from database.tasks_repo import TaskValidationError


motivation_bp = Blueprint("motivation", __name__)


@motivation_bp.route("/motivation")
def motivation_page():
    """Render the Student Motivation & Productivity page."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    summary = motivation_repo.get_motivation_summary()
    return render_template(
        "motivation.html",
        page_title="Achievements & Goals",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        motivation=summary,
        db_ok=db_ok,
        db_message=db_message,
    )


@motivation_bp.route("/api/motivation", methods=["GET"])
def api_get_motivation():
    return jsonify(motivation_repo.get_motivation_summary())


@motivation_bp.route("/api/motivation/goals", methods=["PUT", "POST"])
def api_update_goals():
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400
    try:
        motivation_repo.update_productivity_goals(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify(motivation_repo.get_motivation_summary())


@motivation_bp.route("/api/motivation/friends", methods=["POST"])
def api_add_friend():
    payload = request.get_json(silent=True) or {}
    try:
        friend = motivation_repo.add_friend(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"friend": friend, "motivation": motivation_repo.get_motivation_summary()}), 201


@motivation_bp.route("/api/motivation/friends/<int:friend_id>", methods=["DELETE"])
def api_delete_friend(friend_id: int):
    if not motivation_repo.delete_friend(friend_id):
        return jsonify({"error": "Friend not found."}), 404
    return jsonify({"deleted": True, "motivation": motivation_repo.get_motivation_summary()})
