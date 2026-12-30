"""Estimate what token usage costs at API list prices."""

import math

from pydantic import BaseModel, ConfigDict, computed_field

from .prices import Prices, get_model
from .usage import Usage


class Cost(BaseModel):
    """USD at API list prices."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str
    input_cost: float
    cache_read_cost: float
    cache_write_cost: float
    output_cost: float

    @computed_field
    @property
    def total_cost(self) -> float:
        return math.fsum(
            (
                self.input_cost,
                self.cache_read_cost,
                self.cache_write_cost,
                self.output_cost,
            )
        )


def estimate(model: str, usage: object, *, prices: Prices | None = None) -> Cost | None:
    """Price a Usage or a provider's usage object; None if the price is unknown.

    Uses the prices shipped with this version unless others are given. Never
    accesses the network.
    """
    if not isinstance(usage, Usage):
        usage = Usage.from_provider(usage)
    pricing = get_model(model, prices=prices)
    rates = pricing.rates(usage.input_tokens) if pricing is not None else None
    if rates is None:
        return None

    short_cache_writes = usage.cache_write_tokens - usage.cache_write_long_tokens
    return Cost(
        model=model,
        input_cost=usage.uncached_input_tokens * rates.input,
        cache_read_cost=usage.cache_read_tokens * rates.cache_read,
        cache_write_cost=short_cache_writes * rates.cache_write
        + usage.cache_write_long_tokens * rates.cache_write_long,
        output_cost=usage.output_tokens * rates.output,
    )
