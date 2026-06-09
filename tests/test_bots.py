"""Тесты инициализации ботов (без запуска polling)."""

import pytest
from core.config import TELEGRAM_BOT_TOKEN, VK_BOT_TOKEN


def test_telegram_token_configured():
    """Проверка, что TELEGRAM_BOT_TOKEN задан."""
    assert TELEGRAM_BOT_TOKEN and ":" in TELEGRAM_BOT_TOKEN, \
        "TELEGRAM_BOT_TOKEN некорректен (должен содержать ':')"


def test_vk_token_configured():
    """Проверка, что VK_BOT_TOKEN задан."""
    assert VK_BOT_TOKEN and VK_BOT_TOKEN.startswith("vk1.a."), \
        "VK_BOT_TOKEN некорректен (должен начинаться с vk1.a.)"


def test_telegram_bot_init():
    """Проверка, что Telegram-бот инициализируется."""
    from aiogram import Bot
    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    assert bot.token == TELEGRAM_BOT_TOKEN


def test_vk_bot_init():
    """Проверка, что VK-бот инициализируется."""
    pytest.importorskip("vkbottle", reason="vkbottle не установлен: pip install vkbottle>=4.3.0")
    from vkbottle.bot import Bot
    bot = Bot(token=VK_BOT_TOKEN)
    assert bot.api is not None
