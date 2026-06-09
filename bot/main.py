import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from core.config import TELEGRAM_BOT_TOKEN, BOT_LOG_LEVEL
from .handlers import router


def setup_logging():
    logging.basicConfig(
        level=getattr(logging, BOT_LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def main():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("Starting CourseCraft AI bot...")

    storage = MemoryStorage()
    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    dp = Dispatcher(storage=storage)
    dp.include_router(router)

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
