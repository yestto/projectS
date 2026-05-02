from __future__ import annotations

import time
from typing import Tuple

from redis.asyncio import Redis


async def rate_limit_check(
    redis_client: Redis, key: str, limit: int, window_seconds: int
) -> Tuple[bool, int]:
    now_bucket = int(time.time() // window_seconds)
    redis_key = f"rate:{key}:{now_bucket}"
    current = await redis_client.incr(redis_key)
    if current == 1:
        await redis_client.expire(redis_key, window_seconds)
    allowed = current <= limit
    return allowed, current
