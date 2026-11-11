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
            "TELEGRAM_BOT_TOKEN не задан в .env — сервис бота работает в режиме Standby (привязка и тест алертов доступны прямо через встроенный эмулятор в веб-интерфейсе)."
        )
        while True:
            await asyncio.sleep(3600)

    from aiogram import Bot, Dispatcher, types
    from aiogram.filters import CommandStart, Command

    bot = Bot(token=token)
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def cmd_start(message: types.Message) -> None:
        parts = (message.text or "").split()
        if len(parts) < 2:
            await message.answer(
                "👋 Привет! Я бот аналитического терминала <b>PulsePrice</b>.\n\n"
                "Чтобы привязать аккаунт (UC-03), скопируйте команду с временным UUID в личном кабинете и отправьте мне:\n"
                "<code>/start ВАШ_UUID</code>",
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
                    "✅ <b>Аккаунт успешно привязан!</b>\n"
                    "Теперь я буду присылать вам приоритетные уведомления при падении цен ниже целевого порога и появлении товаров в наличии.",
                    parse_mode="HTML",
                )
            else:
                detail = resp.json().get("detail", "Ошибка привязки")
                await message.answer(f"❌ Не удалось привязать аккаунт: {detail}")

    @dp.message(Command("bind"))
    async def cmd_bind(message: types.Message) -> None:
        await cmd_start(message)

    logger.info("Starting Aiogram Telegram bot polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run_telegram_bot())
