from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def main_menu_kb() -> InlineKeyboardMarkup:
    """Главное меню бота."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🆕 Новый курс", callback_data="new_course"),
            ],
            [
                InlineKeyboardButton(text="📊 Статус", callback_data="status"),
                InlineKeyboardButton(text="🌐 Опубликовать в Notion", callback_data="publish"),
            ],
        ]
    )


def confirm_tz_kb(request_id: str) -> InlineKeyboardMarkup:
    """Клавиатура для утверждения ТЗ."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Утвердить ТЗ", callback_data=f"tz_approve:{request_id}"),
            ],
            [
                InlineKeyboardButton(text="📝 Дополнить", callback_data=f"tz_edit:{request_id}"),
            ],
        ]
    )


def confirm_structure_kb(request_id: str) -> InlineKeyboardMarkup:
    """Клавиатура для утверждения структуры."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Утвердить", callback_data=f"struct_approve:{request_id}"),
            ],
            [
                InlineKeyboardButton(text="🔄 Перегенерировать", callback_data=f"struct_regen:{request_id}"),
            ],
        ]
    )


def quality_decision_kb(request_id: str) -> InlineKeyboardMarkup:
    """Клавиатура после проверки качества."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📤 Опубликовать в Notion", callback_data=f"publish:{request_id}"),
            ],
            [
                InlineKeyboardButton(text="🔄 Исправить", callback_data=f"fix:{request_id}"),
            ],
        ]
    )
