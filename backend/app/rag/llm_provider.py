"""Configurable LLM provider supporting Groq, OpenAI, and a grounded extractive fallback."""

import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.logging_config import logger


@dataclass
class LLMGenerationResult:
    text: str
    provider: str
    model: str
    token_usage: Dict[str, int]
    latency_ms: float
    error: Optional[str] = None


class LLMProvider:
    """Calls Groq, OpenAI, or falls back to a deterministic grounded extractive synthesizer."""

    @property
    def active_provider(self) -> str:
        if settings.LLM_PROVIDER == "groq" and settings.GROQ_API_KEY:
            return "groq"
        if settings.LLM_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            return "openai"
        return "fallback"

    @property
    def active_model(self) -> str:
        prov = self.active_provider
        if prov == "groq":
            return settings.GROQ_MODEL
        if prov == "openai":
            return settings.OPENAI_MODEL
        return "grounded-extractive-fallback"

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        retrieved_chunks: Optional[List[dict]] = None,
    ) -> LLMGenerationResult:
        t0 = time.perf_counter()
        provider = self.active_provider

        if provider == "groq":
            try:
                return self._call_openai_compatible(
                    url="https://api.groq.com/openai/v1/chat/completions",
                    api_key=settings.GROQ_API_KEY,
                    model=settings.GROQ_MODEL,
                    provider_name="groq",
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    t0=t0,
                )
            except httpx.HTTPStatusError as exc:
                detail = exc.response.text[:200] if exc.response is not None else str(exc)
                logger.error(f"Groq API HTTP {exc.response.status_code}: {detail}", extra={"event": "llm_error"})
                return self._extractive_fallback(
                    retrieved_chunks or [],
                    t0=t0,
                    error=f"Groq API HTTP {exc.response.status_code}; used grounded extractive fallback.",
                )
            except Exception as exc:
                logger.error(f"Groq API error: {exc}", extra={"event": "llm_error"})
                return self._extractive_fallback(
                    retrieved_chunks or [],
                    t0=t0,
                    error=f"Groq API error ({type(exc).__name__}); used grounded extractive fallback.",
                )

        if provider == "openai":
            try:
                return self._call_openai_compatible(
                    url="https://api.openai.com/v1/chat/completions",
                    api_key=settings.OPENAI_API_KEY,
                    model=settings.OPENAI_MODEL,
                    provider_name="openai",
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    t0=t0,
                )
            except Exception as exc:
                logger.error(f"OpenAI API error: {exc}", extra={"event": "llm_error"})
                return self._extractive_fallback(
                    retrieved_chunks or [],
                    t0=t0,
                    error=f"OpenAI API error ({type(exc).__name__}); used grounded extractive fallback.",
                )

        return self._extractive_fallback(retrieved_chunks or [], t0=t0)

    def _call_openai_compatible(
        self,
        url: str,
        api_key: str,
        model: str,
        provider_name: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        t0: float,
    ) -> LLMGenerationResult:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code == 429:
                time.sleep(2.5)
                resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage", {})
        token_usage = {
            "prompt_tokens": int(usage.get("prompt_tokens", 0)),
            "completion_tokens": int(usage.get("completion_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }
        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return LLMGenerationResult(
            text=content,
            provider=provider_name,
            model=model,
            token_usage=token_usage,
            latency_ms=latency_ms,
        )

    def _extractive_fallback(
        self,
        retrieved_chunks: List[dict],
        t0: float,
        error: Optional[str] = None,
    ) -> LLMGenerationResult:
        """Deterministic grounded synthesis when no external LLM key is configured or reachable."""
        if not retrieved_chunks:
            text = (
                "I cannot find sufficient supporting information in the uploaded knowledge base "
                "to answer this question."
            )
        else:
            lines = ["Based on the retrieved enterprise knowledge base documents:\n"]
            for idx, ch in enumerate(retrieved_chunks[:3], start=1):
                snippet = ch["text"].strip().replace("\n", " ")
                if len(snippet) > 320:
                    snippet = snippet[:317] + "..."
                lines.append(f"- {snippet} [Source {idx}]")
            text = "\n".join(lines)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        approx_tokens = max(1, len(text.split()) * 2)
        return LLMGenerationResult(
            text=text,
            provider="fallback",
            model="grounded-extractive-fallback",
            token_usage={
                "prompt_tokens": approx_tokens,
                "completion_tokens": len(text.split()),
                "total_tokens": approx_tokens + len(text.split()),
            },
            latency_ms=latency_ms,
            error=error,
        )


llm_provider = LLMProvider()
