"""Estimate what token usage costs at API list prices."""

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, computed_field

from .catalog import PricingCatalog
from .usage import TokenUsage


class CostEstimate(BaseModel):
    """USD at list prices. All costs are zero when source is "unpriced"."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str
    source: Literal["list_price", "unpriced"]
    input_cost: float = 0.0
    cache_read_cost: float = 0.0
    cache_write_cost: float = 0.0
    output_cost: float = 0.0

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


def estimate(
    model: str, usage: object, *, catalog: PricingCatalog | None = None
) -> CostEstimate:
    """Price a TokenUsage or a provider's usage object, without network access.

    A model without a known price gives an "unpriced" estimate instead of an error.
    """
    if not isinstance(usage, TokenUsage):
        usage = TokenUsage.from_provider(usage)
    pricing = (catalog or PricingCatalog.bundled()).find(model)
    rates = pricing.rates(usage.input_tokens) if pricing is not None else None
    if rates is None:
        return CostEstimate(model=model, source="unpriced")

    short_cache_writes = usage.cache_write_tokens - usage.cache_write_long_tokens
    return CostEstimate(
        model=model,
        source="list_price",
        input_cost=usage.uncached_input_tokens * rates.input,
        cache_read_cost=usage.cache_read_tokens * rates.cache_read,
        cache_write_cost=short_cache_writes * rates.cache_write
        + usage.cache_write_long_tokens * rates.cache_write_long,
        output_cost=usage.output_tokens * rates.output,
    )
