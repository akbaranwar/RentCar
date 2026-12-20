"""Routing utama aplikasi RentCar: autentikasi, dashboard, kendaraan, pelanggan, penyewaan, pengembalian, dan riwayat."""

from __future__ import annotations

from datetime import date, datetime

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_

from app.extensions import db
from app.forms import (
    ActionForm,
    CustomerForm,
    LoginForm,
    RentalCreateForm,
    RentalStatusForm,
    VehicleForm,
    VehicleReturnForm,
    VehicleStatusForm,
)
from app.models import Customer, Rental, User, Vehicle, VehicleReturn
from app.security import admin_required, is_safe_url, log_security_event
from app.security_data import SECURITY_AUDIT_MATRIX, ZERO_TRUST_PILLARS
from app.services import (
    calculate_late_fee_rule,
    create_rental_request,
    delete_vehicle_photo,
    process_vehicle_return,
    save_vehicle_photo,
    update_rental_status,
)

main_bp = Blueprint("main", __name__)


def _parse_iso_date(raw_value: str | None) -> date | None:
    if not raw_value:
        return None
    try:
        return datetime.strptime(raw_value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


# --- Umum & Autentikasi ---


@main_bp.route("/")
def index():
    """Mengarahkan pengguna ke dashboard jika sudah login, atau ke halaman login."""
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("main.login"))


@main_bp.route("/health")
def health():
    """Endpoint pemeriksaan kesehatan aplikasi (digunakan juga oleh Docker healthcheck)."""
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify({"status": "healthy", "database": "ok"}), 200
    except Exception:
        return jsonify({"status": "unhealthy"}), 503


@main_bp.route("/login", methods=["GET", "POST"])
def login():
    """Halaman login untuk ADMIN dan USER dengan validasi password hash dan CSRF."""
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        username = form.username.data.strip()
        user = User.query.filter_by(username=username).first()

        if user is None or not user.check_password(form.password.data):
            log_security_event(
                "LOGIN_FAILED",
                f"Percobaan login gagal untuk username '{username}'.",
                username=username,
            )
            flash("Username atau password tidak valid.", "danger")
            return render_template("auth/login.html", form=form), 401

        if not user.is_active:
            log_security_event(
                "LOGIN_BLOCKED_INACTIVE",
                f"Akun nonaktif mencoba login: '{username}'.",
                username=username,
            )
            flash("Akun Anda sedang dinonaktifkan. Hubungi administrator.", "danger")
            return render_template("auth/login.html", form=form), 403

        session.clear()
        login_user(user, remember=form.remember_me.data)
        session.permanent = True

        log_security_event(
            "LOGIN_SUCCESS",
            f"Pengguna berhasil login dengan role {user.role}.",
            username=user.username,
        )
        flash(f"Selamat datang, {user.full_name}.", "success")

        next_page = request.args.get("next")
        if next_page and is_safe_url(next_page):
            return redirect(next_page)
        return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html", form=form)


@main_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """Mengakhiri sesi pengguna yang sedang login (terproteksi CSRF)."""
    username = current_user.username
    logout_user()
    session.clear()
    log_security_event("LOGOUT", "Pengguna keluar dari sistem.", username=username)
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("main.login"))


# --- Dashboard & Panel Admin ---


