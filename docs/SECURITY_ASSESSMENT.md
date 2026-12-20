# Security Assessment – RentCar

Dokumen ini merangkum hasil penilaian risiko keamanan (*Security Assessment*) pada aplikasi **RentCar – Sistem Informasi Penyewaan Kendaraan Berbasis Web**, beserta dampak, tingkat risiko, pengendalian (*mitigation*), dan status implementasinya.

> **Catatan Kejujuran Status:** Status pada matriks di bawah mencerminkan kondisi implementasi dan pengujian otomatis (`pytest -v`) yang telah dijalankan pada **Tahap 5**. Build runtime container memerlukan daemon Docker aktif di sistem host.

---

## Ringkasan Kontrol Security Hardening yang Diterapkan

1. **Password Hashing:** Menggunakan `werkzeug.security.generate_password_hash` dan `check_password_hash` pada model `User` (`app/models.py`).
2. **Validasi Input Backend:** Validasi tipe, panjang, format, tanggal sewa, dan anti-bentrok jadwal dijalankan di sisi server melalui Flask-WTF (`app/forms.py`) dan layanan bisnis (`app/services.py`).
3. **ORM & Parameterized Queries:** Seluruh akses database SQLite menggunakan Flask-SQLAlchemy ORM dengan `PRAGMA foreign_keys=ON`.
4. **CSRF Protection:** Proteksi CSRF aktif secara global melalui `CSRFProtect` (`app/extensions.py`), dengan token CSRF pada seluruh form POST termasuk logout, CRUD, ubah status, dan pengembalian.
5. **Role-Based Access Control (RBAC):** Decorator `@admin_required` dan `@role_required` (`app/security.py`) serta pemeriksaan kepemilikan transaksi (`rental.user_id == current_user.id`) di `app/routes.py`.
6. **Manajemen Secret & Konfigurasi:** `SECRET_KEY` dan kredensial akun awal dibaca dari environment variables (`app/config.py`, `app/services.py`), tanpa nilai rahasia hardcoded di kode sumber.
7. **Konfigurasi Session Cookie Aman:** `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE` berbasis env, `PERMANENT_SESSION_LIFETIME = 2 jam`, `session_protection = "strong"`, serta `session.clear()` saat login/logout.
8. **HTTP Security Headers:** Penambahan `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, dan `Cache-Control: no-store` di `apply_security_headers()`.
9. **Audit Logging:** Pencatatan aktivitas autentikasi, akses ditolak (403), penolakan CSRF, dan perubahan transaksi ke `logs/rentcar.log` melalui `log_security_event()` dengan sanitasi karakter newline untuk mencegah CRLF log injection.
10. **Error Handling Aman:** Halaman error kustom (`400`, `403`, `404`, `500`) pada `app/__init__.py` tidak menampilkan stack trace maupun detail internal server ke pengguna.

---

## Security Audit Matrix

| No | Risiko Keamanan | Dampak | Tingkat Risiko | Pengendalian / Mitigasi | Status Implementasi |
|----|-----------------|--------|----------------|-------------------------|---------------------|
| 1 | **Password lemah atau pencurian akun** | Pengambilalihan akun `ADMIN` atau `USER`, akses tidak sah ke data pelanggan, serta manipulasi transaksi sewa. | Tinggi | Hashing password (`User.set_password`), akun awal dari environment variables tanpa hardcode, minimal panjang password 8 karakter, regenerasi sesi saat login (`session.clear()`), cookie `HttpOnly` + `SameSite=Lax`, dan logging login gagal. | Diterapkan & Teruji (Pytest) |
| 2 | **Broken Access Control** | Pengguna biasa (`USER`) mengakses halaman admin, mengubah data kendaraan, melihat data pelanggan, atau membuka transaksi milik `USER` lain. | Kritis | Penegakan RBAC di backend via `@admin_required` dan `@role_required`, pengecekan kepemilikan `rental.user_id == current_user.id`, serta pengembalian respons HTTP `403` dan pencatatan `ACCESS_DENIED`. | Diterapkan & Teruji (Pytest) |
| 3 | **SQL Injection** | Pencurian, pengubahan, atau penghapusan data pada database SQLite melalui input pencarian atau formulir. | Kritis | Penggunaan Flask-SQLAlchemy ORM dengan parameterized queries pada seluruh endpoint, validasi ketat input via WTForms, serta tidak ada string interpolation ke query SQL. | Diterapkan di Aplikasi (ORM) |
| 4 | **Cross-Site Scripting (XSS)** | Eksekusi skrip berbahaya di browser pengguna untuk membajak sesi atau memanipulasi antarmuka admin. | Tinggi | Auto-escaping Jinja2 aktif di seluruh template, flag `HttpOnly` pada cookie sesi, validasi ekstensi & magic bytes file upload, serta header `Content-Security-Policy` dan `X-Content-Type-Options: nosniff`. | Diterapkan di Aplikasi (CSP & Auto-Escape) |
| 5 | **Cross-Site Request Forgery (CSRF)** | Penyerang memicu aksi sensitif (hapus kendaraan, ubah status, pengembalian, logout) melalui sesi pengguna yang sedang login. | Tinggi | `CSRFProtect` aktif global, token CSRF pada setiap form POST, cookie `SameSite=Lax`, dan handler `CSRFError` yang menolak (`400`) serta mencatat event `CSRF_REJECTED`. | Diterapkan & Teruji (Pytest) |
| 6 | **Kebocoran secret atau konfigurasi** | Pemalsuan cookie sesi jika `SECRET_KEY` bocor, atau terbukanya password awal dan detail stack trace server. | Tinggi | `SECRET_KEY` dan password awal dibaca dari environment variables (`.env`), pengecualian file sensitif via `.gitignore` dan `.dockerignore`, serta halaman error generik tanpa informasi internal. | Diterapkan & Teruji (Pytest) |
| 7 | **Container berjalan dengan hak akses berlebihan** | Eskalasi hak akses di dalam container atau akses tidak sah ke host jika aplikasi berhasil dieksploitasi. | Tinggi | Base image `python:3.12-slim`, eksekusi proses dengan user non-root (`rentcar`), `no-new-privileges:true`, `cap_drop: ALL`, `privileged: false`, serta `.dockerignore`. | Diterapkan di Konfigurasi Docker & Teruji Statis |
