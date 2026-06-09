import uuid
from pathlib import Path

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from core.pipeline import CoursePipeline, PipelineResult
from core.auth import AuthManager
from core.config import LLM_PROVIDER, GEMINI_MODEL, OLLAMA_MODEL
from .keyboards import (
    main_menu_kb,
    confirm_tz_kb,
    confirm_structure_kb,
    quality_decision_kb,
)

router = Router()
auth = AuthManager()
pipeline = CoursePipeline()

# Хранилище результатов (MVP — в памяти)
user_states: dict[int, PipelineResult] = {}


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


class AuthStates(StatesGroup):
    waiting_email = State()


# --------------------------------------------------------------------------- #
#  Auth helpers
# --------------------------------------------------------------------------- #

AUTH_PROMPT = (
    "🔐 Доступ ограничен. Введите ваш email, чтобы продолжить:\n\n"
    "Если у вас нет доступа — обратитесь к администратору."
)

ACCESS_DENIED = (
    "⛔ Email не найден в списке разрешённых.\n"
    "Обратитесь к администратору для получения доступа."
)


async def _require_auth(message: Message, state: FSMContext) -> bool:
    user_id = message.from_user.id
    if auth.is_user_authorized(user_id, "telegram"):
        return True
    await state.set_state(AuthStates.waiting_email)
    await message.answer(AUTH_PROMPT)
    return False


# --------------------------------------------------------------------------- #
#  Commands
# --------------------------------------------------------------------------- #

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    user_id = message.from_user.id
    if auth.is_user_authorized(user_id, "telegram"):
        email = auth.get_user_email(user_id, "telegram")
        await message.answer(
            (
                f"👋 С возвращением, {message.from_user.first_name}!\n\n"
                f"Авторизован как {email}.\n\n"
                "Команды:\n"
                "/new_course — начать создание курса\n"
                "/status — статус текущего курса\n"
                "/publish — опубликовать в Notion"
            ),
            reply_markup=main_menu_kb(),
        )
        return
    await state.set_state(AuthStates.waiting_email)
    await message.answer(AUTH_PROMPT)


@router.message(AuthStates.waiting_email, F.text)
async def handle_email(message: Message, state: FSMContext):
    email = message.text.strip()
    user_id = message.from_user.id

    if not auth.validate_email(email):
        await message.answer("❌ Некорректный email. Попробуйте ещё раз.")
        return

    if not auth.is_allowed(email):
        await message.answer(ACCESS_DENIED)
        return

    auth.authorize(user_id, email, "telegram")
    await state.clear()
    await message.answer(
        f"✅ Авторизация успешна ({email})!\n\n"
        "Команды:\n"
        "/new_course — начать создание курса\n"
        "/status — статус текущего курса\n"
        "/publish — опубликовать в Notion",
        reply_markup=main_menu_kb(),
    )


@router.message(Command("new_course"))
async def cmd_new_course(message: Message, state: FSMContext):
    if not await _require_auth(message, state):
        return
    await message.answer(
        "🆕 Начинаем создание курса.\n\n"
        "Отправьте мне сырые данные: текст, голосовое, документ или описание."
    )


@router.message(Command("status"))
async def cmd_status(message: Message, state: FSMContext):
    if not await _require_auth(message, state):
        return
    user_id = message.from_user.id
    result = user_states.get(user_id)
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
#  Incoming data handlers (require auth)
# --------------------------------------------------------------------------- #

@router.message(F.text)
async def handle_text(message: Message, state: FSMContext):
    current = await state.get_state()
    if current == AuthStates.waiting_email:
        await handle_email(message, state)
        return
    if not await _require_auth(message, state):
        return
    result = await pipeline.ingest_text(message.text or "")
    await _process_raw(message, result)


@router.message(F.voice)
async def handle_voice(message: Message, bot: Bot, state: FSMContext):
    if not await _require_auth(message, state):
        return
    file = await bot.get_file(message.voice.file_id)
    bytes_data = await bot.download_file(file.file_path)
    result = await pipeline.ingest_file(bytes_data.read(), ".ogg")
    await message.answer(f"🎤 Распознал:\n\n{result.raw_text[:500]}...")
    await _process_raw(message, result)


@router.message(F.document)
async def handle_document(message: Message, bot: Bot, state: FSMContext):
    if not await _require_auth(message, state):
        return
    doc = message.document
    file = await bot.get_file(doc.file_id)
    bytes_data = await bot.download_file(file.file_path)
    ext = Path(doc.file_name).suffix if doc.file_name else ".bin"
    result = await pipeline.ingest_file(bytes_data.read(), ext)
    await message.answer(f"📄 Извлёк текст из документа:\n\n{result.raw_text[:500]}...")
    await _process_raw(message, result)


@router.message(F.video)
async def handle_video(message: Message, bot: Bot, state: FSMContext):
    if not await _require_auth(message, state):
        return
    file = await bot.get_file(message.video.file_id)
    bytes_data = await bot.download_file(file.file_path)
    result = await pipeline.ingest_file(bytes_data.read(), ".mp4")
    await message.answer(f"🎥 Извлёк текст из видео:\n\n{result.raw_text[:500]}...")
    await _process_raw(message, result)


# --------------------------------------------------------------------------- #
#  Pipeline helpers
# --------------------------------------------------------------------------- #

