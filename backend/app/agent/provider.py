"""Configurable LLM provider abstraction with Gemini implementation and test fake."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)


class ProviderError(AppError):
    """Base error raised by LLM provider implementations."""

    def __init__(
        self,
        message: str,
        code: str = "PROVIDER_ERROR",
        status_code: int = 502,
        retryable: bool = False,
        details: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status_code,
            details=details,
        )
        self.retryable = retryable


class ProviderNotConfiguredError(ProviderError):
    """Raised when required provider credentials are missing or placeholders."""

    def __init__(self, message: str = "LLM provider API key is not configured") -> None:
        super().__init__(
            message=message,
            code="PROVIDER_NOT_CONFIGURED",
            status_code=503,
            retryable=False,
        )


class ProviderAuthError(ProviderError):
    """Raised when provider rejects authentication credentials."""

    def __init__(self, message: str = "LLM provider authentication failed") -> None:
        super().__init__(
            message=message,
            code="PROVIDER_AUTH_ERROR",
            status_code=502,
            retryable=False,
        )


class ProviderRateLimitError(ProviderError):
    """Raised when provider rate limits or quota are exceeded."""

    def __init__(self, message: str = "LLM provider rate limit exceeded") -> None:
        super().__init__(
            message=message,
            code="PROVIDER_RATE_LIMITED",
            status_code=429,
            retryable=True,
        )


class ProviderTimeoutError(ProviderError):
    """Raised when provider request times out."""

    def __init__(self, message: str = "LLM provider request timed out") -> None:
        super().__init__(
            message=message,
            code="PROVIDER_TIMEOUT",
            status_code=504,
            retryable=True,
        )


class ProviderModelUnavailableError(ProviderError):
    """Raised when configured model is unavailable or unsupported."""

    def __init__(self, model: str, detail: str | None = None) -> None:
        msg = f"Configured model '{model}' is unavailable"
        if detail:
            msg = f"{msg}: {detail}"
        super().__init__(
            message=msg,
            code="PROVIDER_MODEL_UNAVAILABLE",
            status_code=502,
            retryable=False,
        )


class ProviderInvalidResponseError(ProviderError):
    """Raised when provider returns malformed, empty, or invalid output."""

    def __init__(self, message: str = "LLM provider returned an invalid response") -> None:
        super().__init__(
            message=message,
            code="PROVIDER_INVALID_RESPONSE",
            status_code=502,
            retryable=False,
        )


class ProviderUnavailableError(ProviderError):
    """Raised on transient network or upstream 5xx outage."""

    def __init__(self, message: str = "LLM provider is currently unavailable") -> None:
        super().__init__(
            message=message,
            code="PROVIDER_UNAVAILABLE",
            status_code=503,
            retryable=True,
        )


class ToolSpec(BaseModel):
    """Provider-agnostic tool declaration schema."""

    name: str
    description: str
    parameters_schema: dict[str, Any]


class ToolCallRequest(BaseModel):
    """Validated request from the model to execute a named tool."""

    call_id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolCallResultPayload(BaseModel):
    """Result returned back to the model for a prior tool call."""

    call_id: str
    name: str
    output: dict[str, Any]


class ProviderMessage(BaseModel):
    """Canonical multi-turn message exchanged with an LLM provider."""

    role: Literal["user", "model", "tool"]
    text: str | None = None
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    tool_results: list[ToolCallResultPayload] = Field(default_factory=list)
    raw_provider_payload: dict[str, Any] | None = None


class ProviderResponse(BaseModel):
    """Canonical response returned by an LLM provider turn."""

    text: str | None = None
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float = 0.0
    finish_reason: str | None = None
    raw_provider_payload: dict[str, Any] | None = None


@dataclass
class ProviderHealthStatus:
    """Diagnostic status of the configured LLM provider (never includes secrets)."""

    provider: str
    model: str
    configured: bool
    available: bool
    checked_live: bool
    supports_tool_calling: bool
    latency_ms: float | None = None
    error_code: str | None = None
    message: str = ""
    available_models_sample: list[str] = field(default_factory=list)


class LLMProvider(ABC):
    """Abstract interface decoupling orchestration from specific LLM vendors."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[ProviderMessage],
        tools: list[ToolSpec],
    ) -> ProviderResponse:
        """Execute a single model turn and return text and/or tool calls."""

    @abstractmethod
    def check_availability(self, *, verify_live: bool = False) -> ProviderHealthStatus:
        """Inspect configuration and optionally verify live model availability."""


