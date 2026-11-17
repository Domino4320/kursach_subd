import asyncio
import logging
from pathlib import Path
import time

from playwright.async_api import BrowserContext, Page
from playwright_stealth import Stealth

from app.services.wb_internal.dto import WBContextSession

logger = logging.getLogger(__name__)


class WBContext:
    """
    Управляет изолированным persistent-контекстом браузера Playwright + Stealth
    для получения и обновления антибот-куки Wildberries (x_wbaas_token).
    """

    def __init__(
        self,
        playwright_context: BrowserContext,
        data_directory: str | Path,
        user_agent: str,
        page_url: str = "https://www.wildberries.by",
        locale: str = "ru-RU",
        sec_ch_ua: str = '"Not:A-Brand";v="8", "Chromium";v="128", "Google Chrome";v="128"',
        sec_ch_ua_platform: str | None = None,
    ) -> None:
        self.playwright_context: BrowserContext = playwright_context
        self.data_directory: Path = Path(data_directory)
        self.user_agent: str = user_agent
        self.page_url: str = page_url
        self.locale: str = locale
        self.sec_ch_ua: str = sec_ch_ua
        self.sec_ch_ua_platform: str = sec_ch_ua_platform or self._infer_platform(user_agent)
        self.page: Page | None = None
        self._stealth: Stealth = Stealth(navigator_user_agent_override=user_agent)

    @staticmethod
    def _infer_platform(user_agent: str) -> str:
        if "Windows" in user_agent:
            return '"Windows"'
        if "Macintosh" in user_agent or "Mac OS X" in user_agent:
            return '"macOS"'
        return '"Linux"'

    def get_headers(self) -> dict[str, str]:
        referer = self.page_url if self.page_url.endswith("/") else f"{self.page_url}/"
        return {
            "accept": "*/*",
            "accept-language": f"{self.locale},ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "priority": "u=1, i",
            "referer": referer,
            "sec-ch-ua": self.sec_ch_ua,
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": self.sec_ch_ua_platform,
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": self.user_agent,
            "x-requested-with": "XMLHttpRequest",
            "x-spa-version": "14.29.4",
        }

    async def _get_or_create_page(self) -> Page:
        if self.page is None or self.page.is_closed():
            if self.playwright_context.pages:
                self.page = self.playwright_context.pages[0]
            else:
                self.page = await self.playwright_context.new_page()
            await self._stealth.apply_stealth_async(self.page)
        return self.page

    async def _extract_cookies(self) -> dict[str, str]:
        raw_cookies = await self.playwright_context.cookies()
        return {
            cookie["name"]: cookie["value"]
            for cookie in raw_cookies
            if "name" in cookie and "value" in cookie
        }

    async def _wait_for_cookie(
        self,
        page: Page,
        cookie_name: str = "x_wbaas_token",
        timeout: float = 15.0,
    ) -> dict[str, str]:
        """
        Ожидает появления целевой антибот-куки (x_wbaas_token) в контексте браузера.
        Устойчиво к автоматическим JS-редиректам антибота (__wbaas/challenges/antibot):
        опрашивает playwright_context.cookies() без падения на Execution context destroyed.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            cookies = await self._extract_cookies()
            token_val = cookies.get(cookie_name)
            if token_val and len(token_val) > 20:
                return cookies
            await asyncio.sleep(0.35)

        return await self._extract_cookies()

    async def get_session_data(
        self,
        cookie_name: str = "x_wbaas_token",
        cookie_timeout: float = 15.0,
    ) -> WBContextSession:
        """
        Извлекает данные сессии (токен, куки, заголовки, user-agent) с текущей страницы.
        """
        page = await self._get_or_create_page()
        if page.url == "about:blank" or not page.url.startswith("http"):
            await page.goto(self.page_url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(1.2)

        cookies = await self._wait_for_cookie(
            page=page,
            cookie_name=cookie_name,
            timeout=cookie_timeout,
        )
        return WBContextSession(
            token=cookies.get(cookie_name),
            user_agent=self.user_agent,
            cookies=cookies,
            headers=self.get_headers(),
        )

    async def refresh_session_data(
        self,
        cookie_name: str = "x_wbaas_token",
        cookie_timeout: float = 15.0,
    ) -> WBContextSession:
        """
        Обновляет данные сессии через очистку старой куки и перезагрузку страницы.
        """
        page = await self._get_or_create_page()
        await self.playwright_context.clear_cookies(name=cookie_name)
        try:
            if page.url == "about:blank" or not page.url.startswith("http"):
                await page.goto(self.page_url, wait_until="domcontentloaded", timeout=30000)
            else:
                await page.reload(wait_until="domcontentloaded", timeout=30000)
        except Exception as exc:
            logger.debug(f"WBContext reload navigation warning: {exc}")
        await asyncio.sleep(1.5)

        cookies = await self._wait_for_cookie(
            page=page,
            cookie_name=cookie_name,
            timeout=cookie_timeout,
        )
        return WBContextSession(
            token=cookies.get(cookie_name),
            user_agent=self.user_agent,
            cookies=cookies,
            headers=self.get_headers(),
        )

    async def get_token(self, cookie_name: str = "x_wbaas_token") -> str | None:
        session = await self.get_session_data(cookie_name=cookie_name)
        return session.token

    async def refresh_token(self, cookie_name: str = "x_wbaas_token") -> str | None:
        session = await self.refresh_session_data(cookie_name=cookie_name)
        return session.token

    async def close(self) -> None:
        try:
            if self.page and not self.page.is_closed():
                await self.page.close()
        except Exception:
            pass
        try:
            await self.playwright_context.close()
        except Exception:
            pass
