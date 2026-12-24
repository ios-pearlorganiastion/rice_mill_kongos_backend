import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env", override=True)


def _get_required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} not found in environment variables")
    return value.strip().strip("'").strip('"')


def _normalize_db_url(url: str) -> str:
    url = url.strip().strip("'").strip('"')
    if "<" in url or ">" in url:
        raise RuntimeError(
            f"Invalid DATABASE_URL: '{url}'. Please provide a valid database URL without '<>' brackets in .env"
        )
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Settings:
    DATABASE_URL: str = _normalize_db_url(_get_required("DATABASE_URL"))
    SECRET_KEY: str = _get_required("SECRET_KEY")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "*").split(",")
        if origin.strip()
    ]

    # SMTP Mailer Settings
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp-relay.brevo.com").strip().strip("'").strip('"')
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip().strip("'").strip('"')
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip().strip("'").strip('"')
    SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", "no-reply@kognosinfosystem.com").strip().strip("'").strip('"')
    SMTP_FROM_NAME: str = os.getenv("SMTP_FROM_NAME", "Kognos Mill").strip().strip("'").strip('"')
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").strip().lower() in ("true", "1", "yes")

    # Cloudinary Storage Settings
    CLOUDINARY_CLOUD_NAME: str = os.getenv("CLOUDINARY_CLOUD_NAME", "").strip().strip("'").strip('"')
    CLOUDINARY_API_KEY: str = os.getenv("CLOUDINARY_API_KEY", "").strip().strip("'").strip('"')
    CLOUDINARY_API_SECRET: str = os.getenv("CLOUDINARY_API_SECRET", "").strip().strip("'").strip('"')
    CLOUDINARY_ATTENDANCE_FOLDER: str = os.getenv(
        "CLOUDINARY_ATTENDANCE_FOLDER", "kognos_crm/attendance_selfies"
    ).strip().strip("'").strip('"')

    # Firebase Cloud Messaging (FCM) Settings
    FIREBASE_SERVICE_ACCOUNT_JSON: str = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "").strip()


settings = Settings()