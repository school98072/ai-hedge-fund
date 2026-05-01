"""
Live Market Data Provider — yfinance with intelligent caching.

Replaces the old hardcoded TICKERS_BASE with real-time quotes.
Uses a TTL cache so repeated requests within the window are instant,
while still refreshing frequently enough to keep prices current.
"""

import time
import threading
import logging
from datetime import datetime, timedelta
from typing import Optional

import yfinance as yf
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default tickers used in the dashboard
# ---------------------------------------------------------------------------
DEFAULT_TICKERS = ["AAPL"]

# Fallback data used when live providers are unavailable.
FALLBACK_QUOTES = {
    "AAPL": {"name": "Apple Inc.", "currency": "USD", "price": 198.45, "change": 2.34, "change_pct": 1.19},
    "MSFT": {"name": "Microsoft Corp.", "currency": "USD", "price": 425.12, "change": 3.67, "change_pct": 0.87},
    "NVDA": {"name": "NVIDIA Corp.", "currency": "USD", "price": 875.30, "change": 14.20, "change_pct": 1.65},
    "TSLA": {"name": "Tesla Inc.", "currency": "USD", "price": 178.80, "change": -1.75, "change_pct": -0.97},
    "GOOGL": {"name": "Alphabet Inc.", "currency": "USD", "price": 167.23, "change": 1.15, "change_pct": 0.69},
    "AMZN": {"name": "Amazon.com Inc.", "currency": "USD", "price": 186.50, "change": 2.05, "change_pct": 1.11},
    "META": {"name": "Meta Platforms Inc.", "currency": "USD", "price": 505.75, "change": 4.40, "change_pct": 0.88},
    "JPM": {"name": "JPMorgan Chase & Co.", "currency": "USD", "price": 198.30, "change": -0.85, "change_pct": -0.43},
}

# Fallback FX: multiply native currency amount by rate to get USD (1 NTD = 0.031 USD, etc.)
FALLBACK_FX = {
    "USD": 1.0,
    "NTD": 0.031,
    "TWD": 0.031,
    "HKD": 0.128,
    "JPY": 0.0064,
    "CNY": 0.138,
    "EUR": 1.08,
    "GBP": 1.27,
}

# Cache TTL in seconds — how often quotes refresh
QUOTE_CACHE_TTL = 15       # real-time quotes (fast_info)
SPARKLINE_CACHE_TTL = 300  # intraday sparkline (5-min bars over 1 day)
FX_CACHE_TTL = 300         # FX rates (5 minutes)


class _CacheEntry:
    """Simple TTL cache entry."""
    __slots__ = ("data", "expires_at")

    def __init__(self, data, ttl: float):
        self.data = data
        self.expires_at = time.monotonic() + ttl

    @property
    def is_valid(self) -> bool:
        return time.monotonic() < self.expires_at


