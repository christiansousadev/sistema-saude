# ── stage 1: compilação de dependências ──────────────────────────────────────
FROM python:3.12-slim-trixie AS builder

WORKDIR /build

COPY requirements.txt .

# usa as distribuições binárias das dependências fixadas
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --disable-pip-version-check --retries 5 --timeout 90 --prefix=/install -r requirements.txt


# ── stage 2: imagem de produção ───────────────────────────────────────────────
FROM python:3.12-slim-trixie AS runner

WORKDIR /app

# apenas as libs compartilhadas em runtime (sem -dev)
# tesseract-ocr + pacote de idioma pt habilitam o engine LOCAL a ler texto de imagem
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libjpeg62-turbo \
        libpng16-16t64 \
        libtiff6 \
        libwebp7 \
        libopenjp2-7 \
        libmagic1t64 \
        tesseract-ocr \
        tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*

# pacotes Python compilados no stage anterior
COPY --from=builder /install /usr/local

# usuário sem privilégios de root
RUN useradd --uid 1001 --no-create-home appuser \
    && mkdir -p /app/uploads \
    && chown -R appuser:appuser /app

# copia o código-fonte com ownership já correto
COPY --chown=appuser:appuser . .

USER appuser

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
