"""Тесты системы авторизации по email."""

import pytest
from core.auth import AuthManager


@pytest.fixture
def auth():
    return AuthManager()


def test_validate_email(auth):
    """Проверка валидации email."""
    assert auth.validate_email("user@example.com") is True
    assert auth.validate_email("USER@EXAMPLE.COM") is True
    assert auth.validate_email("bad") is False
    assert auth.validate_email("@example.com") is False
    assert auth.validate_email("") is False


def test_add_and_check_allowed_email(auth):
    """Добавление email в whitelist и проверка."""
    email = "test@example.com"
    auth.add_allowed_email(email)
    assert auth.is_allowed(email) is True
    assert auth.is_allowed("other@example.com") is False


def test_authorize_user(auth):
    """Авторизация пользователя по email."""
    email = "methodist@example.com"
    auth.add_allowed_email(email)

    assert auth.authorize(12345, email, "telegram") is True
    assert auth.is_user_authorized(12345, "telegram") is True
    assert auth.get_user_email(12345, "telegram") == email


def test_authorize_invalid_email(auth):
    """Отказ в авторизации для неразрешённого email."""
    assert auth.authorize(99999, "hacker@evil.com", "telegram") is False
    assert auth.is_user_authorized(99999, "telegram") is False


def test_platform_isolation(auth):
    """Авторизация изолирована по платформам."""
    email = "user@example.com"
    auth.add_allowed_email(email)
    auth.authorize(1, email, "telegram")

    assert auth.is_user_authorized(1, "telegram") is True
    assert auth.is_user_authorized(1, "vk") is False
    assert auth.is_user_authorized(1, "streamlit") is False


def test_logout(auth):
    """Выход пользователя."""
    email = "user@example.com"
    auth.add_allowed_email(email)
    auth.authorize(1, email, "telegram")
    assert auth.is_user_authorized(1, "telegram") is True

    auth.logout(1, "telegram")
    assert auth.is_user_authorized(1, "telegram") is False


def test_remove_email_revokes_bindings(auth):
    """Удаление email из whitelist отзывает все привязки."""
    email = "revoke@example.com"
    auth.add_allowed_email(email)
    auth.authorize(1, email, "telegram")
    auth.authorize(2, email, "vk")

    auth.remove_allowed_email(email)
    assert auth.is_user_authorized(1, "telegram") is False
    assert auth.is_user_authorized(2, "vk") is False
