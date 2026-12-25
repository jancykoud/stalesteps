from stalesteps.quotes import contains_quote


def test_quotes_ignore_formatting_but_not_words():
    text = "Read **the [upgrade guide](https://example.org)** before\nyou run `npm start`."
    assert contains_quote(text, "the upgrade guide before you run npm start")
    assert not contains_quote(text, "the upgrade guide after you run npm start")


def test_short_quotes_prove_nothing():
    assert not contains_quote("Streaming is supported", "supported")


def test_emoji_do_not_break_a_quote():
    assert contains_quote("deprecated: 🙌  Thanks for using Babel", "deprecated: Thanks for using")


def test_quotes_around_a_json_key_do_not_matter():
    assert contains_quote('"deprecated": "Use another one"', 'deprecated: "Use another one"')


def test_an_escaped_line_break_is_a_space():
    assert contains_quote(
        r"no longer maintained:\n  npm i nyc", "no longer maintained:\n npm i nyc"
    )


def test_a_link_cut_in_the_middle_hides_nothing():
    text = "Use [another one](https://exam\nThe old method was removed (at last)."
    assert contains_quote(text, "The old method was removed")
