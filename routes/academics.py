"""Academic management blueprint: Attendance, Exam Prep, Assignments, Notes, Revisions."""

from datetime import date, datetime
from flask import Blueprint, jsonify, render_template, request

from database import academics_repo
from database import db as database
from database.tasks_repo import TaskValidationError


academics_bp = Blueprint("academics", __name__)


def _common_page_context() -> dict:
    db_ok, db_message = database.check_db_health()
    now = datetime.now()
    return {
        "current_date": now.strftime("%a, %b %d, %Y"),
        "current_datetime": now.strftime("%a, %b %d, %Y • %I:%M:%S %p"),
        "today_iso": date.today().isoformat(),
        "db_ok": db_ok,
        "db_message": db_message,
    }


# ==========================================================================
# 1. Attendance Manager
# ==========================================================================


@academics_bp.route("/attendance")
def attendance_page():
    subjects = academics_repo.list_attendance_subjects()
    return render_template(
        "attendance.html",
        page_title="Attendance",
        subjects=subjects,
        **_common_page_context(),
    )


@academics_bp.route("/api/attendance/subjects", methods=["GET"])
def api_list_attendance():
    return jsonify({"subjects": academics_repo.list_attendance_subjects()})


@academics_bp.route("/api/attendance/subjects", methods=["POST"])
def api_create_attendance_subject():
    payload = request.get_json(silent=True) or {}
    try:
        subj = academics_repo.create_attendance_subject(
            subject_name=payload.get("subject_name", ""),
            min_percentage=payload.get("min_percentage", 75),
        )
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"subject": subj, "subjects": academics_repo.list_attendance_subjects()}), 201


@academics_bp.route("/api/attendance/subjects/<int:subject_id>/record", methods=["POST"])
def api_record_attendance(subject_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        subj = academics_repo.record_attendance(
            subject_id=subject_id,
            status=payload.get("status", ""),
            attendance_date=payload.get("attendance_date", ""),
            note=payload.get("note", ""),
        )
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    if subj is None:
        return jsonify({"error": "Subject not found."}), 404
    return jsonify({"subject": subj, "subjects": academics_repo.list_attendance_subjects()}), 201


@academics_bp.route("/api/attendance/subjects/<int:subject_id>", methods=["DELETE"])
def api_delete_attendance_subject(subject_id: int):
    if not academics_repo.delete_attendance_subject(subject_id):
        return jsonify({"error": "Subject not found."}), 404
    return jsonify({"deleted": True, "subjects": academics_repo.list_attendance_subjects()})


# ==========================================================================
# 2. Exam Preparation
# ==========================================================================


@academics_bp.route("/exams")
def exams_page():
    exams = academics_repo.list_exams()
    return render_template(
        "exams.html",
        page_title="Exam Preparation",
        exams=exams,
        **_common_page_context(),
    )


@academics_bp.route("/api/exams", methods=["GET"])
def api_list_exams():
    return jsonify({"exams": academics_repo.list_exams()})


@academics_bp.route("/api/exams", methods=["POST"])
def api_create_exam():
    payload = request.get_json(silent=True) or {}
    try:
        exam = academics_repo.create_exam(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"exam": exam, "exams": academics_repo.list_exams()}), 201


@academics_bp.route("/api/exams/<int:exam_id>", methods=["DELETE"])
def api_delete_exam(exam_id: int):
    if not academics_repo.delete_exam(exam_id):
        return jsonify({"error": "Exam not found."}), 404
    return jsonify({"deleted": True, "exams": academics_repo.list_exams()})


