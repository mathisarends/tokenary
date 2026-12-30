import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from tokenary import PricingCatalog


@pytest.fixture
def catalog() -> PricingCatalog:
    return PricingCatalog(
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
            ("claude-sonnet-4-5[1m]", 3.0),
            ("anthropic/claude-sonnet-4-5", 3.0),
            ("claude-latest", 3.0),
            ("mistral-large", 2.0),
            ("vendor/mixedcase", 1.0),
        ],
    )
    def test_accepted_spellings(
        self, catalog: PricingCatalog, name: str, input_rate: float
    ) -> None:
        pricing = catalog.find(name)
        assert pricing is not None
        assert pricing.input_cost_per_token == input_rate

    @pytest.mark.parametrize(
        "name",
        [
            "",
            "unknown",
            "sample_spec",
            "other-model",
            "reseller/claude-sonnet-4-5",
            "loop-a",
            "dangling",
        ],
    )
    def test_never_guesses(self, catalog: PricingCatalog, name: str) -> None:
        assert catalog.find(name) is None


class TestModels:
    def test_exact_names_only(self, catalog: PricingCatalog) -> None:
        assert "claude-sonnet-4-5" in catalog.models
        assert "anthropic/claude-sonnet-4-5" not in catalog.models
        assert "sample_spec" not in catalog.models

    def test_entries_are_validated_on_first_use(self) -> None:
        catalog = PricingCatalog({"broken": {"input_cost_per_token": "free"}, "ok": {}})
        assert catalog.models["ok"].input_cost_per_token is None
        with pytest.raises(ValidationError, match="input_cost_per_token"):
            catalog.models["broken"]


class TestFiles:
    def test_saved_prices_round_trip(self, tmp_path: Path) -> None:
        updated_at = datetime(2026, 12, 30, tzinfo=UTC)
        path = tmp_path / "nested" / "prices.json.gz"
        PricingCatalog(
            {"own": {"input_cost_per_token": 0.5}}, updated_at=updated_at
        ).save(path)
        loaded = PricingCatalog.from_file(path)
        assert loaded.updated_at == updated_at
        assert loaded.models["own"].input_cost_per_token == 0.5
        assert [entry.name for entry in path.parent.iterdir()] == ["prices.json.gz"]

    @pytest.mark.parametrize("content", [b"", b"{}", b"\x1f\x8b broken"])
    def test_foreign_file(self, tmp_path: Path, content: bytes) -> None:
        path = tmp_path / "prices.json.gz"
        path.write_bytes(content)
        with pytest.raises(ValueError, match="Not a tokenary price file"):
            PricingCatalog.from_file(path)


class TestBundled:
    def test_is_loaded_once_and_dated(self) -> None:
        catalog = PricingCatalog.bundled()
        assert catalog is PricingCatalog.bundled()
        assert catalog.updated_at is not None

    def test_every_entry_is_valid(self) -> None:
        models = PricingCatalog.bundled().models
        priced = [name for name in models if models[name].rates(0) is not None]
        assert len(priced) > 1000

    def test_every_alias_resolves(self) -> None:
        catalog = PricingCatalog.bundled()
        aliases = [name for name, model in catalog.models.items() if model.alias_of]
        assert [name for name in aliases if catalog.find(name) is None] == []

    def test_import_and_offline_use_do_not_load_the_http_client(self) -> None:
        code = (
            "import sys, tokenary\n"
            "tokenary.PricingCatalog.bundled().find('gpt-4o')\n"
            "assert 'httpx2' not in sys.modules\n"
        )
        subprocess.run([sys.executable, "-c", code], check=True)
