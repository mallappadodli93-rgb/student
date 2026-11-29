"""AI engine package for Smart Student Buddy."""

from .gemini_client import FEATURE_LABELS, GeminiStudyAssistant
from .study_context import build_student_context, clear_ai_history, list_ai_history, save_ai_message

__all__ = [
    "GeminiStudyAssistant",
    "FEATURE_LABELS",
    "build_student_context",
    "save_ai_message",
    "list_ai_history",
    "clear_ai_history",
]
