"""Diagnostic endpoint reporting LLM provider configuration status without exposing secrets."""

from fastapi import APIRouter, Depends, Query

from app.api.v1.cases import get_llm_provider
from app.agent.provider import LLMProvider
from app.schemas.cases import ProviderStatusDTO
from app.schemas.common import ApiResponse, success_response

router = APIRouter(prefix="/provider", tags=["LLM Provider"])


@router.get(
    "/status",
    response_model=ApiResponse[ProviderStatusDTO],
    summary="Report LLM provider configuration and optional live availability without secrets",
)
def get_provider_status(
    verify_live: bool = Query(default=False),
    provider: LLMProvider = Depends(get_llm_provider),
) -> ApiResponse[ProviderStatusDTO]:
    status_obj = provider.check_availability(verify_live=verify_live)
    return success_response(
        ProviderStatusDTO(
            provider=status_obj.provider,
            model=status_obj.model,
            configured=status_obj.configured,
            available=status_obj.available,
            checked_live=status_obj.checked_live,
            supports_tool_calling=status_obj.supports_tool_calling,
            latency_ms=status_obj.latency_ms,
            error_code=status_obj.error_code,
            message=status_obj.message,
        )
    )
