"""
yfinance-backed drop-in for src.tools.api functions used by prototype/agents_adapter.

All returned rows include provenance via model fields where applicable (CompanyNews.source)
or via caller attaching metrics['_source'] in the adapter. This module sets DATA_SOURCE_ID.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Any

import pandas as pd
import yfinance as yf

from src.data.models import (
    CompanyNews,
    FinancialMetrics,
    InsiderTrade,
    LineItem,
    Price,
)

logger = logging.getLogger(__name__)

DATA_SOURCE_ID = "yfinance"

# Simple in-process TTL cache (per-process, not cross-request durable)
_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}
_TTL_PRICES = 120.0
_TTL_METRICS = 300.0
_TTL_NEWS = 180.0
_TTL_INSIDER = 300.0


def _cache_get(key: str) -> Any | None:
    with _cache_lock:
        ent = _cache.get(key)
        if not ent:
            return None
        exp, val = ent
        if time.monotonic() > exp:
            del _cache[key]
            return None
        return val


def _cache_set(key: str, val: Any, ttl: float) -> None:
    with _cache_lock:
        _cache[key] = (time.monotonic() + ttl, val)


def _safe_float(x: Any) -> float | None:
    try:
        if x is None or (isinstance(x, float) and pd.isna(x)):
            return None
        return float(x)
    except (TypeError, ValueError):
        return None


def get_prices(ticker: str, start_date: str, end_date: str, api_key: str | None = None) -> list[Price]:
    _ = api_key  # yfinance does not use FinancialDatasets key
    ck = f"prices:{ticker}:{start_date}:{end_date}"
    hit = _cache_get(ck)
    if hit is not None:
        return hit
    out: list[Price] = []
    try:
        hist = yf.Ticker(ticker).history(start=start_date, end=end_date, auto_adjust=True, interval="1d")
        if hist is None or hist.empty:
            _cache_set(ck, out, _TTL_PRICES)
            return out
        for idx, row in hist.iterrows():
            ts = idx.isoformat() if hasattr(idx, "isoformat") else str(idx)
            out.append(
                Price(
                    open=float(row["Open"]),
                    close=float(row["Close"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    volume=int(row["Volume"]) if pd.notna(row["Volume"]) else 0,
                    time=ts.split("T")[0],
                )
            )
    except Exception as e:
        logger.warning("yfinance get_prices %s: %s", ticker, e)
    _cache_set(ck, out, _TTL_PRICES)
    return out


def prices_to_df(prices: list[Price]) -> pd.DataFrame:
    """Same contract as src.tools.api.prices_to_df."""
    df = pd.DataFrame([p.model_dump() for p in prices])
    if df.empty:
        return df
    df["Date"] = pd.to_datetime(df["time"])
    df.set_index("Date", inplace=True)
    for col in ["open", "close", "high", "low", "volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df.sort_index(inplace=True)
    return df


def get_price_data(ticker: str, start_date: str, end_date: str, api_key: str | None = None) -> pd.DataFrame:
    return prices_to_df(get_prices(ticker, start_date, end_date, api_key=api_key))


def _row_lookup(df: pd.DataFrame | None, col: Any, candidates: list[str]) -> float | None:
    if df is None or df.empty or col not in df.columns:
        return None
    for name in candidates:
        if name in df.index:
            return _safe_float(df.loc[name, col])
        # Some tickers use Title Case variants
        for idx in df.index:
            if str(idx).lower() == name.lower():
                return _safe_float(df.loc[idx, col])
    return None


# Requested line-item field -> (statement, candidate row labels)
LINE_ITEM_ROWS: dict[str, tuple[str, list[str]]] = {
    "revenue": ("income", ["Total Revenue", "Operating Revenue", "Revenue"]),
    "net_income": ("income", ["Net Income", "Net Income Common Stockholders"]),
    "operating_income": ("income", ["Operating Income", "Operating Income Loss"]),
    "gross_profit": ("income", ["Gross Profit"]),
    "ebit": ("income", ["EBIT", "Ebit"]),
    "ebitda": ("income", ["EBITDA", "Ebitda"]),
    "free_cash_flow": ("cashflow", ["Free Cash Flow"]),
    "operating_cash_flow": ("cashflow", ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]),
    "capital_expenditure": ("cashflow", ["Capital Expenditure", "Capital Expenditures", "Purchase Of PPE"]),
    "depreciation_and_amortization": ("cashflow", ["Depreciation And Amortization", "Reconciled Depreciation"]),
    "cash_and_equivalents": ("balance", ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
    "total_debt": ("balance", ["Total Debt"]),
    "total_assets": ("balance", ["Total Assets"]),
    "total_liabilities": ("balance", ["Total Liabilities Net Minority Interest", "Total Liabilities"]),
    "shareholders_equity": ("balance", ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"]),
    "current_assets": ("balance", ["Current Assets"]),
    "current_liabilities": ("balance", ["Current Liabilities"]),
    "outstanding_shares": ("balance", ["Ordinary Shares Number", "Share Issued", "Common Stock Shares Outstanding"]),
    "inventory": ("balance", ["Inventory"]),
    "goodwill_and_intangible_assets": ("balance", ["Goodwill And Other Intangible Assets", "Goodwill", "Intangible Assets"]),
    "research_and_development": ("income", ["Research And Development", "Research Development"]),
    "operating_expense": ("income", ["Operating Expense", "Total Operating Expenses As Reported"]),
    "interest_expense": ("income", ["Interest Expense", "Interest Expense Non Operating"]),
    "dividends_and_other_cash_distributions": ("cashflow", ["Cash Dividends Paid", "Common Stock Dividend Paid"]),
    "issuance_or_purchase_of_equity_shares": ("cashflow", ["Common Stock Issuance", "Issuance Of Capital Stock", "Net Issuance Payments Of Debt"]),
}


def _enrich_line_item_row(row_data: dict[str, Any], info: dict[str, Any]) -> None:
    """Fill ratio fields and EPS from yfinance info / simple ratios (all sourced from same yfinance pull)."""
    def g(a: float | None, b: float | None) -> float | None:
        if a is None or b in (None, 0):
            return None
        return float(a) / float(b)

    rev = row_data.get("revenue")
    gp = row_data.get("gross_profit")
    oi = row_data.get("operating_income")
    ni = row_data.get("net_income")
    ta = row_data.get("total_assets")
    td = row_data.get("total_debt")
    eq = row_data.get("shareholders_equity")
    sh = row_data.get("outstanding_shares")

    if row_data.get("gross_margin") is None:
        row_data["gross_margin"] = g(gp, rev)
    if row_data.get("operating_margin") is None:
        row_data["operating_margin"] = g(oi, rev)
    if row_data.get("debt_to_equity") is None:
        row_data["debt_to_equity"] = g(td, eq)
    if row_data.get("return_on_equity") is None:
        row_data["return_on_equity"] = g(ni, eq)
    if row_data.get("return_on_assets") is None:
        row_data["return_on_assets"] = g(ni, ta)
    if row_data.get("return_on_invested_capital") is None:
        row_data["return_on_invested_capital"] = _safe_float(info.get("returnOnCapital"))
    if row_data.get("book_value_per_share") is None and eq and sh:
        row_data["book_value_per_share"] = float(eq) / float(sh)
    if row_data.get("earnings_per_share") is None:
        row_data["earnings_per_share"] = _safe_float(info.get("trailingEps")) or _safe_float(info.get("forwardEps"))


def _financial_frames(ticker: str) -> tuple[pd.DataFrame | None, pd.DataFrame | None, pd.DataFrame | None]:
    t = yf.Ticker(ticker)
    inc = getattr(t, "income_stmt", None)
    if inc is None or (isinstance(inc, pd.DataFrame) and inc.empty):
        fin = getattr(t, "financials", None)
        if fin is not None and isinstance(fin, pd.DataFrame) and not fin.empty:
            inc = fin
    bal = getattr(t, "balance_sheet", None)
    cf = getattr(t, "cashflow", None)
    return inc, bal, cf


def search_line_items(
    ticker: str,
    line_items: list[str],
    end_date: str,
    period: str = "ttm",
    limit: int = 10,
    api_key: str | None = None,
) -> list[LineItem]:
    _ = api_key
    ck = f"li:{ticker}:{','.join(sorted(line_items))}:{end_date}:{period}:{limit}"
    hit = _cache_get(ck)
    if hit is not None:
        return hit

    inc, bal, cf = _financial_frames(ticker)
    frames = {"income": inc, "balance": bal, "cashflow": cf}

    # Pick columns (newest first) up to limit
    ref_df = inc if inc is not None and not inc.empty else (bal if bal is not None and not bal.empty else cf)
    if ref_df is None or ref_df.empty:
        _cache_set(ck, [], _TTL_METRICS)
        return []

    cols = list(ref_df.columns)[:limit]
    currency = "USD"
    info_dict: dict[str, Any] = {}
    try:
        info_obj = yf.Ticker(ticker).fast_info
        cur = getattr(info_obj, "currency", None) or "USD"
        currency = str(cur) if cur else "USD"
    except Exception:
        pass
    try:
        info_dict = yf.Ticker(ticker).info or {}
    except Exception:
        info_dict = {}

    results: list[LineItem] = []
    for col in cols:
        rp = col.date().isoformat() if hasattr(col, "date") else str(col).split("T")[0]
        row_data: dict[str, Any] = {
            "ticker": ticker,
            "report_period": rp,
            "period": period,
            "currency": currency,
        }
        missing: list[str] = []
        for key in line_items:
            spec = LINE_ITEM_ROWS.get(key)
            if not spec:
                row_data[key] = None
                missing.append(key)
                continue
            stmt, names = spec
            df = frames.get(stmt)
            v = _row_lookup(df, col, names) if df is not None else None
            row_data[key] = v
            if v is None:
                missing.append(key)
        _enrich_line_item_row(row_data, info_dict)
        still_missing = [k for k in line_items if row_data.get(k) is None and not k.startswith("_")]
        if still_missing:
            row_data["_yfinance_unavailable_fields"] = still_missing
        row_data["_source"] = DATA_SOURCE_ID
        results.append(LineItem(**row_data))

    _cache_set(ck, results, _TTL_METRICS)
    return results


def get_financial_metrics(
    ticker: str,
    end_date: str,
    period: str = "ttm",
    limit: int = 10,
    api_key: str | None = None,
) -> list[FinancialMetrics]:
    _ = api_key
    ck = f"fm:{ticker}:{end_date}:{period}"
    hit = _cache_get(ck)
    if hit is not None:
        return hit

    t = yf.Ticker(ticker)
    info: dict[str, Any] = {}
    try:
        info = t.info or {}
    except Exception as e:
        logger.warning("yfinance info %s: %s", ticker, e)

    def gv(*keys: str) -> float | None:
        for k in keys:
            if k in info and info[k] is not None:
                return _safe_float(info[k])
        return None

    report_period = end_date
    currency = str(info.get("currency") or "USD")

    fm = FinancialMetrics(
        ticker=ticker,
        report_period=report_period,
        period=period,
        currency=currency,
        market_cap=gv("marketCap"),
        enterprise_value=gv("enterpriseValue"),
        price_to_earnings_ratio=gv("trailingPE", "forwardPE"),
        price_to_book_ratio=gv("priceToBook"),
        price_to_sales_ratio=gv("priceToSalesTrailing12Months"),
        enterprise_value_to_ebitda_ratio=gv("enterpriseToEbitda"),
        enterprise_value_to_revenue_ratio=gv("enterpriseToRevenue"),
        free_cash_flow_yield=gv("freeCashflowYield"),
        peg_ratio=gv("pegRatio"),
        gross_margin=gv("grossMargins"),
        operating_margin=gv("operatingMargins"),
        net_margin=gv("profitMargins"),
        return_on_equity=gv("returnOnEquity"),
        return_on_assets=gv("returnOnAssets"),
        return_on_invested_capital=gv("returnOnCapital"),
        asset_turnover=gv("assetTurnover"),
        inventory_turnover=None,
        receivables_turnover=None,
        days_sales_outstanding=None,
        operating_cycle=None,
        working_capital_turnover=None,
        current_ratio=gv("currentRatio"),
        quick_ratio=gv("quickRatio"),
        cash_ratio=None,
        operating_cash_flow_ratio=None,
        debt_to_equity=gv("debtToEquity"),
        debt_to_assets=gv("debtToEquity"),  # yfinance rarely exposes debtToAssets directly
        interest_coverage=gv("interestCoverage"),
        revenue_growth=gv("revenueGrowth"),
        earnings_growth=gv("earningsGrowth"),
        book_value_growth=None,
        earnings_per_share_growth=None,
        free_cash_flow_growth=None,
        operating_income_growth=None,
        ebitda_growth=None,
        payout_ratio=gv("payoutRatio"),
        earnings_per_share=gv("trailingEps", "forwardEps"),
        book_value_per_share=gv("bookValue"),
        free_cash_flow_per_share=None,
    )
    out = [fm]
    _cache_set(ck, out, _TTL_METRICS)
    return out


def get_market_cap(ticker: str, end_date: str, api_key: str | None = None) -> float | None:
    _ = api_key
    ck = f"mcap:{ticker}"
    hit = _cache_get(ck)
    if hit is not None:
        return float(hit) if hit is not None else None
    try:
        mc = yf.Ticker(ticker).fast_info.get("market_cap")
        v = _safe_float(mc)
        _cache_set(ck, v, _TTL_METRICS)
        return v
    except Exception as e:
        logger.warning("yfinance market_cap %s: %s", ticker, e)
        _cache_set(ck, None, _TTL_METRICS)
        return None


def get_insider_trades(
    ticker: str,
    end_date: str,
    start_date: str | None = None,
    limit: int = 1000,
    api_key: str | None = None,
) -> list[InsiderTrade]:
    _ = api_key
    ck = f"ins:{ticker}:{start_date}:{end_date}:{limit}"
    hit = _cache_get(ck)
    if hit is not None:
        return hit

    out: list[InsiderTrade] = []
    try:
        df = yf.Ticker(ticker).insider_transactions
        if df is None or df.empty:
            _cache_set(ck, out, _TTL_INSIDER)
            return out
        df = df.copy()
        # Normalize date column names across yfinance versions
        date_col = None
        for c in ("Start Date", "Transaction Date", "startDate", "Date"):
            if c in df.columns:
                date_col = c
                break
        if date_col:
            df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
            end_dt = pd.to_datetime(end_date)
            df = df[df[date_col] <= end_dt]
            if start_date:
                df = df[df[date_col] >= pd.to_datetime(start_date)]
        df = df.head(limit)
        for _, row in df.iterrows():
            shares = _safe_float(row.get("Shares"))
            val = _safe_float(row.get("Value"))
            price = (val / shares) if (val is not None and shares not in (None, 0)) else None
            txn_date = None
            if date_col and pd.notna(row.get(date_col)):
                txn_date = str(row[date_col]).split(" ")[0]
            out.append(
                InsiderTrade(
                    ticker=ticker,
                    issuer=ticker,
                    name=str(row.get("Insider") or row.get("Name") or "") or None,
                    title=str(row.get("Position") or row.get("Title") or "") or None,
                    is_board_director=None,
                    transaction_date=txn_date,
                    transaction_shares=shares,
                    transaction_price_per_share=price,
                    transaction_value=val,
                    shares_owned_before_transaction=None,
                    shares_owned_after_transaction=None,
                    security_title=str(row.get("Text") or "")[:200] or None,
                    filing_date=txn_date or end_date,
                )
            )
    except Exception as e:
        logger.warning("yfinance insider %s: %s", ticker, e)
    _cache_set(ck, out, _TTL_INSIDER)
    return out


def get_company_news(
    ticker: str,
    end_date: str,
    start_date: str | None = None,
    limit: int = 1000,
    api_key: str | None = None,
) -> list[CompanyNews]:
    _ = api_key
    ck = f"news:{ticker}:{start_date}:{end_date}:{limit}"
    hit = _cache_get(ck)
    if hit is not None:
        return hit

    out: list[CompanyNews] = []
    try:
        raw = yf.Ticker(ticker).news or []
        end_dt = pd.to_datetime(end_date)
        start_dt = pd.to_datetime(start_date) if start_date else None
        for item in raw[: limit * 2]:
            title = str(item.get("title") or "")
            pub = item.get("publisher") or item.get("providerDisplayName") or "Yahoo Finance"
            link = str(item.get("link") or "")
            ts = item.get("providerPublishTime") or item.get("pubDate")
            if ts is None:
                continue
            dt = pd.to_datetime(ts, unit="s", errors="coerce") if isinstance(ts, (int, float)) else pd.to_datetime(ts, errors="coerce")
            if pd.isna(dt) or dt > end_dt:
                continue
            if start_dt is not None and dt < start_dt:
                continue
            out.append(
                CompanyNews(
                    ticker=ticker,
                    title=title[:500],
                    author=None,
                    source=f"{pub} ({DATA_SOURCE_ID})",
                    date=str(dt.date()),
                    url=link[:2000],
                    sentiment=None,
                )
            )
            if len(out) >= limit:
                break
    except Exception as e:
        logger.warning("yfinance news %s: %s", ticker, e)
    _cache_set(ck, out, _TTL_NEWS)
    return out
