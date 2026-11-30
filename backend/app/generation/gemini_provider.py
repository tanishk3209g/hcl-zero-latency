"""Google Gemini LLMProvider implementation using the official google-genai SDK."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.retrieval.document_loader import get_repo_root

from .exceptions import LLMConfigurationError, LLMProviderError

logger = logging.getLogger(__name__)

_COMPANY_ID_ENUM: list[str] = ["techm", "hcltech", "wipro"]
_ANSWER_STATUS_ENUM: list[str] = ["answered", "partially_answered", "not_found"]


def build_gemini_response_schema() -> genai_types.Schema:
    """Build an explicit Gemini-compatible Schema matching ``StructuredLLMResponse``.

    Constructed with ``google.genai.types.Schema`` directly so Pydantic's
    ``additionalProperties`` (rejected by Gemini's ``response_schema`` API) is
    never emitted, while preserving strict local Pydantic validation.
    """
    claim_schema = genai_types.Schema(
        type=genai_types.Type.OBJECT,
        description="Single factual claim produced by the LLM with its supporting evidence IDs.",
        properties={
            "statement": genai_types.Schema(
                type=genai_types.Type.STRING,
                min_length=1,
                description="Single factual claim supported by the cited evidence.",
            ),
            "evidence_ids": genai_types.Schema(
                type=genai_types.Type.ARRAY,
                items=genai_types.Schema(type=genai_types.Type.STRING),
                description="Supporting evidence IDs (e.g., S1, S2).",
            ),
            "company_ids": genai_types.Schema(
                type=genai_types.Type.ARRAY,
                items=genai_types.Schema(
                    type=genai_types.Type.STRING,
                    enum=_COMPANY_ID_ENUM,
                ),
                description="Company IDs attributed in this claim.",
            ),
        },
        required=["statement", "evidence_ids", "company_ids"],
        property_ordering=["statement", "evidence_ids", "company_ids"],
    )

    return genai_types.Schema(
        type=genai_types.Type.OBJECT,
        description="Structured grounded response referencing retrieved evidence IDs.",
        properties={
            "status": genai_types.Schema(
                type=genai_types.Type.STRING,
                enum=_ANSWER_STATUS_ENUM,
                description="Coverage status of the answer.",
            ),
            "answer": genai_types.Schema(
                type=genai_types.Type.STRING,
                min_length=1,
                description="Grounded answer citing evidence IDs like [S1], or exact refusal text.",
            ),
            "claims": genai_types.Schema(
                type=genai_types.Type.ARRAY,
                items=claim_schema,
                description="Individual factual claims supported by evidence IDs.",
            ),
            "missing_companies": genai_types.Schema(
                type=genai_types.Type.ARRAY,
                items=genai_types.Schema(
                    type=genai_types.Type.STRING,
                    enum=_COMPANY_ID_ENUM,
                ),
                description="Requested company IDs lacking sufficient evidence.",
            ),
        },
        required=["status", "answer", "claims", "missing_companies"],
        property_ordering=["status", "answer", "claims", "missing_companies"],
    )

DEFAULT_LLM_PROVIDER = "gemini"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_TEMPERATURE = 0.0

_PERMANENT_HTTP_CODES = frozenset({400, 401, 403, 404})
_TRANSIENT_HTTP_CODES = frozenset({408, 429, 500, 502, 503, 504})


def load_repo_dotenv(dotenv_path: Optional[Path] = None) -> Optional[Path]:
    """Load repository-root ``.env`` without overriding already-set process env vars."""
    target = dotenv_path if dotenv_path is not None else (get_repo_root() / ".env")
    if target.is_file():
        load_dotenv(dotenv_path=target, override=False)
        return target
    return None


def _normalize_model_name(model_name: str) -> str:
    stripped = model_name.strip()
    if stripped.startswith("models/"):
        return stripped[len("models/") :]
    return stripped


class GeminiProvider:
    """Grounded Gemini LLM client implementing the ``LLMProvider`` protocol."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        provider_name: Optional[str] = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        temperature: float = DEFAULT_TEMPERATURE,
        verify_model: bool = True,
        load_env: bool = True,
        dotenv_path: Optional[Path] = None,
        client: Optional[Any] = None,
    ) -> None:
        if load_env:
            load_repo_dotenv(dotenv_path=dotenv_path)

        resolved_provider = (
            provider_name
            if provider_name is not None
            else os.environ.get("LLM_PROVIDER", DEFAULT_LLM_PROVIDER)
        ).strip().lower()
        if resolved_provider and resolved_provider != "gemini":
            raise LLMConfigurationError(
                f"Unsupported LLM_PROVIDER={resolved_provider!r}; expected 'gemini'."
            )

        resolved_api_key = (
            api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        ).strip()
        if not resolved_api_key and client is None:
            raise LLMConfigurationError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in environment or .env."
            )

        raw_model = model if model is not None else os.environ.get("GEMINI_MODEL", "")
        resolved_model = _normalize_model_name(raw_model)
        if not resolved_model:
            raise LLMConfigurationError(
                "GEMINI_MODEL is not configured. Set GEMINI_MODEL to an available "
                "Gemini model that supports generateContent."
            )

        if timeout_seconds <= 0:
            raise ValueError(f"timeout_seconds must be positive, got {timeout_seconds}")
        if max_retries < 0:
            raise ValueError(f"max_retries must be >= 0, got {max_retries}")

        self.model = resolved_model
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = int(max_retries)
        self.temperature = float(temperature)
        self.last_generation_latency_ms: float = 0.0

        # Never store or log the raw API key outside the SDK client.
        timeout_ms = max(1000, int(self.timeout_seconds * 1000))
        self._http_options = genai_types.HttpOptions(timeout=timeout_ms)
        self._client = (
            client
            if client is not None
            else genai.Client(api_key=resolved_api_key, http_options=self._http_options)
        )

        self.verified_model_info: Optional[dict[str, Any]] = None
        if verify_model:
            self.verified_model_info = self.verify_model_availability()

    def verify_model_availability(self) -> dict[str, Any]:
        """Verify via Gemini API that the configured model exists and supports generateContent."""
        try:
            model_info = self._client.models.get(model=self.model)
        except Exception as exc:
            raise self._classify_exception(exc, during_model_check=True) from exc

        actions = list(getattr(model_info, "supported_actions", None) or [])
        if actions and "generateContent" not in actions:
            raise LLMProviderError(
                f"Configured Gemini model {self.model!r} does not support generateContent "
                f"(supported_actions={actions}).",
                category="unavailable_model",
                status_code=400,
            )

        return {
            "name": getattr(model_info, "name", self.model),
            "display_name": getattr(model_info, "display_name", None),
            "supported_actions": actions,
        }

    def _classify_exception(
        self,
        exc: Exception,
        *,
        during_model_check: bool = False,
    ) -> LLMProviderError:
        if isinstance(exc, LLMProviderError):
            return exc

        if isinstance(exc, TimeoutError):
            return LLMProviderError(
                f"Gemini request timed out after {self.timeout_seconds:.1f}s.",
                category="timeout",
                status_code=504,
            )

        exc_name = type(exc).__name__.lower()
        msg = str(exc)
        msg_lower = msg.lower()

        if "timeout" in exc_name or "timed out" in msg_lower:
            return LLMProviderError(
                f"Gemini request timed out: {msg}",
                category="timeout",
                status_code=504,
            )

        if isinstance(exc, genai_errors.APIError):
            code = getattr(exc, "code", None)
            if code in (401, 403) or "api key" in msg_lower or "permission" in msg_lower:
                return LLMProviderError(
                    "Gemini authentication failed (check GEMINI_API_KEY and permissions).",
                    category="auth",
                    status_code=code,
                )
            if code == 429 or "rate" in msg_lower or "quota" in msg_lower:
                return LLMProviderError(
                    f"Gemini rate limit or quota exceeded (HTTP {code}): {msg}",
                    category="rate_limit",
                    status_code=code or 429,
                )
            if code == 404 or (during_model_check and code in (400, 404)):
                return LLMProviderError(
                    f"Configured Gemini model {self.model!r} is unavailable (HTTP {code}): {msg}",
                    category="unavailable_model",
                    status_code=code,
                )
            if code in _TRANSIENT_HTTP_CODES:
                return LLMProviderError(
                    f"Transient Gemini server error (HTTP {code}): {msg}",
                    category="transient",
                    status_code=code,
                )
            return LLMProviderError(
                f"Gemini API error (HTTP {code}): {msg}",
                category="provider_error",
                status_code=code,
            )

        return LLMProviderError(
            f"Unexpected Gemini client error ({type(exc).__name__}): {msg}",
            category="provider_error",
        )

    @staticmethod
    def _is_retryable(err: LLMProviderError) -> bool:
        if err.status_code in _PERMANENT_HTTP_CODES:
            return False
        return err.category in ("rate_limit", "timeout", "transient")

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate structured JSON text from Gemini matching ``LLMProvider`` protocol."""
        config = genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.temperature,
            response_mime_type="application/json",
            response_schema=build_gemini_response_schema(),
            http_options=self._http_options,
        )

        start = time.perf_counter()
        last_error: Optional[LLMProviderError] = None

        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=config,
                )
                raw_text = getattr(response, "text", None)
                if not isinstance(raw_text, str) or not raw_text.strip():
                    raise LLMProviderError(
                        "Gemini returned an empty response payload.",
                        category="malformed_response",
                    )
                self.last_generation_latency_ms = (time.perf_counter() - start) * 1000.0
                return raw_text.strip()
            except Exception as exc:
                classified = self._classify_exception(exc)
                last_error = classified
                if attempt < self.max_retries and self._is_retryable(classified):
                    backoff = float(2**attempt)
                    logger.warning(
                        "Retryable Gemini error (%s) on attempt %d/%d; backing off %.1fs.",
                        classified.category,
                        attempt + 1,
                        self.max_retries + 1,
                        backoff,
                    )
                    time.sleep(backoff)
                    continue
                self.last_generation_latency_ms = (time.perf_counter() - start) * 1000.0
                raise classified from exc

        self.last_generation_latency_ms = (time.perf_counter() - start) * 1000.0
        assert last_error is not None
        raise last_error
