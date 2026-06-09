import json
import re
from pathlib import Path
from typing import Optional, List

from pydantic import BaseModel, Field

from .config import DATA_DIR
from .llm_client import LLMClient


class CourseParams(BaseModel):
    """Извлечённые параметры курса с SMART."""
    title: Optional[str] = Field(default=None, description="Название курса")
    topic: Optional[str] = Field(default=None, description="Тематика")
    audience: Optional[str] = Field(default=None, description="Целевая аудитория")
    format: Optional[str] = Field(default=None, description="Формат")
    duration_total: Optional[str] = Field(default=None, description="Общая длительность")
    modules_count: Optional[int] = Field(default=None, description="Количество модулей")
    lessons_per_module: Optional[int] = Field(default=None, description="Уроков в модуле")
    lesson_duration: Optional[str] = Field(default=None, description="Длительность одного урока")
    key_topics: Optional[str] = Field(default=None, description="Ключевые темы")
    final_result: Optional[str] = Field(default=None, description="Финальный результат")
    constraints: Optional[str] = Field(default=None, description="Ограничения")
    # SMART
    smart_s: Optional[str] = Field(default=None, description="Specific: конкретный результат")
    smart_m: Optional[str] = Field(default=None, description="Measurable: метрики")
    smart_a: Optional[str] = Field(default=None, description="Achievable: ресурсы")
    smart_r: Optional[str] = Field(default=None, description="Relevant: обоснование")
    smart_t: Optional[str] = Field(default=None, description="Time-bound: сроки")
    # Специфика Method Claude
    practice_levels: Optional[str] = Field(default=None, description="3 уровня практики: базовый, средний, продвинутый")
    tech_stack: Optional[str] = Field(default=None, description="Технологии / языки")
    # Расширенные параметры
    concept_summary: Optional[str] = Field(default=None, description="Концепция курса: кто такой специалист, кому нужен")
    skillset: Optional[str] = Field(default=None, description="Скиллсет выпускника через запятую")
    toolkit: Optional[str] = Field(default=None, description="Инструментарий курса через запятую")
    project_count: Optional[int] = Field(default=None, description="Количество практических проектов")
    career_blocks: Optional[int] = Field(default=None, description="Количество карьерных блоков")


