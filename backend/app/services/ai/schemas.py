from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(None, max_length=64)
    allow_external_ai: bool = True


class AssistantEvidenceItem(BaseModel):
    label: str
    value: str
    source_tool: str
    agent_name: str
    note: Optional[str] = None


class AssistantRecommendationItem(BaseModel):
    title: str
    description: str
    severity: Literal["high", "medium", "low", "info"] = "info"
    action_route: Optional[str] = None
    estimated_impact: Optional[str] = None


class AssistantSuggestedAction(BaseModel):
    label: str
    route: str


class AssistantChartData(BaseModel):
    title: str
    chart_type: Literal["line"] = "line"
    x_key: str
    series: list[dict[str, str]]
    points: list[dict[str, Any]]


class GeminiSynthesisOutput(BaseModel):
    answer: str = Field(..., min_length=1, max_length=4000)
    recommendations: list[AssistantRecommendationItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    answer: str
    agents_used: list[str] = Field(default_factory=list)
    evidence: list[AssistantEvidenceItem] = Field(default_factory=list)
    recommendations: list[AssistantRecommendationItem] = Field(default_factory=list)
    suggested_actions: list[AssistantSuggestedAction] = Field(default_factory=list)
    chart_data: Optional[AssistantChartData] = None
    warnings: list[str] = Field(default_factory=list)
    data_as_of: str
    ai_provider_mode: Literal["gemini", "deterministic_fallback"] = "gemini"
    model_used: Optional[str] = None
    status: Literal["success", "insufficient_data", "gemini_unavailable", "blocked"] = "success"


class CreateConversationRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=160)


class ConversationSummary(BaseModel):
    id: str
    workspace_id: str
    title: str
    is_archived: bool
    created_at: str
    updated_at: str
    message_count: int = 0


class AssistantStatusResponse(BaseModel):
    configured: bool
    available: bool
    provider: str
    model: Optional[str] = None
    read_only: bool = True
    supported_workspaces: list[str]
    agents_count: int
    tools_count: int
    message: str
