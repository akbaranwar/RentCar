"""Model database SQLAlchemy untuk aplikasi RentCar."""

from __future__ import annotations

from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utc_now() -> datetime:
    """Mengembalikan timestamp UTC saat ini."""
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    """Model akun pengguna untuk autentikasi dan otorisasi berbasis role."""

    __tablename__ = "users"

    ROLE_ADMIN = "ADMIN"
    ROLE_USER = "USER"
    ALLOWED_ROLES = (ROLE_ADMIN, ROLE_USER)

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_USER)
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    customer_profile = db.relationship(
        "Customer", back_populates="user", uselist=False, lazy="select"
    )
    rentals = db.relationship("Rental", back_populates="user", lazy="select")
    processed_returns = db.relationship(
        "VehicleReturn", back_populates="processed_by", lazy="select"
    )

    @property
    def is_active(self) -> bool:
        """Status aktif akun untuk Flask-Login."""
        return bool(self.is_active_account)

    def set_password(self, raw_password: str) -> None:
        """Menghash password dengan PBKDF2/scrypt dari Werkzeug sebelum disimpan."""
        if not raw_password or len(raw_password) < 8:
            raise ValueError("Password minimal 8 karakter.")
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        """Memverifikasi password mentah terhadap hash tersimpan."""
        if not raw_password or not self.password_hash:
            return False
        return check_password_hash(self.password_hash, raw_password)

    def is_admin(self) -> bool:
        """Memeriksa apakah akun memiliki role ADMIN."""
        return self.role == self.ROLE_ADMIN

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"


class Vehicle(db.Model):
    """Model kendaraan yang tersedia untuk disewa."""

    __tablename__ = "vehicles"

    STATUS_AVAILABLE = "Tersedia"
    STATUS_RENTED = "Disewa"
    STATUS_MAINTENANCE = "Perawatan"
    ALLOWED_STATUSES = (STATUS_AVAILABLE, STATUS_RENTED, STATUS_MAINTENANCE)

    id = db.Column(db.Integer, primary_key=True)
    vehicle_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    brand = db.Column(db.String(64), nullable=False)
    model = db.Column(db.String(64), nullable=False)
    license_plate = db.Column(db.String(20), unique=True, nullable=False, index=True)
    year = db.Column(db.Integer, nullable=False)
    color = db.Column(db.String(32), nullable=False)
    daily_rate = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), nullable=False, default=STATUS_AVAILABLE)
    photo_filename = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    rentals = db.relationship("Rental", back_populates="vehicle", lazy="select")

    @property
    def display_name(self) -> str:
        return f"{self.brand} {self.model} ({self.year})"

    def has_active_rentals(self) -> bool:
        """Mengembalikan True jika kendaraan masih memiliki transaksi aktif."""
        active_statuses = {
            Rental.STATUS_PENDING,
            Rental.STATUS_APPROVED,
            Rental.STATUS_ONGOING,
        }
        return any(rental.status in active_statuses for rental in self.rentals)

    def __repr__(self) -> str:
        return f"<Vehicle {self.vehicle_code} - {self.brand} {self.model}>"


class Customer(db.Model):
    """Model data pelanggan penyewa kendaraan."""

    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    full_name = db.Column(db.String(120), nullable=False)
    identity_number = db.Column(db.String(50), unique=True, nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    address = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship("User", back_populates="customer_profile")
    rentals = db.relationship("Rental", back_populates="customer", lazy="select")

    @property
    def masked_identity(self) -> str:
        """Menyamarkan nomor identitas agar data sensitif tidak tampil penuh."""
        raw = (self.identity_number or "").strip()
        if len(raw) <= 4:
            return "*" * len(raw)
        return f"{'*' * (len(raw) - 4)}{raw[-4:]}"

    def __repr__(self) -> str:
        return f"<Customer {self.full_name}>"


class Rental(db.Model):
    """Model transaksi penyewaan kendaraan."""

    __tablename__ = "rentals"

    STATUS_PENDING = "Menunggu konfirmasi"
    STATUS_APPROVED = "Disetujui"
    STATUS_REJECTED = "Ditolak"
    STATUS_ONGOING = "Sedang disewa"
    STATUS_COMPLETED = "Selesai"
    STATUS_CANCELLED = "Dibatalkan"

    ALLOWED_STATUSES = (
        STATUS_PENDING,
        STATUS_APPROVED,
        STATUS_REJECTED,
        STATUS_ONGOING,
        STATUS_COMPLETED,
        STATUS_CANCELLED,
    )
    SCHEDULE_BLOCKING_STATUSES = (
        STATUS_PENDING,
        STATUS_APPROVED,
        STATUS_ONGOING,
    )

    id = db.Column(db.Integer, primary_key=True)
    transaction_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    customer_id = db.Column(
        db.Integer, db.ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    vehicle_id = db.Column(
        db.Integer, db.ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    duration_days = db.Column(db.Integer, nullable=False)
    daily_rate_snapshot = db.Column(db.Integer, nullable=False)
    total_cost = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(32), nullable=False, default=STATUS_PENDING, index=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship("User", back_populates="rentals")
    customer = db.relationship("Customer", back_populates="rentals")
    vehicle = db.relationship("Vehicle", back_populates="rentals")
    vehicle_return = db.relationship(
        "VehicleReturn", back_populates="rental", uselist=False, lazy="select"
    )

    def __repr__(self) -> str:
        return f"<Rental {self.transaction_code} - {self.status}>"


class VehicleReturn(db.Model):
    """Model pencatatan pengembalian kendaraan dan perhitungan keterlambatan."""

    __tablename__ = "returns"

    id = db.Column(db.Integer, primary_key=True)
    rental_id = db.Column(
        db.Integer,
        db.ForeignKey("rentals.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    processed_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    return_date = db.Column(db.Date, nullable=False)
    late_days = db.Column(db.Integer, nullable=False, default=0)
    late_fee_per_day = db.Column(db.Integer, nullable=False, default=0)
    late_fee_total = db.Column(db.Integer, nullable=False, default=0)
    condition_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    rental = db.relationship("Rental", back_populates="vehicle_return")
    processed_by = db.relationship("User", back_populates="processed_returns")

    def __repr__(self) -> str:
        return f"<VehicleReturn rental_id={self.rental_id} late_days={self.late_days}>"
