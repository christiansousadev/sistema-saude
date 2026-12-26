from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class DoctorShareCreate(BaseModel):
    recipient_name: str | None = Field(default=None, max_length=120)
    expires_in_hours: int = Field(default=48, ge=1, le=720)
    pin: str | None = Field(default=None, pattern=r"^[0-9]{4,8}$")
    allow_without_pin: bool = False

    @model_validator(mode="after")
    def confirm_no_pin(self):
        if not self.pin and not self.allow_without_pin:
            raise ValueError("informe um PIN ou confirme a criação sem PIN")
        return self


class DoctorShareResponse(BaseModel):
    id: int
    recipient_name: str | None
    expires_at: datetime
    created_at: datetime
    access_count: int
    is_active: bool
    has_pin: bool


class DoctorShareCreated(DoctorShareResponse):
    token: str
    share_url: str


class DoctorShareCheck(BaseModel):
    token: str = Field(min_length=16, max_length=128)


class DoctorShareUnlock(DoctorShareCheck):
    # links antigos podem ter códigos alfanuméricos
    pin: str | None = Field(default=None, max_length=8)


class DoctorShareCheckResponse(BaseModel):
    requires_pin: bool


class DoctorShareGrant(BaseModel):
    session: str = Field(min_length=1, max_length=2048)


class DoctorShareSession(DoctorShareGrant):
    expires_at: datetime


class DoctorShareListResponse(BaseModel):
    items: list[DoctorShareResponse]
    total: int
