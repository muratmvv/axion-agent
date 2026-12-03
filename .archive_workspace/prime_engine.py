def segmented_sieve(low: int, high: int) -> list[int]:
    if low <= 1:
        low = 2
    if low > high:
        return []
    if low == high:
        return [low] if is_prime(low) else []

    limit = int(high ** 0.5) + 1
    primes = [True] * (limit + 1)
    for i in range(2, limit + 1):
        if primes[i]:
            for j in range(i * i, limit + 1, i):
                primes[j] = False

    result = []
    for i in range(low, high + 1):
        if primes[i]:
            result.append(i)
    return result


def is_prime(n: int) -> bool:
    if n <= 1:
        return False
    if n <= 3:
        return True
    if n % 2 == 0 or n % 3 == 0:
        return False
    i = 5
    while i * i <= n:
        if n % i == 0 or n % (i + 2) == 0:
            return False
        i += 6
    return True
