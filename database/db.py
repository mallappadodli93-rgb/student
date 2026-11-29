"""SQLite connection and initialization helpers."""

from pathlib import Path
import sqlite3
from flask import current_app, g


SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_db() -> sqlite3.Connection:
    """Return a request-scoped SQLite connection with row dictionary access."""
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE_PATH"])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(_exception: BaseException | None = None) -> None:
    """Close the request-scoped SQLite connection if it was opened."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Initialize database tables from schema.sql."""
    db = get_db()
    with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
        db.executescript(schema_file.read())
    db.commit()


def check_db_health() -> tuple[bool, str]:
    """Verify database connectivity by running a lightweight query."""
    try:
        db = get_db()
        row = db.execute(
            "SELECT value FROM app_metadata WHERE key = 'schema_version';"
        ).fetchone()
        version = row["value"] if row else "uninitialized"
        return True, f"SQLite connected (schema v{version})"
    except sqlite3.Error as exc:
        return False, f"SQLite error: {exc}"


def init_app(app) -> None:
    """Register database teardown hooks and CLI commands with the Flask app."""
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Initialize the SQLite database tables."""
        init_db()
        print("Initialized the SQLite database.")