@main_bp.route("/dashboard")
@login_required
def dashboard():
    """Dashboard utama berbasis role (ADMIN melihat seluruh statistik, USER hanya datanya)."""
    if current_user.is_admin():
        stats = {
            "total_vehicles": Vehicle.query.count(),
            "available_vehicles": Vehicle.query.filter_by(status=Vehicle.STATUS_AVAILABLE).count(),
            "rented_vehicles": Vehicle.query.filter_by(status=Vehicle.STATUS_RENTED).count(),
            "total_customers": Customer.query.count(),
            "total_rentals": Rental.query.count(),
            "pending_rentals": Rental.query.filter_by(status=Rental.STATUS_PENDING).count(),
        }
        recent_rentals = Rental.query.order_by(Rental.created_at.desc()).limit(5).all()
    else:
        stats = {
            "available_vehicles": Vehicle.query.filter_by(status=Vehicle.STATUS_AVAILABLE).count(),
            "my_rentals": Rental.query.filter_by(user_id=current_user.id).count(),
            "my_active_rentals": Rental.query.filter(
                Rental.user_id == current_user.id,
                Rental.status.in_(Rental.SCHEDULE_BLOCKING_STATUSES),
            ).count(),
            "my_completed_rentals": Rental.query.filter_by(
                user_id=current_user.id, status=Rental.STATUS_COMPLETED
            ).count(),
        }
        recent_rentals = (
            Rental.query.filter_by(user_id=current_user.id)
            .order_by(Rental.created_at.desc())
            .limit(5)
            .all()
        )
    return render_template("dashboard.html", stats=stats, recent_rentals=recent_rentals)


@main_bp.route("/admin/overview")
@admin_required
def admin_overview():
    """Ringkasan administrasi khusus ADMIN."""
    pending_count = Rental.query.filter_by(status=Rental.STATUS_PENDING).count()
    ongoing_count = Rental.query.filter_by(status=Rental.STATUS_ONGOING).count()
    maintenance_count = Vehicle.query.filter_by(status=Vehicle.STATUS_MAINTENANCE).count()
    return render_template(
        "admin_overview.html",
        pending_count=pending_count,
        ongoing_count=ongoing_count,
        maintenance_count=maintenance_count,
    )


@main_bp.route("/admin/security")
@admin_required
def admin_security():
    """Halaman Security Assessment, Security Audit Matrix, dan Zero Trust Mini Analysis."""
    return render_template(
        "admin/security_assessment.html",
        audit_matrix=SECURITY_AUDIT_MATRIX,
        zero_trust_pillars=ZERO_TRUST_PILLARS,
    )


# --- Manajemen Kendaraan ---


@main_bp.route("/vehicles")
@login_required
def vehicle_list():
    """Daftar kendaraan (ADMIN melihat semua & kelola; USER melihat ketersediaan untuk sewa)."""
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    query = Vehicle.query
    if not current_user.is_admin() and not status_filter:
        # USER secara default menampilkan seluruh mobil dengan sorotan ketersediaan atau filter Tersedia
        query = query.order_by(
            (Vehicle.status == Vehicle.STATUS_AVAILABLE).desc(),
            Vehicle.brand.asc(),
        )
    else:
        query = query.order_by(Vehicle.vehicle_code.asc())

    if status_filter and status_filter in Vehicle.ALLOWED_STATUSES:
        query = query.filter(Vehicle.status == status_filter)

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Vehicle.vehicle_code.ilike(pattern),
                Vehicle.brand.ilike(pattern),
                Vehicle.model.ilike(pattern),
                Vehicle.license_plate.ilike(pattern),
            )
        )

    vehicles = query.all()
    action_form = ActionForm()
    status_form = VehicleStatusForm()
    return render_template(
        "vehicles/list.html",
        vehicles=vehicles,
        search=search,
        status_filter=status_filter,
        allowed_statuses=Vehicle.ALLOWED_STATUSES,
        action_form=action_form,
        status_form=status_form,
    )


@main_bp.route("/vehicles/<int:vehicle_id>")
@login_required
def vehicle_detail(vehicle_id: int):
    """Detail kendaraan beserta form pengajuan penyewaan jika kendaraan tersedia."""
    vehicle = db.get_or_404(Vehicle, vehicle_id)
    rental_form = RentalCreateForm()
    upcoming_bookings = (
        Rental.query.filter(
            Rental.vehicle_id == vehicle.id,
            Rental.status.in_(Rental.SCHEDULE_BLOCKING_STATUSES),
        )
        .order_by(Rental.start_date.asc())
        .all()
    )
    return render_template(
        "vehicles/detail.html",
        vehicle=vehicle,
        rental_form=rental_form,
        upcoming_bookings=upcoming_bookings,
    )


