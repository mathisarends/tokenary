import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2
import pytest

from tokenary import PricingCatalog, live

pytestmark = pytest.mark.anyio


class Upstream:
    def __init__(self) -> None:
        self.calls = 0
        self.content = json.dumps(prices(1.0))
        self.error: Exception | None = None
        self.status = 200

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.calls += 1
        await asyncio.sleep(0)
        if self.error is not None:
            raise self.error
        return httpx2.Response(self.status, text=self.content)


def prices(rate: float) -> dict[str, object]:
    return {
        "sample_spec": {"max_tokens": "documentation, not a number"},
        "new-model": {
            "input_cost_per_token": rate,
            "output_cost_per_token": rate,
            "output_cost_per_token_above_200k_tokens": rate,
            "input_cost_per_token_priority": rate,
            "output_cost_per_image": rate,
            "source": "https://example.test",
            "supports_vision": True,
        },
        "broken-model": {"input_cost_per_token": "free"},
    }


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def cache_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    return tmp_path / "tokenary" / "prices.json.gz"


@pytest.fixture
def restart(monkeypatch: pytest.MonkeyPatch) -> Callable[[], None]:
    def forget_memory() -> None:
        monkeypatch.setattr(live, "_current", None)
        monkeypatch.setattr(live, "_retry_at", 0.0)

    return forget_memory


@pytest.fixture
def upstream(
    monkeypatch: pytest.MonkeyPatch, cache_path: Path, restart: Callable[[], None]
) -> Upstream:
    restart()
    upstream = Upstream()
    client = httpx2.AsyncClient
    monkeypatch.setattr(
        live.httpx2,
        "AsyncClient",
        lambda: client(transport=httpx2.MockTransport(upstream.handle)),
    )
    # Independent of the real bundle's age, which may still be fresh.
    old = PricingCatalog(
        {"old-model": {}}, updated_at=datetime.now(UTC) - timedelta(days=90)
    )
    monkeypatch.setattr(PricingCatalog, "bundled", lambda: old)
    return upstream


class TestRefresh:
    async def test_download_keeps_only_used_fields_of_valid_models(
        self, upstream: Upstream
    ) -> None:
        catalog = await PricingCatalog.live()
        assert set(catalog.models) == {"new-model"}
        assert catalog.models["new-model"].model_dump(exclude_unset=True) == {
            "input_cost_per_token": 1.0,
            "output_cost_per_token": 1.0,
            "output_cost_per_token_above_200k_tokens": 1.0,
            "supports_vision": True,
        }

    async def test_fresh_prices_are_reused(self, upstream: Upstream) -> None:
        first = await PricingCatalog.live()
        assert await PricingCatalog.live() is first
        assert upstream.calls == 1

    async def test_concurrent_callers_share_one_download(
        self, upstream: Upstream
    ) -> None:
        results = await asyncio.gather(*(PricingCatalog.live() for _ in range(20)))
        assert len({id(catalog) for catalog in results}) == 1
        assert upstream.calls == 1

    async def test_expired_prices_are_replaced(self, upstream: Upstream) -> None:
        old = await PricingCatalog.live()
        upstream.content = json.dumps(prices(2.0))
        new = await PricingCatalog.live(max_age=timedelta(0))
        assert old.models["new-model"].input_cost_per_token == 1.0
        assert new.models["new-model"].input_cost_per_token == 2.0


class TestDiskCache:
    async def test_restart_reuses_the_file(
        self, upstream: Upstream, cache_path: Path, restart: Callable[[], None]
    ) -> None:
        first = await PricingCatalog.live()
        assert cache_path.exists()
        restart()
        second = await PricingCatalog.live()
        assert second.updated_at == first.updated_at
        assert upstream.calls == 1

    async def test_damaged_file_is_replaced(
        self, upstream: Upstream, cache_path: Path
    ) -> None:
        cache_path.parent.mkdir()
        cache_path.write_bytes(b"damaged")
        await PricingCatalog.live()
        assert "new-model" in PricingCatalog.from_file(cache_path).models

    async def test_unwritable_cache_only_warns(
        self, upstream: Upstream, cache_path: Path
    ) -> None:
        cache_path.parent.write_text("a file where the directory belongs")
        with pytest.warns(UserWarning, match="Could not cache prices"):
            catalog = await PricingCatalog.live()
        assert "new-model" in catalog.models


class TestFailure:
    @pytest.mark.parametrize(
        ("status", "content", "error"),
        [
            (200, "", httpx2.ConnectError("offline")),
            (503, "", None),
            (200, "not json", None),
            (200, "[]", None),
            (200, "{}", None),
        ],
    )
    async def test_falls_back_to_bundled_prices_with_a_warning(
        self, upstream: Upstream, status: int, content: str, error: Exception | None
    ) -> None:
        upstream.status, upstream.content, upstream.error = status, content, error
        with pytest.warns(UserWarning, match="Price refresh failed"):
            catalog = await PricingCatalog.live()
        assert "old-model" in catalog.models

    async def test_prefers_expired_disk_cache_over_older_bundle(
        self, upstream: Upstream, cache_path: Path
    ) -> None:
        PricingCatalog(
            {"cached-model": {}}, updated_at=datetime.now(UTC) - timedelta(days=2)
        ).save(cache_path)
        upstream.error = httpx2.ConnectError("offline")
        with pytest.warns(UserWarning, match="Price refresh failed"):
            catalog = await PricingCatalog.live()
        assert "cached-model" in catalog.models

    async def test_retries_only_after_a_pause(
        self, upstream: Upstream, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        upstream.error = httpx2.ConnectError("offline")
        with pytest.warns(UserWarning, match="Price refresh failed"):
            await PricingCatalog.live()
        await PricingCatalog.live()
        assert upstream.calls == 1

        upstream.error = None
        monkeypatch.setattr(live, "_retry_at", 0.0)
        catalog = await PricingCatalog.live()
        assert "new-model" in catalog.models
        assert upstream.calls == 2
