from audit_index.tokenize import estimate_tokens


def test_empty_returns_one():
    assert estimate_tokens("") == 1


def test_four_chars_is_one():
    assert estimate_tokens("abcd") == 1


def test_five_chars_is_two():
    assert estimate_tokens("abcde") == 2
