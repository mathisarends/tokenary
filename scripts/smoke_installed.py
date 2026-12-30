"""Verify an installed wheel in isolation, without provider SDKs."""

import importlib.util

import tokenary


def main() -> None:
    assert "site-packages" in tokenary.__file__, tokenary.__file__
    assert importlib.util.find_spec("openai") is None
    assert importlib.util.find_spec("anthropic") is None

    usage = {"input_tokens": 1000, "output_tokens": 500}
    cost = tokenary.estimate("gpt-4o", usage)
    assert cost.source == "list_price"
    assert cost.total_cost > 0
    assert tokenary.estimate("unknown", usage).source == "unpriced"
    print(f"Installed wheel verified; gpt-4o: ${cost.total_cost}")


if __name__ == "__main__":
    main()
