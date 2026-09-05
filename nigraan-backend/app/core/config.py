from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    DEBUG: bool = True
    ALLOWED_ORIGINS: list[str] = ["http://localhost:5173"]

    DATABASE_URL: str = "postgresql+asyncpg://nigraan:nigraan@localhost:5432/nigraan"
    REDIS_URL: str = "redis://localhost:6379/0"

    # ── JWT ───────────────────────────────────────────────────────────────────
    # RS256, not HS256 (D14, NFR-SEC-1, M01-R1). Under a shared secret every
    # component that verifies a token can also mint one; asymmetric signing
    # means only the holder of the private key can issue.
    #
    # There is deliberately no shipped default key here, and no SECRET_KEY any
    # more — it existed only for HS256. A default signing secret in a public
    # repository is a real weakness, and one that anybody who forgot to override
    # it would never notice. Absence fails loudly instead.
    JWT_ALGORITHM: str = "RS256"
    # /run/secrets is Docker's own mount point, so the same paths serve a
    # generated development pair and a real production secret unchanged.
    JWT_PRIVATE_KEY_PATH: str = "/run/secrets/jwt_private_key.pem"
    JWT_PUBLIC_KEY_PATH: str = "/run/secrets/jwt_public_key.pem"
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
