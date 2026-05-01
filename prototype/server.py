"""
AI Hedge Fund — Prototype Backend
FastAPI server with live yfinance market data and SSE streaming analysis.
"""

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import json
import asyncio
import random
import logging
import re
import requests
from datetime import datetime, timedelta
from pathlib import Path
from prototype.market_data import DEFAULT_TICKERS, FALLBACK_QUOTES, get_market_provider
from prototype import agents_adapter as _agents_adapter
from prototype.data_sources import data_sources_catalog, normalize_provider_id

logger = logging.getLogger(__name__)


class _ScrubSecretsInLogFilter(logging.Filter):
    """Redact session API keys if they ever appear in log messages."""

    _pat = re.compile(
        r'("(?:provider_api_key|api_key)"\s*:\s*")([^"\\]*(?:\\.[^"\\]*)*)(")',
        re.IGNORECASE,
    )

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        if "provider_api_key" not in msg.lower() and "data_source" not in msg.lower() and "api_key" not in msg.lower():
            return True
        if self._pat.search(msg):
            record.msg = self._pat.sub(r'\1[REDACTED]\3', str(record.msg))
            record.args = ()
        return True


for _log_name in ("uvicorn.access", "uvicorn.error", "uvicorn.asgi"):
    logging.getLogger(_log_name).addFilter(_ScrubSecretsInLogFilter())

