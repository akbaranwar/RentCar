"""Konfigurasi aplikasi Flask RentCar berbasis environment variables."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_database_uri() -> str:
    env_url = os.environ.get("DATABASE_URL", "").strip()
    if env_url:
        if env_url.startswith("sqlite:///") and not env_url.startswith("sqlite:////"):
            rel_path = env_url.removeprefix("sqlite:///")
            abs_path = (BASE_DIR / rel_path).resolve()
            return f"sqlite:///{abs_path.as_posix()}"
        return env_url
    default_db = (BASE_DIR / "instance" / "rentcar.db").resolve()
    return f"sqlite:///{default_db.as_posix()}"


class BaseConfig:
    """Konfigurasi dasar yang mengambil nilai sensitif dari environment."""

    APP_NAME = "RentCar"
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SECRET_KEY_FROM_ENV = bool(os.environ.get("SECRET_KEY"))

    SQLALCHEMY_DATABASE_URI = _resolve_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Keamanan Session & Cookie
    SESSION_COOKIE_NAME = "rentcar_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _parse_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=False)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = _parse_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)

    # CSRF Protection (Flask-WTF)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Upload Foto Kendaraan (opsional)
    UPLOAD_FOLDER = str((BASE_DIR / "app" / "static" / "uploads").resolve())
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # Maksimum 2 MB
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Aturan Denda Keterlambatan (dapat dikonfigurasi)
    LATE_FEE_MODE = os.environ.get("LATE_FEE_MODE", "percent").strip().lower()
    LATE_FEE_PERCENT = int(os.environ.get("LATE_FEE_PERCENT", "50"))
    LATE_FEE_FIXED = int(os.environ.get("LATE_FEE_FIXED", "0"))

    # Logging
    LOG_DIR = str((BASE_DIR / "logs").resolve())
    LOG_FILE = str((BASE_DIR / "logs" / "rentcar.log").resolve())


class DevelopmentConfig(BaseConfig):
    """Konfigurasi untuk lingkungan pengembangan lokal."""

    DEBUG = True


class TestingConfig(BaseConfig):
    """Konfigurasi untuk pengujian otomatis Pytest."""

    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False


class ProductionConfig(BaseConfig):
    """Konfigurasi untuk lingkungan produksi / container."""

    DEBUG = False

    @classmethod
    def validate(cls) -> None:
        secret_key = os.environ.get("SECRET_KEY", "").strip()
        if not secret_key:
            raise RuntimeError(
                "SECRET_KEY environment variable wajib diisi pada mode produksi."
            )


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
