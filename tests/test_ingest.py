"""Тесты инжеста (обработки входных данных)."""

import pytest
from pathlib import Path
from core.ingest import InputProcessor


@pytest.fixture
def processor():
    return InputProcessor()


def test_save_and_extract_text(processor, tmp_path):
    """Сохранение текстового файла и извлечение текста."""
    text = "Это тестовый контент для курса по Python."
    path = processor.save_document_sync(text.encode("utf-8"), ".txt")
    assert Path(path).exists()

    extracted = processor.extract_text_sync(path)
    assert "тестовый контент" in extracted


def test_save_pdf_placeholder(processor, tmp_path):
    """PDF-файл обрабатывается (или возвращает placeholder)."""
    fake_pdf = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\n%%EOF"
    path = processor.save_document_sync(fake_pdf, ".pdf")
    assert Path(path).exists()


def test_save_voice_file(processor, tmp_path):
    """Голосовой файл сохраняется корректно."""
    fake_audio = b"\x00\x00\x00\x00" * 100  # минимальный бинарный файл
    path = processor.save_voice_sync(fake_audio, "ogg")
    assert Path(path).exists()
    assert str(path).endswith(".ogg")


def test_save_video_file(processor, tmp_path):
    """Видео-файл сохраняется корректно."""
    fake_video = b"\x00\x00\x00\x00" * 1000
    path = processor.save_video_sync(fake_video, "mp4")
    assert Path(path).exists()
    assert str(path).endswith(".mp4")
