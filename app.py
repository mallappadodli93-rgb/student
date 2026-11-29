"""Main Flask application entry point for Smart Student Buddy."""

from datetime import datetime
import os
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from ai_engine import GeminiStudyAssistant
from config import CONFIG_MAP
from database import db as database
from database import motivation_repo, tasks_repo
from routes import (
    academics_bp,
    ai_bp,
    analytics_bp,
    focus_bp,
    motivation_bp,
    notifications_bp,
    tasks_bp,
    timetable_bp,
)


def get_dashboard_context() -> dict:
    """Build live dashboard metrics connected to SQLite feature tables."""
    metrics = tasks_repo.get_dashboard_task_metrics()
    metrics["motivation"] = motivation_repo.get_motivation_summary()
    return metrics


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    env_name = config_name or os.environ.get("FLASK_ENV", "default")
    config_cls = CONFIG_MAP.get(env_name, CONFIG_MAP["default"])
    app.config.from_object(config_cls)

    database.init_app(app)
    with app.app_context():
        database.init_db()

    register_routes(app)
    register_error_handlers(app)
    return app


def register_routes(app: Flask) -> None:
    """Register core routes and feature blueprints."""
    app.register_blueprint(tasks_bp)
    app.register_blueprint(timetable_bp)
    app.register_blueprint(focus_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(academics_bp)
    app.register_blueprint(motivation_bp)

    @app.route("/")
    def index():
        db_ok, db_message = database.check_db_health()
        ai_status = GeminiStudyAssistant(
            api_key=app.config.get("GEMINI_API_KEY", "")
        ).get_status()
        now = datetime.now()
        return render_template(
            "index.html",
            page_title="Dashboard",
            current_date=now.strftime("%a, %b %d, %Y"),
            current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
            dashboard=get_dashboard_context(),
            db_ok=db_ok,
            db_message=db_message,
            ai_status=ai_status,
        )

    @app.route("/settings")
    def settings_page():
        db_ok, db_message = database.check_db_health()
        ai_status = GeminiStudyAssistant(
            api_key=app.config.get("GEMINI_API_KEY", ""),
            model_name=app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
        ).get_status()
        now = datetime.now()
        return render_template(
            "settings.html",
            page_title="Settings",
            current_date=now.strftime("%a, %b %d, %Y"),
            current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
            db_ok=db_ok,
            db_message=db_message,
            ai_status=ai_status,
        )

    @app.route("/health")
    def health_check():
        db_ok, db_message = database.check_db_health()
        status_code = 200 if db_ok else 503
        return (
            jsonify(
                {
                    "app": app.config["APP_NAME"],
                    "status": "ok" if db_ok else "degraded",
                    "database": {"healthy": db_ok, "detail": db_message},
                }
            ),
            status_code,
        )


def register_error_handlers(app: Flask) -> None:
    """Register reusable HTML/JSON error handlers."""

    @app.errorhandler(404)
    def not_found_error(error: HTTPException):
        if request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json":
            return jsonify({"error": "Not Found", "message": error.description}), 404
        return render_template("errors/404.html", page_title="Page Not Found"), 404

    @app.errorhandler(500)
    def internal_error(error: Exception):
        app.logger.exception("Unhandled server error: %s", error)
        if request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json":
            return (
                jsonify(
                    {
                        "error": "Internal Server Error",
                        "message": "An unexpected error occurred.",
                    }
                ),
                500,
            )
        return render_template("errors/500.html", page_title="Server Error"), 500


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=app.config.get("DEBUG", True))
