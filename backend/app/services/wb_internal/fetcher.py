from typing import Any

import httpx

from app.services.wb_internal.collector import WBTokenCollector
from app.services.wb_internal.dto import WBContextSession


class WBHttpFetcher:
    """
    Высокоскоростной HTTP-клиент для внутреннего API Wildberries (u-card/cards/v4/detail).
    Использует антибот-токен x_wbaas_token из WBTokenCollector и автоматически
    обновляет сессию при получении кодов 401, 403, 498.
    """

    RETRY_STATUS_CODES: tuple[int, ...] = (401, 403, 498)

    def __init__(
        self,
        page_url: str = "",
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        token: str | None = None,
        token_collector: WBTokenCollector | None = None,
        timeout: float = 15.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.page_url: str = page_url
        self.token: str | None = token
        self.token_collector: WBTokenCollector | None = token_collector
        self.timeout: float = timeout
        self.client: httpx.AsyncClient | None = client
        self.cookies: dict[str, str] = dict(cookies) if cookies else {}
        if self.token:
            self.cookies.setdefault("x_wbaas_token", self.token)

        self.headers: dict[str, str] = headers or {
            "accept": "*/*",
            "accept-language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "deviceid": "site_7d6f1b4711a041f58ce22716cba718ad",
            "priority": "u=1, i",
            "referer": "https://www.wildberries.by/",
            "sec-ch-ua": '"Not:A-Brand";v="8", "Chromium";v="128", "Google Chrome";v="128"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Linux"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
            "x-requested-with": "XMLHttpRequest",
            "x-spa-version": "14.29.4",
        }

    def sync_with_session(self, session: WBContextSession) -> None:
        """Синхронизирует заголовки, куки и токен фетчера с данными из WBContextSession."""
        self.headers.update(session.headers)
        self.cookies.update(session.cookies)
        if session.token:
            self.cookies["x_wbaas_token"] = session.token
            self.token = session.token

    async def _send_request(self, target_url: str) -> httpx.Response:
        if self.client is not None:
            return await self.client.get(
                target_url,
                headers=self.headers,
                cookies=self.cookies,
                timeout=self.timeout,
            )
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            return await client.get(
                target_url,
                headers=self.headers,
                cookies=self.cookies,
            )

    async def fetch(self, url: str | None = None) -> dict[str, Any]:
        """
        Выполняет HTTP-запрос через httpx с учетом семафора воркеров
        и при необходимости получает/обновляет токен и заголовки контекста.
        """
        target_url = url or self.page_url
        if "x_wbaas_token" not in self.cookies and self.token_collector is not None:
            session = await self.token_collector.get_session_data()
            self.sync_with_session(session)

        if self.token_collector is not None:
            async with self.token_collector.worker_semaphore:
                response = await self._send_request(target_url)
                if response.status_code in self.RETRY_STATUS_CODES:
                    new_session = await self.token_collector.refresh_session_data(
                        failed_token=self.token,
                    )
                    self.sync_with_session(new_session)
                    response = await self._send_request(target_url)
        else:
            response = await self._send_request(target_url)

        try:
            response_data = response.json()
        except ValueError:
            response_data = response.text

        return {
            "status_code": response.status_code,
            "response": response_data,
            "is_success": 200 <= response.status_code < 300,
            "user_agent": self.headers.get("user-agent", ""),
        }
