"""Formulir Flask-WTF dengan validasi input dan perlindungan CSRF."""

from __future__ import annotations

from datetime import date

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp, ValidationError

from app.models import Rental, Vehicle


class LoginForm(FlaskForm):
    """Formulir login pengguna."""

    username = StringField(
        "Username",
        validators=[
            DataRequired(message="Username wajib diisi."),
            Length(min=3, max=64, message="Username harus antara 3 hingga 64 karakter."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Password wajib diisi."),
        ],
    )
    remember_me = BooleanField("Ingat sesi saya")
    submit = SubmitField("Masuk")


class LogoutForm(FlaskForm):
    """Formulir kosong terproteksi CSRF untuk aksi logout berbasis POST."""

    submit = SubmitField("Keluar")


class ActionForm(FlaskForm):
    """Formulir generik terproteksi CSRF untuk aksi tombol POST (hapus/ubah status)."""

    submit = SubmitField("Proses")


class VehicleForm(FlaskForm):
    """Formulir tambah dan edit data kendaraan."""

    vehicle_code = StringField(
        "Kode Mobil",
        validators=[
            DataRequired(message="Kode mobil wajib diisi."),
            Length(min=2, max=32, message="Kode mobil harus 2 hingga 32 karakter."),
            Regexp(
                r"^[A-Za-z0-9\-_]+$",
                message="Kode mobil hanya boleh berisi huruf, angka, tanda hubung, atau underscore.",
            ),
        ],
    )
    brand = StringField(
        "Merek",
        validators=[
            DataRequired(message="Merek kendaraan wajib diisi."),
            Length(min=2, max=64, message="Merek harus 2 hingga 64 karakter."),
        ],
    )
    model = StringField(
        "Model",
        validators=[
            DataRequired(message="Model kendaraan wajib diisi."),
            Length(min=1, max=64, message="Model maksimal 64 karakter."),
        ],
    )
    license_plate = StringField(
        "Nomor Polisi",
        validators=[
            DataRequired(message="Nomor polisi wajib diisi."),
            Length(min=3, max=20, message="Nomor polisi harus 3 hingga 20 karakter."),
        ],
    )
    year = IntegerField(
        "Tahun",
        validators=[
            DataRequired(message="Tahun kendaraan wajib diisi."),
            NumberRange(min=1990, max=2035, message="Tahun kendaraan tidak valid (1990-2035)."),
        ],
    )
    color = StringField(
        "Warna",
        validators=[
            DataRequired(message="Warna kendaraan wajib diisi."),
            Length(min=2, max=32, message="Warna harus 2 hingga 32 karakter."),
        ],
    )
    daily_rate = IntegerField(
        "Harga Sewa per Hari (Rp)",
        validators=[
            DataRequired(message="Harga sewa per hari wajib diisi."),
            NumberRange(min=10000, max=100000000, message="Harga sewa minimal Rp10.000."),
        ],
    )
    status = SelectField(
        "Status Kendaraan",
        choices=[(s, s) for s in Vehicle.ALLOWED_STATUSES],
        validators=[DataRequired(message="Status kendaraan wajib dipilih.")],
    )
    description = TextAreaField(
        "Deskripsi",
        validators=[
            Optional(),
            Length(max=1000, message="Deskripsi maksimal 1000 karakter."),
        ],
    )
    photo = FileField(
        "Foto Kendaraan (Opsional)",
        validators=[
            Optional(),
            FileAllowed(
                ["jpg", "jpeg", "png", "webp"],
                "Format foto harus JPG, JPEG, PNG, atau WEBP.",
            ),
        ],
    )
    submit = SubmitField("Simpan Kendaraan")


class VehicleStatusForm(FlaskForm):
    """Formulir perubahan status kendaraan oleh ADMIN."""

    status = SelectField(
        "Status",
        choices=[(s, s) for s in Vehicle.ALLOWED_STATUSES],
        validators=[DataRequired(message="Status wajib dipilih.")],
    )
    submit = SubmitField("Ubah Status")


class CustomerForm(FlaskForm):
    """Formulir tambah dan edit data pelanggan."""

    full_name = StringField(
        "Nama Lengkap",
        validators=[
            DataRequired(message="Nama lengkap wajib diisi."),
            Length(min=2, max=120, message="Nama lengkap harus 2 hingga 120 karakter."),
        ],
    )
    identity_number = StringField(
        "Nomor Identitas (KTP / SIM)",
        validators=[
            DataRequired(message="Nomor identitas wajib diisi."),
            Length(min=5, max=50, message="Nomor identitas harus 5 hingga 50 karakter."),
        ],
    )
    phone = StringField(
        "Nomor Telepon",
        validators=[
            DataRequired(message="Nomor telepon wajib diisi."),
            Length(min=8, max=30, message="Nomor telepon harus 8 hingga 30 karakter."),
            Regexp(
                r"^[0-9+\-\s()]+$",
                message="Nomor telepon hanya boleh berisi angka dan simbol telepon standar.",
            ),
        ],
    )
    address = TextAreaField(
        "Alamat",
        validators=[
            DataRequired(message="Alamat wajib diisi."),
            Length(min=5, max=500, message="Alamat harus 5 hingga 500 karakter."),
        ],
    )
    submit = SubmitField("Simpan Pelanggan")


class RentalCreateForm(FlaskForm):
    """Formulir pengajuan penyewaan kendaraan."""

    start_date = DateField(
        "Tanggal Mulai Sewa",
        format="%Y-%m-%d",
        validators=[DataRequired(message="Tanggal mulai sewa wajib diisi.")],
    )
    end_date = DateField(
        "Tanggal Selesai Sewa",
        format="%Y-%m-%d",
        validators=[DataRequired(message="Tanggal selesai sewa wajib diisi.")],
    )
    notes = TextAreaField(
        "Catatan Penyewaan (Opsional)",
        validators=[
            Optional(),
            Length(max=500, message="Catatan maksimal 500 karakter."),
        ],
    )
    submit = SubmitField("Ajukan Penyewaan")

    def validate_start_date(self, field: DateField) -> None:
        if field.data and field.data < date.today():
            raise ValidationError("Tanggal mulai sewa tidak boleh di masa lalu.")

    def validate_end_date(self, field: DateField) -> None:
        if field.data and self.start_date.data and field.data < self.start_date.data:
            raise ValidationError("Tanggal selesai sewa tidak boleh sebelum tanggal mulai.")


class RentalStatusForm(FlaskForm):
    """Formulir pembaruan status penyewaan oleh ADMIN."""

    status = SelectField(
        "Status Penyewaan",
        choices=[
            (Rental.STATUS_PENDING, Rental.STATUS_PENDING),
            (Rental.STATUS_APPROVED, Rental.STATUS_APPROVED),
            (Rental.STATUS_REJECTED, Rental.STATUS_REJECTED),
            (Rental.STATUS_ONGOING, Rental.STATUS_ONGOING),
            (Rental.STATUS_CANCELLED, Rental.STATUS_CANCELLED),
        ],
        validators=[DataRequired(message="Status penyewaan wajib dipilih.")],
    )
    submit = SubmitField("Perbarui Status")


class VehicleReturnForm(FlaskForm):
    """Formulir pencatatan pengembalian kendaraan oleh ADMIN."""

    return_date = DateField(
        "Tanggal Pengembalian",
        format="%Y-%m-%d",
        default=date.today,
        validators=[DataRequired(message="Tanggal pengembalian wajib diisi.")],
    )
    condition_notes = TextAreaField(
        "Catatan Kondisi Kendaraan",
        validators=[
            Optional(),
            Length(max=500, message="Catatan kondisi maksimal 500 karakter."),
        ],
    )
    submit = SubmitField("Proses Pengembalian")