@main_bp.route("/vehicles/create", methods=["GET", "POST"])
@admin_required
def vehicle_create():
    """Menambahkan kendaraan baru (khusus ADMIN)."""
    form = VehicleForm()
    if form.validate_on_submit():
        vehicle_code = form.vehicle_code.data.strip().upper()
        license_plate = form.license_plate.data.strip().upper()

        if Vehicle.query.filter_by(vehicle_code=vehicle_code).first():
            form.vehicle_code.errors.append("Kode mobil sudah terdaftar.")
            return render_template("vehicles/form.html", form=form, mode="create"), 400

        if Vehicle.query.filter_by(license_plate=license_plate).first():
            form.license_plate.errors.append("Nomor polisi sudah terdaftar.")
            return render_template("vehicles/form.html", form=form, mode="create"), 400

        photo_filename = None
        if form.photo.data and form.photo.data.filename:
            try:
                photo_filename = save_vehicle_photo(form.photo.data)
            except ValueError as exc:
                form.photo.errors.append(str(exc))
                return render_template("vehicles/form.html", form=form, mode="create"), 400

        vehicle = Vehicle(
            vehicle_code=vehicle_code,
            brand=form.brand.data.strip(),
            model=form.model.data.strip(),
            license_plate=license_plate,
            year=form.year.data,
            color=form.color.data.strip(),
            daily_rate=form.daily_rate.data,
            status=form.status.data,
            description=(form.description.data or "").strip() or None,
            photo_filename=photo_filename,
        )
        db.session.add(vehicle)
        db.session.commit()

        log_security_event(
            "VEHICLE_CREATED",
            f"Kendaraan {vehicle.vehicle_code} ({vehicle.brand} {vehicle.model}) ditambahkan.",
        )
        flash(f"Kendaraan {vehicle.vehicle_code} berhasil ditambahkan.", "success")
        return redirect(url_for("main.vehicle_list"))

    return render_template("vehicles/form.html", form=form, mode="create")


@main_bp.route("/vehicles/<int:vehicle_id>/edit", methods=["GET", "POST"])
@admin_required
def vehicle_edit(vehicle_id: int):
    """Mengedit data kendaraan (khusus ADMIN)."""
    vehicle = db.get_or_404(Vehicle, vehicle_id)
    form = VehicleForm(obj=vehicle)

    if form.validate_on_submit():
        vehicle_code = form.vehicle_code.data.strip().upper()
        license_plate = form.license_plate.data.strip().upper()

        dup_code = Vehicle.query.filter(
            Vehicle.vehicle_code == vehicle_code, Vehicle.id != vehicle.id
        ).first()
        if dup_code:
            form.vehicle_code.errors.append("Kode mobil sudah digunakan kendaraan lain.")
            return render_template("vehicles/form.html", form=form, mode="edit", vehicle=vehicle), 400

        dup_plate = Vehicle.query.filter(
            Vehicle.license_plate == license_plate, Vehicle.id != vehicle.id
        ).first()
        if dup_plate:
            form.license_plate.errors.append("Nomor polisi sudah digunakan kendaraan lain.")
            return render_template("vehicles/form.html", form=form, mode="edit", vehicle=vehicle), 400

        if form.status.data != Vehicle.STATUS_RENTED:
            ongoing = Rental.query.filter_by(
                vehicle_id=vehicle.id, status=Rental.STATUS_ONGOING
            ).first()
            if ongoing:
                form.status.errors.append(
                    "Status tidak dapat diubah karena kendaraan sedang disewa pada transaksi aktif."
                )
                return render_template("vehicles/form.html", form=form, mode="edit", vehicle=vehicle), 400

        if form.photo.data and form.photo.data.filename:
            try:
                new_photo = save_vehicle_photo(form.photo.data)
            except ValueError as exc:
                form.photo.errors.append(str(exc))
                return render_template("vehicles/form.html", form=form, mode="edit", vehicle=vehicle), 400
            delete_vehicle_photo(vehicle.photo_filename)
            vehicle.photo_filename = new_photo

        vehicle.vehicle_code = vehicle_code
        vehicle.brand = form.brand.data.strip()
        vehicle.model = form.model.data.strip()
        vehicle.license_plate = license_plate
        vehicle.year = form.year.data
        vehicle.color = form.color.data.strip()
        vehicle.daily_rate = form.daily_rate.data
        vehicle.status = form.status.data
        vehicle.description = (form.description.data or "").strip() or None
        db.session.commit()

        log_security_event("VEHICLE_UPDATED", f"Data kendaraan {vehicle.vehicle_code} diperbarui.")
        flash(f"Data kendaraan {vehicle.vehicle_code} berhasil diperbarui.", "success")
        return redirect(url_for("main.vehicle_detail", vehicle_id=vehicle.id))

    return render_template("vehicles/form.html", form=form, mode="edit", vehicle=vehicle)


