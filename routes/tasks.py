"""Task Management blueprint: UI route and RESTful CRUD API endpoints."""

from datetime import date, datetime
from flask import Blueprint, jsonify, render_template, request

from database import db as database
from database import tasks_repo
from database.tasks_repo import TaskValidationError


tasks_bp = Blueprint("tasks", __name__)


@tasks_bp.route("/tasks")
def tasks_page():
    """Render the dedicated My Tasks management page."""
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    initial_tasks = tasks_repo.list_tasks()
    summary = tasks_repo.get_task_summary()
    return render_template(
        "tasks.html",
        page_title="My Tasks",
        current_date=now.strftime("%a, %b %d, %Y"),
        current_datetime=now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        today_iso=date.today().isoformat(),
        tasks=initial_tasks,
        summary=summary,
        db_ok=db_ok,
        db_message=db_message,
    )


@tasks_bp.route("/api/tasks", methods=["GET"])
def api_list_tasks():
    """List tasks in chronological order with optional search & filter params."""
    search = request.args.get("q", "")
    status = request.args.get("status", "all")
    priority = request.args.get("priority", "all")
    task_date = request.args.get("date", "")

    tasks = tasks_repo.list_tasks(
        search=search,
        status=status,
        priority=priority,
        task_date=task_date,
    )
    return jsonify(
        {
            "tasks": tasks,
            "count": len(tasks),
            "summary": tasks_repo.get_task_summary(),
        }
    )


@tasks_bp.route("/api/tasks", methods=["POST"])
def api_create_task():
    """Create a new task in SQLite after validating time range & overlaps."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    try:
        task = tasks_repo.create_task(payload)
    except TaskValidationError as exc:
        body = {"error": exc.message}
        if exc.conflict:
            body["conflict"] = exc.conflict
        return jsonify(body), exc.status_code

    return jsonify({"task": task, "summary": tasks_repo.get_task_summary()}), 201


@tasks_bp.route("/api/tasks/<int:task_id>", methods=["GET"])
def api_get_task(task_id: int):
    """Fetch a single task by ID."""
    task = tasks_repo.get_task_by_id(task_id)
    if task is None:
        return jsonify({"error": "Task not found."}), 404
    return jsonify({"task": task})


@tasks_bp.route("/api/tasks/<int:task_id>", methods=["PUT", "PATCH"])
def api_update_task(task_id: int):
    """Update an existing task in SQLite."""
    payload = request.get_json(silent=True)
    if payload is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    try:
        updated = tasks_repo.update_task(task_id, payload)
    except TaskValidationError as exc:
        body = {"error": exc.message}
        if exc.conflict:
            body["conflict"] = exc.conflict
        return jsonify(body), exc.status_code

    if updated is None:
        return jsonify({"error": "Task not found."}), 404

    return jsonify({"task": updated, "summary": tasks_repo.get_task_summary()})


@tasks_bp.route("/api/tasks/<int:task_id>/toggle", methods=["PATCH", "POST"])
def api_toggle_task(task_id: int):
    """Toggle or set a task's completion status."""
    payload = request.get_json(silent=True) or {}
    explicit_state = payload.get("is_completed") if "is_completed" in payload else None

    updated = tasks_repo.toggle_task_completion(task_id, explicit_state=explicit_state)
    if updated is None:
        return jsonify({"error": "Task not found."}), 404

    return jsonify({"task": updated, "summary": tasks_repo.get_task_summary()})


@tasks_bp.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def api_delete_task(task_id: int):
    """Delete a task from SQLite."""
    deleted = tasks_repo.delete_task(task_id)
    if not deleted:
        return jsonify({"error": "Task not found."}), 404

    return jsonify(
        {
            "deleted": True,
            "id": task_id,
            "summary": tasks_repo.get_task_summary(),
        }
    )
