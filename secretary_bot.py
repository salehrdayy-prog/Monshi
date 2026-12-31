from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from database import db_pool, get_setting
from keyboards import secretary_menu
from config import settings

bot = Bot(settings.secretary_bot_token)
dp = Dispatcher()


async def save_user(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    full_name = " ".join(x for x in [user.first_name, user.last_name] if x) or "کاربر"
    await db_pool().execute(
        """INSERT INTO users(telegram_id, username, full_name)
           VALUES($1,$2,$3)
           ON CONFLICT(telegram_id) DO UPDATE SET
             username=EXCLUDED.username, full_name=EXCLUDED.full_name,
             last_seen_at=NOW()""",
        user.id, user.username, full_name
    )


@dp.message(CommandStart())
async def start(message: Message):
    await save_user(message)
    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true" and message.from_user.id != settings.owner_telegram_id:
        await message.answer("منشی موقتاً توسط مدیر غیرفعال شده است.")
        return
    await message.answer(
        "سلام! منشی شخصی شما آماده است. از دکمه‌های زیر استفاده کنید.",
        reply_markup=secretary_menu()
    )


@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "دستورها:\n"
        "/note متن یادداشت\n"
        "/task متن کار\n"
        "/tasks نمایش کارها\n"
        "/done شماره کار\n"
        "/notes نمایش یادداشت‌ها\n\n"
        "برای یادآوری زمان‌دار، در نسخه بعدی قالب تاریخ و ساعت اضافه می‌شود."
    )

@dp.message(Command("note"))
async def add_note(message: Message):
    await save_user(message)
    body = (message.text or "").partition(" ")[2].strip()
    if not body:
        await message.answer("نمونه: /note تماس با مدرسه")
        return
    await db_pool().execute("INSERT INTO notes(owner_id,body) VALUES($1,$2)", message.from_user.id, body)
    await message.answer("یادداشت ذخیره شد. 📝")


@dp.message(Command("notes"))
async def list_notes(message: Message):
    rows = await db_pool().fetch(
        "SELECT id,body,created_at FROM notes WHERE owner_id=$1 ORDER BY id DESC LIMIT 20",
        message.from_user.id
    )
    if not rows:
        await message.answer("هنوز یادداشتی ثبت نکرده‌ای.")
        return
    await message.answer("\n".join(f"#{r['id']} — {r['body']}" for r in rows))


@dp.message(Command("task"))
async def add_task(message: Message):
    await save_user(message)
    body = (message.text or "").partition(" ")[2].strip()
    if not body:
        await message.answer("نمونه: /task آماده‌کردن گزارش")
        return
    row = await db_pool().fetchrow(
        "INSERT INTO tasks(owner_id,body) VALUES($1,$2) RETURNING id",
        message.from_user.id, body
    )
    await message.answer(f"کار شماره {row['id']} ثبت شد. ✅")


@dp.message(Command("tasks"))
async def list_tasks(message: Message):
    rows = await db_pool().fetch(
        "SELECT id,body,is_done FROM tasks WHERE owner_id=$1 ORDER BY id DESC LIMIT 30",
        message.from_user.id
    )
    if not rows:
        await message.answer("کاری ثبت نشده است.")
        return
    await message.answer("\n".join(
        f"{'✅' if r['is_done'] else '⬜'} #{r['id']} — {r['body']}" for r in rows
    ))


@dp.message(Command("done"))
async def finish_task(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("نمونه: /done 3")
        return
    result = await db_pool().execute(
        "UPDATE tasks SET is_done=TRUE WHERE id=$1 AND owner_id=$2",
        int(parts[1]), message.from_user.id
    )
    await message.answer("وضعیت کار به انجام‌شده تغییر کرد." if result.endswith("1") else "این کار پیدا نشد.")


@dp.message(F.text == "📝 یادداشت جدید")
async def note_hint(message: Message):
    await message.answer("برای ثبت یادداشت بنویس:\n/note متن یادداشت")


@dp.message(F.text == "📋 یادداشت‌ها")
async def notes_button(message: Message):
    await list_notes(message)


@dp.message(F.text == "➕ کار جدید")
async def task_hint(message: Message):
    await message.answer("برای ثبت کار بنویس:\n/task متن کار")


@dp.message(F.text == "✅ کارهای من")
async def tasks_button(message: Message):
    await list_tasks(message)


@dp.message(F.text == "🔔 یادآوری‌ها")
async def reminders_button(message: Message):
    await message.answer("بخش یادآوری زمان‌دار در مرحله بعدی به این منو متصل می‌شود.")


@dp.message(F.text == "⚙️ راهنما")
async def help_button(message: Message):
    await help_command(message)


@dp.message()
async def fallback(message: Message):
    if not message.from_user:
        return
    await save_user(message)
    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true" and message.from_user.id != settings.owner_telegram_id:
        await message.answer("منشی موقتاً غیرفعال است.")
        return
    await message.answer("پیامت دریافت شد. برای دیدن امکانات، /help را بزن.")


async def run_secretary():
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
