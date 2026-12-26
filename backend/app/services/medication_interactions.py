from typing import Any

from app.services.biomarker_catalog import STATIC_INDEX, CatalogIndex, parse_numeric, unit_key


# ANALISA INTERACOES E CORRELACOES CLINICAS ENTRE MEDICAMENTOS E BIOMARCADORES
def analyze_medication_biomarker_interactions(
    markers: list[dict[str, Any]],
    medications: list[Any],
    index: CatalogIndex | None = None,
) -> list[dict[str, str]]:
    alerts: list[dict[str, str]] = []

    if not markers or not medications:
        return alerts

    catalog = index or STATIC_INDEX

    # normaliza nomes de medicamentos e suplementos ativos
    active_meds = [m for m in medications if getattr(m, "is_active", True)]
    med_names = [getattr(m, "name", "").lower() for m in active_meds]

    def has_med(*patterns: str) -> bool:
        return any(pattern in name for name in med_names for pattern in patterns)

    # indexa os marcadores pelo código do analito; o nome bruto fica como reserva
    by_code: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    for m in markers:
        name = m.get("name", "")
        code = m.get("analyte_code") or catalog.resolve(name)
        entry = catalog.get(code)
        if entry and "unit" in m and unit_key(m.get("unit")) != unit_key(entry.unit):
            continue
        if code:
            by_code.setdefault(code, m)
        by_name[name.lower()] = m

    def find_marker(*codes: str, aliases: tuple[str, ...] = ()) -> dict[str, Any] | None:
        for code in codes:
            if code in by_code:
                return by_code[code]
        for alias in aliases:
            for name, marker in by_name.items():
                if alias in name:
                    return marker
        return None

    # 1. creatina e creatinina
    if has_med("creatina"):
        creatinina = find_marker("CREATININA")
        if creatinina and creatinina.get("status") in ("alto", "normal"):
            alerts.append({
                "marker": creatinina.get("name", "Creatinina"),
                "medication": "Creatina",
                "severity": "info",
                "message": (
                    "O uso ativo de suplementacao com Creatina pode elevar fisiologicamente a creatinina "
                    "serica sem implicar perda de funcao renal. Notifique o medico para avaliacao por cistatina C caso necessario."
                ),
            })

    # 2. estatinas e enzimas hepaticas ou musculares
    if has_med("estatina", "atorvastatina", "sinvastatina", "rosuvastatina"):
        enzymes = [find_marker("CPK"), find_marker("AST"), find_marker("ALT")]
        if any(marker and marker.get("status") == "alto" for marker in enzymes):
            alerts.append({
                "marker": "CPK / Transaminases",
                "medication": "Estatina",
                "severity": "alerta",
                "message": (
                    "Enzimas hepaticas ou musculares elevadas em paciente utilizando estatina. "
                    "Recomenda-se acompanhamento clinico para afastar miopatia ou sobrecarga hepatica."
                ),
            })

    # 3. vitamina d suplementada e niveis sericos
    if has_med("vitamina d", "colecalciferol"):
        vit_d = find_marker("VITAMINA_D")
        num = parse_numeric(vit_d.get("value")) if vit_d else None
        if vit_d and num is not None and vit_d.get("status") == "alto" and unit_key(vit_d.get("unit")) == "ng/mL":
            alerts.append({
                "marker": vit_d.get("name", "Vitamina D"),
                "medication": "Suplemento de Vitamina D",
                "severity": "atencao",
                "message": (
                    f"Vitamina D serica em patamar elevado ({num} ng/mL) com suplementacao ativa. "
                    "Verifique com o medico a necessidade de reduzir a dose de manutencao para evitar hipercalcemia."
                ),
            })

    # 4. suplemento de ferro e ferritina
    if has_med("ferro", "sulfato ferroso"):
        ferritina = find_marker("FERRITINA")
        if ferritina and ferritina.get("status") == "alto":
            alerts.append({
                "marker": ferritina.get("name", "Ferritina"),
                "medication": "Suplemento de Ferro",
                "severity": "atencao",
                "message": (
                    "Ferritina elevada concomitantemente ao uso continuo de suplemento de ferro. "
                    "Monitorar niveis para prevenir acumulo ou sobrecarga tecidual de ferro."
                ),
            })

    # 5. levotiroxina e tsh
    if has_med("levotiroxina", "puran", "euthyrox"):
        tsh = find_marker("TSH")
        if tsh and tsh.get("status") in ("alto", "baixo"):
            alerts.append({
                "marker": tsh.get("name", "TSH"),
                "medication": "Levotiroxina",
                "severity": "alerta",
                "message": (
                    f"TSH fora da faixa ideal ({tsh.get('status')}) sob reposicao de hormonio tireoidiano. "
                    "Indica provavel necessidade de ajuste na dosagem pelo medico endocrinologista."
                ),
            })

    return alerts
