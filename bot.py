import os
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message, Update
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")

if not BOT_TOKEN or not ADMIN_ID or not WEBHOOK_URL or not WEBHOOK_SECRET:
    raise RuntimeError("Missing environment variables")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class ReportForm(StatesGroup):
    username = State()
    reason = State()
    count = State()


def is_admin(message: Message):
    return message.from_user and message.from_user.id == ADMIN_ID


@dp.message(Command("start"))
async def start(message: Message):
    if not is_admin(message):
        await message.answer("⛔ Access Denied!")
        return

    await message.answer(
        "Welcome, Admin!\n\n"
        "/report - Start Report Assistant\n"
        "/cancel - Cancel Process"
    )


@dp.message(Command("report"))
async def report(message: Message, state: FSMContext):
    if not is_admin(message):
        await message.answer("⛔ Access Denied!")
        return

    await state.clear()
    await state.set_state(ReportForm.username)

    await message.answer(
        "📋 Report Assistant Started!\n\n"
        "Please enter the Telegram username:"
    )


@dp.message(ReportForm.username)
async def get_username(message: Message, state: FSMContext):
    if not is_admin(message):
        await state.clear()
        return

    username = (message.text or "").strip()

    if not username.startswith("@") or len(username) < 2:
        await message.answer(
            "❌ Invalid username!\n"
            "Example: @username"
        )
        return

    await state.update_data(username=username)
    await state.set_state(ReportForm.reason)

    await message.answer(
        "📝 Please enter the genuine reason for this report:"
    )


@dp.message(ReportForm.reason)
async def get_reason(message: Message, state: FSMContext):
    if not is_admin(message):
        await state.clear()
        return

    reason = (message.text or "").strip()

    if not reason:
        await message.answer("❌ Reason cannot be empty.")
        return

    await state.update_data(reason=reason)
    await state.set_state(ReportForm.count)

    await message.answer(
        "🔢 How many report drafts do you want to prepare?"
    )


@dp.message(ReportForm.count)
async def get_count(message: Message, state: FSMContext):
    if not is_admin(message):
        await state.clear()
        return

    try:
        count = int((message.text or "").strip())
        if not 1 <= count <= 100:
            raise ValueError
    except ValueError:
        await message.answer(
            "❌ Enter a valid number between 1 and 100."
        )
        return

    data = await state.get_data()

    username = data["username"]
    reason = data["reason"]

    await message.answer(
        "✅ Report Draft Created Successfully!\n\n"
        f"👤 Username: {username}\n"
        f"📝 Reason: {reason}\n"
        f"🔢 Requested Drafts: {count}\n\n"
        "⚠️ These are report drafts only. "
        "No reports have been submitted automatically.\n\n"
        "Please use Telegram's official reporting options "
        "to submit a genuine report."
    )

    for i in range(1, count + 1):
        await message.answer(
            f"📩 REPORT DRAFT #{i}\n\n"
            f"Username: {username}\n"
            f"Reason: {reason}"
        )

    await state.clear()


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    if not is_admin(message):
        await message.answer("⛔ Access Denied!")
        return

    await state.clear()
    await message.answer("✅ Process cancelled successfully.")


async def webhook_handler(request):
    if (
        request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token"
        ) != WEBHOOK_SECRET
    ):
        raise web.HTTPForbidden()

    try:
        data = await request.json()
        update = Update.model_validate(
            data,
            context={"bot": bot}
        )
        await dp.feed_update(bot, update)

    except Exception:
        logging.exception("Webhook update failed")

    return web.Response(text="OK")


async def health(request):
    return web.Response(text="Bot is running!")


async def on_startup(app):
    await bot.set_webhook(
        url=f"{WEBHOOK_URL}/webhook",
        secret_token=WEBHOOK_SECRET,
        allowed_updates=dp.resolve_used_update_types()
    )


async def on_shutdown(app):
    await bot.delete_webhook()
    await bot.session.close()


app = web.Application()

app.router.add_get("/", health)
app.router.add_post("/webhook", webhook_handler)

app.on_startup.append(on_startup)
app.on_shutdown.append(on_shutdown)


if __name__ == "__main__":
    web.run_app(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "10000"))
    )
