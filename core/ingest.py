import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
import httpx

from .config import DATA_DIR, OPENAI_API_KEY, LOCAL_WHISPER, WHISPER_MODEL


def _gen_id() -> str:
    return str(uuid.uuid4())[:8]


class InputProcessor:
    """Этап 1. Ingest: приём и нормализация входящих данных."""

    def __init__(self, work_dir: Optional[Path] = None):
        self.work_dir = work_dir or DATA_DIR / "raw"
        self.work_dir.mkdir(parents=True, exist_ok=True)

    def _save_path(self, ext: str) -> Path:
        return self.work_dir / f"raw-{_gen_id()}.{ext}"

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    async def save_text(self, text: str) -> Path:
        """Сохранить чистый текст."""
        path = self._save_path("txt")
        async with aiofiles.open(path, "w", encoding="utf-8") as f:
            await f.write(text)
        return path

    async def save_voice(self, file_bytes: bytes, ext: str = "ogg") -> Path:
        """Сохранить голосовое / аудио."""
        path = self._save_path(ext)
        async with aiofiles.open(path, "wb") as f:
            await f.write(file_bytes)
        return path

    async def save_document(self, file_bytes: bytes, ext: str) -> Path:
        """Сохранить PDF / DOCX / TXT."""
        path = self._save_path(ext.lstrip("."))
        async with aiofiles.open(path, "wb") as f:
            await f.write(file_bytes)
        return path

    async def save_video(self, file_bytes: bytes, ext: str = "mp4") -> Path:
        """Сохранить видео."""
        path = self._save_path(ext.lstrip("."))
        async with aiofiles.open(path, "wb") as f:
            await f.write(file_bytes)
        return path

    async def download_url(self, url: str) -> Path:
        """Скачать файл по ссылке."""
        ext = url.split("?")[0].split(".")[-1] or "bin"
        path = self._save_path(ext)
        async with httpx.AsyncClient(follow_redirects=True, timeout=120) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            async with aiofiles.open(path, "wb") as f:
                await f.write(resp.content)
        return path

    # ------------------------------------------------------------------ #
    #  Sync wrappers (for Streamlit and CLI)
    # ------------------------------------------------------------------ #

    def save_document_sync(self, file_bytes: bytes, ext: str) -> Path:
        """Синхронно сохранить документ."""
        path = self._save_path(ext.lstrip("."))
        with open(path, "wb") as f:
            f.write(file_bytes)
        return path

    def save_voice_sync(self, file_bytes: bytes, ext: str) -> Path:
        """Синхронно сохранить аудио."""
        path = self._save_path(ext.lstrip("."))
        with open(path, "wb") as f:
            f.write(file_bytes)
        return path

    def save_video_sync(self, file_bytes: bytes, ext: str) -> Path:
        """Синхронно сохранить видео."""
        path = self._save_path(ext.lstrip("."))
        with open(path, "wb") as f:
            f.write(file_bytes)
        return path

    def extract_text_sync(self, file_path: Path) -> str:
        """Синхронно извлечь текст (обёртка над async)."""
        import asyncio
        return asyncio.run(self.extract_text(file_path))

    # ------------------------------------------------------------------ #
    #  Text extraction
    # ------------------------------------------------------------------ #

    async def extract_text(self, file_path: Path) -> str:
        """Извлечь текст из файла любого поддерживаемого типа."""
        suffix = file_path.suffix.lower()

        if suffix == ".txt":
            async with aiofiles.open(file_path, "r", encoding="utf-8") as f:
                return await f.read()

        if suffix == ".pdf":
            return await self._extract_pdf(file_path)

        if suffix == ".docx":
            return await self._extract_docx(file_path)

        if suffix in (".ogg", ".mp3", ".wav", ".m4a", ".oga"):
            return await self._transcribe_audio(file_path)

        if suffix in (".mp4", ".mov", ".avi", ".mkv", ".webm"):
            return await self._transcribe_video(file_path)

        raise ValueError(f"Unsupported file type: {suffix}")

    # ------------------------------------------------------------------ #
    #  Internal extractors
    # ------------------------------------------------------------------ #

    async def _extract_pdf(self, path: Path) -> str:
        """Извлечь текст из PDF."""
        from PyPDF2 import PdfReader
        reader = PdfReader(str(path))
        parts = []
        for page in reader.pages:
            try:
                text = page.extract_text()
                if text:
                    parts.append(text)
            except Exception:
                continue
        return "\n".join(parts)

    async def _extract_docx(self, path: Path) -> str:
        """Извлечь текст из DOCX."""
        from docx import Document
        doc = Document(str(path))
        return "\n".join(p.text for p in doc.paragraphs if p.text)

    async def _transcribe_audio(self, path: Path) -> str:
        """Распознать речь: OpenAI Whisper API или локальная модель."""
        if OPENAI_API_KEY and not LOCAL_WHISPER:
            return await self._transcribe_api(path)
        return await self._transcribe_local(path)

    async def _transcribe_video(self, path: Path) -> str:
        """Извлечь аудио из видео и транскрибировать."""
        import ffmpeg
        audio_path = path.with_suffix(".wav")
        try:
            ffmpeg.input(str(path)).output(
                str(audio_path), vn=None, ar=16000, ac=1
            ).overwrite_output().run(quiet=True)
            text = await self._transcribe_audio(audio_path)
        finally:
            if audio_path.exists():
                audio_path.unlink()
        return text

    async def _transcribe_api(self, path: Path) -> str:
        """Whisper через OpenAI API."""
        import openai
        client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)
        with open(path, "rb") as audio:
            transcript = await client.audio.transcriptions.create(
                model="whisper-1",
                file=audio,
                language="ru",
                response_format="text",
            )
        return transcript

    async def _transcribe_local(self, path: Path) -> str:
        """Локальный Whisper через библиотеку openai-whisper."""
        try:
            import whisper
        except ImportError:
            return (
                "[Ошибка распознавания голоса] Локальный Whisper не установлен. "
                "Установите: pip install openai-whisper\n"
                "Или укажите OPENAI_API_KEY в .env для использования Whisper API."
            )
        model = whisper.load_model(WHISPER_MODEL)
        result = model.transcribe(str(path), language="ru")
        return result.get("text", "")
