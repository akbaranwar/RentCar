"""Application Factory untuk aplikasi web RentCar."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, session, url_for
from flask_login import current_user, logout_user
from flask_wtf.csrf import CSRFError
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.config import CONFIG_MAP
from app.extensions import csrf, db, login_manager
from app.forms import LogoutForm
from app.models import Rental, User, Vehicle
from app.security import apply_security_headers, configure_logging, log_security_event


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Mengaktifkan enforcement foreign key pada setiap koneksi SQLite."""
    module_name = type(dbapi_connection).__module__
    if "sqlite3" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _format_rupiah(amount: int | float | None) -> str:
    """Memformat angka menjadi format mata uang Rupiah."""
    if amount is None:
        return "Rp0"
    return f"Rp{int(amount):,}".replace(",", ".")


def _vehicle_badge_class(status: str) -> str:
    """Mengembalikan kelas badge Bootstrap untuk status kendaraan."""
    mapping = {
        Vehicle.STATUS_AVAILABLE: "bg-success-subtle text-success border border-success-subtle",
        Vehicle.STATUS_RENTED: "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
        Vehicle.STATUS_MAINTENANCE: "bg-secondary-subtle text-secondary border border-secondary-subtle",
    }
    return mapping.get(status, "bg-light text-dark border")


def _rental_badge_class(status: str) -> str:
    """Mengembalikan kelas badge Bootstrap untuk status penyewaan."""
    mapping = {
        Rental.STATUS_PENDING: "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
        Rental.STATUS_APPROVED: "bg-info-subtle text-info-emphasis border border-info-subtle",
        Rental.STATUS_ONGOING: "bg-primary-subtle text-primary-emphasis border border-primary-subtle",
        Rental.STATUS_COMPLETED: "bg-success-subtle text-success border border-success-subtle",
        Rental.STATUS_REJECTED: "bg-danger-subtle text-danger border border-danger-subtle",
        Rental.STATUS_CANCELLED: "bg-secondary-subtle text-secondary border border-secondary-subtle",
    }
    return mapping.get(status, "bg-light text-dark border")


def create_app(config_name: str | None = None) -> Flask:
    """Membuat dan mengonfigurasi instance aplikasi Flask."""

    env_name = (config_name or os.environ.get("FLASK_ENV") or "development").strip().lower()

    if env_name != "production":
        load_dotenv()
    config_cls = CONFIG_MAP.get(env_name, CONFIG_MAP["development"])
    if hasattr(config_cls, "validate"):
        config_cls.validate()

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_cls)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["LOG_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    configure_logging(app)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        if not user_id or not user_id.isdigit():
            return None
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_global_template_vars():
        return {"logout_form": LogoutForm()}

    app.jinja_env.filters["rupiah"] = _format_rupiah
    app.jinja_env.filters["vehicle_badge"] = _vehicle_badge_class
    app.jinja_env.filters["rental_badge"] = _rental_badge_class

    @app.before_request
    def verify_active_account():
        """Memastikan akun yang dinonaktifkan segera dihentikan sesinya (Continuous Verification)."""
        if current_user.is_authenticated and not current_user.is_active:
            username = current_user.username
            logout_user()
            session.clear()
            log_security_event(
                "SESSION_REVOKED",
                "Sesi dihentikan karena status akun tidak aktif.",
                username=username,
            )
            flash("Sesi Anda dihentikan karena akun tidak aktif.", "warning")
            return redirect(url_for("main.login"))

    app.after_request(apply_security_headers)

    from app.routes import main_bp

    app.register_blueprint(main_bp)

    _register_error_handlers(app)

    return app


def _register_error_handlers(app: Flask) -> None:
    """Mendaftarkan handler error tanpa membocorkan detail internal sistem."""

    @app.errorhandler(CSRFError)
    def handle_csrf_error(_error):
        log_security_event("CSRF_REJECTED", "Permintaan ditolak karena CSRF token hilang atau tidak valid.")
        return (
            render_template(
                "errors/error.html",
                code=400,
                title="Token Keamanan Tidak Valid",
                message="Permintaan ditolak karena token CSRF hilang atau kedaluwarsa. Muat ulang halaman lalu coba kembali.",
            ),
            400,
        )

    @app.errorhandler(400)
    def bad_request(_error):
        return (
            render_template(
                "errors/error.html",
                code=400,
                title="Permintaan Tidak Valid",
                message="Permintaan tidak dapat diproses atau token keamanan (CSRF) tidak valid.",
            ),
            400,
        )

    @app.errorhandler(403)
    def forbidden(_error):
        return (
            render_template(
                "errors/error.html",
                code=403,
                title="Akses Ditolak",
                message="Anda tidak memiliki hak akses untuk membuka halaman atau tindakan ini.",
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(_error):
        return (
            render_template(
                "errors/error.html",
                code=404,
                title="Halaman Tidak Ditemukan",
                message="Halaman atau data yang Anda cari tidak tersedia.",
            ),
            404,
        )

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        log_security_event("INTERNAL_ERROR", "Terjadi kesalahan internal server (500).")
        return (
            render_template(
                "errors/error.html",
                code=500,
                title="Terjadi Kesalahan Sistem",
                message="Maaf, terjadi gangguan pada server. Silakan coba beberapa saat lagi.",
            ),
            500,
        )