class LiveMarketProvider:
    """
    Thread-safe, TTL-cached market data provider backed by yfinance.

    Usage::

        provider = LiveMarketProvider()
        market = provider.get_market()  # returns dict[ticker, {...}]
    """

    def __init__(self, tickers: list[str] | None = None):
        self._tickers = tickers or DEFAULT_TICKERS
        self._lock = threading.Lock()
        self._quote_cache: dict[str, _CacheEntry] = {}
        self._sparkline_cache: dict[str, _CacheEntry] = {}
        self._ticker_info_cache: dict[str, _CacheEntry] = {}  # company name cache (1hr)
        self._currency_cache: dict[str, _CacheEntry] = {}     # currency cache (1hr)
        self._fx_cache: _CacheEntry | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def _infer_currency_from_ticker(sym: str) -> str:
        s = (sym or "").upper()
        if s.endswith(".TW"):
            return "NTD"
        if s.endswith(".HK"):
            return "HKD"
        if s.endswith(".SS") or s.endswith(".SZ"):
            return "CNY"
        if s.endswith(".JP") or s.endswith(".T"):
            return "JPY"
        return "USD"

    def get_market(self, tickers: list[str] | None = None) -> dict:
        """
        Return live market data for each ticker:
        {
            "AAPL": {
                "name": "Apple Inc.",
                "price": 198.45,
                "change": 2.34,
                "change_pct": 1.19,
                "sparkline": [196.0, 196.5, ...]
            }, ...
        }
        """
        tickers = tickers or self._tickers
        result = {}

        # Batch-fetch quotes for tickers that need refreshing
        stale_tickers = [t for t in tickers if not self._is_quote_fresh(t)]
        if stale_tickers:
            self._batch_refresh_quotes(stale_tickers)

        for ticker in tickers:
            quote = self._get_cached_quote(ticker)
            sparkline = self._get_sparkline(ticker)
            if quote:
                result[ticker] = {
                    "name": quote.get("name", ticker),
                    "currency": quote.get("currency", "USD"),
                    "price": quote.get("price", 0),
                    "change": quote.get("change", 0),
                    "change_pct": quote.get("change_pct", 0),
                    "sparkline": sparkline,
                }
        return result

    def get_quote(self, ticker: str) -> dict | None:
        """Get a single ticker quote (cached)."""
        if not self._is_quote_fresh(ticker):
            self._batch_refresh_quotes([ticker])
        return self._get_cached_quote(ticker)

    def get_fallback_market(self, tickers: list[str] | None = None) -> dict:
        """Return deterministic fallback market data with sparkline placeholders."""
        tickers = tickers or self._tickers
        result = {}
        for ticker in tickers:
            base = FALLBACK_QUOTES.get(
                ticker,
                {
                    "name": ticker,
                    "currency": self._infer_currency_from_ticker(ticker),
                    "price": 100.0,
                    "change": 0.0,
                    "change_pct": 0.0,
                },
            )
            price = float(base["price"])
            # Simple synthetic sparkline near last price.
            sparkline = [round(price * ratio, 2) for ratio in (0.985, 0.99, 0.995, 1.0, 1.005, 1.01)]
            result[ticker] = {
                **base,
                "sparkline": sparkline,
            }
        return result

    def get_fallback_quote(self, ticker: str) -> dict:
        """Return deterministic fallback quote for a ticker."""
        base = FALLBACK_QUOTES.get(
            ticker,
            {
                "name": ticker,
                "currency": self._infer_currency_from_ticker(ticker),
                "price": 100.0,
                "change": 0.0,
                "change_pct": 0.0,
            },
        )
        if "currency" not in base:
            base = {**base, "currency": self._infer_currency_from_ticker(ticker)}
        return dict(base)

    def get_fx_rates(self) -> dict:
        """
        Return USD conversion multipliers: amount_native * rates[currency] -> USD.
        Cached 5 minutes. Merges live yfinance quotes with FALLBACK_FX on failure.
        """
        with self._lock:
            if self._fx_cache is not None and self._fx_cache.is_valid:
                return dict(self._fx_cache.data)

        rates = dict(FALLBACK_FX)
        source = "fallback"
        # yfinance pair -> (currency_code, mode): mode "direct" = USD per 1 unit foreign,
        # "inverse" = foreign per 1 USD (multiply amount by 1/price for USD)
        pairs = [
            ("EURUSD=X", [("EUR", "direct")]),
            ("GBPUSD=X", [("GBP", "direct")]),
            ("JPY=X", [("JPY", "inverse")]),
            ("HKD=X", [("HKD", "inverse")]),
            ("CNY=X", [("CNY", "inverse")]),
            ("TWD=X", [("NTD", "inverse"), ("TWD", "inverse")]),
        ]
        for symbol, targets in pairs:
            try:
                t = yf.Ticker(symbol)
                fi = t.fast_info
                price = float(fi.last_price) if fi.last_price else None
                if not price or price <= 0:
                    continue
                for ccy, mode in targets:
                    if mode == "direct":
                        rates[ccy] = round(price, 6)
                    else:
                        rates[ccy] = round(1.0 / price, 8)
                    source = "live"
            except Exception as e:
                logger.debug("FX fetch skip %s: %s", symbol, e)
                continue

        rates["USD"] = 1.0

        payload = {
            "rates": rates,
            "source": source,
            "as_of": datetime.utcnow().isoformat() + "Z",
        }
        with self._lock:
            self._fx_cache = _CacheEntry(payload, FX_CACHE_TTL)
        return dict(payload)

    # ------------------------------------------------------------------
    # Internal — Quote fetching
    # ------------------------------------------------------------------

    def _is_quote_fresh(self, ticker: str) -> bool:
        with self._lock:
            entry = self._quote_cache.get(ticker)
            return entry is not None and entry.is_valid

    def _get_cached_quote(self, ticker: str) -> dict | None:
        with self._lock:
            entry = self._quote_cache.get(ticker)
            return entry.data if entry else None

    def _batch_refresh_quotes(self, tickers: list[str]):
        """
        Fetch live quotes via yfinance fast_info for a batch of tickers.
        Uses Ticker objects individually for most up-to-date data.
        """
        for ticker in tickers:
            try:
                t = yf.Ticker(ticker)
                fi = t.fast_info

                price = float(fi.last_price) if fi.last_price else 0.0
                prev_close = float(fi.previous_close) if fi.previous_close else price
                change = round(price - prev_close, 2)
                change_pct = round((change / prev_close * 100) if prev_close else 0, 2)

                # Get company name and currency (cached longer)
                name = self._get_company_name(ticker, t)
                currency = self._get_currency(ticker, t)

                data = {
                    "name": name,
                    "currency": currency,
                    "price": round(price, 2),
                    "change": change,
                    "change_pct": change_pct,
                    "prev_close": round(prev_close, 2),
                    "market_cap": getattr(fi, 'market_cap', None),
                }

                with self._lock:
                    self._quote_cache[ticker] = _CacheEntry(data, QUOTE_CACHE_TTL)

            except Exception as e:
                logger.warning("Failed to fetch quote for %s: %s", ticker, e)
                # Keep stale data if available; only log the error
                continue

    def _get_company_name(self, ticker: str, yf_ticker: yf.Ticker = None) -> str:
        """Get company name, cached for 1 hour."""
        with self._lock:
            entry = self._ticker_info_cache.get(ticker)
            if entry and entry.is_valid:
                return entry.data

        try:
            t = yf_ticker or yf.Ticker(ticker)
            info = t.info
            name = info.get("shortName") or info.get("longName") or ticker
        except Exception:
            name = ticker

        with self._lock:
            self._ticker_info_cache[ticker] = _CacheEntry(name, 3600)
        return name

    def _get_currency(self, ticker: str, yf_ticker: yf.Ticker = None) -> str:
        """Get currency code (USD, TWD, etc.), cached for 1 hour."""
        with self._lock:
            entry = self._currency_cache.get(ticker)
            if entry and entry.is_valid:
                return entry.data

        try:
            t = yf_ticker or yf.Ticker(ticker)
            info = t.info
            currency = info.get("currency") or self._infer_currency_from_ticker(ticker)
            # Standardize TWD for Taiwan
            if currency == "TWD":
                currency = "NTD"
            # Map some common suffixes if info fails but we can infer
            if not info.get("currency"):
                currency = self._infer_currency_from_ticker(ticker)
        except Exception:
            currency = self._infer_currency_from_ticker(ticker)

        with self._lock:
            self._currency_cache[ticker] = _CacheEntry(currency, 3600)
        return currency

    # ------------------------------------------------------------------
    # Internal — Sparkline (intraday price series)
    # ------------------------------------------------------------------

    def _get_sparkline(self, ticker: str) -> list[float]:
        """
        Return intraday price series for sparkline chart.
        Uses 5-minute bars for the current trading day.
        Falls back to 1-day bars over 30 days if market is closed.
        """
        with self._lock:
            entry = self._sparkline_cache.get(ticker)
            if entry and entry.is_valid:
                return entry.data

        try:
            t = yf.Ticker(ticker)
            # Try intraday first (5-min bars, 1 day)
            df = t.history(period="1d", interval="5m")
            if df.empty or len(df) < 5:
                # Market probably closed — fall back to 30-day daily bars
                df = t.history(period="1mo", interval="1d")

            if not df.empty:
                prices = [round(float(p), 2) for p in df["Close"].dropna().tolist()]
            else:
                prices = []

        except Exception as e:
            logger.warning("Failed to fetch sparkline for %s: %s", ticker, e)
            prices = []

        with self._lock:
            self._sparkline_cache[ticker] = _CacheEntry(prices, SPARKLINE_CACHE_TTL)
        return prices

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def invalidate(self, ticker: str | None = None):
        """Force refresh on next call. Pass None to clear all."""
        with self._lock:
            if ticker:
                self._quote_cache.pop(ticker, None)
                self._sparkline_cache.pop(ticker, None)
            else:
                self._quote_cache.clear()
                self._sparkline_cache.clear()

    @property
    def tickers(self) -> list[str]:
        return list(self._tickers)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_provider: Optional[LiveMarketProvider] = None


def get_market_provider() -> LiveMarketProvider:
    """Get or create the global LiveMarketProvider singleton."""
    global _provider
    if _provider is None:
        _provider = LiveMarketProvider()
    return _provider
