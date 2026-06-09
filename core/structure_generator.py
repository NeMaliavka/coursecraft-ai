import json
import re
from pathlib import Path
from typing import Optional

from .config import DATA_DIR
from .llm_client import LLMClient
from .tz_builder import CourseParams


class StructureGenerator:
    """Этап 3. Structure Generator: инкрементная генерация модульной программы."""

    SYSTEM_OVERVIEW = (
        "Ты — старший методист образовательной платформы Method Claude / ZeroCoder. "
        "Сгенерируй общую (лёгкую) структуру курса: концепцию, скиллсет, инструментарий, "
        "модули с целями и списком уроков (только номер и название), финальный проект, "
        "карьерные блоки, материалы и инструменты. "
        "НЕ пиши подробное содержание уроков — оно генерируется отдельно. "
        "Формат: строго JSON без markdown."
    )

    SYSTEM_MODULE = (
        "Ты — старший методист Method Claude / ZeroCoder. "
        "Дополни уроки ОДНОГО модуля детальным содержанием: теория, демонстрация, "
        "3 уровня практики (базовый, средний, продвинутый). "
        "Формат: строго JSON без markdown."
    )

    OVERVIEW_PROMPT = """
На основе следующего ТЗ сгенерируй общую структуру курса.

ТЗ:
---
{tz_text}
---

Параметры:
- Название: {title}
- Аудитория: {audience}
- Формат: {format}
- Общая длительность: {duration_total}
- Количество модулей: {modules_count}
- Длительность урока: {lesson_duration}
- Ключевые темы: {key_topics}
- Финальный результат: {final_result}
- Технологии: {tech_stack}
- Практика 3 уровней: {practice_levels}
- Концепция: {concept_summary}
- Скиллсет: {skillset}
- Инструментарий: {toolkit}
- Проектов: {project_count}
- Карьерных блоков: {career_blocks}

Сгенерируй строго JSON:

{{
  "course_title": "...",
  "concept": {{
    "who_is": "...",
    "for_whom": "...",
    "competitive_advantages": ["..."],
    "specific": "...",
    "measurable": "...",
    "achievable": "...",
    "relevant": "...",
    "time_bound": "..."
  }},
  "skillset": ["..."],
  "toolkit": ["..."],
  "modules": [
    {{
      "number": 1,
      "title": "...",
      "goal": "...",
      "duration": "...",
      "has_practicum": true,
      "lessons": [
        {{"number": 1, "title": "..."}},
        {{"number": 2, "title": "..."}}
      ]
    }}
  ],
  "career_blocks": [
    {{"number": 1, "title": "...", "description": "..."}}
  ],
  "final_project": {{
    "title": "...",
    "description": "...",
    "criteria": ["..."]
  }},
  "materials": ["..."],
  "tools": ["..."],
  "total_projects": число
}}

ТРЕБОВАНИЯ:
1. Модулей ровно {modules_count} (если указано) или логичное количество.
2. В каждом модуле — список уроков (только number и title). В конце модуля — has_practicum: true.
3. Финальный проект использует навыки из ВСЕХ модулей.
4. Последовательность: от простого к сложному, без пробелов и дублей.
5. Для детей — игровые форматы, яркие названия, легенды, персонажи.
6. Для взрослых — концепция с конкурентными преимуществами, скиллсет, карьерные блоки.
7. Инструментарий разбей по категориям: vibe-coding, разработка, API, агентские платформы.
"""

    MODULE_PROMPT = """
ТЗ:
---
{tz_text}
---

Сгенерируй детальное содержание уроков для модуля.

Модуль {module_number}: {module_title}
Цель модуля: {module_goal}
Длительность: {module_duration}

Уроки модуля (только названия):
{lesson_list}

Для КАЖДОГО урока сгенерируй:
- theory: краткое содержание теории (10-15 мин)
- demo: что демонстрирует преподаватель (5-10 мин)
- practice_basic: повторить за учителем
- practice_intermediate: применить самостоятельно
- practice_advanced: творческое задание / мини-проект

Верни строго JSON-массив уроков в том же порядке:
[
  {{
    "number": 1,
    "title": "...",
    "theory": "...",
    "demo": "...",
    "practice_basic": "...",
    "practice_intermediate": "...",
    "practice_advanced": "..."
  }},
  ...
]

Правила:
1. Сохрани порядок и количество уроков из списка выше.
2. Теория и демо — кратко, по существу.
3. Практика — 3 чётких уровня сложности.
4. Для детей: игровые формулировки, персонажи, легенды.
5. Для взрослых: реальные кейсы, рабочие инструменты.
"""

    def __init__(self):
        self.client = LLMClient()
        self.out_dir = DATA_DIR / "structures"
        self.out_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    async def generate(
        self,
        tz_text: str,
        params: CourseParams,
        request_id: str,
    ) -> Path:
        """
        Инкрементная генерация структуры курса.
        1) Общий скелет (концепция + модули с заголовками уроков).
        2) Для каждого модуля — детальное содержание уроков.
        3) Сохранение JSON + markdown.
        """
        # --- Phase 1: overview ---
        overview = await self._generate_overview(tz_text, params)

        # --- Phase 2: per-module details ---
        modules = overview.get("modules", [])
        for idx, mod in enumerate(modules):
            lessons_detail = await self._generate_module_details(
                tz_text=tz_text,
                params=params,
                module=mod,
                module_index=idx,
                total_modules=len(modules),
            )
            mod["lessons"] = lessons_detail

        # --- Save ---
        md = self._render_markdown(overview, params)
        path = self.out_dir / f"structure-{request_id}.md"
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)

        json_path = self.out_dir / f"structure-{request_id}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(overview, f, ensure_ascii=False, indent=2)

        return path

    # ------------------------------------------------------------------ #
    #  Phase 1: overview
    # ------------------------------------------------------------------ #

    async def _generate_overview(self, tz_text: str, params: CourseParams) -> dict:
        prompt = self.OVERVIEW_PROMPT.format(
            tz_text=tz_text,
            title=params.title or "",
            audience=params.audience or "",
            format=params.format or "",
            duration_total=params.duration_total or "",
            modules_count=params.modules_count or 4,
            lesson_duration=params.lesson_duration or "45 минут",
            key_topics=params.key_topics or "",
            final_result=params.final_result or "",
            tech_stack=params.tech_stack or "",
            practice_levels=params.practice_levels or "",
            concept_summary=params.concept_summary or "",
            skillset=params.skillset or "",
            toolkit=params.toolkit or "",
            project_count=params.project_count or "",
            career_blocks=params.career_blocks or 0,
        )

        content = await self.client.chat(
            system=self.SYSTEM_OVERVIEW,
            prompt=prompt,
            max_tokens=8192,
        )
        parsed = self._parse_json(content)
        if isinstance(parsed, list):
            # LLM иногда оборачивает ответ в массив — берём первый элемент
            parsed = parsed[0] if parsed else {}
        if not isinstance(parsed, dict):
            parsed = {}
        if "modules" not in parsed:
            parsed["modules"] = []
        return parsed

    # ------------------------------------------------------------------ #
    #  Phase 2: module details
    # ------------------------------------------------------------------ #

    async def _generate_module_details(
        self,
        tz_text: str,
        params: CourseParams,
        module: dict,
        module_index: int,
        total_modules: int,
    ) -> list[dict]:
        lesson_list = "\n".join(
            f'{l.get("number", i+1)}. {l.get("title", "—")}'
            for i, l in enumerate(module.get("lessons", []))
        )

        prompt = self.MODULE_PROMPT.format(
            tz_text=tz_text,
            module_number=module.get("number", module_index + 1),
            module_title=module.get("title", "—"),
            module_goal=module.get("goal", "—"),
            module_duration=module.get("duration", "—"),
            lesson_list=lesson_list,
        )

        content = await self.client.chat(
            system=self.SYSTEM_MODULE,
            prompt=prompt,
            max_tokens=8192,
        )

        parsed = self._parse_json(content)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict) and "lessons" in parsed:
            return parsed["lessons"]

        # Fallback: если LLM не вернул массив — вернуть исходные заголовки с заглушками
        return [
            {
                "number": l.get("number", i + 1),
                "title": l.get("title", "—"),
                "theory": "теория уточняется",
                "demo": "демонстрация уточняется",
                "practice_basic": "базовая практика уточняется",
                "practice_intermediate": "средняя практика уточняется",
                "practice_advanced": "продвинутая практика уточняется",
            }
            for i, l in enumerate(module.get("lessons", []))
        ]

    # ------------------------------------------------------------------ #
    #  JSON parser
    # ------------------------------------------------------------------ #

    def _parse_json(self, text: str) -> dict | list:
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
            # Попробуем извлечь массив
            match_arr = re.search(r"\[[\s\S]*?\]", text)
            if match_arr:
                try:
                    return json.loads(match_arr.group())
                except json.JSONDecodeError:
                    pass
            return {}

    # ------------------------------------------------------------------ #
    #  Markdown renderer
    # ------------------------------------------------------------------ #

    def _render_markdown(self, data: dict, params: CourseParams) -> str:
        concept = data.get("concept", {})

        lines = [
            f"# Структура курса: {data.get('course_title', params.title or 'Без названия')}",
            "",
            "## Концепция курса",
            "",
            f"**Кто такой специалист:** {concept.get('who_is', '—')}",
            f"**Кому нужен курс:** {concept.get('for_whom', '—')}",
            "",
            "**Конкурентные преимущества:**",
        ]
        for adv in concept.get("competitive_advantages", []):
            lines.append(f"- {adv}")

        lines.extend([
            "",
            "### SMART-концепция",
            "",
            f"**S — Specific:** {concept.get('specific', '—')}",
            f"**M — Measurable:** {concept.get('measurable', '—')}",
            f"**A — Achievable:** {concept.get('achievable', '—')}",
            f"**R — Relevant:** {concept.get('relevant', '—')}",
            f"**T — Time-bound:** {concept.get('time_bound', '—')}",
            "",
            "## Мета",
            f"- **Аудитория:** {params.audience or '—'}",
            f"- **Общая длительность:** {params.duration_total or '—'}",
            f"- **Формат:** {params.format or '—'}",
            f"- **Технологии:** {params.tech_stack or '—'}",
            f"- **Всего проектов:** {data.get('total_projects', '—')}",
            "",
            "## Скиллсет выпускника",
            "",
        ])
        for skill in data.get("skillset", []):
            lines.append(f"- {skill}")

        lines.extend([
            "",
            "## Инструментарий курса",
            "",
        ])
        for tool in data.get("toolkit", []):
            lines.append(f"- {tool}")

        lines.append("")

        for mod in data.get("modules", []):
            lines.extend([
                f"## Модуль {mod.get('number', '?')}: {mod.get('title', '—')}",
                f"**Цель:** {mod.get('goal', '—')}",
                f"**Длительность:** {mod.get('duration', '—')}",
                "",
                "| № | Урок | Теория | Демо | Базовый | Средний | Продвинутый |",
                "|---|------|--------|------|---------|---------|-------------|",
            ])
            for lesson in mod.get("lessons", []):
                lines.append(
                    f"| {lesson.get('number', '?')} | {lesson.get('title', '—')} | "
                    f"{lesson.get('theory', '—')[:30]}... | "
                    f"{lesson.get('demo', '—')[:20]}... | "
                    f"{lesson.get('practice_basic', '—')[:20]}... | "
                    f"{lesson.get('practice_intermediate', '—')[:20]}... | "
                    f"{lesson.get('practice_advanced', '—')[:20]}... |"
                )
            if mod.get("has_practicum"):
                lines.append("")
                lines.append("**Модульный практикум:** отработка навыков модуля в комплексном проекте.")
            lines.append("")

        career_blocks = data.get("career_blocks", [])
        if career_blocks:
            lines.extend([
                "## Карьерные блоки",
                "",
            ])
            for cb in career_blocks:
                lines.append(f"### {cb.get('number', '?')}. {cb.get('title', '—')}")
                lines.append(cb.get("description", "—"))
                lines.append("")

        fp = data.get("final_project", {})
        lines.extend([
            "## Финальный проект",
            f"- **Название:** {fp.get('title', '—')}",
            f"- **Описание:** {fp.get('description', '—')}",
            "- **Критерии оценки:**",
        ])
        for crit in fp.get("criteria", []):
            lines.append(f"  - {crit}")

        lines.extend([
            "",
            "## Материалы и инструменты",
            "",
            "**Материалы:**",
        ])
        for m in data.get("materials", []):
            lines.append(f"- {m}")

        lines.append("**Инструменты:**")
        for t in data.get("tools", []):
            lines.append(f"- {t}")

        lines.extend([
            "",
            "---",
            "*Сгенерировано CourseCraft AI для Method Claude / ZeroCoder*",
        ])

        return "\n".join(lines)
