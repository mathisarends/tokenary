# Refresh or pin prices

`fetch_prices()` downloads the full list on every call. It raises
`httpx2.HTTPError` if the download fails and `ValueError` if the response is not
a price list. tokenary doesn't cache the result, because the right place depends
on your app.

## Once a day in a script or local app

`save()` replaces an existing file atomically.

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

## In the background of a server

Keep prices in memory and refresh them in a background task, never while
handling a request.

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

## Pinned to reproduce a report

Save the prices and load them again next time.

```python
prices.save("prices.json.gz")
pinned = Prices.from_file("prices.json.gz")
cost = estimate(response.model, response.usage, prices=pinned)
```
