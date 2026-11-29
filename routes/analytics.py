"""Study Time Analytics blueprint: Daily, Weekly, Monthly, and Subject reports."""

from datetime import datetime
from flask import Blueprint, jsonify, render_template, request

from database import analytics_repo
from database import db as database


analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.route("/analytics")
def analytics_page():
    """Render the Study Time Analytics dashboard from live SQLite records."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    date_param = request.args.get("date", "")
    scope_param = request.args.get("subject_scope", "month")
    analytics_data = analytics_repo.get_analytics_payload(
        date_str=date_param,
        subject_scope=scope_param,
    )
    return render_template(
        "analytics.html",
        page_title="Study Analytics",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        analytics=analytics_data,
        db_ok=db_ok,
        db_message=db_message,
    )


@analytics_bp.route("/api/analytics", methods=["GET"])
def api_get_analytics():
    """Return computed Daily, Weekly, Monthly, and Subject analytics JSON."""
    date_param = request.args.get("date", "")
    scope_param = request.args.get("subject_scope", "month")
    payload = analytics_repo.get_analytics_payload(
        date_str=date_param,
        subject_scope=scope_param,
    )
    return jsonify(payload)
