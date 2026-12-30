"""Model prices by name, validated only for the models actually used."""

import gzip
import json
import os
import zlib
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from functools import cache, cached_property
from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Self

from .pricing import ModelPricing

# LiteLLM lists these vendors' own APIs only as "<vendor>/<model>".
_FIRST_PARTY_PREFIXES = (
    "gemini",
    "mistral",
    "xai",
    "deepseek",
    "moonshot",
    "zai",
    "minimax",
    "meta",
)


class _LazyPricings(Mapping[str, ModelPricing]):
    def __init__(self, raw: Mapping[str, Mapping[str, object]]) -> None:
        self._raw = raw
        self._validated: dict[str, ModelPricing] = {}

    def __getitem__(self, model: str) -> ModelPricing:
        if model not in self._validated:
            self._validated[model] = ModelPricing.model_validate(self._raw[model])
        return self._validated[model]

    def __iter__(self) -> Iterator[str]:
        return iter(self._raw)

    def __len__(self) -> int:
        return len(self._raw)


class Prices:
    """A price list in LiteLLM's format: model name to a dict of price fields.

    `models` looks up exact names; `find` also accepts the spellings that
    providers and tools report.
    """

    def __init__(
        self,
        prices: Mapping[str, object],
        *,
        updated_at: datetime | None = None,
    ) -> None:
        self._raw = {
            name: entry
            for name, entry in prices.items()
            if name != "sample_spec" and isinstance(entry, Mapping)
        }
        self.models: Mapping[str, ModelPricing] = _LazyPricings(self._raw)
        self.updated_at = updated_at

    @classmethod
    def from_file(cls, path: str | Path) -> Self:
        """Load prices written by save()."""
        return cls._decode(Path(path).read_bytes())

    def save(self, path: str | Path) -> None:
        """Write a compact price file, replacing an existing one atomically."""
        payload = {
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "models": self._raw,
        }
        content = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            temporary = Path(stream.name)
        try:
            temporary.write_bytes(gzip.compress(content, mtime=0))
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    @classmethod
    def _decode(cls, content: bytes) -> Self:
        try:
            payload = json.loads(gzip.decompress(content))
            updated_at = payload["updated_at"]
            return cls(
                payload["models"],
                updated_at=datetime.fromisoformat(updated_at).astimezone(UTC)
                if updated_at
                else None,
            )
        except (
            OSError,
            EOFError,
            zlib.error,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as error:
            raise ValueError("Not a tokenary price file") from error

    def find(self, model: str) -> ModelPricing | None:
        """Look up a model by any spelling that identifies it unambiguously."""
        name = model if model in self._raw else self._resolve(model)
        followed = set()
        while name is not None and name not in followed:
            pricing = self.models.get(name)
            if pricing is None or pricing.alias_of is None:
                return pricing
            followed.add(name)
            name = pricing.alias_of
        return None

    def _resolve(self, model: str) -> str | None:
        # Claude Code marks context variants as in "claude-sonnet-4-5[1m]".
        key = model.strip().lower().partition("[")[0]
        if key in self._names:
            return self._names[key]
        prefix, slash, bare = key.partition("/")
        if slash:
            # Drop a provider prefix only if the bare name is that provider's own;
            # resellers and clouds can charge different prices.
            name = self._names.get(bare)
            if name and self._raw[name].get("litellm_provider") == prefix:
                return name
            return None
        candidates = (f"{vendor}/{key}" for vendor in _FIRST_PARTY_PREFIXES)
        return next((self._names[c] for c in candidates if c in self._names), None)

    @cached_property
    def _names(self) -> dict[str, str]:
        return {name.lower(): name for name in self._raw}


@cache
def _shipped_prices() -> Prices:
    resource = files("tokenary").joinpath("data/prices.json.gz")
    return Prices._decode(resource.read_bytes())


def get_model(model: str, *, prices: Prices | None = None) -> ModelPricing | None:
    """Rates, limits and capabilities of a model, or None if it is unknown.

    Uses the prices shipped with this version unless others are given.
    """
    return (_shipped_prices() if prices is None else prices).find(model)
