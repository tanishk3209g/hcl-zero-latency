"""Runtime configuration and filesystem locations (repo-root relative)."""
import os
from pathlib import Path

try:  # optional: load .env if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
REPORTS_DIR = DATA_DIR / "reports"
PROCESSED_DIR = DATA_DIR / "processed"
METRICS_DIR = DATA_DIR / "metrics"
LOG_DIR = ROOT / "logs"

DEFAULT_PDF_FILENAMES = {
    "techm": "techm_fy26.pdf",
    "hcltech": "hcltech_fy26.pdf",
    "wipro": "wipro_fy26.pdf",
}


def _flag(name: str) -> bool:
    return os.getenv(name, "0").strip().lower() in {"1", "true", "yes", "on"}


# MOCK_MODE=1  -> serve obviously fake fixtures so the frontend can be built before real data exists.
MOCK_MODE = _flag("MOCK_MODE")
# STRICT_CITATIONS=1 -> drop citations whose excerpt is not found on the cited page (default: only report).
STRICT_CITATIONS = _flag("STRICT_CITATIONS")
