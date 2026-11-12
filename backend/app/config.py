from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra ignore: variáveis do .env usadas por outros serviços não derrubam a api
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    UPLOAD_DIR: str = "uploads"

    # onde os uploads ficam: "local" (UPLOAD_DIR) ou "s3" (aws s3, cloudflare r2, minio)
    STORAGE_BACKEND: str = "local"
    S3_BUCKET: str = ""
    # r2: https://<account_id>.r2.cloudflarestorage.com; vazio usa o endpoint padrão da aws
    S3_ENDPOINT_URL: str = ""
    # r2 usa "auto"; na aws informe a região do bucket
    S3_REGION: str = "auto"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    # prefixo opcional das chaves, ex: "prod"
    S3_KEY_PREFIX: str = ""
    # validade da url assinada devolvida por /uploads
    S3_PRESIGN_EXPIRE_SECONDS: int = 120

    # origens permitidas no CORS; em produção, liste explicitamente cada domínio
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    # identificação da aplicação nos logs
    APP_ENV: str = "development"

    # B-7: pool de conexões configurável via env
    # 1 worker → pool_size=5 é suficiente; escalar junto com --workers
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30   # segundos antes de lançar OperationalError
    DB_POOL_RECYCLE: int = 1800  # recicla conexões após 30 min (evita idle timeout do Postgres)


settings = Settings()
