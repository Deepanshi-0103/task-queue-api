from fastapi import HTTPException, status
from app.core.redis import get_redis
from app.models.user import User
import time


async def check_rate_limit(user: User) -> None:
    """
    Check if user has exceeded their rate limit.

    Uses Redis with sliding window rate limiting.

    Args:
        user: User object with rate_limit_tier

    Raises:
        HTTPException: If rate limit exceeded
    """
    redis = await get_redis()
    key = f"rate_limit:{user.id}"
    current_time = int(time.time())
    window = 60  # 1 minute window

    # Remove old entries outside the window
    await redis.zremrangebyscore(key, 0, current_time - window)

    # Count requests in current window
    request_count = await redis.zcard(key)

    if request_count >= user.rate_limit_tier:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Limit: {user.rate_limit_tier} requests per minute."
        )

    # Add current request
    await redis.zadd(key, {str(current_time): current_time})
    await redis.expire(key, window)
