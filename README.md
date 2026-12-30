# 🧾 tokenary

[![CI](https://github.com/mathisarends/tokenary/actions/workflows/ci.yaml/badge.svg)](https://github.com/mathisarends/tokenary/actions/workflows/ci.yaml)
![Python](https://img.shields.io/badge/python-3.13%2B-blue)
[![PyPI](https://img.shields.io/pypi/v/tokenary)](https://pypi.org/project/tokenary/)

Estimate LLM token costs in Python. Pass an OpenAI or Anthropic usage object
to get a USD breakdown for input, cache reads, cache writes and output.
tokenary ships with [LiteLLM's list prices](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json)
so you can price requests offline.

## Quickstart

You'll need Python 3.13+ and Git. The examples use the 0.3 API on `main`.

```bash
pip install git+https://github.com/mathisarends/tokenary.git@main
```

Try it without an API key. Of the 5,000 prompt tokens in this Chat Completions
response, 4,096 came from the cache.

```python
from tokenary import estimate

usage = {
    "prompt_tokens": 5000,
    "prompt_tokens_details": {"cached_tokens": 4096},
    "completion_tokens": 700,
}
cost = estimate("gpt-4o", usage)

print(f"Uncached input  ${cost.input_cost:.5f}")
print(f"Cached input    ${cost.cache_read_cost:.5f}")
print(f"Output          ${cost.output_cost:.5f}")
print(f"Total           ${cost.total_cost:.5f}")
```

```text
Uncached input  $0.00226
Cached input    $0.00512
Output          $0.00700
Total           $0.01438
```

## Price an SDK response

Pass `response.usage` directly from OpenAI Responses, Chat Completions,
Embeddings or Anthropic Messages. Dictionaries work too.

```python
cost = estimate(response.model, response.usage)

if cost is None:
    print(f"No price for {response.model}")
else:
    print(f"{cost.model}  ${cost.total_cost:.5f}")
```

A missing price gives you `None` rather than zero, so an unknown model never
looks free. Report those requests separately instead of adding them to a sum.
Negative counts and unrecognized usage raise `ValueError`.

Model lookup ignores case, follows LiteLLM aliases and accepts names like
`anthropic/claude-sonnet-4-5[1m]`. tokenary never substitutes another
vendor's price.

## Save usage and price it later

Keep one record per request. When the full prompt, including cached tokens,
exceeds a model's long-context threshold, the higher tier applies to the
whole request.

```python
from tokenary import Usage, estimate

usage = Usage.from_provider(response.usage)
row = {"model": response.model, "usage": usage.model_dump()}

# Later, when you build a report
cost = estimate(row["model"], Usage(**row["usage"]))
```

Add the time of the request to group costs by day. Save `cost.total_cost`
alongside the counts if the original estimate should stay fixed. See
[the usage report example](https://github.com/mathisarends/tokenary/blob/main/examples/track_usage.py)
for a total across models.

## Price a custom model

For other providers, split the prompt into uncached input, cache reads and
cache writes. Try the same request at $1 per million input tokens and
$5 per million output tokens.

```python
from tokenary import Prices, Usage, estimate

usage = Usage(
    uncached_input_tokens=904,
    cache_read_tokens=4096,
    output_tokens=700,
)
prices = Prices(
    {"my-model": {"input_cost_per_token": 1e-6, "output_cost_per_token": 5e-6}}
)
cost = estimate("my-model", usage, prices=prices)
print(f"${cost.total_cost:.5f}")  # $0.00850
```

`usage.input_tokens` totals all three parts of the prompt. Without a separate
cache rate, all 5,000 tokens use the input rate.

Include long-lived writes in `cache_write_tokens` and reasoning in
`output_tokens`. The two optional counters are subsets of those totals.
`cache_write_long_tokens` tracks 1-hour Anthropic or 12-hour OpenAI writes.
`reasoning_tokens` tracks how much of the output went to reasoning.

## Refresh or pin prices

`estimate()` always runs offline with the prices of your installed version.
Updating the package is enough for many apps. To pick up price changes between
releases, download the current list inside an async function.

```python
from tokenary import estimate, fetch_prices

prices = await fetch_prices()
cost = estimate(response.model, response.usage, prices=prices)
```

Every call downloads the full list and raises if that fails. tokenary
doesn't cache the result, because the right place depends on your app.

In a script or local app, keep a file and refresh it once a day.

```python
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tokenary import Prices, fetch_prices


async def daily_prices(path: Path) -> Prices:
    if path.exists():
        prices = Prices.from_file(path)
        if datetime.now(UTC) - prices.updated_at < timedelta(days=1):
            return prices
    prices = await fetch_prices()
    prices.save(path)
    return prices
```

On a server, keep prices in memory and refresh them in a background task,
never while handling a request.

```python
import asyncio
import logging

from tokenary import Prices, fetch_prices

prices: Prices | None = None  # None uses the prices of the installed version


async def refresh_prices() -> None:
    global prices
    while True:
        try:
            prices = await fetch_prices()
        except Exception:
            logging.exception("Price refresh failed; keeping the previous prices")
        await asyncio.sleep(24 * 60 * 60)
```

Start the task with your app and pass `prices=prices` to `estimate()`. Every
instance can refresh on its own. Share a saved file only if all of them must
use identical prices.

To reproduce a report, save the prices and load them again next time.

```python
prices.save("prices.json.gz")
pinned = Prices.from_file("prices.json.gz")
cost = estimate(response.model, response.usage, prices=pinned)
```

## What the estimate covers

tokenary estimates token costs at standard rates. Batch, flex, fast and
priority pricing can change your bill. Reasoning uses the output rate and
audio tokens use text rates. The estimate excludes fees for tools, images
and storage.

[Model limits and capabilities](https://github.com/mathisarends/tokenary/blob/main/docs/model-metadata.md) · [Upgrading from 0.2](https://github.com/mathisarends/tokenary/blob/main/docs/migration.md) · [Development](https://github.com/mathisarends/tokenary/blob/main/docs/development.md)
