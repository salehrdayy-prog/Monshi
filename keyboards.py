from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def secretary_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 یادداشت جدید"), KeyboardButton(text="📋 یادداشت‌ها")],
            [KeyboardButton(text="➕ کار جدید"), KeyboardButton(text="✅ کارهای من")],
            [KeyboardButton(text="🔔 یادآوری‌ها"), KeyboardButton(text="🤖 پاسخ‌های خودکار")],
            [KeyboardButton(text="⚙️ راهنما")],
        ],
        resize_keyboard=True,
        input_field_placeholder="دستور موردنظرت را بنویس…",
    )


def auto_reply_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ افزودن پاسخ خودکار")],
            [KeyboardButton(text="📃 فهرست پاسخ‌های خودکار")],
            [KeyboardButton(text="🔙 بازگشت به منوی اصلی")],
        ],
        resize_keyboard=True,
        input_field_placeholder="یکی از گزینه‌ها را انتخاب کن…",
    )
