from datetime import date

# fatores de atividade aplicados sobre a tmb para estimar o gasto total
ACTIVITY_FACTORS: dict[str, float] = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "very_active": 1.725,
    "extra_active": 1.9,
}

ACTIVITY_LABELS: dict[str, str] = {
    "sedentary": "Sedentário",
    "light": "Levemente ativo",
    "moderate": "Moderadamente ativo",
    "very_active": "Muito ativo",
    "extra_active": "Extremamente ativo",
}

# ajuste calórico por objetivo, o mesmo exibido na calculadora do painel
OBJECTIVE_KCAL_DELTA: dict[str, int] = {"cut": -400, "maintain": 0, "bulk": 300}

OBJECTIVE_LABELS: dict[str, str] = {
    "cut": "Emagrecimento",
    "maintain": "Manutenção",
    "bulk": "Hipertrofia",
}

# proteína padrão em g por kg: mais alta no déficit para preservar massa magra
PROTEIN_G_PER_KG: dict[str, float] = {"cut": 2.0, "maintain": 1.8, "bulk": 1.8}
FAT_G_PER_KG = 0.8
# gordura nunca abaixo de 20% das calorias
FAT_MIN_KCAL_SHARE = 0.20

KCAL_PER_G_PROTEIN = 4
KCAL_PER_G_CARBS = 4
KCAL_PER_G_FAT = 9

# piso de segurança para a meta calórica sugerida
MIN_KCAL_TARGET = 1200


# CALCULA A IDADE EM ANOS COMPLETOS NA DATA DE REFERENCIA
def age_from_birth_date(birth_date: date, today: date | None = None) -> int:
    reference = today or date.today()
    years = reference.year - birth_date.year
    if (reference.month, reference.day) < (birth_date.month, birth_date.day):
        years -= 1
    return max(0, years)


# CALCULA A TAXA METABOLICA BASAL PELA EQUACAO DE MIFFLIN-ST JEOR
def calculate_bmr(weight_kg: float, height_cm: float, age: int, sex: str) -> int:
    if sex not in ("M", "F"):
        raise ValueError("sexo deve ser M ou F")
    if weight_kg <= 0 or height_cm <= 0 or age < 0:
        raise ValueError("peso, altura e idade devem ser positivos")
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return round(base + (5 if sex == "M" else -161))


# ESTIMA O GASTO ENERGETICO TOTAL DIARIO A PARTIR DA TMB E DO NIVEL DE ATIVIDADE
def calculate_tdee(bmr: int, activity_level: str) -> int:
    if activity_level not in ACTIVITY_FACTORS:
        raise ValueError(f"nível de atividade inválido: {activity_level}")
    return round(bmr * ACTIVITY_FACTORS[activity_level])


# DEFINE A META CALORICA DO OBJETIVO, RESPEITANDO O PISO DE SEGURANCA
def kcal_target_for(tdee: int, objective: str) -> int:
    if objective not in OBJECTIVE_KCAL_DELTA:
        raise ValueError(f"objetivo inválido: {objective}")
    return max(MIN_KCAL_TARGET, tdee + OBJECTIVE_KCAL_DELTA[objective])


# DIVIDE A META CALORICA EM PROTEINA, GORDURA E CARBOIDRATO
def calculate_macros(
    kcal_target: int,
    weight_kg: float,
    objective: str = "maintain",
    protein_g_per_kg: float | None = None,
    fat_g_per_kg: float | None = None,
) -> dict[str, int]:
    if kcal_target <= 0 or weight_kg <= 0:
        raise ValueError("meta calórica e peso devem ser positivos")

    protein_ratio = protein_g_per_kg if protein_g_per_kg is not None else PROTEIN_G_PER_KG.get(objective, 1.8)
    fat_ratio = fat_g_per_kg if fat_g_per_kg is not None else FAT_G_PER_KG

    protein_g = protein_ratio * weight_kg
    fat_g = max(fat_ratio * weight_kg, kcal_target * FAT_MIN_KCAL_SHARE / KCAL_PER_G_FAT)

    # em metas muito baixas proteína e gordura podem estourar o total: reduz as duas na mesma proporção
    fixed_kcal = protein_g * KCAL_PER_G_PROTEIN + fat_g * KCAL_PER_G_FAT
    if fixed_kcal > kcal_target:
        scale = kcal_target / fixed_kcal
        protein_g *= scale
        fat_g *= scale

    protein = round(protein_g)
    fat = round(fat_g)
    # carboidrato fecha a conta sobre os gramas já arredondados, para o total bater com a meta
    remaining = kcal_target - protein * KCAL_PER_G_PROTEIN - fat * KCAL_PER_G_FAT
    carbs = max(0, round(remaining / KCAL_PER_G_CARBS))

    return {"protein_g": protein, "carbs_g": carbs, "fat_g": fat}


# SOMA AS CALORIAS DE UMA COMPOSICAO DE MACROS
def kcal_from_macros(protein_g: float, carbs_g: float, fat_g: float) -> float:
    return protein_g * KCAL_PER_G_PROTEIN + carbs_g * KCAL_PER_G_CARBS + fat_g * KCAL_PER_G_FAT


# MONTA O PERFIL METABOLICO COMPLETO COM AS METAS DOS TRES OBJETIVOS
def build_profile(
    weight_kg: float,
    height_cm: float,
    age: int,
    sex: str,
    activity_level: str,
) -> dict:
    bmr = calculate_bmr(weight_kg, height_cm, age, sex)
    tdee = calculate_tdee(bmr, activity_level)

    targets = []
    for objective in OBJECTIVE_KCAL_DELTA:
        kcal = kcal_target_for(tdee, objective)
        targets.append({
            "objective": objective,
            "label": OBJECTIVE_LABELS[objective],
            "kcal_target": kcal,
            **calculate_macros(kcal, weight_kg, objective),
        })

    return {
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "age": age,
        "sex": sex,
        "activity_level": activity_level,
        "bmr": bmr,
        "tdee": tdee,
        "targets": targets,
    }
