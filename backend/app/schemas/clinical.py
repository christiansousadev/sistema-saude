"""
M-8: Tipagem forte do JSONB extracted_data para ClinicalTest.

ExtractedDataSchema é usado como tipo de retorno na ClinicalResponse,
substituindo `dict | None` por um schema Pydantic validado.
ClinicalDataUpdate aceita ExtractedDataSchema diretamente (com model_dump).
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.db.models import EngineMode


class MarkerItem(BaseModel):
    """Marcador laboratorial individual extraído do laudo."""

    model_config = {"extra": "allow", "allow_inf_nan": False}

    name: str = Field(min_length=1, max_length=150)
    value: float | str
    unit: str = Field(default="", max_length=40)
    reference_range: str | None = Field(default=None, max_length=120)
    status: Literal["normal", "alto", "baixo"] | None = None
    source_index: int | None = Field(default=None, ge=0)
    classification_source: Literal["report", "range", "catalog", "unknown"] | None = None

    @field_validator("name", "value", mode="before")
    @classmethod
    def nonempty(cls, value):
        if isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
            raise ValueError("Informe o nome e o resultado do marcador.")
        if isinstance(value, str) and value.strip().lower() in {"nan", "infinity", "-infinity", "inf", "-inf"}:
            raise ValueError("Resultado inválido.")
        return value

    @field_validator("unit", mode="before")
    @classmethod
    def optional_unit(cls, value):
        return "" if value is None else value


class ExtractedDataSchema(BaseModel):
    """
    M-8: Schema fortemente tipado para o JSONB extracted_data de ClinicalTest.

    Campos adicionais desconhecidos são permitidos (extra='allow') para
    compatibilidade com engines que retornem campos extras.
    """

    engine: Literal["llm", "local_cv", "manual"]
    status: str
    markers: list[MarkerItem] = Field(default_factory=list, max_length=500)
    exam_type: str | None = None
    exam_date: date | None = None
    lab_name: str | None = None
    summary: str | None = None
    fallback_reason: str | None = None
    risk_level: Literal["low", "normal", "moderate", "high", "critical"] | None = None
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    # campos extras são preservados (para engines de terceiros)
    model_config = {"extra": "allow", "allow_inf_nan": False}


class ClinicalCreate(BaseModel):
    recorded_at: datetime
    notes: str | None = None


class ClinicalDataUpdate(BaseModel):
    # exige o mesmo shape da resposta (engine/status obrigatórios) para não persistir dado incompleto
    extracted_data: ExtractedDataSchema
    notes: str | None = None
    expected_revision: int | None = Field(default=None, ge=0)
    removed_indices: list[int] = Field(default_factory=list, max_length=500)

    @field_validator("extracted_data")
    @classmethod
    def require_markers(cls, value: ExtractedDataSchema) -> ExtractedDataSchema:
        if not value.markers:
            raise ValueError("Confirme ao menos um marcador do laudo.")
        return value


class ClinicalResponse(BaseModel):
    revision: int = 0
    id: int
    user_id: int
    recorded_at: datetime
    file_path: str | None
    # M-8: ExtractedDataSchema | None ao invés de dict | None
    extracted_data: ExtractedDataSchema | None
    extraction_engine: EngineMode | None
    notes: str | None
    is_validated: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ClinicalListResponse(BaseModel):
    total: int
    items: list[ClinicalResponse]


class BiomarkerDataPoint(BaseModel):
    date: str
    value: float
    unit: str = ""
    reference_range: str | None = None
    status: Literal["normal", "alto", "baixo"] | None = None
    exam_id: int


class BiomarkerTimelineItem(BaseModel):
    name: str
    category: str | None = None
    unit: str = ""
    reference_range: str | None = None
    latest_value: float | None = None
    latest_status: Literal["normal", "alto", "baixo"] | None = None
    data_points: list[BiomarkerDataPoint] = Field(default_factory=list)
    # preenchidos quando o analito está mapeado no catálogo clínico
    analyte_code: str | None = None
    specialty: str = "outros"
    specialty_label: str = "Outros"
    ref_min: float | None = None
    ref_max: float | None = None
    polarity: Literal["higher_better", "lower_better", "in_range"] = "in_range"


class BiomarkerTimelineResponse(BaseModel):
    biomarkers: list[BiomarkerTimelineItem]


class SpecialtyItem(BaseModel):
    key: str
    label: str


class CatalogItem(BaseModel):
    code: str
    display_name: str
    specialty: str
    specialty_label: str
    unit: str = ""
    # faixa já resolvida para o sexo do usuário autenticado
    ref_min: float | None = None
    ref_max: float | None = None
    polarity: Literal["higher_better", "lower_better", "in_range"] = "in_range"
    aliases: list[str] = Field(default_factory=list)


class CatalogResponse(BaseModel):
    specialties: list[SpecialtyItem]
    items: list[CatalogItem]


class PanelAnalyte(BaseModel):
    analyte_code: str | None = None
    name: str
    value: float
    unit: str = ""
    reference_range: str | None = None
    ref_min: float | None = None
    ref_max: float | None = None
    status: Literal["normal", "alto", "baixo"] | None = None
    polarity: Literal["higher_better", "lower_better", "in_range"] = "in_range"
    measured_at: str
    exam_id: int
    # variação contra o resultado anterior do mesmo analito
    delta_value: float | None = None
    delta_pct: float | None = None
    points: int = 1


class PanelSummary(BaseModel):
    specialty: str
    label: str
    total: int
    in_range: int
    out_of_range: int
    last_measured_at: str | None = None
    analytes: list[PanelAnalyte] = Field(default_factory=list)


class PanelsResponse(BaseModel):
    panels: list[PanelSummary]

