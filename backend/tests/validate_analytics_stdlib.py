"""
Pure stdlib validation script — no pydantic/pytest required.
Validates JSON schema, INR crore normalization, pdf_page citations,
and deterministic analytics against data/metrics/metrics.json.

Usage: python backend/tests/validate_analytics_stdlib.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS_PATH = ROOT / "data" / "metrics" / "metrics.json"

PROVISIONAL_FISCAL_YEAR = "2025-26"
VALID_COMPANY_IDS = {"hcltech", "wipro", "techm"}

results = []


def approx(a, b, rel=0.001, abs_tol=0.01):
    if a is None or b is None:
        return False
    return abs(a - b) <= max(rel * max(abs(a), abs(b)), abs_tol)


def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    results.append((status, name, detail))
    icon = "✓" if condition else "✗"
    suffix = f" — {detail}" if detail and not condition else ""
    print(f"  {icon} [{status}] {name}{suffix}")


print("\n=== FinLens AI — Analytics Validation (stdlib) ===\n")

with METRICS_PATH.open(encoding="utf-8") as fh:
    raw = json.load(fh)

metrics = raw["metrics"]


def get(company_id, metric):
    return [m for m in metrics if m["company_id"] == company_id and m["metric"] == metric]


def getval(company_id, metric):
    recs = get(company_id, metric)
    return recs[0]["value"] if recs else None


# 1. JSON integrity
print("1. JSON schema & data integrity")
check("metrics key present", "metrics" in raw)
check("At least 30 records", len(metrics) >= 30, f"found {len(metrics)}")

req_fields = {"company_id", "company", "metric", "value", "unit", "fiscal_year", "scope", "report_title", "pdf_page", "source_excerpt", "notes"}
missing_fields = [
    f"{m.get('company_id')}/{m.get('metric')}" for m in metrics
    if not req_fields.issubset(m.keys())
]
check("All required FinancialMetric fields present", not missing_fields, str(missing_fields))
check("All company_ids valid", all(m["company_id"] in VALID_COMPANY_IDS for m in metrics))
check("Fiscal year consistent (2025-26)", all(m["fiscal_year"] == PROVISIONAL_FISCAL_YEAR for m in metrics))
check("Null values present for missing data", any(m.get("value") is None for m in metrics))
check("No zero values used as proxy for missing", not any(m.get("value") == 0 for m in metrics))
check("All pdf_page values valid positive integers when present",
      all(m.get("pdf_page") is None or (isinstance(m["pdf_page"], int) and m["pdf_page"] >= 1) for m in metrics))

# 2. INR crore normalization & verified values
print("\n2. Normalized INR crore & verified financial values")
for cid in ["hcltech", "wipro", "techm"]:
    rec = get(cid, "revenue")[0]
    check(f"{cid} revenue normalized to 'INR crore'", rec["unit"] == "INR crore")
    check(f"{cid} revenue has verified pdf_page", isinstance(rec["pdf_page"], int) and rec["pdf_page"] >= 1)

check("HCLTech revenue: 130144.0 Cr (p.129)", approx(getval("hcltech", "revenue"), 130144.0) and get("hcltech", "revenue")[0]["pdf_page"] == 129)
check("Wipro revenue: 92809.3 Cr (p.25)", approx(getval("wipro", "revenue"), 92809.3) and get("wipro", "revenue")[0]["pdf_page"] == 25)
check("TechM revenue: 56815.4 Cr (p.22)", approx(getval("techm", "revenue"), 56815.4) and get("techm", "revenue")[0]["pdf_page"] == 22)

check("HCLTech operating_margin: 17.2% (p.428)", approx(getval("hcltech", "operating_margin"), 17.2))
check("Wipro operating_margin: 17.22% (p.26)", approx(getval("wipro", "operating_margin"), 17.22))
check("TechM operating_margin: 12.6% (p.22)", approx(getval("techm", "operating_margin"), 12.6))

check("HCLTech net_profit: 16642.0 Cr (p.83)", approx(getval("hcltech", "net_profit"), 16642.0))
check("Wipro net_profit: 13197.4 Cr (p.26)", approx(getval("wipro", "net_profit"), 13197.4))
check("TechM net_profit: 4810.9 Cr (p.22)", approx(getval("techm", "net_profit"), 4810.9))

check("HCLTech EPS Basic: 64.12 (p.114)", approx(getval("hcltech", "eps_basic"), 64.12))
check("Wipro EPS Basic: 12.60 (p.25)", approx(getval("wipro", "eps_basic"), 12.60))
check("TechM EPS Basic: 54.28 (p.253)", approx(getval("techm", "eps_basic"), 54.28))

check("HCLTech employees: 227181 (p.94)", approx(getval("hcltech", "total_employees"), 227181.0))
check("Wipro employees: 242156 (p.29)", approx(getval("wipro", "total_employees"), 242156.0))
check("TechM employees: null (unverified)", getval("techm", "total_employees") is None)

check("HCLTech attrition: 12.5% (p.94)", approx(getval("hcltech", "attrition_rate"), 12.5))
check("Wipro attrition: 15.0% (p.45)", approx(getval("wipro", "attrition_rate"), 15.0))
check("TechM attrition: null (unverified)", getval("techm", "attrition_rate") is None)

# 3. Deterministic calculations
print("\n3. Deterministic analytics")
hcl_rev = getval("hcltech", "revenue")
wipro_rev = getval("wipro", "revenue")
techm_rev = getval("techm", "revenue")
check("Revenue highest: HCLTech > Wipro > TechM", hcl_rev > wipro_rev > techm_rev)
check("Revenue abs diff HCLTech - Wipro = 37334.7 Cr", approx(hcl_rev - wipro_rev, 37334.7, abs_tol=0.1))
check("Revenue pct diff HCLTech vs TechM = +129.06%",
      approx(round(((hcl_rev - techm_rev) / techm_rev) * 100, 2), 129.06, abs_tol=0.05))

check("Revenue/employee HCLTech (INR Cr/emp)", approx(round(hcl_rev / 227181.0, 4), 0.5729))
check("Revenue/employee Wipro (INR Cr/emp)", approx(round(wipro_rev / 242156.0, 4), 0.3833))

wipro_pm = round((getval("wipro", "net_profit") / wipro_rev) * 100, 2)
techm_pm = round((getval("techm", "net_profit") / techm_rev) * 100, 2)
check("Wipro recalculated PAT margin ≈ 14.22%", approx(wipro_pm, 14.22, abs_tol=0.05))
check("TechM recalculated PAT margin ≈ 8.47%", approx(techm_pm, 8.47, abs_tol=0.05))

print("\n" + "=" * 55)
passed = sum(1 for s, _, _ in results if s == "PASS")
failed = sum(1 for s, _, _ in results if s == "FAIL")
print(f"Results: {passed}/{len(results)} passed  |  {failed} failed")
sys.exit(1 if failed else 0)
