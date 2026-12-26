from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_history: list[ChatMessage] = Field(default_factory=list, max_length=6)


class AssistantResult(BaseModel):
    engine: Literal["llm", "local"] = "local"
    fallback_reason: str | None = None


class AssistantChatResponse(AssistantResult):
    reply: str
    context_used: dict[str, Any]
    disclaimer: str = (
        "Atenção: As respostas da assistente de saúde têm caráter puramente informativo e "
        "educacional, baseadas no histórico registrado. Nunca substitua orientações médicas profissionais."
    )
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExecutiveSummaryResponse(AssistantResult):
    summary_headline: str
    overall_status: Literal["otimo", "estavel", "atencao"]
    physical_insights: str
    clinical_insights: str
    habits_insights: str
    action_plan: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    disclaimer: str = (
        "Este resumo é gerado com base no seu histórico recente com caráter puramente informativo."
    )


class DoctorQuestionsResponse(AssistantResult):
    questions: list[str]
    abnormal_markers_found: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    disclaimer: str = (
        "Sugestões geradas com base nas suas alterações laboratoriais para auxiliar na sua consulta médica."
    )

