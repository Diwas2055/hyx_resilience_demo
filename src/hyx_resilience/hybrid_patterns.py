"""
Hybrid Resilience Patterns with Hyx

Combines exponential backoff retries with circuit breakers for maximum resilience.
"""

import asyncio
import functools
import random
from typing import Any, Callable, Optional, Sequence, Type, Union

from hyx.retry import retry, jitters
from hyx.retry.backoffs import expo
from hyx.circuitbreaker import consecutive_breaker
from hyx.circuitbreaker.api import CircuitBreaker
from hyx.timeout import timeout


class ServiceUnavailableError(Exception):
    """Service is temporarily unavailable."""

    pass


class NetworkError(Exception):
    """Network connection error."""

    pass


class TimeoutError(Exception):
    """Operation timed out."""

    pass


def resilient_api_call(
    retry_attempts: int = 5,
    retry_backoff: Optional[Any] = None,
    breaker_threshold: int = 5,
    breaker_recovery: float = 30.0,
    timeout_secs: Optional[float] = None,
    exceptions: Sequence[Type[Exception]] = (ServiceUnavailableError, NetworkError),
    name: Optional[str] = None,
) -> Callable:
    """
    Hybrid decorator combining retry, circuit breaker, and optional timeout.

    This decorator provides a complete resilience solution:
    1. Retries failed operations with exponential backoff
    2. Opens circuit breaker after threshold failures
    3. Fails fast when circuit is open
    4. Optionally adds timeout protection

    Args:
        retry_attempts: Maximum number of retry attempts
        retry_backoff: Backoff strategy (default: exponential 1s-60s)
        breaker_threshold: Failures before opening circuit
        breaker_recovery: Seconds to wait before recovery attempts
        timeout_secs: Optional timeout in seconds
        exceptions: Exceptions to catch and retry/break on
        name: Name for monitoring/telemetry

    Returns:
        Decorated function with full resilience protection

    Example:
        @resilient_api_call(
            retry_attempts=5,
            breaker_threshold=3,
            timeout_secs=30.0
        )
        async def call_external_api():
            return await fetch_data()
    """

    def decorator(func: Callable) -> Callable:
        # Default to exponential backoff if not specified
        backoff = retry_backoff or expo(
            min_delay_secs=1, base=2, max_delay_secs=60, jitter=jitters.full
        )

        # Apply timeout first (innermost)
        wrapped_func = func
        if timeout_secs:
            wrapped_func = timeout(timeout_secs)(wrapped_func)

        # Apply retry wrapper
        wrapped_func = retry(
            on=tuple(exceptions),
            attempts=retry_attempts,
            backoff=backoff,
            name=f"{name}-retry" if name else None,
        )(wrapped_func)

        # Apply circuit breaker (outermost - controls access)
        breaker = consecutive_breaker(
            exceptions=tuple(exceptions),
            failure_threshold=breaker_threshold,
            recovery_time_secs=breaker_recovery,
            name=f"{name}-breaker" if name else "resilient-breaker",
        )
        wrapped_func = breaker(wrapped_func)

        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            return await wrapped_func(*args, **kwargs)

        # Expose the breaker for monitoring
        wrapper._breaker = breaker  # type: ignore
        wrapper._name = name or func.__name__  # type: ignore

        return wrapper

    return decorator


# Pre-configured patterns for common use cases


def resilient_http_call(name: Optional[str] = None) -> Callable:
    """
    Pre-configured for HTTP API calls.

    - 5 retry attempts with exponential backoff
    - Circuit opens after 5 failures
    - 30s recovery time
    - 30s timeout
    """
    return resilient_api_call(
        retry_attempts=5,
        breaker_threshold=5,
        breaker_recovery=30.0,
        timeout_secs=30.0,
        exceptions=(ServiceUnavailableError, NetworkError, TimeoutError),
        name=name or "http-api",
    )


def resilient_db_call(name: Optional[str] = None) -> Callable:
    """
    Pre-configured for database operations.

    - 3 retry attempts with shorter backoff
    - Circuit opens after 3 failures (faster fail)
    - 60s recovery time (DB recovers slowly)
    - 10s timeout
    """
    return resilient_api_call(
        retry_attempts=3,
        retry_backoff=expo(min_delay_secs=0.5, base=2, max_delay_secs=10, jitter=jitters.equal),
        breaker_threshold=3,
        breaker_recovery=60.0,
        timeout_secs=10.0,
        exceptions=(ServiceUnavailableError, NetworkError, TimeoutError),
        name=name or "database",
    )


def resilient_external_service(name: Optional[str] = None) -> Callable:
    """
    Pre-configured for third-party external services.

    - 7 retry attempts (external services can be flaky)
    - Longer exponential backoff with full jitter
    - Circuit opens after 10 failures
    - 60s recovery time
    - 60s timeout
    """
    return resilient_api_call(
        retry_attempts=7,
        retry_backoff=expo(min_delay_secs=2, base=2, max_delay_secs=120, jitter=jitters.full),
        breaker_threshold=10,
        breaker_recovery=60.0,
        timeout_secs=60.0,
        exceptions=(ServiceUnavailableError, NetworkError, TimeoutError),
        name=name or "external-service",
    )