app = FastAPI(title="AI Hedge Fund Prototype")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Agent metadata (mirrors the real src/agents/)
# ---------------------------------------------------------------------------
AGENTS = [
    {
        "id": "warren_buffett", "name": "Warren Buffett", "title": "Oracle of Omaha", "strategy": "Seeks wonderful companies at a fair price with durable competitive advantages", "category": "guru", "icon": "🏛️",
        "reasoning": "Focuses on long-term value, assessing economic moats, return on equity, and management integrity. Evaluates if the company has a durable competitive advantage.",
        "model": "Llama 3 70B (Fine-tuned on 50+ years of Berkshire Hathaway letters)",
        "data_sources": ["10-K & 10-Q SEC Filings", "Historical Financial Statements", "Corporate Governance Reports"]
    },
    {
        "id": "charlie_munger", "name": "Charlie Munger", "title": "The Rational Thinker", "strategy": "Only buys wonderful businesses at fair prices using multi-disciplinary mental models", "category": "guru", "icon": "🧠",
        "reasoning": "Applies a lattice-work of mental models (microeconomics, psychology, mathematics) to invert problems and identify structural flaws.",
        "model": "GPT-4o (Optimized for multi-step logical deduction and behavioral economics)",
        "data_sources": ["Behavioral Market Indicators", "Macro-economic Data", "Competitor Analysis Reports"]
    },
    {
        "id": "ben_graham", "name": "Ben Graham", "title": "Father of Value Investing", "strategy": "Hunts for hidden gems trading below intrinsic value with a margin of safety", "category": "guru", "icon": "📚",
        "reasoning": "Strict quantitative analysis focusing on Net Current Asset Value (NCAV) and low P/E or P/B ratios to ensure a wide margin of safety.",
        "model": "Claude 3.5 Sonnet (Trained on classic fundamental analysis)",
        "data_sources": ["Balance Sheets", "Income Statements", "S&P Compustat Data"]
    },
    {
        "id": "michael_burry", "name": "Michael Burry", "title": "The Big Short", "strategy": "Contrarian deep-value investor who identifies market dislocations", "category": "guru", "icon": "🔍",
        "reasoning": "Deep dives into obscure SEC filings and credit derivatives to find mispriced risks and contrarian deep-value opportunities.",
        "model": "Proprietary Deep Value Anomaly Detection Network",
        "data_sources": ["Credit Default Swap Spreads", "Mortgage-Backed Securities Data", "Footnotes in SEC Filings"]
    },
    {
        "id": "cathie_wood", "name": "Cathie Wood", "title": "Queen of Growth", "strategy": "Believes in the power of disruptive innovation and exponential growth", "category": "guru", "icon": "🚀",
        "reasoning": "Projects exponential growth curves by analyzing Wright's Law and identifying transformative technologies capturing massive market share.",
        "model": "Custom Tech-Trend Forecaster Transformer",
        "data_sources": ["Patent Databases", "Venture Capital Flows", "Scientific Papers (arXiv)"]
    },
    {
        "id": "peter_lynch", "name": "Peter Lynch", "title": "Ten-Bagger Hunter", "strategy": "Practical investor seeking ten-baggers in everyday businesses", "category": "guru", "icon": "🎯",
        "reasoning": "Looks for 'buy what you know' consumer trends combined with solid PEG ratios and low institutional ownership.",
        "model": "Gemini 1.5 Pro (Configured for consumer trend analysis)",
        "data_sources": ["Consumer Search Trends", "Retail Foot Traffic Data", "PEG Ratio Screeners"]
    },
    {
        "id": "phil_fisher", "name": "Phil Fisher", "title": "Scuttlebutt Master", "strategy": "Meticulous growth investor using deep qualitative research", "category": "guru", "icon": "🔬",
        "reasoning": "Executes 'Scuttlebutt' methodology by synthesizing unstructured qualitative data from customers, suppliers, and competitors.",
        "model": "NLP-based Scuttlebutt Synthesizer (Entity-relationship extraction)",
        "data_sources": ["Glassdoor Reviews", "Supplier/Vendor Interviews", "Earnings Call Transcripts"]
    },
    {
        "id": "stanley_druckenmiller", "name": "Stanley Druckenmiller", "title": "Macro Legend", "strategy": "Hunts for asymmetric macro opportunities with growth potential", "category": "guru", "icon": "🌍",
        "reasoning": "Combines top-down macroeconomic analysis with liquidity metrics to identify catalysts for massive directional market moves.",
        "model": "Macro-Economic Time-Series Transformer (METT)",
        "data_sources": ["Central Bank Liquidity Data", "Interest Rate Yield Curves", "Global FX & Commodity Markets"]
    },
    {
        "id": "bill_ackman", "name": "Bill Ackman", "title": "Activist Investor", "strategy": "Takes bold concentrated positions and pushes for corporate change", "category": "guru", "icon": "⚡",
        "reasoning": "Identifies fundamentally strong companies with correctable operational flaws, modeling scenarios for activist intervention.",
        "model": "Corporate Event Driven LLM Agent",
        "data_sources": ["Proxy Statements (DEF 14A)", "Institutional Ownership Data (13F)", "Corporate Restructuring News"]
    },
    {
        "id": "nassim_taleb", "name": "Nassim Taleb", "title": "Black Swan Analyst", "strategy": "Focuses on tail risk, antifragility, and asymmetric payoff structures", "category": "guru", "icon": "🦢",
        "reasoning": "Scans for fragility in highly leveraged, complex systems and seeks investments with limited downside but unbounded upside.",
        "model": "Extreme Value Theory (EVT) Monte Carlo Engine",
        "data_sources": ["Options Skew & Volatility Surfaces", "Systemic Risk Indicators", "Leverage/Debt Ratios"]
    },
    {
        "id": "aswath_damodaran", "name": "Aswath Damodaran", "title": "Dean of Valuation", "strategy": "Bridges storytelling and rigorous numerical valuation", "category": "guru", "icon": "📐",
        "reasoning": "Constructs dynamic, story-driven Discounted Cash Flow (DCF) models adjusting for country risk and implied equity risk premiums.",
        "model": "Automated DCF & Stochastic Valuation Agent",
        "data_sources": ["Cost of Capital (WACC) Datasets", "Implied Equity Risk Premiums", "Global Macro Metrics"]
    },
    {
        "id": "mohnish_pabrai", "name": "Mohnish Pabrai", "title": "Dhandho Investor", "strategy": "Seeks low-risk, high-uncertainty opportunities with asymmetric upside", "category": "guru", "icon": "💎",
        "reasoning": "Applies the 'Heads I win, tails I don't lose much' Dhandho framework, looking for distressed pricing but robust underlying economics.",
        "model": "Distressed Asset Pricing Model (DAPM)",
        "data_sources": ["Bankruptcy Court Filings", "Distressed Debt Markets", "Value Screeners"]
    },
    {
        "id": "rakesh_jhunjhunwala", "name": "Rakesh Jhunjhunwala", "title": "The Big Bull", "strategy": "Growth at reasonable price with a keen eye on India and emerging markets", "category": "guru", "icon": "🐂",
        "reasoning": "Combines cyclical macro-economic trend spotting with long-term structural growth stories in emerging markets.",
        "model": "Emerging Markets Growth-at-Reasonable-Price (GARP) Engine",
        "data_sources": ["Emerging Market GDP Data", "Demographic Consumption Trends", "Local Exchange Filings"]
    },
    {
        "id": "fundamentals", "name": "Fundamentals Agent", "title": "Financial Analyst", "strategy": "Analyzes financial statements, ratios, and earnings quality", "category": "quant", "icon": "📊",
        "reasoning": "Systematically calculates liquidity, solvency, and profitability ratios. Flags accounting anomalies using Beneish M-Score.",
        "model": "XGBoost Ensembles & Financial BERT (FinBERT)",
        "data_sources": ["SEC EDGAR API", "XBRL Financial Data", "FactSet/Bloomberg Terminals"]
    },
    {
        "id": "technicals", "name": "Technicals Agent", "title": "Chart Analyst", "strategy": "Evaluates technical indicators, trends, and price patterns", "category": "quant", "icon": "📈",
        "reasoning": "Analyzes price-volume action using moving averages, momentum oscillators, and algorithmic pattern recognition.",
        "model": "Convolutional Neural Network (CNN) for Chart Patterns",
        "data_sources": ["High-Frequency Tick Data", "OHLCV Candlesticks", "Dark Pool Volume"]
    },
    {
        "id": "valuation", "name": "Valuation Agent", "title": "DCF Specialist", "strategy": "Calculates intrinsic value using discounted cash flow models", "category": "quant", "icon": "🧮",
        "reasoning": "Performs sensitivity analysis across multiple WACC and terminal growth rate scenarios to determine intrinsic value ranges.",
        "model": "Algorithmic DCF Engine with Monte Carlo Scenario Generation",
        "data_sources": ["Analyst Consensus Estimates", "Treasury Yield Rates", "Historical Cash Flow Data"]
    },
    {
        "id": "sentiment", "name": "Sentiment Agent", "title": "Market Pulse", "strategy": "Analyzes news sentiment, social media, and insider activity", "category": "quant", "icon": "📰",
        "reasoning": "Aggregates and scores text data from global news and social media to gauge public sentiment, while tracking insider activity.",
        "model": "RoBERTa based Sentiment Classifier & LLM Emotion Detector",
        "data_sources": ["Twitter/X Firehose", "Financial News APIs", "Form 4 Insider Trading Filings"]
    },
    {
        "id": "risk_manager", "name": "Risk Manager", "title": "Risk Controller", "strategy": "Evaluates portfolio risk, sets position limits, and manages exposure", "category": "mgmt", "icon": "🛡️",
        "reasoning": "Calculates Value at Risk (VaR), portfolio beta, and sector correlations to ensure the overall portfolio stays within limits.",
        "model": "Quantitative Risk Engine (GARCH models & Copulas)",
        "data_sources": ["VIX & Options Implied Volatility", "Cross-Asset Correlation Matrices", "Macro Stress-Test Scenarios"]
    },
    {
        "id": "portfolio_manager", "name": "Portfolio Manager", "title": "Decision Maker", "strategy": "Synthesizes all signals to generate final trading orders", "category": "mgmt", "icon": "👔",
        "reasoning": "Acts as the meta-agent, weighing conflicting signals from all other agents based on historical accuracy and market regime.",
        "model": "Reinforcement Learning (RL) Meta-Policy & Deep Q-Network",
        "data_sources": ["Internal Agent Signals", "Current Portfolio Holdings", "Available Margin/Cash"]
    }
]