@main_bp.route("/vehicles/<int:vehicle_id>/status", methods=["POST"])
@admin_required
def vehicle_update_status(vehicle_id: int):
    """Mengubah status kendaraan secara langsung (khusus ADMIN)."""
    vehicle = db.get_or_404(Vehicle, vehicle_id)
    form = VehicleStatusForm()
    if not form.validate_on_submit():
        flash("Permintaan perubahan status tidak valid.", "danger")
        return redirect(url_for("main.vehicle_list")), 400

    new_status = form.status.data
    if new_status != Vehicle.STATUS_RENTED:
        ongoing = Rental.query.filter_by(
            vehicle_id=vehicle.id, status=Rental.STATUS_ONGOING
        ).first()
        if ongoing:
            flash(
                "Status kendaraan tidak dapat diubah karena masih ada transaksi berstatus 'Sedang disewa'.",
                "danger",
            )
            return redirect(url_for("main.vehicle_list"))

    vehicle.status = new_status
    db.session.commit()
    log_security_event(
        "VEHICLE_STATUS_CHANGED",
        f"Status kendaraan {vehicle.vehicle_code} diubah menjadi '{new_status}'.",
    )
    flash(f"Status kendaraan {vehicle.vehicle_code} diubah menjadi {new_status}.", "success")
    return redirect(url_for("main.vehicle_list"))


@main_bp.route("/vehicles/<int:vehicle_id>/delete", methods=["POST"])
@admin_required
def vehicle_delete(vehicle_id: int):
    """Menghapus kendaraan jika tidak memiliki transaksi aktif maupun riwayat terikat."""
    vehicle = db.get_or_404(Vehicle, vehicle_id)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("Permintaan penghapusan tidak valid.", "danger")
        return redirect(url_for("main.vehicle_list")), 400

    if vehicle.has_active_rentals():
        flash(
            f"Kendaraan {vehicle.vehicle_code} tidak dapat dihapus karena masih memiliki transaksi aktif.",
            "danger",
        )
        return redirect(url_for("main.vehicle_list"))

    if vehicle.rentals:
        flash(
            f"Kendaraan {vehicle.vehicle_code} memiliki riwayat transaksi historis dan tidak dapat dihapus demi integritas data. Ubah status ke 'Perawatan' jika tidak digunakan.",
            "warning",
        )
        return redirect(url_for("main.vehicle_list"))

    code = vehicle.vehicle_code
    photo = vehicle.photo_filename
    db.session.delete(vehicle)
    db.session.commit()
    delete_vehicle_photo(photo)

    log_security_event("VEHICLE_DELETED", f"Kendaraan {code} dihapus.")
    flash(f"Kendaraan {code} berhasil dihapus.", "success")
    return redirect(url_for("main.vehicle_list"))


# --- Manajemen Pelanggan (Khusus ADMIN) ---


@main_bp.route("/customers")
@admin_required
def customer_list():
    """Daftar seluruh pelanggan dengan penyamaran nomor identitas sensitif."""
    search = request.args.get("q", "").strip()
    query = Customer.query.order_by(Customer.full_name.asc())
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Customer.full_name.ilike(pattern),
                Customer.phone.ilike(pattern),
            )
        )
    customers = query.all()
    return render_template("customers/list.html", customers=customers, search=search)


