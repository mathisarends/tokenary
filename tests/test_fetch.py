import json
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta

import httpx2
import pytest

from tokenary import estimate, fetch_prices

PRICE_LIST = {
    "sample_spec": {"max_tokens": "documentation, not a number"},
    "new-model": {
        "input_cost_per_token": 1.0,
        "output_cost_per_token": 2.0,
        "output_cost_per_token_above_200k_tokens": 3.0,
        "input_cost_per_token_priority": 4.0,
        "output_cost_per_image": 5.0,
        "source": "https://example.test",
        "supports_vision": True,
    },
    "broken-model": {"input_cost_per_token": "free"},
}


class Upstream:
    def __init__(self) -> None:
        self.calls = 0
        self.status = 200
        self.content = json.dumps(PRICE_LIST)
        self.error: Exception | None = None
        self.client_thread: threading.Thread | None = None

    async def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return httpx2.Response(self.status, text=self.content)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def upstream(monkeypatch: pytest.MonkeyPatch) -> Upstream:
    upstream = Upstream()
    client = httpx2.AsyncClient

    def create_client() -> httpx2.AsyncClient:
        upstream.client_thread = threading.current_thread()
        return client(transport=httpx2.MockTransport(upstream.handle))

    monkeypatch.setattr(httpx2, "AsyncClient", create_client)
    return upstream


@pytest.mark.anyio
class TestFetchPrices:
    async def test_keeps_only_used_fields_of_valid_models(
        self, upstream: Upstream
    ) -> None:
        prices = await fetch_prices()
        assert set(prices.models) == {"new-model"}
        assert prices.models["new-model"].model_dump(exclude_unset=True) == {
            "input_cost_per_token": 1.0,
            "output_cost_per_token": 2.0,
            "output_cost_per_token_above_200k_tokens": 3.0,
            "supports_vision": True,
        }

    async def test_is_dated_with_the_download_time(self, upstream: Upstream) -> None:
        prices = await fetch_prices()
        assert prices.updated_at is not None
        # smelt: ignore[tests/nondeterministic-data] -- fetch_prices has a real clock
        assert datetime.now(UTC) - prices.updated_at < timedelta(minutes=1)

    async def test_result_prices_an_estimate(self, upstream: Upstream) -> None:
        usage = {"input_tokens": 3, "output_tokens": 1}
        cost = estimate("new-model", usage, prices=await fetch_prices())
        assert cost is not None
        assert cost.total_cost == 5.0

    async def test_certificates_are_not_loaded_on_the_event_loop_thread(
        self, upstream: Upstream
    ) -> None:
        await fetch_prices()
        assert upstream.client_thread is not None
        assert upstream.client_thread is not threading.current_thread()

    async def test_every_call_downloads(self, upstream: Upstream) -> None:
        await fetch_prices()
        await fetch_prices()
        assert upstream.calls == 2


@pytest.mark.anyio
class TestFailure:
    async def test_connection_error(self, upstream: Upstream) -> None:
        upstream.error = httpx2.ConnectError("offline")
        with pytest.raises(httpx2.HTTPError, match="offline"):
            await fetch_prices()

    async def test_http_error(self, upstream: Upstream) -> None:
        upstream.status = 503
        with pytest.raises(httpx2.HTTPError, match="503"):
            await fetch_prices()

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ("not json", "Expecting value"),
            ("[]", "not a JSON object"),
            ("{}", "no token prices"),
        ],
    )
    async def test_not_a_price_list(
        self, upstream: Upstream, content: str, message: str
    ) -> None:
        upstream.content = content
        with pytest.raises(ValueError, match=message):
            await fetch_prices()


def test_offline_use_does_not_import_the_http_client() -> None:
    code = (
        "import sys, tokenary\n"
        "tokenary.estimate('gpt-4o', {'input_tokens': 1, 'output_tokens': 1})\n"
        "assert 'httpx2' not in sys.modules\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, timeout=30)
