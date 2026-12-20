# Zero Trust Mini Analysis – RentCar

Prinsip utama arsitektur **Zero Trust** adalah *"Never Trust, Always Verify"* — sistem tidak menganggap aman permintaan apa pun hanya karena berasal dari jaringan lokal atau sesi yang sudah terbentuk sebelumnya. Berikut analisis penerapan lima pilar Zero Trust pada aplikasi **RentCar**:

## 1. Authentication (Autentikasi)
- **Konsep:** Setiap subjek harus memverifikasi identitasnya secara eksplisit sebelum mengakses sumber daya aplikasi.
- **Penerapan di RentCar:**
  - Seluruh endpoint fungsional (dashboard, kendaraan, pelanggan, penyewaan, pengembalian, riwayat, panel keamanan) mewajibkan sesi terautentikasi melalui `@login_required` dari Flask-Login.
  - Pengguna anonim otomatis diarahkan ke halaman `/login` dengan validasi redirect (`is_safe_url`) agar terhindar dari Open Redirect.
  - Verifikasi kredensial selalu membandingkan input dengan hash password tersimpan (`User.check_password`), bukan plaintext, dan akun awal bersumber dari environment variables.

## 2. Authorization (Otorisasi)
- **Konsep:** Autentikasi yang berhasil tidak berarti pengguna berhak mengakses seluruh fitur; setiap endpoint harus memvalidasi izin secara eksplisit.
- **Penerapan di RentCar:**
  - Kontrol akses ditegakkan di backend melalui decorator `@admin_required` / `@role_required` (`app/security.py`), bukan sekadar menyembunyikan tombol di HTML.
  - Akses ke data transaksi oleh `USER` memeriksa kepemilikan objek (`rental.user_id == current_user.id`) dan mengembalikan HTTP `403 Forbidden` apabila mencoba mengakses transaksi milik pengguna lain.

## 3. Least Privilege (Hak Akses Minimal)
- **Konsep:** Setiap akun dan komponen sistem hanya diberi hak akses seminimal yang dibutuhkan untuk menjalankan tugasnya.
- **Penerapan di RentCar:**
  - Akun `USER` hanya memiliki akses melihat ketersediaan mobil, mengajukan penyewaan, membatalkan pengajuannya yang masih tertunda, dan melihat riwayat pribadinya — tidak dapat mengubah data armada, pelanggan, maupun status transaksi.
  - Data identitas pelanggan sensitif (`identity_number`) tidak ditampilkan secara penuh pada daftar maupun detail pelanggan, melainkan disamarkan melalui `Customer.masked_identity`.
  - Pada lapisan container (Tahap 4), aplikasi dirancang berjalan menggunakan user non-root dengan Linux capabilities di-drop (`cap_drop: ALL`) dan `no-new-privileges:true`.

## 4. Continuous Verification (Verifikasi Berkelanjutan)
- **Konsep:** Status sesi dan kelayakan permintaan diverifikasi berulang kali selama sesi berlangsung.
- **Penerapan di RentCar:**
  - `login_manager.session_protection = "strong"` memvalidasi kesesuaian karakteristik klien pada cookie sesi.
  - Hook `@app.before_request` (`verify_active_account` di `app/__init__.py`) memeriksa apakah akun yang sedang login masih aktif pada setiap request; jika akun dinonaktifkan, sesi langsung dicabut dan dibersihkan.
  - Masa berlaku sesi dibatasi (`PERMANENT_SESSION_LIFETIME = 2 jam`) dan setiap permintaan ubah data (`POST`) wajib membawa token CSRF yang valid dan berbatas waktu.

## 5. Monitoring and Logging (Pemantauan dan Pencatatan)
- **Konsep:** Seluruh peristiwa keamanan dan perubahan status penting harus dicatat untuk visibilitas, audit, dan deteksi anomali.
- **Penerapan di RentCar:**
  - Fungsi `log_security_event()` menulis catatan terstruktur ke `logs/rentcar.log` (dengan rotasi file otomatis melalui `RotatingFileHandler`) mencakup waktu, nama event, aktor, IP sumber, path request, dan ringkasan aktivitas.
  - Event yang dicatat meliputi `LOGIN_SUCCESS`, `LOGIN_FAILED`, `ACCESS_DENIED`, `CSRF_REJECTED`, `SESSION_REVOKED`, serta jejak operasi bisnis (`VEHICLE_*`, `CUSTOMER_*`, `RENTAL_*`, `VEHICLE_RETURNED`).
  - Input log disanitasi dari karakter newline (`\r`, `\n`) untuk mencegah *CRLF log injection*.
