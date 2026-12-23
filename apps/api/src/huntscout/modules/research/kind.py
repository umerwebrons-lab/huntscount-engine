"""The words that name the kind of thing a product is, worked out from its title by rule.

A listing's title says much more than what the thing is: a brand, a size, a colour, a use.
A public source that is searched by product name needs the name alone. The rule here keeps
the part of the title before the first break, drops the brand and the words that only
describe, and takes the last two words that are left, which in English is where the name
of the thing sits: "OXO Good Grips Soft-Handled Garlic Press, Black" gives "garlic press".

It is a guess and is shown as one. A title that does not put the name of the thing first
gives the wrong words, and the wrong words find nothing.
"""

import re
from functools import cache

# Where a title stops naming the thing and starts describing it.
_BREAK = re.compile(r"[,|(\[:;/]|\s[-\u2013\u2014]\s|\s(?:for|with|w)\s", re.IGNORECASE)

# Words that describe a thing without naming it, by what they describe.
_GROUPS = (
    # joining words
    "a an and the of in on to by",
    # praise
    "new upgraded improved original classic premium professional pro deluxe luxury quality best",
    # size and weight
    "ultra super extra heavy duty light lightweight portable compact mini small medium large",
    "big xl xxl long short tall wide thick thin slim",
    # what it can do
    "adjustable foldable folding collapsible reusable washable waterproof rechargeable",
    "cordless wireless electric manual automatic magnetic nonstick non stick stackable",
    "antibacterial antimicrobial natural organic eco friendly safe free proof resistant",
    # colour
    "black white red blue green yellow pink purple orange grey gray brown beige clear silver",
    "gold golden rose",
    # material
    "stainless steel metal aluminum aluminium iron cast copper brass plastic silicone rubber",
    "glass ceramic wood wooden bamboo cotton linen leather nylon polyester acrylic paper",
    # how many, how much
    "pack packs set sets kit kits pcs pc piece pieces pair pairs count ct bundle lot",
    "inch inches cm mm ft oz lb lbs ml qt quart gallon liter litre",
    # where it is used
    "home kitchen household indoor outdoor",
)
_DESCRIBING = frozenset(word for group in _GROUPS for word in group.split())

# How many words name a thing. Two keeps "garlic press" whole and leaves "soft handled" out.
WORDS = 2
# A single word shorter than this names nothing that can be searched for.
_SHORTEST = 3


def _plain(text: str) -> list[str]:
    """Lower-case words of two letters or more; one with a digit is a size or a model."""
    text = text.casefold().replace("'", "").replace("\u2019", "")
    words = re.sub(r"[^a-z0-9]+", " ", text).split()
    return [word for word in words if word.isalpha() and len(word) > 1]


def _singular(word: str) -> str:
    """The plain singular, so that the words are found inside "boxes" and "box" alike."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("xes", "ches", "shes", "sses", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def words_for(title: str, brand: str = "") -> str | None:
    """The words to search a public source with for this kind of product, or None."""
    head = _BREAK.split(title.strip(), maxsplit=1)[0]
    words = _plain(head)
    named = _plain(brand)
    if named and words[: len(named)] == named:
        words = words[len(named) :]
    kept = [word for word in words if word not in _DESCRIBING]
    if not kept:
        return None
    chosen = kept[-WORDS:]
    chosen[-1] = _singular(chosen[-1])
    if len(chosen) == 1 and len(chosen[0]) < _SHORTEST:
        return None
    return " ".join(chosen)


def _either(word: str) -> str:
    """A pattern for the word in the singular or its plain plural."""
    if len(word) > 2 and word.endswith("y"):
        return rf"{re.escape(word[:-1])}(?:y|ies)"
    return rf"{re.escape(word)}(?:s|es)?"


@cache
def _whole(words: str) -> re.Pattern[str]:
    *first, last = words.split()
    body = " ".join([*(re.escape(word) for word in first), _either(last)])
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])")


def named_in(words: str, text: str) -> bool:
    """True when the text names the thing as whole words.

    A source that looks for the words anywhere finds "tong" in "Tongue drums" and "lamp" in
    "clamp". This keeps "Kitchen Tongs" and "Lunch Boxes" and leaves those out.
    """
    if not words.split():
        return False
    plain = " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())
    return _whole(words).search(plain) is not None


def names_an_article(words: str) -> bool:
    """One word is too little to choose an article by: "Tong" is not about kitchen tongs."""
    return len(words.split()) >= WORDS


def article_for(words: str, titles: list[str]) -> str | None:
    """The first title that is exactly the name of the thing, singular or plural.

    "garlic press" takes "Garlic press" and leaves "Jessica Garlick" and "Press (album)":
    an article about something else says nothing about this product.
    """
    if not names_an_article(words):
        return None
    for title in titles:
        plain = " ".join(re.sub(r"[^a-z0-9]+", " ", title.casefold()).split())
        if _whole(words).fullmatch(plain):
            return title
    return None


METHOD = (
    'The part of the product\'s name before its first comma, dash, bracket, "for" or '
    '"with"; without the brand, sizes, colours, materials and other describing words; the '
    "last two words that remain, the last in the singular."
)
