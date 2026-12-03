from typing import Callable, Tuple
import time
class TokenBucketLimiter:
    def __init__(self, capacity: int, refill_rate: float, clock: Callable[[], float] = time.monotonic):
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.clock = clock
        self.tokens = capacity
        self.last_refill_time = self.clock()
    def allow(self, client_id: str, cost: int = 1) -> Tuple[bool, float]:
        now = self.clock()
        elapsed_time = now - self.last_refill_time
        tokens_to_add = elapsed_time * self.refill_rate
        self.tokens = min(self.capacity, self.tokens + tokens_to_add)
        if self.tokens >= cost:
            self.tokens -= cost
            return True, 0.0
        else:
            remaining_tokens = self.capacity - self.tokens
            time_until_next_token = remaining_tokens / self.refill_rate
            return False, time_until_next_token
class SlidingWindowLogLimiter:
    def __init__(self, max_requests: int, window_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.clock = clock
        self.requests = collections.deque()
    def allow(self, client_id: str, cost: int = 1) -> Tuple[bool, float]:
        now = self.clock()
        while self.requests and self.requests[0][0] <= now - self.window_seconds:
            self.requests.popleft()
        if len(self.requests) < self.max_requests:
            self.requests.append((now, cost))
            return True, 0.0
        else:
            time_until_next_request = (self.requests[0][0] + self.window_seconds - now)
            return False, time_until_next_request