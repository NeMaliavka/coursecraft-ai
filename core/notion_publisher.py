import logging
import re
from pathlib import Path
from typing import Optional

from notion_client import Client as NotionClient

from .config import NOTION_TOKEN, NOTION_PARENT_PAGE_ID

logger = logging.getLogger(__name__)


class NotionPublisher:
    """Этап 5. Notion Publisher: публикация структуры курса в Notion."""

    def __init__(self):
        self.client = NotionClient(auth=NOTION_TOKEN)

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    async def publish_course(
        self,
        course_title: str,
        modules: list[dict],
        final_project: Optional[dict] = None,
        materials: Optional[list] = None,
        tools: Optional[list] = None,
        parent_page_id: Optional[str] = None,
    ) -> str:
        """
        Опубликовать курс в Notion.
        Возвращает URL созданной страницы.
        """
        parent_id = parent_page_id or NOTION_PARENT_PAGE_ID

        # Проверяем parent page
        try:
            parent = self.client.pages.retrieve(page_id=parent_id)
            logger.info("Parent page OK: %s (%s)", parent.get("url"), parent.get("id"))
        except Exception as e:
            logger.error("Cannot access parent page %s: %s", parent_id, e)
            raise RuntimeError(
                f"Нет доступа к родительской странице Notion ({parent_id}). "
                f"Проверьте NOTION_TOKEN и NOTION_PARENT_PAGE_ID. Ошибка: {e}"
            ) from e

        if not modules:
            raise ValueError("Нет модулей для публикации. Сначала сгенерируйте структуру.")

        # 1. Создаём страницу курса (с подписью в названии для поиска)
        signed_title = f"{course_title} [CourseCraft AI]"
        logger.info("Creating course page: %s", signed_title)
        try:
            course_page = self.client.pages.create(
                parent={"page_id": parent_id},
                properties={
                    "title": {"title": [{"text": {"content": signed_title}}]},
                },
                icon={"emoji": "📚"},
            )
        except Exception as e:
            logger.error("Failed to create course page: %s", e)
            raise RuntimeError(f"Не удалось создать страницу курса: {e}") from e

        course_id = course_page["id"]
        course_url = course_page["url"]
        logger.info("Course page created: %s", course_url)

        # 2. Добавляем блоки на страницу курса
        children = [
            self._heading("📋 Описание курса", level=2),
            self._paragraph(f"Автоматически сгенерированный курс: {course_title}"),
            self._divider(),
            self._heading("📚 Модули", level=2),
        ]

        # 3. Создаём вложенные страницы для модулей
        for mod in modules:
            mod_page = self._create_module_page(course_id, mod)
            children.append(
                self._link_to_page(mod_page["id"])
            )

        # 4. Финальный проект
        if final_project:
            children.extend([
                self._divider(),
                self._heading("🏆 Финальный проект", level=2),
                self._paragraph(final_project.get("title", "—")),
                self._paragraph(final_project.get("description", "")),
            ])
            if final_project.get("criteria"):
                children.append(self._heading("Критерии оценки", level=3))
                for crit in final_project["criteria"]:
                    children.append(self._bulleted_list_item(crit))

        # 5. Материалы и инструменты
        if materials or tools:
            children.extend([
                self._divider(),
                self._heading("🛠 Материалы и инструменты", level=2),
            ])
            if materials:
                children.append(self._heading("Материалы", level=3))
                for m in materials:
                    children.append(self._bulleted_list_item(m))
            if tools:
                children.append(self._heading("Инструменты", level=3))
                for t in tools:
                    children.append(self._bulleted_list_item(t))

        # 6. Добавляем блоки на страницу (разбиваем на части, если >100)
        self._append_blocks(course_id, children)

        logger.info("Course published successfully: %s", course_url)
        return course_url

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    def _create_module_page(self, parent_id: str, module: dict) -> dict:
        """Создать вложенную страницу для модуля."""
        title = f"Модуль {module.get('number', '?')}: {module.get('title', '—')}"
        logger.info("Creating module page: %s", title)
        try:
            page = self.client.pages.create(
                parent={"page_id": parent_id},
                properties={
                    "title": {"title": [{"text": {"content": title}}]},
                },
                icon={"emoji": "📖"},
            )
        except Exception as e:
            logger.error("Failed to create module page '%s': %s", title, e)
            raise

        blocks = [
            self._heading("🎯 Цель", level=2),
            self._paragraph(module.get("goal", "—")),
            self._heading("📌 Результаты", level=2),
        ]
        for res in module.get("results", []):
            blocks.append(self._bulleted_list_item(res))

        blocks.extend([
            self._heading("📋 Темы", level=2),
        ])
        for topic in module.get("topics", []):
            blocks.append(self._numbered_list_item(topic))

        blocks.extend([
            self._heading("⏱ Длительность и формат", level=2),
            self._paragraph(
                f"Тип: {module.get('type', '—')} | Длительность: {module.get('duration', '—')}"
            ),
        ])

        self._append_blocks(page["id"], blocks)
        return page

    def _append_blocks(self, block_id: str, blocks: list[dict]):
        """Добавить блоки на страницу с разбиением на части по 100."""
        chunk_size = 100
        for i in range(0, len(blocks), chunk_size):
            chunk = blocks[i:i + chunk_size]
            try:
                self.client.blocks.children.append(block_id=block_id, children=chunk)
            except Exception as e:
                logger.error("Failed to append blocks to %s (chunk %s-%s): %s", block_id, i, i + len(chunk), e)
                raise RuntimeError(f"Ошибка добавления блоков в Notion: {e}") from e

    # ------------------------------------------------------------------ #
    #  Block factories
    # ------------------------------------------------------------------ #

    @staticmethod
    def _heading(text: str, level: int = 2) -> dict:
        return {
            "object": "block",
            "type": f"heading_{level}",
            f"heading_{level}": {"rich_text": [{"type": "text", "text": {"content": text}}]},
        }

    @staticmethod
    def _paragraph(text: str) -> dict:
        return {
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]},
        }

    @staticmethod
    def _bulleted_list_item(text: str) -> dict:
        return {
            "object": "block",
            "type": "bulleted_list_item",
            "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": text}}]},
        }

    @staticmethod
    def _numbered_list_item(text: str) -> dict:
        return {
            "object": "block",
            "type": "numbered_list_item",
            "numbered_list_item": {"rich_text": [{"type": "text", "text": {"content": text}}]},
        }

    @staticmethod
    def _divider() -> dict:
        return {"object": "block", "type": "divider", "divider": {}}

    @staticmethod
    def _link_to_page(page_id: str) -> dict:
        return {
            "object": "block",
            "type": "link_to_page",
            "link_to_page": {"type": "page_id", "page_id": page_id},
        }
