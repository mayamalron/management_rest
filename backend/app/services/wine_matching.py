"""Find the restaurant's wine for an invoice line. Cheap and certain methods come first:

1. the same supplier's earlier line with the same text, as a person confirmed it;
2. similar text;
3. the AI, for what is left (it can match Latin letters to Hebrew).
"""

import logging
import re
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from rapidfuzz import fuzz

from app.ai.client import InvoiceAI
from app.ai.errors import AIError
from app.models import Wine

log = logging.getLogger(__name__)

SURE = 0.93  # similar enough not to ask the AI
MAYBE = 0.75  # used if the AI can't answer
CLEAR_LEAD = 0.05  # and better than the next wine by this much
OTHER_VINTAGE = 0.6  # at most, when both vintages are known and differ
AI_CONFIDENCE = {"high": 0.9, "medium": 0.7, "low": 0.4}


@dataclass(frozen=True)
class LineToMatch:
    raw_text: str
    producer: str | None
    name: str | None
    vintage: int | None
    color: str | None
    bottle_size_ml: int | None


@dataclass(frozen=True)
class Match:
    wine_id: uuid.UUID
    confidence: Decimal


def normalize(text: str | None) -> str:
    """Lower case, no accents, vowel marks or punctuation, single spaces."""
    decomposed = unicodedata.normalize("NFKD", text or "").casefold()
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    plain = re.sub(r"['’‘`´׳״\"]", "", plain)
    return " ".join(re.sub(r"[\W_]+", " ", plain).split())


def _similarity(line: LineToMatch, wine: Wine) -> float:
    if line.bottle_size_ml and line.bottle_size_ml != wine.bottle_size_ml:
        return 0
    if line.color and line.color != wine.color:
        return 0
    if not line.name:
        return 0
    ours, theirs = (
        normalize(f"{wine.producer} {wine.name}"),
        normalize(f"{line.producer or ''} {line.name}"),
    )
    score = fuzz.token_sort_ratio(ours, theirs) / 100
    if line.vintage and wine.vintage and line.vintage != wine.vintage:
        score = min(score, OTHER_VINTAGE)
    return score


def _best(line: LineToMatch, wines: Sequence[Wine]) -> tuple[Wine, float] | None:
    ranked = sorted(((_similarity(line, w), i) for i, w in enumerate(wines)), reverse=True)
    if not ranked:
        return None
    (score, i), runner_up = ranked[0], ranked[1][0] if len(ranked) > 1 else 0
    if score < MAYBE or score - runner_up < CLEAR_LEAD:
        return None
    return wines[i], score


def _describe(w: Wine | LineToMatch) -> str:
    size = f"{w.bottle_size_ml} ml" if w.bottle_size_ml else None
    parts = [w.producer, w.name, w.vintage, w.color, size]
    if isinstance(w, LineToMatch):
        parts.append(f"as printed: {w.raw_text}")
    # One line each: a line break in a name must not look like another entry.
    return " | ".join(" ".join(str(p).split()) for p in parts if p)


def _match(wine: Wine, confidence: float) -> Match:
    return Match(wine.id, Decimal(str(round(confidence, 3))))


def match_lines(
    lines: Sequence[LineToMatch],
    wines: Sequence[Wine],
    confirmed_before: dict[str, uuid.UUID],
    ai: InvoiceAI,
) -> tuple[list[Match | None], dict[str, Any] | None]:
    """A match or None per line, and the raw AI reply if it was asked.

    ``confirmed_before``: normalized line text -> the wine chosen for it last time.
    """
    result: list[Match | None] = [None] * len(lines)
    by_id = {w.id: w for w in wines}
    open_lines = {}
    for i, line in enumerate(lines):
        known = by_id.get(confirmed_before.get(normalize(line.raw_text)))
        other_vintage = known and known.vintage and line.vintage not in (None, known.vintage)
        if known and not other_vintage:
            result[i] = _match(known, 1)
            continue
        best = _best(line, wines)
        if best:
            result[i] = _match(*best)
        if not best or best[1] < SURE:
            open_lines[i] = line
    if not open_lines or not wines:
        return result, None

    try:
        reply = ai.match_wines(
            {i: _describe(line) for i, line in open_lines.items()},
            {i: _describe(w) for i, w in enumerate(wines)},
        )
    except AIError as e:  # the reading is still useful: a person picks the wines
        log.warning("wine matching failed: %s", e.code)
        return result, {"error": e.code}
    for m in reply.output.matches:
        if m.line not in open_lines:
            continue
        if m.wine is None:
            result[m.line] = None
        elif 0 <= m.wine < len(wines):
            wine, vintage = wines[m.wine], open_lines[m.line].vintage
            confidence = AI_CONFIDENCE[m.confidence]
            if vintage and wine.vintage and vintage != wine.vintage:
                confidence = min(confidence, OTHER_VINTAGE)
            result[m.line] = _match(wine, confidence)
    return result, reply.raw
