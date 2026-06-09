"""Единый асинхронный клиент для LLM-провайдеров: Anthropic, OpenAI, Ollama, Gemini."""

import asyncio
import logging
from typing import Optional

import httpx

from .config import (
    LLM_PROVIDER,
    ANTHROPIC_API_KEY,
    OPENAI_API_KEY,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    PROXY_API_KEY,
    PROXY_BASE_URL,
)

logger = logging.getLogger(__name__)


class LLMClient:
    """Унифицированный интерфейс для LLM."""

    def __init__(self):
        self.provider = LLM_PROVIDER
        if self.provider == "anthropic":
            import anthropic
            self._client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)
        elif self.provider == "proxyapi":
            import anthropic
            self._client = anthropic.AsyncAnthropic(
                api_key=PROXY_API_KEY,
                base_url=PROXY_BASE_URL,
            )
        elif self.provider == "openai":
            import openai
            self._client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)
        elif self.provider == "ollama":
            self._client = None  # используем httpx напрямую
        elif self.provider == "gemini":
            self._client = None  # используем httpx напрямую
        else:
            raise ValueError(f"Unknown LLM_PROVIDER: {self.provider}")

    async def chat(
        self,
        system: str,
        prompt: str,
        max_tokens: int = 1024,
        model: Optional[str] = None,
    ) -> str:
        """Отправить запрос и вернуть текст ответа."""
        if self.provider == "anthropic":
            return await self._chat_anthropic(system, prompt, max_tokens, model)
        elif self.provider == "proxyapi":
            return await self._chat_anthropic(system, prompt, max_tokens, model)
        elif self.provider == "openai":
            return await self._chat_openai(system, prompt, max_tokens, model)
        elif self.provider == "ollama":
            return await self._chat_ollama(system, prompt, max_tokens, model)
        elif self.provider == "gemini":
            return await self._chat_gemini(system, prompt, max_tokens, model)
        raise ValueError(f"Unsupported provider: {self.provider}")

    # ------------------------------------------------------------------ #
    #  Anthropic
    # ------------------------------------------------------------------ #

    async def _chat_anthropic(
        self,
        system: str,
        prompt: str,
        max_tokens: int,
        model: Optional[str],
    ) -> str:
        m = model or "claude-sonnet-4-6"
        resp = await self._client.messages.create(
            model=m,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return resp.content[0].text if resp.content else ""

    # ------------------------------------------------------------------ #
    #  OpenAI
    # ------------------------------------------------------------------ #

    async def _chat_openai(
        self,
        system: str,
        prompt: str,
        max_tokens: int,
        model: Optional[str],
    ) -> str:
        m = model or "gpt-4o"
        resp = await self._client.chat.completions.create(
            model=m,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content or ""

    # ------------------------------------------------------------------ #
    #  Ollama
    # ------------------------------------------------------------------ #

    async def _chat_ollama(
        self,
        system: str,
        prompt: str,
        max_tokens: int,
        model: Optional[str],
    ) -> str:
        m = model or OLLAMA_MODEL
        if not m:
            raise ValueError("OLLAMA_MODEL not set")
        url = f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat"
        payload = {
            "model": m,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"num_predict": max_tokens},
        }
        async with httpx.AsyncClient(timeout=300.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data.get("message", {}).get("content", "")

    # ------------------------------------------------------------------ #
    #  Gemini
    # ------------------------------------------------------------------ #

    async def _chat_gemini(
        self,
        system: str,
        prompt: str,
        max_tokens: int,
        model: Optional[str],
    ) -> str:
        m = model or GEMINI_MODEL or "gemini-1.5-flash-latest"
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not set")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
            f"?key={GEMINI_API_KEY}"
        )
        payload = {
            "systemInstruction": {
                "parts": [{"text": system}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                },
            ],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": 0.7,
            },
        }

        # Retry с exponential backoff для 429 и 5xx (до ~2.5 минут суммарно)
        last_err = None
        for attempt in range(1, 6):
            try:
                async with httpx.AsyncClient(timeout=300.0) as client:
                    resp = await client.post(url, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    logger.warning("Gemini returned no candidates: %s", data)
                    return ""
                parts = candidates[0].get("content", {}).get("parts", [])
                return "".join(p.get("text", "") for p in parts)
            except httpx.HTTPStatusError as e:
                last_err = e
                if e.response.status_code == 429:
                    wait = 5 * (2 ** (attempt - 1))
                    logger.warning(
                        "Gemini rate limit (429), retry in %ss (attempt %s/5). "
                        "На бесплатном tier лимит 15 запросов/мин — подождите.",
                        wait, attempt,
                    )
                    await asyncio.sleep(wait)
                elif e.response.status_code >= 500:
                    wait = 5 * (2 ** (attempt - 1))
                    logger.warning(
                        "Gemini server error (%s), retry in %ss (attempt %s/5)",
                        e.response.status_code, wait, attempt,
                    )
                    await asyncio.sleep(wait)
                else:
                    raise

        # Fallback на Ollama, если Gemini не доступен
        logger.warning(
            "Gemini недоступен после 5 попыток (%s). "
            "Fallback на локальную модель %s...",
            last_err.response.status_code if last_err else "unknown",
            OLLAMA_MODEL,
        )
        return await self._chat_ollama(system, prompt, max_tokens, None)
