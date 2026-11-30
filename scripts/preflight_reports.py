#!/usr/bin/env python3
"""Pre-flight check of the 3 report PDFs (brief Assumption 1: machine-readable, not scans).
   python scripts/preflight_reports.py [--dir data/reports]
Shows page count, share of pages with real text, first-page text and fiscal-year hints so the
'latest common fiscal year' gate can be verified in minutes. Needs: pip install pymupdf"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

EXPECTED = {"techm": "techm_fy26.pdf", "hcltech": "hcltech_fy26.pdf", "wipro": "wipro_fy26.pdf"}


def fy_hints(texts):
    c = Counter()
    for t in texts:
        for m in re.finditer(r"\b(20\d\d)\s?[-\u2013/]\s?(\d{2})\b", t):
            c[f"{m.group(1)}-{m.group(2)}"] += 1
        for m in re.finditer(r"March\s+31,?\s+(20\d\d)", t, re.I):
            c[f"year ended March 31, {m.group(1)}"] += 1
    return c.most_common(4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/reports")
    a = ap.parse_args()
    try:
        import pymupdf as fitz  # PyMuPDF >= 1.24.3
    except ImportError:
        try:
            import fitz  # older PyMuPDF
        except ImportError:
            sys.exit("pip install pymupdf")
    failed = False
    for cid, name in EXPECTED.items():
        path = Path(a.dir) / name
        if not path.is_file():
            print(f"[MISSING] {cid}: {path}")
            failed = True
            continue
        doc = fitz.open(path)
        texts = [p.get_text() for p in doc]
        n = len(texts)
        text_pages = sum(len(t.strip()) >= 200 for t in texts)
        ratio = text_pages / n if n else 0
        verdict = "OK" if ratio >= 0.8 else ("WARN low text ratio" if ratio >= 0.3 else "FAIL probably scanned - OCR needed")
        failed |= ratio < 0.3
        first = re.sub(r"\s+", " ", " ".join(texts[:2]))[:160]
        print(f"[{verdict}] {cid}: {n} pages, {ratio:.0%} pages with text, {path.stat().st_size / 1e6:.1f} MB")
        print(f"        first pages: {first}")
        print(f"        fiscal-year hints (first 8 pages): {fy_hints(texts[:8])}")
        print(f"        sources.json entry: {json.dumps({'company_id': cid, 'pdf_filename': name, 'total_pdf_pages': n})}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
