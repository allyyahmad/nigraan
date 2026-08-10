from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    DEBUG: bool = True
    # A shipped default secret is a real weakness: any deployment that forgets
    # to override it runs on a key that is public in this repository. Phase 1
    # task D14 replaces this with RS256 signing and a key mounted as a Docker
    # secret, at which point this default disappears rather than being ignored.
    SECRET_KEY: str = "change-me-in-production-32-chars!!"  # noqa: S105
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
    # MinIO's own well-known dev default. Overridden by docker-compose secrets
    # in Phase 1; never valid in a real deployment.
    MINIO_SECRET_KEY: str = "minioadmin"  # noqa: S105
    MINIO_BUCKET: str = "nigraan"


settings = Settings()
