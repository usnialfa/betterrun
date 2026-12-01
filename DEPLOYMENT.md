# Panduan Deploy Permanen Betterrun (Supabase + Render + Standalone iOS EAS Build)

Panduan ini mengubah **Betterrun** dari mode development lokal menjadi aplikasi iOS mandiri yang bisa dibuka kapan saja tanpa menyalakan laptop Windows maupun Expo Go.

---

## Bagian 1 — Setup Database PostgreSQL di Supabase (Gratis)

1. Buka [supabase.com](https://supabase.com), login, lalu klik **New Project**.
   - **Name**: `betterrun`
   - **Database Password**: buat password kuat dan simpan baik-baik.
   - **Region**: pilih yang terdekat (misal `Southeast Asia (Singapore)`).
2. Setelah project siap (~1 menit), klik tombol **Connect** di bagian atas dashboard Supabase.
3. Pilih tab **ORMs / Connection String** → pilih mode **Session Pooler** *(penting: pakai **Session Pooler** agar kompatibel dengan IPv4 di Render/Railway)*.
4. Salin connection string-nya, formatnya seperti:
   ```text
   postgresql://postgres.<project-ref>:<PASSWORD>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres
   ```
   *(Backend Betterrun sudah otomatis mengubah `postgresql://` menjadi `postgresql+psycopg://`, jadi tidak perlu diubah manual.)*

---

## Bagian 2 — Deploy Backend Permanen ke Render (Gratis)

1. Push folder `d:\Antigravity\betterrun` ke **GitHub repository** (boleh **Private**):
   ```powershell
   cd d:\Antigravity\betterrun
   git init
   git add .
   git commit -m "Initial Betterrun app"
   ```
   Lalu buat repo private baru di [github.com/new](https://github.com/new) dan push sesuai instruksi GitHub.
   *(File `.env` dan `betterrun.db` otomatis tidak ikut ter-push karena sudah ada di `.gitignore`.)*

2. Buka [render.com](https://render.com) → login dengan GitHub → klik **New +** → **Blueprint** → pilih repo `betterrun` kamu.
   - Render akan otomatis membaca file `render.yaml` dan `backend/Dockerfile`.
3. Isi Environment Variables yang diminta Render:
   - `DATABASE_URL` → paste Connection String **Session Pooler** dari Supabase.
   - `GARMIN_PERSONAL_API_KEY` → Garmin Personal API Key kamu.
   - `STRAVA_CLIENT_ID` → Client ID Strava kamu.
   - `STRAVA_CLIENT_SECRET` → Client Secret Strava kamu.
   - `STRAVA_REDIRECT_URI` → setelah Render selesai deploy dan memberi URL (misal `https://betterrun-api.onrender.com`), isi dengan:
     ```text
     https://betterrun-api.onrender.com/api/v1/auth/strava/callback
     ```
4. Klik **Deploy**. Setelah live, tes di browser:
   `https://betterrun-api.onrender.com/health` → harus tampil `{"status":"ok","app":"Betterrun"}`.
5. **Update Strava Callback Domain (Sekali untuk Selamanya)**:
   - Buka [strava.com/settings/api](https://www.strava.com/settings/api) → klik **Edit**.
   - Isi **Authorization Callback Domain** dengan domain Render kamu (tanpa `https://`):
     `betterrun-api.onrender.com`

> **Catatan Free Tier Render:** Instance gratis Render akan *sleep* setelah 15 menit tidak ada request (wake up ~30 detik saat pertama dibuka). Jika ingin 100% selalu instan + scheduler background aktif 24/7, gunakan Render Starter (\$7/bulan) atau Railway (\$5/bulan).

---

## Bagian 3 — Build Aplikasi Standalone iOS dengan EAS Build (Dari Windows)

> **Syarat Apple:** Untuk install `.ipa` langsung ke iPhone tanpa Expo Go, diperlukan akun **Apple Developer Program** (\$99/tahun).

1. Buka `mobile/eas.json` dan ganti `GANTI-DENGAN-URL-RENDER-KAMU.onrender.com` dengan URL Render permanen kamu.
2. Di PowerShell (`d:\Antigravity\betterrun\mobile`), login ke EAS dan inisialisasi project:
   ```powershell
   cd d:\Antigravity\betterrun\mobile
   eas login
   eas build:configure
   ```
3. Daftarkan iPhone kamu untuk instalasi internal (*Ad Hoc*) agar tidak perlu review App Store:
   ```powershell
   eas device:create
   ```
   Scan QR code yang muncul di iPhone untuk mendaftarkan UDID iPhone kamu ke akun Apple Developer.
4. Jalankan build iOS di cloud macOS milik Expo:
   ```powershell
   eas build --platform ios --profile preview
   ```
5. Tunggu build selesai (~10–15 menit), lalu buka link/QR code hasil build di Safari iPhone → ketuk **Install**.
   Ikon **Betterrun** akan langsung terpasang di Home Screen iPhone kamu sebagai aplikasi standalone!
