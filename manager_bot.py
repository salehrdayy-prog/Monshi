from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from config import settings
from database import db_pool, get_setting, set_setting
from secretary_bot import bot as secretary_bot

bot = Bot(settings.manager_bot_token)
dp = Dispatcher()


def is_owner(message: Message) -> bool:
    return bool(message.from_user and message.from_user.id == settings.owner_telegram_id)


@dp.message(CommandStart())
async def start(message: Message):
    if not is_owner(message):
        await message.answer("این ربات فقط برای مدیر مجاز است.")
        return
    await message.answer(
        "پنل مدیریت منشی فعال است.\n"
        "/status وضعیت\n"
        "/on فعال‌سازی منشی\n"
        "/off غیرفعال‌سازی منشی\n"
        "/users تعداد کاربران\n"
        "/announce متن پیام برای ارسال به کاربران"
    )


@dp.message(Command("status"))
async def status(message: Message):
    if not is_owner(message):
        return
    enabled = await get_setting("secretary_enabled", "true")
    users = await db_pool().fetchval("SELECT COUNT(*) FROM users")
    rules = await db_pool().fetchval(
        "SELECT COUNT(*) FROM auto_replies WHERE owner_id=$1",
        settings.owner_telegram_id
    )
    steps = await db_pool().fetchval(
        """SELECT COUNT(*) FROM auto_reply_steps s
           JOIN auto_replies r ON r.id=s.rule_id WHERE r.owner_id=$1""",
        settings.owner_telegram_id
    )
    await message.answer(
        f"وضعیت منشی: {'فعال' if enabled == 'true' else 'غیرفعال'}\\n"
        f"کاربران ثبت‌شده: {users}\\n"
        f"قوانین پاسخ خودکار: {rules}\\n"
        f"مراحل زنجیره پاسخ: {steps}"
    )


@dp.message(Command("on"))
async def turn_on(message: Message):
    if not is_owner(message):
        return
    await set_setting("secretary_enabled", "true")
    await message.answer("منشی فعال شد.")


@dp.message(Command("off"))
async def turn_off(message: Message):
    if not is_owner(message):
        return
    await set_setting("secretary_enabled", "false")
    await message.answer("منشی غیرفعال شد.")


@dp.message(Command("users"))
async def users(message: Message):
    if not is_owner(message):
        return
    rows = await db_pool().fetch(
        "SELECT full_name, username, telegram_id FROM users ORDER BY last_seen_at DESC LIMIT 20"
    )
    if not rows:
        await message.answer("هنوز کاربری ثبت نشده است.")
        return
    lines = []
    for r in rows:
        handle = f"@{r['username']}" if r["username"] else "بدون نام‌کاربری"
        lines.append(f"{r['full_name']} | {handle} | {r['telegram_id']}")
    await message.answer("\n".join(lines))


@dp.message(Command("announce"))
async def announce(message: Message):
    if not is_owner(message):
        return
    body = (message.text or "").partition(" ")[2].strip()
    if not body:
        await message.answer("نمونه: /announce اطلاعیه جدید")
        return
    ids = await db_pool().fetch("SELECT telegram_id FROM users")
    sent = 0
    failed = 0
    for row in ids:
        try:
            await secretary_bot.send_message(row["telegram_id"], body)
            sent += 1
        except Exception:
            failed += 1
    await message.answer(f"ارسال تمام شد. موفق: {sent} | ناموفق: {failed}")


async def run_manager():
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
