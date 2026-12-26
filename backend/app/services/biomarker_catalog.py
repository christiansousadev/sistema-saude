import logging
import math
from datetime import date, datetime, time, timezone
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import BiomarkerCatalog, BiomarkerResult, ClinicalTest

logger = logging.getLogger("audit.clinical")

# especialidades na ordem em que aparecem nas abas
SPECIALTIES: list[tuple[str, str]] = [
    ("hematologia", "Hematologia"),
    ("lipidico", "Lipídico"),
    ("metabolico", "Metabólico"),
    ("tireoide", "Tireoide"),
    ("hepatico", "Hepático"),
    ("renal", "Renal"),
    ("vitaminas", "Vitaminas e Minerais"),
    ("inflamatorio", "Inflamação e Músculo"),
    ("outros", "Outros"),
]
SPECIALTY_LABELS: dict[str, str] = dict(SPECIALTIES)
UNMAPPED_SPECIALTY = "outros"

POLARITIES = ("higher_better", "lower_better", "in_range")


# monta uma entrada do seed; faixas femininas herdam as masculinas quando omitidas
def _entry(
    code: str,
    name: str,
    specialty: str,
    unit: str,
    aliases: list[str],
    ref: tuple[float | None, float | None],
    polarity: str = "in_range",
    ref_female: tuple[float | None, float | None] | None = None,
) -> dict[str, Any]:
    female = ref_female if ref_female is not None else ref
    return {
        "code": code,
        "display_name": name,
        "specialty": specialty,
        "unit": unit,
        "aliases": aliases,
        "ref_min_male": ref[0],
        "ref_max_male": ref[1],
        "ref_min_female": female[0],
        "ref_max_female": female[1],
        "polarity": polarity,
    }


