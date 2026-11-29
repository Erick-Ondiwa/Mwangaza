import os

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv()


def normalize_database_url(database_url: str) -> str:
    parsed = make_url(database_url)
    if parsed.drivername not in {"postgresql", "postgresql+asyncpg"}:
        return database_url
    return parsed.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///./sacco_intelligence.db"))
JWT_SECRET = os.getenv("JWT_SECRET", "")
ADMIN_BOOTSTRAP_TOKEN = os.getenv("ADMIN_BOOTSTRAP_TOKEN", "")
TOKEN_TTL_MINUTES = int(os.getenv("TOKEN_TTL_MINUTES", "60"))
AI_BASE_URL = os.getenv("AI_BASE_URL", "http://127.0.0.1:8081/v1").rstrip("/")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "gemma4-e2b")
MAX_CSV_BYTES = 25 * 1024 * 1024
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
