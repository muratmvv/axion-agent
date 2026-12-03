import collections
import threading
class LRUTTLCache:
    def __init__(self, max_size: int = 128, default_ttl: float = 60.0, clock=time.monotonic):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.clock = clock
        self.cache = collections.OrderedDict()
        self.lock = threading.Lock()
    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        with self.lock:
            if ttl is None:
                ttl = self.default_ttl
            self.cache[key] = (value, self.clock() + ttl)
            self._evict_expired()
    def get(self, key: str) -> Any | None:
        with self.lock:
            if key in self.cache:
                value, expires_at = self.cache.pop(key)
                self.cache[key] = (value, expires_at)
                return value
            else:
                return None
    def evict_expired(self) -> int:
        with self.lock:
            now = self.clock()
            expired_keys = [key for key, (_, expires_at) in self.cache.items() if expires_at < now]
            for key in expired_keys:
                del self.cache[key]
            return len(expired_keys)
    def stats(self) -> dict[str, int]:
        with self.lock:
            hits = sum(1 for value, _ in self.cache.values() if value is not None)
            misses = sum(1 for value, _ in self.cache.values() if value is None)
            evictions = self.evict_expired()
            size = len(self.cache)
            return {'hits': hits, 'misses': misses, 'evictions': evictions, 'size': size}
