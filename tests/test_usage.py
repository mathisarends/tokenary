from types import SimpleNamespace

import pytest
from pydantic import BaseModel, ValidationError

from tokenary import TokenUsage


class InputDetails(BaseModel):
    cached_tokens: int
    cache_write_tokens: int


class OutputDetails(BaseModel):
    reasoning_tokens: int


class ResponsesUsage(BaseModel):
    input_tokens: int
    input_tokens_details: InputDetails
    output_tokens: int
    output_tokens_details: OutputDetails


class TestOpenAIUsage:
    def test_responses_object_splits_inclusive_input(self) -> None:
        usage = ResponsesUsage(
            input_tokens=1000,
            input_tokens_details=InputDetails(cached_tokens=600, cache_write_tokens=50),
            output_tokens=200,
            output_tokens_details=OutputDetails(reasoning_tokens=150),
        )
        assert TokenUsage.from_provider(usage) == TokenUsage(
            uncached_input_tokens=350,
            cache_read_tokens=600,
            cache_write_tokens=50,
            output_tokens=200,
            reasoning_tokens=150,
        )

    def test_chat_completions_dict(self) -> None:
        usage = {
            "prompt_tokens": 1000,
            "completion_tokens": 200,
            "total_tokens": 1200,
            "prompt_tokens_details": {"cached_tokens": 900, "audio_tokens": None},
            "completion_tokens_details": {"reasoning_tokens": 150},
        }
        assert TokenUsage.from_provider(usage) == TokenUsage(
            uncached_input_tokens=100,
            cache_read_tokens=900,
            output_tokens=200,
            reasoning_tokens=150,
        )

    def test_twelve_hour_cache_writes_are_long_lived(self) -> None:
        usage = {
            "input_tokens": 1000,
            "input_tokens_details": {
                "cached_tokens": 0,
                "cache_write_tokens": 800,
                "cache_write_tokens_details": {
                    "ttl_30m_tokens": 500,
                    "ttl_12h_tokens": 300,
                },
            },
            "output_tokens": 0,
        }
        result = TokenUsage.from_provider(usage)
        assert result.cache_write_tokens == 800
        assert result.cache_write_long_tokens == 300

    def test_missing_details_and_embedding_output(self) -> None:
        usage = {"prompt_tokens": 7, "total_tokens": 7, "prompt_tokens_details": None}
        assert TokenUsage.from_provider(usage) == TokenUsage(uncached_input_tokens=7)

    def test_cache_reported_outside_the_total_never_goes_negative(self) -> None:
        usage = {
            "prompt_tokens": 10,
            "completion_tokens": 0,
            "prompt_tokens_details": {"cached_tokens": 90},
        }
        assert TokenUsage.from_provider(usage) == TokenUsage(cache_read_tokens=90)


class TestAnthropicUsage:
    def test_cache_counters_are_separate_from_input(self) -> None:
        usage = SimpleNamespace(
            input_tokens=50,
            output_tokens=300,
            cache_read_input_tokens=1000,
            cache_creation_input_tokens=100,
            cache_creation=SimpleNamespace(
                ephemeral_5m_input_tokens=80, ephemeral_1h_input_tokens=20
            ),
            output_tokens_details=SimpleNamespace(thinking_tokens=250),
            service_tier="priority",
            server_tool_use=SimpleNamespace(web_search_requests=2),
        )
        result = TokenUsage.from_provider(usage)
        assert result == TokenUsage(
            uncached_input_tokens=50,
            cache_read_tokens=1000,
            cache_write_tokens=100,
            cache_write_long_tokens=20,
            output_tokens=300,
            reasoning_tokens=250,
        )
        assert result.input_tokens == 1150

    def test_null_cache_counters(self) -> None:
        usage = {
            "input_tokens": 5,
            "output_tokens": 6,
            "cache_read_input_tokens": None,
            "cache_creation_input_tokens": None,
            "cache_creation": None,
        }
        assert TokenUsage.from_provider(usage) == TokenUsage(
            uncached_input_tokens=5, output_tokens=6
        )


class TestInvalidUsage:
    @pytest.mark.parametrize("usage", [None, {}, 42, {"totalTokenCount": 3}])
    def test_unknown_shape(self, usage: object) -> None:
        with pytest.raises(ValueError, match="Unrecognized usage"):
            TokenUsage.from_provider(usage)

    @pytest.mark.parametrize("count", [-1, 1.5, "10", True])
    def test_invalid_count(self, count: object) -> None:
        with pytest.raises(ValueError, match="output_tokens must be a nonnegative"):
            TokenUsage.from_provider({"input_tokens": 1, "output_tokens": count})

    def test_long_writes_exceeding_all_writes(self) -> None:
        with pytest.raises(ValidationError, match="must not exceed cache writes"):
            TokenUsage(cache_write_tokens=1, cache_write_long_tokens=2)

    def test_reasoning_exceeding_output(self) -> None:
        with pytest.raises(ValidationError, match="must not exceed output_tokens"):
            TokenUsage(output_tokens=1, reasoning_tokens=2)


def test_stored_usage_round_trips() -> None:
    usage = TokenUsage(uncached_input_tokens=1, cache_read_tokens=2, output_tokens=3)
    assert TokenUsage.model_validate_json(usage.model_dump_json()) == usage
