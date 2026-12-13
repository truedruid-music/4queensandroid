"""Keyword tooltip dictionary and helpers for pulled-up card UI."""

import re

KEYWORD_TOOLTIPS = {
    "Peak": "Look at the top X cards of your Deck, you may choose to put them on the bottom of your Deck.",
    "Tuck": "Place a card on the bottom of your Deck.",
    "Gather": "Look at the top X cards of your Deck. You may put an Item from among them into your hand. Put the rest on your bottom in the same order they came.",
    "Dream": "Dream creates a copy of X random cards from either your Deck or your opponent’s and puts it in your Used Pile.",
    "Recall": "Return an Event card with cost X or less from your Used Pile to the Field.",
    "Silence": "Negates or disables another card's effects for a duration.",
    "Freeze": "Choose a random card in a player's Hand; it becomes Frozen with a Freeze value of X and cannot be played. A Frozen non-Item card loses 1 Freeze value whenever its owner plays a non-Item card; a Frozen Item loses 1 at the start of each of its owner's turns. A Frozen card that leaves its owner's Hand thaws immediately (flip or tuck both count). At 0 it thaws.",
    "Illuminate": "Look at the top X cards of your Deck. You may reorder them.",
    "Twirl": "Look at the bottom X cards of your Deck. You may reorder them.",
    "Shuffle": "Randomize your deck order.",
    "Discard": "Send cards from your hand to the Used Pile.",
    "Flip": "Place a card on Top of your Deck.",
    "Weave": "Randomly select a card from your Deck and put it in your Hand.",
    "Pluck": "Randomly pick X of Y cards from your Deck and put them in your Hand.",
    
}

_PATTERN_BY_KEYWORD = {
    keyword: re.compile(r"\b" + re.escape(keyword) + r"\b", re.IGNORECASE)
    for keyword in KEYWORD_TOOLTIPS
}


def extract_present_keywords(text):
    """Return keywords present in text ordered by first appearance."""
    if not text:
        return []

    found = []
    for keyword, pattern in _PATTERN_BY_KEYWORD.items():
        match = pattern.search(text)
        if match:
            found.append((match.start(), keyword))

    found.sort(key=lambda item: item[0])
    return [keyword for _, keyword in found]


def build_tooltip_text(card_text):
    """Build a multiline tooltip body for the pulled-up card.

    Returns an empty string when no configured keywords are present.
    """
    keywords = extract_present_keywords(card_text)
    if not keywords:
        return ""

    lines = []
    for keyword in keywords:
        lines.append(f"[b]{keyword}[/b]: {KEYWORD_TOOLTIPS[keyword]}")

    return "\n\n".join(lines)
