from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.db.models import EngineMode


class ApiConfigCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    engine_mode: EngineMode
    provider_id: str | None = Field(None, max_length=32)
    api_key: SecretStr | None = Field(None, max_length=255)
    clear_api_key: bool = False
    model_name: str | None = Field(None, max_length=120)
    base_url: str | None = Field(None, max_length=512)
    clinical_system_prompt: str | None = Field(None, max_length=8000)
    physical_system_prompt: str | None = Field(None, max_length=8000)

    @model_validator(mode="after")
    def validate_llm_fields(self) -> "ApiConfigCreate":
        key = self.api_key.get_secret_value().strip() if self.api_key else ""
        if key and (not key.isascii() or not key.isprintable() or self.clear_api_key):
            raise ValueError("chave de IA inválida ou conflitante com a remoção")
        if self.engine_mode == EngineMode.LLM and not (self.provider_id and self.model_name):
            raise ValueError("informe provedor e modelo para usar IA")
        if self.engine_mode == EngineMode.LOCAL and key:
            raise ValueError("o motor de regras locais não utiliza chave")
        if self.clinical_system_prompt and self.clinical_system_prompt.count("{text}") > 1:
            raise ValueError("o texto do laudo pode ser inserido uma única vez")
        return self


class ApiConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    engine_mode: EngineMode
    provider_id: str | None
    has_api_key: bool
    requires_review: bool = False
    model_name: str | None
    base_url: str | None
    clinical_system_prompt: str | None
    physical_system_prompt: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