# Example Usage Functions


@resilient_api_call(
    retry_attempts=5,
    breaker_threshold=3,
    breaker_recovery=20.0,
    timeout_secs=10.0,
    name="payment-service",
)
async def process_payment(payment_id: str, amount: float) -> dict[str, Any]:
    """
    Process payment with full resilience protection.

    Retries on network errors, opens circuit breaker if service is down.
    """
    print(f"  Processing payment {payment_id} for ${amount}...")

    # Simulate failures
    if random.random() < 0.6:
        print("   Payment service temporarily unavailable!")
        raise ServiceUnavailableError("Payment gateway timeout")

    print("   Payment processed successfully!")
    return {"payment_id": payment_id, "amount": amount, "status": "completed"}


@resilient_http_call(name="user-api")
async def fetch_user_data(user_id: int) -> dict[str, Any]:
    """
    Fetch user data with HTTP-optimized resilience.
    """
    print(f"  Fetching user {user_id}...")

    if random.random() < 0.5:
        print("   API temporarily unavailable!")
        raise NetworkError("API connection failed")

    print("   User data retrieved!")
    return {"user_id": user_id, "name": f"User {user_id}", "email": f"user{user_id}@example.com"}


@resilient_db_call(name="inventory-db")
async def update_inventory(product_id: str, quantity: int) -> dict[str, Any]:
    """
    Update inventory with database-optimized resilience.
    """
    print(f"  Updating inventory for {product_id}: +{quantity}...")

    if random.random() < 0.4:
        print("   Database temporarily unavailable!")
        raise ServiceUnavailableError("DB connection timeout")

    print("   Inventory updated!")
    return {"product_id": product_id, "quantity": quantity, "operation": "update"}


async def demonstrate_hybrid_pattern():
    """Demonstrate the hybrid resilience pattern in action."""
    print("\n" + "=" * 70)
    print("HYBRID RESILIENCE PATTERN DEMONSTRATION")
    print("=" * 70)
    print("\nCombining exponential backoff + circuit breaker + timeout")
    print("-" * 70)

    # Test 1: Payment processing with retries
    print("\n1. Payment Processing (custom config)")
    print("-" * 70)
    for i in range(8):
        try:
            result = await process_payment(f"pay-{i}", 99.99)
            print(f"  SUCCESS: {result}")
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}")
        await asyncio.sleep(0.3)

    # Test 2: HTTP API calls with optimized config
    print("\n2. HTTP API Calls (optimized for HTTP)")
    print("-" * 70)
    for i in range(6):
        try:
            result = await fetch_user_data(i + 1)
            print(f"  SUCCESS: {result}")
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}")
        await asyncio.sleep(0.3)

    # Test 3: Database operations
    print("\n3. Database Operations (faster circuit)")
    print("-" * 70)
    products = ["SKU-001", "SKU-002", "SKU-003", "SKU-004", "SKU-005"]
    for i, product in enumerate(products):
        try:
            result = await update_inventory(product, 10)
            print(f"  SUCCESS: {result}")
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}")
        await asyncio.sleep(0.3)


async def demonstrate_circuit_recovery():
    """Show circuit breaker recovery in hybrid pattern."""
    print("\n" + "=" * 70)
    print("CIRCUIT BREAKER RECOVERY DEMONSTRATION")
    print("=" * 70)

    call_count = 0

    @resilient_api_call(
        retry_attempts=3, breaker_threshold=2, breaker_recovery=5.0, name="recovery-test"
    )
    async def flaky_service() -> dict[str, Any]:
        nonlocal call_count
        call_count += 1
        print(f"  Service call #{call_count}")

        # Fail first 5 calls, then succeed
        if call_count <= 5:
            print("   Service unavailable!")
            raise ServiceUnavailableError("Service down")

        print("   Service recovered!")
        return {"status": "healthy", "call_count": call_count}

    print("\nPhase 1: Triggering circuit open (failures)")
    print("-" * 70)
    for i in range(6):
        try:
            result = await flaky_service()
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Circuit/Error: {type(e).__name__}")
        await asyncio.sleep(0.3)

    print("\nPhase 2: Waiting for recovery period (5s)")
    print("-" * 70)
    await asyncio.sleep(6)

    print("\nPhase 3: Circuit half-open, attempting recovery")
    print("-" * 70)
    for i in range(4):
        try:
            result = await flaky_service()
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Circuit/Error: {type(e).__name__}")
        await asyncio.sleep(0.3)


async def run_examples():
    """Run all hybrid pattern examples."""
    print("\n" + "=" * 70)
    print("HYX HYBRID RESILIENCE PATTERNS")
    print("Exponential Backoff + Circuit Breaker + Timeout")
    print("=" * 70)

    random.seed(42)

    await demonstrate_hybrid_pattern()
    await asyncio.sleep(1)
    await demonstrate_circuit_recovery()

    print("\n" + "=" * 70)
    print("ALL EXAMPLES COMPLETE")
    print("=" * 70)
    print("\nKey Takeaways:")
    print("  - Retries handle transient failures gracefully")
    print("  - Circuit breaker prevents cascading failures")
    print("  - Combined pattern provides maximum resilience")
    print("  - Pre-configured patterns for common use cases")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(run_examples())
