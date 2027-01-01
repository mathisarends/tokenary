import pytest
from pydantic import ValidationError

from tokenary import ModelPricing
from tokenary.pricing import TokenRates


class TestBaseRates:
    def test_published_rates(self) -> None:
        pricing = ModelPricing(
            input_cost_per_token=4.0,
            output_cost_per_token=20.0,
            cache_read_input_token_cost=0.5,
            cache_creation_input_token_cost=5.0,
            cache_creation_input_token_cost_above_1hr=8.0,
        )
        assert pricing.rates(1) == TokenRates(4.0, 20.0, 0.5, 5.0, 8.0)

    def test_unpublished_cache_rates_use_the_input_rate(self) -> None:
        pricing = ModelPricing(input_cost_per_token=4.0, output_cost_per_token=20.0)
        assert pricing.rates(1) == TokenRates(4.0, 20.0, 4.0, 4.0, 4.0)

    def test_twelve_hour_cache_writes(self) -> None:
        pricing = ModelPricing(
            input_cost_per_token=2.0,
            output_cost_per_token=10.0,
            cache_creation_input_token_cost=2.5,
            cache_creation_input_token_cost_above_12hr=5.0,
        )
        assert pricing.rates(1).cache_write_long == 5.0

    def test_zero_is_a_price(self) -> None:
        pricing = ModelPricing(input_cost_per_token=0, output_cost_per_token=0)
        assert pricing.rates(1) == TokenRates(0, 0, 0, 0, 0)

    @pytest.mark.parametrize(
        "prices",
        [
            pytest.param({}, id="no_rates"),
            pytest.param({"input_cost_per_token": 1.0}, id="input_only"),
            pytest.param({"output_cost_per_token": 1.0}, id="output_only"),
        ],
    )
    def test_incomplete_prices_are_unpriced(self, prices: dict[str, float]) -> None:
        assert ModelPricing(**prices).rates(1) is None

    @pytest.mark.parametrize("rate", [-1, float("nan"), float("inf"), True, "0.5"])
    def test_invalid_rate(self, rate: object) -> None:
        with pytest.raises(ValidationError, match="input_cost_per_token"):
            ModelPricing(input_cost_per_token=rate)


class TestContextTiers:
    @pytest.fixture
    def pricing(self) -> ModelPricing:
        return ModelPricing(
            input_cost_per_token=1.0,
            output_cost_per_token=5.0,
            cache_read_input_token_cost=0.1,
            cache_creation_input_token_cost=1.25,
            cache_creation_input_token_cost_above_1hr=2.0,
            input_cost_per_token_above_200k_tokens=2.0,
            output_cost_per_token_above_200k_tokens=7.5,
            input_cost_per_token_above_1m_tokens=4.0,
            cache_read_input_token_cost_above_1m_tokens=0.3,
            cache_creation_input_token_cost_above_1hr_above_1m_tokens=9.0,
        )

    def test_threshold_itself_uses_the_base_rate(self, pricing: ModelPricing) -> None:
        assert pricing.rates(200_000).input == 1.0
        assert pricing.rates(200_001).input == 2.0

    def test_omitted_cache_rates_keep_their_ratio(self, pricing: ModelPricing) -> None:
        assert pricing.rates(300_000) == TokenRates(2.0, 7.5, 0.2, 2.5, 4.0)

    def test_highest_reached_tier_wins(self, pricing: ModelPricing) -> None:
        assert pricing.rates(1_000_001) == TokenRates(4.0, 5.0, 0.3, 5.0, 9.0)

    def test_service_tier_prices_are_ignored(self) -> None:
        pricing = ModelPricing(
            input_cost_per_token=1.0,
            output_cost_per_token=5.0,
            input_cost_per_token_priority=9.0,
            input_cost_per_token_above_200k_tokens_priority=9.0,
        )
        assert pricing.rates(300_000).input == 1.0


class TestMetadata:
    def test_integral_upstream_floats_are_token_counts(self) -> None:
        assert ModelPricing(max_input_tokens=128000.0).max_input_tokens == 128000

    def test_unknown_false_and_empty_stay_distinct(self) -> None:
        pricing = ModelPricing(
            max_input_tokens=128000, supports_vision=False, supported_modalities=[]
        )
        assert pricing.max_input_tokens == 128000
        assert pricing.max_output_tokens is None
        assert pricing.supports_vision is False
        assert pricing.supports_reasoning is None
        assert pricing.supported_modalities == ()

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("max_input_tokens", -1),
            ("max_output_tokens", 1.5),
            ("max_tokens", True),
            ("prompt_cache_min_tokens", "1024"),
            ("supports_vision", "false"),
            ("supported_modalities", "text"),
        ],
    )
    def test_invalid_metadata(self, field: str, value: object) -> None:
        with pytest.raises(ValidationError, match=field):
            ModelPricing(**{field: value})
