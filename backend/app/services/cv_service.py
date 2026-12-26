"""Leitura local de laudos com texto, páginas digitalizadas e imagens."""
import logging
import re
from math import ceil
from pathlib import Path
from time import monotonic

from PIL import Image, ImageOps

from app.config import settings

MAX_TEXT_CHARS = 100_000
OCR_SECONDS = 35
PDF_DPI = 170


logger = logging.getLogger("audit.cv_service")

# configurações de marcadores com nome de exibição e regex
_MARKERS_CONFIG = [
    {"name": "Glicemia em Jejum", "pattern": re.compile(r'(glicemia|glicose).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Colesterol Total", "pattern": re.compile(r'(colesterol\s*total).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Colesterol HDL", "pattern": re.compile(r'(hdl).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Colesterol LDL", "pattern": re.compile(r'(ldl).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Triglicerídeos", "pattern": re.compile(r'(triglicer[íi]deos|triglic[éèe]rides).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "TSH", "pattern": re.compile(r'(tsh|horm[oô]nio tireoestimulante).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "T4 Livre", "pattern": re.compile(r'(t4\s*livre|tiroxina\s*livre).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Creatinina", "pattern": re.compile(r'(creatinina).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Ureia", "pattern": re.compile(r'(ureia).*?(\d+[.,]?\d*)', re.IGNORECASE)},
    {"name": "Hemoglobina Glicada", "pattern": re.compile(r'(hba1c|hemoglobina\s*glicada).*?(\d+[.,]?\d*)', re.IGNORECASE)},
]


def check_size(width: int, height: int) -> None:
    if min(width, height) <= 0 or width * height > settings.MAX_IMAGE_PIXELS or max(width, height) > 12_000:
        raise ValueError("imagem fora do limite de resolução")


def _ocr(image: Image.Image, deadline: float) -> str:
    import pytesseract

    check_size(*image.size)
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    return pytesseract.image_to_string(image, lang="por", timeout=min(remaining, 12))


def _read_pdf_text(path: Path) -> str:
    import pdfplumber

    deadline = monotonic() + OCR_SECONDS
    output = []
    total = 0
    with pdfplumber.open(str(path)) as pdf:
        if not 0 < len(pdf.pages) <= settings.MAX_PDF_PAGES:
            raise ValueError("quantidade de páginas fora do limite")
        for page in pdf.pages:
            if monotonic() >= deadline:
                raise TimeoutError
            text = (page.extract_text() or "").strip()
            if not text:
                check_size(ceil(page.width * PDF_DPI / 72), ceil(page.height * PDF_DPI / 72))
                with page.to_image(resolution=PDF_DPI).original as image:
                    text = _ocr(image, deadline)
            total += len(text)
            if total > MAX_TEXT_CHARS:
                raise ValueError("documento acima do limite de leitura")
            output.append(text)
            page.close()
    return "\n".join(output)


def document_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return _read_pdf_text(path)
    with Image.open(path) as source:
        check_size(*source.size)
        with ImageOps.exif_transpose(source) as image:
            return _ocr(image, monotonic() + OCR_SECONDS)[:MAX_TEXT_CHARS]


def analyze_physical_photo(absolute_path: str) -> dict:
    with Image.open(absolute_path) as image:
        check_size(*image.size)
        metadata = {"width": image.width, "height": image.height, "format": image.format}
        image.verify()
    return {
        "engine": "local_cv",
        "status": "manual_review_required",
        "image_metadata": metadata,
        "summary": "Foto registrada. O modo local permite comparação visual e revisão manual.",
    }


def extract_clinical_document(absolute_path: str) -> dict:
    try:
        text = document_text(Path(absolute_path))
    except Exception as exc:
        logger.warning({"event": "ocr_manual_review", "type": type(exc).__name__})
        return {
            "engine": "local_cv", "status": "manual_review_required", "markers": [],
            "fallback_reason": "Não foi possível ler o arquivo dentro dos limites. Confira o original e preencha os resultados.",
        }

    markers: list[dict] = []
    for marker_cfg in _MARKERS_CONFIG:
        match = marker_cfg["pattern"].search(text)
        if match:
            markers.append({
                "name": marker_cfg["name"],
                "value": match.group(2).replace(",", "."),
                "unit": "",
                "reference_range": None,
                "status": None,
            })

    result = {
        "engine": "local_cv",
        "status": "extracted" if markers else "manual_review_required",
        "raw_text_length": len(text),
        "markers": markers,
    }
    if not markers:
        result["fallback_reason"] = "Nenhum marcador reconhecido. Confira o documento e informe os valores manualmente."
    return result
