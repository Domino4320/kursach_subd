import asyncio
import logging
import os
import httpx

from app.core.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("telegram_bot")


async def run_telegram_bot() -> None:
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    backend_url = os.getenv("BACKEND_INTERNAL_URL", "http://backend:8000")

    if not token:
        logger.info(
            "TELEGRAM_BOT_TOKEN не задан в .env — сервис бота работает в режиме Standby (привязка и тест уведомлений доступны прямо через встроенный эмулятор в веб-интерфейсе)."
        )
        while True:
            await asyncio.sleep(3600)

    from aiogram import Bot, Dispatcher, types
    from aiogram.filters import CommandStart, Command
    from aiogram.types import BotCommand

    bot = Bot(token=token)
    dp = Dispatcher()

    # Регистрация подсказок по командам в интерфейсе Telegram
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Запустить бота / привязать аккаунт"),
                BotCommand(command="help", description="Справка по командам и работе бота"),
                BotCommand(command="status", description="Проверить статус привязки аккаунта"),
                BotCommand(command="unlink", description="Отвязать текущий чат от аккаунта"),
            ]
        )
    except Exception as exc:
        logger.warning(f"Не удалось установить команды бота: {exc}")

    @dp.message(CommandStart())
    async def cmd_start(message: types.Message) -> None:
        parts = (message.text or "").split()
        if len(parts) < 2:
            await message.answer(
                "👋 Привет! Я официальный бот аналитического терминала <b>PulsePrice</b>.\n\n"
                "Я мгновенно присылаю вам персональные уведомления, когда:\n"
                "📉 Цена отслеживаемого товара опускается ниже вашего целевого порога\n"
                "📦 Товар снова появляется в наличии на складе\n\n"
                "<b>Доступные команды:</b>\n"
                "🔹 <code>/help</code> — Подробная справка по работе бота\n"
                "🔹 <code>/status</code> — Проверить, к какому аккаунту привязан этот чат\n"
                "🔹 <code>/unlink</code> — Отвязать этот чат от аккаунта (для смены пользователя)\n"
                "🔹 <code>/start КОД</code> — Привязать аккаунт по коду из личного кабинета\n\n"
                "<b>Как привязать аккаунт:</b>\n"
                "1. Откройте PulsePrice → <b>Настройки</b>\n"
                "2. Нажмите <b>«Получить код привязки»</b> (команда скопируется автоматически)\n"
                "3. Отправьте эту команду мне сюда.",
                parse_mode="HTML",
            )
            return

        bind_uuid = parts[1].strip()
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{backend_url}/api/v1/auth/telegram/confirm",
                json={
                    "bind_uuid": bind_uuid,
                    "telegram_chat_id": str(message.chat.id),
                    "telegram_username": message.from_user.username if message.from_user else None,
                },
            )
            if resp.status_code == 200:
                await message.answer(
                    "✅ <b>Аккаунт успешно привязан!</b>\n\n"
                    "Теперь вы будете первыми узнавать о снижении цен и появлении товаров на Wildberries и Ozon.\n"
                    "Проверить статус подключения можно командой <code>/status</code>.",
                    parse_mode="HTML",
                )
            else:
                detail = resp.json().get("detail", "Ошибка привязки")
                await message.answer(
                    f"❌ <b>Не удалось привязать аккаунт:</b> {detail}\n\n"
                    "Сгенерируйте свежий код в личном кабинете PulsePrice и повторите отправку.",
                    parse_mode="HTML",
                )

    @dp.message(Command("help"))
    async def cmd_help(message: types.Message) -> None:
        await message.answer(
            "📖 <b>Справка по командам PulsePrice Bot:</b>\n\n"
            "• <code>/start</code> — Главное меню и приветствие\n"
            "• <code>/start КОД</code> — Привязать аккаунт PulsePrice по коду из настроек\n"
            "• <code>/status</code> — Проверить, к какому профилю привязан этот диалог\n"
            "• <code>/unlink</code> — Отвязать текущий Telegram-чат от аккаунта\n"
            "• <code>/help</code> — Показать эту справку\n\n"
            "💡 <b>Смена аккаунта (перепривязка):</b>\n"
            "Если вы создали новый аккаунт в веб-приложении и хотите подключить этот Telegram к нему, просто зайдите в новый аккаунт, сгенерируйте код в Настройках и отправьте команду <code>/start НОВЫЙ_КОД</code>. Чат автоматически перепривяжется к новому профилю!",
            parse_mode="HTML",
        )

    @dp.message(Command("status"))
    async def cmd_status(message: types.Message) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                resp = await client.get(
                    f"{backend_url}/api/v1/auth/telegram/status",
                    params={"chat_id": str(message.chat.id)},
                )
                if resp.status_code == 200 and resp.json().get("linked"):
                    data = resp.json()
                    email = data.get("email", "—")
                    full_name = data.get("full_name") or "Пользователь"
                    await message.answer(
                        f"✅ <b>Telegram успешно подключен!</b>\n\n"
                        f"👤 Профиль: <b>{full_name}</b>\n"
                        f"📧 Email: <code>{email}</code>\n"
                        f"🆔 Chat ID: <code>{message.chat.id}</code>\n"
                        f"🔔 Уведомления: <b>Активны</b>\n\n"
                        f"Если вы хотите сменить пользователя, отправьте <code>/unlink</code>.",
                        parse_mode="HTML",
                    )
                else:
                    await message.answer(
                        "ℹ️ <b>Этот чат пока не привязан к PulsePrice.</b>\n\n"
                        "Чтобы получать уведомления о ценах:\n"
                        "1. Зайдите в PulsePrice → раздел «Настройки»\n"
                        "2. Нажмите «Получить код привязки»\n"
                        "3. Отправьте скопированную команду <code>/start КОД</code> в этот чат.",
                        parse_mode="HTML",
                    )
            except Exception as exc:
                logger.error(f"Error checking status: {exc}")
                await message.answer("⚠️ Не удалось связаться с сервером. Попробуйте позже.")

    @dp.message(Command("unlink"))
    async def cmd_unlink(message: types.Message) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                resp = await client.post(
                    f"{backend_url}/api/v1/auth/telegram/unlink",
                    json={"telegram_chat_id": str(message.chat.id)},
                )
                if resp.status_code == 200:
                    await message.answer(
                        "✅ <b>Telegram-чат успешно отвязан от аккаунта!</b>\n\n"
                        "Уведомления в этот чат больше приходить не будут.\n"
                        "Чтобы привязать его к новому аккаунту, сгенерируйте код в новом профиле и отправьте:\n"
                        "<code>/start ВАШ_НОВЫЙ_КОД</code>",
                        parse_mode="HTML",
                    )
                else:
                    await message.answer("❌ Ошибка при отвязке. Попробуйте снова.")
            except Exception as exc:
                logger.error(f"Error unlinking: {exc}")
                await message.answer("⚠️ Не удалось связаться с сервером. Попробуйте позже.")

    @dp.message(Command("bind"))
    async def cmd_bind(message: types.Message) -> None:
        await cmd_start(message)

    logger.info("Starting Aiogram Telegram bot polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run_telegram_bot())
