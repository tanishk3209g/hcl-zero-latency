"""Deterministic financial analytics package."""

from .financial import FinancialAnalyticsImpl


def get_analytics() -> FinancialAnalyticsImpl:
    """Factory wired by backend/app/api/services.py."""
    from ..api import services

    return FinancialAnalyticsImpl(
        metrics_loader=services.load_metrics_file,
        fiscal_year_state=services.fiscal_year_state,
    )


__all__ = ["FinancialAnalyticsImpl", "get_analytics"]
