import secrets
from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import List
import json


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://mrunal_user:changeme@db:5432/mrunal_printers"

    # Auth
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Admin
    FIRST_ADMIN_EMAIL: str = "admin@mrunalprinters.com"
    FIRST_ADMIN_PASSWORD: str = "changeme_admin_password"

    # CORS
    BACKEND_CORS_ORIGINS: str = '["http://localhost:5173","http://localhost:3000"]'

    # Department-flow prototype (unauthenticated "new approach" sandbox).
    # Set to false to remove the whole /api/flow surface.
    FLOW_PROTOTYPE_ENABLED: bool = True

    # Upload
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 5

    # Google Form order intake. URL of the Apps Script web app deployed from
    # google-forms-bridge/Code.gs, and the shared token it checks. Leave the
    # URL empty to turn the Google Form lookup off.
    GOOGLE_FORMS_SCRIPT_URL: str = ""
    GOOGLE_FORMS_SCRIPT_TOKEN: str = ""

    @field_validator("SECRET_KEY", mode="before")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if not v or v in ("", "changeme_generate_with_openssl_rand_hex_32", "local_dev_secret_key_change_in_production"):
            import warnings
            key = secrets.token_hex(32)
            warnings.warn(
                "SECRET_KEY is not set! A random key was generated for this session. "
                "Set SECRET_KEY in .env for production (run: openssl rand -hex 32).",
                stacklevel=2,
            )
            return key
        return v

    @property
    def cors_origins(self) -> List[str]:
        return json.loads(self.BACKEND_CORS_ORIGINS)

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
