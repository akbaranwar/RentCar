"""Pengujian otomatis penyewaan kendaraan, validasi jadwal, anti-bentrok, dan pengembalian."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models import Rental, Vehicle
from tests.conftest import extract_csrf


def test_invalid_rental_dates_rejected(app, user_client):
    """11. Tanggal penyewaan tidak valid (masa lalu atau end < start) ditolak."""
    with app.app_context():
        vehicle_id = Vehicle.query.filter_by(vehicle_code="RC-T01").first().id

    token = extract_csrf(user_client.get(f"/vehicles/{vehicle_id}").get_data(as_text=True))

    # Tanggal mulai di masa lalu
    resp_past = user_client.post(
        f"/vehicles/{vehicle_id}/rent",
        data={
            "csrf_token": token,
            "start_date": (date.today() - timedelta(days=3)).isoformat(),
            "end_date": date.today().isoformat(),
        },
    )
    assert resp_past.status_code == 400

    # Tanggal selesai sebelum tanggal mulai
    resp_reversed = user_client.post(
        f"/vehicles/{vehicle_id}/rent",
        data={
            "csrf_token": token,
            "start_date": (date.today() + timedelta(days=5)).isoformat(),
            "end_date": (date.today() + timedelta(days=2)).isoformat(),
        },
    )
    assert resp_reversed.status_code == 400

    # Tidak ada transaksi yang tersimpan dari percobaan tidak valid
    with app.app_context():
        assert Rental.query.count() == 0


def test_conflicting_schedule_cannot_be_booked_again(app, user_client, user2_client):
    """12. Mobil yang memiliki jadwal bentrok tidak dapat disewa kembali pada rentang yang tumpang tindih."""
    with app.app_context():
        vehicle_id = Vehicle.query.filter_by(vehicle_code="RC-T01").first().id

    start_1 = date.today() + timedelta(days=2)
    end_1 = date.today() + timedelta(days=4)

    # USER1 memesan untuk hari +2 s/d +4 (durasi 3 hari)
    token_u1 = extract_csrf(user_client.get(f"/vehicles/{vehicle_id}").get_data(as_text=True))
    resp_ok = user_client.post(
        f"/vehicles/{vehicle_id}/rent",
        data={
            "csrf_token": token_u1,
            "start_date": start_1.isoformat(),
            "end_date": end_1.isoformat(),
            "notes": "Sewa valid pertama",
        },
        follow_redirects=False,
    )
    assert resp_ok.status_code == 302

    with app.app_context():
        rental = Rental.query.first()
        assert rental is not None
        assert rental.duration_days == 3
        assert rental.total_cost == 3 * 400000

    # USER2 mencoba memesan mobil yang sama pada jadwal tumpang tindih (+3 s/d +5) -> DITOLAK
    token_u2 = extract_csrf(user2_client.get(f"/vehicles/{vehicle_id}").get_data(as_text=True))
    resp_conflict = user2_client.post(
        f"/vehicles/{vehicle_id}/rent",
        data={
            "csrf_token": token_u2,
            "start_date": (date.today() + timedelta(days=3)).isoformat(),
            "end_date": (date.today() + timedelta(days=5)).isoformat(),
        },
    )
    assert resp_conflict.status_code == 400
    assert "bentrok" in resp_conflict.get_data(as_text=True).lower()

    # Jadwal non-bentrok (+6 s/d +7) tetap diizinkan
    resp_non_conflict = user2_client.post(
        f"/vehicles/{vehicle_id}/rent",
        data={
            "csrf_token": token_u2,
            "start_date": (date.today() + timedelta(days=6)).isoformat(),
            "end_date": (date.today() + timedelta(days=7)).isoformat(),
        },
        follow_redirects=False,
    )
    assert resp_non_conflict.status_code == 302


def test_unavailable_vehicle_cannot_be_rented(app, user_client):
    """Mobil berstatus Perawatan/Disewa tidak dapat diajukan penyewaan."""
    with app.app_context():
        maint_id = Vehicle.query.filter_by(vehicle_code="RC-T02").first().id

    token = extract_csrf(user_client.get(f"/vehicles/{maint_id}").get_data(as_text=True))
    resp = user_client.post(
        f"/vehicles/{maint_id}/rent",
        data={
            "csrf_token": token,
            "start_date": (date.today() + timedelta(days=1)).isoformat(),
            "end_date": (date.today() + timedelta(days=2)).isoformat(),
        },
    )
    assert resp.status_code == 400
    with app.app_context():
        assert Rental.query.count() == 0


def test_admin_return_calculates_late_fee_and_releases_vehicle(app, admin_client, user_client):
    """Pengembalian terlambat menghitung denda sesuai aturan dan mengembalikan status mobil ke Tersedia."""
    with app.app_context():
        vehicle_id = Vehicle.query.filter_by(vehicle_code="RC-T01").first().id

    start = date.today()
    end = date.today() + timedelta(days=1)
    token_u1 = extract_csrf(user_client.get(f"/vehicles/{vehicle_id}").get_data(as_text=True))
    user_client.post(
        f"/vehicles/{vehicle_id}/rent",
        data={"csrf_token": token_u1, "start_date": start.isoformat(), "end_date": end.isoformat()},
    )

    with app.app_context():
        rental = Rental.query.first()
        rental_id = rental.id

    # ADMIN ubah status menjadi Sedang disewa -> mobil berubah menjadi Disewa
    token_admin = extract_csrf(admin_client.get("/rentals").get_data(as_text=True))
    admin_client.post(
        f"/rentals/{rental_id}/status",
        data={"csrf_token": token_admin, "status": Rental.STATUS_ONGOING},
    )
    with app.app_context():
        assert db.session.get(Vehicle, vehicle_id).status == Vehicle.STATUS_RENTED

    # ADMIN proses pengembalian 3 hari terlambat (tarif 400.000, denda 50% = 200.000/hari -> 600.000)
    token_ret = extract_csrf(admin_client.get("/returns").get_data(as_text=True))
    late_date = end + timedelta(days=3)
    resp_ret = admin_client.post(
        f"/returns/process/{rental_id}",
        data={
            "csrf_token": token_ret,
            "return_date": late_date.isoformat(),
            "condition_notes": "Kondisi baik",
        },
        follow_redirects=False,
    )
    assert resp_ret.status_code == 302

    with app.app_context():
        updated_rental = db.session.get(Rental, rental_id)
        updated_vehicle = db.session.get(Vehicle, vehicle_id)
        assert updated_rental.status == Rental.STATUS_COMPLETED
        assert updated_rental.vehicle_return.late_days == 3
        assert updated_rental.vehicle_return.late_fee_per_day == 200000
        assert updated_rental.vehicle_return.late_fee_total == 600000
        assert updated_vehicle.status == Vehicle.STATUS_AVAILABLE
