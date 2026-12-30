# Upgrading from 0.2 to 0.3

0.3 covers token costs only and replaces the calculation API with one function.

```python
# 0.2
result = calculate(from_anthropic_usage(model, response.usage))

# 0.3
cost = estimate(model, response.usage)
```

| 0.2 | 0.3 |
| --- | --- |
| `calculate(...)`, `UsageCostRequest` | `estimate(model, usage)` with a provider usage object or `Usage` |
| `from_openai_usage`, `from_anthropic_usage` | Automatic, or `Usage.from_provider(usage)` |
| `CostBreakdown` | `Cost` |
| `cached_input_cost`, `cache_creation_cost` | `cache_read_cost`, `cache_write_cost` |
| `reasoning_cost` | Included in `output_cost` |
| `MissingPriceError`, `KeyError` for unknown models | `estimate()` returns `None` |
| `UnsupportedUsageError` for tools and service tiers | Tokens are priced at the standard rate |
| `get_default_catalog().models[model]` | `get_model(model)` |
| `LivePricingCatalog(...).get_catalog()` | `await fetch_prices()`, cached by your app |
| `PricingCatalog.from_raw_prices(data)`, `catalog=` | `Prices(data)`, `prices=` |
| `ModelName` enum | Model name strings |
| `tokenary-generate` | `prices.save(path)` and `Prices.from_file(path)` |
| Catalog and source checksums | `prices.updated_at` |

Audio, image, code interpreter, file search and vector store costs were removed.

**Token counts changed meaning.** `UsageCostRequest.input_tokens` was the whole
prompt including cache tokens. `Usage` splits the prompt into disjoint
counters, so convert stored 0.2 counts like this:

```python
Usage(
    uncached_input_tokens=(
        input_tokens - cached_input_tokens - cache_creation_input_tokens
    ),
    cache_read_tokens=cached_input_tokens,
    cache_write_tokens=cache_creation_input_tokens,
    cache_write_long_tokens=cache_creation_1h_input_tokens,
    output_tokens=output_tokens,
    reasoning_tokens=reasoning_tokens,
)
```

Tokenary no longer refreshes or caches prices itself. The README has short recipes
for [local apps and servers](../README.md#refresh-or-pin-prices). Price files and caches
written by 0.2 cannot be read.
