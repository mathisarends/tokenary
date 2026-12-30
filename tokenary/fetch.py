"""Download the current price list from LiteLLM."""

import asyncio
import json
import re
from datetime import UTC, datetime

from pydantic import ValidationError

from .prices import Prices
from .pricing import ModelPricing

_PRICES_URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
_TIMEOUT_SECONDS = 10

# Everything ModelPricing reads; other prices (images, audio, ...) are left out.
_CONTEXT_TIER_FIELD = re.compile(
    r"(input_cost_per_token|output_cost_per_token|cache_read_input_token_cost"
    r"|cache_creation_input_token_cost(_above_(1|12)hr)?)_above_\d+[km]?_tokens"
)


async def fetch_prices() -> Prices:
    """Download the current prices. Every call downloads; cache the result yourself.

    Raises httpx2.HTTPError if the download fails and ValueError if the response
    is not a price list.
    """
    # Offline use should not pay for importing an HTTP client.
    import httpx2

    # Creating a client loads TLS certificates from disk.
    client = await asyncio.to_thread(httpx2.AsyncClient)
    async with client:
        response = await client.get(
            _PRICES_URL,
            timeout=_TIMEOUT_SECONDS,
            headers={"User-Agent": "tokenary"},
            follow_redirects=True,
        )
    response.raise_for_status()
    return await asyncio.to_thread(_parse, response.content)


def _parse(content: bytes) -> Prices:
    source = json.loads(content)
    if not isinstance(source, dict):
        raise ValueError("Upstream prices are not a JSON object")
    prices = {}
    for name, entry in source.items():
        if name == "sample_spec" or not isinstance(entry, dict):
            continue
        entry = {field: value for field, value in entry.items() if _is_used(field)}
        try:
            ModelPricing.model_validate(entry)
        except ValidationError:
            continue  # One broken upstream entry must not block all others.
        prices[name] = entry
    if not any("input_cost_per_token" in entry for entry in prices.values()):
        raise ValueError("Upstream response contains no token prices")
    return Prices(prices, updated_at=datetime.now(UTC))


def _is_used(field: str) -> bool:
    return (
        field in ModelPricing.model_fields
        or field.startswith(("supports_", "supported_"))
        or _CONTEXT_TIER_FIELD.fullmatch(field) is not None
    )
