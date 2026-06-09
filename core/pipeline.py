"""
CourseCraft AI — единый pipeline orchestrator.
Используется всеми каналами: Telegram, VK, Streamlit.
"""

import json
import uuid
from pathlib import Path
from typing import Optional, Tuple, List

from .config import DATA_DIR
from .ingest import InputProcessor
from .tz_builder import TzBuilder, CourseParams
from .structure_generator import StructureGenerator
from .quality_gate import QualityGate
from .notion_publisher import NotionPublisher


class PipelineResult:
    """Результат выполнения этапа pipeline."""

    def __init__(self, request_id: str):
        self.request_id = request_id
        self.stage: str = "idle"  # idle / ingest / tz / structure / quality / published
        self.raw_text: Optional[str] = None
        self.tz_path: Optional[Path] = None
        self.params: Optional[CourseParams] = None
        self.questions: Optional[List[str]] = None
        self.structure_path: Optional[Path] = None
        self.quality_status: Optional[str] = None
        self.quality_path: Optional[Path] = None
        self.notion_url: Optional[str] = None
        self.title: Optional[str] = None


class CoursePipeline:
    """Оркестратор полного цикла создания курса."""

    def __init__(self):
        self.ingest = InputProcessor()
        self.tz_builder = TzBuilder()
        self.structure_gen = StructureGenerator()
        self.quality = QualityGate()
        self.publisher = NotionPublisher()

    # ------------------------------------------------------------------ #
    #  Stage 1: Ingest
    # ------------------------------------------------------------------ #

    async def ingest_text(self, text: str) -> PipelineResult:
        """Принять текст."""
        req_id = str(uuid.uuid4())[:8]
        result = PipelineResult(req_id)
        result.raw_text = text
        result.stage = "ingest"
        return result

    async def ingest_file(self, file_bytes: bytes, ext: str) -> PipelineResult:
        """Принять файл, извлечь текст."""
        req_id = str(uuid.uuid4())[:8]
        result = PipelineResult(req_id)

        if ext in (".ogg", ".mp3", ".wav", ".m4a", ".oga"):
            path = await self.ingest.save_voice(file_bytes, ext.lstrip("."))
        elif ext in (".mp4", ".mov", ".avi", ".mkv", ".webm"):
            path = await self.ingest.save_video(file_bytes, ext.lstrip("."))
        else:
            path = await self.ingest.save_document(file_bytes, ext)

        result.raw_text = await self.ingest.extract_text(path)
        result.stage = "ingest"
        return result

    # ------------------------------------------------------------------ #
    #  Stage 2: ТЗ Builder
    # ------------------------------------------------------------------ #

    async def build_tz(self, result: PipelineResult) -> PipelineResult:
        """Сформировать ТЗ из сырых данных."""
        if not result.raw_text:
            raise ValueError("No raw text available")

        params, tz_path, questions = await self.tz_builder.build_tz(
            raw_text=result.raw_text,
            request_id=result.request_id,
        )

        result.params = params
        result.tz_path = tz_path
        result.questions = questions
        # Генерируем название из topic или audience, если title пустой
        if params.title:
            result.title = params.title
        elif params.topic:
            result.title = f"Курс по {params.topic}"
        elif params.audience:
            result.title = f"Курс для {params.audience}"
        else:
            result.title = "Новый курс"
        result.stage = "tz"
        return result

    # ------------------------------------------------------------------ #
    #  Stage 3: Structure Generator
    # ------------------------------------------------------------------ #

    async def generate_structure(self, result: PipelineResult) -> PipelineResult:
        """Сгенерировать структуру по утверждённому ТЗ."""
        if not result.tz_path or not result.params:
            raise ValueError("TZ not ready")

        tz_text = result.tz_path.read_text(encoding="utf-8")
        struct_path = await self.structure_gen.generate(
            tz_text=tz_text,
            params=result.params,
            request_id=result.request_id,
        )

        result.structure_path = struct_path
        result.stage = "structure"
        return result

    # ------------------------------------------------------------------ #
    #  Stage 4: Quality Gate
    # ------------------------------------------------------------------ #

    async def check_quality(self, result: PipelineResult) -> PipelineResult:
        """Проверить качество структуры."""
        if not result.structure_path or not result.tz_path:
            raise ValueError("Structure or TZ not ready")

        tz_text = result.tz_path.read_text(encoding="utf-8")
        struct_text = result.structure_path.read_text(encoding="utf-8")

        status, issues, quality_path = await self.quality.check(
            tz_text=tz_text,
            structure_text=struct_text,
            request_id=result.request_id,
        )

        result.quality_status = status
        result.quality_path = quality_path
        result.stage = "quality"
        return result

    # ------------------------------------------------------------------ #
    #  Stage 5: Notion Publisher
    # ------------------------------------------------------------------ #

    async def publish(self, result: PipelineResult) -> PipelineResult:
        """Опубликовать в Notion."""
        if not result.structure_path:
            raise ValueError("Structure not ready")

        # Сначала пробуем загрузить JSON (полная структура)
        json_path = result.structure_path.with_suffix(".json")
        if json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                structure = json.load(f)
            modules = []
            for mod in structure.get("modules", []):
                lessons = mod.get("lessons", [])
                topics = [f'{l.get("number", "?")}. {l.get("title", "—")}' for l in lessons]
                modules.append({
                    "number": mod.get("number", len(modules) + 1),
                    "title": mod.get("title", "—"),
                    "goal": mod.get("goal", "—"),
                    "results": [mod.get("goal", "—")],
                    "type": result.params.format if result.params else "смешанный",
                    "duration": mod.get("duration", "—"),
                    "topics": topics if topics else ["Темы уточняются"],
                })
            final_project = structure.get("final_project")
            materials = structure.get("materials")
            tools_list = structure.get("tools")
        else:
            # Fallback на markdown таблицу
            struct_text = result.structure_path.read_text(encoding="utf-8")
            modules = self._parse_modules_from_md(struct_text)
            final_project = None
            materials = None
            tools_list = None

        url = await self.publisher.publish_course(
            course_title=result.title or "Новый курс",
            modules=modules,
            final_project=final_project,
            materials=materials,
            tools=tools_list,
        )

        result.notion_url = url
        result.stage = "published"
        return result

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _parse_modules_from_md(text: str) -> list[dict]:
        """Простой парсер модулей из markdown таблицы."""
        modules = []
        lines = text.splitlines()
        in_table = False
        for line in lines:
            line = line.strip()
            if line.startswith("| № ") or line.startswith("|---|"):
                in_table = True
                continue
            if in_table and line.startswith("|") and not line.startswith("| №"):
                parts = [p.strip() for p in line.split("|")]
                parts = [p for p in parts if p]
                if len(parts) >= 6:
                    try:
                        num = int(parts[0])
                    except ValueError:
                        num = len(modules) + 1
                    modules.append({
                        "number": num,
                        "title": parts[1],
                        "goal": parts[2],
                        "results": [r.strip() for r in parts[3].split(";") if r.strip()],
                        "type": parts[4],
                        "duration": parts[5],
                        "topics": [],
                    })
        if not modules:
            modules.append({
                "number": 1,
                "title": "Основной модуль",
                "goal": "Изучить основы",
                "results": ["Понимание основ"],
                "type": "смешанный",
                "duration": "2 часа",
                "topics": ["Основная тема"],
            })
        return modules
