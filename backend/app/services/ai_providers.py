"""Catálogo de destinos controlado pelo servidor e revisto a cada uso."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.config import settings


@dataclass(frozen=True)
class Provider:
    provider_id: str
    label: str
    base_url: str
    model_prefix: str
    accepts_images: bool = True
    local: bool = False


_CLOUD = (
    Provider("openai", "OpenAI", "https://api.openai.com/v1", "gpt-"),
    Provider("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-"),
    Provider("claude", "Claude", "https://api.anthropic.com/v1", "claude-"),
    Provider("grok", "Grok", "https://api.x.ai/v1", "grok-"),
    Provider("deepseek", "DeepSeek", "https://api.deepseek.com", "deepseek-", accepts_images=False),
)


def _operator_url(value: str, *, local: bool) -> str:
    value = value.strip().rstrip("/")
    parsed = urlsplit(value)
    if (not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or "\\" in value or ".." in parsed.path.split("/")
            or not re.fullmatch(r"[A-Za-z0-9.:/\[\]_-]+", value)
            or parsed.scheme not in ({"http", "https"} if local else {"https"})):
        raise ValueError("destino de IA inválido na configuração do servidor")
    return value


def available_providers() -> list[Provider]:
    remotes = {_operator_url(v, local=False) for v in settings.AI_ALLOWED_ORIGINS}
    local = {_operator_url(v, local=True) for v in settings.AI_LOCAL_ORIGINS}
    known = {p.base_url for p in _CLOUD}
    if local & (known | remotes):
        raise ValueError("destino de IA cadastrado como local e externo")
    result = [p for p in _CLOUD if not remotes or p.base_url in remotes]
    for url in sorted(remotes - known):
        result.append(Provider("custom", f"API compatível · {urlsplit(url).netloc}", url, ""))
    for url in sorted(local):
        result.append(Provider("local_llm", f"Servidor próprio · {urlsplit(url).netloc}", url, "", local=True))
    return result


def resolve_provider(provider_id: str | None, base_url: str | None, model_name: str | None) -> Provider:
    options = [p for p in available_providers() if p.provider_id == provider_id]
    if base_url:
        options = [p for p in options if p.base_url == base_url.rstrip("/")]
    if len(options) != 1 or (not base_url and provider_id in ("custom", "local_llm")):
        raise ValueError("selecione um provedor e endereço autorizados")
    provider = options[0]
    if not model_name or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,119}", model_name):
        raise ValueError("informe o identificador do modelo")
    if not model_name.startswith(provider.model_prefix) or model_name == provider.model_prefix:
        raise ValueError("o modelo não pertence ao provedor selecionado")
    return provider
