from jev_reviewer.pricing import price_for


def test_known_model_price():
    assert price_for("qwen/qwen-2.5-coder-32b-instruct") == (0.00000066, 0.000001)


def test_unknown_model_price_is_none():
    assert price_for("openai/gpt-4o") is None
