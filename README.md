# Hyx Resilience Demo

A comprehensive demonstration of **Hyx** - Python's lightweight fault tolerance toolkit - showcasing hybrid patterns combining **exponential backoff retries** with **circuit breakers**.

## Features

- **Exponential Backoff Retries**: Automatic retry with progressively increasing delays
- **Circuit Breakers**: Fail-fast protection for failing services
- **Hybrid Patterns**: Combined retry + circuit breaker for maximum resilience
- **Real-world API Client Example**: Production-ready HTTP client implementation

## Installation

```bash
pip install -e ".[dev]"
```

## Quick Start

### Exponential Backoff with Retries

```python
from hyx.retry import retry
from hyx.retry.backoffs import expo

@retry(
    on=httpx.NetworkError,
    attempts=5,
    backoff=expo(min_delay_secs=1, max_delay_secs=60, base=2)
)
async def fetch_data():
    # Your async operation here
    pass
```

### Circuit Breaker

```python
from hyx.circuitbreaker import consecutive_breaker

breaker = consecutive_breaker(
    exceptions=(ServiceUnavailableError,),
    failure_threshold=5,
    recovery_time_secs=30
)

@breaker
async def call_service():
    # Protected operation
    pass
```

### Hybrid Pattern (Retry + Circuit Breaker)

```python
from hyx_resilience import resilient_api_call

@resilient_api_call(
    retry_attempts=5,
    retry_backoff=expo(min_delay_secs=1, max_delay_secs=60),
    breaker_threshold=5,
    breaker_recovery=30
)
async def critical_operation():
    # Fully protected operation
    pass
```

## Project Structure

```
hyx_resilience_demo/
├── src/
│   └── hyx_resilience/
│       ├── __init__.py
│       ├── backoff_examples.py
│       ├── circuit_breaker_examples.py
│       ├── hybrid_patterns.py
│       └── api_client.py
├── tests/
│   └── test_resilience.py
├── pyproject.toml
└── README.md
```

## Running Examples

```bash
# Run backoff examples
python -m hyx_resilience.backoff_examples

# Run circuit breaker examples
python -m hyx_resilience.circuit_breaker_examples

# Run hybrid patterns demo
python -m hyx_resilience.hybrid_patterns

# Run API client demo
python -m hyx_resilience.api_client
```

## Running Tests

```bash
pytest tests/ -v --cov=hyx_resilience
```

## License

MIT
