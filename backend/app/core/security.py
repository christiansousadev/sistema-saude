import base64
import logging
import secrets
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
import bcrypt
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes

from app.config import settings

logger = logging.getLogger("audit.security")

# M-5a: access token de curta duração (15 min) quando refresh tokens estão habilitados
ACCESS_TOKEN_SHORT_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7


# GERA HASH BCRYPT DA SENHA
def hash_password(plain: str) -> str:
    # gera o salt e o hash usando bcrypt nativo
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(plain.encode("utf-8"), salt)
    return hashed.decode("utf-8")


# VERIFICA SENHA CONTRA O HASH ARMAZENADO
def verify_password(plain: str, hashed: str) -> bool:
    try:
        # compara a senha plana em bytes com o hash em bytes
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception as exc:
        logger.warning({"event": "verify_password_error", "error": str(exc)})
        return False


# GERA TOKEN JWT DE ACESSO (curto: 15 min quando usa refresh | longo: settings)
def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    payload = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload["exp"] = expire
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


# M-5a: GERA ACCESS TOKEN DE CURTA DURACAO (para uso com refresh tokens)
def create_short_access_token(email: str) -> str:
    """Access token de 15 minutos para uso em conjunto com refresh token."""
    return create_access_token(
        data={"sub": email},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_SHORT_MINUTES),
    )


# M-5a: GERA REFRESH TOKEN OPACO (256 bits de entropia)
def generate_refresh_token() -> str:
    """Gera um token opaco criptograficamente seguro (64 chars hex = 256 bits)."""
    return secrets.token_hex(32)


# M-5a: GERA FAMILY ID PARA DETECTAR REUTILIZACAO DE REFRESH TOKEN
def generate_family_id() -> str:
    """Identificador de família de tokens para detecção de reutilização."""
    return secrets.token_hex(16)


# DECODIFICA E VALIDA TOKEN JWT
def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError as exc:
        logger.warning({"event": "token_decode_failed", "error": str(exc)})
        return None


def _cipher(purpose: bytes, *, current_only: bool = False) -> MultiFernet:
    keys = [settings.ENCRYPTION_KEY or settings.SECRET_KEY]
    if not current_only:
        keys.extend(settings.PREVIOUS_ENCRYPTION_KEYS)
    # a chave de sessão antiga só é usada na leitura de credenciais legadas
    if not current_only and purpose == _API and settings.SECRET_KEY not in keys:
        keys.append(settings.SECRET_KEY)
    ciphers = []
    for secret in keys:
        raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose).derive(secret.encode())
        ciphers.append(Fernet(base64.urlsafe_b64encode(raw)))
    return MultiFernet(ciphers)


_API = b"sistema-saude-api-key-encryption-v1"
_TOTP = b"sistema-saude-totp-encryption-v1"


def _decrypt(value: str, purpose: bytes, *, current_only: bool = False) -> str | None:
    try:
        return _cipher(purpose, current_only=current_only).decrypt(value.encode()).decode()
    except (InvalidToken, UnicodeError):
        if not current_only:
            logger.warning({"event": "protected_value_unavailable"})
        return None


def encrypt_api_key(api_key: str | None) -> str | None:
    return _cipher(_API).encrypt(api_key.encode()).decode() if api_key else api_key


def decrypt_api_key(encrypted_api_key: str | None, *, current_only: bool = False) -> str | None:
    return _decrypt(encrypted_api_key, _API, current_only=current_only) if encrypted_api_key else encrypted_api_key


def encrypt_totp_secret(value: str) -> str:
    return _cipher(_TOTP).encrypt(value.encode()).decode()


def decrypt_totp_secret(value: str, *, current_only: bool = False) -> str | None:
    return _decrypt(value, _TOTP, current_only=current_only) if value else None
