from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

import tokenary
from tokenary import Prices, get_model


@pytest.fixture
def prices() -> Prices:
    return Prices(
        {
            "sample_spec": {"input_cost_per_token": 0.0},
            "claude-sonnet-4-5": {
                "litellm_provider": "anthropic",
                "input_cost_per_token": 3.0,
            },
            "claude-latest": {"alias_of": "claude-newest"},
            "claude-newest": {"alias_of": "claude-sonnet-4-5"},
            "loop-a": {"alias_of": "loop-b"},
            "loop-b": {"alias_of": "loop-a"},
            "dangling": {"alias_of": "missing"},
            "mistral/mistral-large": {"input_cost_per_token": 2.0},
            "reseller/other-model": {"input_cost_per_token": 9.0},
            "vendor/MixedCase": {"input_cost_per_token": 1.0},
        }
    )


class TestFind:
    @pytest.mark.parametrize(
        ("name", "input_rate"),
        [
            ("claude-sonnet-4-5", 3.0),
            (" Claude-Sonnet-4-5 ", 3.0),
            pytest.param(
                "claude-sonnet-4-5[1m]", 3.0, id="claude_code_context_variant"
            ),
            ("anthropic/claude-sonnet-4-5", 3.0),
            ("claude-latest", 3.0),
            ("mistral-large", 2.0),
            ("vendor/mixedcase", 1.0),
        ],
    )
    def test_accepted_spellings(
        self, prices: Prices, name: str, input_rate: float
    ) -> None:
        pricing = prices.find(name)
        assert pricing is not None
        assert pricing.input_cost_per_token == input_rate

    @pytest.mark.parametrize(
        "name",
        [
            "",
            "unknown",
            "sample_spec",
            "other-model",
            pytest.param(
                "reseller/claude-sonnet-4-5", id="reseller_may_charge_another_price"
            ),
            "loop-a",
            "dangling",
        ],
    )
    def test_never_guesses(self, prices: Prices, name: str) -> None:
        assert prices.find(name) is None


class TestModels:
    def test_exact_names_only(self, prices: Prices) -> None:
        assert "claude-sonnet-4-5" in prices.models
        assert "anthropic/claude-sonnet-4-5" not in prices.models
        assert "sample_spec" not in prices.models

    def test_entries_are_validated_on_first_use(self) -> None:
        prices = Prices({"broken": {"input_cost_per_token": "free"}, "ok": {}})
        assert prices.models["ok"].input_cost_per_token is None
        with pytest.raises(ValidationError, match="input_cost_per_token"):
            prices.models["broken"]


class TestFiles:
    def test_saved_prices_round_trip(self, tmp_path: Path) -> None:
        updated_at = datetime(2026, 12, 30, tzinfo=UTC)
        path = tmp_path / "nested" / "prices.json.gz"
        Prices({"own": {"input_cost_per_token": 0.5}}, updated_at=updated_at).save(path)
        loaded = Prices.from_file(path)
        assert loaded.updated_at == updated_at
        assert loaded.models["own"].input_cost_per_token == 0.5
        assert [entry.name for entry in path.parent.iterdir()] == ["prices.json.gz"]

    @pytest.mark.parametrize("content", [b"", b"{}", b"\x1f\x8b broken"])
    def test_foreign_file(self, tmp_path: Path, content: bytes) -> None:
        path = tmp_path / "prices.json.gz"
        path.write_bytes(content)
        with pytest.raises(ValueError, match="Not a tokenary price file"):
            Prices.from_file(path)


class TestShippedPrices:
    @pytest.fixture(scope="class")
    def shipped(self) -> Prices:
        return Prices.from_file(Path(tokenary.__file__).parent / "data/prices.json.gz")

    def test_are_loaded_once(self) -> None:
        assert get_model("gpt-4o") is get_model("gpt-4o")

    def test_are_dated(self, shipped: Prices) -> None:
        assert shipped.updated_at is not None

    def test_every_entry_is_valid(self, shipped: Prices) -> None:
        models = shipped.models
        priced = [name for name in models if models[name].rates(0) is not None]
        assert len(priced) > 1000

    def test_every_alias_resolves(self, shipped: Prices) -> None:
        aliases = [name for name, model in shipped.models.items() if model.alias_of]
        assert [name for name in aliases if shipped.find(name) is None] == []


class TestGetModel:
    def test_uses_shipped_prices_by_default(self) -> None:
        model = get_model("openai/gpt-4o")
        assert model is not None
        assert model.litellm_provider == "openai"

    def test_uses_given_prices(self) -> None:
        prices = Prices({"own": {"max_input_tokens": 100}})
        model = get_model("own", prices=prices)
        assert model is not None
        assert model.max_input_tokens == 100
        assert get_model("gpt-4o", prices=prices) is None
