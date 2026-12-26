import enum
import secrets
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# json genérico com jsonb no postgres: mantém os testes em sqlite e a produção indexável
JSONVariant = JSON().with_variant(JSONB, "postgresql")


class EngineMode(str, enum.Enum):
    LOCAL = "local"
    LLM = "llm"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    height_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # sexo biológico (M ou F), usado em faixas de referência e na tmb
    sex: Mapped[str | None] = mapped_column(String(1), nullable=True)
    totp_secret: Mapped[str | None] = mapped_column(Text)
    pending_totp_secret: Mapped[str | None] = mapped_column(Text)
    pending_totp_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recovery_code_hash: Mapped[str | None] = mapped_column(String(64))
    session_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    api_configurations: Mapped[list["ApiConfiguration"]] = relationship(
        "ApiConfiguration", back_populates="user", cascade="all, delete-orphan"
    )
    physical_evolutions: Mapped[list["PhysicalEvolution"]] = relationship(
        "PhysicalEvolution", back_populates="user", cascade="all, delete-orphan"
    )
    clinical_tests: Mapped[list["ClinicalTest"]] = relationship(
        "ClinicalTest", back_populates="user", cascade="all, delete-orphan"
    )
    daily_habits: Mapped[list["DailyHabit"]] = relationship(
        "DailyHabit", back_populates="user", cascade="all, delete-orphan"
    )
    medications: Mapped[list["Medication"]] = relationship(
        "Medication", back_populates="user", cascade="all, delete-orphan"
    )
    doctor_shares: Mapped[list["DoctorShareToken"]] = relationship(
        "DoctorShareToken", back_populates="user", cascade="all, delete-orphan"
    )
    nutrition_goal: Mapped["NutritionGoal | None"] = relationship(
        "NutritionGoal", back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    meal_entries: Mapped[list["MealEntry"]] = relationship(
        "MealEntry", back_populates="user", cascade="all, delete-orphan"
    )
    meal_favorites: Mapped[list["MealFavorite"]] = relationship(
        "MealFavorite", back_populates="user", cascade="all, delete-orphan"
    )
    workout_sessions: Mapped[list["WorkoutSession"]] = relationship(
        "WorkoutSession", back_populates="user", cascade="all, delete-orphan"
    )
    health_scores: Mapped[list["HealthScoreSnapshot"]] = relationship(
        "HealthScoreSnapshot", cascade="all, delete-orphan"
    )


class ApiConfiguration(Base):
    __tablename__ = "api_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    engine_mode: Mapped[EngineMode] = mapped_column(
        Enum(EngineMode, name="enginemode"), nullable=False, default=EngineMode.LLM
    )
    # configurações antigas sem provedor exigem nova confirmação
    provider_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    api_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    clinical_system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    physical_system_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="api_configurations")

    __table_args__ = (
        Index("uq_api_configurations_active_user", user_id, unique=True,
              postgresql_where=is_active.is_(True), sqlite_where=is_active.is_(True)),
    )

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)


class PhysicalEvolution(Base):
    local_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    __tablename__ = "physical_evolutions"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_physical_request"),)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # índice em recorded_at para otimizar queries de ordenação (M-6)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    body_fat_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    muscle_mass_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    photo_back_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    photo_side_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    waist_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    hip_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    chest_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    arm_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    thigh_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    neck_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_analysis: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # campo updated_at adicionado (M-5)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="physical_evolutions")


