"""Look up a model's limits and capabilities offline."""

from tokenary import PricingCatalog

model = PricingCatalog.bundled().find("gpt-4o")

print(f"Input limit: {model.max_input_tokens}")
print(f"Output limit: {model.max_output_tokens}")
print(f"Tool calling: {model.supports_function_calling}")
print(f"Vision: {model.supports_vision}")
print(f"Prompt caching: {model.supports_prompt_caching}")
print(f"Cache minimum (None means unknown): {model.prompt_cache_min_tokens}")