# faixas indicativas para adultos; a referência impressa no laudo sempre tem prioridade
CATALOG_SEED: list[dict[str, Any]] = [
    # hematologia
    _entry("HEMOGLOBINA", "Hemoglobina", "hematologia", "g/dL", ["hemoglobina", "hb"], (13.5, 17.5), ref_female=(12.0, 16.0)),
    _entry("HEMATOCRITO", "Hematócrito", "hematologia", "%", ["hematocrito", "ht"], (41.0, 53.0), ref_female=(36.0, 46.0)),
    _entry("HEMACIAS", "Hemácias", "hematologia", "milhões/mm³", ["hemacias", "eritrocitos"], (4.5, 5.9), ref_female=(4.0, 5.2)),
    _entry("LEUCOCITOS", "Leucócitos", "hematologia", "/mm³", ["leucocitos", "globulos brancos"], (4500.0, 11000.0)),
    _entry("PLAQUETAS", "Plaquetas", "hematologia", "/mm³", ["plaquetas"], (150000.0, 400000.0)),
    _entry("VCM", "VCM", "hematologia", "fL", ["vcm", "volume corpuscular medio"], (80.0, 100.0)),
    # lipídico
    _entry("COLESTEROL_TOTAL", "Colesterol Total", "lipidico", "mg/dL", ["colesterol total", "colesterol"], (None, 200.0), "lower_better"),
    _entry("HDL", "HDL", "lipidico", "mg/dL", ["hdl", "colesterol hdl", "hdl colesterol"], (40.0, None), "higher_better", ref_female=(50.0, None)),
    _entry("LDL", "LDL", "lipidico", "mg/dL", ["ldl", "colesterol ldl", "ldl colesterol"], (None, 130.0), "lower_better"),
    _entry("VLDL", "VLDL", "lipidico", "mg/dL", ["vldl", "colesterol vldl", "vldl colesterol"], (None, 30.0), "lower_better"),
    _entry("NAO_HDL", "Colesterol Não-HDL", "lipidico", "mg/dL", ["nao hdl", "colesterol nao hdl"], (None, 160.0), "lower_better"),
    _entry("TRIGLICERIDEOS", "Triglicerídeos", "lipidico", "mg/dL", ["triglicerideos", "triglicerides", "triglicerideo"], (None, 150.0), "lower_better"),
    # metabólico
    _entry("GLICEMIA_JEJUM", "Glicemia em Jejum", "metabolico", "mg/dL", ["glicemia em jejum", "glicemia de jejum", "glicose em jejum", "glicose de jejum", "glicemia", "glicose"], (70.0, 99.0)),
    _entry("GLICEMIA_MEDIA", "Glicemia Média Estimada", "metabolico", "mg/dL", ["glicemia media estimada", "glicemia media", "glicose media estimada"], (None, 117.0), "lower_better"),
    _entry("HBA1C", "HbA1c", "metabolico", "%", ["hba1c", "a1c", "hemoglobina glicada", "hemoglobina glicosilada"], (None, 5.7), "lower_better"),
    _entry("INSULINA", "Insulina", "metabolico", "µUI/mL", ["insulina"], (2.0, 25.0)),
    _entry("ACIDO_URICO", "Ácido Úrico", "metabolico", "mg/dL", ["acido urico"], (3.4, 7.0), ref_female=(2.4, 6.0)),
    # tireoide
    _entry("TSH", "TSH", "tireoide", "mUI/L", ["tsh", "hormonio tireoestimulante"], (0.4, 4.0)),
    _entry("T4_LIVRE", "T4 Livre", "tireoide", "ng/dL", ["t4 livre", "t4l", "tiroxina livre"], (0.8, 1.9)),
    _entry("T3_LIVRE", "T3 Livre", "tireoide", "pg/mL", ["t3 livre", "t3l"], (2.3, 4.2)),
    # hepático
    _entry("AST", "TGO (AST)", "hepatico", "U/L", ["tgo", "ast", "aspartato aminotransferase"], (None, 40.0), "lower_better"),
    _entry("ALT", "TGP (ALT)", "hepatico", "U/L", ["tgp", "alt", "alanina aminotransferase"], (None, 40.0), "lower_better"),
    _entry("GGT", "Gama GT", "hepatico", "U/L", ["gama gt", "ggt", "gama glutamil transferase", "gama glutamiltransferase"], (None, 60.0), "lower_better", ref_female=(None, 40.0)),
    _entry("BILIRRUBINA_TOTAL", "Bilirrubina Total", "hepatico", "mg/dL", ["bilirrubina total", "bilirrubina"], (None, 1.2), "lower_better"),
    _entry("FOSFATASE_ALCALINA", "Fosfatase Alcalina", "hepatico", "U/L", ["fosfatase alcalina"], (40.0, 130.0)),
    # renal
    _entry("CREATININA", "Creatinina", "renal", "mg/dL", ["creatinina"], (0.7, 1.2), ref_female=(0.5, 1.0)),
    _entry("UREIA", "Ureia", "renal", "mg/dL", ["ureia"], (20.0, 50.0)),
    _entry("EGFR", "TFG Estimada", "renal", "mL/min/1,73m²", ["tfg", "egfr", "taxa de filtracao glomerular"], (90.0, None), "higher_better"),
    # vitaminas e minerais
    _entry("VITAMINA_D", "Vitamina D", "vitaminas", "ng/mL", ["vitamina d", "25 hidroxi", "25 hidroxivitamina d", "25 oh vitamina d", "calcidiol"], (30.0, 100.0)),
    _entry("VITAMINA_B12", "Vitamina B12", "vitaminas", "pg/mL", ["vitamina b12", "b12", "cobalamina"], (200.0, 900.0)),
    _entry("FERRITINA", "Ferritina", "vitaminas", "ng/mL", ["ferritina"], (30.0, 400.0), ref_female=(15.0, 150.0)),
    _entry("FERRO_SERICO", "Ferro Sérico", "vitaminas", "µg/dL", ["ferro serico", "ferro"], (60.0, 170.0)),
    _entry("CALCIO", "Cálcio", "vitaminas", "mg/dL", ["calcio"], (8.5, 10.5)),
    # inflamação e músculo
    _entry("PCR", "PCR", "inflamatorio", "mg/L", ["pcr", "proteina c reativa"], (None, 10.0), "lower_better"),
    _entry("CPK", "CPK", "inflamatorio", "U/L", ["cpk", "ck", "creatina quinase", "creatinoquinase", "creatinofosfoquinase"], (None, 190.0), "lower_better", ref_female=(None, 170.0)),
]


# NORMALIZA NOME DE ANALITO: SEM ACENTO, SEM CAIXA E SEM PONTUACAO
def normalize_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFD", name.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", stripped).strip()


