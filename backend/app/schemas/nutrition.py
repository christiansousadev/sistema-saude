from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Objective = Literal["cut", "maintain", "bulk"]
ActivityLevel = Literal["sedentary", "light", "moderate", "very_active", "extra_active"]
MealType = Literal["cafe_da_manha", "almoco", "jantar", "lanche"]
Sex = Literal["M", "F"]


class MetabolicInput(BaseModel):
    """Dados para o cálculo; o que faltar é buscado no perfil e na última medição."""

    objective: Objective = "maintain"
    activity_level: ActivityLevel = "light"
    sex: Sex | None = None
    age: int | None = Field(default=None, ge=10, le=110)
    weight_kg: float | None = Field(default=None, gt=20, le=400)


class MacroTarget(BaseModel):
    objective: Objective
    label: str
    kcal_target: int
    protein_g: int
    carbs_g: int
    fat_g: int


class MetabolicProfileResponse(BaseModel):
    weight_kg: float
    height_cm: float
    age: int
    sex: Sex
    activity_level: ActivityLevel
    bmr: int
    tdee: int
    targets: list[MacroTarget]


class NutritionGoalUpsert(MetabolicInput):
    """Sem macros explícitos a meta é calculada; com eles, vale o que o usuário digitou."""

    kcal_target: int | None = Field(default=None, ge=800, le=8000)
    protein_g: int | None = Field(default=None, ge=0, le=600)
    carbs_g: int | None = Field(default=None, ge=0, le=1200)
    fat_g: int | None = Field(default=None, ge=0, le=400)

    @model_validator(mode="after")
    def macros_all_or_none(self) -> "NutritionGoalUpsert":
        provided = [v is not None for v in (self.kcal_target, self.protein_g, self.carbs_g, self.fat_g)]
        if any(provided) and not all(provided):
            raise ValueError("informe kcal_target, protein_g, carbs_g e fat_g juntos, ou nenhum deles")
        return self

    @property
    def is_custom(self) -> bool:
        return self.kcal_target is not None


class NutritionGoalResponse(BaseModel):
    id: int
    objective: Objective
    activity_level: ActivityLevel
    kcal_target: int
    protein_g: int
    carbs_g: int
    fat_g: int
    is_custom: bool
    updated_at: datetime

    model_config = {"from_attributes": True}


class MacroTotals(BaseModel):
    kcal: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0


class MealBase(BaseModel):
    description: str = Field(min_length=1, max_length=255)
    meal_type: MealType = "lanche"
    # sem kcal, o valor é derivado dos macros (4/4/9)
    kcal: float | None = Field(default=None, ge=0, le=10000)
    protein_g: float = Field(default=0, ge=0, le=1000)
    carbs_g: float = Field(default=0, ge=0, le=2000)
    fat_g: float = Field(default=0, ge=0, le=1000)


from uuid import UUID


class MealCreate(MealBase):
    request_id: UUID | None = None
    favorite_name: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"\S")
    eaten_at: datetime | None = None
    # dia no fuso do usuário; sem ele vale a data do servidor
    local_date: date | None = None


class MealUpdate(BaseModel):
    description: str | None = Field(default=None, min_length=1, max_length=255)
    meal_type: MealType | None = None
    kcal: float | None = Field(default=None, ge=0, le=10000)
    protein_g: float | None = Field(default=None, ge=0, le=1000)
    carbs_g: float | None = Field(default=None, ge=0, le=2000)
    fat_g: float | None = Field(default=None, ge=0, le=1000)


class MealResponse(BaseModel):
    id: int
    eaten_at: datetime
    local_date: date
    meal_type: MealType
    description: str
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    favorite_id: int | None = None

    model_config = {"from_attributes": True}


class DailyMealsResponse(BaseModel):
    date: date
    items: list[MealResponse]
    totals: MacroTotals
    goal: NutritionGoalResponse | None = None
    # meta menos consumido; negativo quando passou da meta
    remaining: MacroTotals | None = None


class FavoriteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    meal_type: MealType = "lanche"
    kcal: float | None = Field(default=None, ge=0, le=10000)
    protein_g: float = Field(default=0, ge=0, le=1000)
    carbs_g: float = Field(default=0, ge=0, le=2000)
    fat_g: float = Field(default=0, ge=0, le=1000)


class FavoriteResponse(BaseModel):
    id: int
    name: str
    meal_type: MealType
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    use_count: int

    model_config = {"from_attributes": True}


class FavoriteLogRequest(BaseModel):
    local_date: date | None = None
    meal_type: MealType | None = None


class DaySummary(BaseModel):
    date: date
    totals: MacroTotals
    meals: int
    # dentro de mais ou menos 10% da meta calórica
    kcal_on_target: bool | None = None
    # ao menos 90% da meta de proteína
    protein_on_target: bool | None = None


class NutritionSummaryResponse(BaseModel):
    days: list[DaySummary]
    days_logged: int
    average_kcal: float
    average_protein_g: float
    adherent_days: int
    goal: NutritionGoalResponse | None = None
