from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def secretary_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 یادداشت جدید"), KeyboardButton(text="📋 یادداشت‌ها")],
            [KeyboardButton(text="➕ کار جدید"), KeyboardButton(text="✅ کارهای من")],
            [KeyboardButton(text="🔔 یادآوری‌ها"), KeyboardButton(text="⚙️ راهنما")],
        ],
        resize_keyboard=True,
        input_field_placeholder="دستور موردنظرت را بنویس…",
    )
