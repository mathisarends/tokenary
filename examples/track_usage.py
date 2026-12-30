"""Store token counts per request, then price them when showing a summary."""

from tokenary import TokenUsage, estimate

# What an SDK returns as response.usage, here as plain dicts.
responses = [
    (
        "claude-sonnet-4-5",
        {
            "input_tokens": 1200,
            "output_tokens": 800,
            "cache_read_input_tokens": 45_000,
            "cache_creation_input_tokens": 3000,
        },
    ),
    (
        "gpt-4o",
        {
            "prompt_tokens": 5000,
            "completion_tokens": 700,
            "prompt_tokens_details": {"cached_tokens": 4096},
        },
    ),
    ("my-local-model", {"prompt_tokens": 900, "completion_tokens": 100}),
]

stored = [
    {"model": model, "usage": TokenUsage.from_provider(usage).model_dump()}
    for model, usage in responses
]

total = 0.0
for row in stored:
    cost = estimate(row["model"], TokenUsage(**row["usage"]))
    total += cost.total_cost
    amount = f"${cost.total_cost:.4f}" if cost.source == "list_price" else "no price"
    print(f"{row['model']:<20} {amount}")
print(f"{'API estimate':<20} ${total:.4f}")