@main_bp.route("/customers/create", methods=["GET", "POST"])
@admin_required
def customer_create():
    """Menambahkan data pelanggan baru (khusus ADMIN)."""
    form = CustomerForm()
    if form.validate_on_submit():
        identity = form.identity_number.data.strip()
        if Customer.query.filter_by(identity_number=identity).first():
            form.identity_number.errors.append("Nomor identitas sudah terdaftar.")
            return render_template("customers/form.html", form=form, mode="create"), 400

        customer = Customer(
            full_name=form.full_name.data.strip(),
            identity_number=identity,
            phone=form.phone.data.strip(),
            address=form.address.data.strip(),
        )
        db.session.add(customer)
        db.session.commit()

        log_security_event("CUSTOMER_CREATED", f"Data pelanggan '{customer.full_name}' ditambahkan.")
        flash(f"Pelanggan '{customer.full_name}' berhasil ditambahkan.", "success")
        return redirect(url_for("main.customer_list"))

    return render_template("customers/form.html", form=form, mode="create")


@main_bp.route("/customers/<int:customer_id>")
@admin_required
def customer_detail(customer_id: int):
    """Detail data pelanggan beserta riwayat transaksi terkait (khusus ADMIN)."""
    customer = db.get_or_404(Customer, customer_id)
    rentals = (
        Rental.query.filter_by(customer_id=customer.id)
        .order_by(Rental.created_at.desc())
        .all()
    )
    return render_template("customers/detail.html", customer=customer, rentals=rentals)


@main_bp.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
@admin_required
def customer_edit(customer_id: int):
    """Mengedit data pelanggan (khusus ADMIN)."""
    customer = db.get_or_404(Customer, customer_id)
    form = CustomerForm(obj=customer)

    if form.validate_on_submit():
        identity = form.identity_number.data.strip()
        dup = Customer.query.filter(
            Customer.identity_number == identity, Customer.id != customer.id
        ).first()
        if dup:
            form.identity_number.errors.append("Nomor identitas sudah digunakan pelanggan lain.")
            return render_template("customers/form.html", form=form, mode="edit", customer=customer), 400

        customer.full_name = form.full_name.data.strip()
        customer.identity_number = identity
        customer.phone = form.phone.data.strip()
        customer.address = form.address.data.strip()
        db.session.commit()

        log_security_event("CUSTOMER_UPDATED", f"Data pelanggan ID={customer.id} diperbarui.")
        flash(f"Data pelanggan '{customer.full_name}' berhasil diperbarui.", "success")
        return redirect(url_for("main.customer_detail", customer_id=customer.id))

    return render_template("customers/form.html", form=form, mode="edit", customer=customer)


# --- Penyewaan Kendaraan ---


@main_bp.route("/vehicles/<int:vehicle_id>/rent", methods=["POST"])
@login_required
def rent_vehicle(vehicle_id: int):
    """Mengajukan penyewaan kendaraan dengan validasi backend, durasi otomatis, dan anti-bentrok."""
    vehicle = db.get_or_404(Vehicle, vehicle_id)
    form = RentalCreateForm()

    if not form.validate_on_submit():
        upcoming_bookings = (
            Rental.query.filter(
                Rental.vehicle_id == vehicle.id,
                Rental.status.in_(Rental.SCHEDULE_BLOCKING_STATUSES),
            )
            .order_by(Rental.start_date.asc())
            .all()
        )
        flash("Data penyewaan tidak valid. Periksa kembali tanggal yang dipilih.", "danger")
        return (
            render_template(
                "vehicles/detail.html",
                vehicle=vehicle,
                rental_form=form,
                upcoming_bookings=upcoming_bookings,
            ),
            400,
        )

    try:
        rental = create_rental_request(
            user=current_user,
            vehicle=vehicle,
            start_date=form.start_date.data,
            end_date=form.end_date.data,
            notes=form.notes.data,
        )
    except ValueError as exc:
        upcoming_bookings = (
            Rental.query.filter(
                Rental.vehicle_id == vehicle.id,
                Rental.status.in_(Rental.SCHEDULE_BLOCKING_STATUSES),
            )
            .order_by(Rental.start_date.asc())
            .all()
        )
        flash(str(exc), "danger")
        return (
            render_template(
                "vehicles/detail.html",
                vehicle=vehicle,
                rental_form=form,
                upcoming_bookings=upcoming_bookings,
            ),
            400,
        )

    flash(
        f"Pengajuan penyewaan {rental.transaction_code} berhasil dibuat (Durasi {rental.duration_days} hari).",
        "success",
    )
    return redirect(url_for("main.rental_detail", rental_id=rental.id))


