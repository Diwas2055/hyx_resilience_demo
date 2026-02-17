"""
Real-world API Client with Hybrid Resilience Patterns

Production-ready HTTP client demonstrating Hyx patterns.
"""

import asyncio
import json
import random
from typing import Any, Optional
from dataclasses import dataclass
from enum import Enum

import httpx

from hyx.retry import retry, jitters
from hyx.retry.backoffs import expo
from hyx.circuitbreaker import consecutive_breaker
from hyx.circuitbreaker.listeners import CircuitBreakerListener
from hyx.circuitbreaker.events import BreakerFailingEvent, BreakerWorkingEvent
from hyx.timeout import timeout
from hyx.fallback import fallback


class CircuitBreakerState(Enum):
    """Circuit breaker states for monitoring."""

    WORKING = "working"
    FAILING = "failing"
    RECOVERING = "recovering"


@dataclass
class ApiResponse:
    """Standard API response wrapper."""

    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    retries: int = 0
    circuit_state: Optional[str] = None


class ApiMetricsListener(CircuitBreakerListener):
    """Collects metrics from circuit breaker events."""

    def __init__(self) -> None:
        self.state_changes: list[dict[str, Any]] = []
        self.current_state = CircuitBreakerState.WORKING

    async def on_failing(self, event: BreakerFailingEvent) -> None:
        self.current_state = CircuitBreakerState.FAILING
        self.state_changes.append(
            {
                "event": "failing",
                "breaker": event.name,
                "failures": event.consecutive_failure_count,
                "timestamp": asyncio.get_event_loop().time(),
            }
        )
        print(
            f"   [METRICS] Circuit '{event.name}' OPENED after {event.consecutive_failure_count} failures"
        )

    async def on_working(self, event: BreakerWorkingEvent) -> None:
        self.current_state = CircuitBreakerState.WORKING
        self.state_changes.append(
            {
                "event": "working",
                "breaker": event.name,
                "timestamp": asyncio.get_event_loop().time(),
            }
        )
        print(f"   [METRICS] Circuit '{event.name}' CLOSED (healthy)")

    async def on_recovering(self, event: Any) -> None:
        self.current_state = CircuitBreakerState.RECOVERING
        print(f"   [METRICS] Circuit '{event.name}' HALF-OPEN (recovering)")


