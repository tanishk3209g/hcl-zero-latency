"""Page-aware PDF text extraction with CropBox-bounded fallback and metadata parsing."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import pypdfium2
from pdfminer.high_level import extract_pages as pdfminer_extract_pages
from pdfminer.layout import LAParams, LTTextContainer

_BULLET_GLYPHS = ("\x83", "\x9f")

_TECHM_NAV_LINE = (
    "Corporate Overview Strategy Review Integrated Reporting "
    "Statutory Reports Financial Statements"
)
_TECHM_REPORT_FOOTER = "Integrated Annual Report 2025-26"
_HCL_REPORT_FOOTER = "HCLTech Integrated Annual Report 2025-26"
_WIPRO_REPORT_HEADER = "WIPRO INTEGRATED ANNUAL REPORT 2025-26"

_RE_STANDALONE_PAGE_NUM = re.compile(r"^\d{1,3}$")
_RE_PAGE_RANGE_PILL = re.compile(r"^\d{1,3}-\d{1,3}$")
_RE_HCL_FOOTER_PAGE = re.compile(
    r"^(\d{1,3})\s+HCLTech Integrated Annual Report 2025-26$", re.IGNORECASE
)
_RE_HCL_SECTION_PAGE = re.compile(
    r"^(Our Businesses|Value Creation Approach|Corporate Overview|"
    r"Management Discussion and Analysis(?:\s*\(MDA\))?|"
    r"Directors[’']\s*Report|Corporate Governance Report|"
    r"Business Responsibility and Sustainability Report(?:ing)?(?:\s*\(BRSR\))?|"
    r"Financial Performance|Standalone Financial Statements|"
    r"Consolidated Financial Statements|Statement under Section 129)\s+(\d{1,3})$",
    re.IGNORECASE,
)
_RE_WIPRO_HEAD_PAGE = re.compile(
    r"^(\d{1,3})\s*WIPRO INTEGRATED ANNUAL REPORT 2025-26$", re.IGNORECASE
)
_RE_WIPRO_SPREAD_HEAD = re.compile(
    r"^(\d{1,3})\s+([A-Z][A-Z0-9\s&/’'-]{2,}?)\s+(\d{1,3})\s+"
    r"WIPRO INTEGRATED ANNUAL REPORT 2025-26(?:\s+(.+))?$",
    re.IGNORECASE,
)
_RE_WIPRO_SPREAD_HEAD_ALT = re.compile(
    r"^(\d{1,3})\s+(\d{1,3})\s+WIPRO INTEGRATED ANNUAL REPORT 2025-26"
    r"(?:\s+([A-Z][A-Z0-9\s&/’'-]+))?$",
    re.IGNORECASE,
)
_RE_WIPRO_SPLIT_HEAD = re.compile(
    r"^([A-Z][A-Z0-9\s&/’'-]{2,}?)\s+(\d{1,3})$"
)
_RE_WIPRO_STATUTORY_SUB = re.compile(
    r"^STATUTORY REPORTS AND FINANCIAL STATEMENTS\s+(.+)$", re.IGNORECASE
)

_ACRONYM_FIXES = {
    "Ind As": "Ind AS",
    "Ifrs": "IFRS",
    "Brsr": "BRSR",
    "Mda": "MDA",
    "Ceo": "CEO",
    "Cfo": "CFO",
    "Csr": "CSR",
    "Ai": "AI",
    "It": "IT",
}


def _normalize_section_casing(raw: str) -> str:
    """Title-case uppercase running headers while preserving standard acronyms."""
    titled = raw.strip().title()
    for wrong, right in _ACRONYM_FIXES.items():
        titled = re.sub(rf"\b{re.escape(wrong)}\b", right, titled)
    return titled

_COMMON_SECTION_PREFIXES: tuple[str, ...] = (
    "About the Report",
    "Message from the Chairperson",
    "Message from the CEO & Managing Director",
    "Chairman’s Letter",
    "Chairman's Letter",
    "CEO’s Letter",
    "CEO's Letter",
    "Management Discussion and Analysis",
    "Board’s Report",
    "Board's Report",
    "Directors’ Report",
    "Directors' Report",
    "Corporate Governance Report",
    "Business Responsibility and Sustainability Report",
    "Business Responsibility & Sustainability Report",
    "Independent Auditor’s Report",
    "Independent Auditor's Report",
    "Standalone Balance Sheet",
    "Consolidated Balance Sheet",
    "Standalone Statement of Profit and Loss",
    "Consolidated Statement of Profit and Loss",
    "Standalone Statements of Profit and Loss",
    "Consolidated Statements of Profit and Loss",
    "Standalone Statement of Cash Flows",
    "Consolidated Statement of Cash Flows",
    "Standalone Statement of Changes in Equity",
    "Consolidated Statement of Changes in Equity",
    "Notes forming part of the Standalone Financial Statements",
    "Notes forming part of the Consolidated Financial Statements",
    "Notes to the Standalone Financial Statements",
    "Notes to the Consolidated Financial Statements",
    "Notes to standalone financial statements",
    "Notes to consolidated financial statements",
    "Statement under Section 129",
)


def _needs_pdfminer_fallback(raw_text: str) -> bool:
    """Return True if PDFium emitted non-bullet control/ligature bytes."""
    for ch in raw_text:
        code = ord(ch)
        if ch in ("\r", "\n", "\t", "\x02") or ch in _BULLET_GLYPHS:
            continue
        if code < 32 or (127 <= code <= 159):
            return True
    return False


def _extract_pdfminer_bounded(pdf_path: Path, page_index_0: int) -> str:
    """Extract text via pdfminer.six restricted to the page CropBox/MediaBox."""
    for layout in pdfminer_extract_pages(
        str(pdf_path), page_numbers=[page_index_0], laparams=LAParams()
    ):
        px0, py0, px1, py1 = layout.bbox
        parts: list[str] = []
        for elem in layout:
            if not isinstance(elem, LTTextContainer):
                continue
            ex0, ey0, ex1, ey1 = elem.bbox
            cx = (ex0 + ex1) / 2.0
            cy = (ey0 + ey1) / 2.0
            if px0 <= cx <= px1 and py0 <= cy <= py1:
                parts.append(elem.get_text())
        return "\n".join(parts)
    return ""


def _normalize_chars(text: str) -> str:
    """Normalize line endings, soft hyphens, spaces, and stray control glyphs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\x02", "-").replace("\xa0", " ")
    for bullet in _BULLET_GLYPHS:
        text = text.replace(bullet, "•")
    cleaned_chars = [
        ch
        for ch in text
        if ch in ("\n", "\t")
        or (
            ord(ch) >= 32
            and not (127 <= ord(ch) <= 159)
            and not (0xE000 <= ord(ch) <= 0xF8FF)
        )
    ]
    text = "".join(cleaned_chars)
    lines = [re.sub(r"[ \t]{2,}", " ", line).strip() for line in text.splitlines()]
    return "\n".join(lines)


