"""Provider-independent token counters."""

from collections.abc import Mapping
from typing import Self

from pydantic import BaseModel, ConfigDict, NonNegativeInt, model_validator


def _get(source: object, name: str) -> object:
    if isinstance(source, Mapping):
        return source.get(name)
    return getattr(source, name, None)


def _count(source: object, name: str) -> int:
    value = _get(source, name)
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


class TokenUsage(BaseModel):
    """Token counts of one model request, ready to store and to price later.

    The prompt is split into three disjoint counters. Long-lived cache writes and
    reasoning are subsets of cache_write_tokens and output_tokens.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    uncached_input_tokens: NonNegativeInt = 0
    cache_read_tokens: NonNegativeInt = 0
    cache_write_tokens: NonNegativeInt = 0
    # Anthropic's 1-hour and OpenAI's 12-hour cache lifetime.
    cache_write_long_tokens: NonNegativeInt = 0
    output_tokens: NonNegativeInt = 0
    reasoning_tokens: NonNegativeInt = 0

    @model_validator(mode="after")
    def _check_subsets(self) -> Self:
        if self.cache_write_long_tokens > self.cache_write_tokens:
            raise ValueError("cache_write_long_tokens must not exceed cache writes")
        if self.reasoning_tokens > self.output_tokens:
            raise ValueError("reasoning_tokens must not exceed output_tokens")
        return self

    @property
    def input_tokens(self) -> int:
        """The whole prompt, including cache reads and writes."""
        return (
            self.uncached_input_tokens
            + self.cache_read_tokens
            + self.cache_write_tokens
        )

    @classmethod
    def from_provider(cls, usage: object) -> Self:
        """Read an OpenAI or Anthropic usage object, given as SDK object or dict."""
        if _get(usage, "prompt_tokens") is not None:
            return cls._from_openai(usage, "prompt_tokens", "completion_tokens")
        if _get(usage, "input_tokens") is None:
            raise ValueError(
                "Unrecognized usage; expected an OpenAI or Anthropic usage object. "
                "Create a TokenUsage for other providers."
            )
        if _get(usage, "input_tokens_details") is not None:
            return cls._from_openai(usage, "input_tokens", "output_tokens")
        return cls._from_anthropic(usage)

    @classmethod
    def _from_openai(cls, usage: object, input_name: str, output_name: str) -> Self:
        # OpenAI's input total already contains cache reads and writes.
        input_details = _get(usage, f"{input_name}_details")
        output_details = _get(usage, f"{output_name}_details")
        cache_read = _count(input_details, "cached_tokens")
        cache_write = _count(input_details, "cache_write_tokens")
        ttl_details = _get(input_details, "cache_write_tokens_details")
        output = _count(usage, output_name)
        uncached = _count(usage, input_name) - cache_read - cache_write
        return cls(
            # Some compatible APIs report cache tokens outside the input total.
            uncached_input_tokens=max(0, uncached),
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
            cache_write_long_tokens=min(
                cache_write, _count(ttl_details, "ttl_12h_tokens")
            ),
            output_tokens=output,
            reasoning_tokens=min(output, _count(output_details, "reasoning_tokens")),
        )

    @classmethod
    def _from_anthropic(cls, usage: object) -> Self:
        cache_write = _count(usage, "cache_creation_input_tokens")
        ttl_details = _get(usage, "cache_creation")
        output = _count(usage, "output_tokens")
        output_details = _get(usage, "output_tokens_details")
        return cls(
            uncached_input_tokens=_count(usage, "input_tokens"),
            cache_read_tokens=_count(usage, "cache_read_input_tokens"),
            cache_write_tokens=cache_write,
            cache_write_long_tokens=min(
                cache_write, _count(ttl_details, "ephemeral_1h_input_tokens")
            ),
            output_tokens=output,
            reasoning_tokens=min(output, _count(output_details, "thinking_tokens")),
        )
