from stalesteps.quotes import contains_quote


def test_quotes_ignore_formatting_but_not_words():
    text = "Read **the [upgrade guide](https://example.org)** before\nyou run `npm start`."
    assert contains_quote(text, "the upgrade guide before you run npm start")
    assert not contains_quote(text, "the upgrade guide after you run npm start")


def test_short_quotes_prove_nothing():
    assert not contains_quote("Streaming is supported", "supported")


def test_emoji_do_not_break_a_quote():
    assert contains_quote("deprecated: 🙌  Thanks for using Babel", "deprecated: Thanks for using")
