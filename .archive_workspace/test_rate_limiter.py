import unittest
from rate_limiter import TokenBucketLimiter, SlidingWindowLogLimiter
class TestRateLimiter(unittest.TestCase):
    def test_token_bucket(self):
        clock = lambda: 0.0
        limiter = TokenBucketLimiter(capacity=10, refill_rate=2.0, clock=clock)
        self.assertTrue(limiter.allow('client1'))
        self.assertTrue(limiter.allow('client2'))
        self.assertFalse(limiter.allow('client3'))
        clock = lambda: 5.0
        self.assertTrue(limiter.allow('client4'))
        self.assertAlmostEqual(limiter.allow('client5')[1], 0.5)
    def test_sliding_window(self):
        clock = lambda: 0.0
        limiter = SlidingWindowLogLimiter(max_requests=3, window_seconds=10.0, clock=clock)
        self.assertTrue(limiter.allow('client1'))
        self.assertTrue(limiter.allow('client2'))
        self.assertTrue(limiter.allow('client3'))
        self.assertFalse(limiter.allow('client4'))
        clock = lambda: 15.0
        self.assertTrue(limiter.allow('client5'))
class TestThroughput(unittest.TestCase):
    def test_throughput(self):
        import threading
        import time
        from rate_limiter import TokenBucketLimiter, SlidingWindowLogLimiter
        clock = lambda: 0.0
        token_limiter = TokenBucketLimiter(capacity=1000, refill_rate=1000.0, clock=clock)
        sliding_limiter = SlidingWindowLogLimiter(max_requests=20000, window_seconds=60.0, clock=clock)
        clients = [f'client{i}' for i in range(500)]
        start_time = time.time()
        def simulate_requests(client_id):
            for _ in range(40):
                token_limiter.allow(client_id)
                sliding_limiter.allow(client_id)
        threads = [threading.Thread(target=simulate_requests, args=(client_id,)) for client_id in clients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        elapsed_time = time.time() - start_time
        self.assertLess(elapsed_time, 0.3)
if __name__ == '__main__':
    unittest.main()