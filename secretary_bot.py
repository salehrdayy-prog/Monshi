import re
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from database import db_pool, get_setting
from keyboards import secretary_menu, auto_reply_menu
from config import settings

bot = Bot(settings.secretary_bot_token)
dp = Dispatcher(storage=MemoryStorage())


class AutoReplyForm(StatesGroup):
    waiting_for_trigger = State()
    waiting_for_reply = State()


def normalize_text(value: str) -> str:
    """Normalize Persian/Arabic characters and whitespace for substring matching."""
    value = value.casefold()
    value = value.replace("ي", "ی").replace("ى", "ی").replace("ك", "ک")
    value = value.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def is_owner(message: Message) -> bool:
    return bool(message.from_user and message.from_user.id == settings.owner_telegram_id)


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
async def start(message: Message, state: FSMContext):
    await state.clear()
    await save_user(message)
    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true" and not is_owner(message):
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
        "/notes نمایش یادداشت‌ها\n"
        "/autoreplies مدیریت پاسخ‌های خودکار\n"
        "/delreply شماره حذف پاسخ خودکار\n"
        "/cancel لغو فرایند جاری"
    )


@dp.message(Command("cancel"))
async def cancel_form(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("عملیات لغو شد.", reply_markup=secretary_menu())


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


async def show_auto_reply_menu(message: Message):
    if not is_owner(message):
        await message.answer("این بخش فقط برای مدیر ربات فعال است.")
        return
    await message.answer(
        "مدیریت پاسخ‌های خودکار\n"
        "در این بخش یک کلمه یا عبارت ثبت می‌کنی و پاسخ دلخواهت را تعیین می‌کنی. "
        "هر پیام خصوصی که آن کلمه یا عبارت را در خودش داشته باشد، پاسخ ثبت‌شده را دریافت می‌کند.",
        reply_markup=auto_reply_menu()
    )


@dp.message(F.text == "🤖 پاسخ‌های خودکار")
async def auto_reply_button(message: Message):
    await show_auto_reply_menu(message)


@dp.message(Command("autoreplies"))
async def auto_reply_command(message: Message):
    await show_auto_reply_menu(message)


@dp.message(F.text == "➕ افزودن پاسخ خودکار")
async def begin_auto_reply(message: Message, state: FSMContext):
    if not is_owner(message):
        await message.answer("این بخش فقط برای مدیر ربات فعال است.")
        return
    await state.set_state(AutoReplyForm.waiting_for_trigger)
    await message.answer(
        "بخش اول — پیام کاربر\n"
        "کلمه یا عبارتی را بنویس که اگر داخل پیام کاربر بود، پاسخ خودکار فعال شود.\n"
        "مثال: سلام"
    )


@dp.message(AutoReplyForm.waiting_for_trigger, F.text)
async def receive_trigger(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    trigger = message.text.strip()
    if not trigger or trigger.startswith("/"):
        await message.answer("یک کلمه یا عبارت معتبر بنویس؛ برای لغو /cancel را بفرست.")
        return
    await state.update_data(trigger_text=trigger)
    await state.set_state(AutoReplyForm.waiting_for_reply)
    await message.answer(
        "بخش دوم — جواب من\n"
        "حالا پاسخی را بنویس که ربات باید برای آن پیام‌ها ارسال کند."
    )


@dp.message(AutoReplyForm.waiting_for_reply, F.text)
async def receive_reply(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    reply_text = message.text.strip()
    if not reply_text or reply_text.startswith("/"):
        await message.answer("متن پاسخ معتبر نیست؛ دوباره پاسخ را بنویس یا /cancel را بفرست.")
        return
    data = await state.get_data()
    row = await db_pool().fetchrow(
        """INSERT INTO auto_replies(owner_id, trigger_text, reply_text)
           VALUES($1,$2,$3) RETURNING id""",
        settings.owner_telegram_id, data["trigger_text"], reply_text
    )
    await state.clear()
    await message.answer(
        f"✅ پاسخ خودکار شماره {row['id']} ذخیره شد.\n"
        f"پیام کاربر: {data['trigger_text']}\n"
        f"جواب من: {reply_text}\n\n"
        "از این به بعد وجود این عبارت در هر پیام خصوصی باعث ارسال پاسخ می‌شود.",
        reply_markup=auto_reply_menu()
    )


@dp.message(F.text == "📃 فهرست پاسخ‌های خودکار")
async def list_auto_replies_button(message: Message):
    if not is_owner(message):
        await message.answer("این بخش فقط برای مدیر ربات فعال است.")
        return
    rows = await db_pool().fetch(
        """SELECT id, trigger_text, reply_text, is_enabled
           FROM auto_replies WHERE owner_id=$1 ORDER BY id DESC LIMIT 50""",
        settings.owner_telegram_id
    )
    if not rows:
        await message.answer("هنوز پاسخی ثبت نکرده‌ای.", reply_markup=auto_reply_menu())
        return
    lines = ["فهرست پاسخ‌های خودکار:"]
    for row in rows:
        status = "فعال" if row["is_enabled"] else "غیرفعال"
        lines.append(
            f"\n#{row['id']} — {status}\n"
            f"پیام کاربر: {row['trigger_text']}\n"
            f"جواب من: {row['reply_text']}"
        )
    lines.append("\nبرای حذف یک مورد: /delreply شماره")
    await message.answer("\n".join(lines), reply_markup=auto_reply_menu())


@dp.message(Command("delreply"))
async def delete_auto_reply(message: Message):
    if not is_owner(message):
        await message.answer("این دستور فقط برای مدیر ربات است.")
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("نمونه: /delreply 2")
        return
    result = await db_pool().execute(
        "DELETE FROM auto_replies WHERE id=$1 AND owner_id=$2",
        int(parts[1]), settings.owner_telegram_id
    )
    await message.answer(
        "پاسخ خودکار حذف شد." if result.endswith("1") else "چنین پاسخی پیدا نشد."
    )


@dp.message(F.text == "🔙 بازگشت به منوی اصلی")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("به منوی اصلی برگشتی.", reply_markup=secretary_menu())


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
async def fallback(message: Message, state: FSMContext):
    if not message.from_user or not message.text:
        return
    current_state = await state.get_state()
    if current_state:
        return
    await save_user(message)
    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true" and not is_owner(message):
        await message.answer("منشی موقتاً غیرفعال است.")
        return

    # Auto-replies are intended for private chats, not groups.
    if message.chat.type == "private" and not is_owner(message):
        auto_enabled = await get_setting("auto_reply_enabled", "true")
        if auto_enabled == "true":
            rows = await db_pool().fetch(
                """SELECT trigger_text, reply_text FROM auto_replies
                   WHERE owner_id=$1 AND is_enabled=TRUE
                   ORDER BY LENGTH(trigger_text) DESC, id ASC""",
                settings.owner_telegram_id
            )
            incoming = normalize_text(message.text)
            for row in rows:
                trigger = normalize_text(row["trigger_text"])
                if trigger and trigger in incoming:
                    await message.answer(row["reply_text"])
                    return

    await message.answer("پیامت دریافت شد. برای دیدن امکانات، /help را بزن.")


@dp.business_message(F.text)
async def business_auto_reply(message: Message):
    """Handle text messages received through the connected Telegram Business account."""
    if message.chat.type != "private":
        return
    if not message.from_user or message.from_user.id == settings.owner_telegram_id:
        return
    connection_id = message.business_connection_id
    if not connection_id:
        return

    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true":
        return

    auto_enabled = await get_setting("auto_reply_enabled", "true")
    if auto_enabled != "true":
        return

    await save_user(message)
    rows = await db_pool().fetch(
        """SELECT id, trigger_text, reply_text FROM auto_replies
           WHERE owner_id=$1 AND is_enabled=TRUE
           ORDER BY LENGTH(trigger_text) DESC, id ASC""",
        settings.owner_telegram_id
    )
    incoming = normalize_text(message.text or "")
    for row in rows:
        trigger = normalize_text(row["trigger_text"])
        if trigger and trigger in incoming:
            await bot.send_message(
                chat_id=message.chat.id,
                text=row["reply_text"],
                business_connection_id=connection_id,
            )
            return


async def run_secretary():
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
