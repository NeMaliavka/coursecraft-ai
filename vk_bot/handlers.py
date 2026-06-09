import logging
from pathlib import Path

from vkbottle.bot import Bot, Message
from vkbottle import BaseStateGroup, CtxStorage

from core.config import VK_BOT_TOKEN, LLM_PROVIDER, GEMINI_MODEL, OLLAMA_MODEL
from core.pipeline import CoursePipeline, PipelineResult
from core.auth import AuthManager
from .keyboards import (
    main_menu_kb,
    confirm_tz_kb,
    confirm_structure_kb,
    quality_decision_kb,
)

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
#  State
# --------------------------------------------------------------------------- #

class BotState(BaseStateGroup):
    IDLE = "idle"
    WAITING_EMAIL = "waiting_email"
    WAITING_RAW = "waiting_raw"
    WAITING_TZ_ANSWERS = "waiting_tz_answers"
    WAITING_STRUCT_CONFIRM = "waiting_struct_confirm"
    WAITING_QUALITY_DECISION = "waiting_quality_decision"


# --------------------------------------------------------------------------- #
#  Storage & helpers
# --------------------------------------------------------------------------- #

storage = CtxStorage()
auth = AuthManager()


def _llm_name() -> str:
    if LLM_PROVIDER == "gemini":
        return GEMINI_MODEL or "Gemini Flash"
    elif LLM_PROVIDER == "ollama":
        return OLLAMA_MODEL or "Local LLM"
    elif LLM_PROVIDER == "anthropic":
        return "Claude"
    elif LLM_PROVIDER == "proxyapi":
        return "Claude (ProxyAPI)"
    elif LLM_PROVIDER == "openai":
        return "GPT-4o"
    return LLM_PROVIDER


AUTH_PROMPT = (
    "🔐 Доступ ограничен. Введите ваш email, чтобы продолжить:\n\n"
    "Если у вас нет доступа — обратитесь к администратору."
)

ACCESS_DENIED = (
    "⛔ Email не найден в списке разрешённых.\n"
    "Обратитесь к администратору для получения доступа."
)


async def _require_auth(message: Message) -> bool:
    if auth.is_user_authorized(message.peer_id, "vk"):
        return True
    await bot.state_dispenser.set(message.peer_id, BotState.WAITING_EMAIL)
    await message.answer(AUTH_PROMPT)
    return False


def _get_pipeline() -> CoursePipeline:
    return CoursePipeline()


def _save_result(peer_id: int, result: PipelineResult):
    storage.set(f"vk:{peer_id}", result)


def _load_result(peer_id: int) -> PipelineResult | None:
    return storage.get(f"vk:{peer_id}")


# --------------------------------------------------------------------------- #
#  Bot init
# --------------------------------------------------------------------------- #

bot = Bot(token=VK_BOT_TOKEN)


# --------------------------------------------------------------------------- #
#  Auth handler
# --------------------------------------------------------------------------- #

@bot.on.message(state=BotState.WAITING_EMAIL)
async def handle_email(message: Message):
    email = (message.text or "").strip()
    peer_id = message.peer_id

    if not auth.validate_email(email):
        await message.answer("❌ Некорректный email. Попробуйте ещё раз.")
        return

    if not auth.is_allowed(email):
        await message.answer(ACCESS_DENIED)
        return

    auth.authorize(peer_id, email, "vk")
    await bot.state_dispenser.set(peer_id, BotState.IDLE)
    await message.answer(
        f"✅ Авторизация успешна ({email})!\n\n"
        "Команды:\n"
        "• /start — главное меню\n"
        "• /new_course — начать создание курса\n"
        "• /status — статус текущего курса\n"
        "• /publish — опубликовать в Notion",
        keyboard=main_menu_kb(),
    )


# --------------------------------------------------------------------------- #
#  Commands
# --------------------------------------------------------------------------- #

