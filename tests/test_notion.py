"""Тесты подключения к Notion API."""

import pytest
from notion_client import Client as NotionClient
from core.config import NOTION_TOKEN, NOTION_PARENT_PAGE_ID


@pytest.fixture
def notion_client():
    """Инициализация Notion клиента."""
    return NotionClient(auth=NOTION_TOKEN)


def test_notion_token_configured():
    """Проверка, что NOTION_TOKEN задан."""
    assert NOTION_TOKEN and (NOTION_TOKEN.startswith("secret_") or NOTION_TOKEN.startswith("ntn_")), \
        "NOTION_TOKEN не задан или некорректен (должен начинаться с secret_ или ntn_)"


def test_notion_parent_page_id_configured():
    """Проверка, что NOTION_PARENT_PAGE_ID задан."""
    assert NOTION_PARENT_PAGE_ID and len(NOTION_PARENT_PAGE_ID) == 32, \
        "NOTION_PARENT_PAGE_ID должен быть 32 символа"


def test_notion_me(notion_client):
    """Проверка подключения к Notion API через /users/me."""
    try:
        user = notion_client.users.me()
        assert "id" in user, "Не удалось получить данные пользователя"
        print(f"\n[Notion] Подключено. Бот: {user.get('name', 'unknown')}")
    except Exception as e:
        pytest.fail(f"Ошибка подключения к Notion API: {e}")


def test_notion_parent_page_accessible(notion_client):
    """Проверка, что родительская страница доступна боту."""
    try:
        page = notion_client.pages.retrieve(page_id=NOTION_PARENT_PAGE_ID)
        assert "id" in page, "Страница не найдена"
        title = page.get("properties", {}).get("title", {}).get("title", [{}])
        title_text = title[0].get("text", {}).get("content", "—") if title else "—"
        print(f"\n[Notion] Родительская страница: {title_text}")
    except Exception as e:
        pytest.fail(f"Не удалось получить родительскую страницу: {e}")


@pytest.mark.skipif(not NOTION_PARENT_PAGE_ID, reason="NOTION_PARENT_PAGE_ID не задан")
def test_notion_create_and_delete_test_page(notion_client):
    """Создание и удаление тестовой страницы (проверка write-доступа)."""
    try:
        page = notion_client.pages.create(
            parent={"page_id": NOTION_PARENT_PAGE_ID},
            properties={
                "title": {"title": [{"text": {"content": "🧪 Тест CourseCraft AI"}}]},
            },
            icon={"emoji": "🧪"},
        )
        page_id = page["id"]
        assert page_id, "Страница не создана"
        print(f"\n[Notion] Тестовая страница создана: {page.get('url', 'no url')}")

        # Добавляем текст
        notion_client.blocks.children.append(
            block_id=page_id,
            children=[{
                "object": "block",
                "type": "paragraph",
                "paragraph": {
                    "rich_text": [{"type": "text", "text": {"content": "Тестовый контент от CourseCraft AI"}}]
                },
            }],
        )

        # Архивируем (Notion API не позволяет удалять, только архивировать)
        notion_client.pages.update(page_id=page_id, archived=True)
        print("[Notion] Тестовая страница заархивирована.")
    except Exception as e:
        pytest.fail(f"Ошибка создания тестовой страницы: {e}")
