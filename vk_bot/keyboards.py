from vkbottle import Keyboard, KeyboardButtonColor, Text


def main_menu_kb() -> str:
    """Главное меню ВК-бота (JSON для keyboard)."""
    keyboard = (
        Keyboard(inline=True)
        .add(Text(label="🆕 Новый курс", payload={"cmd": "new_course"}), color=KeyboardButtonColor.PRIMARY)
        .row()
        .add(Text(label="📊 Статус", payload={"cmd": "status"}), color=KeyboardButtonColor.SECONDARY)
        .add(Text(label="🌐 Опубликовать", payload={"cmd": "publish"}), color=KeyboardButtonColor.SECONDARY)
    )
    return keyboard.get_json()


def confirm_tz_kb(request_id: str) -> str:
    keyboard = (
        Keyboard(inline=True)
        .add(Text(label="✅ Утвердить ТЗ", payload={"cmd": "tz_approve", "rid": request_id}), color=KeyboardButtonColor.POSITIVE)
        .row()
        .add(Text(label="📝 Дополнить", payload={"cmd": "tz_edit", "rid": request_id}), color=KeyboardButtonColor.SECONDARY)
    )
    return keyboard.get_json()


def confirm_structure_kb(request_id: str) -> str:
    keyboard = (
        Keyboard(inline=True)
        .add(Text(label="✅ Утвердить", payload={"cmd": "struct_approve", "rid": request_id}), color=KeyboardButtonColor.POSITIVE)
        .row()
        .add(Text(label="🔄 Перегенерировать", payload={"cmd": "struct_regen", "rid": request_id}), color=KeyboardButtonColor.SECONDARY)
    )
    return keyboard.get_json()


def quality_decision_kb(request_id: str) -> str:
    keyboard = (
        Keyboard(inline=True)
        .add(Text(label="📤 Опубликовать в Notion", payload={"cmd": "publish", "rid": request_id}), color=KeyboardButtonColor.POSITIVE)
        .row()
        .add(Text(label="🔄 Исправить", payload={"cmd": "fix", "rid": request_id}), color=KeyboardButtonColor.SECONDARY)
    )
    return keyboard.get_json()
