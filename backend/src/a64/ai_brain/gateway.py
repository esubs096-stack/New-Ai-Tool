"""Provider-Independent ModelGateway (Decision 1 — Option C)."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from a64.config import Settings


class ModelConfigurationError(RuntimeError):
    """Raised when a live cloud/local provider is required but unconfigured."""


class ModelUpstreamError(RuntimeError):
    """Raised when an upstream LLM provider fails or returns invalid structured JSON."""


@dataclass(frozen=True)
class ModelCompletion:
    raw_json: dict[str, Any]
    model_source: str
    usage: dict[str, Any]


class LLMProvider(ABC):
    """Abstract provider interface keeping AI Brain decoupled from vendor APIs."""

    provider_name: str

    @abstractmethod
    async def generate_structured_operations(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        context_summary: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> ModelCompletion:
        """Return schema-conformant JSON plan from the model."""


class CloudGeminiAdapter(LLMProvider):
    """Google Gemini REST API structured-JSON adapter (requires A64_LLM_API_KEY)."""

    provider_name = "cloud_gemini"

    def __init__(self, api_key: str | None, model: str, timeout_s: float = 45.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s

    async def generate_structured_operations(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        context_summary: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> ModelCompletion:
        if not self.api_key:
            raise ModelConfigurationError(
                "Cloud Gemini API key (A64_LLM_API_KEY) is not configured. "
                "Supply a key via environment variables or configure A64_LLM_PROVIDER=local_openai."
            )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                f"Project Context JSON:\n{json.dumps(context_summary)}\n\n"
                                f"Required Output JSON Schema:\n{json.dumps(json_schema)}\n\n"
                                f"User Instruction:\n{user_prompt}"
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            resp = await client.post(url, params={"key": self.api_key}, json=payload)
            if resp.status_code >= 400:
                raise ModelUpstreamError(f"Gemini API error HTTP {resp.status_code}: {resp.text[:300]}")
            body = resp.json()
        try:
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
        except Exception as exc:
            raise ModelUpstreamError(f"Malformed Gemini structured output: {exc}") from exc
        return ModelCompletion(
            raw_json=parsed,
            model_source=f"cloud_gemini:{self.model}",
            usage=body.get("usageMetadata", {}),
        )


class CloudOpenAIAdapter(LLMProvider):
    """OpenAI / OpenAI-compatible Cloud JSON-mode adapter (requires A64_LLM_API_KEY)."""

    provider_name = "cloud_openai"

    def __init__(
        self,
        api_key: str | None,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_s: float = 45.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s

    async def generate_structured_operations(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        context_summary: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> ModelCompletion:
        if not self.api_key and self.provider_name == "cloud_openai":
            raise ModelConfigurationError(
                "Cloud OpenAI API key (A64_LLM_API_KEY) is not configured."
            )
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Project Context JSON:\n{json.dumps(context_summary)}\n\n"
                        f"Required Output JSON Schema:\n{json.dumps(json_schema)}\n\n"
                        f"User Instruction:\n{user_prompt}"
                    ),
                },
            ],
        }
        async with httpx.AsyncClient(timeout=self.timeout_s) as client:
            resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
            if resp.status_code >= 400:
                raise ModelUpstreamError(f"Provider error HTTP {resp.status_code}: {resp.text[:300]}")
            body = resp.json()
        try:
            content = body["choices"][0]["message"]["content"]
            parsed = json.loads(content)
        except Exception as exc:
            raise ModelUpstreamError(f"Malformed structured completion: {exc}") from exc
        return ModelCompletion(
            raw_json=parsed,
            model_source=f"{self.provider_name}:{self.model}",
            usage=body.get("usage", {}),
        )


class LocalModelAdapter(CloudOpenAIAdapter):
    """Local OpenAI-compatible adapter (Ollama/vLLM/llama.cpp) ready for T1+ GPU hosts."""

    provider_name = "local_openai"

    def __init__(self, base_url: str, model: str, timeout_s: float = 60.0) -> None:
        super().__init__(api_key="local-no-key-required", model=model, base_url=base_url, timeout_s=timeout_s)


class ModelGateway:
    """Registry and router for cloud and local LLM providers."""

    def __init__(self, active_provider: LLMProvider) -> None:
        self._provider = active_provider

    @classmethod
    def from_settings(cls, settings: Settings) -> "ModelGateway":
        if settings.llm_provider == "cloud_gemini":
            return cls(
                CloudGeminiAdapter(
                    api_key=settings.llm_api_key,
                    model=settings.llm_model,
                    timeout_s=settings.llm_timeout_seconds,
                )
            )
        if settings.llm_provider == "cloud_openai":
            return cls(
                CloudOpenAIAdapter(
                    api_key=settings.llm_api_key,
                    model=settings.llm_model,
                    timeout_s=settings.llm_timeout_seconds,
                )
            )
        if settings.llm_provider == "local_openai":
            return cls(
                LocalModelAdapter(
                    base_url=settings.local_llm_base_url,
                    model=settings.llm_model,
                    timeout_s=settings.llm_timeout_seconds,
                )
            )
        raise ModelConfigurationError(f"Unsupported A64_LLM_PROVIDER: '{settings.llm_provider}'")

    @property
    def provider_name(self) -> str:
        return self._provider.provider_name

    async def infer_plan(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        context_summary: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> ModelCompletion:
        return await self._provider.generate_structured_operations(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            context_summary=context_summary,
            json_schema=json_schema,
        )
