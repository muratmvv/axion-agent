import unittest
from prime_engine import segmented_sieve, is_prime


class TestPrimeEngine(unittest.TestCase):
    def test_segmented_sieve(self):
        self.assertEqual(segmented_sieve(10, 20), [11, 13, 17, 19])
        self.assertEqual(segmented_sieve(1, 5), [2, 3, 5])
        self.assertEqual(segmented_sieve(100, 100), [])
        self.assertEqual(segmented_sieve(100, 99), [])

    def test_is_prime(self):
        self.assertTrue(is_prime(2))
        self.assertTrue(is_prime(3))
        self.assertFalse(is_prime(4))
        self.assertTrue(is_prime(5))
        self.assertFalse(is_prime(6))

    def test_large_range(self):
        primes = segmented_sieve(10_000_000, 10_500_000)
        self.assertGreater(len(primes), 0)
        self.assertLessEqual(max(primes), 10_500_000)

    def test_twin_primes(self):
        primes = segmented_sieve(1, 100)
        twin_primes = [(p, p + 2) for p in primes if is_prime(p + 2)]
        self.assertEqual(len(twin_primes), 8)

    def test_prime_gap(self):
        primes = segmented_sieve(1, 100)
        prime_gaps = [primes[i + 1] - primes[i] for i in range(len(primes) - 1)]
        max_gap = max(prime_gaps)
        self.assertEqual(max_gap, 8)

    def test_benchmark(self):
        import time
        start_time = time.time()
        segmented_sieve(10_000_000, 10_500_000)
        elapsed_time = time.time() - start_time
        self.assertLess(elapsed_time, 1.5)

if __name__ == '__main__':
    unittest.main()