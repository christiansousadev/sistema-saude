import logging
from typing import Any

from app.services.biomarker_catalog import (
    STATIC_INDEX,
    CatalogIndex,
    distance_to_range,
    interpret_marker,
    parse_numeric,
    unit_key,
)

logger = logging.getLogger("audit.clinical")

# variação percentual abaixo da qual o marcador é considerado estável
_STABLE_PCT = 3.0


# DEFINE A TENDENCIA PELA POLARIDADE DO ANALITO E PELA FAIXA DE REFERENCIA
def _classify_trend(
    previous: float,
    current: float,
    pct: float,
    polarity: str,
    bounds: tuple[float | None, float | None],
) -> str:
    if abs(pct) < _STABLE_PCT:
        return "estavel"

    if polarity == "higher_better":
        return "melhora" if pct > 0 else "piora"

    ref_min, ref_max = bounds
    if polarity == "in_range" and (ref_min is not None or ref_max is not None):
        # com faixa conhecida, melhora é aproximar da faixa e piora é afastar
        before = distance_to_range(previous, ref_min, ref_max)
        after = distance_to_range(current, ref_min, ref_max)
        if after < before:
            return "melhora"
        if after > before:
            return "piora"
        return "estavel"

    # lower_better, ou in_range sem faixa: queda é tratada como favorável
    return "melhora" if pct < 0 else "piora"


# COMPARA OS MARCADORES DO EXAME ATUAL COM O ANTERIOR PELO CODIGO DO ANALITO
def calculate_biomarker_trends(
    current_markers: list[dict[str, Any]],
    previous_markers: list[dict[str, Any]] | None,
    index: CatalogIndex | None = None,
    sex: str | None = None,
) -> list[dict[str, Any]]:
    """
    Retorna os marcadores enriquecidos com:
    - analyte_code: código canônico do catálogo, ou None quando não mapeado
    - delta_value: diferença absoluta (atual - anterior)
    - delta_pct: variação percentual
    - trend: 'melhora' | 'piora' | 'estavel' | 'novo'
    - alert: mensagem textual quando a variação é relevante
    """
    if not current_markers:
        return []

    catalog = index or STATIC_INDEX

    # o pareamento usa o código do analito, então "Glicose" e "Glicemia em Jejum" se encontram
    prev_map: dict[tuple[str, str], float] = {}
    for m in previous_markers or []:
        name = m.get("name")
        val = parse_numeric(m.get("value"))
        if name and val is not None:
            prev_map[(catalog.resolve(name) or name, unit_key(m.get("unit")))] = val

    enriched: list[dict[str, Any]] = []

    for marker in current_markers:
        marker = interpret_marker(marker, catalog, sex)
        name = marker.get("name", "")
        curr_val = parse_numeric(marker.get("value"))
        code = catalog.resolve(name)
        entry = catalog.get(code)

        item = {
            "name": name,
            "analyte_code": code,
            "value": marker.get("value"),
            "unit": marker.get("unit", ""),
            "reference_range": marker.get("reference_range"),
            "status": marker.get("status"),
            "classification_source": marker["classification_source"],
            "delta_value": None,
            "delta_pct": None,
            "trend": "novo",
            "alert": None,
        }

        unit = unit_key(marker.get("unit"))
        key = (code or name, unit)
        if curr_val is not None and entry and unit == unit_key(entry.unit) and key in prev_map:
            prev_val = prev_map[key]
            delta = round(curr_val - prev_val, 2)
            item["delta_value"] = delta

            if prev_val != 0:
                pct = round((delta / prev_val) * 100, 1)
                item["delta_pct"] = pct

                bounds = marker["ref_min"], marker["ref_max"]
                if marker.get("status") is None or bounds == (None, None):
                    enriched.append(item)
                    continue
                item["trend"] = _classify_trend(prev_val, curr_val, pct, entry.polarity, bounds)

                if abs(pct) >= 15.0 and item["trend"] == "piora":
                    item["alert"] = (
                        f"Aumento de {pct}% em relação ao exame anterior."
                        if pct > 0
                        else f"Queda de {abs(pct)}% em relação ao exame anterior."
                    )
                elif abs(pct) >= 20.0 and item["trend"] == "melhora":
                    item["alert"] = f"Evolução positiva: {abs(pct)}% de melhora em relação ao exame anterior."
            else:
                item["trend"] = "estavel"

        enriched.append(item)

    return enriched