@main_bp.route("/rentals")
@admin_required
def rental_manage():
    """Halaman pengelolaan permintaan dan status penyewaan (khusus ADMIN)."""
    status_filter = request.args.get("status", "").strip()
    query = Rental.query.order_by(Rental.created_at.desc())
    if status_filter and status_filter in Rental.ALLOWED_STATUSES:
        query = query.filter(Rental.status == status_filter)

    rentals = query.all()
    status_form = RentalStatusForm()
    return render_template(
        "rentals/manage.html",
        rentals=rentals,
        status_filter=status_filter,
        allowed_statuses=Rental.ALLOWED_STATUSES,
        status_form=status_form,
    )


@main_bp.route("/rentals/<int:rental_id>")
@login_required
def rental_detail(rental_id: int):
    """Detail transaksi penyewaan dengan pengecekan kepemilikan akun."""
    rental = db.get_or_404(Rental, rental_id)
    if not current_user.is_admin() and rental.user_id != current_user.id:
        log_security_event(
            "ACCESS_DENIED",
            f"User '{current_user.username}' mencoba mengakses transaksi milik user_id={rental.user_id}.",
        )
        abort(403)

    action_form = ActionForm()
    status_form = RentalStatusForm(status=rental.status)
    return render_template(
        "rentals/detail.html",
        rental=rental,
        action_form=action_form,
        status_form=status_form,
    )


@main_bp.route("/rentals/<int:rental_id>/status", methods=["POST"])
@admin_required
def rental_update_status(rental_id: int):
    """Memperbarui status transaksi penyewaan (khusus ADMIN)."""
    rental = db.get_or_404(Rental, rental_id)
    form = RentalStatusForm()
    if not form.validate_on_submit():
        flash("Permintaan perubahan status penyewaan tidak valid.", "danger")
        return redirect(url_for("main.rental_manage")), 400

    try:
        update_rental_status(rental, form.status.data, current_user)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(request.referrer or url_for("main.rental_manage")), 400

    flash(f"Status transaksi {rental.transaction_code} diperbarui menjadi '{rental.status}'.", "success")
    return redirect(request.referrer or url_for("main.rental_manage"))


@main_bp.route("/rentals/<int:rental_id>/cancel", methods=["POST"])
@login_required
def rental_cancel(rental_id: int):
    """Membatalkan pengajuan sewa yang masih menunggu konfirmasi oleh pemilik akun atau ADMIN."""
    rental = db.get_or_404(Rental, rental_id)
    if not current_user.is_admin() and rental.user_id != current_user.id:
        log_security_event(
            "ACCESS_DENIED",
            f"User '{current_user.username}' mencoba membatalkan transaksi milik user lain.",
        )
        abort(403)

    form = ActionForm()
    if not form.validate_on_submit():
        flash("Permintaan pembatalan tidak valid.", "danger")
        return redirect(url_for("main.rental_detail", rental_id=rental.id)), 400

    if rental.status != Rental.STATUS_PENDING:
        flash("Hanya pengajuan berstatus 'Menunggu konfirmasi' yang dapat dibatalkan.", "warning")
        return redirect(url_for("main.rental_detail", rental_id=rental.id))

    update_rental_status(rental, Rental.STATUS_CANCELLED, current_user)
    flash(f"Pengajuan {rental.transaction_code} telah dibatalkan.", "info")
    return redirect(url_for("main.rental_detail", rental_id=rental.id))


