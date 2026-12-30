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
| `calculate(...)`, `UsageCostRequest` | `estimate(model, usage)` with a provider usage object or `TokenUsage` |
| `from_openai_usage`, `from_anthropic_usage` | Automatic, or `TokenUsage.from_provider(usage)` |
| `CostBreakdown` | `CostEstimate` |
| `cached_input_cost`, `cache_creation_cost` | `cache_read_cost`, `cache_write_cost` |
| `reasoning_cost` | Included in `output_cost` |
| `MissingPriceError`, `KeyError` for unknown models | `cost.source == "unpriced"` |
| `UnsupportedUsageError` for tools and service tiers | Tokens are priced at the standard rate |
| `get_default_catalog()` | `PricingCatalog.bundled()` |
| `LivePricingCatalog(...).get_catalog()` | `await PricingCatalog.live()` |
| `PricingCatalog.from_raw_prices(prices)` | `PricingCatalog(prices)` |
| `ModelName` enum | Model name strings |
| `tokenary-generate` | `catalog.save(path)` and `PricingCatalog.from_file(path)` |
| Catalog and source checksums | `catalog.updated_at` |

Audio, image, code interpreter, file search and vector store costs were removed.

**Token counts changed meaning.** `UsageCostRequest.input_tokens` was the whole
prompt including cache tokens. `TokenUsage` splits the prompt into disjoint
counters, so convert stored 0.2 counts like this:

```python
TokenUsage(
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

`LivePricingCatalog` raised when a refresh failed. `PricingCatalog.live()` warns and
falls back to cached or bundled prices instead; check `catalog.updated_at` if their
age matters. Price files and caches written by 0.2 cannot be read.
