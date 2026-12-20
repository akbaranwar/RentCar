"""Data terstruktur untuk halaman Security Assessment dan Zero Trust Mini Analysis."""

SECURITY_AUDIT_MATRIX = [
    {
        "risk": "1. Password Lemah atau Pencurian Akun",
        "impact": "Pengambilalihan akun ADMIN atau USER, kebocoran data pelanggan, serta manipulasi transaksi penyewaan.",
        "severity": "Tinggi",
        "mitigation": (
            "Password di-hash menggunakan Werkzeug (PBKDF2/scrypt) melalui User.set_password(), "
            "akun awal diambil dari environment variables tanpa hardcode di kode sumber, "
            "regenerasi session saat login (session.clear()), cookie HttpOnly + SameSite=Lax, serta pencatatan percobaan login gagal."
        ),
        "status": "Diterapkan & Teruji (Pytest)",
    },
    {
        "risk": "2. Broken Access Control",
        "impact": "Pengguna biasa (USER) dapat mengelola armada, melihat data pelanggan, atau mengakses transaksi pengguna lain.",
        "severity": "Kritis",
        "mitigation": (
            "Penerapan RBAC di sisi backend melalui decorator @admin_required dan @role_required, "
            "pemeriksaan kepemilikan transaksi (rental.user_id == current_user.id), serta respons HTTP 403 bagi akses tidak sah."
        ),
        "status": "Diterapkan & Teruji (Pytest)",
    },
    {
        "risk": "3. SQL Injection",
        "impact": "Pembacaan, modifikasi, atau penghapusan isi database SQLite secara ilegal melalui input formulir maupun parameter pencarian.",
        "severity": "Kritis",
        "mitigation": (
            "Seluruh query database menggunakan ORM Flask-SQLAlchemy dengan parameter binding, "
            "validasi tipe dan panjang input melalui WTForms, serta pembatasan query mentah."
        ),
        "status": "Diterapkan di Aplikasi (ORM)",
    },
    {
        "risk": "4. Cross-Site Scripting (XSS)",
        "impact": "Eksekusi skrip berbahaya di browser korban untuk mencuri sesi atau memanipulasi tampilan halaman admin.",
        "severity": "Tinggi",
        "mitigation": (
            "Auto-escaping bawaan Jinja2 untuk seluruh output template, validasi input backend, "
            "cookie session berflag HttpOnly, serta penerapan header Content-Security-Policy (CSP) dan X-Content-Type-Options: nosniff."
        ),
        "status": "Diterapkan di Aplikasi (CSP & Auto-Escape)",
    },
    {
        "risk": "5. Cross-Site Request Forgery (CSRF)",
        "impact": "Penyerang memaksa browser korban yang sedang login untuk mengirim aksi POST tanpa izin (hapus mobil, ubah status, logout, atau sewa).",
        "severity": "Tinggi",
        "mitigation": (
            "Proteksi CSRF global melalui Flask-WTF CSRFProtect, penyematan hidden_tag() pada seluruh form POST termasuk logout dan aksi tombol, "
            "cookie SameSite=Lax, serta pencatatan penolakan CSRF pada log keamanan."
        ),
        "status": "Diterapkan & Teruji (Pytest)",
    },
    {
        "risk": "6. Kebocoran Secret atau Konfigurasi",
        "impact": "Pemalsuan cookie session Flask jika SECRET_KEY bocor, atau terbukanya kredensial awal maupun stack trace internal.",
        "severity": "Tinggi",
        "mitigation": (
            "SECRET_KEY dan kredensial awal dibaca dari environment variables (.env), tidak ada secret hardcoded di source code, "
            "pengecualian .env/.db/.log di .gitignore, serta halaman error 400/403/404/500 generik tanpa membocorkan stack trace."
        ),
        "status": "Diterapkan & Teruji (Pytest)",
    },
    {
        "risk": "7. Container Berjalan dengan Hak Akses Berlebihan",
        "impact": "Jika aplikasi dikompromikan, penyerang berpotensi melakukan eskalasi hak akses atau mengakses sistem host di luar container.",
        "severity": "Tinggi",
        "mitigation": (
            "Penggunaan base image python:3.12-slim, user non-root di Dockerfile, opsi security_opt: no-new-privileges:true, "
            "cap_drop: ALL di docker-compose.yml, tanpa privileged mode, dan .dockerignore agar file sensitif tidak masuk image."
        ),
        "status": "Diterapkan di Konfigurasi Docker & Teruji Statis",
    },
]

ZERO_TRUST_PILLARS = [
    {
        "pillar": "Authentication",
        "summary": "Verify Explicitly sebelum akses diberikan.",
        "implementation": (
            "Setiap pengguna wajib mengautentikasi diri di /login dengan password ter-hash melalui Flask-Login. "
            "Pengguna anonim otomatis diarahkan ke halaman login pada seluruh rute terproteksi, dan tidak ada akun dengan password hardcoded."
        ),
    },
    {
        "pillar": "Authorization",
        "summary": "Setiap permintaan diperiksa hak aksesnya di backend.",
        "implementation": (
            "Tidak mengandalkan penyembunyian menu di frontend. Setiap endpoint sensitif menegakkan @admin_required "
            "atau pemeriksaan kepemilikan data (rental.user_id == current_user.id) dan mengembalikan HTTP 403 bila tidak berwenang."
        ),
    },
    {
        "pillar": "Least Privilege",
        "summary": "Hak akses dibatasi seminimal mungkin sesuai peran.",
        "implementation": (
            "Role USER hanya dapat melihat mobil, mengajukan sewa, dan melihat riwayat pribadinya. "
            "Nomor identitas pelanggan disamarkan (masked_identity) di tampilan daftar, dan container dirancang berjalan sebagai non-root dengan cap_drop ALL (Tahap 4)."
        ),
    },
    {
        "pillar": "Continuous Verification",
        "summary": "Kepercayaan tidak bersifat permanen sepanjang sesi.",
        "implementation": (
            "Flask-Login menggunakan session_protection='strong', hook @app.before_request memverifikasi status aktif akun pada setiap request, "
            "masa sesi dibatasi (2 jam), dan seluruh aksi POST diverifikasi ulang menggunakan CSRF token yang memiliki batas waktu."
        ),
    },
    {
        "pillar": "Monitoring and Logging",
        "summary": "Seluruh aktivitas kritis diaudit untuk deteksi dini.",
        "implementation": (
            "Fungsi log_security_event() mencatat login berhasil/gagal, penolakan akses (403), penolakan CSRF (400), "
            "serta perubahan data kendaraan, pelanggan, penyewaan, dan pengembalian ke logs/rentcar.log dengan sanitasi CRLF."
        ),
    },
]
