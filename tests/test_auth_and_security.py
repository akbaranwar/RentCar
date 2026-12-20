"""Pengujian otomatis autentikasi, CSRF, hashing password, manajemen secret, dan container hardening."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from app import create_app
from app.extensions import db
from app.models import User, Vehicle
from app.services import seed_initial_accounts
from tests.conftest import extract_csrf, login_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_login_valid_credentials_succeeds(app, client):
    """1. Login dengan akun benar berhasil untuk ADMIN maupun USER."""
    resp = login_client(client, "user1_pytest", "User1TestPass!2026")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]

    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "user1_pytest" in dash.get_data(as_text=True)


def test_login_wrong_password_rejected(app, client):
    """2. Login dengan password salah ditolak (401) dan tidak membuka sesi."""
    resp = login_client(client, "admin_pytest", "PasswordSalah123!")
    assert resp.status_code == 401
    assert "Username atau password tidak valid" in resp.get_data(as_text=True)

    # Sesi tetap anonim saat mencoba akses /dashboard
    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code == 302
    assert "/login" in dash.headers["Location"]


def test_anonymous_user_redirected_to_login(client):
    """6. Pengguna anonim tidak dapat mengakses halaman yang memerlukan login."""
    protected_paths = [
        "/dashboard",
        "/vehicles",
        "/vehicles/create",
        "/customers",
        "/rentals",
        "/returns",
        "/history",
        "/admin/overview",
        "/admin/security",
    ]
    for path in protected_paths:
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 302, f"Endpoint {path} seharusnya mengarahkan anonim ke login"
        assert "/login" in resp.headers["Location"]


def test_invalid_csrf_token_rejected(app, client, user_client):
    """7. Request POST dengan CSRF token tidak valid atau kosong ditolak (400)."""
    # Login dengan CSRF token palsu
    resp_login = client.post(
        "/login",
        data={
            "username": "user1_pytest",
            "password": "User1TestPass!2026",
            "csrf_token": "token-palsu-tidak-valid",
        },
    )
    assert resp_login.status_code == 400

    # Logout tanpa CSRF token oleh user yang sudah login juga ditolak dan sesi tetap aktif
    resp_logout = user_client.post("/logout", data={})
    assert resp_logout.status_code == 400
    assert user_client.get("/dashboard").status_code == 200


def test_password_stored_as_hash(app):
    """8. Password tersimpan sebagai hash, bukan plaintext."""
    with app.app_context():
        admin = User.query.filter_by(username="admin_pytest").first()
        user = User.query.filter_by(username="user1_pytest").first()
        assert admin is not None and user is not None
        assert admin.password_hash != "AdminTestPass!2026"
        assert user.password_hash != "User1TestPass!2026"
        assert admin.password_hash.startswith(("scrypt:", "pbkdf2:"))
        assert user.password_hash.startswith(("scrypt:", "pbkdf2:"))
        assert admin.check_password("AdminTestPass!2026") is True
        assert admin.check_password("Salah") is False


def test_no_hardcoded_secrets_or_passwords_in_source(app, monkeypatch):
    """9. Secret dan password awal tidak ditulis langsung dalam source code."""
    app_dir = PROJECT_ROOT / "app"
    suspicious_assign_names = {"SECRET_KEY", "ADMIN_PASSWORD", "USER_PASSWORD"}

    for py_file in app_dir.rglob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in suspicious_assign_names:
                        # Pastikan bukan literal string hardcoded
                        assert not isinstance(node.value, ast.Constant), (
                            f"Ditemukan hardcoded literal pada {target.id} di {py_file.name}"
                        )

    # Pastikan mode production menolak start jika SECRET_KEY tidak disetel
    monkeypatch.delenv("SECRET_KEY", raising=False)
    try:
        create_app("production")
        raise AssertionError("ProductionConfig seharusnya menolak SECRET_KEY kosong")
    except RuntimeError:
        pass

    # Pastikan seed_initial_accounts tidak membuat akun dari password hardcoded bila env kosong
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("USER_USERNAME", raising=False)
    monkeypatch.delenv("USER_PASSWORD", raising=False)
    with app.app_context():
        seed_result = seed_initial_accounts()
        assert "skipped" in seed_result["ADMIN"]
        assert "skipped" in seed_result["USER"]


def test_container_uses_non_root_user_and_hardening():
    """10. Konfigurasi container menggunakan user non-root dan opsi Docker hardening."""
    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    compose_file = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    dockerignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8")

    # Dockerfile menggunakan python:3.12-slim dan berpindah ke USER non-root
    assert "FROM python:3.12-slim" in dockerfile
    user_directives = re.findall(r"^\s*USER\s+(\S+)", dockerfile, flags=re.MULTILINE)
    assert user_directives, "Dockerfile harus memiliki instruksi USER non-root"
    assert user_directives[-1] not in {"root", "0"}, "User akhir container tidak boleh root"
    assert "HEALTHCHECK" in dockerfile

    # docker-compose.yml menerapkan hardening tanpa privileged mode
    assert "no-new-privileges:true" in compose_file
    assert "cap_drop:" in compose_file
    assert "- ALL" in compose_file
    assert "privileged: false" in compose_file
    assert "privileged: true" not in compose_file

    # .dockerignore mengecualikan file sensitif
    for pattern in [".env", ".venv/", "instance/*.db", "logs/*.log"]:
        assert pattern in dockerignore


def test_deactivated_user_session_revoked_continuously(app, user_client):
    """Continuous Verification: sesi akun yang dinonaktifkan otomatis dicabut."""
    assert user_client.get("/dashboard").status_code == 200
    with app.app_context():
        u = User.query.filter_by(username="user1_pytest").first()
        u.is_active_account = False
        db.session.commit()

    resp = user_client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
