# Panduan Deploy Permanen Betterrun (Supabase + Hugging Face Spaces + Standalone iOS)

Panduan ini mengubah **Betterrun** menjadi aplikasi iOS mandiri yang terhubung ke backend permanen **100% gratis tanpa kartu kredit**.

---

## Bagian 1 — Database PostgreSQL di Supabase (Gratis)

1. Buka [supabase.com](https://supabase.com) → buat project `betterrun` (region terdekat, misal `Singapore`).
2. Klik **Connect** → pilih tab **Direct (Connection string)** → format **URI** → pilih mode **Session Pooler** (port `5432`, host mengandung `pooler.supabase.com`).
3. Salin URL-nya dan ganti `[YOUR-PASSWORD]` dengan password database kamu:
   ```text
   postgresql://postgres.<project-ref>:<PASSWORD>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres
   ```

---

## Bagian 2 — Deploy Backend Permanen ke Hugging Face Spaces (Gratis, Tanpa Kartu)

### 1. Buat Space Baru
1. Daftar/login gratis di [huggingface.co](https://huggingface.co).
2. Buka [huggingface.co/new-space](https://huggingface.co/new-space):
   - **Space name**: `betterrun`
   - **SDK**: pilih **Docker** → template **Blank**
   - **Hardware**: **CPU basic (2 vCPU · 16 GB RAM) — Free**
   - **Visibility**: **Public** *(agar iPhone & Strava OAuth bisa mengakses API — data pribadimu tetap aman karena dilindungi `APP_API_KEY` dan semua kredensial disimpan di **Secrets**)*
3. Klik **Create Space**.
   URL permanen backend kamu otomatis menjadi:
   `https://<USERNAME_HF_KAMU>-betterrun.hf.space`

### 2. Masukkan Secrets (Kredensial Terenkripsi)
Di halaman Space kamu, klik tab **Settings** → bagian **Variables and secrets** → klik **New secret** untuk masing-masing:

| Nama Secret | Nilai |
| :--- | :--- |
| `DATABASE_URL` | Connection String **Session Pooler** dari Supabase |
| `APP_API_KEY` | Buat password acak milikmu sendiri (misal `betterrun-secret-2026-xyz`) |
| `GARMIN_PERSONAL_API_KEY` | Garmin Personal API Key kamu |
| `GARMIN_API_BASE_URL` | `https://personal.connectapi.garmin.com` |
| `STRAVA_CLIENT_ID` | Client ID Strava kamu |
| `STRAVA_CLIENT_SECRET` | Client Secret Strava kamu |
| `STRAVA_REDIRECT_URI` | `https://<USERNAME_HF_KAMU>-betterrun.hf.space/api/v1/auth/strava/callback` |
| `STRAVA_WEBHOOK_VERIFY_TOKEN` | `betterrun-strava-verify` |

### 3. Upload / Push Folder `backend/` ke Space
Cara termudah — upload langsung lewat web Hugging Face:
1. Di halaman Space kamu, klik tab **Files** → **+ Contribute** → **Upload files**.
2. Drag & drop isi folder `d:\Antigravity\betterrun\backend\` berikut:
   - `README.md`
   - `Dockerfile`
   - `pyproject.toml`
   - `uv.lock`
   - folder `app/`
   *(Jangan upload `.env`, `.venv`, atau `betterrun.db`!)*
3. Klik **Commit changes to main**.
4. Tunggu ~2–3 menit sampai status di atas berubah menjadi **Running** (hijau).
5. Tes di browser:
   `https://<USERNAME_HF_KAMU>-betterrun.hf.space/health`
   → harus tampil `{"status":"ok","app":"Betterrun"}`.

### 4. Update Strava Callback Domain (Sekali untuk Selamanya)
1. Buka [strava.com/settings/api](https://www.strava.com/settings/api) → klik **Edit**.
2. Isi **Authorization Callback Domain** dengan:
   `<USERNAME_HF_KAMU>-betterrun.hf.space` *(tanpa `https://`)*
3. Klik **Update**.

---

## Bagian 3 — Hubungkan Aplikasi iPhone & Build Standalone (EAS Build)

### Tes Cepat Dulu di Expo Go
Edit `mobile/.env`:
```env
EXPO_PUBLIC_API_URL=https://<USERNAME_HF_KAMU>-betterrun.hf.space/api/v1
EXPO_PUBLIC_API_KEY=isi-APP_API_KEY-yang-kamu-buat-tadi
```
Restart Expo (`npx expo start --tunnel -c`) — sekarang aplikasi iPhone kamu sudah tersambung ke backend permanen + Supabase (tidak butuh `uvicorn` maupun `cloudflared` lagi!).

### Build Aplikasi Standalone iOS (Tanpa Expo Go)
> Membutuhkan akun **Apple Developer Program** (\$99/tahun) untuk install `.ipa` langsung ke iPhone.

1. Update `EXPO_PUBLIC_API_URL` & `EXPO_PUBLIC_API_KEY` di `mobile/eas.json`.
2. Jalankan di PowerShell (`d:\Antigravity\betterrun\mobile`):
   ```powershell
   eas login
   eas build:configure
   eas device:create
   eas build --platform ios --profile preview
   ```
3. Setelah build selesai (~10–15 menit), scan QR code hasil build di iPhone → **Install** → ikon **Betterrun** langsung terpasang di Home Screen iPhone kamu!
