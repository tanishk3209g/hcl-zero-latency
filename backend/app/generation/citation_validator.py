"""Programmatic claim and citation validation enforcing strict grounding invariants."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

from app.retrieval.bm25_retriever import tokenize_financial_text
from app.retrieval.company_filter import identify_companies, strip_company_mentions
from app.schemas import AnswerStatus, AskResponse, Citation, CompanyId, DocumentChunk, NOT_FOUND_ANSWER

from .prompt_builder import ClaimEvidence, EvidenceItem, StructuredLLMResponse

_EVIDENCE_REF_RE = re.compile(r"\[?\bS(\d+)\b\]?")
_NUMBER_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")
_IGNORE_NUMBERS: frozenset[str] = frozenset(
    {"2020", "2021", "2022", "2023", "2024", "2025", "2026", "24", "25", "26"}
)
_CLAIM_STOP_TOKENS: frozenset[str] = frozenset(
    {
        "company",
        "companies",
        "report",
        "reports",
        "annual",
        "integrated",
        "fiscal",
        "year",
        "fy26",
        "fy25",
        "2025-26",
        "stated",
        "states",
        "reported",
        "reports",
        "according",
        "evidence",
        "mentions",
        "mentioned",
        "describes",
        "described",
        "includes",
        "including",
        "across",
        "during",
        "using",
        "their",
        "total",
        "approx",
        "approximately",
    }
)


@dataclass(frozen=True)
class CitationValidationReport:
    """Detailed validation outcome for debugging, testing, and auditing."""

    response: AskResponse
    accepted_claims: list[ClaimEvidence] = field(default_factory=list)
    rejected_claims: list[tuple[ClaimEvidence, str]] = field(default_factory=list)
    invalid_evidence_ids: list[str] = field(default_factory=list)
    answer_rewritten: bool = False


def _make_excerpt(text: str, max_chars: int = 450) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_chars:
        return cleaned
    clipped = cleaned[: max_chars - 3].rsplit(" ", 1)[0]
    return f"{clipped}..." if clipped else f"{cleaned[: max_chars - 3]}..."


def _normalize_numeric_token(raw: str) -> str:
    cleaned = raw.replace(",", "")
    if "." in cleaned:
        cleaned = cleaned.rstrip("0").rstrip(".")
    return cleaned


def _extract_non_year_numbers(text: str) -> list[str]:
    without_refs = _EVIDENCE_REF_RE.sub(" ", text)
    # Strip FY26 / FY 26 / 2025-26 markers so fiscal-year labels are not treated as financial metrics.
    without_fy = re.sub(
        r"\b(?:FY\s*\d{2,4}|\d{4}-\d{2})\b",
        " ",
        without_refs,
        flags=re.IGNORECASE,
    )
    results: list[str] = []
    for match in _NUMBER_RE.finditer(without_fy):
        norm = _normalize_numeric_token(match.group(0))
        if norm and norm not in _IGNORE_NUMBERS:
            results.append(norm)
    return results


def _chunk_numeric_set(chunks: Sequence[DocumentChunk]) -> set[str]:
    nums: set[str] = set()
    for chunk in chunks:
        for match in _NUMBER_RE.finditer(chunk.text):
            nums.add(_normalize_numeric_token(match.group(0)))
    return nums


def _has_currency_unit_conflict(
    claim_text: str,
    cited_chunks: Sequence[DocumentChunk],
) -> Optional[str]:
    claim_lower = claim_text.lower()
    combined_lower = " ".join(
        f"{c.section or ''} {c.text}".lower() for c in cited_chunks
    )

    if ("$" in claim_text or "usd" in claim_lower) and not (
        "$" in combined_lower or "usd" in combined_lower or "dollar" in combined_lower
    ):
        return "Claim specifies USD/$ not present in cited evidence."

    if ("₹" in claim_text or "inr" in claim_lower or "crore" in claim_lower) and not (
        "₹" in combined_lower
        or "inr" in combined_lower
        or "crore" in combined_lower
        or "rs." in combined_lower
        or "rupee" in combined_lower
        # PyPDFium extracts ₹ as 'H' or '`' in some tables (e.g., Wipro/TechM reports)
        or "million" in combined_lower
    ):
        return "Claim specifies INR/crore not supported by cited evidence."

    if "billion" in claim_lower and "billion" not in combined_lower and "bn" not in combined_lower:
        return "Claim specifies 'billion' which does not appear in cited evidence."

    return None


def _has_lexical_support(
    claim_text: str,
    cited_chunks: Sequence[DocumentChunk],
) -> bool:
    stripped = strip_company_mentions(claim_text)
    claim_tokens = [
        tok
        for tok in tokenize_financial_text(stripped)
        if tok not in _CLAIM_STOP_TOKENS and not tok.isdigit()
    ]
    if not claim_tokens:
        return True

    evidence_tokens: set[str] = set()
    for chunk in cited_chunks:
        evidence_tokens.update(
            tokenize_financial_text(f"{chunk.section or ''}\n{chunk.text}")
        )

    matched = 0
    for tok in claim_tokens:
        if tok in evidence_tokens:
            matched += 1
        elif len(tok) >= 4 and any(et.startswith(tok[:4]) for et in evidence_tokens):
            matched += 1

    if len(claim_tokens) <= 2:
        return matched >= 1
    return matched >= 1


class CitationValidator:
    """Validate LLM claims against retrieved DocumentChunks and construct verified citations."""

    def validate(
        self,
        llm_response: StructuredLLMResponse,
        evidence_items: Sequence[EvidenceItem],
        *,
        requested_companies: Optional[Sequence[CompanyId]] = None,
    ) -> CitationValidationReport:
        """Validate every claim and evidence ID, returning a contract-compliant AskResponse."""
        evidence_by_id: dict[str, DocumentChunk] = {
            item.evidence_id: item.chunk for item in evidence_items
        }
        requested = list(dict.fromkeys(requested_companies)) if requested_companies else []

        if llm_response.status == "not_found" and not llm_response.claims:
            return CitationValidationReport(
                response=AskResponse(
                    answer=NOT_FOUND_ANSWER,
                    status="not_found",
                    citations=[],
                    missing_companies=requested
                    or list(dict.fromkeys(llm_response.missing_companies)),
                )
            )

        accepted_claims: list[ClaimEvidence] = []
        rejected_claims: list[tuple[ClaimEvidence, str]] = []
        invalid_ids: list[str] = []

        for claim in llm_response.claims:
            valid_ids: list[str] = []
            for eid in claim.evidence_ids:
                normalized_eid = eid.strip().upper()
                if normalized_eid in evidence_by_id:
                    if normalized_eid not in valid_ids:
                        valid_ids.append(normalized_eid)
                else:
                    invalid_ids.append(eid)

            if not valid_ids:
                rejected_claims.append(
                    (claim, "Claim has no valid evidence IDs from retrieved context.")
                )
                continue

            cited_chunks = [evidence_by_id[eid] for eid in valid_ids]

            # 1. Verify company attribution
            attributed_companies = list(
                dict.fromkeys([*claim.company_ids, *identify_companies(claim.statement)])
            )
            cited_companies = {chunk.company_id for chunk in cited_chunks}
            if attributed_companies:
                attr_set = set(attributed_companies)
                if not cited_companies.issubset(attr_set) or not attr_set.intersection(
                    cited_companies
                ):
                    rejected_claims.append(
                        (
                            claim,
                            f"Company attribution mismatch: claim attributes to "
                            f"{sorted(attr_set)}, cited chunks belong to {sorted(cited_companies)}.",
                        )
                    )
                    continue

            # 2. Verify numerical figures and units against cited chunks
            claim_numbers = _extract_non_year_numbers(claim.statement)
            if claim_numbers:
                chunk_nums = _chunk_numeric_set(cited_chunks)
                missing_nums = [num for num in claim_numbers if num not in chunk_nums]
                if missing_nums:
                    rejected_claims.append(
                        (
                            claim,
                            f"Unsupported numerical value(s) {missing_nums} not found in cited evidence.",
                        )
                    )
                    continue

                unit_conflict = _has_currency_unit_conflict(claim.statement, cited_chunks)
                if unit_conflict is not None:
                    rejected_claims.append((claim, unit_conflict))
                    continue

            # 3. Verify lexical/topical support in cited chunk text
            if not _has_lexical_support(claim.statement, cited_chunks):
                rejected_claims.append(
                    (
                        claim,
                        "Claim content is not lexically supported by cited chunk text.",
                    )
                )
                continue

            accepted_claims.append(
                ClaimEvidence(
                    statement=claim.statement.strip(),
                    evidence_ids=valid_ids,
                    company_ids=attributed_companies,
                )
            )

        if not accepted_claims:
            return CitationValidationReport(
                response=AskResponse(
                    answer=NOT_FOUND_ANSWER,
                    status="not_found",
                    citations=[],
                    missing_companies=requested
                    or list(dict.fromkeys(llm_response.missing_companies)),
                ),
                accepted_claims=[],
                rejected_claims=rejected_claims,
                invalid_evidence_ids=invalid_ids,
                answer_rewritten=True,
            )

        # Deduplicate cited DocumentChunks by chunk_id in order of first reference
        old_to_new_id: dict[str, str] = {}
        chunk_id_to_new_id: dict[str, str] = {}
        ordered_cited_chunks: list[tuple[str, DocumentChunk]] = []

        for claim in accepted_claims:
            for old_eid in claim.evidence_ids:
                chunk = evidence_by_id[old_eid]
                if chunk.chunk_id not in chunk_id_to_new_id:
                    new_eid = f"S{len(ordered_cited_chunks) + 1}"
                    chunk_id_to_new_id[chunk.chunk_id] = new_eid
                    ordered_cited_chunks.append((new_eid, chunk))
                old_to_new_id[old_eid] = chunk_id_to_new_id[chunk.chunk_id]

        citations = [
            Citation(
                citation_id=new_eid,
                company_id=chunk.company_id,
                company=chunk.company,
                report_title=chunk.report_title,
                fiscal_year=chunk.fiscal_year,
                pdf_page=chunk.pdf_page,
                section=chunk.section,
                excerpt=_make_excerpt(chunk.text),
                pdf_url=f"/api/reports/{chunk.company_id}#page={chunk.pdf_page}",
            )
            for new_eid, chunk in ordered_cited_chunks
        ]

        # Determine covered and missing companies strictly from verified citations/claims
        covered_companies = {chunk.company_id for _, chunk in ordered_cited_chunks}
        missing_companies: list[CompanyId] = []
        if requested:
            missing_companies = [cid for cid in requested if cid not in covered_companies]
        else:
            missing_companies = [
                cid
                for cid in dict.fromkeys(llm_response.missing_companies)
                if cid not in covered_companies
            ]

        final_status: AnswerStatus
        if missing_companies:
            final_status = "partially_answered"
        else:
            final_status = (
                "partially_answered"
                if llm_response.status == "partially_answered" and missing_companies
                else "answered"
            )

        # Check if LLM answer can be kept (remapping [S#]) or must be rebuilt from verified claims
        cited_chunk_objs = [chunk for _, chunk in ordered_cited_chunks]
        cited_nums_all = _chunk_numeric_set(cited_chunk_objs)
        answer_nums = _extract_non_year_numbers(llm_response.answer)
        answer_has_unverified_nums = any(n not in cited_nums_all for n in answer_nums)
        answer_unknown_refs = [
            f"S{m.group(1)}"
            for m in _EVIDENCE_REF_RE.finditer(llm_response.answer)
            if f"S{m.group(1)}" not in old_to_new_id
        ]

        must_rebuild_answer = (
            bool(rejected_claims)
            or bool(invalid_ids)
            or answer_has_unverified_nums
            or bool(answer_unknown_refs)
            or llm_response.status == "not_found"
        )

        if must_rebuild_answer:
            rendered_sentences: list[str] = []
            for claim in accepted_claims:
                clean_stmt = _EVIDENCE_REF_RE.sub("", claim.statement).strip().rstrip(".")
                refs = list(dict.fromkeys(old_to_new_id[eid] for eid in claim.evidence_ids))
                ref_str = " ".join(f"[{ref}]" for ref in refs)
                rendered_sentences.append(f"{clean_stmt}. {ref_str}")
            final_answer = " ".join(rendered_sentences)
            if missing_companies:
                final_answer += (
                    " Evidence was not found in the retrieved excerpts for: "
                    + ", ".join(missing_companies)
                    + "."
                )
        else:
            final_answer = _EVIDENCE_REF_RE.sub(
                lambda m: f"[{old_to_new_id[f'S{m.group(1)}']}]",
                llm_response.answer.strip(),
            )

        return CitationValidationReport(
            response=AskResponse(
                answer=final_answer,
                status=final_status,
                citations=citations,
                missing_companies=missing_companies,
            ),
            accepted_claims=accepted_claims,
            rejected_claims=rejected_claims,
            invalid_evidence_ids=invalid_ids,
            answer_rewritten=must_rebuild_answer,
        )
