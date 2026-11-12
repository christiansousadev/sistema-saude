from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

SessionType = Literal["forca", "cardio", "mobilidade", "esporte"]
MuscleGroup = Literal["peito", "costas", "pernas", "ombros", "bracos", "core", "cardio", "outros"]


class ExerciseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    muscle_group: MuscleGroup = "outros"


class ExerciseResponse(BaseModel):
    id: int
    name: str
    muscle_group: MuscleGroup
    # false nos exercícios globais do catálogo padrão
    is_custom: bool


class WorkoutSetInput(BaseModel):
    """Aceita o id do exercício ou o nome; nome desconhecido vira exercício do usuário."""

    exercise_id: int | None = None
    exercise_name: str | None = Field(default=None, min_length=1, max_length=120)
    muscle_group: MuscleGroup | None = None
    # quantas séries iguais registrar com estes valores
    sets: int = Field(default=1, ge=1, le=20)
    reps: int | None = Field(default=None, ge=1, le=500)
    load_kg: float | None = Field(default=None, ge=0, le=1000)
    distance_m: float | None = Field(default=None, ge=0, le=500000)
    duration_s: int | None = Field(default=None, ge=0, le=86400)

    @model_validator(mode="after")
    def exercise_reference_required(self) -> "WorkoutSetInput":
        if self.exercise_id is None and not (self.exercise_name and self.exercise_name.strip()):
            raise ValueError("informe exercise_id ou exercise_name")
        return self


class WorkoutSessionCreate(BaseModel):
    performed_at: datetime | None = None
    # dia no fuso do usuário; sem ele vale a data do servidor
    local_date: date | None = None
    type: SessionType = "forca"
    duration_min: int | None = Field(default=None, ge=1, le=600)
    rpe: int | None = Field(default=None, ge=1, le=10)
    notes: str | None = Field(default=None, max_length=1000)
    sets: list[WorkoutSetInput] = Field(default_factory=list, max_length=60)


class WorkoutSetResponse(BaseModel):
    id: int
    exercise_id: int
    exercise_name: str
    muscle_group: str
    set_index: int
    reps: int | None = None
    load_kg: float | None = None
    distance_m: float | None = None
    duration_s: int | None = None


class WorkoutSessionResponse(BaseModel):
    id: int
    performed_at: datetime
    local_date: date
    type: SessionType
    duration_min: int | None = None
    rpe: int | None = None
    notes: str | None = None
    total_sets: int
    volume_kg: float
    sets: list[WorkoutSetResponse]


class WorkoutSessionListResponse(BaseModel):
    total: int
    items: list[WorkoutSessionResponse]


class WeeklyTraining(BaseModel):
    week_start: date
    sessions: int
    sets: int
    volume_kg: float
    duration_min: int
    weight_kg: float | None = None
    muscle_mass_kg: float | None = None
    delta_weight_kg: float | None = None
    delta_muscle_mass_kg: float | None = None


class MuscleGroupVolume(BaseModel):
    muscle_group: str
    label: str
    volume_kg: float
    sets: int


class TrainingSummaryResponse(BaseModel):
    weeks: list[WeeklyTraining]
    total_sessions: int
    total_volume_kg: float
    average_sessions_per_week: float
    by_muscle_group: list[MuscleGroupVolume]


class CorrelationMetric(BaseModel):
    paired_points: int
    coefficient: float | None = None
    enough_data: bool
    total_delta: float | None = None
    interpretation: str


class TrainingCorrelationResponse(BaseModel):
    weeks: list[WeeklyTraining]
    min_paired_weeks: int
    muscle_mass_kg: CorrelationMetric
    weight_kg: CorrelationMetric
    disclaimer: str