# ---------------------------------------------------------------------------
# Live market data provider (yfinance with TTL caching)
# ---------------------------------------------------------------------------
_market_provider = get_market_provider()

# Per-agent reasoning templates (shortened for variety)
BULLISH_REASONS = [
    "Strong revenue growth with expanding margins and durable competitive moat.",
    "Excellent management quality, robust free cash flow generation, and fortress balance sheet.",
    "Disruptive innovation pipeline with significant total addressable market expansion.",
    "Technical breakout above key resistance with increasing volume confirmation.",
    "Compelling risk/reward at current valuations with multiple catalysts ahead.",
    "Insider buying activity and positive earnings revisions signal upside momentum.",
]
BEARISH_REASONS = [
    "Valuation stretched beyond intrinsic value estimates — margin of safety is insufficient.",
    "Deteriorating fundamentals: declining margins, rising debt, and slowing growth.",
    "Negative sentiment shift with increasing short interest and analyst downgrades.",
    "Technical breakdown below support with bearish divergence on momentum oscillators.",
    "Competitive pressures intensifying with market share erosion in core segments.",
    "Macro headwinds and rising rates create significant multiple compression risk.",
]
NEUTRAL_REASONS = [
    "Fair value estimates align with current pricing — no actionable edge identified.",
    "Mixed signals across fundamental, technical, and sentiment dimensions.",
    "Balanced risk/reward profile — prefer to wait for clearer catalysts.",
    "Range-bound price action with no dominant trend — patience warranted.",
]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.middleware("http")
async def no_cache_static(request: Request, call_next):
    """Disable caching for static assets during development."""
    response = await call_next(request)
    if request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@app.get("/", response_class=HTMLResponse)
