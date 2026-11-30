"""Evidence sufficiency checking, out-of-scope detection, and bounded query expansion."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

from app.retrieval.bm25_retriever import tokenize_financial_text
from app.retrieval.company_filter import strip_company_mentions
from app.schemas import CompanyId, DocumentChunk

_FUTURE_OR_LIVE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?:(?<![a-z0-9])|(?<=fy))(?:202[7-9]|20[3-9]\d)(?![a-z0-9])",
            re.IGNORECASE,
        ),
        "Question asks about a future year beyond the FY 2025-26 annual reports.",
    ),
    (
        re.compile(
            r"(?<![a-z0-9])(?:(?:stock|share)\s+price\s*(?:today|now|currently|live|tomorrow|next\s+year)"
            r"|current\s+(?:stock|share)\s+price"
            r"|today['’]?s\s+(?:stock|share)\s+price"
            r"|will\b.*\b(?:stock|share)\s+price)(?![a-z0-9])",
            re.IGNORECASE,
        ),
        "Question asks for live or future stock prices not contained in annual reports.",
    ),
    (
        re.compile(
            r"(?<![a-z0-9])(?:current\s+)?(?:weather|temperature|forecast)\s+(?:in|at|for|today)\b",
            re.IGNORECASE,
        ),
        "Question asks for real-time weather/temperature outside annual report scope.",
    ),
    (
        re.compile(
            r"(?<![a-z0-9])(?:should\s+i\s+(?:buy|sell|invest)|investment\s+(?:advice|recommendation)|buy\s+or\s+sell)(?![a-z0-9])",
            re.IGNORECASE,
        ),
        "Investment recommendations are outside factual annual report scope.",
    ),
    (
        re.compile(
            r"(?<![a-z0-9])(?:news\s+reports?|press\s+reports?|media\s+reports?|in\s+the\s+news"
            r"|(?:last\s+(?:month|week)|yesterday)\b)(?![a-z0-9])",
            re.IGNORECASE,
        ),
        "External news reports and post-report recent events are outside annual report scope.",
    ),
    (
        re.compile(
            r"(?<![a-z0-9])(?:(?:home|residential|private)\s+address"
            r"|personal\s+(?:phone|mobile|email|address))(?![a-z0-9])",
            re.IGNORECASE,
        ),
        "Private personal details are not disclosed in the annual reports.",
    ),
)

_NUMERICAL_QUERY_RE = re.compile(
    r"(?<![a-z0-9])(?:"
    r"annual\s+revenue|total\s+revenue|revenue|turnover|total\s+income"
    r"|operating\s+margin|ebitda|ebit|net\s+profit|pat|eps|earnings\s+per\s+share"
    r"|attrition|headcount|employee\s+count|dividend|cash\s+flow|capex|roic|roe"
    r"|bookings|tcv|how\s+much|how\s+many|percentage|growth\s+rate"
    r")(?![a-z0-9])",
    re.IGNORECASE,
)

_POLICY_ONLY_PHRASES: tuple[str, ...] = (
    "revenue recognition",
    "performance obligation",
    "significant financing component",
    "transfer of control",
    "accounting policies",
    "material accounting policy",
    "basis of preparation",
)

_QUANTITATIVE_VALUE_RE = re.compile(
    r"(?:[₹$€£]\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*(?:%|crore|crores|million|billion|mn|bn|lakh|lakhs|inr|usd))",
    re.IGNORECASE,
)
_NUMERIC_TOKEN_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")
_YEAR_LIKE_NUMBERS: frozenset[str] = frozenset(
    {"2020", "2021", "2022", "2023", "2024", "2025", "2026", "25", "26"}
)

_QUERY_GENERIC_TERMS: frozenset[str] = frozenset(
    {
        "annual",
        "report",
        "reports",
        "company",
        "companies",
        "compare",
        "comparison",
        "across",
        "all",
        "three",
        "two",
        "describe",
        "described",
        "what",
        "which",
        "key",
        "does",
        "did",
        "have",
        "has",
        "strategies",
        "strategy",
        "initiatives",
        "initiative",
        "fy26",
        "2025-26",
    }
)

_TOPIC_SYNONYMS: dict[str, tuple[str, ...]] = {
    "revenue": ("revenue", "turnover", "income", "sales"),
    "margin": ("margin", "ebit", "ebitda", "profitability", "operating"),
    "ebitda": ("ebitda", "operating", "margin", "profit"),
    "ebit": ("ebit", "operating", "margin"),
    "profit": ("profit", "pat", "earnings", "income"),
    "pat": ("pat", "profit", "net"),
    "attrition": ("attrition", "turnover", "retention", "voluntary"),
    "risks": ("risk", "risks", "erm", "mitigation", "uncertainty"),
    "risk": ("risk", "risks", "erm", "mitigation"),
    "training": ("training", "upskilling", "reskilling", "skilling", "learning", "certification"),
    "workforce": ("workforce", "employee", "employees", "talent", "people"),
    "ai": ("ai", "genai", "agentic", "artificial", "intelligence", "wega", "ai360"),
    "genai": ("genai", "generative", "ai", "agentic"),
}

_EXPANSION_MAP: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\b(?:annual\s+revenue|revenue)\b", re.IGNORECASE),
        "revenue from operations total revenue total income consolidated statement of profit crore million",
    ),
    (
        re.compile(r"\b(?:operating\s+margin|ebit|ebitda)\b", re.IGNORECASE),
        "operating margin EBIT EBITDA segment results profitability percentage",
    ),
    (
        re.compile(r"\b(?:net\s+profit|pat|eps)\b", re.IGNORECASE),
        "profit for the year PAT net profit attributable earnings per share",
    ),
    (
        re.compile(r"\battrition\b", re.IGNORECASE),
        "attrition employee turnover rate voluntary attrition retention",
    ),
    (
        re.compile(r"\b(?:training|upskilling|workforce)\b", re.IGNORECASE),
        "employee training upskilling reskilling learning hours certification workforce",
    ),
    (
        re.compile(r"\brisks?\b", re.IGNORECASE),
        "key risks enterprise risk management ERM risk mitigation strategy",
    ),
    (
        re.compile(r"\b(?:ai|genai|artificial\s+intelligence)\b", re.IGNORECASE),
        "artificial intelligence generative AI GenAI agentic AI platform strategy",
    ),
)


@dataclass(frozen=True)
class EvidenceAssessment:
    """Result of assessing whether retrieved chunks suffice to answer the question."""

    sufficient: bool
    usable_chunks: list[DocumentChunk]
    covered_companies: list[CompanyId]
    missing_companies: list[CompanyId]
    needs_expansion: bool
    expansion_query: Optional[str]
    is_out_of_scope: bool
    is_numerical_query: bool
    reason: str
    comparability_notes: list[str] = field(default_factory=list)


def detect_out_of_scope(question: str) -> Optional[str]:
    """Return an explicit reason if the question asks for future/live/non-report facts."""
    for pattern, reason in _FUTURE_OR_LIVE_PATTERNS:
        if pattern.search(question):
            return reason
    return None


def is_numerical_metric_query(question: str) -> bool:
    """Return True if the question asks for a quantitative financial/operational metric."""
    return bool(_NUMERICAL_QUERY_RE.search(question))


def build_expansion_query(question: str) -> Optional[str]:
    """Build one bounded synonym-enriched query for a second retrieval pass."""
    stripped = strip_company_mentions(question)
    additions: list[str] = []
    for pattern, extra in _EXPANSION_MAP:
        if pattern.search(stripped):
            additions.append(extra)
    if not additions:
        return f"{stripped} consolidated highlights FY26"
    return f"{stripped} {' '.join(additions)}"


def _extract_topic_tokens(question: str) -> list[str]:
    stripped = strip_company_mentions(question)
    tokens = tokenize_financial_text(stripped)
    topic = [tok for tok in tokens if tok not in _QUERY_GENERIC_TERMS]
    return topic if topic else tokens


def _chunk_token_set(chunk: DocumentChunk) -> set[str]:
    combined = f"{chunk.section or ''}\n{chunk.text}"
    return set(tokenize_financial_text(combined))


def _has_topic_overlap(chunk: DocumentChunk, topic_tokens: Sequence[str]) -> bool:
    if not topic_tokens:
        return True
    chunk_tokens = _chunk_token_set(chunk)
    for tok in topic_tokens:
        if tok in chunk_tokens:
            return True
        for syn in _TOPIC_SYNONYMS.get(tok, ()):
            if syn in chunk_tokens:
                return True
        if len(tok) >= 4 and any(ct.startswith(tok[:4]) for ct in chunk_tokens):
            return True
    return False


def _is_policy_only_chunk(chunk: DocumentChunk) -> bool:
    lower = chunk.text.lower()
    if not any(phrase in lower for phrase in _POLICY_ONLY_PHRASES):
        return False
    return not _has_quantitative_figures(chunk.text)


def _has_quantitative_figures(text: str) -> bool:
    if _QUANTITATIVE_VALUE_RE.search(text):
        return True
    non_year_nums = [
        m.group(0)
        for m in _NUMERIC_TOKEN_RE.finditer(text)
        if m.group(0).replace(",", "") not in _YEAR_LIKE_NUMBERS
        and len(m.group(0).replace(",", "").replace(".", "")) >= 2
    ]
    return len(non_year_nums) >= 2


def _detect_units_and_scope(chunks: Sequence[DocumentChunk]) -> tuple[set[str], set[str]]:
    units: set[str] = set()
    scopes: set[str] = set()
    for chunk in chunks:
        lower = f"{chunk.section or ''} {chunk.text}".lower()
        if "₹" in lower or "inr" in lower or "crore" in lower:
            if "crore" in lower:
                units.add("INR crore")
            elif "million" in lower:
                units.add("INR million")
        if "$" in lower or "usd" in lower:
            if "billion" in lower:
                units.add("USD billion")
            elif "million" in lower:
                units.add("USD million")
        if "%" in lower:
            units.add("%")
        if "consolidated" in lower:
            scopes.add("consolidated")
        if "standalone" in lower:
            scopes.add("standalone")
    return units, scopes


class EvidenceChecker:
    """Assess retrieval sufficiency, detect policy decoys, and guide bounded expansion."""

    def assess(
        self,
        question: str,
        chunks: Sequence[DocumentChunk],
        *,
        requested_companies: Optional[Sequence[CompanyId]] = None,
        allow_expansion: bool = True,
    ) -> EvidenceAssessment:
        """Assess whether ``chunks`` provide sufficient evidence for ``question``."""
        out_of_scope_reason = detect_out_of_scope(question)
        if out_of_scope_reason is not None:
            missing = list(requested_companies) if requested_companies else []
            return EvidenceAssessment(
                sufficient=False,
                usable_chunks=[],
                covered_companies=[],
                missing_companies=missing,
                needs_expansion=False,
                expansion_query=None,
                is_out_of_scope=True,
                is_numerical_query=is_numerical_metric_query(question),
                reason=out_of_scope_reason,
            )

        numerical = is_numerical_metric_query(question)
        topic_tokens = _extract_topic_tokens(question)

        if not chunks:
            missing = list(requested_companies) if requested_companies else []
            return EvidenceAssessment(
                sufficient=False,
                usable_chunks=[],
                covered_companies=[],
                missing_companies=missing,
                needs_expansion=allow_expansion,
                expansion_query=build_expansion_query(question) if allow_expansion else None,
                is_out_of_scope=False,
                is_numerical_query=numerical,
                reason="No candidate chunks were retrieved.",
            )

        usable: list[DocumentChunk] = []
        for chunk in chunks:
            if not _has_topic_overlap(chunk, topic_tokens):
                continue
            if numerical:
                if _is_policy_only_chunk(chunk):
                    continue
                if not _has_quantitative_figures(chunk.text):
                    continue
            usable.append(chunk)

        if requested_companies:
            requested = list(dict.fromkeys(requested_companies))
            covered = [
                cid
                for cid in requested
                if any(chunk.company_id == cid for chunk in usable)
            ]
            missing = [cid for cid in requested if cid not in covered]
            comparability_notes = self._build_comparability_notes(usable, covered)

            if not covered:
                return EvidenceAssessment(
                    sufficient=False,
                    usable_chunks=[],
                    covered_companies=[],
                    missing_companies=missing,
                    needs_expansion=allow_expansion,
                    expansion_query=(
                        build_expansion_query(question) if allow_expansion else None
                    ),
                    is_out_of_scope=False,
                    is_numerical_query=numerical,
                    reason=(
                        "Retrieved chunks did not contain sufficient topic/quantitative "
                        "evidence for any requested company."
                    ),
                    comparability_notes=comparability_notes,
                )

            if missing:
                return EvidenceAssessment(
                    sufficient=True,
                    usable_chunks=usable,
                    covered_companies=covered,
                    missing_companies=missing,
                    needs_expansion=allow_expansion,
                    expansion_query=(
                        build_expansion_query(question) if allow_expansion else None
                    ),
                    is_out_of_scope=False,
                    is_numerical_query=numerical,
                    reason=(
                        f"Sufficient evidence found for {covered}; missing for {missing}."
                    ),
                    comparability_notes=comparability_notes,
                )

            return EvidenceAssessment(
                sufficient=True,
                usable_chunks=usable,
                covered_companies=covered,
                missing_companies=[],
                needs_expansion=False,
                expansion_query=None,
                is_out_of_scope=False,
                is_numerical_query=numerical,
                reason="Sufficient evidence found for all requested companies.",
                comparability_notes=comparability_notes,
            )

        # General query (no specific companies requested)
        covered_general: list[CompanyId] = list(
            dict.fromkeys(chunk.company_id for chunk in usable)
        )
        if not usable:
            return EvidenceAssessment(
                sufficient=False,
                usable_chunks=[],
                covered_companies=[],
                missing_companies=[],
                needs_expansion=allow_expansion,
                expansion_query=(
                    build_expansion_query(question) if allow_expansion else None
                ),
                is_out_of_scope=False,
                is_numerical_query=numerical,
                reason="Retrieved chunks lacked sufficient topic or numerical evidence.",
            )

        return EvidenceAssessment(
            sufficient=True,
            usable_chunks=usable,
            covered_companies=covered_general,
            missing_companies=[],
            needs_expansion=False,
            expansion_query=None,
            is_out_of_scope=False,
            is_numerical_query=numerical,
            reason="Sufficient evidence found in retrieved annual report chunks.",
            comparability_notes=self._build_comparability_notes(usable, covered_general),
        )

    @staticmethod
    def _build_comparability_notes(
        chunks: Sequence[DocumentChunk],
        covered_companies: Sequence[CompanyId],
    ) -> list[str]:
        if len(covered_companies) < 2:
            return []
        notes: list[str] = []
        unit_by_company: dict[CompanyId, set[str]] = {}
        scope_by_company: dict[CompanyId, set[str]] = {}
        for cid in covered_companies:
            c_chunks = [c for c in chunks if c.company_id == cid]
            units, scopes = _detect_units_and_scope(c_chunks)
            if units:
                unit_by_company[cid] = units
            if scopes:
                scope_by_company[cid] = scopes

        currency_units = {
            u
            for units in unit_by_company.values()
            for u in units
            if u != "%"
        }
        if len(currency_units) > 1:
            notes.append(
                "Retrieved chunks across companies reference mixed reporting units "
                f"({', '.join(sorted(currency_units))}); state exact units per company "
                "and do not convert or directly equate incompatible figures."
            )

        all_scopes = {s for scopes in scope_by_company.values() for s in scopes}
        if "consolidated" in all_scopes and "standalone" in all_scopes:
            notes.append(
                "Retrieved chunks mention both consolidated and standalone scopes; "
                "state the reporting scope explicitly for each figure."
            )
        return notes
