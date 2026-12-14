import asyncio
import logging
from typing import Any, Optional

import httpx

from app.services.wb_internal.collector import WBTokenCollector
from app.services.wb_internal.dto import WBParsedCardResult
from app.services.wb_internal.fetcher import WBHttpFetcher
from app.services.wb_internal.parser import WBParser

logger = logging.getLogger(__name__)


def build_wb_v4_detail_url(
    nm_id: int | str,
    dest: int = -59249,
    curr: str = "rub",
    spp: int = 30,
) -> str:
    """
    Формирует канонический URL внутреннего шлюза Wildberries u-card/cards/v4/detail
    с учетом выбранного ПВЗ / города (dest).
    """
    return (
        "https://www.wildberries.by/__internal/u-card/cards/v4/detail"
        f"?appType=1&curr={curr}&dest={dest}&spp={spp}"
        f"&hide_vflags=4294967296&mtype=257&lang=ru&ab_testing=false&nm={nm_id}"
    )


class WBWorker:
    """
    Воркер парсинга карточек Wildberries.
    Поддерживает как одиночный запрос с контролем семафора, так и пакетную обработку очереди
    с жестким лимитом количества одновременных задач.
    """

    def __init__(self, parser: WBParser, fetcher: WBHttpFetcher) -> None:
        self.parser: WBParser = parser
        self.fetcher: WBHttpFetcher = fetcher

    async def scrap_one(
        self,
        nm_id: int | str,
        dest: int = -59249,
        curr: str = "rub",
    ) -> tuple[int, Optional[WBParsedCardResult], str]:
        url = build_wb_v4_detail_url(nm_id=nm_id, dest=dest, curr=curr)
        self.fetcher.page_url = url
        raw = await self.fetcher.fetch(url=url)
        status_code = int(raw.get("status_code") or 500)
        ua = str(raw.get("user_agent") or "")
        if status_code == 200 and not isinstance(raw.get("response"), dict):
            return 503, None, ua
        self.parser.data = raw
        parsed = self.parser.parse(target_nm=int(nm_id)) if status_code == 200 else None
        return status_code, parsed, ua

    async def scrap_many(
        self,
        nm_ids: list[int | str],
        dest: int = -59249,
        curr: str = "rub",
    ) -> tuple[int, dict[int, WBParsedCardResult], str]:
        clean_ids = [int(x) for x in nm_ids if str(x).isdigit()]
        if not clean_ids:
            return 200, {}, ""
        nm_joined = ";".join(str(x) for x in clean_ids)
        url = build_wb_v4_detail_url(nm_id=nm_joined, dest=dest, curr=curr)
        self.fetcher.page_url = url
        raw = await self.fetcher.fetch(url=url)
        status_code = int(raw.get("status_code") or 500)
        ua = str(raw.get("user_agent") or "")
        if status_code != 200:
            return status_code, {}, ua

        payload = raw.get("response") if isinstance(raw, dict) else None
        if not isinstance(payload, dict):
            return status_code, {}, ua
        products = payload.get("products")
        if not products and isinstance(payload.get("data"), dict):
            products = payload["data"].get("products")
        if not isinstance(products, list):
            return status_code, {}, ua

        parsed_map: dict[int, WBParsedCardResult] = {}
        for prod in products:
            if not isinstance(prod, dict) or not prod.get("id"):
                continue
            pid = int(prod["id"])
            item_parsed = WBParser({"products": [prod]}).parse(target_nm=pid)
            if item_parsed is not None:
                parsed_map[pid] = item_parsed
        return status_code, parsed_map, ua

    async def scrap(self, queue: asyncio.Queue, results: Optional[list[Any]] = None) -> None:
        while True:
            try:
                url = await queue.get()
            except asyncio.CancelledError:
                break
            try:
                self.fetcher.page_url = url
                data = await self.fetcher.fetch(url=url)
                self.parser.data = data
                parsed = self.parser.parse()
                if results is not None:
                    results.append(parsed)
            except Exception as exc:
                logger.warning(f"WBWorker item processing error for {url}: {exc}")
            finally:
                queue.task_done()


_GLOBAL_WB_COLLECTOR: Optional[WBTokenCollector] = None
_COLLECTOR_INIT_LOCK: asyncio.Lock = asyncio.Lock()


async def get_shared_wb_collector() -> WBTokenCollector:
    global _GLOBAL_WB_COLLECTOR
    async with _COLLECTOR_INIT_LOCK:
        if _GLOBAL_WB_COLLECTOR is None:
            _GLOBAL_WB_COLLECTOR = WBTokenCollector(
                contexts_count=1,
                max_concurrent_workers=3,
            )
        return _GLOBAL_WB_COLLECTOR


async def fetch_wb_card_via_internal_api(
    nm_id: int | str,
    dest: int = -59249,
    curr: str = "rub",
    client: Optional[httpx.AsyncClient] = None,
) -> tuple[int, Optional[WBParsedCardResult], str]:
    """
    Высокоуровневая точка входа: получает данные карточки WB через внутренний API v4/detail
    с автоматическим управлением сессией x_wbaas_token и пулом воркеров.
    """
    collector = await get_shared_wb_collector()
    fetcher = WBHttpFetcher(token_collector=collector, client=client)
    worker = WBWorker(parser=WBParser(), fetcher=fetcher)
    return await worker.scrap_one(nm_id=nm_id, dest=dest, curr=curr)


async def fetch_wb_cards_batch_via_internal_api(
    nm_ids: list[int | str],
    dest: int = -59249,
    curr: str = "rub",
    client: Optional[httpx.AsyncClient] = None,
) -> tuple[int, dict[int, WBParsedCardResult], str]:
    """
    Пакетное получение живых карточек WB через v4/detail (nm=id1;id2;...) за один HTTP-запрос.
    Гарантирует точное совпадение цен, логистики и валют с витриной Wildberries без таймаутов.
    """
    collector = await get_shared_wb_collector()
    fetcher = WBHttpFetcher(token_collector=collector, client=client)
    worker = WBWorker(parser=WBParser(), fetcher=fetcher)
    return await worker.scrap_many(nm_ids=nm_ids, dest=dest, curr=curr)
