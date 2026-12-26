from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field, StringConstraints


def _validate_birth(value: date) -> date:
    if value > date.today() + timedelta(days=1) or value.year < 1900:
        raise ValueError("data de nascimento inválida")
    return value


def _normalize_name(value: str) -> str:
    name = " ".join(value.split())
    if len(name) < 2:
        raise ValueError("nome deve ter ao menos 2 caracteres")
    return name


def _validate_password(value: str) -> str:
    if len(value) < 8 or not any("A" <= c <= "Z" for c in value) or not any("0" <= c <= "9" for c in value):
        raise ValueError("use ao menos 8 caracteres, uma letra maiúscula e um número")
    if len(value.encode()) > 72:
        raise ValueError("a senha deve ter até 72 bytes")
    return value


PatientName = Annotated[str, StringConstraints(max_length=120), AfterValidator(_normalize_name)]
BirthDate = Annotated[date, AfterValidator(_validate_birth)]
NewPassword = Annotated[str, AfterValidator(_validate_password)]
TotpCode = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class UserRegister(BaseModel):
    name: PatientName
    email: EmailStr
    password: NewPassword
    height_cm: float | None = Field(default=None, ge=50, le=300)
    birth_date: BirthDate | None = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    totp_code: TotpCode | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    email: str | None = None


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    is_active: bool
    is_superadmin: bool
    is_totp_enabled: bool = False
    height_cm: float | None
    birth_date: date | None
    sex: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UserProfileUpdate(BaseModel):
    name: PatientName | None = None
    sex: Literal["M", "F"] | None = None
    height_cm: float | None = Field(default=None, ge=50, le=300)
    birth_date: BirthDate | None = None


class Reauthentication(BaseModel):
    password: str
    totp_code: TotpCode | None = None


class RecoveryRequest(BaseModel):
    email: EmailStr
    recovery_code: str = Field(min_length=32, max_length=80)
    new_password: NewPassword


class RecoveryResponse(BaseModel):
    recovery_code: str


class User2FASetupResponse(BaseModel):
    secret: str
    otpauth_url: str


class User2FAVerifyRequest(BaseModel):
    code: TotpCode


class User2FAStatusResponse(BaseModel):
    is_totp_enabled: bool
    recovery_code: str | None = None