class ClinicalTest(Base):
    __tablename__ = "clinical_tests"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_clinical_request"),)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # índice em recorded_at para otimizar queries de ordenação (M-6)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    # caminho do pdf/imagem original do exame
    file_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # dados extraídos via ia, estrutura livre por tipo de exame
    extracted_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # engine_mode usado na extração
    extraction_engine: Mapped[EngineMode | None] = mapped_column(
        Enum(EngineMode, name="enginemode"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # false até o usuário confirmar/inserir dados manualmente
    is_validated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # campo updated_at adicionado (M-5)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="clinical_tests")
    # resultados normalizados derivados de extracted_data, removidos junto com o exame
    results: Mapped[list["BiomarkerResult"]] = relationship(
        "BiomarkerResult", back_populates="clinical_test", cascade="all, delete-orphan"
    )


class BiomarkerCatalog(Base):
    __tablename__ = "biomarker_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # código canônico estável, ex: GLICEMIA_JEJUM
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    specialty: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    # nomes alternativos usados pelos laboratórios, já sem acento
    aliases: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    ref_min_male: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_max_male: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_min_female: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_max_female: Mapped[float | None] = mapped_column(Float, nullable=True)
    # higher_better, lower_better ou in_range
    polarity: Mapped[str] = mapped_column(String(20), default="in_range", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class BiomarkerResult(Base):
    __tablename__ = "biomarker_results"
    __table_args__ = (
        Index("ix_biomarker_results_user_analyte_date", "user_id", "analyte_code", "measured_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    clinical_test_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clinical_tests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # nulo quando o nome do laudo não casa com nenhum analito do catálogo
    analyte_code: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("biomarker_catalog.code"), nullable=True
    )
    raw_name: Mapped[str] = mapped_column(String(150), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    reference_range: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ref_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    clinical_test: Mapped["ClinicalTest"] = relationship("ClinicalTest", back_populates="results")


class RefreshToken(Base):
    """
    M-5a: Tabela de refresh tokens para rotation segura.

    Cada login gera um refresh token único de longa duração (7 dias).
    O access token tem duração curta (15 min).
    Após o uso, o resumo permanece revogado até expirar para detectar reuso.
    Tokens expirados são removidos por cleanup automático no startup.
    """
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # resumo do token opaco, nunca o valor apresentado pelo cliente
    token: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    # jti: identificador único da família de tokens (para rotação)
    family_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # ip e user-agent para auditoria
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # consumido na rotação ou encerrado pelo titular
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship("User")


class DailyHabit(Base):
    __tablename__ = "daily_habits"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_daily_habits_user_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    water_ml: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    water_goal_ml: Mapped[int] = mapped_column(Integer, default=2500, nullable=False)
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    # duração em minutos, fonte do vitality score; sleep_hours é mantido em sincronia
    sleep_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)
    energy_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    workout_done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="daily_habits")


class Medication(Base):
    __tablename__ = "medications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    dosage: Mapped[str] = mapped_column(String(100), nullable=False)
    frequency: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="medicamento", nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="medications")


class DoctorShareToken(Base):
    __tablename__ = "doctor_share_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    recipient_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pin_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    access_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="doctor_shares")


class NutritionGoal(Base):
    __tablename__ = "nutrition_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # uma meta vigente por usuário
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    # cut, maintain ou bulk
    objective: Mapped[str] = mapped_column(String(20), default="maintain", nullable=False)
    activity_level: Mapped[str] = mapped_column(String(20), default="light", nullable=False)
    kcal_target: Mapped[int] = mapped_column(Integer, nullable=False)
    protein_g: Mapped[int] = mapped_column(Integer, nullable=False)
    carbs_g: Mapped[int] = mapped_column(Integer, nullable=False)
    fat_g: Mapped[int] = mapped_column(Integer, nullable=False)
    # true quando o usuário digitou os macros em vez de aceitar o cálculo
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="nutrition_goal")


class MealFavorite(Base):
    __tablename__ = "meal_favorites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    meal_type: Mapped[str] = mapped_column(String(20), default="lanche", nullable=False)
    kcal: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    protein_g: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    carbs_g: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    fat_g: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    use_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="meal_favorites")


class MealEntry(Base):
    __tablename__ = "meal_entries"
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="uq_meal_request"),
        Index("ix_meal_entries_user_local_date", "user_id", "local_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    eaten_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # dia no fuso do usuário, para o diário não quebrar na virada de utc
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    meal_type: Mapped[str] = mapped_column(String(20), default="lanche", nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    kcal: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    protein_g: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    carbs_g: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    fat_g: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    favorite_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("meal_favorites.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship("User", back_populates="meal_entries")


class Exercise(Base):
    __tablename__ = "exercises"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_exercises_user_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # nulo nos exercícios globais do catálogo padrão
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    muscle_group: Mapped[str] = mapped_column(String(30), default="outros", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkoutSession(Base):
    __tablename__ = "workout_sessions"
    __table_args__ = (
        Index("ix_workout_sessions_user_local_date", "user_id", "local_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # dia no fuso do usuário, base do agrupamento semanal
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    # forca, cardio, mobilidade ou esporte
    type: Mapped[str] = mapped_column(String(20), default="forca", nullable=False)
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # esforço percebido de 1 a 10
    rpe: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship("User", back_populates="workout_sessions")
    sets: Mapped[list["WorkoutSet"]] = relationship(
        "WorkoutSet", back_populates="session", cascade="all, delete-orphan", order_by="WorkoutSet.set_index"
    )


class WorkoutSet(Base):
    __tablename__ = "workout_sets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workout_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exercise_id: Mapped[int] = mapped_column(Integer, ForeignKey("exercises.id"), nullable=False, index=True)
    set_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    load_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)

    session: Mapped["WorkoutSession"] = relationship("WorkoutSession", back_populates="sets")
    exercise: Mapped["Exercise"] = relationship("Exercise")


class HealthScoreSnapshot(Base):
    __tablename__ = "health_score_snapshots"
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_health_score_user_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # nulo quando nenhum pilar tinha dados no dia
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    coverage: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # decomposição por pilar, com as entradas usadas no cálculo
    components: Mapped[list] = mapped_column(JSONVariant, default=list, nullable=False)
    algo_version: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PendingJob(Base):
    __tablename__ = "pending_jobs"
    __table_args__ = (Index("ix_jobs_due", "available_at", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    target: Mapped[str] = mapped_column(String(512))
    provider_scope: Mapped[str | None] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WaterEvent(Base):
    __tablename__ = "water_events"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(Integer)
