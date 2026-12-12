import os
import time

import redis.asyncio as redis
from fastapi import HTTPException, status

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
_redis_client: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    return _redis_client


async def enforce_rate_limit(user_id: str, limit_per_minute: int = 30) -> None:
    """Fixed-window per-caller rate limiter backed by Redis."""
    r = get_redis()
    bucket = int(time.time() // 60)
    key = f"ratelimit:{user_id}:{bucket}"
    count = await r.incr(key)
    if count == 1:
        await r.expire(key, 65)
    if count > limit_per_minute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded ({limit_per_minute} req/min) for user '{user_id}'.",
        )