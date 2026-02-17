"""
Circuit Breaker Examples with Hyx

Demonstrates circuit breaker patterns for failing services.
"""

import asyncio
import random
from typing import Any

from hyx.circuitbreaker import consecutive_breaker
from hyx.circuitbreaker.listeners import CircuitBreakerListener
from hyx.circuitbreaker.events import BreakerFailingEvent, BreakerWorkingEvent


class ServiceUnavailableError(Exception):
    """Service is temporarily unavailable."""

    pass


class DatabaseConnectionError(Exception):
    """Database connection failed."""

    pass


# Example 1: Basic Consecutive Breaker
breaker1 = consecutive_breaker(
    exceptions=(ServiceUnavailableError,),
    failure_threshold=3,
    recovery_time_secs=10,
    recovery_threshold=2,
    name="basic-breaker",
)


@breaker1
async def call_basic_service(service_id: str) -> dict[str, Any]:
    """
    Call a service with basic circuit breaker protection.

    Opens after 3 consecutive failures, recovers after 10s.
    """
    print(f"  Calling service {service_id}...")

    if random.random() < 0.7:
        print("   Service failed!")
        raise ServiceUnavailableError(f"Service {service_id} down")

    print("   Service succeeded!")
    return {"service_id": service_id, "status": "healthy"}


# Example 2: Breaker with Multiple Exception Types
breaker2 = consecutive_breaker(
    exceptions=(ServiceUnavailableError, DatabaseConnectionError),
    failure_threshold=5,
    recovery_time_secs=15,
    recovery_threshold=3,
    name="multi-exception-breaker",
)


@breaker2
async def call_critical_service(operation: str) -> dict[str, Any]:
    """
    Call critical service protected against multiple error types.
    """
    print(f"  Executing critical operation: {operation}...")

    error_type = random.choice([None, ServiceUnavailableError, DatabaseConnectionError, None])

    if error_type:
        print(f"   Failed with {error_type.__name__}!")
        raise error_type(f"Operation {operation} failed")

    print("   Operation succeeded!")
    return {"operation": operation, "status": "completed"}


# Example 3: Custom Listener for Monitoring
class LoggingListener(CircuitBreakerListener):
    """Logs all circuit breaker state changes."""

    async def on_failing(self, event: BreakerFailingEvent) -> None:
        print(f"   [MONITOR] Breaker '{event.name}' is now FAILING (OPEN)")
        print(f"   [MONITOR] Consecutive failures: {event.consecutive_failure_count}")

    async def on_working(self, event: BreakerWorkingEvent) -> None:
        print(f"   [MONITOR] Breaker '{event.name}' is now WORKING (CLOSED)")

    async def on_recovering(self, event: Any) -> None:
        print(f"   [MONITOR] Breaker '{event.name}' is RECOVERING (HALF-OPEN)")


breaker3 = consecutive_breaker(
    exceptions=(ServiceUnavailableError,),
    failure_threshold=2,
    recovery_time_secs=5,
    recovery_threshold=1,
    name="monitored-breaker",
    listeners=[LoggingListener()],
)


@breaker3
async def call_monitored_service() -> dict[str, Any]:
    """
    Service call with monitored circuit breaker.
    """
    print("  Calling monitored service...")

    if random.random() < 0.8:
        print("   Service failed!")
        raise ServiceUnavailableError("Service unavailable")

    print("   Service succeeded!")
    return {"status": "healthy", "monitored": True}


# Example 4: Context Manager Style Usage
breaker4 = consecutive_breaker(
    exceptions=(ServiceUnavailableError,),
    failure_threshold=3,
    recovery_time_secs=8,
    name="context-breaker",
)


async def call_with_context_manager() -> dict[str, Any]:
    """
    Using circuit breaker as context manager.
    """
    print("  Using context manager breaker...")

    async with breaker4:
        if random.random() < 0.7:
            print("   Operation failed!")
            raise ServiceUnavailableError("Context operation failed")

        print("   Operation succeeded!")
        return {"context": "manager", "status": "ok"}


async def demonstrate_state_transitions():
    """Demonstrate circuit breaker state transitions."""
    print("\n" + "=" * 60)
    print("CIRCUIT BREAKER STATE DEMONSTRATION")
    print("=" * 60)
    print("\nSimulating state transitions...")
    print("-" * 60)

    # Force multiple failures to trigger open state
    for i in range(10):
        try:
            result = await call_monitored_service()
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Error: {type(e).__name__}: {e}")

        await asyncio.sleep(0.5)

    print("\n" + "=" * 60)
    print("Waiting for recovery period...")
    print("=" * 60)
    await asyncio.sleep(6)

    # Try recovery
    for i in range(5):
        try:
            result = await call_monitored_service()
            print(f"  Recovery result: {result}")
        except Exception as e:
            print(f"  Recovery error: {type(e).__name__}")
        await asyncio.sleep(0.5)


async def run_examples():
    """Run all circuit breaker examples."""
    print("\n" + "=" * 60)
    print("HYX CIRCUIT BREAKER EXAMPLES")
    print("=" * 60)

    # Example 1: Basic breaker
    print("\n1. Basic Circuit Breaker")
    print("-" * 60)
    for i in range(5):
        try:
            result = await call_basic_service(f"service-{i}")
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Circuit open: {type(e).__name__}")
        await asyncio.sleep(0.5)

    # Example 2: Multi-exception breaker
    print("\n2. Multi-Exception Circuit Breaker")
    print("-" * 60)
    for i in range(5):
        try:
            result = await call_critical_service(f"operation-{i}")
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Circuit open: {type(e).__name__}")
        await asyncio.sleep(0.5)

    # Example 3: Context manager
    print("\n3. Context Manager Style")
    print("-" * 60)
    for i in range(3):
        try:
            result = await call_with_context_manager()
            print(f"  Result: {result}")
        except Exception as e:
            print(f"  Circuit open: {type(e).__name__}")
        await asyncio.sleep(0.5)

    # Example 4: State transitions
    await demonstrate_state_transitions()

    print("\n" + "=" * 60)
    print("EXAMPLES COMPLETE")
    print("=" * 60)


if __name__ == "__main__":
    random.seed(42)
    asyncio.run(run_examples())
