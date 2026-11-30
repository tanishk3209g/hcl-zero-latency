#!/usr/bin/env python3
"""Golden-question runner for POST /api/ask.   (run from repo root, API running)
   python evaluation/run_eval.py [--url http://127.0.0.1:8000] [--file evaluation/golden_questions.json]
Types: answerable -> status 'answered' | partial -> 'partially_answered' | unanswerable -> 'not_found'.
Fill `expect[].pdf_pages` with pages you verified by hand: that is what actually tests citation accuracy.
Questions starting with TODO are skipped."""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
NOT_FOUND = "Not found in the reports."


def post(base, q, timeout=120):
    req = urllib.request.Request(base.rstrip("/") + "/api/ask", data=json.dumps({"question": q}).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read()), dict(r.headers), time.time() - t0
    except urllib.error.HTTPError as e:
        body = e.read().decode() or "{}"
        try:
            return e.code, json.loads(body), dict(e.headers), time.time() - t0
        except ValueError:
            return e.code, {"detail": body}, dict(e.headers), time.time() - t0


def check(case, status, body):
    p, notes = [], []
    if status != 200:
        return [f"HTTP {status} {body.get('error_code')}: {body.get('detail')}"], notes
    st, cits = body.get("status"), body.get("citations", [])
    if case["type"] == "unanswerable":
        if st != "not_found":
            p.append(f"expected not_found, got {st}")
        if body.get("answer") != NOT_FOUND:
            p.append(f"refusal text must be exactly {NOT_FOUND!r}")
        if cits:
            p.append("refusal carries citations")
        return p, notes
    want = "partially_answered" if case["type"] == "partial" else "answered"
    if st != want:
        p.append(f"expected {want}, got {st}")
    if not cits:
        p.append("no citations")
    try:
        from app.api import services
        from app.schemas import Citation
    except Exception:
        services = None
    for c in cits:
        if c.get("pdf_url") != f"/api/reports/{c.get('company_id')}#page={c.get('pdf_page')}":
            p.append(f"pdf_url inconsistent with company/page: {c.get('pdf_url')}")
        if services:
            ok = services.excerpt_on_page(Citation.model_validate(c))
            if ok is False:
                p.append(f"excerpt NOT on cited page ({c.get('company_id')} p.{c.get('pdf_page')})")
            if ok is None:
                notes.append("excerpts unverified (no data/processed chunks file)")
    for e in case.get("expect", []):
        mine = [c for c in cits if c.get("company_id") == e["company_id"]]
        if not mine:
            p.append(f"no citation for {e['company_id']}")
        elif e.get("pdf_pages") and not any(c["pdf_page"] in e["pdf_pages"] for c in mine):
            p.append(f"{e['company_id']}: cited {[c['pdf_page'] for c in mine]}, expected one of {e['pdf_pages']}")
        elif not e.get("pdf_pages"):
            notes.append(f"{e['company_id']}: expected pdf_pages not filled in")
    if case.get("expect_missing") is not None and set(body.get("missing_companies", [])) != set(case["expect_missing"]):
        p.append(f"missing_companies {body.get('missing_companies')} != {case['expect_missing']}")
    low = body.get("answer", "").lower()
    p += [f"answer lacks '{s}'" for s in case.get("must_contain", []) if s.lower() not in low]
    return p, sorted(set(notes))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--file", default="evaluation/golden_questions.json")
    a = ap.parse_args()
    cases = json.load(open(a.file, encoding="utf-8"))
    ok = bad = skip = 0
    for case in cases:
        if case["question"].startswith("TODO"):
            print(f"[SKIP] {case['id']} fill in the question")
            skip += 1
            continue
        try:
            status, body, headers, secs = post(a.url, case["question"])
        except (urllib.error.URLError, ConnectionError) as e:
            sys.exit(f"Cannot reach {a.url}: {e}\nStart it:  cd backend && uvicorn app.main:app --port 8000")
        if headers.get("X-Mock-Data") == "1" or headers.get("x-mock-data") == "1":
            print("!! MOCK_MODE is ON - these results mean nothing !!")
        problems, notes = check(case, status, body)
        ok += not problems
        bad += bool(problems)
        print(f"[{'PASS' if not problems else 'FAIL'}] {case['id']} ({secs:.1f}s) {case['question'][:70]}")
        for x in problems:
            print(f"        x {x}")
        for x in notes:
            print(f"        ~ {x}")
    print(f"\n{ok} passed, {bad} failed, {skip} skipped")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
