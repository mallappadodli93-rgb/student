"""Database package for Smart Student Buddy."""

from .db import close_db, get_db, init_app, init_db

__all__ = ["get_db", "close_db", "init_db", "init_app"]