# ACEITA APENAS VALORES EXATOS NAS SERIES NUMERICAS
def parse_numeric(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(str(value).strip().replace(",", "."))
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def unit_key(unit: str | None) -> str:
    # a caixa de prefixos como m e M pode alterar a ordem de grandeza
    normalized = unicodedata.normalize("NFKC", unit or "").strip()
    return re.sub(r"\s+", "", normalized).replace("dl", "dL").replace("ml", "mL")


def measured_at(test: ClinicalTest) -> datetime:
    data = test.extracted_data
    if isinstance(data, dict) and data.get("exam_date"):
        try:
            return datetime.combine(date.fromisoformat(data["exam_date"]), time(12), tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pass
    stamp = test.recorded_at
    return stamp.astimezone(timezone.utc) if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


# PARSEIA A FAIXA DE REFERENCIA TEXTUAL DO LAUDO EM MINIMO E MAXIMO
def parse_reference_range(text: str | None) -> tuple[float | None, float | None]:
    if not text or not isinstance(text, str):
        return None, None
    # faixas compostas por sexo, idade ou perfil exigem revisão
    if re.search(r"\b(?:h|m|f|masculino|feminino|homens|mulheres)\s*:", text, re.I):
        return None, None
    # ponto só é separador de milhar quando seguido de exatamente três dígitos
    clean = re.sub(r"\.(?=\d{3}(\D|$))", "", text).replace(",", ".")
    number = r"(\d+(?:\.\d+)?)"

    match = re.fullmatch(rf"{number}\s*(?:[-–]|a)\s*{number}", clean.strip())
    if match and float(match.group(1)) <= float(match.group(2)):
        return float(match.group(1)), float(match.group(2))

    match = re.fullmatch(rf"(?:[<≤]=?|até)\s*{number}", clean.strip(), re.IGNORECASE)
    if match:
        return None, float(match.group(1))

    match = re.fullmatch(rf"(?:[>≥]=?|acima de)\s*{number}", clean.strip(), re.IGNORECASE)
    if match:
        return float(match.group(1)), None

    return None, None


# DISTANCIA DE UM VALOR ATE A FAIXA, ZERO QUANDO ESTA DENTRO
def distance_to_range(value: float, ref_min: float | None, ref_max: float | None) -> float:
    if ref_min is not None and value < ref_min:
        return ref_min - value
    if ref_max is not None and value > ref_max:
        return value - ref_max
    return 0.0


# CLASSIFICA O VALOR CONTRA A FAIXA NO VOCABULARIO DO LAUDO
def status_from_range(value: float, ref_min: float | None, ref_max: float | None) -> str | None:
    if ref_min is None and ref_max is None:
        return None
    if ref_min is not None and value < ref_min:
        return "baixo"
    if ref_max is not None and value > ref_max:
        return "alto"
    return "normal"


@dataclass
class CatalogEntry:
    code: str
    display_name: str
    specialty: str
    unit: str
    aliases: list[str]
    ref_min_male: float | None
    ref_max_male: float | None
    ref_min_female: float | None
    ref_max_female: float | None
    polarity: str

    # RESOLVE A FAIXA PELO SEXO; SEM SEXO INFORMADO USA A UNIAO DAS DUAS
    def reference_for(self, sex: str | None) -> tuple[float | None, float | None]:
        if sex == "M":
            return self.ref_min_male, self.ref_max_male
        if sex == "F":
            return self.ref_min_female, self.ref_max_female
        mins = [v for v in (self.ref_min_male, self.ref_min_female) if v is not None]
        maxs = [v for v in (self.ref_max_male, self.ref_max_female) if v is not None]
        return (min(mins) if mins else None, max(maxs) if maxs else None)


@dataclass
class CatalogIndex:
    entries: dict[str, CatalogEntry] = field(default_factory=dict)
    # aliases normalizados do mais longo para o mais curto, para o mais específico vencer
    _patterns: list[tuple[re.Pattern[str], str]] = field(default_factory=list)

    @classmethod
    def build(cls, rows: list[dict[str, Any]]) -> "CatalogIndex":
        index = cls()
        pairs: list[tuple[str, str]] = []
        for row in rows:
            entry = CatalogEntry(
                code=row["code"],
                display_name=row["display_name"],
                specialty=row["specialty"],
                unit=row.get("unit") or "",
                aliases=list(row.get("aliases") or []),
                ref_min_male=row.get("ref_min_male"),
                ref_max_male=row.get("ref_max_male"),
                ref_min_female=row.get("ref_min_female"),
                ref_max_female=row.get("ref_max_female"),
                polarity=row.get("polarity") or "in_range",
            )
            index.entries[entry.code] = entry
            names = {normalize_name(entry.display_name), *(normalize_name(a) for a in entry.aliases)}
            pairs.extend((alias, entry.code) for alias in names if alias)

        pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
        index._patterns = [
            (re.compile(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"), code) for alias, code in pairs
        ]
        return index

    # RESOLVE O NOME BRUTO DO LAUDO PARA O CODIGO CANONICO DO ANALITO
    def resolve(self, raw_name: str | None) -> str | None:
        if not raw_name or not isinstance(raw_name, str):
            return None
        normalized = normalize_name(raw_name)
        if not normalized:
            return None
        for pattern, code in self._patterns:
            if pattern.search(normalized):
                return code
        return None

    def get(self, code: str | None) -> CatalogEntry | None:
        return self.entries.get(code) if code else None


# índice em memória a partir do seed, usado por serviços que não têm sessão de banco
STATIC_INDEX = CatalogIndex.build(CATALOG_SEED)


# INSERE OU ATUALIZA O CATALOGO A PARTIR DO SEED, SEM DUPLICAR
def seed_catalog(db: Session) -> dict[str, int]:
    try:
        existing = {row.code: row for row in db.query(BiomarkerCatalog).all()}
        created = 0
        updated = 0

        for order, data in enumerate(CATALOG_SEED):
            row = existing.get(data["code"])
            if row is None:
                db.add(BiomarkerCatalog(sort_order=order, **data))
                created += 1
                continue

            changed = False
            for key, value in {**data, "sort_order": order}.items():
                if getattr(row, key) != value:
                    setattr(row, key, value)
                    changed = True
            updated += int(changed)

        db.commit()
        logger.info({"event": "biomarker_catalog_seeded", "created": created, "updated": updated})
        return {"created": created, "updated": updated}
    except Exception as exc:
        db.rollback()
        logger.error({"event": "biomarker_catalog_seed_error", "error": str(exc)})
        raise


# CARREGA O INDICE DO BANCO, SEMEANDO O CATALOGO QUANDO A TABELA ESTA VAZIA
def load_index(db: Session) -> CatalogIndex:
    rows = db.query(BiomarkerCatalog).order_by(BiomarkerCatalog.sort_order).all()
    if not rows:
        seed_catalog(db)
        rows = db.query(BiomarkerCatalog).order_by(BiomarkerCatalog.sort_order).all()

    return CatalogIndex.build([
        {
            "code": r.code,
            "display_name": r.display_name,
            "specialty": r.specialty,
            "unit": r.unit,
            "aliases": r.aliases,
            "ref_min_male": r.ref_min_male,
            "ref_max_male": r.ref_max_male,
            "ref_min_female": r.ref_min_female,
            "ref_max_female": r.ref_max_female,
            "polarity": r.polarity,
        }
        for r in rows
    ])


def _markers_of(test: ClinicalTest) -> list[dict[str, Any]]:
    data = test.extracted_data
    if not isinstance(data, dict):
        return []
    markers = data.get("markers")
    if not isinstance(markers, list):
        return []
    return [m for m in markers if isinstance(m, dict)]


NORMALIZATION_VERSION = 2


# RESOLVE A ORIGEM DA CLASSIFICACAO SEM CONVERTER UNIDADES
def interpret_marker(marker: dict, index: CatalogIndex = STATIC_INDEX, sex: str | None = None) -> dict:
    name = marker.get("name")
    code = index.resolve(name)
    entry = index.get(code)
    unit = str(marker.get("unit") or "").strip()
    raw_ref = marker.get("reference_range")
    ref = raw_ref.strip() if isinstance(raw_ref, str) and raw_ref.strip() else None
    value = parse_numeric(marker.get("value"))
    compatible = bool(entry and unit and unit_key(unit) == unit_key(entry.unit))
    lower, upper = parse_reference_range(ref)
    source = "range"
    if not ref and compatible:
        lower, upper = entry.reference_for(sex)
        source = "catalog"

    status = marker.get("status")
    if status in ("normal", "alto", "baixo") and marker.get("classification_source") in (None, "report"):
        source = "report"
    elif value is None or (lower is None and upper is None):
        status, source = None, "unknown"
    else:
        status = status_from_range(value, lower, upper)
        if ref and ref.startswith("<") and "=" not in ref and value == upper:
            status = "alto"
        if ref and ref.startswith(">") and "=" not in ref and value == lower:
            status = "baixo"

    return {
        **marker, "analyte_code": code, "unit": unit, "status": status,
        "ref_min": lower, "ref_max": upper, "classification_source": source,
    }


# REGRAVA DADOS DERIVADOS NA MESMA TRANSACAO DA REVISAO
def sync_results_for_test(
    db: Session,
    test: ClinicalTest,
    index: CatalogIndex,
    sex: str | None = None,
) -> int:
    test.results.clear()
    db.flush()
    if not test.is_validated:
        return 0

    when = measured_at(test)
    for raw in _markers_of(test):
        name = raw.get("name")
        value = parse_numeric(raw.get("value"))
        if not isinstance(name, str) or not name.strip() or value is None:
            continue
        item = interpret_marker(raw, index, sex)
        ref = item.get("reference_range")
        test.results.append(BiomarkerResult(
            user_id=test.user_id,
            analyte_code=item["analyte_code"],
            raw_name=name.strip()[:150],
            value=value,
            unit=item["unit"][:40],
            reference_range=ref[:120] if isinstance(ref, str) else None,
            ref_min=item["ref_min"],
            ref_max=item["ref_max"],
            status=item["status"],
            measured_at=when,
        ))
    if isinstance(test.extracted_data, dict):
        test.extracted_data = {
            **test.extracted_data,
            "_normalized": {"version": NORMALIZATION_VERSION, "sex": sex, "count": len(test.results)},
        }
    return len(test.results)


# SINCRONIZA EXAMES ANTIGOS, INCOMPLETOS OU COM REFERENCIAS DESATUALIZADAS
def ensure_user_results_synced(db: Session, user_id: int, index: CatalogIndex, sex: str | None = None) -> int:
    from sqlalchemy import func, or_

    count = (
        db.query(func.count(BiomarkerResult.id))
        .filter(BiomarkerResult.clinical_test_id == ClinicalTest.id, BiomarkerResult.user_id == user_id)
        .correlate(ClinicalTest).scalar_subquery()
    )
    metadata = ClinicalTest.extracted_data["_normalized"]
    query = db.query(ClinicalTest).filter(
        ClinicalTest.user_id == user_id,
        ClinicalTest.is_validated.is_(True),
        ClinicalTest.extracted_data.isnot(None),
        or_(
            metadata["version"].as_integer().is_distinct_from(NORMALIZATION_VERSION),
            metadata["sex"].as_string().is_distinct_from(sex),
            metadata["count"].as_integer().is_distinct_from(count),
        ),
    )
    try:
        pending = query.with_for_update().all()
        if not pending:
            return 0
        total = sum(sync_results_for_test(db, test, index, sex) for test in pending)
        db.commit()
        logger.info({"event": "biomarker_results_backfilled", "user_id": user_id,
                     "tests": len(pending), "results": total})
        return total
    except Exception as exc:
        db.rollback()
        logger.error({"event": "biomarker_results_backfill_error", "user_id": user_id, "error": type(exc).__name__})
        raise


# ATUALIZA HISTÓRICOS EM LOTES FORA DO PROCESSO DE INICIALIZAÇÃO
def backfill_all(db: Session, batch_size: int = 100) -> dict[str, int]:
    from app.db.models import User

    if not 1 <= batch_size <= 1000:
        raise ValueError("tamanho do lote inválido")
    index = load_index(db)
    total = processed = cursor = 0
    while True:
        users = (db.query(User.id, User.sex).filter(User.id > cursor)
                 .order_by(User.id).limit(batch_size).all())
        if not users:
            break
        for user_id, sex in users:
            total += ensure_user_results_synced(db, user_id, index, sex)
            cursor = user_id
            processed += 1
        db.commit()
        logger.info({"event": "catalog_batch", "count": len(users)})
    return {"users": processed, "results": total}


if __name__ == "__main__":
    # uso: python -m app.services.biomarker_catalog
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        print({"seed": seed_catalog(session), "backfill": backfill_all(session)})
    finally:
        session.close()
