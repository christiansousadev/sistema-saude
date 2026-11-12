import logging
import re
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRegister(BaseModel):
    name: str
    email: EmailStr
    password: str
    height_cm: float | None = Field(default=None, ge=50, le=300)
    birth_date: date | None = None

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        errors = []
        if len(v) < 8:
            errors.append("ao menos 8 caracteres")
        if not re.search(r"[A-Z]", v):
            errors.append("ao menos uma letra maiúscula")
        if not re.search(r"[0-9]", v):
            errors.append("ao menos um número")
        if errors:
            raise ValueError("senha deve conter: " + ", ".join(errors))
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    totp_code: str | None = None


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
    """Atualização parcial do perfil: só os campos enviados são alterados; null limpa o dado opcional."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    # sexo biológico, usado na tmb e nas faixas de referência dos exames
    sex: Literal["M", "F"] | None = None
    height_cm: float | None = Field(default=None, ge=50, le=300)
    birth_date: date | None = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return v
        cleaned = " ".join(v.split())
        if len(cleaned) < 2:
            raise ValueError("nome deve ter ao menos 2 caracteres")
        return cleaned

    @field_validator("birth_date")
    @classmethod
    def birth_date_plausible(cls, v: date | None) -> date | None:
        if v is None:
            return v
        # um dia de folga cobre usuários em fusos à frente do servidor
        if v > date.today() + timedelta(days=1):
            raise ValueError("data de nascimento no futuro")
        if v.year < 1900:
            raise ValueError("data de nascimento anterior a 1900")
        return v


class User2FASetupResponse(BaseModel):
    secret: str
    otpauth_url: str


class User2FAVerifyRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6)


class User2FAStatusResponse(BaseModel):
    is_totp_enabled: bool
