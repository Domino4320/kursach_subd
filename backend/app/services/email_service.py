import asyncio
from email.message import EmailMessage
import logging
import smtplib
import ssl
from typing import Any, Optional

from app.core.config import settings
from app.core.redis_client import get_async_redis

logger = logging.getLogger(__name__)


class EmailDeliveryService:
    """
    Сервис отправки реальных электронных писем по протоколу SMTP (SSL / STARTTLS).
    Поддерживает динамическую настройку через переменные окружения (.env)
    или через Redis (настройка из веб-интерфейса).
    """

    REDIS_SMTP_CONFIG_KEY = "system:smtp_config"

    @classmethod
    async def get_smtp_config(cls) -> dict[str, Any]:
        """Возвращает актуальные SMTP-настройки (из Redis или из переменных окружения)."""
        cfg = {
            "host": settings.SMTP_HOST.strip(),
            "port": int(settings.SMTP_PORT or 465),
            "user": settings.SMTP_USER.strip(),
            "password": settings.SMTP_PASSWORD.strip(),
            "from_email": (settings.SMTP_FROM_EMAIL or settings.SMTP_USER).strip(),
            "from_name": settings.SMTP_FROM_NAME or "PulsePrice",
            "use_tls": bool(settings.SMTP_USE_TLS),
        }
        try:
            redis = get_async_redis()
            saved = await redis.hgetall(cls.REDIS_SMTP_CONFIG_KEY)
            if saved and saved.get("host") and saved.get("user") and saved.get("password"):
                cfg["host"] = saved["host"].strip()
                cfg["port"] = int(saved.get("port") or 465)
                cfg["user"] = saved["user"].strip()
                cfg["password"] = saved["password"].strip()
                cfg["from_email"] = (saved.get("from_email") or saved["user"]).strip()
                cfg["from_name"] = saved.get("from_name") or "PulsePrice"
        except Exception as exc:
            logger.debug(f"Could not read SMTP config from Redis: {exc}")
        return cfg

    @classmethod
    async def save_smtp_config(
        cls,
        host: str,
        port: int,
        user: str,
        password: str,
        from_email: Optional[str] = None,
        from_name: str = "PulsePrice",
    ) -> dict[str, Any]:
        """Сохраняет SMTP-настройки в Redis для мгновенного применения без перезапуска контейнеров."""
        clean_password = password.replace(" ", "").strip() if "gmail" in host.lower() or "yandex" in host.lower() else password.strip()
        data = {
            "host": host.strip(),
            "port": str(port),
            "user": user.strip(),
            "password": clean_password,
            "from_email": (from_email or user).strip(),
            "from_name": from_name.strip() or "PulsePrice",
        }
        redis = get_async_redis()
        await redis.hset(cls.REDIS_SMTP_CONFIG_KEY, mapping=data)
        return await cls.get_smtp_config()

    @classmethod
    def _send_smtp_sync(
        cls,
        cfg: dict[str, Any],
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"{cfg['from_name']} <{cfg['from_email']}>"
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        host = cfg["host"]
        port = int(cfg["port"])
        user = cfg["user"]
        password = cfg["password"]

        context = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=12, context=context) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=12) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)

    @classmethod
    async def send_verification_email(cls, to_email: str, code: str) -> tuple[bool, Optional[str]]:
        """
        Отправляет реальное письмо с 6-значным кодом подтверждения через SMTP.
        Возвращает (sent_successfully, error_message).
        """
        cfg = await cls.get_smtp_config()
        if not cfg["host"] or not cfg["user"] or not cfg["password"]:
            return (
                False,
                "SMTP-сервер еще не настроен. Укажите параметры почты (SMTP_USER и пароль приложения SMTP_PASSWORD) в форме настройки или в .env.",
            )

        subject = f"{code} — Код подтверждения регистрации в PulsePrice"
        text_body = (
            f"Здравствуйте!\n\n"
            f"Ваш 6-значный код подтверждения электронной почты в сервисе PulsePrice: {code}\n\n"
            f"Код действителен в течение 10 минут.\n"
            f"Если вы не запрашивали этот код, просто проигнорируйте это письмо."
        )
        html_body = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 520px; margin: 0 auto; padding: 32px; border: 1px solid #e2e8f0; border-radius: 16px; background-color: #ffffff;">
            <div style="text-align: center; margin-bottom: 24px;">
                <div style="display: inline-block; width: 48px; height: 48px; line-height: 48px; border-radius: 12px; background-color: #4f46e5; color: #ffffff; font-weight: bold; font-size: 18px;">PP</div>
                <h2 style="margin: 12px 0 4px; color: #0f172a; font-size: 20px;">Подтверждение электронной почты</h2>
                <p style="margin: 0; color: #64748b; font-size: 14px;">Аналитический терминал цен PulsePrice</p>
            </div>
            <p style="color: #334155; font-size: 14px; line-height: 1.6;">
                Здравствуйте! Для завершения регистрации и подтверждения адреса <strong>{to_email}</strong> введите следующий 6-значный код в окне приложения:
            </p>
            <div style="margin: 24px 0; padding: 20px; background-color: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 12px; text-align: center;">
                <span style="font-family: monospace; font-size: 32px; font-weight: 700; letter-spacing: 8px; color: #4f46e5;">{code}</span>
            </div>
            <p style="color: #64748b; font-size: 12px; line-height: 1.5; margin-bottom: 0;">
                Код действителен в течение 10 минут. Если вы не создавали аккаунт в PulsePrice, просто проигнорируйте это сообщение.
            </p>
        </div>
        """

        try:
            await asyncio.to_thread(
                cls._send_smtp_sync,
                cfg,
                to_email,
                subject,
                html_body,
                text_body,
            )
            logger.info(f"Verification email successfully sent via SMTP ({cfg['host']}) to {to_email}")
            return True, None
        except Exception as exc:
            logger.error(f"Failed to send verification email to {to_email}: {exc}")
            return False, f"Ошибка SMTP ({cfg['host']}): {str(exc)}"

    @classmethod
    async def send_email_change_code(cls, to_email: str, new_email: str, code: str) -> tuple[bool, Optional[str]]:
        """
        Отправляет 6-значный код подтверждения смены почты на старый (текущий) адрес пользователя.
        """
        cfg = await cls.get_smtp_config()
        if not cfg["host"] or not cfg["user"] or not cfg["password"]:
            return (
                False,
                "SMTP-сервер еще не настроен. Укажите параметры почты (SMTP_USER и пароль приложения SMTP_PASSWORD) в форме настройки или в .env.",
            )

        subject = f"{code} — Подтверждение смены почты в PulsePrice"
        text_body = (
            f"Здравствуйте!\n\n"
            f"Поступил запрос на смену электронной почты вашего аккаунта PulsePrice с {to_email} на {new_email}.\n"
            f"Ваш 6-значный код подтверждения: {code}\n\n"
            f"Код действителен в течение 10 минут.\n"
            f"Если вы не запрашивали смену почты, проигнорируйте это письмо и смените пароль."
        )
        html_body = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 520px; margin: 0 auto; padding: 32px; border: 1px solid #e2e8f0; border-radius: 16px; background-color: #ffffff;">
            <div style="text-align: center; margin-bottom: 24px;">
                <div style="display: inline-block; width: 48px; height: 48px; line-height: 48px; border-radius: 12px; background-color: #4f46e5; color: #ffffff; font-weight: bold; font-size: 18px;">PP</div>
                <h2 style="margin: 12px 0 4px; color: #0f172a; font-size: 20px;">Подтверждение смены почты</h2>
                <p style="margin: 0; color: #64748b; font-size: 14px;">Аналитический терминал цен PulsePrice</p>
            </div>
            <p style="color: #334155; font-size: 14px; line-height: 1.6;">
                Здравствуйте! Поступил запрос на изменение адреса электронной почты вашего аккаунта с <strong>{to_email}</strong> на <strong>{new_email}</strong>.
                Чтобы подтвердить операцию, введите следующий 6-значный код в настройках профиля:
            </p>
            <div style="margin: 24px 0; padding: 20px; background-color: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 12px; text-align: center;">
                <span style="font-family: monospace; font-size: 32px; font-weight: 700; letter-spacing: 8px; color: #4f46e5;">{code}</span>
            </div>
            <p style="color: #64748b; font-size: 12px; line-height: 1.5; margin-bottom: 0;">
                Код действителен в течение 10 минут. Если вы не запрашивали смену почты, просто проигнорируйте это сообщение.
            </p>
        </div>
        """

        try:
            await asyncio.to_thread(
                cls._send_smtp_sync,
                cfg,
                to_email,
                subject,
                html_body,
                text_body,
            )
            logger.info(f"Email change code successfully sent via SMTP ({cfg['host']}) to {to_email}")
            return True, None
        except Exception as exc:
            logger.error(f"Failed to send email change code to {to_email}: {exc}")
            return False, f"Ошибка SMTP ({cfg['host']}): {str(exc)}"

    @classmethod
    async def send_new_email_verification_code(
        cls,
        new_email: str,
        old_email: str,
        code: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Отправляет 6-значный код подтверждения владения новым адресом почты после подтверждения старого.
        """
        cfg = await cls.get_smtp_config()
        if not cfg["host"] or not cfg["user"] or not cfg["password"]:
            return (
                False,
                "SMTP-сервер еще не настроен. Укажите параметры почты (SMTP_USER и пароль приложения SMTP_PASSWORD) в форме настройки или в .env.",
            )

        subject = f"{code} — Подтверждение новой почты в PulsePrice"
        text_body = (
            f"Здравствуйте!\n\n"
            f"Вы подтвердили смену адреса электронной почты вашего аккаунта PulsePrice с {old_email} на {new_email}.\n"
            f"Для завершения привязки нового адреса введите 6-значный код подтверждения: {code}\n\n"
            f"Код действителен в течение 10 минут.\n"
            f"Если вы не запрашивали эту операцию, просто проигнорируйте письмо."
        )
        html_body = f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 520px; margin: 0 auto; padding: 32px; border: 1px solid #e2e8f0; border-radius: 16px; background-color: #ffffff;">
            <div style="text-align: center; margin-bottom: 24px;">
                <div style="display: inline-block; width: 48px; height: 48px; line-height: 48px; border-radius: 12px; background-color: #4f46e5; color: #ffffff; font-weight: bold; font-size: 18px;">PP</div>
                <h2 style="margin: 12px 0 4px; color: #0f172a; font-size: 20px;">Подтверждение новой почты</h2>
                <p style="margin: 0; color: #64748b; font-size: 14px;">Аналитический терминал цен PulsePrice</p>
            </div>
            <p style="color: #334155; font-size: 14px; line-height: 1.6;">
                Здравствуйте! Для завершения смены адреса с <strong>{old_email}</strong> на <strong>{new_email}</strong> и подтверждения новой почты введите следующий 6-значный код в настройках профиля:
            </p>
            <div style="margin: 24px 0; padding: 20px; background-color: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 12px; text-align: center;">
                <span style="font-family: monospace; font-size: 32px; font-weight: 700; letter-spacing: 8px; color: #4f46e5;">{code}</span>
            </div>
            <p style="color: #64748b; font-size: 12px; line-height: 1.5; margin-bottom: 0;">
                Код действителен в течение 10 минут. Если вы не запрашивали это письмо, просто проигнорируйте его.
            </p>
        </div>
        """

        try:
            await asyncio.to_thread(
                cls._send_smtp_sync,
                cfg,
                new_email,
                subject,
                html_body,
                text_body,
            )
            logger.info(f"New email verification code successfully sent via SMTP ({cfg['host']}) to {new_email}")
            return True, None
        except Exception as exc:
            logger.error(f"Failed to send new email verification code to {new_email}: {exc}")
            return False, f"Ошибка SMTP ({cfg['host']}): {str(exc)}"
