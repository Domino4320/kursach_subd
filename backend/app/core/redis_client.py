from typing import Any, Optional
import json
import redis.asyncio as aioredis
import redis as syncredis

from app.core.config import settings

_async_redis_pool: Optional[aioredis.Redis] = None
_sync_redis_client: Optional[syncredis.Redis] = None


def get_async_redis() -> aioredis.Redis:
    global _async_redis_pool
    if _async_redis_pool is None:
        _async_redis_pool = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
    return _async_redis_pool


def get_sync_redis() -> syncredis.Redis:
    global _sync_redis_client
    if _sync_redis_client is None:
        _sync_redis_client = syncredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
    return _sync_redis_client


async def cache_get_json(key: str) -> Optional[Any]:
    try:
        r = get_async_redis()
        raw = await r.get(key)
        if raw:
            return json.loads(raw)
    except Exception:
        return None
    return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 3600) -> None:
    try:
        r = get_async_redis()
        await r.setex(key, ttl_seconds, json.dumps(value, default=str, ensure_ascii=False))
    except Exception:
        pass


async def cache_delete_pattern(pattern: str) -> int:
    try:
        r = get_async_redis()
        keys = await r.keys(pattern)
        if keys:
            return await r.delete(*keys)
    except Exception:
        pass
    return 0
