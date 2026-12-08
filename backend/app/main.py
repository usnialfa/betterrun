from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import init_db
from app.routers import activities, auth, coach, dashboard, export, garmin
from app.services.auth_service import is_auth_enabled, verify_access_token


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Garmin Hybrid Coach API",
    description=(
        "Personal health & training monitoring backed by Garmin Connect Personal API, "
        "hybrid Running + Strength periodization, and multi-agent AI coaching "
        "(Gemini Neon / Gemini Carbon supervised by Claude Manager)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

settings = get_settings()
allowed_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()] or ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def pin_auth_middleware(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    if not path.startswith("/api/") or path.startswith("/api/v1/auth/"):
        return await call_next(request)

    current_settings = get_settings()
    if not is_auth_enabled(current_settings):
        return await call_next(request)

    auth_header = request.headers.get("Authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    if not verify_access_token(token, current_settings):
        return JSONResponse(
            status_code=401,
            content={"detail": "PIN akses diperlukan atau sesi telah berakhir."},
        )
    return await call_next(request)


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(garmin.router)
app.include_router(activities.router)
app.include_router(coach.router)
app.include_router(export.router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "garmin-coach-backend"}
