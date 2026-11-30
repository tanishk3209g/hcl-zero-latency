#!/usr/bin/env python3
"""python scripts/check_report.py [REPORT.md]  -> word count (<=300), items 1-8 present, no placeholders left.
Ignores blockquotes (> ...), HTML comments and the H1 title."""
import re
import sys
from pathlib import Path

p = Path(sys.argv[1] if len(sys.argv) > 1 else "REPORT.md")
txt = re.sub(r"<!--.*?-->", "", p.read_text(encoding="utf-8"), flags=re.S)
lines = [l for l in txt.splitlines() if not l.startswith(">") and not l.startswith("# ")]
body = "\n".join(lines)
words = len(re.sub(r"[#*_`|]", " ", body).split())
missing = [i for i in range(1, 9) if not re.search(rf"(?m)^##\s*{i}\.", body)]
placeholders = len(re.findall(r"TBD|TODO|_\[", body))
print(f"words: {words} (limit 300) | missing items: {missing or 'none'} | placeholders left: {placeholders}")
bad = words > 300 or missing or placeholders
print("FAIL" if bad else "OK")
sys.exit(1 if bad else 0)