def _match_known_section(line: str) -> Optional[str]:
    """Match an explicit known section title at the start of a line."""
    for prefix in _COMMON_SECTION_PREFIXES:
        if line.lower().startswith(prefix.lower()):
            return prefix
    return None


def _extract_metadata_and_strip_chrome(
    lines: list[str],
    company_hint: str,
) -> tuple[Optional[str], Optional[str], list[str]]:
    """Extract (printed_page, section, body_lines) conservatively without guessing."""
    non_empty = [ln for ln in lines if ln]
    if not non_empty:
        return None, None, []

    printed_page: Optional[str] = None
    section: Optional[str] = None
    drop_indices: set[int] = set()

    # Inspect edge windows (top 6 and bottom 6 lines) for page chrome.
    edge_indices = list(range(min(6, len(lines)))) + list(
        range(max(0, len(lines) - 6), len(lines))
    )
    seen_edges = set(edge_indices)

    for idx in sorted(seen_edges):
        line = lines[idx]
        if not line:
            continue

        # 1. Repetitive report-title footer/header chrome
        if line in (_TECHM_REPORT_FOOTER, _HCL_REPORT_FOOTER, _WIPRO_REPORT_HEADER):
            drop_indices.add(idx)
            continue
        if line == _TECHM_NAV_LINE:
            drop_indices.add(idx)
            continue
        if _RE_PAGE_RANGE_PILL.match(line) and (
            idx >= len(lines) - 3 or idx <= 2
        ):
            drop_indices.add(idx)
            continue

        # 2. HCLTech: "<num> HCLTech Integrated Annual Report 2025-26"
        m_hcl = _RE_HCL_FOOTER_PAGE.match(line)
        if m_hcl:
            printed_page = m_hcl.group(1)
            drop_indices.add(idx)
            continue

        # 3. HCLTech: "<Section> <num>"
        m_hcl_sec = _RE_HCL_SECTION_PAGE.match(line)
        if m_hcl_sec:
            section = section or m_hcl_sec.group(1).strip()
            printed_page = printed_page or m_hcl_sec.group(2)
            drop_indices.add(idx)
            continue

        # 4. Wipro spread header variants
        m_wsp = _RE_WIPRO_SPREAD_HEAD.match(line)
        if m_wsp:
            printed_page = f"{m_wsp.group(1)}-{m_wsp.group(3)}"
            section = section or _normalize_section_casing(m_wsp.group(2))
            if m_wsp.group(4):
                known = _match_known_section(m_wsp.group(4).strip())
                if known:
                    section = known
            drop_indices.add(idx)
            continue

        m_wsp_alt = _RE_WIPRO_SPREAD_HEAD_ALT.match(line)
        if m_wsp_alt:
            printed_page = f"{m_wsp_alt.group(1)}-{m_wsp_alt.group(2)}"
            if m_wsp_alt.group(3):
                section = section or _normalize_section_casing(m_wsp_alt.group(3))
            drop_indices.add(idx)
            continue

        # 5. Wipro single page header: "<num>WIPRO INTEGRATED ANNUAL REPORT 2025-26"
        m_wh = _RE_WIPRO_HEAD_PAGE.match(line)
        if m_wh:
            printed_page = m_wh.group(1)
            drop_indices.add(idx)
            continue

        # 6. Wipro statutory header line: "STATUTORY REPORTS AND FINANCIAL STATEMENTS <SUB>"
        m_wstat = _RE_WIPRO_STATUTORY_SUB.match(line)
        if m_wstat:
            sub = m_wstat.group(1).strip()
            # Keep if line contains table rows attached (e.g. Board's Report table on p122)
            if len(sub) <= 65:
                section = _normalize_section_casing(sub)
                drop_indices.add(idx)
            else:
                known = _match_known_section(sub)
                if known:
                    section = known
            continue

        # 7. Wipro split spread header: "<SECTION> <num>" + standalone "<num>" nearby
        if "wipro" in company_hint:
            m_ws = _RE_WIPRO_SPLIT_HEAD.match(line)
            if m_ws and idx <= 2 and any(
                _WIPRO_REPORT_HEADER in lines[j] for j in range(min(4, len(lines)))
            ):
                section = section or _normalize_section_casing(m_ws.group(1))
                right_num = m_ws.group(2)
                other_nums = [
                    lines[j]
                    for j in range(min(4, len(lines)))
                    if j != idx and _RE_STANDALONE_PAGE_NUM.match(lines[j])
                ]
                if other_nums and int(other_nums[0]) + 1 == int(right_num):
                    printed_page = f"{other_nums[0]}-{right_num}"
                else:
                    printed_page = printed_page or right_num
                drop_indices.add(idx)
                continue

        # 8. Standalone page number adjacent to report footer/header
        if _RE_STANDALONE_PAGE_NUM.match(line):
            neighbors = [
                lines[j]
                for j in range(max(0, idx - 2), min(len(lines), idx + 3))
                if j != idx
            ]
            has_chrome_neighbor = any(
                n
                in (
                    _TECHM_REPORT_FOOTER,
                    _HCL_REPORT_FOOTER,
                    _WIPRO_REPORT_HEADER,
                    _TECHM_NAV_LINE,
                )
                for n in neighbors
            )
            if has_chrome_neighbor:
                if printed_page is None:
                    printed_page = line
                drop_indices.add(idx)

    # Check top lines of remaining content for an explicit section title.
    remaining = [ln for i, ln in enumerate(lines) if i not in drop_indices]
    if section is None:
        non_empty_rem = [ln for ln in remaining if ln]
        if any(ln.lower() == "table of contents" for ln in non_empty_rem[:5]):
            section = "Table of Contents"
        else:
            for idx, ln in enumerate(non_empty_rem[:5]):
                known = _match_known_section(ln)
                if known:
                    section = known
                    break
                # Handle 2-line split headings such as "Message from the\nChairperson"
                if idx + 1 < len(non_empty_rem):
                    joined = f"{ln} {non_empty_rem[idx + 1]}"
                    known_joined = _match_known_section(joined)
                    if known_joined:
                        section = known_joined
                        break

    return printed_page, section, remaining


