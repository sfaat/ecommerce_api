from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "Ecommerce API"
    API_V1_PREFIX: str = "/api/v1"

    # Security — set SECRET_KEY via environment in production!
    SECRET_KEY: str = "change-me-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database (use PostgreSQL in production, e.g. postgresql+psycopg://user:pass@host/db)
    DATABASE_URL: str = "sqlite:///./ecommerce.db"

    # CORS
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # SMTP (leave EMAIL_ENABLED=false in dev; emails will be logged instead)
    EMAIL_ENABLED: bool = False
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@example.com"

    class Config:
        env_file = ".env"


settings = Settings()
