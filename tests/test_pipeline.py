"""Тесты полного пайплайна CourseCraft AI."""

import asyncio
import pytest
from core.pipeline import CoursePipeline, PipelineResult


@pytest.fixture
def pipeline():
    return CoursePipeline()


@pytest.mark.asyncio
async def test_pipeline_ingest_text(pipeline):
    """Проверка приёма текста."""
    result = await pipeline.ingest_text("Курс по Python для детей 10-12 лет.")
    assert isinstance(result, PipelineResult)
    assert result.stage == "ingest"
    assert result.raw_text == "Курс по Python для детей 10-12 лет."
    assert result.request_id is not None


@pytest.mark.asyncio
async def test_pipeline_build_tz(pipeline):
    """Проверка генерации ТЗ."""
    raw = (
        "Курс по Python для детей 10-12 лет. 8 модулей, 2 месяца, "
        "финальный проект — игра на Pygame. Аудитория: начинающие."
    )
    result = await pipeline.ingest_text(raw)
    result = await pipeline.build_tz(result)

    assert result.stage == "tz"
    assert result.params is not None
    assert result.tz_path is not None
    assert result.tz_path.exists()
    assert "Python" in result.tz_path.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_pipeline_generate_structure(pipeline):
    """Проверка генерации структуры."""
    raw = (
        "Курс по Python для детей 10-12 лет. 3 модуля, 2 недели, "
        "финальный проект — игра на Pygame."
    )
    result = await pipeline.ingest_text(raw)
    result = await pipeline.build_tz(result)
    result = await pipeline.generate_structure(result)

    assert result.stage == "structure"
    assert result.structure_path is not None
    assert result.structure_path.exists()
    struct_text = result.structure_path.read_text(encoding="utf-8")
    assert "Структура курса" in struct_text


@pytest.mark.asyncio
async def test_pipeline_quality_gate(pipeline):
    """Проверка quality gate."""
    raw = (
        "Курс по Python для детей 10-12 лет. 2 модуля, 1 неделя, "
        "финальный проект — игра."
    )
    result = await pipeline.ingest_text(raw)
    result = await pipeline.build_tz(result)
    result = await pipeline.generate_structure(result)
    result = await pipeline.check_quality(result)

    assert result.stage == "quality"
    assert result.quality_path is not None
    assert result.quality_path.exists()
    assert result.quality_status in ("approved", "needs_review")


@pytest.mark.asyncio
async def test_pipeline_full_cycle(pipeline):
    """Полный цикл: ingest → tz → structure → quality."""
    raw = (
        "Курс по основам программирования для школьников 11-13 лет. "
        "4 модуля, 1 месяц, финальный проект — калькулятор."
    )
    result = await pipeline.ingest_text(raw)
    result = await pipeline.build_tz(result)
    result = await pipeline.generate_structure(result)
    result = await pipeline.check_quality(result)

    assert result.stage == "quality"
    assert result.title is not None
    assert result.structure_path.exists()
    assert result.quality_path.exists()
    print(f"\nКурс: {result.title}")
    print(f"ТЗ: {result.tz_path}")
    print(f"Структура: {result.structure_path}")
    print(f"Quality: {result.quality_status}")
