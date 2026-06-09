"""Тесты подключения к LLM-провайдеру."""

import asyncio
import pytest

from core.llm_client import LLMClient
from core.config import (
    LLM_PROVIDER, OLLAMA_BASE_URL, OLLAMA_MODEL,
    GEMINI_API_KEY, GEMINI_MODEL, PROXY_API_KEY,
)


@pytest.mark.asyncio
async def test_llm_provider_configured():
    """Проверка, что LLM_PROVIDER задан."""
    assert LLM_PROVIDER in ("anthropic", "openai", "ollama", "gemini", "proxyapi"), \
        f"Некорректный LLM_PROVIDER: {LLM_PROVIDER}"


@pytest.mark.asyncio
async def test_ollama_connection():
    """Проверка подключения к Ollama API."""
    if LLM_PROVIDER != "ollama":
        pytest.skip(f"Пропуск: LLM_PROVIDER={LLM_PROVIDER}, ожидался ollama")

    import httpx
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
        assert resp.status_code == 200, \
            f"Ollama не отвечает по {OLLAMA_BASE_URL}: {resp.status_code}"
        data = resp.json()
        models = [m["name"] for m in data.get("models", [])]
        assert OLLAMA_MODEL in models, \
            f"Модель {OLLAMA_MODEL} не найдена в Ollama. Доступные: {models}"


@pytest.mark.asyncio
async def test_gemini_key_configured():
    """Проверка, что GEMINI_API_KEY задан, если выбран gemini."""
    if LLM_PROVIDER != "gemini":
        pytest.skip(f"Пропуск: LLM_PROVIDER={LLM_PROVIDER}, ожидался gemini")
    assert GEMINI_API_KEY and len(GEMINI_API_KEY) > 10, \
        "GEMINI_API_KEY не задан или слишком короткий"


@pytest.mark.asyncio
async def test_proxyapi_key_configured():
    """Проверка, что PROXY_API_KEY задан, если выбран proxyapi."""
    if LLM_PROVIDER != "proxyapi":
        pytest.skip(f"Пропуск: LLM_PROVIDER={LLM_PROVIDER}, ожидался proxyapi")
    assert PROXY_API_KEY and len(PROXY_API_KEY) > 10, \
        "PROXY_API_KEY не задан или слишком короткий"


@pytest.mark.asyncio
async def test_llm_chat_minimal():
    """Проверка, что LLM может ответить на простой запрос."""
    client = LLMClient()
    try:
        answer = await client.chat(
            system="Отвечай кратко.",
            prompt="Скажи 'привет'.",
            max_tokens=50,
        )
        assert answer and len(answer.strip()) > 0, \
            "LLM вернул пустой ответ"
        print(f"\n[LLM {LLM_PROVIDER}] Ответ: {answer[:200]}")
    except Exception as e:
        pytest.fail(f"Ошибка LLM ({LLM_PROVIDER}): {e}")


@pytest.mark.asyncio
async def test_llm_json_generation():
    """Проверка, что LLM может сгенерировать JSON."""
    client = LLMClient()
    prompt = (
        'Верни строго JSON: {"status": "ok", "message": "test"}. '
        'Только JSON, без markdown fences.'
    )
    try:
        answer = await client.chat(
            system="Ты JSON-генератор. Верни только JSON.",
            prompt=prompt,
            max_tokens=100,
        )
        assert "status" in answer, f"LLM не вернул JSON: {answer[:200]}"
        import json
        clean = answer.strip()
        if clean.startswith("```"):
            clean = clean.split("\n", 1)[1].rsplit("\n", 1)[0]
        data = json.loads(clean)
        assert data.get("status") == "ok"
    except Exception as e:
        pytest.fail(f"Ошибка JSON-генерации ({LLM_PROVIDER}): {e}")
