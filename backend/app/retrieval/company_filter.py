"""Company alias identification and comparative query analysis."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.schemas import CompanyId

ALL_COMPANY_IDS: tuple[CompanyId, ...] = ("techm", "hcltech", "wipro")

# Order longest aliases before shorter ones within each company pattern.
_COMPANY_PATTERNS: dict[CompanyId, re.Pattern[str]] = {
    "techm": re.compile(
        r"(?<![a-z0-9])(?:tech\s+mahindra\s+limited|tech\s+mahindra|techm)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "hcltech": re.compile(
        r"(?<![a-z0-9])(?:hcl\s+technologies|hcl\s+tech|hcltech|hcl)(?![a-z0-9])",
        re.IGNORECASE,
    ),
    "wipro": re.compile(
        r"(?<![a-z0-9])(?:wipro\s+limited|wipro)(?![a-z0-9])",
        re.IGNORECASE,
    ),
}

_ALL_COMPANIES_COMPARATIVE_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:"
    r"(?:all|across(?:\s+all)?|compare(?:\s+all)?|among|between|for(?:\s+all)?)\s+"
    r"(?:the\s+)?(?:(?:three|3)\s+)?companies"
    r"|the\s+(?:three|3)\s+companies"
    r"|each\s+(?:of\s+the\s+(?:(?:three|3)\s+)?)?compan(?:y|ies)"
    r"|three\s+companies"
    r"|(?:across|in|from)\s+(?:all\s+)?(?:the\s+)?(?:(?:three|3)\s+)?annual\s+reports"
    r"|(?:across|in)\s+the\s+reports"
    r"|which\s+(?:of\s+the\s+(?:(?:three|3)\s+)?)?compan(?:y|ies)"
    r")(?![a-z0-9])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CompanyQueryAnalysis:
    """Structured result of identifying target companies in a user question."""

    explicit_companies: list[CompanyId]
    target_companies: Optional[list[CompanyId]]
    is_comparative: bool


def identify_companies(query: str) -> list[CompanyId]:
    """Identify explicitly mentioned companies from a query, ordered by first mention.

    Recognizes aliases for Tech Mahindra (``techm``), HCLTech (``hcltech``), and
    Wipro (``wipro``) using case-insensitive word-boundary matching.
    """
    if not query or not query.strip():
        return []

    matches: list[tuple[int, CompanyId]] = []
    for company_id in ALL_COMPANY_IDS:
        pattern = _COMPANY_PATTERNS[company_id]
        match = pattern.search(query)
        if match is not None:
            matches.append((match.start(), company_id))

    matches.sort(key=lambda item: item[0])
    return [company_id for _, company_id in matches]


def detect_companies(query: str) -> list[CompanyId]:
    """Alias for ``identify_companies``."""
    return identify_companies(query)


_POSSESSIVE_SUFFIX_RE = re.compile(r"^\s*['’]s\b")
_MULTI_SPACE_RE = re.compile(r"\s+")
_EDGE_PUNCT_RE = re.compile(r"^[\s,.;:-]+|[\s,.;:-]+$")


def strip_company_mentions(query: str) -> str:
    """Remove explicit company alias mentions (and possessive suffixes) from a query.

    Used when retrieval is already filtered by ``company_id`` so repeated company
    names in annual reports do not drown out the topic terms (e.g. ``risks``,
    ``revenue``). Falls back to the original query if nothing meaningful remains.
    """
    if not query or not query.strip():
        return query

    cleaned = query
    for company_id in ALL_COMPANY_IDS:
        pattern = _COMPANY_PATTERNS[company_id]
        # Replace alias plus optional possessive "'s" / "’s"
        cleaned = re.sub(
            rf"{pattern.pattern}(?:\s*['’]s)?",
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )

    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    cleaned = _EDGE_PUNCT_RE.sub("", cleaned).strip()
    if not any(ch.isalnum() for ch in cleaned):
        return query
    return cleaned


def analyze_company_query(query: str) -> CompanyQueryAnalysis:
    """Analyze whether a query targets specific companies, all three, or the full corpus."""
    explicit = identify_companies(query)
    if len(explicit) >= 2:
        return CompanyQueryAnalysis(
            explicit_companies=explicit,
            target_companies=explicit,
            is_comparative=True,
        )

    if len(explicit) == 1:
        return CompanyQueryAnalysis(
            explicit_companies=explicit,
            target_companies=explicit,
            is_comparative=False,
        )

    if query and _ALL_COMPANIES_COMPARATIVE_PATTERN.search(query):
        return CompanyQueryAnalysis(
            explicit_companies=[],
            target_companies=list(ALL_COMPANY_IDS),
            is_comparative=True,
        )

    return CompanyQueryAnalysis(
        explicit_companies=[],
        target_companies=None,
        is_comparative=False,
    )
