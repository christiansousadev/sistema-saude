from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class ScoreComponent(BaseModel):
    key: Literal["sleep", "exams", "training", "hydration", "nutrition"]
    label: str
    # peso base do pilar, de 0 a 100
    weight: int
    # peso após redistribuir os pilares sem dados
    effective_weight: float
    # nota do pilar de 0 a 100; nulo sem dados
    score: int | None = None
    # pontos que o pilar soma ao índice; a soma de todos é o próprio índice
    contribution: int
    max_contribution: int
    has_data: bool
    summary: str
    tip: str
    inputs: dict = Field(default_factory=dict)


class VitalityScoreResponse(BaseModel):
    date: date
    score: int | None = None
    level: Literal["excelente", "estavel", "atencao"] | None = None
    label: str
    coverage: int
    total_pillars: int
    confidence: Literal["alta", "media", "baixa"]
    algo_version: str
    components: list[ScoreComponent]
    disclaimer: str


class ScoreHistoryPoint(BaseModel):
    date: date
    score: int | None = None
    coverage: int


class ScoreHistoryResponse(BaseModel):
    days: int
    points: list[ScoreHistoryPoint]
    recorded_dates: list[date] = Field(default_factory=list)
    average: float | None = None
    algo_version: str