@academics_bp.route("/api/exams/<int:exam_id>/topics", methods=["POST"])
def api_add_exam_topic(exam_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        exam = academics_repo.add_exam_topic(exam_id, payload.get("topic_name", ""))
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    if exam is None:
        return jsonify({"error": "Exam not found."}), 404
    return jsonify({"exam": exam, "exams": academics_repo.list_exams()}), 201


@academics_bp.route("/api/exams/topics/<int:topic_id>/toggle", methods=["PATCH", "POST"])
def api_toggle_exam_topic(topic_id: int):
    exam = academics_repo.toggle_exam_topic(topic_id)
    if exam is None:
        return jsonify({"error": "Syllabus topic not found."}), 404
    return jsonify({"exam": exam, "exams": academics_repo.list_exams()})


@academics_bp.route("/api/exams/<int:exam_id>/revision-timetable", methods=["POST"])
def api_generate_exam_revision_timetable(exam_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        result = academics_repo.generate_exam_revision_timetable(
            exam_id=exam_id,
            start_hour=payload.get("start_hour", "17:00"),
            duration_minutes=int(payload.get("duration_minutes", 60)),
        )
    except (TaskValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, TaskValidationError) else "Invalid revision duration."
        code = exc.status_code if isinstance(exc, TaskValidationError) else 400
        return jsonify({"error": msg}), code

    if result is None:
        return jsonify({"error": "Exam not found."}), 404
    return jsonify(result), 201


# ==========================================================================
# 3. Assignment Manager
# ==========================================================================


@academics_bp.route("/assignments")
def assignments_page():
    assignments = academics_repo.list_assignments()
    return render_template(
        "assignments.html",
        page_title="Assignments",
        assignments=assignments,
        **_common_page_context(),
    )


@academics_bp.route("/api/assignments", methods=["GET"])
def api_list_assignments():
    status = request.args.get("status", "all")
    return jsonify({"assignments": academics_repo.list_assignments(status=status)})


@academics_bp.route("/api/assignments", methods=["POST"])
def api_create_assignment():
    payload = request.get_json(silent=True) or {}
    try:
        item = academics_repo.create_assignment(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"assignment": item, "assignments": academics_repo.list_assignments()}), 201


@academics_bp.route("/api/assignments/<int:assignment_id>/toggle", methods=["PATCH", "POST"])
def api_toggle_assignment(assignment_id: int):
    item = academics_repo.toggle_assignment(assignment_id)
    if item is None:
        return jsonify({"error": "Assignment not found."}), 404
    return jsonify({"assignment": item, "assignments": academics_repo.list_assignments()})


@academics_bp.route("/api/assignments/<int:assignment_id>", methods=["DELETE"])
def api_delete_assignment(assignment_id: int):
    if not academics_repo.delete_assignment(assignment_id):
        return jsonify({"error": "Assignment not found."}), 404
    return jsonify({"deleted": True, "assignments": academics_repo.list_assignments()})


# ==========================================================================
# 4. Notes Manager
# ==========================================================================


@academics_bp.route("/notes")
def notes_page():
    notes_data = academics_repo.list_notes()
    return render_template(
        "notes.html",
        page_title="Notes",
        notes_data=notes_data,
        **_common_page_context(),
    )


@academics_bp.route("/api/notes", methods=["GET"])
def api_list_notes():
    q = request.args.get("q", "")
    subject = request.args.get("subject", "all")
    return jsonify(academics_repo.list_notes(search=q, subject=subject))


@academics_bp.route("/api/notes", methods=["POST"])
def api_create_note():
    payload = request.get_json(silent=True) or {}
    try:
        note = academics_repo.create_note(payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"note": note, **academics_repo.list_notes()}), 201


@academics_bp.route("/api/notes/<int:note_id>", methods=["PUT", "PATCH"])
def api_update_note(note_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        note = academics_repo.update_note(note_id, payload)
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    if note is None:
        return jsonify({"error": "Note not found."}), 404
    return jsonify({"note": note, **academics_repo.list_notes()})


@academics_bp.route("/api/notes/<int:note_id>", methods=["DELETE"])
def api_delete_note(note_id: int):
    if not academics_repo.delete_note(note_id):
        return jsonify({"error": "Note not found."}), 404
    return jsonify({"deleted": True, **academics_repo.list_notes()})


# ==========================================================================
# 5. Revision Manager (1-day, 3-day, 7-day Spaced Repetition)
# ==========================================================================


@academics_bp.route("/revisions")
def revisions_page():
    revisions = academics_repo.list_revisions()
    return render_template(
        "revisions.html",
        page_title="Revision Manager",
        revisions=revisions,
        **_common_page_context(),
    )


@academics_bp.route("/api/revisions", methods=["GET"])
def api_list_revisions():
    status = request.args.get("status", "all")
    return jsonify({"revisions": academics_repo.list_revisions(status=status)})


@academics_bp.route("/api/revisions", methods=["POST"])
def api_create_revisions():
    payload = request.get_json(silent=True) or {}
    try:
        created = academics_repo.schedule_spaced_revisions(
            topic=payload.get("topic", ""),
            subject=payload.get("subject", ""),
            studied_date=payload.get("studied_date", ""),
        )
    except TaskValidationError as exc:
        return jsonify({"error": exc.message}), exc.status_code
    return jsonify({"created": created, "revisions": academics_repo.list_revisions()}), 201


@academics_bp.route("/api/revisions/<int:schedule_id>/toggle", methods=["PATCH", "POST"])
def api_toggle_revision(schedule_id: int):
    item = academics_repo.toggle_revision(schedule_id)
    if item is None:
        return jsonify({"error": "Revision item not found."}), 404
    return jsonify({"revision": item, "revisions": academics_repo.list_revisions()})


@academics_bp.route("/api/revisions/topics/<int:topic_id>", methods=["DELETE"])
def api_delete_revision_topic(topic_id: int):
    if not academics_repo.delete_revision_topic(topic_id):
        return jsonify({"error": "Revision topic not found."}), 404
    return jsonify({"deleted": True, "revisions": academics_repo.list_revisions()})
