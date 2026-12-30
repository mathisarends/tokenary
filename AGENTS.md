# Working on tokenary

Tokenary is a Python 3.13+ library that estimates LLM token costs. Start with
[README.md](README.md). Documentation is in English; `tickets/` records completed
reviews of 0.2 and historical evidence, not the current API or backlog.

## Repository map

| Path | Responsibility |
| --- | --- |
| `tokenary/usage.py` | `TokenUsage` and recognition of provider usage objects |
| `tokenary/cost.py` | `estimate()` and `CostEstimate` |
| `tokenary/pricing.py` | Rates, context tiers and metadata of one model |
| `tokenary/catalog.py` | Catalogs, model name lookup and price files |
| `tokenary/live.py` | Opt-in download, memory and disk cache, fallback |
| `tokenary/data/prices.json.gz` | Bundled prices, written by `scripts/update_prices.py` |

## Contracts to preserve

- Scope is token costs. Tool fees, media, storage, usage storage and log parsing
  belong elsewhere.
- `estimate()` performs no network I/O and never raises for a missing price; it
  returns `source="unpriced"`. Unrecognized or negative usage does raise.
- `uncached_input_tokens`, `cache_read_tokens` and `cache_write_tokens` are disjoint.
  `cache_write_long_tokens` and `reasoning_tokens` are subsets, never billed twice.
- Context thresholds are strict (`input_tokens > threshold`), use the whole prompt
  including cache, and apply to the whole request.
- Name lookup never guesses a price across vendors.
- Live refresh is explicit and asynchronous. A failed refresh warns and falls back
  to the newest cached or bundled prices.
- Do not hand-edit the bundled prices; see
  [development](docs/development.md#update-the-bundled-prices).

## Verification and delivery

Run `uv sync --locked`, then the checks documented in
[development](docs/development.md):

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv build --wheel
```

After catalog or public API changes, also run the examples and the isolated wheel
smoke test. Keep tests offline and independent of current upstream prices. Report
checks actually performed.

Use a `codex/` branch from current `origin/main` and preserve unrelated local
changes, using a separate worktree when needed. Keep a PR focused and do not merge
it unless the user requests a merge. Update the relevant guide when behavior changes.
