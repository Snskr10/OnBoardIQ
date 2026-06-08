from collections import defaultdict, deque
import time

try:
    import redis
except Exception:  # pragma: no cover - optional runtime dependency
    redis = None  # type: ignore[assignment]


class RateLimiterService:
    def __init__(self, *, redis_url: str, key_prefix: str = "onboardiq") -> None:
        self._key_prefix = key_prefix
        self._memory: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client = None

        if redis:
            try:
                client = redis.Redis.from_url(redis_url, decode_responses=True)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None

    def is_limited(self, *, bucket_key: str, max_attempts: int, window_seconds: int) -> bool:
        attempts = self._get_attempt_count(bucket_key=bucket_key, window_seconds=window_seconds)
        return attempts >= max_attempts

    def record_failure(self, *, bucket_key: str, window_seconds: int) -> None:
        if self._redis_client:
            key = self._full_key(bucket_key)
            self._redis_client.incr(key)
            self._redis_client.expire(key, window_seconds)
            return

        now = time.time()
        bucket = self._memory[bucket_key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        bucket.append(now)

    def clear(self, *, bucket_key: str) -> None:
        if self._redis_client:
            self._redis_client.delete(self._full_key(bucket_key))
            return
        self._memory.pop(bucket_key, None)

    def _get_attempt_count(self, *, bucket_key: str, window_seconds: int) -> int:
        if self._redis_client:
            value = self._redis_client.get(self._full_key(bucket_key))
            return int(value or 0)

        now = time.time()
        bucket = self._memory[bucket_key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        return len(bucket)

    def _full_key(self, bucket_key: str) -> str:
        return f"{self._key_prefix}:ratelimit:{bucket_key}"
