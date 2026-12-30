"""Replace the bundled prices with the current LiteLLM catalog."""

import asyncio
from pathlib import Path

from tokenary import ModelPricing, PricingCatalog
from tokenary.live import download_catalog

BUNDLE = Path(__file__).parents[1] / "tokenary/data/prices.json.gz"


def describe(pricing: ModelPricing) -> str:
    rates = pricing.rates(0)
    if rates is None:
        return "unpriced"
    return f"${rates.input * 1e6:g} in / ${rates.output * 1e6:g} out per 1M"


def main() -> None:
    old = PricingCatalog.from_file(BUNDLE).models if BUNDLE.exists() else {}
    catalog = asyncio.run(download_catalog())
    new = catalog.models
    for name in sorted(old.keys() & new.keys()):
        before, after = describe(old[name]), describe(new[name])
        if before != after:
            print(f"{name}: {before} -> {after}")
    print(
        f"{len(new)} models, {len(new.keys() - old.keys())} added, "
        f"{len(old.keys() - new.keys())} removed"
    )
    catalog.save(BUNDLE)


if __name__ == "__main__":
    main()
