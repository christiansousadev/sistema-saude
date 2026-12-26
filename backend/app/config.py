from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra ignore: variáveis do .env usadas por outros serviços não derrubam a api
    model_config = SettingsConfigDict(hide_input_in_errors=True, env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    UPLOAD_DIR: str = "uploads"

    # onde os uploads ficam: "local" (UPLOAD_DIR) ou "s3" (aws s3, cloudflare r2, minio)
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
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
    S3_PRESIGN_EXPIRE_SECONDS: int = Field(default=120, ge=1, le=600)

    # origens permitidas no CORS; em produção, liste explicitamente cada domínio
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000"]

    # identificação da aplicação nos logs
    APP_ENV: Literal["development", "test", "production"] = "development"
    ENCRYPTION_KEY: str = ""
    PREVIOUS_ENCRYPTION_KEYS: list[str] = []
    AI_ALLOWED_ORIGINS: list[str] = []
    AI_LOCAL_ORIGINS: list[str] = []
    RATE_LIMIT_STORAGE_URI: str = "memory://"
    MAX_REQUEST_BYTES: int = Field(default=32 * 1024 * 1024, gt=0)
    MAX_IMAGE_PIXELS: int = Field(default=25_000_000, gt=0)
    MAX_PDF_PAGES: int = Field(default=30, gt=0)
    JOB_WORKER: bool = True
    MAX_PENDING_JOBS: int = Field(default=10, ge=1)

    # B-7: pool de conexões configurável via env
    # 1 worker → pool_size=5 é suficiente; escalar junto com --workers
    DB_POOL_SIZE: int = Field(default=5, ge=1)
    DB_MAX_OVERFLOW: int = Field(default=10, ge=0)
    DB_POOL_TIMEOUT: int = Field(default=10, ge=1)   # segundos antes de lançar OperationalError
    DB_POOL_RECYCLE: int = Field(default=1800, ge=1)  # recicla conexões após 30 min (evita idle timeout do Postgres)


    @model_validator(mode="after")
    def validate_runtime(self):
        if not self.SECRET_KEY.strip() or self.ALGORITHM != "HS256":
            raise ValueError("configure a chave de sessão e HS256")
        if self.APP_ENV != "production":
            return self
        for key in (self.SECRET_KEY, self.ENCRYPTION_KEY, *self.PREVIOUS_ENCRYPTION_KEYS):
            if len(key.strip()) < 32 or any(word in key.lower() for word in ("troque", "example", "test-secret", "changeme")):
                raise ValueError("configure segredos independentes de produção")
        if self.DATABASE_URL.startswith("postgresql"):
            from sqlalchemy.engine import make_url
            url = make_url(self.DATABASE_URL)
            if not url.password or url.password == "troque_pela_senha_real":
                raise ValueError("configure a senha do banco de produção")
            if url.password in (self.SECRET_KEY, self.ENCRYPTION_KEY):
                raise ValueError("a senha do banco deve ser independente")
        if self.SECRET_KEY == self.ENCRYPTION_KEY:
            raise ValueError("use chaves distintas para sessão e armazenamento")
        if not self.ALLOWED_ORIGINS:
            raise ValueError("configure uma origem HTTPS")
        for origin in self.ALLOWED_ORIGINS:
            url = urlsplit(origin)
            if url.scheme != "https" or not url.hostname or "*" in origin or url.username or url.path or url.query or url.fragment:
                raise ValueError("informe origens HTTPS exatas, sem caminho")
        if self.STORAGE_BACKEND == "s3" and self.S3_ENDPOINT_URL and not self.S3_ENDPOINT_URL.startswith("https://"):
            raise ValueError("use HTTPS no armazenamento remoto")
        if not self.RATE_LIMIT_STORAGE_URI.startswith(("redis://", "rediss://")):
            raise ValueError("configure o armazenamento compartilhado dos limites em produção")
        return self


settings = Settings()
