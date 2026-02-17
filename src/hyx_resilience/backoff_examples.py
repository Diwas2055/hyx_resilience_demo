"""
Exponential Backoff Examples with Hyx

Demonstrates various backoff strategies for retry operations.
"""

import asyncio
import random
from typing import Any

import httpx

from hyx.retry import retry, jitters
from hyx.retry.backoffs import expo, linear, fibo, decorrexp, softexp, const


class TemporaryError(Exception):
    """Simulated temporary error."""

    pass


class NetworkError(Exception):
    """Simulated network error."""

    pass


# Example 1: Basic Exponential Backoff
@retry(on=TemporaryError, attempts=5, backoff=expo(min_delay_secs=1, base=2, max_delay_secs=30))
async def fetch_with_exponential_backoff(url: str) -> dict[str, Any]:
    """
    Fetch data with exponential backoff retry.

    Delays: 1s, 2s, 4s, 8s, 16s (capped at 30s)
    """
    print(f"  Attempting to fetch {url}...")

    # Simulate random failures
    if random.random() < 0.6:
        print("   Failed!")
        raise TemporaryError("Connection failed")

    print("   Success!")
    return {"url": url, "data": "success", "attempts": "completed"}


# Example 2: Exponential Backoff with Full Jitter
@retry(
    on=NetworkError,
    attempts=5,
    backoff=expo(min_delay_secs=1, base=2, max_delay_secs=30, jitter=jitters.full),
)
async def fetch_with_jittered_backoff(url: str) -> dict[str, Any]:
    """
    Fetch data with jittered exponential backoff.

    Full jitter adds randomness to prevent thundering herd problems.
    """
    print(f"  Attempting jittered fetch {url}...")

    if random.random() < 0.6:
        print("   Failed!")
        raise NetworkError("Network timeout")

    print("   Success!")
    return {"url": url, "data": "success", "jitter": "applied"}


# Example 3: Decorrelated Exponential Backoff (AWS Strategy)
@retry(
    on=TemporaryError, attempts=5, backoff=decorrexp(min_delay_secs=1, max_delay_secs=60, base=3)
)
async def fetch_with_decorrelated_backoff(url: str) -> dict[str, Any]:
    """
    Fetch with decorrelated exponential backoff.

    Recommended by AWS for distributed systems.
    """
    print(f"  Attempting decorrelated fetch {url}...")

    if random.random() < 0.6:
        print("   Failed!")
        raise TemporaryError("Service unavailable")

    print("   Success!")
    return {"url": url, "data": "success", "strategy": "decorrelated"}


# Example 4: Linear Backoff
@retry(
    on=TemporaryError,
    attempts=5,
    backoff=linear(min_delay_secs=2, additive_secs=2, max_delay_secs=20),
)
async def fetch_with_linear_backoff(url: str) -> dict[str, Any]:
    """
    Fetch with linear backoff.

    Delays increase linearly: 2s, 4s, 6s, 8s, 10s
    """
    print(f"  Attempting linear fetch {url}...")

    if random.random() < 0.6:
        print("   Failed!")
        raise TemporaryError("Temporary failure")

    print("   Success!")
    return {"url": url, "data": "success", "backoff": "linear"}


# Example 5: Fibonacci Backoff
@retry(
    on=TemporaryError, attempts=5, backoff=fibo(min_delay_secs=1, factor_secs=1, max_delay_secs=30)
)
async def fetch_with_fibonacci_backoff(url: str) -> dict[str, Any]:
    """
    Fetch with Fibonacci backoff.

    Delays follow Fibonacci sequence: 1s, 1s, 2s, 3s, 5s
    """
    print(f"  Attempting Fibonacci fetch {url}...")

    if random.random() < 0.6:
        print("   Failed!")
        raise TemporaryError("Resource busy")

    print("   Success!")
    return {"url": url, "data": "success", "sequence": "fibonacci"}


# Example 6: Constant Backoff
@retry(on=TemporaryError, attempts=5, backoff=const(delay_secs=2, jitter=jitters.equal))
async def fetch_with_constant_backoff(url: str) -> dict[str, Any]:
    """
    Fetch with constant backoff plus equal jitter.

    Delays around 2s with some variation.
    """
    print(f"  Attempting constant fetch {url}...")

    if random.random() < 0.6:
        print("   Failed!")
        raise TemporaryError("Rate limited")

    print("   Success!")
    return {"url": url, "data": "success", "backoff": "constant"}


async def run_examples():
    """Run all backoff examples."""
    print("\n" + "=" * 60)
    print("HYX EXPONENTIAL BACKOFF EXAMPLES")
    print("=" * 60)

    examples = [
        ("Basic Exponential Backoff", fetch_with_exponential_backoff),
        ("Jittered Exponential Backoff", fetch_with_jittered_backoff),
        ("Decorrelated Exponential Backoff (AWS)", fetch_with_decorrelated_backoff),
        ("Linear Backoff", fetch_with_linear_backoff),
        ("Fibonacci Backoff", fetch_with_fibonacci_backoff),
        ("Constant Backoff with Jitter", fetch_with_constant_backoff),
    ]

    for name, func in examples:
        print(f"\n{name}")
        print("-" * 60)
        try:
            result = await func("https://api.example.com/data")
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Final error: {e}")
        await asyncio.sleep(1)

    print("\n" + "=" * 60)
    print("EXAMPLES COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    random.seed(42)  # For reproducible results
    asyncio.run(run_examples())