@bot.on.message(text=["/start", "Начать", "начать"])
async def cmd_start(message: Message):
    peer_id = message.peer_id
    if auth.is_user_authorized(peer_id, "vk"):
        email = auth.get_user_email(peer_id, "vk")
        await message.answer(
            (
                f"👋 С возвращением!\n\n"
                f"Авторизован как {email}.\n\n"
                "Отправь мне сырые данные: текст, голосовое, документ или видео — "
                "и я превращу их в структуру курса в Notion.\n\n"
                "Команды:\n"
                "• /new_course — начать создание курса\n"
                "• /status — статус текущего курса\n"
                "• /publish — опубликовать в Notion"
            ),
            keyboard=main_menu_kb(),
        )
        return
    await bot.state_dispenser.set(peer_id, BotState.WAITING_EMAIL)
    await message.answer(AUTH_PROMPT)


@bot.on.message(text=["/new_course", "Новый курс"])
async def cmd_new_course(message: Message):
    if not await _require_auth(message):
        return
    await message.answer(
        "🆕 Начинаем создание курса. Отправьте сырые данные: текст, голосовое, документ или описание.",
        keyboard=main_menu_kb(),
    )
    await bot.state_dispenser.set(message.peer_id, BotState.WAITING_RAW)


@bot.on.message(text=["/status", "Статус"])
async def cmd_status(message: Message):
    if not await _require_auth(message):
        return
    result = _load_result(message.peer_id)
    if not result:
        await message.answer("❌ У вас нет активного курса. Начните с /new_course")
        return
    await message.answer(
        f"📊 Статус курса:\n"
        f"  ID: {result.request_id}\n"
        f"  Этап: {result.stage}\n"
        f"  Название: {result.title or '—'}"
    )


# --------------------------------------------------------------------------- #
#  Raw data handlers
# --------------------------------------------------------------------------- #

@bot.on.message(state=BotState.WAITING_RAW)
async def handle_raw(message: Message):
    pipeline = _get_pipeline()

    # Голосовое сообщение
    audio = message.get_attachment("audio_message")
    if audio:
        url = audio.audio_message.link_ogg
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.get(url)
            resp.raise_for_status()
            result = await pipeline.ingest_file(resp.content, ".ogg")
        await _process_raw(message, result)
        return

    # Документ
    doc = message.get_attachment("doc")
    if doc:
        url = doc.doc.url
        ext = f".{doc.doc.ext}"
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.get(url)
            resp.raise_for_status()
            result = await pipeline.ingest_file(resp.content, ext)
        await _process_raw(message, result)
        return

    # Обычный текст
    result = await pipeline.ingest_text(message.text or "")
    await _process_raw(message, result)


# --------------------------------------------------------------------------- #
#  Pipeline helpers
# --------------------------------------------------------------------------- #

async def _process_raw(message: Message, result: PipelineResult):
    await message.answer(f"🤖 [{_llm_name()}] Ваше задание в работе, формирую ТЗ...")

    pipeline = _get_pipeline()
    result = await pipeline.build_tz(result)
    _save_result(message.peer_id, result)

    with open(result.tz_path, "r", encoding="utf-8") as f:
        tz_md = f.read()

    preview = tz_md[:1500] + ("..." if len(tz_md) > 1500 else "")

    if result.questions:
        q_text = "\n".join(f"{i+1}. {q}" for i, q in enumerate(result.questions))
        await message.answer(
            f"⚠️ Для завершения ТЗ нужно ответить на вопросы:\n\n{q_text}\n\n"
            f"Ответьте текстом, и я обновлю ТЗ.",
            keyboard=confirm_tz_kb(result.request_id),
        )
        await bot.state_dispenser.set(message.peer_id, BotState.WAITING_TZ_ANSWERS)
        return

    await message.answer(
        f"✅ ТЗ сформировано:\n\n{preview}\n\nУтвердить ТЗ и сгенерировать структуру?",
        keyboard=confirm_tz_kb(result.request_id),
    )
    await bot.state_dispenser.set(message.peer_id, BotState.WAITING_STRUCT_CONFIRM)


