import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from app.api.v1.router import api_router
from app.api.v1.routes import health

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.exception_handlers import register_exception_handlers
from app.core.request_id import RequestIDMiddleware

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "Call Center QA API")
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
    ).split(",")
    if origin.strip()
]

app = FastAPI(
    title=APP_NAME,
    description="AI-Powered Call Center Quality Assurance System API",
    version=APP_VERSION,
)

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)


@app.get("/", tags=["Root"])
async def root() -> dict[str, str]:
    """Return basic API metadata."""
    return {
        "service": APP_NAME,
        "version": APP_VERSION,
        "status": "running",
    }


# Single health endpoint: GET /health (from routes/health.py), outside /api/v1.
app.include_router(health.router)
app.include_router(api_router, prefix="/api/v1")

# Dev only: serve local recordings at /media (used by LocalAudioStorage).
if settings.STORAGE_BACKEND == "local":
    audio_dir = Path(settings.LOCAL_STORAGE_DIR)
    audio_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=audio_dir), name="media")