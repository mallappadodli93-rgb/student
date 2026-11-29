"""Flask blueprints package for Smart Student Buddy."""

from .academics import academics_bp
from .ai import ai_bp
from .analytics import analytics_bp
from .focus import focus_bp
from .motivation import motivation_bp
from .notifications import notifications_bp
from .tasks import tasks_bp
from .timetable import timetable_bp

__all__ = [
    "tasks_bp",
    "timetable_bp",
    "focus_bp",
    "notifications_bp",
    "analytics_bp",
    "ai_bp",
    "academics_bp",
    "motivation_bp",
]
