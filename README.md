# tokenary

Estimate what LLM token usage costs at API list prices. Pass a response's usage
object, get USD. Prices come from
[LiteLLM](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json)
and ship with the package, so no setup or network access is needed.

```bash
pip install tokenary
```

Requires Python 3.13 or newer.

## Estimate a cost

```python
from tokenary import estimate

cost = estimate(response.model, response.usage)

cost.total_cost  # USD
cost.input_cost, cost.cache_read_cost, cost.cache_write_cost, cost.output_cost
cost.source      # "list_price" or "unpriced"
```

`usage` can be an SDK object or a dict from OpenAI (Responses, Chat Completions,
Embeddings) or Anthropic; the format is recognized automatically. An unknown model
does not raise: its estimate has the source `"unpriced"` and costs of zero.

## Track usage

Store the token counts per request and price them when you show them:

```python
from tokenary import TokenUsage, estimate

usage = TokenUsage.from_provider(response.usage)
row = usage.model_dump()  # Plain integers for your database

cost = estimate(model, TokenUsage(**row))
```

| Counter | Meaning |
| --- | --- |
| `uncached_input_tokens` | Prompt tokens billed at the normal input price |
| `cache_read_tokens` | Prompt tokens read from the cache |
| `cache_write_tokens` | Prompt tokens written to the cache |
| `cache_write_long_tokens` | Part of the writes with a 1-hour (Anthropic) or 12-hour (OpenAI) lifetime |
| `output_tokens` | All output tokens, including reasoning |
| `reasoning_tokens` | Part of the output; informational, billed as output |

`usage.input_tokens` is the whole prompt. Create a `TokenUsage` yourself for other
providers. Old usage is priced with the catalog you pass, so also store
`total_cost` if past amounts must never change. Keep one record per request:
long-context prices depend on the size of each prompt.

## Keep prices current

The bundled prices are as old as the installed version. Opt into current ones:

```python
from tokenary import PricingCatalog, estimate

catalog = await PricingCatalog.live()
cost = estimate(response.model, response.usage, catalog=catalog)
```

`live()` downloads at most once per 24 hours (`max_age=timedelta(...)`) and is cheap
to await per request. Prices are cached in memory and in `tokenary/prices.json.gz`
below `XDG_CACHE_HOME`, `LOCALAPPDATA` or `~/.cache`. If a refresh fails, it warns,
returns the newest prices available offline and tries again after a minute.
`catalog.updated_at` tells how old the prices are.

To pin prices, use `catalog.save("prices.json.gz")` and
`PricingCatalog.from_file("prices.json.gz")`. For your own prices, pass a dict in
LiteLLM's format:

```python
catalog = PricingCatalog(
    {"my-model": {"input_cost_per_token": 1e-6, "output_cost_per_token": 5e-6}}
)
```

## Model names

Besides exact LiteLLM names, lookups ignore case, follow LiteLLM's aliases such as
`claude-opus-latest`, drop suffixes like `[1m]` and accept a model maker's own
prefix (`anthropic/claude-...`) or its absence (`mistral-large-latest`). A
reseller's price is never guessed from another vendor's.

Catalog entries also carry [model limits and capabilities](docs/model-metadata.md).

## What an estimate leaves out

Estimates are API-equivalent list prices, not your bill. They cover tokens only:

- Fees for web search and other tools, images, or storage are not included.
- Audio tokens are priced as text, which is usually too low.
- Priority, fast, flex and batch requests are priced at the standard rate.
- Reasoning tokens use the output price, even for the few models with a separate one.
- Cache tokens without a published price use the normal input price.

## More

[Upgrading from 0.2](docs/migration.md) · [Development](docs/development.md)
