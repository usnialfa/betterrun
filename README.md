# Betterrun

Aplikasi iOS pribadi untuk **health & training monitoring** yang mengintegrasikan seluruh metrik **Garmin** (Personal API) dan **Strava** (API v3), baik data terbaru (*recent*) maupun historis, dilengkapi analitik *training load* dan *daily insights*.

## Struktur Proyek

```
betterrun/
├── backend/    # Python + FastAPI + SQLAlchemy + Alembic + Analytics & Insights
└── mobile/     # React Native + Expo (TypeScript) untuk iOS
```

## Cara Menjalankan (Quick Start)

### 1. Backend (`backend/`)
```powershell
cd d:\Antigravity\betterrun\backend
copy .env.example .env
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Dokumentasi API interaktif tersedia di `http://localhost:8000/docs`.

Untuk mengisi data demo (30 hari riwayat health + aktivitas lari + perhitungan insights) agar aplikasi iOS langsung bisa diuji sebelum memasukkan API key:
```powershell
uv run python -m app.seed_demo
```

### 2. Mobile iOS (`mobile/`)
```powershell
cd d:\Antigravity\betterrun\mobile
npm install
npx expo start
```
Scan QR code yang muncul menggunakan aplikasi **Expo Go** di iPhone kamu (pastikan iPhone & laptop berada di jaringan Wi-Fi yang sama, lalu sesuaikan `EXPO_PUBLIC_API_URL` di `mobile/.env` dengan IP LAN laptop kamu).
