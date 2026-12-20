"""Layanan bisnis, validasi transaksi, dan inisialisasi database RentCar."""

from __future__ import annotations

import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from flask import current_app
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models import Customer, Rental, User, Vehicle, VehicleReturn
from app.security import log_security_event


def _is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


# --- Seeding & Initialization ---


def seed_initial_accounts() -> dict[str, str]:
    """Membuat akun awal ADMIN dan USER dari environment variables tanpa hardcode password."""
    results: dict[str, str] = {}

    account_specs = [
        {
            "role": User.ROLE_ADMIN,
            "username": os.environ.get("ADMIN_USERNAME", "").strip(),
            "email": os.environ.get("ADMIN_EMAIL", "").strip(),
            "full_name": os.environ.get("ADMIN_FULL_NAME", "Administrator RentCar").strip(),
            "password": os.environ.get("ADMIN_PASSWORD", ""),
        },
        {
            "role": User.ROLE_USER,
            "username": os.environ.get("USER_USERNAME", "").strip(),
            "email": os.environ.get("USER_EMAIL", "").strip(),
            "full_name": os.environ.get("USER_FULL_NAME", "Pelanggan RentCar").strip(),
            "password": os.environ.get("USER_PASSWORD", ""),
        },
    ]

    for spec in account_specs:
        username = spec["username"]
        password = spec["password"]
        email = spec["email"]
        role = spec["role"]

        if not username or not password or not email:
            results[role] = "skipped (variabel lingkungan belum lengkap)"
            continue

        existing = User.query.filter(
            (User.username == username) | (User.email == email)
        ).first()
        if existing:
            results[role] = f"exists ({existing.username})"
            continue

        user = User(
            username=username,
            email=email,
            full_name=spec["full_name"] or username,
            role=role,
            is_active_account=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        if role == User.ROLE_USER:
            customer = Customer(
                user_id=user.id,
                full_name=user.full_name,
                identity_number="SIM-SAMPLE-0001",
                phone="081200000001",
                address="Jl. Contoh Merdeka No. 10, Jakarta",
            )
            db.session.add(customer)

        results[role] = f"created ({username})"
        log_security_event("ACCOUNT_SEEDED", f"Akun awal {role} dibuat: {username}", username="system")

    db.session.commit()
    return results


def seed_sample_data() -> dict[str, int]:
    """Menambahkan data contoh kendaraan dan pelanggan non-pribadi jika tabel masih kosong."""
    created_counts = {"vehicles": 0, "customers": 0, "rentals": 0}

    if Vehicle.query.count() == 0:
        sample_vehicles = [
            Vehicle(
                vehicle_code="RC-001",
                brand="Toyota",
                model="Avanza G",
                license_plate="B 1024 RCA",
                year=2023,
                color="Putih",
                daily_rate=350000,
                description="MPV 7 penumpang yang nyaman untuk perjalanan keluarga maupun dinas.",
                status=Vehicle.STATUS_AVAILABLE,
            ),
            Vehicle(
                vehicle_code="RC-002",
                brand="Honda",
                model="Brio RS",
                license_plate="B 2048 RCB",
                year=2024,
                color="Abu-Abu",
                daily_rate=300000,
                description="City car ringkas, irit bahan bakar, dan lincah di area perkotaan.",
                status=Vehicle.STATUS_AVAILABLE,
            ),
            Vehicle(
                vehicle_code="RC-003",
                brand="Toyota",
                model="Innova Zenix",
                license_plate="B 3096 RCC",
                year=2024,
                color="Hitam",
                daily_rate=650000,
                description="MPV premium dengan kabin luas untuk perjalanan jarak jauh.",
                status=Vehicle.STATUS_AVAILABLE,
            ),
            Vehicle(
                vehicle_code="RC-004",
                brand="Mitsubishi",
                model="Xpander Cross",
                license_plate="B 4120 RCD",
                year=2023,
                color="Silver",
                daily_rate=450000,
                description="Crossover tangguh untuk jalanan dalam maupun luar kota.",
                status=Vehicle.STATUS_MAINTENANCE,
            ),
        ]
        db.session.add_all(sample_vehicles)
        created_counts["vehicles"] = len(sample_vehicles)

    if Customer.query.filter(Customer.user_id.is_(None)).count() == 0:
        sample_customers = [
            Customer(
                full_name="Siti Rahmawati (Contoh)",
                identity_number="ID-DEMO-0002",
                phone="081200000002",
                address="Jl. Melati Contoh No. 25, Bandung",
            ),
            Customer(
                full_name="Andi Wijaya (Contoh)",
                identity_number="ID-DEMO-0003",
                phone="081200000003",
                address="Jl. Diponegoro Contoh No. 88, Surabaya",
            ),
        ]
        db.session.add_all(sample_customers)
        created_counts["customers"] = len(sample_customers)

    db.session.commit()

    if Rental.query.count() == 0:
        sample_user = User.query.filter_by(role=User.ROLE_USER).first()
        sample_vehicle = Vehicle.query.filter_by(vehicle_code="RC-001").first()
        if sample_user and sample_vehicle:
            start = date.today() + timedelta(days=3)
            end = start + timedelta(days=2)
            duration = (end - start).days + 1
            rental = Rental(
                transaction_code="TRX-SAMPLE-0001",
                user_id=sample_user.id,
                customer_id=sample_user.customer_profile.id if sample_user.customer_profile else None,
                vehicle_id=sample_vehicle.id,
                start_date=start,
                end_date=end,
                duration_days=duration,
                daily_rate_snapshot=sample_vehicle.daily_rate,
                total_cost=duration * sample_vehicle.daily_rate,
                status=Rental.STATUS_PENDING,
                notes="Data contoh pengajuan penyewaan awal (non-produksi).",
            )
            db.session.add(rental)
            db.session.commit()
            created_counts["rentals"] = 1

    return created_counts


def init_database(seed_samples: bool | None = None) -> dict[str, object]:
    """Membuat tabel database jika belum ada serta menjalankan seeding awal."""
    db.create_all()
    accounts = seed_initial_accounts()

    should_seed_samples = (
        _is_truthy(os.environ.get("SEED_SAMPLE_DATA"))
        if seed_samples is None
        else seed_samples
    )
    samples = seed_sample_data() if should_seed_samples else {"vehicles": 0, "customers": 0, "rentals": 0}
    return {"accounts": accounts, "samples": samples}


# --- Upload Foto Kendaraan ---


def _has_valid_image_signature(file_storage: FileStorage, ext: str) -> bool:
    """Memeriksa magic bytes sederhana agar file upload benar-benar berupa gambar."""
    stream = file_storage.stream
    pos = stream.tell()
    header = stream.read(16)
    stream.seek(pos)
    if ext in {"jpg", "jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if ext == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == "webp":
        return header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    return False


def save_vehicle_photo(file_storage: FileStorage | None) -> str | None:
    """Menyimpan foto kendaraan dengan nama acak aman ke folder static/uploads."""
    if not file_storage or not file_storage.filename:
        return None

    original_name = file_storage.filename.strip()
    if "." not in original_name:
        raise ValueError("File foto tidak memiliki ekstensi yang valid.")

    ext = original_name.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    if ext not in allowed:
        raise ValueError("Ekstensi foto tidak diizinkan.")

    if not _has_valid_image_signature(file_storage, ext):
        raise ValueError("Isi file foto tidak sesuai dengan format gambar yang valid.")

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    new_filename = f"{uuid.uuid4().hex}.{ext}"
    file_storage.save(upload_dir / new_filename)
    return new_filename


def delete_vehicle_photo(filename: str | None) -> None:
    """Menghapus file foto kendaraan lama secara aman jika ada."""
    if not filename:
        return
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target = (upload_dir / Path(filename).name).resolve()
    if target.parent == upload_dir and target.is_file():
        target.unlink()


# --- Layanan Penyewaan & Pengembalian ---


def generate_transaction_code() -> str:
    """Menghasilkan kode transaksi unik berformat TRX-YYYYMMDD-XXXXXX."""
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:6].upper()
    code = f"TRX-{date_part}-{random_part}"
    while Rental.query.filter_by(transaction_code=code).first() is not None:
        random_part = uuid.uuid4().hex[:6].upper()
        code = f"TRX-{date_part}-{random_part}"
    return code


def validate_rental_dates(start_date: date | None, end_date: date | None) -> tuple[bool, str]:
    """Memvalidasi rentang tanggal penyewaan di sisi backend."""
    if not start_date or not end_date:
        return False, "Tanggal mulai dan tanggal selesai sewa wajib diisi."
    if start_date < date.today():
        return False, "Tanggal mulai sewa tidak boleh lebih awal dari hari ini."
    if end_date < start_date:
        return False, "Tanggal selesai sewa tidak boleh lebih awal dari tanggal mulai."
    duration = (end_date - start_date).days + 1
    if duration > 90:
        return False, "Durasi penyewaan maksimal adalah 90 hari per transaksi."
    return True, ""


def has_schedule_conflict(
    vehicle_id: int,
    start_date: date,
    end_date: date,
    exclude_rental_id: int | None = None,
) -> bool:
    """Memeriksa apakah terdapat jadwal penyewaan aktif yang bentrok pada rentang tanggal."""
    query = Rental.query.filter(
        Rental.vehicle_id == vehicle_id,
        Rental.status.in_(Rental.SCHEDULE_BLOCKING_STATUSES),
        Rental.start_date <= end_date,
        Rental.end_date >= start_date,
    )
    if exclude_rental_id is not None:
        query = query.filter(Rental.id != exclude_rental_id)
    return query.first() is not None


def create_rental_request(
    user: User,
    vehicle: Vehicle,
    start_date: date,
    end_date: date,
    notes: str | None = None,
) -> Rental:
    """Membuat transaksi penyewaan baru setelah memvalidasi status mobil, tanggal, dan bentrok."""
    if vehicle.status != Vehicle.STATUS_AVAILABLE:
        raise ValueError(
            f"Kendaraan {vehicle.vehicle_code} saat ini berstatus '{vehicle.status}' dan tidak dapat disewa."
        )

    is_valid, error_msg = validate_rental_dates(start_date, end_date)
    if not is_valid:
        raise ValueError(error_msg)

    if has_schedule_conflict(vehicle.id, start_date, end_date):
        raise ValueError(
            "Jadwal penyewaan bentrok dengan transaksi lain yang sudah terdaftar pada tanggal tersebut."
        )

    duration_days = (end_date - start_date).days + 1
    daily_rate_snapshot = vehicle.daily_rate
    total_cost = duration_days * daily_rate_snapshot

    rental = Rental(
        transaction_code=generate_transaction_code(),
        user_id=user.id,
        customer_id=user.customer_profile.id if user.customer_profile else None,
        vehicle_id=vehicle.id,
        start_date=start_date,
        end_date=end_date,
        duration_days=duration_days,
        daily_rate_snapshot=daily_rate_snapshot,
        total_cost=total_cost,
        status=Rental.STATUS_PENDING,
        notes=(notes or "").strip() or None,
    )
    db.session.add(rental)
    db.session.commit()

    log_security_event(
        "RENTAL_CREATED",
        f"Transaksi {rental.transaction_code} untuk kendaraan {vehicle.vehicle_code} ({duration_days} hari).",
        username=user.username,
    )
    return rental


def update_rental_status(rental: Rental, new_status: str, actor: User) -> None:
    """Memperbarui status transaksi penyewaan serta menyinkronkan status kendaraan."""
    if new_status not in Rental.ALLOWED_STATUSES:
        raise ValueError("Status penyewaan tidak valid.")

    allowed_transitions = {
        Rental.STATUS_PENDING: {
            Rental.STATUS_PENDING,
            Rental.STATUS_APPROVED,
            Rental.STATUS_REJECTED,
            Rental.STATUS_ONGOING,
            Rental.STATUS_CANCELLED,
        },
        Rental.STATUS_APPROVED: {
            Rental.STATUS_APPROVED,
            Rental.STATUS_ONGOING,
            Rental.STATUS_CANCELLED,
        },
        Rental.STATUS_ONGOING: {Rental.STATUS_ONGOING},
        Rental.STATUS_REJECTED: {Rental.STATUS_REJECTED},
        Rental.STATUS_COMPLETED: {Rental.STATUS_COMPLETED},
        Rental.STATUS_CANCELLED: {Rental.STATUS_CANCELLED},
    }

    if new_status not in allowed_transitions.get(rental.status, set()):
        raise ValueError(
            f"Perubahan status dari '{rental.status}' ke '{new_status}' tidak diizinkan."
        )

    if new_status == Rental.STATUS_ONGOING:
        if rental.vehicle.status == Vehicle.STATUS_MAINTENANCE:
            raise ValueError("Kendaraan sedang dalam perawatan dan tidak dapat diserahkan.")
        other_ongoing = Rental.query.filter(
            Rental.vehicle_id == rental.vehicle_id,
            Rental.id != rental.id,
            Rental.status == Rental.STATUS_ONGOING,
        ).first()
        if other_ongoing:
            raise ValueError(
                f"Kendaraan masih sedang disewa oleh transaksi {other_ongoing.transaction_code}."
            )
        rental.vehicle.status = Vehicle.STATUS_RENTED

    old_status = rental.status
    rental.status = new_status
    db.session.commit()

    log_security_event(
        "RENTAL_STATUS_UPDATED",
        f"Transaksi {rental.transaction_code} berubah dari '{old_status}' ke '{new_status}'.",
        username=actor.username,
    )


def calculate_late_fee_rule(daily_rate: int) -> tuple[int, str]:
    """Menghitung tarif denda keterlambatan per hari berdasarkan konfigurasi aplikasi."""
    mode = current_app.config.get("LATE_FEE_MODE", "percent")
    if mode == "fixed":
        fixed_fee = max(0, int(current_app.config.get("LATE_FEE_FIXED", 0)))
        return fixed_fee, f"Nominal tetap Rp{fixed_fee:,.0f}/hari".replace(",", ".")

    percent = max(0, int(current_app.config.get("LATE_FEE_PERCENT", 50)))
    fee_per_day = (daily_rate * percent) // 100
    return fee_per_day, f"{percent}% dari tarif harian kendaraan"


def process_vehicle_return(
    rental: Rental,
    return_date: date,
    admin_user: User,
    condition_notes: str | None = None,
) -> VehicleReturn:
    """Memproses pengembalian kendaraan, menghitung keterlambatan, dan merilis status mobil."""
    if rental.status != Rental.STATUS_ONGOING:
        raise ValueError("Hanya transaksi berstatus 'Sedang disewa' yang dapat diproses pengembaliannya.")

    if rental.vehicle_return is not None:
        raise ValueError("Pengembalian untuk transaksi ini sudah pernah dicatat.")

    if return_date < rental.start_date:
        raise ValueError("Tanggal pengembalian tidak boleh lebih awal dari tanggal mulai sewa.")

    late_days = max(0, (return_date - rental.end_date).days)
    late_fee_per_day, _rule_desc = calculate_late_fee_rule(rental.daily_rate_snapshot)
    late_fee_total = late_days * late_fee_per_day

    vehicle_return = VehicleReturn(
        rental_id=rental.id,
        processed_by_id=admin_user.id,
        return_date=return_date,
        late_days=late_days,
        late_fee_per_day=late_fee_per_day,
        late_fee_total=late_fee_total,
        condition_notes=(condition_notes or "").strip() or None,
    )
    db.session.add(vehicle_return)

    rental.status = Rental.STATUS_COMPLETED

    # Ubah status mobil menjadi Tersedia jika tidak ada penyewaan aktif (Sedang disewa) lain
    other_ongoing = Rental.query.filter(
        Rental.vehicle_id == rental.vehicle_id,
        Rental.id != rental.id,
        Rental.status == Rental.STATUS_ONGOING,
    ).first()
    if other_ongoing is None and rental.vehicle.status != Vehicle.STATUS_MAINTENANCE:
        rental.vehicle.status = Vehicle.STATUS_AVAILABLE

    db.session.commit()

    log_security_event(
        "VEHICLE_RETURNED",
        f"Pengembalian {rental.transaction_code} diproses (terlambat {late_days} hari, denda Rp{late_fee_total}).",
        username=admin_user.username,
    )
    return vehicle_return