async def _process_raw(message: Message, result: PipelineResult):
    """Запуск пайплайна: raw → ТЗ."""
    user_id = message.from_user.id
    await message.answer(f"🤖 [{_llm_name()}] Ваше задание в работе, формирую ТЗ...")

    result = await pipeline.build_tz(result)
    user_states[user_id] = result

    with open(result.tz_path, "r", encoding="utf-8") as f:
        tz_md = f.read()

    preview = tz_md[:1500] + ("..." if len(tz_md) > 1500 else "")

    if result.questions:
        q_text = "\n".join(f"{i+1}. {q}" for i, q in enumerate(result.questions))
        await message.answer(
            f"⚠️ Для завершения ТЗ нужно ответить на вопросы:\n\n{q_text}\n\n"
            f"Ответьте текстом, и я обновлю ТЗ.",
            reply_markup=confirm_tz_kb(result.request_id),
        )
        return

    await message.answer(
        f"✅ ТЗ сформировано:\n\n{preview}\n\n"
        f"Утвердить ТЗ и сгенерировать структуру?",
        reply_markup=confirm_tz_kb(result.request_id),
    )


# --------------------------------------------------------------------------- #
#  Callbacks
# --------------------------------------------------------------------------- #

@router.callback_query(F.data.startswith("tz_approve"))
async def cb_tz_approve(callback: CallbackQuery, state: FSMContext):
    if not auth.is_user_authorized(callback.from_user.id, "telegram"):
        await callback.answer("🔐 Требуется авторизация", show_alert=True)
        return
    request_id = callback.data.split(":")[1]
    user_id = callback.from_user.id
    result = user_states.get(user_id)

    if not result or result.request_id != request_id:
        await callback.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await callback.message.edit_text(f"🤖 [{_llm_name()}] Ваше задание в работе, генерирую структуру курса...")

    result = await pipeline.generate_structure(result)
    user_states[user_id] = result

    with open(result.structure_path, "r", encoding="utf-8") as f:
        struct_md = f.read()

    preview = struct_md[:1500] + ("..." if len(struct_md) > 1500 else "")

    await callback.message.edit_text(
        f"✅ Структура сгенерирована:\n\n{preview}\n\n"
        f"Проверить качество структуры?",
        reply_markup=confirm_structure_kb(request_id),
    )


@router.callback_query(F.data.startswith("struct_approve"))
async def cb_struct_approve(callback: CallbackQuery, state: FSMContext):
    if not auth.is_user_authorized(callback.from_user.id, "telegram"):
        await callback.answer("🔐 Требуется авторизация", show_alert=True)
        return
    request_id = callback.data.split(":")[1]
    user_id = callback.from_user.id
    result = user_states.get(user_id)

    if not result or result.request_id != request_id:
        await callback.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await callback.message.edit_text(f"🤖 [{_llm_name()}] Ваше задание в работе, проверяю качество структуры...")

    result = await pipeline.check_quality(result)
    user_states[user_id] = result

    with open(result.quality_path, "r", encoding="utf-8") as f:
        report = f.read()

    preview = report[:1500] + ("..." if len(report) > 1500 else "")

    if result.quality_status == "approved":
        await callback.message.edit_text(
            f"✅ Структура прошла проверку качества.\n\n{preview}\n\n"
            "Готов опубликовать в Notion?",
            reply_markup=quality_decision_kb(request_id),
        )
    else:
        await callback.message.edit_text(
            f"⚠️ Структура требует доработки.\n\n{preview}\n\n"
            f"Исправить и перегенерировать?",
            reply_markup=quality_decision_kb(request_id),
        )


@router.callback_query(F.data.startswith("publish"))
async def cb_publish(callback: CallbackQuery, state: FSMContext):
    if not auth.is_user_authorized(callback.from_user.id, "telegram"):
        await callback.answer("🔐 Требуется авторизация", show_alert=True)
        return
    request_id = callback.data.split(":")[1]
    user_id = callback.from_user.id
    result = user_states.get(user_id)

    if not result or result.request_id != request_id:
        await callback.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await callback.message.edit_text("🚀 Публикую в Notion...")

    try:
        result = await pipeline.publish(result)
        user_states[user_id] = result
        await callback.message.edit_text(
            f"🎉 Курс опубликован в Notion!\n\n{result.notion_url}"
        )
    except Exception as e:
        await callback.message.edit_text(
            f"❌ Ошибка публикации в Notion: {e}\n\n"
            f"Проверьте настройки NOTION_TOKEN и NOTION_PARENT_PAGE_ID."
        )


@router.callback_query(F.data.startswith("struct_regen") | F.data.startswith("fix"))
async def cb_regen(callback: CallbackQuery, state: FSMContext):
    if not auth.is_user_authorized(callback.from_user.id, "telegram"):
        await callback.answer("🔐 Требуется авторизация", show_alert=True)
        return
    request_id = callback.data.split(":")[1]
    user_id = callback.from_user.id
    result = user_states.get(user_id)

    if not result or result.request_id != request_id:
        await callback.answer("❌ Сессия устарела. Начните заново /new_course")
        return

    await callback.message.edit_text(f"🤖 [{_llm_name()}] Ваше задание в работе, перегенерирую структуру...")

    result = await pipeline.generate_structure(result)
    user_states[user_id] = result

    with open(result.structure_path, "r", encoding="utf-8") as f:
        struct_md = f.read()

    preview = struct_md[:1500] + ("..." if len(struct_md) > 1500 else "")

    await callback.message.edit_text(
        f"✅ Структура перегенерирована:\n\n{preview}\n\n"
        f"Проверить качество?",
        reply_markup=confirm_structure_kb(request_id),
    )