# --------------------------------------------------------------------------- #
#  Callback handlers (payload-based)
# --------------------------------------------------------------------------- #

@bot.on.message(payload={"cmd": "tz_approve"})
async def cb_tz_approve(message: Message):
    if not await _require_auth(message):
        return
    result = _load_result(message.peer_id)
    if not result:
        await message.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await message.answer(f"🤖 [{_llm_name()}] Ваше задание в работе, генерирую структуру курса...")

    pipeline = _get_pipeline()
    result = await pipeline.generate_structure(result)
    _save_result(message.peer_id, result)

    with open(result.structure_path, "r", encoding="utf-8") as f:
        struct_md = f.read()

    preview = struct_md[:1500] + ("..." if len(struct_md) > 1500 else "")

    await message.answer(
        f"✅ Структура сгенерирована:\n\n{preview}\n\nПроверить качество структуры?",
        keyboard=confirm_structure_kb(result.request_id),
    )
    await bot.state_dispenser.set(message.peer_id, BotState.WAITING_QUALITY_DECISION)


@bot.on.message(payload={"cmd": "struct_approve"})
async def cb_struct_approve(message: Message):
    if not await _require_auth(message):
        return
    result = _load_result(message.peer_id)
    if not result:
        await message.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await message.answer(f"🤖 [{_llm_name()}] Ваше задание в работе, проверяю качество структуры...")

    pipeline = _get_pipeline()
    result = await pipeline.check_quality(result)
    _save_result(message.peer_id, result)

    with open(result.quality_path, "r", encoding="utf-8") as f:
        report = f.read()

    preview = report[:1500] + ("..." if len(report) > 1500 else "")

    if result.quality_status == "approved":
        await message.answer(
            f"✅ Структура прошла проверку качества.\n\n{preview}\n\nГотов опубликовать в Notion?",
            keyboard=quality_decision_kb(result.request_id),
        )
    else:
        await message.answer(
            f"⚠️ Структура требует доработки.\n\n{preview}\n\nИсправить и перегенерировать?",
            keyboard=quality_decision_kb(result.request_id),
        )


@bot.on.message(payload={"cmd": "publish"})
async def cb_publish(message: Message):
    if not await _require_auth(message):
        return
    result = _load_result(message.peer_id)
    if not result:
        await message.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await message.answer("🚀 Публикую в Notion...")

    pipeline = _get_pipeline()
    try:
        result = await pipeline.publish(result)
        _save_result(message.peer_id, result)
        await message.answer(f"🎉 Курс опубликован в Notion!\n\n{result.notion_url}")
    except Exception as e:
        logger.exception("Publish error")
        await message.answer(f"❌ Ошибка публикации в Notion: {e}")


@bot.on.message(payload={"cmd": "struct_regen"})
@bot.on.message(payload={"cmd": "fix"})
async def cb_regen(message: Message):
    if not await _require_auth(message):
        return
    result = _load_result(message.peer_id)
    if not result:
        await message.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await message.answer(f"🤖 [{_llm_name()}] Ваше задание в работе, перегенерирую структуру...")

    pipeline = _get_pipeline()
    result = await pipeline.generate_structure(result)
    _save_result(message.peer_id, result)

    with open(result.structure_path, "r", encoding="utf-8") as f:
        struct_md = f.read()

    preview = struct_md[:1500] + ("..." if len(struct_md) > 1500 else "")

    await message.answer(
        f"✅ Структура перегенерирована:\n\n{preview}\n\nПроверить качество?",
        keyboard=confirm_structure_kb(result.request_id),
    )
    await bot.state_dispenser.set(message.peer_id, BotState.WAITING_QUALITY_DECISION)


# --------------------------------------------------------------------------- #
#  Entrypoint
# --------------------------------------------------------------------------- #

async def run_vk_bot():
    logger.info("Starting VK bot...")
    await bot.run_polling()
