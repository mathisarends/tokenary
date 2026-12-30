# Development

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build --wheel
```

Tests are offline. CI runs these checks and the examples on Python 3.13 and 3.14,
then tests the built wheel in an isolated environment:

```bash
uv run --isolated --no-project --with dist/tokenary-0.3.0-py3-none-any.whl python -I scripts/smoke_installed.py
```

## Update the shipped prices

```bash
uv run python scripts/update_prices.py
```

This downloads the current LiteLLM price list, prints every changed input or output
price and replaces `tokenary/data/prices.json.gz`. Review the output, run the tests
and commit the file. Only fields that `ModelPricing` uses are kept.
