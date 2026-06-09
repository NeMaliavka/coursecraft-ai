import json
from pathlib import Path
from typing import Optional

from .config import DATA_DIR
from .llm_client import LLMClient


class QualityGate:
    """Этап 4. Quality Gate: проверка соответствия, логики, нагрузки, полноты."""

    SYSTEM_PROMPT = (
        "Ты — старший методист, проводящий экспертную проверку образовательных программ. "
        "Твоя задача: проверить сгенерированную структуру курса на соответствие ТЗ, "
        "логику последовательности, адекватность нагрузки, отсутствие дублей и пробелов. "
        "Отвечай на русском языке."
    )

    CHECK_PROMPT = """
Проверь следующую структуру курса на соответствие ТЗ.

ТЗ:
---
{tz_text}
---

Структура курса:
---
{structure_text}
---

Проверь по следующим критериям и верни результат строго в JSON:

{{
  "compliance": {{
    "all_topics_covered": true/false,
    "duration_modules_match": true/false,
    "audience_considered": true/false
  }},
  "logic": {{
    "no_duplicates": true/false,
    "no_gaps": true/false,
    "sequence_correct": true/false,
    "final_project_uses_all_modules": true/false
  }},
  "load": {{
    "duration_adequate": true/false,
    "theory_practice_ratio_ok": true/false,
    "deadlines_realistic": true/false
  }},
  "completeness": {{
    "all_modules_have_goals": true/false,
    "all_modules_have_results": true/false,
    "final_project_has_criteria": true/false,
    "materials_listed": true/false
  }},
  "overall_status": "approved" | "needs_review",
  "issues": [
    "Описание проблемы 1",
    "Описание проблемы 2"
  ],
  "suggestions": [
    "Предложение по улучшению 1",
    "Предложение по улучшению 2"
  ]
}}

Если overall_status = "approved", issues должен быть пустым.
Если overall_status = "needs_review", issues должен содержать конкретные замечания.
"""

    def __init__(self):
        self.client = LLMClient()
        self.out_dir = DATA_DIR / "quality"
        self.out_dir.mkdir(parents=True, exist_ok=True)

    async def check(
        self,
        tz_text: str,
        structure_text: str,
        request_id: str,
    ) -> tuple[str, list[str], Path]:
        """
        Проверить структуру.
        Возвращает: (status, список замечаний, путь к файлу отчёта).
        """
        prompt = self.CHECK_PROMPT.format(
            tz_text=tz_text,
            structure_text=structure_text,
        )

        content = await self.client.chat(
            system=self.SYSTEM_PROMPT,
            prompt=prompt,
            max_tokens=4096,
        )

        result = self._parse_json(content)

        md = self._render_report(result, tz_text, structure_text)
        path = self.out_dir / f"quality-{request_id}.md"
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)

        status = result.get("overall_status", "needs_review")
        issues = result.get("issues", [])
        return status, issues, path

    def _parse_json(self, text: str) -> dict:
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
            import re
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                return json.loads(match.group())
            return {"overall_status": "needs_review", "issues": ["Ошибка парсинга ответа"]}

    def _render_report(
        self,
        result: dict,
        tz_text: str,
        structure_text: str,
    ) -> str:
        """Отрисовать отчёт о проверке."""
        status = result.get("overall_status", "needs_review")
        status_emoji = "✅ Одобрено" if status == "approved" else "⚠️ Требует доработки"

        def _check_emoji(val) -> str:
            return "✅" if val else "❌"

        compliance = result.get("compliance", {})
        logic = result.get("logic", {})
        load = result.get("load", {})
        completeness = result.get("completeness", {})

        if result.get("issues"):
            issues_block = "\n".join(f"- {i}" for i in result["issues"])
        else:
            issues_block = "- Замечаний нет"

        if result.get("suggestions"):
            suggestions_block = "\n".join(f"- {s}" for s in result["suggestions"])
        else:
            suggestions_block = "- Предложений нет"

        return f"""# Отчёт проверки качества

## Решение

**Статус:** {status_emoji}

---

## Чеклист

### Соответствие ТЗ
- {_check_emoji(compliance.get('all_topics_covered'))} Все темы из ТЗ отражены в модулях.
- {_check_emoji(compliance.get('duration_modules_match'))} Длительность / количество модулей соответствует ТЗ.
- {_check_emoji(compliance.get('audience_considered'))} Целевая аудитория учтена в сложности и формате.

### Логика и связность
- {_check_emoji(logic.get('no_duplicates'))} Нет дублей тем.
- {_check_emoji(logic.get('no_gaps'))} Нет пробелов — каждая тема ведёт к следующей.
- {_check_emoji(logic.get('sequence_correct'))} Последовательность соответствует уровню подготовки.
- {_check_emoji(logic.get('final_project_uses_all_modules'))} Финальный проект использует навыки из всех модулей.

### Нагрузка и формат
- {_check_emoji(load.get('duration_adequate'))} Длительность занятия адекватна формату и возрасту.
- {_check_emoji(load.get('theory_practice_ratio_ok'))} Соотношение теории / практики обосновано.
- {_check_emoji(load.get('deadlines_realistic'))} Дедлайны реалистичны.

### Полнота
- {_check_emoji(completeness.get('all_modules_have_goals'))} У каждого модуля есть цель и результаты.
- {_check_emoji(completeness.get('final_project_has_criteria'))} Есть критерии оценки финального проекта.
- {_check_emoji(completeness.get('materials_listed'))} Есть список материалов и инструментов.

---

## Замечания

{issues_block}

---

## Предложения по улучшению

{suggestions_block}

---
*Сгенерировано CourseCraft AI*
"""
