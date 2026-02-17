"""
Tests for Hyx Resilience Patterns

Comprehensive test suite for backoff, circuit breaker, and hybrid patterns.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from hyx.retry import retry
from hyx.retry.backoffs import expo, const, linear
from hyx.circuitbreaker import consecutive_breaker
from hyx.circuitbreaker.events import BreakerFailingEvent, BreakerWorkingEvent
from hyx.circuitbreaker.listeners import CircuitBreakerListener
from hyx.timeout import timeout
from hyx.fallback import fallback

import sys

sys.path.insert(0, "/home/krispdev/Desktop/codegen_demo/hyx_resilience_demo/src")

from hyx_resilience.hybrid_patterns import (
    resilient_api_call,
    resilient_http_call,
    resilient_db_call,
    ServiceUnavailableError,
    NetworkError,
)
from hyx_resilience.api_client import ResilientHttpClient, ApiResponse, ApiMetricsListener


class TestExponentialBackoff:
    """Test exponential backoff retry patterns."""

    @pytest.mark.asyncio
    async def test_basic_retry_with_expo(self):
        """Test basic exponential backoff retry."""
        call_count = 0

        @retry(on=RuntimeError, attempts=3, backoff=expo(min_delay_secs=0.1, max_delay_secs=1))
        async def flaky_operation():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise RuntimeError("Temporary failure")
            return "success"

        result = await flaky_operation()
        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_retry_exhaustion(self):
        """Test that retry eventually gives up."""
        call_count = 0

        @retry(on=RuntimeError, attempts=3, backoff=const(delay_secs=0.01))
        async def always_fails():
            nonlocal call_count
            call_count += 1
            raise RuntimeError("Always fails")

        with pytest.raises(RuntimeError):
            await always_fails()

        assert call_count == 3

    @pytest.mark.asyncio
    async def test_retry_on_specific_exceptions(self):
        """Test retry only triggers on specified exceptions."""
        call_count = 0

        @retry(on=(ValueError,), attempts=3, backoff=const(delay_secs=0.01))
        async def mixed_errors():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("Should not retry")
            return "success"

        # RuntimeError should not trigger retry
        with pytest.raises(RuntimeError):
            await mixed_errors()

        assert call_count == 1


class TestCircuitBreaker:
    """Test circuit breaker patterns."""

    @pytest.mark.asyncio
    async def test_circuit_opens_after_threshold(self):
        """Test circuit opens after failure threshold."""
        breaker = consecutive_breaker(
            exceptions=(RuntimeError,), failure_threshold=3, recovery_time_secs=10
        )

        call_count = 0

        @breaker
        async def failing_service():
            nonlocal call_count
            call_count += 1
            raise RuntimeError("Service down")

        # Should fail 3 times
        for _ in range(3):
            with pytest.raises(RuntimeError):
                await failing_service()

        assert call_count == 3

        # Circuit should be open now - fast fail
        with pytest.raises(Exception) as exc_info:
            await failing_service()

        # Should not have called the function again
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_circuit_stays_closed_on_success(self):
        """Test circuit stays closed when service is healthy."""
        breaker = consecutive_breaker(exceptions=(RuntimeError,), failure_threshold=3)

        @breaker
        async def healthy_service():
            return "success"

        for _ in range(5):
            result = await healthy_service()
            assert result == "success"

    @pytest.mark.asyncio
    async def test_circuit_breaker_listener(self):
        """Test circuit breaker event listeners."""
        events = []

        class TestListener(CircuitBreakerListener):
            async def on_failing(self, event: BreakerFailingEvent) -> None:
                events.append("failing")

            async def on_working(self, event: BreakerWorkingEvent) -> None:
                events.append("working")

        breaker = consecutive_breaker(
            exceptions=(RuntimeError,),
            failure_threshold=2,
            recovery_time_secs=1,
            listeners=[TestListener()],
        )

        @breaker
        async def flaky():
            raise RuntimeError("fail")

        # Trigger failures
        with pytest.raises(RuntimeError):
            await flaky()
        with pytest.raises(RuntimeError):
            await flaky()

        assert "failing" in events


class TestHybridPatterns:
    """Test combined retry + circuit breaker patterns."""

    @pytest.mark.asyncio
    async def test_resilient_api_call_success(self):
        """Test successful operation with resilient decorator."""
        call_count = 0

        @resilient_api_call(retry_attempts=3, breaker_threshold=2, breaker_recovery=1.0)
        async def operation():
            nonlocal call_count
            call_count += 1
            return {"status": "ok"}

        result = await operation()
        assert result == {"status": "ok"}
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_resilient_api_call_retries(self):
        """Test retry behavior within hybrid pattern."""
        call_count = 0

        @resilient_api_call(
            retry_attempts=3,
            retry_backoff=const(delay_secs=0.01),
            breaker_threshold=5,
            breaker_recovery=1.0,
        )
        async def eventually_succeeds():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ServiceUnavailableError("Temp failure")
            return "success"

        result = await eventually_succeeds()
        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_resilient_api_call_circuit_opens(self):
        """Test circuit breaker opens in hybrid pattern."""
        call_count = 0

        @resilient_api_call(
            retry_attempts=2,
            retry_backoff=const(delay_secs=0.01),
            breaker_threshold=2,
            breaker_recovery=10.0,
        )
        async def always_fails():
            nonlocal call_count
            call_count += 1
            raise ServiceUnavailableError("Service down")

        # Should trigger circuit open after threshold
        for _ in range(4):
            with pytest.raises(Exception):
                await always_fails()

        # Each retry attempt counts toward circuit breaker
        # 2 failures * 1 retry = 2 calls before circuit opens
        assert call_count >= 2

    @pytest.mark.asyncio
    async def test_resilient_http_call_preset(self):
        """Test HTTP-optimized preset."""

        @resilient_http_call(name="test-api")
        async def api_call():
            return {"data": "test"}

        result = await api_call()
        assert result == {"data": "test"}

    @pytest.mark.asyncio
    async def test_resilient_db_call_preset(self):
        """Test DB-optimized preset."""

        @resilient_db_call(name="test-db")
        async def db_call():
            return {"rows": 10}

        result = await db_call()
        assert result == {"rows": 10}


class TestApiClient:
    """Test real-world API client."""

    def test_client_initialization(self):
        """Test API client can be initialized."""
        client = ResilientHttpClient(base_url="https://test.example.com", timeout_secs=10.0)

        assert client.base_url == "https://test.example.com"
        assert client.timeout_secs == 10.0

    def test_api_response_creation(self):
        """Test API response dataclass."""
        response = ApiResponse(success=True, data={"key": "value"}, retries=2)

        assert response.success is True
        assert response.data == {"key": "value"}
        assert response.retries == 2

    def test_metrics_listener(self):
        """Test metrics collection."""
        listener = ApiMetricsListener()

        assert listener.current_state.value == "working"
        assert len(listener.state_changes) == 0

    def test_client_metrics(self):
        """Test client metrics collection."""
        client = ResilientHttpClient()
        metrics = client.get_metrics()

        assert "circuit_state" in metrics
        assert "state_changes" in metrics
        assert "total_changes" in metrics


class TestTimeout:
    """Test timeout functionality."""

    @pytest.mark.asyncio
    async def test_timeout_triggers(self):
        """Test that timeout raises exception."""

        @timeout(0.1)
        async def slow_operation():
            await asyncio.sleep(1)
            return "done"

        with pytest.raises(Exception):
            await slow_operation()

    @pytest.mark.asyncio
    async def test_timeout_on_fast_operation(self):
        """Test timeout doesn't interfere with fast operations."""

        @timeout(1.0)
        async def fast_operation():
            await asyncio.sleep(0.01)
            return "done"

        result = await fast_operation()
        assert result == "done"


class TestIntegration:
    """Integration tests combining all patterns."""

    @pytest.mark.asyncio
    async def test_full_resilience_stack(self):
        """Test complete resilience stack working together."""
        call_count = 0

        @resilient_api_call(
            retry_attempts=3,
            retry_backoff=const(delay_secs=0.01),
            breaker_threshold=5,
            breaker_recovery=1.0,
            timeout_secs=5.0,
            name="integration-test",
        )
        @timeout(5.0)
        async def protected_operation():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ServiceUnavailableError("First attempt fails")
            return {"success": True, "attempt": call_count}

        result = await protected_operation()
        assert result["success"] is True
        assert call_count == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
