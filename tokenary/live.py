"""Opt-in price refreshes from LiteLLM, cached in memory and on disk."""

import asyncio
import json
import os
import re
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic
from weakref import WeakKeyDictionary

import httpx2
from pydantic import ValidationError

from .catalog import PricingCatalog
from .pricing import ModelPricing

PRICES_URL = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
_TIMEOUT_SECONDS = 10
_RETRY_SECONDS = 60

# Everything ModelPricing reads; other prices (images, audio, ...) are left out.
_CONTEXT_TIER_FIELD = re.compile(
    r"(input_cost_per_token|output_cost_per_token|cache_read_input_token_cost"
    r"|cache_creation_input_token_cost(_above_(1|12)hr)?)_above_\d+[km]?_tokens"
)

_current: PricingCatalog | None = None
_retry_at = 0.0
# An asyncio.Lock must not be shared between event loops.
_locks: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()


async def load_live_catalog(max_age: timedelta) -> PricingCatalog:
    global _current, _retry_at
    if _is_usable(max_age):
        return _current
    async with _locks.setdefault(asyncio.get_running_loop(), asyncio.Lock()):
        if _is_usable(max_age):
            return _current
        if _current is None:
            _current = await asyncio.to_thread(_newest_offline_catalog)
            if _is_usable(max_age):
                return _current
        try:
            _current = await download_catalog()
        except (httpx2.HTTPError, OSError, ValueError) as error:
            _retry_at = monotonic() + _RETRY_SECONDS
            warnings.warn(
                f"Price refresh failed, using prices from {_current.updated_at}: "
                f"{error!r}",
                stacklevel=3,
            )
            return _current
        try:
            await asyncio.to_thread(_current.save, _cache_path())
        except OSError as error:
            warnings.warn(f"Could not cache prices on disk: {error}", stacklevel=3)
        return _current


async def download_catalog() -> PricingCatalog:
    """Fetch the current upstream prices, bypassing all caches."""
    # Creating a client loads TLS certificates from disk.
    client = await asyncio.to_thread(httpx2.AsyncClient)
    async with client:
        response = await client.get(
            PRICES_URL,
            timeout=_TIMEOUT_SECONDS,
            headers={"User-Agent": "tokenary"},
            follow_redirects=True,
        )
    response.raise_for_status()
    return await asyncio.to_thread(_parse, response.content)


def _parse(content: bytes) -> PricingCatalog:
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
    return PricingCatalog(prices, updated_at=datetime.now(UTC))


def _is_used(field: str) -> bool:
    return (
        field in ModelPricing.model_fields
        or field.startswith(("supports_", "supported_"))
        or _CONTEXT_TIER_FIELD.fullmatch(field) is not None
    )


def _is_usable(max_age: timedelta) -> bool:
    if _current is None:
        return False
    if monotonic() < _retry_at:
        return True
    if _current.updated_at is None:
        return False
    return timedelta(0) <= datetime.now(UTC) - _current.updated_at < max_age


def _newest_offline_catalog() -> PricingCatalog:
    bundled = PricingCatalog.bundled()
    try:
        cached = PricingCatalog.from_file(_cache_path())
    except (OSError, ValueError):
        return bundled  # Missing or damaged; the next download rewrites it.
    if cached.updated_at is None or cached.updated_at < bundled.updated_at:
        return bundled
    return cached


def _cache_path() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.environ.get("LOCALAPPDATA")
    return Path(base or Path.home() / ".cache") / "tokenary" / "prices.json.gz"
