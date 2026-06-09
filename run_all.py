"""
Единый entrypoint для запуска всех каналов CourseCraft AI.
Telegram + VK + Streamlit работают одновременно.
"""

import asyncio
import logging
import sys
import threading

from bot.handlers import router as tg_router
from vk_bot.handlers import run_vk_bot


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def run_telegram():
    """Запуск Telegram-бота."""
    from aiogram import Bot, Dispatcher
    from core.config import TELEGRAM_BOT_TOKEN

    logger = logging.getLogger("telegram")
    logger.info("Starting Telegram bot...")

    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(tg_router)

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


async def run_streamlit():
    """Запуск Streamlit в subprocess (не async-friendly напрямую)."""
    import subprocess
    import os

    logger = logging.getLogger("streamlit")
    logger.info("Starting Streamlit...")

    # Streamlit запускается в отдельном процессе
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "streamlit_app/app.py",
         "--server.port", "8501", "--server.address", "0.0.0.0"],
        cwd=os.path.dirname(os.path.abspath(__file__)),
    )
    try:
        while True:
            await asyncio.sleep(5)
            if proc.poll() is not None:
                logger.warning("Streamlit process exited, restarting...")
                proc = subprocess.Popen(
                    [sys.executable, "-m", "streamlit", "run", "streamlit_app/app.py",
                     "--server.port", "8501", "--server.address", "0.0.0.0"],
                    cwd=os.path.dirname(os.path.abspath(__file__)),
                )
    except asyncio.CancelledError:
        proc.terminate()
        raise


def _vk_thread_target():
    """Целевая функция для потока VK-бота."""
    asyncio.run(run_vk_bot())


async def run_vk():
    """Запуск VK-бота в отдельном потоке (vkbottle блокирует event loop)."""
    logger = logging.getLogger("vk")
    logger.info("Starting VK bot in background thread...")

    loop = asyncio.get_running_loop()
    vk_thread = threading.Thread(target=_vk_thread_target, daemon=True)
    vk_thread.start()

    # Периодически проверяем, жив ли поток
    try:
        while True:
            await asyncio.sleep(5)
            if not vk_thread.is_alive():
                logger.warning("VK bot thread died, restarting...")
                vk_thread = threading.Thread(target=_vk_thread_target, daemon=True)
                vk_thread.start()
    except asyncio.CancelledError:
        logger.info("VK bot thread shutting down...")
        raise


async def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting CourseCraft AI — all channels")

    tasks = [
        asyncio.create_task(run_telegram(), name="telegram"),
        asyncio.create_task(run_vk(), name="vk"),
        asyncio.create_task(run_streamlit(), name="streamlit"),
    ]

    try:
        await asyncio.gather(*tasks, return_exceptions=True)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