def _is_placeholder_key(api_key: str | None) -> bool:
    if not api_key:
        return True
    cleaned = api_key.strip()
    if not cleaned:
        return True
    lowered = cleaned.lower()
    return (
        "your_" in lowered
        or "placeholder" in lowered
        or "example" in lowered
        or lowered == "changeme"
    )


def _sanitize_json_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip Pydantic JSON schema keywords unsupported by Gemini FunctionDeclaration."""
    defs = schema.get("$defs", {})

    def _clean(node: Any) -> Any:
        if isinstance(node, list):
            return [_clean(item) for item in node]
        if not isinstance(node, dict):
            return node

        if "$ref" in node:
            ref_name = str(node["$ref"]).split("/")[-1]
            if ref_name in defs:
                return _clean(defs[ref_name])

        if "anyOf" in node:
            variants = [v for v in node["anyOf"] if v.get("type") != "null"]
            if variants:
                merged = dict(variants[0])
                for key in ("description", "default"):
                    if key in node and key not in merged:
                        merged[key] = node[key]
                return _clean(merged)

        cleaned: dict[str, Any] = {}
        skip_keys = {"$defs", "$schema", "title", "additionalProperties", "default"}
        for key, value in node.items():
            if key in skip_keys:
                continue
            if key == "properties" and isinstance(value, dict):
                cleaned[key] = {k: _clean(v) for k, v in value.items()}
            elif key == "items":
                cleaned[key] = _clean(value)
            else:
                cleaned[key] = _clean(value)
        return cleaned

    result = _clean(schema)
    if not isinstance(result, dict):
        return {"type": "object", "properties": {}}
    if "type" not in result:
        result["type"] = "object"
    return result


class GeminiProvider(LLMProvider):
    """Google Gen AI SDK provider implementation with retries, timeout, and telemetry."""

    def __init__(self, settings: Settings) -> None:
        self.provider_name = "gemini"
        self.model_name = settings.gemini_model
        self._api_key = (settings.gemini_api_key or "").strip()
        self._timeout_seconds = settings.llm_timeout_seconds
        self._max_retries = settings.llm_max_retries
        self._backoff_seconds = settings.llm_retry_backoff_seconds

    def _build_client(self) -> Any:
        if _is_placeholder_key(self._api_key):
            raise ProviderNotConfiguredError(
                "GEMINI_API_KEY is missing or still set to a placeholder value"
            )
        from google import genai
        from google.genai import types

        timeout_ms = max(1000, int(self._timeout_seconds * 1000))
        return genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

    def _classify_exception(self, exc: Exception) -> ProviderError:
        """Map SDK/HTTP exceptions to typed ProviderErrors without leaking secrets."""
        if isinstance(exc, ProviderError):
            return exc

        msg = str(exc)
        lowered = msg.lower()
        status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)

        if isinstance(exc, TimeoutError) or "timed out" in lowered or "timeout" in lowered:
            return ProviderTimeoutError(
                f"Gemini request timed out after {self._timeout_seconds}s"
            )
        if status_code in (401, 403) or "api key not valid" in lowered or "permission_denied" in lowered or "unauthorized" in lowered:
            return ProviderAuthError("Gemini API authentication failed (check GEMINI_API_KEY)")
        if status_code == 429 or "resource_exhausted" in lowered or "rate limit" in lowered or "quota" in lowered:
            return ProviderRateLimitError("Gemini API rate limit or quota exceeded")
        if status_code == 400 or "invalid_argument" in lowered:
            return ProviderError(
                message=f"Gemini rejected request payload: {msg[:300]}",
                code="PROVIDER_BAD_REQUEST",
                status_code=502,
                retryable=False,
            )
        if status_code == 404 or "not found" in lowered or "is not supported for generatecontent" in lowered:
            return ProviderModelUnavailableError(self.model_name, "Model not found or unsupported")
        if status_code in (500, 502, 503, 504) or "unavailable" in lowered or "connection" in lowered:
            return ProviderUnavailableError("Gemini upstream service temporarily unavailable")
        return ProviderUnavailableError(f"Gemini provider call failed: {type(exc).__name__}")

    def _convert_messages(self, messages: list[ProviderMessage]) -> list[Any]:
        from google.genai import types

        contents: list[Any] = []
        for msg in messages:
            parts: list[Any] = []
            if msg.role == "user":
                if msg.text:
                    parts.append(types.Part.from_text(text=msg.text))
                contents.append(types.Content(role="user", parts=parts))
            elif msg.role == "model":
                if msg.raw_provider_payload is not None:
                    contents.append(types.Content.model_validate(msg.raw_provider_payload))
                else:
                    if msg.text:
                        parts.append(types.Part.from_text(text=msg.text))
                    for tc in msg.tool_calls:
                        parts.append(
                            types.Part.from_function_call(
                                name=tc.name,
                                args=tc.arguments,
                            )
                        )
                    if parts:
                        contents.append(types.Content(role="model", parts=parts))
            elif msg.role == "tool":
                for tr in msg.tool_results:
                    parts.append(
                        types.Part.from_function_response(
                            name=tr.name,
                            response=tr.output,
                        )
                    )
                if parts:
                    contents.append(types.Content(role="user", parts=parts))
        return contents

    def _convert_tools(self, tools: list[ToolSpec]) -> list[Any]:
        from google.genai import types

        if not tools:
            return []
        declarations = [
            types.FunctionDeclaration(
                name=tool.name,
                description=tool.description,
                parameters=_sanitize_json_schema_for_gemini(tool.parameters_schema),
            )
            for tool in tools
        ]
        return [types.Tool(function_declarations=declarations)]

    def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[ProviderMessage],
        tools: list[ToolSpec],
    ) -> ProviderResponse:
        from google.genai import types

        client = self._build_client()
        contents = self._convert_messages(messages)
        gemini_tools = self._convert_tools(tools)

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=gemini_tools if gemini_tools else None,
            temperature=0.2,
        )

        last_error: ProviderError | None = None
        for attempt in range(self._max_retries + 1):
            start = time.perf_counter()
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=contents,
                    config=config,
                )
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                return self._parse_response(response, latency_ms)
            except Exception as exc:
                mapped = self._classify_exception(exc)
                last_error = mapped
                logger.warning(
                    "Gemini generate_content attempt failed",
                    extra={
                        "extra_fields": {
                            "attempt": attempt + 1,
                            "max_attempts": self._max_retries + 1,
                            "error_code": mapped.code,
                            "retryable": mapped.retryable,
                            "model": self.model_name,
                        }
                    },
                )
                if not mapped.retryable or attempt >= self._max_retries:
                    raise mapped from exc
                sleep_s = self._backoff_seconds * (2**attempt)
                time.sleep(sleep_s)

        assert last_error is not None
        raise last_error

    def _parse_response(self, response: Any, latency_ms: float) -> ProviderResponse:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            raise ProviderInvalidResponseError("Gemini returned no candidates")

        candidate = candidates[0]
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []

        text_chunks: list[str] = []
        tool_calls: list[ToolCallRequest] = []
        for idx, part in enumerate(parts):
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text.strip():
                text_chunks.append(part_text)
            fc = getattr(part, "function_call", None)
            if fc is not None:
                fc_name = getattr(fc, "name", None)
                fc_args = getattr(fc, "args", None)
                if not isinstance(fc_name, str) or not fc_name.strip():
                    raise ProviderInvalidResponseError(
                        "Gemini returned malformed function_call without name"
                    )
                if fc_args is None:
                    args_dict: dict[str, Any] = {}
                elif isinstance(fc_args, dict):
                    args_dict = fc_args
                else:
                    raise ProviderInvalidResponseError(
                        "Gemini returned non-object function_call arguments"
                    )
                tool_calls.append(
                    ToolCallRequest(
                        call_id=getattr(fc, "id", None) or f"call_{idx}_{fc_name}",
                        name=fc_name,
                        arguments=args_dict,
                    )
                )

        if not text_chunks and not tool_calls:
            raise ProviderInvalidResponseError(
                "Gemini candidate contained neither text nor tool calls"
            )

        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        completion_tokens = (
            getattr(usage, "candidates_token_count", None) if usage else None
        )
        total_tokens = getattr(usage, "total_token_count", None) if usage else None
        finish_reason = str(getattr(candidate, "finish_reason", "") or "") or None

        raw_payload = content.model_dump(mode="json") if hasattr(content, "model_dump") else None

        return ProviderResponse(
            text="\n".join(text_chunks).strip() if text_chunks else None,
            tool_calls=tool_calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            finish_reason=finish_reason,
            raw_provider_payload=raw_payload,
        )

    def check_availability(self, *, verify_live: bool = False) -> ProviderHealthStatus:
        configured = not _is_placeholder_key(self._api_key)
        if not configured:
            return ProviderHealthStatus(
                provider=self.provider_name,
                model=self.model_name,
                configured=False,
                available=False,
                checked_live=False,
                supports_tool_calling=True,
                error_code="PROVIDER_NOT_CONFIGURED",
                message="GEMINI_API_KEY is not configured.",
            )

        if not verify_live:
            return ProviderHealthStatus(
                provider=self.provider_name,
                model=self.model_name,
                configured=True,
                available=True,
                checked_live=False,
                supports_tool_calling=True,
                message="Gemini provider credentials and model identifier are configured.",
            )

        start = time.perf_counter()
        try:
            from google.genai import types

            client = self._build_client()
            client.models.generate_content(
                model=self.model_name,
                contents="ping",
                config=types.GenerateContentConfig(max_output_tokens=4, temperature=0.0),
            )
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return ProviderHealthStatus(
                provider=self.provider_name,
                model=self.model_name,
                configured=True,
                available=True,
                checked_live=True,
                supports_tool_calling=True,
                latency_ms=latency_ms,
                message=f"Verified live Gemini model availability ({self.model_name}).",
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            mapped = self._classify_exception(exc)
            return ProviderHealthStatus(
                provider=self.provider_name,
                model=self.model_name,
                configured=True,
                available=False,
                checked_live=True,
                supports_tool_calling=True,
                latency_ms=latency_ms,
                error_code=mapped.code,
                message=mapped.message,
            )


class DeterministicFakeProvider(LLMProvider):
    """Test-only deterministic provider. Never used as a silent runtime fallback."""

    def __init__(
        self,
        *,
        responses: list[ProviderResponse | Exception] | None = None,
        handler: Callable[[str, list[ProviderMessage], list[ToolSpec]], ProviderResponse | Exception]
        | None = None,
        model_name: str = "fake-deterministic-test",
    ) -> None:
        self.provider_name = "deterministic_fake_test"
        self.model_name = model_name
        self._responses = list(responses or [])
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    def generate_turn(
        self,
        *,
        system_instruction: str,
        messages: list[ProviderMessage],
        tools: list[ToolSpec],
    ) -> ProviderResponse:
        self.calls.append(
            {
                "system_instruction": system_instruction,
                "messages": messages,
                "tools": [t.name for t in tools],
            }
        )
        if self._handler is not None:
            outcome = self._handler(system_instruction, messages, tools)
        elif self._responses:
            outcome = self._responses.pop(0)
        else:
            outcome = ProviderResponse(
                text="Deterministic test provider completed with no remaining scripted responses.",
                prompt_tokens=10,
                completion_tokens=12,
                total_tokens=22,
                latency_ms=1.0,
            )

        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def check_availability(self, *, verify_live: bool = False) -> ProviderHealthStatus:
        return ProviderHealthStatus(
            provider=self.provider_name,
            model=self.model_name,
            configured=True,
            available=True,
            checked_live=verify_live,
            supports_tool_calling=True,
            latency_ms=0.5,
            message="Deterministic test provider active.",
        )


def build_llm_provider(settings: Settings) -> LLMProvider:
    """Instantiate the configured LLM provider (never falls back to fake AI)."""
    provider_key = settings.llm_provider.strip().lower()
    if provider_key == "gemini":
        return GeminiProvider(settings)
    raise ProviderError(
        message=f"Unsupported LLM_PROVIDER '{settings.llm_provider}'",
        code="UNSUPPORTED_LLM_PROVIDER",
        status_code=500,
    )