class PyPDFiumExtractor:
    """PDFExtractor implementation using pypdfium2 with bounded pdfminer fallback."""

    def extract_pages(self, pdf_path: Path) -> list[dict[str, object]]:
        """Extract ordered page records with 1-based `pdf_page` numbers."""
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        company_hint = pdf_path.stem.lower()
        doc = pypdfium2.PdfDocument(str(pdf_path))
        pages: list[dict[str, object]] = []
        try:
            for idx in range(len(doc)):
                pdf_page = idx + 1
                textpage = doc[idx].get_textpage()
                try:
                    raw_text = textpage.get_text_bounded()
                finally:
                    textpage.close()

                used_fallback = False
                if _needs_pdfminer_fallback(raw_text):
                    fallback_text = _extract_pdfminer_bounded(pdf_path, idx)
                    if fallback_text.strip():
                        raw_text = fallback_text
                        used_fallback = True

                normalized = _normalize_chars(raw_text)
                lines = normalized.split("\n")
                printed_page, section, body_lines = _extract_metadata_and_strip_chrome(
                    lines, company_hint=company_hint
                )
                cleaned_text = re.sub(r"\n{3,}", "\n\n", "\n".join(body_lines)).strip()

                pages.append(
                    {
                        "pdf_page": pdf_page,
                        "printed_page": printed_page,
                        "section": section,
                        "text": cleaned_text,
                        "used_fallback": used_fallback,
                    }
                )
        finally:
            doc.close()

        return pages
