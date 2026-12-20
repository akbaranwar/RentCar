# RentCar – Sistem Informasi Penyewaan Kendaraan Berbasis Web

**RentCar** adalah aplikasi web administrasi dan penyewaan kendaraan berbasis **Python 3.12** dan **Flask** dengan basis data **SQLite**, dirancang untuk mengelola data armada mobil, pelanggan, transaksi penyewaan, pengembalian kendaraan (termasuk perhitungan keterlambatan & denda terkonfigurasi), riwayat transaksi, **Security Assessment**, serta analisis **Zero Trust**.

---

## Teknologi Utama

- **Backend:** Python 3.12, Flask 3.1, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF Protection), Gunicorn
- **Database:** SQLite (`PRAGMA foreign_keys=ON`) dengan tabel `users`, `vehicles`, `customers`, `rentals`, dan `returns`
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5, Bootstrap Icons
- **Pengujian:** Pytest
- **Containerization:** Docker (`python:3.12-slim` non-root) & Docker Compose

---

## Struktur Proyek

```text
RentCar/
├── app/
│   ├── __init__.py          # Application factory, error handler, filter Jinja2
│   ├── config.py            # Konfigurasi berbasis environment variables
│   ├── extensions.py        # Inisialisasi SQLAlchemy, LoginManager, CSRFProtect
│   ├── models.py            # Model tabel users, vehicles, customers, rentals, returns
│   ├── routes.py            # Routing & kontrol RBAC backend
│   ├── forms.py             # Form Flask-WTF & validasi input
│   ├── security.py          # RBAC decorator, header keamanan, audit logging
│   ├── security_data.py     # Data Security Audit Matrix & Zero Trust
│   ├── services.py          # Logika bisnis, sewa, pengembalian, seeding
│   ├── templates/           # Template HTML Bootstrap 5
│   └── static/              # CSS, JS, dan folder upload foto kendaraan
├── docs/
│   ├── SECURITY_ASSESSMENT.md
│   └── ZERO_TRUST_ANALYSIS.md
├── instance/                # Lokasi default database SQLite lokal
├── logs/                    # Log aktivitas keamanan (rentcar.log)
├── tests/                   # Pengujian otomatis Pytest (Tahap 5)
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── requirements.txt
└── run.py
```

---

## Role dan Hak Akses

| Role | Hak Akses Utama |
|------|-----------------|
| **ADMIN** | Akses penuh: dashboard statistik lengkap, CRUD kendaraan & ubah status, CRUD pelanggan (nomor identitas disamarkan), kelola permintaan & status penyewaan, proses pengembalian & hitung keterlambatan, riwayat seluruh transaksi (cari & filter), serta halaman **Security Assessment & Zero Trust**. |
| **USER** | Melihat daftar & detail kendaraan, mengajukan penyewaan (validasi tanggal & anti-bentrok), membatalkan pengajuan yang masih tertunda, serta melihat dashboard dan riwayat penyewaannya sendiri. Ditolak (`403`) jika mengakses endpoint `ADMIN` atau transaksi milik pengguna lain. |

---

## Konfigurasi Environment (`.env`)

Seluruh nilai rahasia dan kredensial akun awal dikonfigurasi melalui environment variables (tidak di-hardcode di source code).

1. Salin `.env.example` menjadi `.env`:
   ```bash
   cp .env.example .env
   ```
   *(Di PowerShell Windows: `Copy-Item .env.example .env`)*
2. Edit `.env` dan ganti `SECRET_KEY`, `ADMIN_PASSWORD`, serta `USER_PASSWORD` dengan nilai yang kuat.
3. Aturan denda keterlambatan dapat dikonfigurasi melalui:
   - `LATE_FEE_MODE=percent` dan `LATE_FEE_PERCENT=50` (50% dari tarif harian per hari keterlambatan), atau
   - `LATE_FEE_MODE=fixed` dan `LATE_FEE_FIXED=100000` (nominal tetap per hari).

---

## Menjalankan Aplikasi dengan Docker Compose

Pastikan file `.env` sudah disiapkan di direktori proyek, lalu jalankan:

1. **Build image Docker:**
   ```bash
   docker compose build
   ```
2. **Jalankan container di background:**
   ```bash
   docker compose up -d
   ```
3. **Periksa status dan healthcheck container:**
   ```bash
   docker compose ps
   ```
4. **Akses aplikasi di browser:**
   `http://localhost:5000`
5. **Menghentikan container:**
   ```bash
   docker compose down
   ```

### Ringkasan Hardening Docker
- Base image ringan `python:3.12-slim`.
- Proses Gunicorn dijalankan oleh user non-root `rentcar` (UID/GID `10001`).
- `security_opt: no-new-privileges:true` dan `cap_drop: ALL` pada `docker-compose.yml`.
- Mode `privileged` dinonaktifkan (`privileged: false`).
- `.dockerignore` mengecualikan `.env`, `.venv`, database SQLite lokal, dan file log dari image.
- Database SQLite, log, dan foto upload disimpan pada Docker persistent volumes (`rentcar_instance`, `rentcar_logs`, `rentcar_uploads`).

---

## Menjalankan Aplikasi Secara Lokal (Tanpa Docker)

1. Buat dan aktifkan virtual environment Python 3.12:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
2. Pasang dependensi:
   ```powershell
   pip install -r requirements.txt
   ```
3. Siapkan `.env` dari `.env.example`, lalu inisialisasi database:
   ```powershell
   flask --app run.py init-db
   ```
4. Jalankan server pengembangan Flask:
   ```powershell
   python run.py
   ```
5. Buka `http://127.0.0.1:5000` di browser.

---

## Dokumentasi Keamanan & Pengujian

- **Security Assessment & Audit Matrix:** [docs/SECURITY_ASSESSMENT.md](docs/SECURITY_ASSESSMENT.md) (juga tersedia di menu **Security Assessment** untuk akun `ADMIN`).
- **Zero Trust Mini Analysis:** [docs/ZERO_TRUST_ANALYSIS.md](docs/ZERO_TRUST_ANALYSIS.md).
- **Pengujian Otomatis (Pytest):**
  ```powershell
  .venv\Scripts\pytest -v
  ```
  Suite pengujian di folder [tests/](tests/) memverifikasi autentikasi, password hashing, RBAC & isolasi transaksi antar-user, penolakan CSRF tidak valid, validasi tanggal sewa & anti-bentrok jadwal, perhitungan keterlambatan pengembalian, tidak adanya secret hardcoded, serta konfigurasi container non-root dan Docker hardening.
