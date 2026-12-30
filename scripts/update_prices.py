"""Replace the shipped prices with the current LiteLLM price list."""

import asyncio
from pathlib import Path

from tokenary import ModelPricing, Prices, fetch_prices

SHIPPED = Path(__file__).parents[1] / "tokenary/data/prices.json.gz"


def describe(pricing: ModelPricing) -> str:
    rates = pricing.rates(0)
    if rates is None:
        return "unpriced"
    return f"${rates.input * 1e6:g} in / ${rates.output * 1e6:g} out per 1M"


def main() -> None:
    old = Prices.from_file(SHIPPED).models if SHIPPED.exists() else {}
    prices = asyncio.run(fetch_prices())
    new = prices.models
    for name in sorted(old.keys() & new.keys()):
        before, after = describe(old[name]), describe(new[name])
        if before != after:
            print(f"{name}: {before} -> {after}")
    print(
        f"{len(new)} models, {len(new.keys() - old.keys())} added, "
        f"{len(old.keys() - new.keys())} removed"
    )
    prices.save(SHIPPED)


if __name__ == "__main__":
    main()
