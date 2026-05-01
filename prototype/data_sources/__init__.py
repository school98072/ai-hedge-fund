"""
Request-scoped market data providers for the prototype Analysis adapter.

- yfinance: no API key; data tagged as Yahoo Finance / yfinance.
- financialdatasets: uses src.tools.api (requires FINANCIAL_DATASETS_API_KEY).
"""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any


def get_provider_module(provider_id: str) -> ModuleType:
    pid = (provider_id or "yfinance").strip().lower()
    if pid in ("yfinance", "yahoo", "yahoo_finance"):
        return importlib.import_module("prototype.data_sources.yfinance_api")
    if pid in ("financialdatasets", "fd", "financial_datasets"):
        return importlib.import_module("src.tools.api")
    return importlib.import_module("prototype.data_sources.yfinance_api")


def normalize_provider_id(provider_id: str | None) -> str:
    pid = (provider_id or "yfinance").strip().lower()
    if pid in ("financialdatasets", "fd", "financial_datasets"):
        return "financialdatasets"
    return "yfinance"


def data_sources_catalog() -> list[dict[str, Any]]:
    return [
        {
            "id": "yfinance",
            "label": "Yahoo Finance",
            "needs_key": False,
            "coverage": ["prices", "financials", "news", "insiders", "market_cap"],
        },
        {
            "id": "financialdatasets",
            "label": "FinancialDatasets.ai",
            "needs_key": True,
            "coverage": [
                "prices",
                "financial_metrics",
                "line_items",
                "news",
                "insiders",
                "market_cap",
                "all_line_items",
            ],
        },
    ]
