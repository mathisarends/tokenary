# Development

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run smelt style sync --check --active
uv run smelt check
uv build --wheel
```

Tests are offline. CI runs these checks and the examples on Python 3.13 and 3.14,
then tests the built wheel in an isolated environment:

```bash
uv run --isolated --no-project --with dist/tokenary-0.3.0-py3-none-any.whl python -I scripts/smoke_installed.py
```

Smelt checks its [House Style](https://github.com/mathisarends/smelt/blob/v0.43.0/docs/policy.md)
from `.smelt/style.yml`. Never edit that copy. Put project choices in `smelt.yml`,
and run `uv run smelt style sync` after an upgrade.

## Pricing rules

- `uncached_input_tokens`, `cache_read_tokens` and `cache_write_tokens` are disjoint.
  `cache_write_long_tokens` and `reasoning_tokens` are subsets, never billed twice.
- Context thresholds are strict (`input_tokens > threshold`), use the whole prompt
  including cache, and apply to the whole request.
- Name lookup never guesses a price across vendors. Resellers and clouds can charge
  different prices.
- The shipped prices are the default and an internal detail, not part of the public
  API. Prices are data, so do not generate code from them.

## Update the shipped prices

```bash
uv run python scripts/update_prices.py
```

This downloads the current LiteLLM price list, prints every changed input or output
price and replaces `tokenary/data/prices.json.gz`. Review the output, run the tests
and commit the file. Only fields that `ModelPricing` uses are kept.
