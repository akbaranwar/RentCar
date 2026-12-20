"""Fixtures Pytest untuk pengujian fungsional dan keamanan aplikasi RentCar."""

from __future__ import annotations

import re

import pytest

from app import create_app
from app.extensions import db
from app.models import Customer, User, Vehicle
from app.services import init_database


def extract_csrf(html: str) -> str:
    """Mengambil nilai csrf_token dari form HTML respons."""
    match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    assert match is not None, "csrf_token tidak ditemukan pada halaman HTML"
    return match.group(1)


def login_client(client, username: str, password: str):
    """Melakukan login menggunakan CSRF token yang sah."""
    login_page = client.get("/login")
    token = extract_csrf(login_page.get_data(as_text=True))
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


@pytest.fixture()
def app(monkeypatch, tmp_path):
    """Menyiapkan instance aplikasi Flask mode testing dengan database SQLite terisolasi."""
    test_db_path = (tmp_path / "test_rentcar.db").resolve()
    monkeypatch.setenv("FLASK_ENV", "testing")
    monkeypatch.setenv("SECRET_KEY", "pytest-ephemeral-secret-key-for-testing-only")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{test_db_path.as_posix()}")
    monkeypatch.setenv("ADMIN_USERNAME", "admin_pytest")
    monkeypatch.setenv("ADMIN_EMAIL", "admin_pytest@example.local")
    monkeypatch.setenv("ADMIN_FULL_NAME", "Admin Pengujian")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminTestPass!2026")
    monkeypatch.setenv("USER_USERNAME", "user1_pytest")
    monkeypatch.setenv("USER_EMAIL", "user1_pytest@example.local")
    monkeypatch.setenv("USER_FULL_NAME", "User Satu Pengujian")
    monkeypatch.setenv("USER_PASSWORD", "User1TestPass!2026")
    monkeypatch.setenv("SEED_SAMPLE_DATA", "false")
    monkeypatch.setenv("LATE_FEE_MODE", "percent")
    monkeypatch.setenv("LATE_FEE_PERCENT", "50")

    flask_app = create_app("testing")
    flask_app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{test_db_path.as_posix()}"

    with flask_app.app_context():
        init_database(seed_samples=False)

        # Tambahkan akun USER kedua untuk menguji isolasi antar-pengguna
        user2 = User(
            username="user2_pytest",
            email="user2_pytest@example.local",
            full_name="User Dua Pengujian",
            role=User.ROLE_USER,
            is_active_account=True,
        )
        user2.set_password("User2TestPass!2026")
        db.session.add(user2)
        db.session.flush()
        db.session.add(
            Customer(
                user_id=user2.id,
                full_name=user2.full_name,
                identity_number="SIM-TEST-0002",
                phone="081200000099",
                address="Jl. Uji Coba No. 2",
            )
        )

        # Tambahkan kendaraan uji
        v_available = Vehicle(
            vehicle_code="RC-T01",
            brand="Toyota",
            model="Avanza",
            license_plate="B 1111 TST",
            year=2024,
            color="Putih",
            daily_rate=400000,
            description="Mobil uji tersedia",
            status=Vehicle.STATUS_AVAILABLE,
        )
        v_maint = Vehicle(
            vehicle_code="RC-T02",
            brand="Honda",
            model="Brio",
            license_plate="B 2222 TST",
            year=2023,
            color="Abu-Abu",
            daily_rate=300000,
            description="Mobil uji perawatan",
            status=Vehicle.STATUS_MAINTENANCE,
        )
        db.session.add_all([v_available, v_maint])
        db.session.commit()

    yield flask_app

    with flask_app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    """Test client anonim."""
    return app.test_client()


@pytest.fixture()
def admin_client(app):
    """Test client yang sudah login sebagai ADMIN."""
    c = app.test_client()
    resp = login_client(c, "admin_pytest", "AdminTestPass!2026")
    assert resp.status_code == 302
    return c


@pytest.fixture()
def user_client(app):
    """Test client yang sudah login sebagai USER pertama."""
    c = app.test_client()
    resp = login_client(c, "user1_pytest", "User1TestPass!2026")
    assert resp.status_code == 302
    return c


@pytest.fixture()
def user2_client(app):
    """Test client yang sudah login sebagai USER kedua."""
    c = app.test_client()
    resp = login_client(c, "user2_pytest", "User2TestPass!2026")
    assert resp.status_code == 302
    return c
