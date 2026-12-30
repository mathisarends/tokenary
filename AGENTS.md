# Working on tokenary

Tokenary is a Python 3.13+ library that estimates LLM token costs. Start with
[README.md](README.md). Documentation is in English.

## Repository map

| Path | Responsibility |
| --- | --- |
| `tokenary/usage.py` | `Usage` and recognition of provider usage objects |
| `tokenary/cost.py` | `estimate()` and `Cost` |
| `tokenary/pricing.py` | Rates, context tiers and metadata of one model |
| `tokenary/prices.py` | `Prices`, name lookup, price files and `get_model()` |
| `tokenary/fetch.py` | `fetch_prices()`, a plain download |
| `tokenary/data/prices.json.gz` | Shipped prices, written by `scripts/update_prices.py` |

## Contracts to preserve

- Scope is token costs. Tool fees, media, storage, usage storage and log parsing
  belong elsewhere.
- `estimate()` performs no network I/O. An unknown price gives `None`, never zero
  and never an exception. Unrecognized or negative usage does raise.
- `uncached_input_tokens`, `cache_read_tokens` and `cache_write_tokens` are disjoint.
  `cache_write_long_tokens` and `reasoning_tokens` are subsets, never billed twice.
- Context thresholds are strict (`input_tokens > threshold`), use the whole prompt
  including cache, and apply to the whole request.
- Name lookup never guesses a price across vendors.
- `fetch_prices()` is explicit, asynchronous and raises on failure. Caching, refresh
  intervals and fallbacks belong to the app. The shipped prices are the default and
  an internal detail, not part of the public API.
- Prices are data. Do not generate code from them or hand-edit the shipped file; see
  [development](docs/development.md#update-the-shipped-prices).

## Verification and delivery

Run `uv sync --locked`, then the checks documented in
[development](docs/development.md):

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build --wheel
```

After price data or public API changes, also run the examples and the isolated wheel
smoke test. Keep tests offline and independent of current upstream prices. Report
checks actually performed.

Use a `codex/` branch from current `origin/main` and preserve unrelated local
changes, using a separate worktree when needed. Keep a PR focused and do not merge
it unless the user requests a merge. Update the relevant guide when behavior changes.
