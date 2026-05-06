from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DEBUG: bool = True
    SECRET_KEY: str = "change-me-in-production-32-chars!!"
    ALLOWED_ORIGINS: list[str] = ["http://localhost:5173"]

    DATABASE_URL: str = "postgresql+asyncpg://nigraan:nigraan@localhost:5432/nigraan"
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT settings
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Bcrypt cost factor (NFR-SEC-1: cost >= 12)
    BCRYPT_ROUNDS: int = 12

    # Account lockout settings
    MAX_FAILED_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 30
    FAILED_WINDOW_MINUTES: int = 10

    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "nigraan"

    class Config:
        env_file = ".env"


settings = Settings()