async def root():
    html = (static_dir / "index.html").read_text()
    # Cache-bust static assets so browser always gets latest JS/CSS
    import time as _time
    cache_buster = str(int(_time.time()))
    html = html.replace('app.js"', f'app.js?v={cache_buster}"')
    html = html.replace('style.css"', f'style.css?v={cache_buster}"')
    return html


@app.get("/api/agents")
async def get_agents():
    return AGENTS


@app.get("/api/market")
async def get_market():
    """Return live market data via yfinance (cached 15s)."""
    try:
        market = _market_provider.get_market()
        if market:
            return market
        logger.warning("Live market provider returned empty result, using fallback market data")
        return _market_provider.get_fallback_market()
    except Exception as e:
        logger.error("Failed to fetch live market data: %s", e)
        return _market_provider.get_fallback_market()


@app.get("/api/fx")
async def get_fx():
    """USD conversion multipliers for portfolio (cached 5 min)."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _market_provider.get_fx_rates)


@app.get("/api/portfolio")
async def get_portfolio():
    return {
        "total_value": 1_000_000,
        "cash": 247_850,
        "invested": 752_150,
        "day_pnl": 8_234,
        "total_return_pct": 12.5,
        "positions": [
            {"ticker": "AAPL", "shares": 500, "currency": "USD", "avg_cost": 185.00, "current": 198.45, "pnl": 6725, "weight": 13.2},
        ],
        "metrics": {
            "sharpe_ratio": 1.85,
            "max_drawdown": -8.3,
            "win_rate": 68.5,
            "beta": 1.12,
            "alpha": 3.4,
            "volatility": 14.2,
        },
        # Detailed breakdown for Win Rate calculation popup
        "win_rate_detail": {
            "total_trades": 200,
            "winning_trades": 137,
            "losing_trades": 63,
            "win_rate": 68.5,
            "recent_trades": [
                {"ticker": "AAPL", "entry": 182.30, "exit": 198.45, "pnl_pct": 8.86, "result": "win"},
                {"ticker": "TSLA", "entry": 265.00, "exit": 248.10, "pnl_pct": -6.38, "result": "loss"},
                {"ticker": "NVDA", "entry": 790.50, "exit": 875.30, "pnl_pct": 10.73, "result": "win"},
                {"ticker": "MSFT", "entry": 405.20, "exit": 425.12, "pnl_pct": 4.92, "result": "win"},
                {"ticker": "GOOGL", "entry": 155.80, "exit": 167.23, "pnl_pct": 7.34, "result": "win"},
                {"ticker": "META", "entry": 520.00, "exit": 505.75, "pnl_pct": -2.74, "result": "loss"},
                {"ticker": "AMZN", "entry": 178.20, "exit": 186.50, "pnl_pct": 4.66, "result": "win"},
                {"ticker": "JPM", "entry": 202.50, "exit": 198.30, "pnl_pct": -2.07, "result": "loss"},
            ],
        },
        # Detailed breakdown for Sharpe Ratio calculation popup
        "sharpe_detail": {
            "portfolio_return": 12.5,
            "risk_free_rate": 4.35,
            "excess_return": 8.15,
            "portfolio_volatility": 14.2,
            "annualized_std": 4.41,
            "sharpe_ratio": 1.85,
            "period": "1Y",
            "monthly_returns": [2.1, -0.8, 3.2, 1.5, -1.2, 2.8, 0.6, -0.3, 1.9, 2.4, -0.5, 1.8],
        },
        # Detailed breakdown for Max Drawdown
        "max_drawdown_detail": {
            "max_drawdown": -8.3,
            "peak_value": 1_042_500,
            "peak_date": "2025-09-15",
            "trough_value": 956_073,
            "trough_date": "2025-10-28",
            "recovery_date": "2025-12-10",
            "recovery_days": 43,
            "drawdown_series": [
                {"date": "2025-09", "nav": 1_042_500, "dd_pct": 0.0},
                {"date": "2025-10-07", "nav": 1_015_200, "dd_pct": -2.62},
                {"date": "2025-10-14", "nav": 988_750, "dd_pct": -5.16},
                {"date": "2025-10-21", "nav": 968_300, "dd_pct": -7.12},
                {"date": "2025-10-28", "nav": 956_073, "dd_pct": -8.30},
                {"date": "2025-11-04", "nav": 971_800, "dd_pct": -6.79},
                {"date": "2025-11-18", "nav": 998_400, "dd_pct": -4.23},
                {"date": "2025-12-02", "nav": 1_025_600, "dd_pct": -1.62},
                {"date": "2025-12-10", "nav": 1_043_200, "dd_pct": 0.07},
            ],
        },
        # Detailed breakdown for Beta
        "beta_detail": {
            "beta": 1.12,
            "benchmark": "S&P 500",
            "period": "1Y",
            "portfolio_return": 12.5,
            "benchmark_return": 10.8,
            "covariance": 0.00187,
            "benchmark_variance": 0.00167,
            "correlation": 0.89,
            "interpretation": "Portfolio is 12% more volatile than the market",
            "monthly_pairs": [
                {"month": "Jan", "port": 2.1, "bench": 1.8},
                {"month": "Feb", "port": -0.8, "bench": -0.5},
                {"month": "Mar", "port": 3.2, "bench": 2.7},
                {"month": "Apr", "port": 1.5, "bench": 1.3},
                {"month": "May", "port": -1.2, "bench": -1.5},
                {"month": "Jun", "port": 2.8, "bench": 2.2},
                {"month": "Jul", "port": 0.6, "bench": 0.8},
                {"month": "Aug", "port": -0.3, "bench": -0.1},
                {"month": "Sep", "port": 1.9, "bench": 1.5},
                {"month": "Oct", "port": 2.4, "bench": 2.0},
                {"month": "Nov", "port": -0.5, "bench": -0.2},
                {"month": "Dec", "port": 1.8, "bench": 1.4},
            ],
        },
        # Detailed breakdown for Alpha (Jensen's Alpha)
        "alpha_detail": {
            "alpha": 3.4,
            "portfolio_return": 12.5,
            "risk_free_rate": 4.35,
            "benchmark_return": 10.8,
            "beta": 1.12,
            "expected_return": 11.57,
            "period": "1Y",
            "interpretation": "Portfolio outperformed expected risk-adjusted return by 3.4%",
        },
        # Detailed breakdown for Volatility
        "volatility_detail": {
            "annualized_volatility": 14.2,
            "monthly_std": 4.10,
            "daily_std": 0.89,
            "period": "1Y",
            "trading_days": 252,
            "monthly_returns": [2.1, -0.8, 3.2, 1.5, -1.2, 2.8, 0.6, -0.3, 1.9, 2.4, -0.5, 1.8],
            "avg_monthly_return": 1.13,
            "benchmark_volatility": 12.8,
            "interpretation": "Moderate volatility, slightly above S&P 500",
        },
        "allocation": [
            {"label": "Technology", "value": 58.4, "color": "#00d4ff"},
            {"label": "Communication", "value": 8.9, "color": "#8b5cf6"},
            {"label": "Consumer", "value": 7.5, "color": "#3fb950"},
            {"label": "Cash", "value": 25.2, "color": "#484f58"},
        ],
    }

@app.get("/api/search")
async def search_tickers(q: str):
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={q}"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        # Run synchronous request in a thread pool to avoid blocking async loop
        loop = asyncio.get_event_loop()
        r = await loop.run_in_executor(None, lambda: requests.get(url, headers=headers, timeout=5))
        data = r.json()
        quotes = data.get("quotes", [])
        return [{"symbol": q.get("symbol"), "shortname": q.get("shortname")} for q in quotes if q.get("quoteType") in ["EQUITY", "ETF"]][:5]
    except Exception as e:
        logger.error(f"Search error: {e}")
        query = q.strip().upper()
        # Keep UI usable even if Yahoo search is unavailable.
        fallback = []
        for symbol in DEFAULT_TICKERS:
            if query and query not in symbol:
                continue
            quote = FALLBACK_QUOTES.get(symbol, {})
            fallback.append(
                {
                    "symbol": symbol,
                    "shortname": quote.get("name", symbol),
                }
            )
        return fallback[:5]

@app.get("/api/quote/{ticker}")
async def get_quote(ticker: str):
    # Run market provider fetch in executor to avoid blocking
    loop = asyncio.get_event_loop()
    quote = await loop.run_in_executor(None, _market_provider.get_quote, ticker)
    if quote:
        return {**quote, "source": quote.get("source", "live")}
    logger.warning("Live quote unavailable for %s, using fallback quote", ticker)
    fallback = _market_provider.get_fallback_quote(ticker.upper())
    return {**fallback, "source": "fallback"}

def _strip_signals_for_src(signals: dict) -> dict:
    """Keep only fields LangGraph agents expect on each ticker."""
    out = {}
    for t, row in (signals or {}).items():
        if not isinstance(row, dict):
            continue
        conf = row.get("confidence", 0.6)
        try:
            c = float(conf)
        except (TypeError, ValueError):
            c = 0.6
        if c > 1.5:
            c = c / 100.0
        out[t] = {
            "signal": row.get("signal", "neutral"),
            "confidence": min(0.99, max(0.05, c)),
            "reasoning": str(row.get("reasoning", ""))[:4000],
        }
    return out


def _runtime_api_keys(provider: str, provider_api_key: str | None) -> dict[str, str]:
    keys = _agents_adapter.collect_api_keys()
    env_key = _agents_adapter.provider_env_key(provider)
    if env_key and isinstance(provider_api_key, str) and provider_api_key.strip():
        keys[env_key] = provider_api_key.strip()
    return keys


@app.get("/api/llm/models")
async def llm_models():
    return _agents_adapter.llm_models_for_api()


@app.get("/api/data-sources")
async def list_data_sources():
    return {"data_sources": data_sources_catalog()}


def _parse_data_source(body: dict) -> str:
    """Normalized provider id (module resolved in adapter — keeps state deep-copy safe)."""
    raw = body.get("data_source")
    if not isinstance(raw, dict):
        return "yfinance"
    return normalize_provider_id(raw.get("id"))


def _data_source_session_key(body: dict) -> str:
    raw = body.get("data_source")
    if not isinstance(raw, dict):
        return ""
    k = raw.get("api_key")
    return k.strip() if isinstance(k, str) else ""


@app.post("/api/analyze")
async def analyze(request: Request):
    body = await request.json()
    tickers = body.get("tickers", ["AAPL"])
    selected = body.get("agents", [a["id"] for a in AGENTS if a["category"] != "mgmt"])
    provider = body.get("provider") or "OpenAI"
    model = body.get("model") or "gpt-4.1"
    provider_api_key = body.get("provider_api_key") or ""
    runtime_keys = _runtime_api_keys(provider, provider_api_key)
    data_provider_id = _parse_data_source(body)
    ds_key = _data_source_session_key(body)
    if data_provider_id == "financialdatasets" and ds_key:
        runtime_keys = {**runtime_keys, "FINANCIAL_DATASETS_API_KEY": ds_key}

    async def stream():
        loop = asyncio.get_event_loop()
        end_d = datetime.now().date().isoformat()
        start_d = (datetime.now().date() - timedelta(days=365)).isoformat()
        base_state = _agents_adapter.build_state(
            tickers,
            start_d,
            end_d,
            model,
            provider,
            override_api_keys=runtime_keys,
            data_provider_id=data_provider_id,
        )

        non_mgmt = [a for a in AGENTS if a["category"] != "mgmt" and a["id"] in selected]
        total = max(1, len(non_mgmt))
        merged_src: dict = {}
        idx = 0

        for agent in non_mgmt:
            proto_id = agent["id"]
            yield f"data: {json.dumps({'type': 'agent_start', 'agent': agent, 'agent_id': proto_id})}\n\n"

            def _run_agent():
                try:
                    return _agents_adapter.analyze_single_proto_agent(proto_id, tickers, base_state, provider)
                except Exception as e:
                    return (
                        [],
                        {t: _agents_adapter._error_signal(proto_id, t, e) for t in tickers},
                        _agents_adapter.PROTO_TO_SRC[proto_id],
                    )

            factor_events, signals, src_key = await loop.run_in_executor(None, _run_agent)
            for ev in factor_events:
                yield f"data: {json.dumps(ev)}\n\n"

            idx += 1
            yield f"data: {json.dumps({'type': 'agent_result', 'agent': agent, 'signals': signals, 'progress': idx / total})}\n\n"
            merged_src[src_key] = _strip_signals_for_src(signals)

        # Risk + portfolio use LangGraph agents on a fresh state with merged analyst signals
        risk_agent = next((a for a in AGENTS if a["id"] == "risk_manager"), AGENTS[-2])
        pm_agent = next((a for a in AGENTS if a["id"] == "portfolio_manager"), AGENTS[-1])

        def _price_fn(sym: str) -> float:
            q = _market_provider.get_quote(sym)
            return float(q["price"]) if q and q.get("price") else 100.0

        def _risk_pm():
            st = _agents_adapter.build_state(
                tickers,
                start_d,
                end_d,
                model,
                provider,
                override_api_keys=runtime_keys,
                data_provider_id=data_provider_id,
            )
            st["data"]["analyst_signals"] = dict(merged_src)
            try:
                ev_r, risk_payload = _agents_adapter.run_risk_manager(st)
            except Exception as e:
                ev_r, risk_payload = [], {t: _agents_adapter._error_signal("risk_manager", t, e) for t in tickers}
            try:
                has_llm = _agents_adapter.llm_key_configured(provider, runtime_keys)
                _, decisions = _agents_adapter.run_portfolio_manager(st, has_llm, _price_fn)
            except Exception as e:
                decisions = {
                    t: {
                        "action": "HOLD",
                        "quantity": 0,
                        "confidence": 0.5,
                        "target_price": round(float(_price_fn(t)), 2),
                        "source": "error",
                        "reasoning": f"Portfolio manager failed: {e}",
                        "cot_steps": [],
                        "factors": [],
                    }
                    for t in tickers
                }
            return ev_r, risk_payload, decisions

        risk_factors, risk_payload, decisions = await loop.run_in_executor(None, _risk_pm)

        for ev in risk_factors:
            yield f"data: {json.dumps(ev)}\n\n"

        risk_for_ui = {}
        for t, r in risk_payload.items():
            risk_for_ui[t] = {
                "risk_score": r.get("risk_score"),
                "position_limit": r.get("position_limit"),
                "stop_loss": r.get("stop_loss"),
                "source": r.get("source", "calc"),
                "factors": r.get("factors", []),
                "reasoning": r.get("reasoning"),
                "cot_steps": r.get("cot_steps", []),
            }
        yield f"data: {json.dumps({'type': 'risk_result', 'agent': risk_agent, 'risk': risk_for_ui})}\n\n"

        dec_out = {}
        for t, d in decisions.items():
            dec_out[t] = {
                "action": d.get("action", "HOLD"),
                "quantity": int(d.get("quantity", 0)),
                "confidence": float(d.get("confidence", 0.6)),
                "target_price": float(d.get("target_price", _price_fn(t))),
                "source": d.get("source", "calc"),
                "token_usage": d.get("token_usage"),
                "factors": d.get("factors", []),
                "reasoning": d.get("reasoning"),
                "cot_steps": d.get("cot_steps", []),
            }
        yield f"data: {json.dumps({'type': 'final_decision', 'agent': pm_agent, 'decisions': dec_out})}\n\n"
        yield "data: [DONE]\n\n"

    headers = {
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
    }
    return StreamingResponse(stream(), media_type="text/event-stream", headers=headers)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
