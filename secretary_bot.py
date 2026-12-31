import html
import logging
import re

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from config import settings
from database import db_pool, get_setting
from keyboards import auto_reply_menu, secretary_menu

bot = Bot(settings.secretary_bot_token)
dp = Dispatcher(storage=MemoryStorage())


class AutoReplyForm(StatesGroup):
    waiting_for_trigger = State()
    waiting_for_reply = State()
    waiting_for_next_trigger = State()
    waiting_for_next_reply = State()
    waiting_for_step_action = State()
    waiting_for_option_trigger = State()
    waiting_for_option_reply = State()


def normalize_text(value: str) -> str:
    value = value.casefold()
    value = value.replace("ي", "ی").replace("ى", "ی").replace("ك", "ک")
    value = value.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


async def answer_bold(message: Message, text: str, **kwargs):
    return await message.answer(f"<b>{html.escape(str(text))}</b>", parse_mode="HTML", **kwargs)

async def bold_business_message(message: Message) -> None:
    if not message.text or not message.business_connection_id:
        return
    try:
        await bot.edit_message_text(chat_id=message.chat.id, message_id=message.message_id,
                                    business_connection_id=message.business_connection_id,
                                    text=f"<b>{html.escape(message.text)}</b>", parse_mode="HTML")
    except TelegramBadRequest as exc:
        logging.warning("Could not bold Business message chat_id=%s message_id=%s: %s", message.chat.id, message.message_id, exc)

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


async def send_business_reply(message: Message, text: str) -> Message:
    return await bot.send_message(
        chat_id=message.chat.id,
        text=f"<b>{html.escape(text)}</b>",
        parse_mode="HTML",
        business_connection_id=message.business_connection_id,
    )


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await save_user(message)
    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true" and not is_owner(message):
        await answer_bold(message, "منشی موقتاً توسط مدیر غیرفعال شده است.")
        return
    await answer_bold(message, 
        "سلام! منشی شخصی شما آماده است. از دکمه‌های زیر استفاده کنید.",
        reply_markup=secretary_menu()
    )


@dp.message(Command("help"))
async def help_command(message: Message):
    await answer_bold(message, 
        "دستورها:\n"
        "/autoreplies مدیریت پاسخ‌های خودکار و زنجیره گفتگو\n"
        "/delreply شماره حذف پاسخ خودکار\n"
        "/cancel لغو فرایند جاری\n"
        "/finish پایان ساخت زنجیره پاسخ"
    )


@dp.message(Command("cancel"))
async def cancel_form(message: Message, state: FSMContext):
    await state.clear()
    await answer_bold(message, "عملیات لغو شد.", reply_markup=secretary_menu())