class ResilientHttpClient:
    """
    Production-ready HTTP client with hybrid resilience patterns.

    Features:
    - Exponential backoff with jitter for retries
    - Circuit breaker for fail-fast behavior
    - Timeout protection
    - Fallback responses
    - Metrics collection
    """

    def __init__(
        self,
        base_url: str = "https://api.example.com",
        timeout_secs: float = 30.0,
        max_retries: int = 5,
        breaker_threshold: int = 5,
        breaker_recovery: float = 30.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout_secs = timeout_secs

        # Metrics listener
        self.metrics = ApiMetricsListener()

        # Circuit breaker with metrics
        self.breaker = consecutive_breaker(
            exceptions=(
                httpx.NetworkError,
                httpx.TimeoutException,
                httpx.ConnectError,
            ),
            failure_threshold=breaker_threshold,
            recovery_time_secs=breaker_recovery,
            recovery_threshold=3,
            name="http-client-breaker",
            listeners=[self.metrics],
        )

        # Retry configuration
        self.retry_config = {
            "on": (httpx.NetworkError, httpx.TimeoutException),
            "attempts": max_retries,
            "backoff": expo(min_delay_secs=1, base=2, max_delay_secs=60, jitter=jitters.full),
        }

    def _create_fallback(self, endpoint: str):
        """Create fallback response for endpoint."""

        async def fallback_handler(exc: Exception) -> ApiResponse:
            print(f"   [FALLBACK] Returning cached/stale data for {endpoint}")
            return ApiResponse(
                success=False,
                error=f"Service unavailable: {str(exc)}",
                data={"cached": True, "endpoint": endpoint},
                circuit_state=self.metrics.current_state.value,
            )

        return fallback_handler

    @timeout(30)
    @retry(
        on=(httpx.NetworkError, httpx.TimeoutException),
        attempts=5,
        backoff=expo(min_delay_secs=1, base=2, max_delay_secs=60, jitter=jitters.full),
    )
    async def _make_request(self, method: str, endpoint: str, **kwargs) -> httpx.Response:
        """Make HTTP request with retry logic."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        print(f"   [HTTP] {method.upper()} {url}")

        async with httpx.AsyncClient() as client:
            response = await client.request(method, url, **kwargs)
            response.raise_for_status()
            return response

    async def get(self, endpoint: str) -> ApiResponse:
        """
        GET request with full resilience protection.

        Circuit breaker -> Retry with backoff -> Timeout -> Request
        """

        @self.breaker
        @fallback(self._create_fallback(endpoint))
        async def _get() -> ApiResponse:
            try:
                response = await self._make_request("GET", endpoint)
                return ApiResponse(
                    success=True,
                    data=response.json(),
                    circuit_state=self.metrics.current_state.value,
                )
            except Exception as e:
                print(f"   [ERROR] Request failed: {e}")
                raise

        try:
            return await _get()
        except Exception as e:
            return ApiResponse(
                success=False, error=str(e), circuit_state=self.metrics.current_state.value
            )

    async def post(self, endpoint: str, data: dict[str, Any]) -> ApiResponse:
        """POST request with full resilience protection."""

        @self.breaker
        async def _post() -> ApiResponse:
            response = await self._make_request("POST", endpoint, json=data)
            return ApiResponse(
                success=True, data=response.json(), circuit_state=self.metrics.current_state.value
            )

        try:
            return await _post()
        except Exception as e:
            return ApiResponse(
                success=False, error=str(e), circuit_state=self.metrics.current_state.value
            )

    def get_metrics(self) -> dict[str, Any]:
        """Get collected metrics."""
        return {
            "circuit_state": self.metrics.current_state.value,
            "state_changes": self.metrics.state_changes,
            "total_changes": len(self.metrics.state_changes),
        }


# Simulated API Service (for demonstration)
class SimulatedApiService:
    """Simulates an unreliable API service."""

    def __init__(self, failure_rate: float = 0.6):
        self.failure_rate = failure_rate
        self.request_count = 0

    async def simulate_request(self, endpoint: str) -> dict[str, Any]:
        """Simulate API request with failures."""
        self.request_count += 1
        print(f"   [SERVICE] Processing request to {endpoint}")

        if random.random() < self.failure_rate:
            print("   [SERVICE] Simulating failure!")
            raise httpx.ConnectError(f"Connection failed to {endpoint}")

        print("   [SERVICE] Success!")
        return {
            "endpoint": endpoint,
            "data": f"Response for {endpoint}",
            "request_num": self.request_count,
        }


async def demo_real_world_client():
    """Demonstrate real-world client usage."""
    print("\n" + "=" * 70)
    print("REAL-WORLD API CLIENT DEMONSTRATION")
    print("=" * 70)

    client = ResilientHttpClient(
        base_url="https://api.example.com",
        timeout_secs=10.0,
        max_retries=5,
        breaker_threshold=3,
        breaker_recovery=10.0,
    )

    print("\n1. Normal Operation (with some failures)")
    print("-" * 70)

    endpoints = ["users/1", "products/101", "orders/500", "inventory/sku-001", "payments/txn-123"]

    for endpoint in endpoints:
        print(f"\n  Requesting: {endpoint}")
        response = await client.get(endpoint)
        print(f"  Result: success={response.success}, state={response.circuit_state}")
        if not response.success:
            print(f"  Error: {response.error}")
        await asyncio.sleep(0.5)

    print("\n" + "-" * 70)
    print("2. Circuit Breaker State")
    print("-" * 70)
    metrics = client.get_metrics()
    print(f"  Current state: {metrics['circuit_state']}")
    print(f"  Total state changes: {metrics['total_changes']}")

    print("\n" + "-" * 70)
    print("3. Metrics Summary")
    print("-" * 70)
    for change in metrics["state_changes"]:
        print(f"  {change['event'].upper()}: {change.get('breaker', 'unknown')}")

    print("\n" + "=" * 70)
    print("DEMONSTRATION COMPLETE")
    print("=" * 70)


async def demo_mixed_resilience():
    """Show different resilience patterns working together."""
    print("\n" + "=" * 70)
    print("MIXED RESILIENCE PATTERNS DEMONSTRATION")
    print("=" * 70)

    # Create multiple clients with different configs
    strict_client = ResilientHttpClient(
        base_url="https://strict-api.example.com",
        max_retries=3,
        breaker_threshold=2,
        breaker_recovery=60.0,
    )

    lenient_client = ResilientHttpClient(
        base_url="https://lenient-api.example.com",
        max_retries=7,
        breaker_threshold=10,
        breaker_recovery=20.0,
    )

    print("\nStrict Client (fast fail):")
    print("-" * 70)
    for i in range(5):
        response = await strict_client.get(f"/resource/{i}")
        print(f"  Request {i + 1}: {response.success}, circuit={response.circuit_state}")

    print("\nLenient Client (more retries):")
    print("-" * 70)
    for i in range(5):
        response = await lenient_client.get(f"/resource/{i}")
        print(f"  Request {i + 1}: {response.success}, circuit={response.circuit_state}")

    print("\n" + "=" * 70)


async def run_examples():
    """Run all API client examples."""
    print("\n" + "=" * 70)
    print("HYX REAL-WORLD API CLIENT")
    print("Production-Ready Resilience Patterns")
    print("=" * 70)

    random.seed(42)

    await demo_real_world_client()
    await asyncio.sleep(1)
    await demo_mixed_resilience()

    print("\n" + "=" * 70)
    print("KEY FEATURES DEMONSTRATED")
    print("=" * 70)
    print("  Automatic retry with exponential backoff")
    print("  Circuit breaker for fail-fast behavior")
    print("  Timeout protection on all requests")
    print("  Fallback responses when service is down")
    print("  Metrics collection for monitoring")
    print("  Configurable per-client resilience settings")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(run_examples())
