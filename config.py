"""Application configuration for Smart Student Buddy."""

from pathlib import Path
import os


BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv_if_present(env_path: Path) -> None:
    """Load key=value pairs from a local .env file without overriding os.environ."""
    if not env_path.is_file():
        return
    try:
        with env_path.open("r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_dotenv_if_present(BASE_DIR / ".env")


class Config:
    """Base configuration shared across environments."""

    APP_NAME = "Smart Student Buddy"
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    DATABASE_PATH = Path(
        os.environ.get("DATABASE_PATH", BASE_DIR / "database" / "student_buddy.db")
    )
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    JSON_SORT_KEYS = False


class DevelopmentConfig(Config):
    """Development environment configuration."""

    DEBUG = True


class ProductionConfig(Config):
    """Production environment configuration."""

    DEBUG = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
