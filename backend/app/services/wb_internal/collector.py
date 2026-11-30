import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Optional

from playwright.async_api import Playwright, async_playwright
from playwright_stealth import Stealth

from app.services.wb_internal.context import WBContext
from app.services.wb_internal.dto import WBContextSession

logger = logging.getLogger(__name__)

REDIS_WB_SESSION_KEY = "wb:internal_api:context_session:v1"
REDIS_WB_SESSION_TTL_SEC = 1800


class WBTokenCollector:
    """
    Пул браузерных контекстов с жестким ограничением по воркерам (Semaphore + Queue),
    чтобы избежать перегрузки памяти и блокировок со стороны антибота WB.
    Поддерживает кэширование активной сессии в памяти и Redis для мгновенного
    доступа между FastAPI и Celery-воркерами.
    """

    def __init__(
        self,
        cookie_page_url: str = "https://www.wildberries.by",
        contexts_count: int = 2,
        max_concurrent_workers: int = 3,
        base_data_dir: str | Path = "/tmp/pulseprice_wb_profiles",
        headless: Optional[bool] = None,
    ) -> None:
        self.contexts_count: int = max(1, min(contexts_count, 3))
        self.max_concurrent_workers: int = max(1, min(max_concurrent_workers, 5))
        self.cookie_page_url: str = cookie_page_url
        self.base_data_dir: Path = Path(base_data_dir)
        if headless is None:
            self.headless: bool = not bool(os.environ.get("DISPLAY"))
        else:
            self.headless = headless

        self.context_pool: asyncio.Queue[WBContext] = asyncio.Queue(maxsize=self.contexts_count)
        self.worker_semaphore: asyncio.Semaphore = asyncio.Semaphore(self.max_concurrent_workers)
        self.playwright: Playwright | None = None
        self._contexts: list[WBContext] = []
        self._lock: asyncio.Lock = asyncio.Lock()
        self._refresh_lock: asyncio.Lock = asyncio.Lock()
        self._is_initialized: bool = False
        self._cached_session: Optional[WBContextSession] = None

    async def _load_session_from_redis(self) -> Optional[WBContextSession]:
        try:
            from app.core.redis_client import get_async_redis

            r = get_async_redis()
            raw = await r.get(REDIS_WB_SESSION_KEY)
            if raw:
                data = json.loads(raw)
                if data.get("token"):
                    session = WBContextSession(
                        token=data["token"],
                        user_agent=data["user_agent"],
                        cookies=data["cookies"],
                        headers=data["headers"],
                    )
                    self._cached_session = session
                    return session
        except Exception as exc:
            logger.debug(f"Redis WB session cache read skipped: {exc}")
        return None

    async def _save_session_to_redis(self, session: WBContextSession) -> None:
        self._cached_session = session
        if not session.token:
            return
        try:
            from app.core.redis_client import get_async_redis

            r = get_async_redis()
            payload = json.dumps(
                {
                    "token": session.token,
                    "user_agent": session.user_agent,
                    "cookies": session.cookies,
                    "headers": session.headers,
                }
            )
            await r.set(REDIS_WB_SESSION_KEY, payload, ex=REDIS_WB_SESSION_TTL_SEC)
        except Exception as exc:
            logger.debug(f"Redis WB session cache write skipped: {exc}")

    async def fill_context_pool(self) -> None:
        async with self._lock:
            if self._is_initialized:
                return

            stealth = Stealth()
            pw_manager = stealth.use_async(async_playwright())
            self.playwright = await pw_manager.start()

            args = [
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ]

            user_agents = [
                (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
                ),
                (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
                ),
                (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
                ),
            ]

            pid_suffix = os.getpid()
            for i in range(self.contexts_count):
                data_dir = self.base_data_dir / f"worker_{pid_suffix}_profile_{i}"
                data_dir.mkdir(parents=True, exist_ok=True)
                ua = user_agents[i % len(user_agents)]
                locale = "ru-RU"

                context = await self.playwright.chromium.launch_persistent_context(
                    user_data_dir=str(data_dir),
                    headless=self.headless,
                    args=args,
                    user_agent=ua,
                    viewport={"width": 1366, "height": 768},
                    locale=locale,
                    timezone_id="Europe/Minsk",
                )
                await stealth.apply_stealth_async(context)
                wb_ctx = WBContext(
                    playwright_context=context,
                    data_directory=str(data_dir),
                    user_agent=ua,
                    page_url=self.cookie_page_url,
                    locale=locale,
                )
                self._contexts.append(wb_ctx)
                await self.context_pool.put(wb_ctx)

            self._is_initialized = True

    async def get_session_data(
        self, cookie_name: str = "x_wbaas_token"
    ) -> WBContextSession:
        """
        Возвращает активную сессию из кэша (in-memory / Redis) или запрашивает
        свободный контекст из пула браузеров.
        """
        if self._cached_session and self._cached_session.token:
            return self._cached_session

        redis_sess = await self._load_session_from_redis()
        if redis_sess and redis_sess.token:
            return redis_sess

        if not self._is_initialized:
            await self.fill_context_pool()

        wb_context = await self.context_pool.get()
        try:
            session = await wb_context.get_session_data(cookie_name=cookie_name)
            await self._save_session_to_redis(session)
            return session
        finally:
            await self.context_pool.put(wb_context)

    async def refresh_session_data(
        self,
        cookie_name: str = "x_wbaas_token",
        failed_token: str | None = None,
    ) -> WBContextSession:
        """
        Принудительно обновляет антибот-токен через свободный браузерный контекст
        и синхронизирует его в кэше. Использует single-flight блокировку, чтобы
        параллельные запросы не перезапускали браузер повторно после свежего обновления.
        """
        async with self._refresh_lock:
            if (
                failed_token
                and self._cached_session
                and self._cached_session.token
                and self._cached_session.token != failed_token
            ):
                return self._cached_session

            if not self._is_initialized:
                await self.fill_context_pool()

            wb_context = await self.context_pool.get()
            try:
                session = await wb_context.refresh_session_data(cookie_name=cookie_name)
                await self._save_session_to_redis(session)
                return session
            finally:
                await self.context_pool.put(wb_context)

    async def get_token(self, cookie_name: str = "x_wbaas_token") -> str | None:
        session = await self.get_session_data(cookie_name=cookie_name)
        return session.token

    async def refresh_token(self, cookie_name: str = "x_wbaas_token") -> str | None:
        session = await self.refresh_session_data(cookie_name=cookie_name)
        return session.token

    async def close(self) -> None:
        """Закрывает все контексты браузера и останавливает Playwright."""
        async with self._lock:
            for wb_ctx in self._contexts:
                await wb_ctx.close()
            self._contexts.clear()
            while not self.context_pool.empty():
                try:
                    self.context_pool.get_nowait()
                except asyncio.QueueEmpty:
                    break
            if self.playwright:
                try:
                    await self.playwright.stop()
                except Exception:
                    pass
                self.playwright = None
            self._is_initialized = False
