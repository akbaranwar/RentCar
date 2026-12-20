"""Utilitas keamanan, kontrol akses berbasis role (RBAC), dan audit logging."""

from __future__ import annotations

import logging
from functools import wraps
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urljoin, urlparse

from flask import Flask, abort, current_app, has_request_context, request
from flask_login import current_user, login_required

security_logger = logging.getLogger("rentcar.security")


def configure_logging(app: Flask) -> None:
    """Mengonfigurasi pencatatan log aplikasi dan aktivitas keamanan."""
    log_dir = Path(app.config["LOG_DIR"])
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = Path(app.config["LOG_FILE"])

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if not any(
        isinstance(handler, RotatingFileHandler)
        and Path(handler.baseFilename) == log_file
        for handler in security_logger.handlers
    ):
        file_handler = RotatingFileHandler(
            log_file, maxBytes=1_048_576, backupCount=5, encoding="utf-8"
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(formatter)
        security_logger.addHandler(file_handler)

    if not any(
        isinstance(handler, logging.StreamHandler)
        and not isinstance(handler, RotatingFileHandler)
        for handler in security_logger.handlers
    ):
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.INFO)
        stream_handler.setFormatter(formatter)
        security_logger.addHandler(stream_handler)

    security_logger.setLevel(logging.INFO)
    security_logger.propagate = False


def _sanitize_log_text(value: str | None) -> str:
    """Menghapus karakter newline agar terhindar dari CRLF log injection."""
    return (value or "").replace("\r", " ").replace("\n", " ").strip()


def log_security_event(event: str, detail: str, username: str | None = None) -> None:
    """Mencatat aktivitas penting autentikasi, otorisasi, dan transaksi."""
    actor = username
    if actor is None and has_request_context():
        actor = current_user.username if current_user.is_authenticated else "anonymous"
    remote_ip = request.remote_addr if has_request_context() else "-"
    path = request.path if has_request_context() else "-"
    security_logger.info(
        "event=%s actor=%s ip=%s path=%s detail=%s",
        _sanitize_log_text(event),
        _sanitize_log_text(actor or "system"),
        _sanitize_log_text(remote_ip),
        _sanitize_log_text(path),
        _sanitize_log_text(detail),
    )


def is_safe_url(target: str | None) -> bool:
    """Memastikan URL redirect tujuan berasal dari host yang sama (mencegah Open Redirect)."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


def role_required(*allowed_roles: str):
    """Decorator RBAC untuk membatasi akses endpoint hanya bagi role tertentu."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped_view(*args, **kwargs):
            if current_user.role not in allowed_roles:
                log_security_event(
                    "ACCESS_DENIED",
                    f"Role '{current_user.role}' mencoba mengakses endpoint khusus {allowed_roles}.",
                )
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped_view

    return decorator


def admin_required(view_func):
    """Decorator khusus untuk endpoint yang hanya boleh diakses ADMIN."""
    return role_required("ADMIN")(view_func)


def apply_security_headers(response):
    """Menambahkan HTTP security headers untuk memperkeras respons aplikasi."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
    )
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "script-src 'self' https://cdn.jsdelivr.net; "
        "font-src 'self' https://cdn.jsdelivr.net; "
        "img-src 'self' data:; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'self'; "
        "form-action 'self'",
    )
    if not current_app.debug:
        response.headers.setdefault(
            "Cache-Control", "no-store, no-cache, must-revalidate, max-age=0"
        )
    return response