class TzBuilder:
    """Этап 2. ТЗ Builder: формирование технического задания по стандартам Method Claude."""

    SYSTEM_PROMPT = (
        "Ты — методист Method Claude. Извлеки все параметры курса из текста в JSON. "
        "Стандарты: SMART-концепция, 3 уровня практики, 45 мин/урок (дети) или 1+2 ак.ч. (взрослые), "
        "модули с практикумами. Извлекай числа точно: '4 модуля'→modules_count=4, '144 часа'→duration_total='144 часа'."
    )

    EXTRACTION_PROMPT = """
Извлеки параметры курса из текста. Верни ТОЛЬКО JSON без markdown.

Текст:
---
{text}
---

JSON:
{{
  "title": "...",
  "topic": "...",
  "audience": "...",
  "format": "...",
  "duration_total": "...",
  "modules_count": число,
  "lessons_per_module": число,
  "lesson_duration": "...",
  "key_topics": "...",
  "final_result": "...",
  "constraints": "...",
  "smart_s": "...",
  "smart_m": "...",
  "smart_a": "...",
  "smart_r": "...",
  "smart_t": "...",
  "practice_levels": "...",
  "tech_stack": "...",
  "concept_summary": "...",
  "skillset": "...",
  "toolkit": "...",
  "project_count": число,
  "career_blocks": число
}}

Правила:
- Извлекай числа точно: '4 модуля'→4, '144 часа'→'144 часа'.
- Если параметр не указан — null.
- SMART: сформулируй на основе текста, не пиши 'требует уточнения' если есть зацепки.
- skillset — 5-7 навыков, toolkit — инструменты, concept_summary — кто такой специалист.
- career_blocks: 0 (дети), 1-3 (взрослые).
"""

    TZ_PROMPT = """
На основе извлечённых параметров сформируй полноценное техническое задание на курс по стандартам Method Claude.

Параметры:
{params}

Сгенерируй ТЗ в следующей структуре:

# Техническое задание: {title}

## Источник
- ID: {request_id}
- Дата: {date}

## 1. Концепция курса

### Кто такой специалист
{concept_summary}

### Кому нужен курс
{audience}

### SMART-концепция

#### S — Specific (Конкретика)
{smart_s}

#### M — Measurable (Измеримость)
{smart_m}

#### A — Achievable (Достижимость)
{smart_a}

#### R — Relevant (Актуальность)
{smart_r}

#### T — Time-bound (Ограниченность)
{smart_t}

## 2. Целевая аудитория
{audience}

## 3. Формат и длительность
- Общая длительность: {duration_total}
- Количество модулей: {modules_count}
- Уроков в модуле: {lessons_per_module}
- Длительность урока: {lesson_duration}
- Формат: {format}

## 4. Технологический стек
{tech_stack}

## 5. Скиллсет выпускника
{skillset}

## 6. Инструментарий курса
{toolkit}

## 7. Структура практики
{practice_levels}

## 8. Ключевые темы
{key_topics}

## 9. Финальный результат
{final_result}

## 10. Ограничения
{constraints}

## 11. Проекты и кейсы
{project_count}

## 12. Карьерные блоки
{career_blocks}

## 13. Уточняющие вопросы
{questions}

## 14. Статус
- [ ] Черновик
- [ ] Уточняется
- [x] Утверждено
"""

    def __init__(self):
        self.client = LLMClient()
        self.tz_dir = DATA_DIR / "tz"
        self.tz_dir.mkdir(parents=True, exist_ok=True)

    async def extract_params(self, raw_text: str) -> CourseParams:
        """Извлечь параметры из сырого текста через LLM с retry."""
        content = await self.client.chat(
            system=self.SYSTEM_PROMPT,
            prompt=self.EXTRACTION_PROMPT.format(text=raw_text),
            max_tokens=2048,
        )
        data = self._parse_json(content)

        if not data:
            data = self._fallback_extraction(raw_text)

        return CourseParams(**data)

    def _parse_json(self, text: str) -> dict:
        """Извлечь JSON из ответа LLM."""
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*?\}", text)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            return {}

    def _fallback_extraction(self, raw_text: str) -> dict:
        """Ручное извлечение параметров при ошибке LLM."""
        data = {}
        text_lower = raw_text.lower()

        # Извлечение чисел
        modules_match = re.search(r"(\d+)\s*модул", text_lower)
        if modules_match:
            data["modules_count"] = int(modules_match.group(1))

        hours_match = re.search(r"(\d+)\s*час", text_lower)
        if hours_match:
            data["duration_total"] = f"{hours_match.group(1)} часов"

        lesson_match = re.search(r"(\d+)\s*минут", text_lower)
        if lesson_match:
            data["lesson_duration"] = f"{lesson_match.group(1)} минут"

        # Технологии
        if "python" in text_lower:
            data["tech_stack"] = "Python"
        if "java" in text_lower:
            data["tech_stack"] = (data.get("tech_stack", "") + ", Java").strip(", ")

        # Аудитория
        if "дет" in text_lower:
            data["audience"] = "дети"

        # SMART
        data["smart_s"] = "требует проработки"
        data["smart_m"] = "требует проработки"
        data["smart_a"] = "требует проработки"
        data["smart_r"] = "требует проработки"
        data["smart_t"] = "требует проработки"

        return data

    async def build_tz(
        self,
        raw_text: str,
        request_id: str,
        date_str: str = "",
    ) -> tuple[CourseParams, Path, Optional[List[str]]]:
        """
        Сформировать ТЗ из сырых данных.
        Возвращает: (параметры, путь к файлу ТЗ, список уточняющих вопросов или None).
        """
        params = await self.extract_params(raw_text)
        missing = self._check_missing(params)

        tz_md = self._render_tz(params, request_id, date_str, missing)

        tz_path = self.tz_dir / f"spec-{request_id}.md"
        with open(tz_path, "w", encoding="utf-8") as f:
            f.write(tz_md)

        return params, tz_path, (missing if missing else None)

    def _check_missing(self, params: CourseParams) -> List[str]:
        """Определить, какие параметры не заполнены."""
        missing = []
        if not params.title:
            missing.append("Название курса")
        if not params.audience:
            missing.append("Целевая аудитория (возраст, уровень)")
        if not params.duration_total:
            missing.append("Общая длительность курса")
        if not params.modules_count:
            missing.append("Количество модулей")
        if not params.key_topics:
            missing.append("Ключевые темы")
        if not params.final_result:
            missing.append("Финальный результат — что умеет студент")
        if not params.concept_summary:
            missing.append("Концепция курса — кто такой специалист")
        if not params.skillset:
            missing.append("Скиллсет выпускника")
        if not params.smart_s or params.smart_s == "требует проработки":
            missing.append("SMART — Specific (конкретный результат)")
        if not params.smart_m or params.smart_m == "требует проработки":
            missing.append("SMART — Measurable (метрики)")
        return missing

    def _render_tz(
        self,
        params: CourseParams,
        request_id: str,
        date_str: str,
        missing: List[str],
    ) -> str:
        """Отрисовать markdown-файл ТЗ."""
        title = params.title or "Новый курс"

        questions_block = ""
        if missing:
            q_list = "\n".join(f"{i+1}. {q}" for i, q in enumerate(missing))
            questions_block = f"""Для завершения ТЗ требуется ответить на вопросы:

{q_list}

**Статус:** Уточняется"""
        else:
            questions_block = "Все параметры определены. Уточняющие вопросы не требуются.\n\n**Статус:** Утверждено"

        project_block = f"Всего практических проектов и кейсов: {params.project_count}" if params.project_count else "Количество проектов уточняется"
        career_block = f"Карьерных блоков: {params.career_blocks}" if params.career_blocks is not None else "Карьерные блоки не предусмотрены (детский курс)"

        return f"""# Техническое задание: {title}

## Источник
- **ID сырого запроса:** {request_id}
- **Дата:** {date_str or "—"}

---

## 1. Концепция курса

### Кто такой специалист
{params.concept_summary or "—"}

### Кому нужен курс
{params.audience or "—"}

### SMART-концепция

#### S — Specific (Конкретика)
{params.smart_s or "—"}

#### M — Measurable (Измеримость)
{params.smart_m or "—"}

#### A — Achievable (Достижимость)
{params.smart_a or "—"}

#### R — Relevant (Актуальность)
{params.smart_r or "—"}

#### T — Time-bound (Ограниченность)
{params.smart_t or "—"}

---

## 2. Целевая аудитория
{params.audience or "—"}

## 3. Формат и длительность
| Параметр | Значение |
|----------|----------|
| Общая длительность | {params.duration_total or "—"} |
| Количество модулей | {params.modules_count or "—"} |
| Уроков в модуле | {params.lessons_per_module or "—"} |
| Длительность урока | {params.lesson_duration or "—"} |
| Формат | {params.format or "—"} |

## 4. Технологический стек
{params.tech_stack or "—"}

## 5. Скиллсет выпускника
{params.skillset or "—"}

## 6. Инструментарий курса
{params.toolkit or "—"}

## 7. Структура практики
{params.practice_levels or "—"}

## 8. Ключевые темы
{params.key_topics or "—"}

## 9. Финальный результат
{params.final_result or "—"}

## 10. Ограничения
{params.constraints or "—"}

## 11. Проекты и кейсы
{project_block}

## 12. Карьерные блоки
{career_block}

---

## 13. Уточняющие вопросы

{questions_block}

---

*Сгенерировано CourseCraft AI для Method Claude / ZeroCoder*
"""