async def show_auto_reply_menu(message: Message):
    if not is_owner(message):
        await answer_bold(message, "این بخش فقط برای مدیر ربات فعال است.")
        return
    await answer_bold(message, 
        "مدیریت پاسخ‌های خودکار و زنجیره گفتگو\n"
        "برای هر مرحله می‌توانی چند پاسخ احتمالی با جواب‌های متفاوت تعریف کنی. "
        "لازم نیست مخاطب پیام منشی را ریپلای کند؛ کافی است عبارت را در پیام بعدی خودش بنویسد.",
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
        await answer_bold(message, "این بخش فقط برای مدیر ربات فعال است.")
        return
    await state.clear()
    await state.set_state(AutoReplyForm.waiting_for_trigger)
    await answer_bold(message, 
        "مرحله اول — پیام کاربر\n"
        "عبارت یا کلمه‌ای را بنویس که با وجود آن در پیام خصوصی، پاسخ خودکار شروع شود.\n"
        "مثال: سلام"
    )


@dp.message(AutoReplyForm.waiting_for_trigger, F.text)
async def receive_trigger(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    trigger = message.text.strip()
    if not trigger or trigger.startswith("/"):
        await answer_bold(message, "یک عبارت معتبر بنویس؛ برای لغو /cancel را بفرست.")
        return
    await state.update_data(trigger_text=trigger)
    await state.set_state(AutoReplyForm.waiting_for_reply)
    await answer_bold(message, "مرحله اول — جواب من\nحالا پاسخ منشی را بنویس.")


@dp.message(AutoReplyForm.waiting_for_reply, F.text)
async def receive_reply(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    reply_text = message.text.strip()
    if not reply_text or reply_text.startswith("/"):
        await answer_bold(message, "متن پاسخ معتبر نیست؛ دوباره بنویس یا /cancel را بفرست.")
        return
    data = await state.get_data()
    row = await db_pool().fetchrow(
        """INSERT INTO auto_replies(owner_id, trigger_text, reply_text)
           VALUES($1,$2,$3) RETURNING id""",
        settings.owner_telegram_id, data["trigger_text"], reply_text
    )
    await state.update_data(rule_id=row["id"], next_step_order=1)
    await state.set_state(AutoReplyForm.waiting_for_next_trigger)
    await answer_bold(message, 
        f"✅ قانون شماره {row['id']} ذخیره شد.\n"
        f"پیام کاربر: {data['trigger_text']}\nجواب من: {reply_text}\n\n"
        "حالا عبارت پاسخ مخاطب به همین پیام منشی را وارد کن تا مرحله بعد ساخته شود.\n"
        "مثال: آره\n\n"
        "اگر مرحله دیگری نمی‌خواهی، /finish را بفرست."
    )


@dp.message(AutoReplyForm.waiting_for_next_trigger, F.text)
async def receive_next_trigger(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    trigger = message.text.strip()
    if trigger == "/finish":
        data = await state.get_data()
        await state.clear()
        await answer_bold(message, 
            f"✅ ساخت زنجیره قانون شماره {data['rule_id']} تمام شد.",
            reply_markup=auto_reply_menu()
        )
        return
    if not trigger or trigger.startswith("/"):
        await answer_bold(message, "عبارت مرحله بعد را بنویس یا برای پایان /finish را بفرست.")
        return
    await state.update_data(step_trigger=trigger)
    await state.set_state(AutoReplyForm.waiting_for_next_reply)
    await answer_bold(message, 
        f"عبارت پاسخ مخاطب: {trigger}\n"
        "حالا بنویس منشی در جواب آن چه پیامی ارسال کند."
    )


@dp.message(AutoReplyForm.waiting_for_next_reply, F.text)
async def receive_next_reply(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    reply_text = message.text.strip()
    if not reply_text or reply_text.startswith("/"):
        await answer_bold(message, "متن پاسخ معتبر نیست؛ دوباره بنویس یا /cancel را بفرست.")
        return
    data = await state.get_data()
    await db_pool().execute(
        """INSERT INTO auto_reply_steps(rule_id, step_order, trigger_text, reply_text)
           VALUES($1,$2,$3,$4)""",
        data["rule_id"], data["next_step_order"], data["step_trigger"], reply_text
    )
    current_order = data["next_step_order"]
    next_order = current_order + 1
    await state.update_data(last_step_order=current_order, next_step_order=next_order)
    await state.set_state(AutoReplyForm.waiting_for_step_action)
    await answer_bold(message, 
        f"✅ مرحله {current_order} ذخیره شد.\n"
        f"اگر مخاطب عبارت «{data['step_trigger']}» را بفرستد، منشی می‌گوید: «{reply_text}».\n\n"
        "برای پاسخ احتمالی دیگری در همین مرحله، /option را بفرست.\n"
        "برای ساخت مرحله بعد، عبارت جدید مخاطب را بنویس.\n"
        "برای پایان زنجیره، /finish را بفرست."
    )


@dp.message(AutoReplyForm.waiting_for_step_action, F.text)
async def choose_step_action(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    value = message.text.strip()
    data = await state.get_data()
    if value == "/finish":
        await state.clear()
        await answer_bold(message, f"✅ ساخت زنجیره قانون شماره {data['rule_id']} تمام شد.", reply_markup=auto_reply_menu())
        return
    if value == "/option":
        await state.set_state(AutoReplyForm.waiting_for_option_trigger)
        await answer_bold(message, f"عبارت جایگزین برای مرحله {data['last_step_order']} را بنویس.")
        return
    if not value or value.startswith("/"):
        await answer_bold(message, "عبارت مرحله بعد را بنویس، /option یا /finish را بفرست.")
        return
    await state.update_data(step_trigger=value)
    await state.set_state(AutoReplyForm.waiting_for_next_reply)
    await answer_bold(message, f"مرحله {data['next_step_order']} — عبارت مخاطب: {value}\nحالا پاسخ منشی را بنویس.")

@dp.message(AutoReplyForm.waiting_for_option_trigger, F.text)
async def receive_option_trigger(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    trigger = message.text.strip()
    if not trigger or trigger.startswith("/"):
        await answer_bold(message, "یک عبارت معتبر بنویس؛ برای لغو /cancel را بفرست.")
        return
    await state.update_data(option_trigger=trigger)
    await state.set_state(AutoReplyForm.waiting_for_option_reply)
    await answer_bold(message, f"اگر مخاطب گفت «{trigger}»، منشی چه جوابی بدهد؟")

@dp.message(AutoReplyForm.waiting_for_option_reply, F.text)
async def receive_option_reply(message: Message, state: FSMContext):
    if not is_owner(message):
        await state.clear()
        return
    reply_text = message.text.strip()
    if not reply_text or reply_text.startswith("/"):
        await answer_bold(message, "متن پاسخ معتبر نیست؛ دوباره بنویس یا /cancel را بفرست.")
        return
    data = await state.get_data()
    await db_pool().execute(
        """INSERT INTO auto_reply_options(rule_id, step_order, trigger_text, reply_text)
           VALUES($1,$2,$3,$4)
           ON CONFLICT(rule_id, step_order, trigger_text) DO UPDATE SET reply_text=EXCLUDED.reply_text""",
        data["rule_id"], data["last_step_order"], data["option_trigger"], reply_text,
    )
    await state.set_state(AutoReplyForm.waiting_for_step_action)
    await answer_bold(message, f"✅ پاسخ جایگزین ذخیره شد.\nعبارت مخاطب: {data['option_trigger']}\nپاسخ منشی: {reply_text}\n\nبرای پاسخ دیگر /option، مرحله بعد را بنویس، یا /finish را بفرست.")

@dp.message(F.text == "📃 فهرست پاسخ‌های خودکار")
async def list_auto_replies_button(message: Message):
    if not is_owner(message):
        await answer_bold(message, "این بخش فقط برای مدیر ربات فعال است.")
        return
    rows = await db_pool().fetch(
        """SELECT id, trigger_text, reply_text, is_enabled
           FROM auto_replies WHERE owner_id=$1 ORDER BY id DESC LIMIT 50""",
        settings.owner_telegram_id
    )
    if not rows:
        await answer_bold(message, "هنوز قانونی ثبت نکرده‌ای.", reply_markup=auto_reply_menu())
        return
    lines = ["فهرست پاسخ‌های خودکار:"]
    for row in rows:
        lines.append(
            f"\n#{row['id']} — {'فعال' if row['is_enabled'] else 'غیرفعال'}\n"
            f"اگر پیام شامل «{row['trigger_text']}» بود:\nمنشی: {row['reply_text']}"
        )
        steps = await db_pool().fetch(
            """SELECT step_order, trigger_text, reply_text
               FROM auto_reply_steps WHERE rule_id=$1 ORDER BY step_order""",
            row["id"]
        )
        for step in steps:
            lines.append(
                f"\n  مرحله {step['step_order']}: اگر مخاطب گفت "
                f"«{step['trigger_text']}» → منشی: {step['reply_text']}"
            )
            options = await db_pool().fetch(
                """SELECT trigger_text, reply_text FROM auto_reply_options WHERE rule_id=$1 AND step_order=$2 ORDER BY id""",
                row["id"], step["step_order"]
            )
            for option in options:
                lines.append(f"\n    پاسخ جایگزین: «{option['trigger_text']}» → منشی: {option['reply_text']}")
    lines.append("\nبرای حذف یک قانون کامل: /delreply شماره")
    await answer_bold(message, "\n".join(lines), reply_markup=auto_reply_menu())


@dp.message(Command("delreply"))
async def delete_auto_reply(message: Message):
    if not is_owner(message):
        await answer_bold(message, "این دستور فقط برای مدیر ربات است.")
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit():
        await answer_bold(message, "نمونه: /delreply 2")
        return
    result = await db_pool().execute(
        "DELETE FROM auto_replies WHERE id=$1 AND owner_id=$2",
        int(parts[1]), settings.owner_telegram_id
    )
    await answer_bold(message, 
        "قانون و تمام مراحل زنجیره آن حذف شد."
        if result.endswith("1") else "چنین قانونی پیدا نشد."
    )


@dp.message(F.text == "🔙 بازگشت به منوی اصلی")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await answer_bold(message, "به منوی اصلی برگشتی.", reply_markup=secretary_menu())


@dp.message(F.text == "⚙️ راهنما")
async def help_button(message: Message):
    await help_command(message)


@dp.message()
async def fallback(message: Message, state: FSMContext):
    if not message.from_user or not message.text:
        return
    if await state.get_state():
        return
    await save_user(message)
    enabled = await get_setting("secretary_enabled", "true")
    if enabled != "true" and not is_owner(message):
        await answer_bold(message, "منشی موقتاً غیرفعال است.")
        return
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
                    await answer_bold(message, row["reply_text"])
                    return
    await answer_bold(message, "پیامت دریافت شد. برای دیدن امکانات، /help را بزن.")


@dp.business_message(F.text)
async def business_auto_reply(message: Message):
    if message.chat.type != "private":
        return
    connection_id = message.business_connection_id
    if not connection_id:
        return
    await bold_business_message(message)
    if not message.from_user or message.from_user.id == settings.owner_telegram_id:
        return
    if await get_setting("secretary_enabled", "true") != "true":
        return
    if await get_setting("auto_reply_enabled", "true") != "true":
        return
    await save_user(message)
    incoming = normalize_text(message.text or "")
    session = await db_pool().fetchrow(
        """SELECT rule_id, next_step_order FROM business_reply_sessions
           WHERE business_connection_id=$1 AND chat_id=$2""",
        connection_id, message.chat.id
    )
    if session:
        step_order = session["next_step_order"]
        candidates = await db_pool().fetch(
            """SELECT trigger_text, reply_text FROM auto_reply_steps WHERE rule_id=$1 AND step_order=$2
               UNION ALL
               SELECT trigger_text, reply_text FROM auto_reply_options WHERE rule_id=$1 AND step_order=$2""",
            session["rule_id"], step_order,
        )
        matches = [item for item in candidates if normalize_text(item["trigger_text"]) in incoming]
        if not matches:
            return
        selected = max(matches, key=lambda item: len(normalize_text(item["trigger_text"])))
        await send_business_reply(message, selected["reply_text"])
        next_order = step_order + 1
        has_next = await db_pool().fetchval(
            "SELECT EXISTS(SELECT 1 FROM auto_reply_steps WHERE rule_id=$1 AND step_order=$2)",
            session["rule_id"], next_order,
        )
        if has_next:
            await db_pool().execute(
                """UPDATE business_reply_sessions SET next_step_order=$1, updated_at=NOW()
                   WHERE business_connection_id=$2 AND chat_id=$3""",
                next_order, connection_id, message.chat.id,
            )
        else:
            await db_pool().execute(
                "DELETE FROM business_reply_sessions WHERE business_connection_id=$1 AND chat_id=$2",
                connection_id, message.chat.id,
            )
        return
    rows = await db_pool().fetch(
        """SELECT id, trigger_text, reply_text FROM auto_replies
           WHERE owner_id=$1 AND is_enabled=TRUE ORDER BY LENGTH(trigger_text) DESC, id ASC""",
        settings.owner_telegram_id,
    )
    for row in rows:
        trigger = normalize_text(row["trigger_text"])
        if trigger and trigger in incoming:
            await send_business_reply(message, row["reply_text"])
            has_steps = await db_pool().fetchval(
                "SELECT EXISTS(SELECT 1 FROM auto_reply_steps WHERE rule_id=$1 AND step_order=1)",
                row["id"],
            )
            if has_steps:
                await db_pool().execute(
                    """INSERT INTO business_reply_sessions(
                           business_connection_id, chat_id, rule_id, next_step_order, expected_message_id, updated_at
                       ) VALUES($1,$2,$3,1,0,NOW())
                       ON CONFLICT(business_connection_id, chat_id) DO UPDATE SET
                           rule_id=EXCLUDED.rule_id, next_step_order=1, expected_message_id=0, updated_at=NOW()""",
                    connection_id, message.chat.id, row["id"],
                )
            else:
                await db_pool().execute(
                    "DELETE FROM business_reply_sessions WHERE business_connection_id=$1 AND chat_id=$2",
                    connection_id, message.chat.id,
                )
            return


async def run_secretary():
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
