"""The one place the Anthropic SDK is imported (the optional extra `model-test`).

The key is read from ANTHROPIC_API_KEY by the SDK itself. It is never logged and never written
to a file. The SDK's own retries are off: the runner retries timeouts and 5xx replies only,
twice, with jitter.
"""

from __future__ import annotations

from typing import Any

from everyheir.modeltest.runner import REQUEST_TIMEOUT_S

INSTALL = "the model test needs its extra: uv run --extra model-test everyheir model-test"


def make_client() -> Any:
    try:
        import anthropic
    except ImportError as error:
        raise SystemExit(INSTALL) from error
    return anthropic.Anthropic(max_retries=0, timeout=REQUEST_TIMEOUT_S)


def retryable(error: Exception) -> bool:
    """A request timeout or a 5xx reply. Nothing else is retried."""
    import anthropic

    if isinstance(error, anthropic.APITimeoutError):
        return True
    return isinstance(error, anthropic.APIStatusError) and error.status_code >= 500
