"""Notifications & Reminder System blueprint: settings, polling, deadlines, and PWA SW."""

from datetime import date, datetime
from flask import Blueprint, Response, current_app, jsonify, render_template, request

from database import db as database
from database import notifications_repo
from database.tasks_repo import TaskValidationError


notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/notifications")
def notifications_page():
    """Render the Notifications & Reminder Center page."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    poll_state = notifications_repo.evaluate_and_poll_notifications()
    deadlines = notifications_repo.list_deadlines()
    return render_template(
        "notifications.html",
        page_title="Notifications",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        today_iso=date.today().isoformat(),
        notif_state=poll_state,
        deadlines=deadlines,
        db_ok=db_ok,
        db_message=db_message,
    )


@notifications_bp.route("/sw.js")
def service_worker():
    """Serve the PWA Service Worker at root scope."""
    sw_path = current_app.root_path + "/static/sw.js"
    with open(sw_path, "r", encoding="utf-8") as sw_file:
        content = sw_file.read()
    resp = Response(content, mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@notifications_bp.route("/manifest.webmanifest")
def pwa_manifest():
    """Serve a valid PWA web app manifest."""
    return jsonify(
        {
            "name": "Smart Student Buddy",
            "short_name": "StudentBuddy",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#0b1120",
            "theme_color": "#4f46e5",
            "icons": [
                {
                    "src": "/static/images/logo.svg",
                    "sizes": "any",
                    "type": "image/svg+xml",
                }
            ],
        }
    )


@notifications_bp.route("/api/notifications/settings", methods=["GET"])
def api_get_settings():
    return jsonify({"settings": notifications_repo.get_notification_settings()})


@notifications_bp.route("/api/notifications/settings", methods=["PUT", "POST"])
def api_update_settings():
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400
    try:
        updated = notifications_repo.update_notification_settings(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"settings": updated})


@notifications_bp.route("/api/notifications/poll", methods=["GET", "POST"])
def api_poll_notifications():
    """Evaluate due tasks, missed tasks, break completions, and deadlines."""
    return jsonify(notifications_repo.evaluate_and_poll_notifications())


@notifications_bp.route("/api/notifications/<int:event_id>/action", methods=["POST", "PATCH"])
def api_notification_action(event_id: int):
    """Apply Snooze (5m), Mark Completed, Start Task, or Dismiss to an alert."""
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip().lower()
    try:
        result = notifications_repo.handle_notification_action(event_id, action)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    if result is None:
        return jsonify({"error": "Notification event not found."}), 404

    return jsonify(
        {
            "result": result,
            "state": notifications_repo.evaluate_and_poll_notifications(),
        }
    )


@notifications_bp.route("/api/notifications/deadlines", methods=["GET"])
def api_list_deadlines():
    return jsonify({"deadlines": notifications_repo.list_deadlines()})


@notifications_bp.route("/api/notifications/deadlines", methods=["POST"])
def api_create_deadline():
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400
    try:
        item = notifications_repo.create_deadline(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"deadline": item}), 201


@notifications_bp.route("/api/notifications/deadlines/<int:deadline_id>/toggle", methods=["PATCH", "POST"])
def api_toggle_deadline(deadline_id: int):
    item = notifications_repo.toggle_deadline(deadline_id)
    if item is None:
        return jsonify({"error": "Deadline item not found."}), 404
    return jsonify({"deadline": item})


@notifications_bp.route("/api/notifications/deadlines/<int:deadline_id>", methods=["DELETE"])
def api_delete_deadline(deadline_id: int):
    deleted = notifications_repo.delete_deadline(deadline_id)
    if not deleted:
        return jsonify({"error": "Deadline item not found."}), 404
    return jsonify({"deleted": True, "id": deadline_id})
