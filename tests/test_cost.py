import pytest

from tokenary import Prices, Usage, estimate


@pytest.fixture
def prices() -> Prices:
    return Prices(
        {
            "claude": {
                "input_cost_per_token": 3e-6,
                "output_cost_per_token": 1.5e-5,
                "cache_read_input_token_cost": 3e-7,
                "cache_creation_input_token_cost": 3.75e-6,
                "cache_creation_input_token_cost_above_1hr": 6e-6,
                "input_cost_per_token_above_200k_tokens": 6e-6,
                "output_cost_per_token_above_200k_tokens": 2.25e-5,
            },
            "o1": {"input_cost_per_token": 1.5e-5, "output_cost_per_token": 6e-5},
            "image-model": {"output_cost_per_image": 0.04},
        }
    )


class TestListPrice:
    def test_every_category(self, prices: Prices) -> None:
        usage = Usage(
            uncached_input_tokens=50,
            cache_read_tokens=1000,
            cache_write_tokens=100,
            cache_write_long_tokens=20,
            output_tokens=10,
        )
        cost = estimate("claude", usage, prices=prices)
        assert cost is not None
        assert cost.input_cost == pytest.approx(50 * 3e-6)
        assert cost.cache_read_cost == pytest.approx(1000 * 3e-7)
        assert cost.cache_write_cost == pytest.approx(80 * 3.75e-6 + 20 * 6e-6)
        assert cost.output_cost == pytest.approx(10 * 1.5e-5)
        assert cost.total_cost == pytest.approx(0.00102)

    def test_reasoning_is_billed_once_as_output(self, prices: Prices) -> None:
        usage = {
            "input_tokens": 100,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens": 1186,
            "output_tokens_details": {"reasoning_tokens": 1024},
        }
        cost = estimate("o1", usage, prices=prices)
        assert cost is not None
        assert cost.total_cost == pytest.approx(0.07266)

    def test_cached_prompt_counts_towards_the_context_tier(
        self, prices: Prices
    ) -> None:
        usage = {
            "input_tokens": 1,
            "output_tokens": 1,
            "cache_read_input_tokens": 200_000,
        }
        cost = estimate("claude", usage, prices=prices)
        assert cost is not None
        assert cost.cache_read_cost == pytest.approx(200_000 * 6e-7)
        assert cost.output_cost == pytest.approx(2.25e-5)

    def test_web_search_does_not_prevent_token_costs(self, prices: Prices) -> None:
        usage = {
            "input_tokens": 1000,
            "output_tokens": 0,
            "server_tool_use": {"web_search_requests": 3},
        }
        cost = estimate("claude", usage, prices=prices)
        assert cost is not None
        assert cost.total_cost == pytest.approx(0.003)


class TestUnknownPrice:
    @pytest.mark.parametrize("model", ["unknown", "image-model"])
    def test_is_none_rather_than_free(self, prices: Prices, model: str) -> None:
        usage = Usage(uncached_input_tokens=10)
        assert estimate(model, usage, prices=prices) is None

    def test_zero_price_is_a_cost(self) -> None:
        prices = Prices(
            {"free": {"input_cost_per_token": 0, "output_cost_per_token": 0}}
        )
        cost = estimate("free", Usage(output_tokens=10), prices=prices)
        assert cost is not None
        assert cost.total_cost == 0


def test_shipped_prices_are_the_default() -> None:
    cost = estimate("gpt-4o", {"prompt_tokens": 1000, "completion_tokens": 500})
    assert cost is not None
    assert cost.total_cost > 0


def test_total_is_serialized(prices: Prices) -> None:
    cost = estimate("o1", Usage(output_tokens=1000), prices=prices)
    assert cost is not None
    assert cost.model_dump() == {
        "model": "o1",
        "input_cost": 0.0,
        "cache_read_cost": 0.0,
        "cache_write_cost": 0.0,
        "output_cost": pytest.approx(0.06),
        "total_cost": pytest.approx(0.06),
    }
