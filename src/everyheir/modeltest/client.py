"""The one place the Anthropic SDK is imported (the optional extra `model-test`).

The key is read from ANTHROPIC_API_KEY and passed to the SDK, so the SDK reads no credential of
its own (no ANTHROPIC_AUTH_TOKEN, no profile). The origin is pinned to the API, so an inherited
ANTHROPIC_BASE_URL can't send the key anywhere else, and extra headers from
ANTHROPIC_CUSTOM_HEADERS are refused. The SDK's tracing spans are off. The key is never logged:
errors are redacted (runner.redact) and every record is scanned before it is written. The SDK's
own retries are off: the runner retries timeouts and 5xx replies only, twice, with jitter.
"""

from __future__ import annotations

import os
from typing import Any

from everyheir.modeltest.runner import REQUEST_TIMEOUT_S

INSTALL = "the model test needs its extra: uv run --extra model-test everyheir model-test"
ORIGIN = "https://api.anthropic.com"


def make_client(http_client: Any = None) -> Any:
    try:
        import anthropic
    except ImportError as error:
        raise SystemExit(INSTALL) from error
    if os.environ.get("ANTHROPIC_CUSTOM_HEADERS"):
        raise SystemExit(
            "ANTHROPIC_CUSTOM_HEADERS is set: unset it, the model test sends no extra headers"
        )
    made = anthropic.Anthropic(
        api_key=os.environ["ANTHROPIC_API_KEY"],
        base_url=ORIGIN,
        max_retries=0,
        timeout=REQUEST_TIMEOUT_S,
        open_telemetry=False,
        http_client=http_client,
    )
    if str(made.base_url).rstrip("/") != ORIGIN:
        raise SystemExit(f"the client's origin is {made.base_url}, not {ORIGIN}")
    return made


def retryable(error: Exception) -> bool:
    """A request timeout or a 5xx reply. Nothing else is retried."""
    import anthropic

    if isinstance(error, anthropic.APITimeoutError):
        return True
    return isinstance(error, anthropic.APIStatusError) and error.status_code >= 500