# --- Pengembalian Kendaraan (Khusus ADMIN) ---


@main_bp.route("/returns")
@admin_required
def return_list():
    """Daftar kendaraan yang sedang disewa untuk diproses pengembaliannya serta log pengembalian."""
    ongoing_rentals = (
        Rental.query.filter_by(status=Rental.STATUS_ONGOING)
        .order_by(Rental.end_date.asc())
        .all()
    )
    recent_returns = (
        VehicleReturn.query.order_by(VehicleReturn.created_at.desc()).limit(10).all()
    )
    return_form = VehicleReturnForm()
    _, fee_rule_desc = calculate_late_fee_rule(100000)
    return render_template(
        "returns/list.html",
        ongoing_rentals=ongoing_rentals,
        recent_returns=recent_returns,
        return_form=return_form,
        fee_rule_desc=fee_rule_desc,
        today=date.today(),
    )


@main_bp.route("/returns/process/<int:rental_id>", methods=["POST"])
@admin_required
def return_process(rental_id: int):
    """Memproses pengembalian kendaraan dan menghitung keterlambatan (khusus ADMIN)."""
    rental = db.get_or_404(Rental, rental_id)
    form = VehicleReturnForm()
    if not form.validate_on_submit():
        flash("Data pengembalian tidak valid. Periksa tanggal pengembalian.", "danger")
        return redirect(url_for("main.return_list")), 400

    try:
        vehicle_return = process_vehicle_return(
            rental=rental,
            return_date=form.return_date.data,
            admin_user=current_user,
            condition_notes=form.condition_notes.data,
        )
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("main.return_list")), 400

    if vehicle_return.late_days > 0:
        flash(
            f"Pengembalian {rental.transaction_code} selesai. Terlambat {vehicle_return.late_days} hari (denda Rp{vehicle_return.late_fee_total:,}).".replace(
                ",", "."
            ),
            "warning",
        )
    else:
        flash(
            f"Pengembalian {rental.transaction_code} selesai tepat waktu. Status kendaraan diperbarui.",
            "success",
        )
    return redirect(url_for("main.return_list"))


# --- Riwayat Penyewaan ---


@main_bp.route("/history")
@login_required
def rental_history():
    """Riwayat penyewaan (ADMIN: semua + cari/filter; USER: hanya transaksi miliknya sendiri)."""
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    date_from = _parse_iso_date(request.args.get("date_from"))
    date_to = _parse_iso_date(request.args.get("date_to"))

    query = Rental.query.join(User, Rental.user_id == User.id).outerjoin(
        Customer, Rental.customer_id == Customer.id
    )

    if not current_user.is_admin():
        query = query.filter(Rental.user_id == current_user.id)

    if search:
        pattern = f"%{search}%"
        if current_user.is_admin():
            query = query.filter(
                or_(
                    Rental.transaction_code.ilike(pattern),
                    User.full_name.ilike(pattern),
                    User.username.ilike(pattern),
                    Customer.full_name.ilike(pattern),
                )
            )
        else:
            query = query.filter(Rental.transaction_code.ilike(pattern))

    if status_filter and status_filter in Rental.ALLOWED_STATUSES:
        query = query.filter(Rental.status == status_filter)

    if date_from:
        query = query.filter(Rental.start_date >= date_from)

    if date_to:
        query = query.filter(Rental.end_date <= date_to)

    rentals = query.order_by(Rental.created_at.desc()).all()
    return render_template(
        "rentals/history.html",
        rentals=rentals,
        search=search,
        status_filter=status_filter,
        date_from=date_from.isoformat() if date_from else "",
        date_to=date_to.isoformat() if date_to else "",
        allowed_statuses=Rental.ALLOWED_STATUSES,
    )
