"""Общие эвристики намерения для RAG и промпта (без циклических импортов с main)."""

from __future__ import annotations

import re
import unicodedata

_PRICING_SUBSTRINGS = (
    "сколько стоит",
    "сколько это стоит",
    "стоимость",
    "цена",
    "тариф",
    "прайс",
    "сколько берете",
    "сколько платить",
    "почему так дорого",
    "сколько в месяц",
    "сколько в день",
    "сколько будет стоить",
    "за сколько",
    "стоит продвижен",
    "стоимость продвижен",
    "цена продвижен",
    "сколько за продвижен",
    "бюджет",
    "сколько залить",
    "сколько платить за",
    "оплата за клик",
    "цена за клик",
    "во сколько обойдется",
    "сколько обойдется",
    "какая цена",
    "расценк",
    "будет стоить",
    "во что выйдет",
)


def pricing_query_hint(*texts: str) -> bool:
    """True, если в объединённом тексте есть типичные маркеры вопроса про деньги."""
    parts: list[str] = []
    for t in texts:
        raw = unicodedata.normalize("NFKC", t or "")
        parts.append(re.sub(r"\s+", " ", raw).strip().lower())
    n = " ".join(p for p in parts if p).strip()
    if not n:
        return False
    return any(h in n for h in _PRICING_SUBSTRINGS)
