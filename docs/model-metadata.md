# Model limits and capabilities

LiteLLM's price list also describes the models:

```python
from tokenary import get_model

model = get_model("gpt-4o")
print(model.max_input_tokens)
print(model.supports_function_calling)
print(model.supports_prompt_caching)
```

`get_model()` accepts the same spellings as `estimate()` and returns `None` for
unknown models. It also uses the shipped data unless you pass `prices=`, for example
from `fetch_prices()`. To list every model, iterate over `prices.models`, a mapping
from exact names to entries. `model.rates(input_tokens)` returns the USD rates per
token for a prompt of that size, or `None` without a price.

## Available metadata

| Fields | Meaning |
| --- | --- |
| `max_input_tokens`, `max_output_tokens` | Upstream input and output limits |
| `max_tokens` | Legacy LiteLLM limit, retained with its original meaning |
| `supports_function_calling`, `supports_parallel_function_calling`, `supports_tool_choice` | Tool calling capabilities |
| `supports_response_schema`, `supports_native_structured_output` | Structured output capabilities |
| `supports_system_messages`, `supports_assistant_prefill`, `supports_native_streaming` | Message and streaming capabilities |
| `supported_modalities`, `supported_output_modalities` | Supported input and output modalities |
| `supports_vision`, `supports_audio_input`, `supports_audio_output`, `supports_video_input`, `supports_pdf_input` | Media input/output capabilities |
| `supports_reasoning`, `supports_adaptive_thinking`, `thinking_always_on` | Reasoning and thinking capabilities |
| `reasoning_effort_levels`, `default_reasoning_effort`, `reasoning_modes`, `reasoning_contexts` | Available reasoning settings and the upstream default |
| `supports_prompt_caching`, `prompt_cache_min_tokens` | Prompt caching support and minimum token count |
| `supports_web_search`, `supports_url_context`, `supports_computer_use` | Additional model capabilities |
| `supported_endpoints`, `supported_regions` | API routes and regions listed upstream |
| `deprecation_date` | Upstream deprecation date, retained as a string |
| `litellm_provider`, `mode` | Provider identifier and model type, such as chat or embedding |

Missing or explicit `null` values are `None`. This means **unknown**, including
when an older catalog lacks metadata. An explicit `False`, zero or empty
collection remains distinct from `None`. Do not infer an unsupported capability
from missing metadata, or infer a modality list from another capability flag.

Known capability flags accept booleans, and known token counts accept
nonnegative integers (including integral upstream floats such as `1024.0`).
Strings, booleans used as counts, fractions and nonfinite counts fail validation.
Collection fields above are exposed as tuples; `model.model_dump(mode="json")`
serializes them as JSON arrays. Reasoning settings and date strings are retained
without restricting them to a fixed list of provider-specific values.

Additional upstream `supports_*` and `supported_*` fields are retained as data
even when Tokenary has no typed field for them. Inspect them with
`model.model_extra` or include them in `model.model_dump()`. They are not
interpreted or validated as known capabilities.

## Limits are informational

Metadata comes from LiteLLM, not from probing a provider, and coverage varies.
Input and output limits are copied independently. Do not add them to derive a
context window or infer either from the legacy `max_tokens`, which can refer to
input or output. `estimate()` prices the usage it is given even if it exceeds a
limit.
