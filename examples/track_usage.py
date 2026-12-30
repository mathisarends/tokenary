"""Store token counts per request, then price them when showing a summary."""

from tokenary import Usage, estimate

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
    {"model": model, "usage": Usage.from_provider(usage).model_dump()}
    for model, usage in responses
]

total = 0.0
for row in stored:
    cost = estimate(row["model"], Usage(**row["usage"]))
    if cost is None:
        print(f"{row['model']:<20} no price")
        continue
    total += cost.total_cost
    print(f"{row['model']:<20} ${cost.total_cost:.4f}")
print(f"{'API estimate':<20} ${total:.4f}")
