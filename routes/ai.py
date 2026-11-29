"""AI Study Assistant blueprint: backend-only Gemini integration & history."""

from datetime import datetime
from flask import Blueprint, current_app, jsonify, render_template, request

from ai_engine import (
    FEATURE_LABELS,
    GeminiStudyAssistant,
    build_student_context,
    clear_ai_history,
    list_ai_history,
    save_ai_message,
)
from database import db as database


ai_bp = Blueprint("ai", __name__)


def _assistant() -> GeminiStudyAssistant:
    return GeminiStudyAssistant(
        api_key=current_app.config.get("GEMINI_API_KEY", ""),
        model_name=current_app.config.get("GEMINI_MODEL", "gemini-2.5-flash"),
    )


@ai_bp.route("/ai")
def ai_page():
    """Render the AI Study Assistant page (never exposing API keys to client)."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    ctx = build_student_context(available_hours=3.0, now_dt=now)
    assistant = _assistant()
    history = list_ai_history(limit=20)
    return render_template(
        "ai_assistant.html",
        page_title="AI Assistant",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        ai_status=assistant.get_status(),
        context_summary={
            "pending_count": len(ctx["pending_tasks"]),
            "overdue_count": len(ctx["overdue_tasks"]),
            "deadlines_count": len(ctx["deadlines"]) + len(ctx["task_deadlines"]),
            "today_study": ctx["analytics"]["daily"]["total_study_formatted"],
        },
        pending_tasks=ctx["pending_tasks"],
        feature_labels=FEATURE_LABELS,
        history=history,
        db_ok=db_ok,
        db_message=db_message,
    )


@ai_bp.route("/api/ai/ask", methods=["POST"])
def api_ai_ask():
    """Run an AI Study Assistant prompt or quick action via backend Gemini client."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    feature_type = str(payload.get("feature_type", "chat")).strip()
    user_prompt = str(payload.get("prompt", "")).strip()

    try:
        available_hours = float(payload.get("available_hours", 3.0))
    except (TypeError, ValueError):
        return jsonify({"error": "Available hours must be a valid number."}), 400

    raw_task_id = payload.get("target_task_id")
    target_task_id = None
    if raw_task_id not in (None, "", "null"):
        try:
            target_task_id = int(raw_task_id)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid target_task_id."}), 400

    if feature_type == "chat" and not user_prompt:
        return jsonify({"error": "Please enter a question for the AI Study Assistant."}), 400

    ctx = build_student_context(available_hours=available_hours)
    assistant = _assistant()
    result = assistant.generate_advice(
        feature_type=feature_type,
        user_query=user_prompt,
        ctx=ctx,
        target_task_id=target_task_id,
    )

    saved = save_ai_message(
        feature_type=feature_type if feature_type in FEATURE_LABELS else "chat",
        user_prompt=user_prompt or FEATURE_LABELS.get(feature_type, "Study Advice"),
        ai_response=result["response"],
        source=result["source"],
        warning=result["warning"],
    )

    return jsonify(
        {
            "message": saved,
            "used_gemini": result["used_gemini"],
            "ai_status": assistant.get_status(),
            "history": list_ai_history(limit=20),
        }
    )


@ai_bp.route("/api/ai/history", methods=["GET"])
def api_ai_history():
    return jsonify({"history": list_ai_history(limit=20)})


@ai_bp.route("/api/ai/history", methods=["DELETE"])
def api_clear_ai_history():
    clear_ai_history()
    return jsonify({"cleared": True, "history": []})
