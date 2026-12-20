"""Pengujian otomatis kontrol akses berbasis role (RBAC) dan isolasi data pengguna."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models import Customer, Rental, User, Vehicle
from tests.conftest import extract_csrf


def test_user_cannot_access_admin_endpoints(user_client):
    """3. USER tidak dapat mengakses endpoint khusus ADMIN (mendapat respons 403)."""
    admin_get_routes = [
        "/admin/overview",
        "/admin/security",
        "/vehicles/create",
        "/customers",
        "/customers/create",
        "/rentals",
        "/returns",
    ]
    for route in admin_get_routes:
        resp = user_client.get(route, follow_redirects=False)
        assert resp.status_code == 403, f"USER seharusnya mendapat 403 di {route}, bukan {resp.status_code}"


def test_user_cannot_modify_vehicles(app, user_client):
    """4. USER tidak dapat menambah, mengedit, mengubah status, atau menghapus kendaraan."""
    with app.app_context():
        vehicle = Vehicle.query.filter_by(vehicle_code="RC-T01").first()
        assert vehicle is not None
        vehicle_id = vehicle.id
        original_rate = vehicle.daily_rate
        original_status = vehicle.status

    token = extract_csrf(user_client.get("/vehicles").get_data(as_text=True))

    # Coba tambah kendaraan
    resp_create = user_client.post(
        "/vehicles/create",
        data={
            "csrf_token": token,
            "vehicle_code": "RC-HACK",
            "brand": "Fake",
            "model": "Car",
            "license_plate": "B 0000 XXX",
            "year": 2024,
            "color": "Hitam",
            "daily_rate": 100000,
            "status": Vehicle.STATUS_AVAILABLE,
        },
    )
    assert resp_create.status_code == 403

    # Coba edit kendaraan
    resp_edit = user_client.post(
        f"/vehicles/{vehicle_id}/edit",
        data={
            "csrf_token": token,
            "vehicle_code": "RC-T01",
            "brand": "Toyota",
            "model": "Avanza Hacked",
            "license_plate": "B 1111 TST",
            "year": 2024,
            "color": "Putih",
            "daily_rate": 10000,
            "status": Vehicle.STATUS_AVAILABLE,
        },
    )
    assert resp_edit.status_code == 403

    # Coba ubah status kendaraan
    resp_status = user_client.post(
        f"/vehicles/{vehicle_id}/status",
        data={"csrf_token": token, "status": Vehicle.STATUS_MAINTENANCE},
    )
    assert resp_status.status_code == 403

    # Coba hapus kendaraan
    resp_delete = user_client.post(f"/vehicles/{vehicle_id}/delete", data={"csrf_token": token})
    assert resp_delete.status_code == 403

    # Pastikan database benar-benar tidak berubah
    with app.app_context():
        unchanged = db.session.get(Vehicle, vehicle_id)
        assert unchanged is not None
        assert unchanged.daily_rate == original_rate
        assert unchanged.status == original_status
        assert Vehicle.query.filter_by(vehicle_code="RC-HACK").first() is None


def test_user_cannot_view_other_users_transactions(app, user_client, user2_client):
    """5. USER tidak dapat melihat atau membatalkan transaksi milik USER lain."""
    with app.app_context():
        user1 = User.query.filter_by(username="user1_pytest").first()
        vehicle = Vehicle.query.filter_by(vehicle_code="RC-T01").first()
        start = date.today() + timedelta(days=1)
        end = start + timedelta(days=1)
        rental_u1 = Rental(
            transaction_code="TRX-PRIV-U1",
            user_id=user1.id,
            customer_id=user1.customer_profile.id if user1.customer_profile else None,
            vehicle_id=vehicle.id,
            start_date=start,
            end_date=end,
            duration_days=2,
            daily_rate_snapshot=vehicle.daily_rate,
            total_cost=2 * vehicle.daily_rate,
            status=Rental.STATUS_PENDING,
        )
        db.session.add(rental_u1)
        db.session.commit()
        rental_id = rental_u1.id

    # USER1 dapat melihat detail & riwayat transaksinya sendiri
    assert user_client.get(f"/rentals/{rental_id}").status_code == 200
    assert "TRX-PRIV-U1" in user_client.get("/history").get_data(as_text=True)

    # USER2 ditolak (403) saat mencoba membuka detail transaksi milik USER1
    assert user2_client.get(f"/rentals/{rental_id}").status_code == 403

    # USER2 ditolak (403) saat mencoba membatalkan transaksi milik USER1
    u2_token = extract_csrf(user2_client.get("/history").get_data(as_text=True))
    assert (
        user2_client.post(f"/rentals/{rental_id}/cancel", data={"csrf_token": u2_token}).status_code
        == 403
    )

    # Riwayat USER2 tidak memuat kode transaksi milik USER1
    assert "TRX-PRIV-U1" not in user2_client.get("/history").get_data(as_text=True)


def test_customer_identity_masked_in_admin_views(app, admin_client):
    """Nomor identitas pelanggan disamarkan agar data sensitif tidak tampil penuh."""
    with app.app_context():
        cust = Customer(
            full_name="Pelanggan Uji Rahasia",
            identity_number="3273019999887766",
            phone="081344445555",
            address="Jl. Contoh Keamanan No. 7",
        )
        db.session.add(cust)
        db.session.commit()
        cust_id = cust.id

    list_html = admin_client.get("/customers").get_data(as_text=True)
    detail_html = admin_client.get(f"/customers/{cust_id}").get_data(as_text=True)
    assert "3273019999887766" not in list_html
    assert "3273019999887766" not in detail_html
    assert "7766" in list_html
