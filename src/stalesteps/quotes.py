import re
import unicodedata

# The target stays on one line: a long line may be cut before the closing bracket.
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)\n]*\)")
_MIN_LENGTH = 12


def normalise(text: str) -> str:
    """Drop what a reader does not see: link targets, emphasis marks, emoji, line breaks."""
    text = _LINK.sub(r"\1", text)
    text = re.sub(r"[*`]", "", text)
    # In a JSON file, models often leave out the quotes around a key and read "\\n" as a line break.
    text = text.replace("\\n", " ")
    text = re.sub(r'"(\w+)":', r"\1:", text)
    text = text.translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'}))
    text = "".join(c for c in text if unicodedata.category(c) != "So")  # emoji
    return re.sub(r"\s+", " ", text).strip()


def contains_quote(text: str, quote: str) -> bool:
    """True only for a verbatim quote. Very short quotes prove nothing, so they fail."""
    wanted = normalise(quote)
    return len(wanted) >= _MIN_LENGTH and wanted in normalise(text)
