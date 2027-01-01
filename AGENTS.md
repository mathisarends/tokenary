# Working on tokenary

Start with [README.md](README.md). Documentation is in English.

## Contracts to preserve

- Scope is token costs. Tool fees, media, storage and log parsing belong elsewhere.
- `estimate()` performs no network I/O. An unknown price gives `None`, never zero and
  never an exception. Unrecognized or negative usage does raise.
- Keep the [pricing rules](docs/development.md#pricing-rules).
- `fetch_prices()` raises on failure. Caching and fallbacks belong to the app.
- Never hand-edit the [shipped prices](docs/development.md#update-the-shipped-prices).

## Verification and delivery

Run the [documented checks](docs/development.md). After price data or public API
changes, also run the examples and the wheel smoke test. Keep tests offline and
independent of current upstream prices. Report checks actually performed.

Use a `codex/` branch from current `origin/main` and preserve unrelated local changes.
Keep a PR focused and merge only when the user asks. Update the relevant guide when
behavior changes.
