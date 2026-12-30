"""Token rates and metadata of one model, in LiteLLM's field names."""

import math
import re
from dataclasses import dataclass
from functools import cached_property
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

_TokenLimit = Annotated[int, Field(ge=0)]
_Rate = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]

_CONTEXT_TIER = re.compile(r"input_cost_per_token(_above_(\d+)([km]?)_tokens)")
_UNITS = {"": 1, "k": 1_000, "m": 1_000_000}


@dataclass(frozen=True, slots=True)
class TokenRates:
    """USD per token."""

    input: float
    output: float
    cache_read: float
    cache_write: float
    cache_write_long: float


def _first(*rates: float | None) -> float | None:
    return next((rate for rate in rates if rate is not None), None)


class ModelPricing(BaseModel):
    """Rates and optional upstream model metadata; limits are informational."""

    model_config = ConfigDict(extra="allow", frozen=True)

    alias_of: str | None = None
    litellm_provider: str | None = None
    mode: str | None = None

    max_input_tokens: _TokenLimit | None = None
    max_output_tokens: _TokenLimit | None = None
    # LiteLLM's legacy field has model-dependent meaning; never infer other limits.
    max_tokens: _TokenLimit | None = None
    prompt_cache_min_tokens: _TokenLimit | None = None

    supported_modalities: tuple[str, ...] | None = None
    supported_output_modalities: tuple[str, ...] | None = None
    supported_endpoints: tuple[str, ...] | None = None
    supported_regions: tuple[str, ...] | None = None
    deprecation_date: str | None = None

    supports_function_calling: StrictBool | None = None
    supports_parallel_function_calling: StrictBool | None = None
    supports_tool_choice: StrictBool | None = None
    supports_response_schema: StrictBool | None = None
    supports_native_structured_output: StrictBool | None = None
    supports_system_messages: StrictBool | None = None
    supports_assistant_prefill: StrictBool | None = None
    supports_native_streaming: StrictBool | None = None
    supports_prompt_caching: StrictBool | None = None
    supports_vision: StrictBool | None = None
    supports_audio_input: StrictBool | None = None
    supports_audio_output: StrictBool | None = None
    supports_video_input: StrictBool | None = None
    supports_pdf_input: StrictBool | None = None
    supports_web_search: StrictBool | None = None
    supports_url_context: StrictBool | None = None
    supports_computer_use: StrictBool | None = None
    supports_reasoning: StrictBool | None = None
    supports_adaptive_thinking: StrictBool | None = None
    thinking_always_on: StrictBool | None = None
    reasoning_effort_levels: tuple[str, ...] | None = None
    default_reasoning_effort: str | None = None
    reasoning_modes: tuple[str, ...] | None = None
    reasoning_contexts: tuple[str, ...] | None = None

    input_cost_per_token: _Rate | None = None
    output_cost_per_token: _Rate | None = None
    cache_read_input_token_cost: _Rate | None = None
    cache_creation_input_token_cost: _Rate | None = None
    cache_creation_input_token_cost_above_1hr: _Rate | None = None
    cache_creation_input_token_cost_above_12hr: _Rate | None = None

    @field_validator(
        "max_input_tokens",
        "max_output_tokens",
        "max_tokens",
        "prompt_cache_min_tokens",
        mode="before",
    )
    @classmethod
    def validate_token_limit(cls, value: object) -> object:
        # Upstream sometimes represents integer counts as integral floats.
        # Pydantic rejects fractions/nonfinite values; exclude bools and strings too.
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float))
        ):
            raise ValueError("Token limits must be nonnegative integer counts or null")
        return value

    def rates(self, input_tokens: int) -> TokenRates | None:
        """Rates for a whole request with this prompt size, or None if unpriced."""
        for threshold, rates in self._context_tiers:
            if input_tokens > threshold:
                return rates
        return self._base_rates

    @cached_property
    def _base_rates(self) -> TokenRates | None:
        input_rate = self.input_cost_per_token
        output_rate = self.output_cost_per_token
        if input_rate is None or output_rate is None:
            return None
        # Unpublished cache prices fall back to the closest published one.
        cache_write = _first(self.cache_creation_input_token_cost, input_rate)
        return TokenRates(
            input=input_rate,
            output=output_rate,
            cache_read=_first(self.cache_read_input_token_cost, input_rate),
            cache_write=cache_write,
            cache_write_long=_first(
                self.cache_creation_input_token_cost_above_1hr,
                self.cache_creation_input_token_cost_above_12hr,
                cache_write,
            ),
        )

    @cached_property
    def _context_tiers(self) -> list[tuple[int, TokenRates]]:
        """Long-context rates, highest threshold first."""
        base = self._base_rates
        if base is None:
            return []
        tiers = []
        for field in self.model_extra:
            match = _CONTEXT_TIER.fullmatch(field)
            if match is None or self._extra_rate(field) is None:
                continue
            suffix, amount, unit = match.groups()
            tiers.append((int(amount) * _UNITS[unit], self._tier_rates(base, suffix)))
        return sorted(tiers, key=lambda tier: tier[0], reverse=True)

    def _tier_rates(self, base: TokenRates, suffix: str) -> TokenRates:
        input_rate = self._extra_rate(f"input_cost_per_token{suffix}")
        # Tiers often omit cache prices; keep their ratio to the input price.
        scale = input_rate / base.input if base.input else 1.0
        cache_write = "cache_creation_input_token_cost"
        return TokenRates(
            input=input_rate,
            output=_first(
                self._extra_rate(f"output_cost_per_token{suffix}"), base.output
            ),
            cache_read=_first(
                self._extra_rate(f"cache_read_input_token_cost{suffix}"),
                base.cache_read * scale,
            ),
            cache_write=_first(
                self._extra_rate(f"{cache_write}{suffix}"), base.cache_write * scale
            ),
            cache_write_long=_first(
                self._extra_rate(f"{cache_write}_above_1hr{suffix}"),
                self._extra_rate(f"{cache_write}_above_12hr{suffix}"),
                base.cache_write_long * scale,
            ),
        )

    def _extra_rate(self, field: str) -> float | None:
        value = self.model_extra.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value) if math.isfinite(value) and value >= 0 else None
