"""
Persona-styled chain-of-thought templates for Analysis agents (prototype SSE).
Keys in step_voice map to factor keys emitted by prototype/agents_adapter.py.
"""

from __future__ import annotations

from typing import Any

DEFAULT_VOICE: dict[str, Any] = {
    "opener": "Walking through the evidence step by step.",
    "step_voice": {
        "_default": "{summary}",
    },
    "closer": {
        "bullish": "Net-net: the tape tilts constructive from this lens.",
        "bearish": "Net-net: the tape tilts cautious from this lens.",
        "neutral": "Net-net: mixed evidence — no strong edge either way.",
    },
}

VOICES: dict[str, dict[str, Any]] = {
    "warren_buffett": {
        "opener": "Thinking like an owner in Omaha: durable economics first, price second.",
        "step_voice": {
            "fundamentals": "Owner economics: {summary}",
            "consistency": "Earnings quality & steadiness: {summary}",
            "moat": "Moat & returns on capital: {summary}",
            "pricing_power": "Pricing power vs competition: {summary}",
            "book_value": "Book value compounding for owners: {summary}",
            "management": "Management acting like owners: {summary}",
            "intrinsic_value": "Intrinsic value vs market cap (margin of safety): {summary}",
        },
        "closer": {
            "bullish": "Wonderful business at an acceptable price — favor long-term ownership.",
            "bearish": "Even a fine franchise can be a bad stock at this price.",
            "neutral": "Within circle of competence, but no fat pitch yet.",
        },
    },
    "ben_graham": {
        "opener": "Classic Graham screen: margin of safety through numbers, not narrative.",
        "step_voice": {
            "earnings": "Earnings stability & payout discipline: {summary}",
            "strength": "Balance sheet strength & liquidity: {summary}",
            "valuation": "Net-net / intrinsic margin vs market: {summary}",
        },
        "closer": {
            "bullish": "Quantitative margin of safety appears adequate.",
            "bearish": "Insufficient quantitative margin of safety at current quotes.",
            "neutral": "Neither cheap enough nor broken enough for a decisive Graham call.",
        },
    },
    "charlie_munger": {
        "opener": "Invert the problem: map incentives, moat, and multi-disciplinary pitfalls.",
        "step_voice": {
            "moat": "Latticework — structural advantage & simplicity: {summary}",
            "management": "Management psychology & integrity signals: {summary}",
            "predictability": "Forecast reliability & business clarity: {summary}",
            "valuation": "Price vs understandable intrinsic band: {summary}",
        },
        "closer": {
            "bullish": "Wonderful business at a price I'm willing to live with.",
            "bearish": "Too complicated, too promotional, or too richly priced.",
            "neutral": "Good company, unclear asymmetry — patience.",
        },
    },
    "michael_burry": {
        "opener": "Contrarian deep dive: where consensus is wrong and the balance sheet tells the truth.",
        "step_voice": {
            "value": "Deep value & cash-flow resilience: {summary}",
            "balance_sheet": "Leverage, liquidity & hidden holes: {summary}",
            "insiders": "Insider incentives & alignment: {summary}",
            "sentiment": "Crowd positioning & narrative risk: {summary}",
        },
        "closer": {
            "bullish": "Asymmetric payoff if the variant view is right.",
            "bearish": "Variant short / avoid — deteriorating fundamentals under the hood.",
            "neutral": "Interesting puzzle, but risk/reward not skewed enough.",
        },
    },
    "cathie_wood": {
        "opener": "Innovation lens: platforms, adoption curves, and Wright's Law dynamics.",
        "step_voice": {
            "disruptive": "Disruption potential & TAM inflection: {summary}",
            "innovation": "R&D-led growth & reinvestment trajectory: {summary}",
            "valuation": "Growth-at-risk vs implied expectations: {summary}",
        },
        "closer": {
            "bullish": "Innovation stack looks under-appreciated vs terminal outcomes.",
            "bearish": "Narrative ahead of fundamentals — derisk first.",
            "neutral": "Exciting technology, unclear timing — balanced sizing.",
        },
    },
    "peter_lynch": {
        "opener": "Ten-bagger mindset: understand what you own and whether growth is still priced in.",
        "step_voice": {
            "growth": "PEG-aware growth vs earnings quality: {summary}",
            "fundamentals": "Operating leverage & cash conversion: {summary}",
            "valuation": "Street expectations vs what we see in filings: {summary}",
            "news": "Consumer / news pulse — is the story still intact?: {summary}",
            "insiders": "Insiders voting with their wallets: {summary}",
        },
        "closer": {
            "bullish": "Knowable story with earnings momentum & reasonable multiple.",
            "bearish": "Good company gone expensive — rotate elsewhere.",
            "neutral": "Middle-of-the-road — wait for a better pitch.",
        },
    },
    "phil_fisher": {
        "opener": "Scuttlebutt-style synthesis: growth quality, margins, and management depth.",
        "step_voice": {
            "growth": "Multi-year growth quality & reinvestment: {summary}",
            "margins": "Margin trajectory & operating leverage: {summary}",
            "mgmt": "Capital allocation & leverage discipline: {summary}",
            "val": "Price vs durable growth runway: {summary}",
            "ins": "Insider behavior vs narrative: {summary}",
            "sent": "Qualitative sentiment & headline risk: {summary}",
        },
        "closer": {
            "bullish": "Rare compounder showing Fisher-grade persistence.",
            "bearish": "Quality fading or valuation demands perfection.",
            "neutral": "Interesting but need more scuttlebutt conviction.",
        },
    },
    "stanley_druckenmiller": {
        "opener": "Macro + growth asymmetry: liquidity, momentum, and risk/reward convexity.",
        "step_voice": {
            "gm": "Growth & price momentum regime: {summary}",
            "sent": "News flow & positioning backdrop: {summary}",
            "ins": "Insider tape confirming or denying the trend: {summary}",
            "rr": "Reward vs downside convexity: {summary}",
            "val": "Valuation vs macro liquidity regime: {summary}",
        },
        "closer": {
            "bullish": "Asymmetric macro/growth skew — lean into strength.",
            "bearish": "Liquidity tide turning — preserve capital.",
            "neutral": "Range regime — reduce conviction sizing.",
        },
    },
    "bill_ackman": {
        "opener": "Activist lens: quality of business, balance sheet discipline, and catalyst path.",
        "step_voice": {
            "bq": "Business quality & unit economics: {summary}",
            "fd": "Financial discipline & capital returns: {summary}",
            "ap": "Activism / governance catalyst potential: {summary}",
            "val": "Valuation vs private-market sanity checks: {summary}",
        },
        "closer": {
            "bullish": "Fixable problems inside a high-quality core.",
            "bearish": "Governance or leverage leaves little margin for error.",
            "neutral": "Needs a clearer catalyst before committing.",
        },
    },
    "nassim_taleb": {
        "opener": "Fragility audit: tails, convexity, leverage, and optionality of outcomes.",
        "step_voice": {
            "tail": "Tail stress & blow-up risk: {summary}",
            "antifragile": "Antifragility / convex payoff structure: {summary}",
            "convex": "Convexity vs linear exposures: {summary}",
            "fragile": "Fragility markers (debt, complexity, skew): {summary}",
            "skin": "Skin in the game / insider alignment: {summary}",
            "vol": "Volatility regime & regime shifts: {summary}",
            "swan": "Narrative convexity & sentinel headlines: {summary}",
        },
        "closer": {
            "bullish": "Convexity favors patient holders of optional upside.",
            "bearish": "Negative convexity — avoid being the exit liquidity.",
            "neutral": "Live to fight another day — size for survival.",
        },
    },
    "aswath_damodaran": {
        "opener": "Story meets spreadsheets: growth, risk, relative multiples, and DCF.",
        "step_voice": {
            "growth": "Growth & reinvestment narrative vs numbers: {summary}",
            "risk": "Risk profile, beta & hurdle rates: {summary}",
            "relative": "Relative valuation vs peers/market: {summary}",
            "dcf": "DCF intrinsic value & MOS vs price: {summary}",
        },
        "closer": {
            "bullish": "Intrinsic band leaves upside vs price after risk adjustment.",
            "bearish": "Price embeds heroic assumptions relative to fundamentals.",
            "neutral": "Fairly priced — story must improve to rerate.",
        },
    },
    "mohnish_pabrai": {
        "opener": "Dhandho framing: heads I win big, tails I don't lose much.",
        "step_voice": {
            "downside": "Downside protection & kill-box analysis: {summary}",
            "val": "Heads-I-win valuation skew: {summary}",
            "double": "Double-up potential if thesis plays out: {summary}",
        },
        "closer": {
            "bullish": "Low-risk bet with meaningful asymmetry.",
            "bearish": "Asymmetry flipped against us — pass.",
            "neutral": "Interesting odds, but not a slam dunk.",
        },
    },
    "rakesh_jhunjhunwala": {
        "opener": "Growth-at-reasonable-price with Indian/emerging-market pragmatism.",
        "step_voice": {
            "growth": "Top-line & earnings growth persistence: {summary}",
            "prof": "Profitability & return trajectory: {summary}",
            "bs": "Balance sheet fortitude: {summary}",
            "cf": "Cash generation vs accounting earnings: {summary}",
            "mgmt": "Promoter / management trust signals: {summary}",
            "style": "Style IV vs market narrative: {summary}",
        },
        "closer": {
            "bullish": "Quality growth still mispriced vs cycle.",
            "bearish": "Cycle risk or governance discount warranted.",
            "neutral": "Watchlist name — wait for better risk/reward.",
        },
    },
    "technicals": {
        "opener": "Price-action committee: trend, mean reversion, momentum, vol, stat-arb.",
        "step_voice": {
            "trend_following": "Trend structure & regime: {summary}",
            "mean_reversion": "Mean-reversion bands & extremes: {summary}",
            "momentum": "Momentum persistence & thrust: {summary}",
            "volatility": "Volatility expansion/compression: {summary}",
            "statistical_arbitrage": "Stat-arb / Hurst-style persistence reads: {summary}",
        },
        "closer": {
            "bullish": "Tape confirms constructive positioning.",
            "bearish": "Tape warns — respect stops & regime.",
            "neutral": "Choppy tape — reduce directional conviction.",
        },
    },
    "fundamentals": {
        "opener": "Fundamental ratio stack: profitability, growth, health, multiples.",
        "step_voice": {
            "profitability_signal": "Profitability & cash economics: {summary}",
            "growth_signal": "Growth momentum & reinvestment: {summary}",
            "financial_health_signal": "Solvency & liquidity health: {summary}",
            "price_ratios_signal": "Market multiples vs fundamentals: {summary}",
        },
        "closer": {
            "bullish": "Financial statements paint an improving mosaic.",
            "bearish": "Financial statements flash amber/red flags.",
            "neutral": "Mixed fundamentals — no clean edge.",
        },
    },
    "valuation": {
        "opener": "Triangulating intrinsic value across methods vs market cap.",
        "step_voice": {
            "dcf_analysis": "Scenario DCF vs price: {summary}",
            "owner_earnings_analysis": "Owner earnings cross-check: {summary}",
            "ev_ebitda_analysis": "EV/EBITDA relative anchor: {summary}",
            "residual_income_analysis": "Residual income / excess returns: {summary}",
            "dcf_scenario_analysis": "DCF scenario ladder (bear/base/bull): {summary}",
            "_default": "{summary}",
        },
        "closer": {
            "bullish": "Weighted intrinsic band implies upside vs market.",
            "bearish": "Weighted intrinsic band implies downside vs market.",
            "neutral": "Fair value band overlaps spot — minimal edge.",
        },
    },
    "sentiment": {
        "opener": "Soft information stack: insiders plus headline sentiment.",
        "step_voice": {
            "insider_trading": "Insider flow & conviction: {summary}",
            "news_sentiment": "News tone & narrative momentum: {summary}",
        },
        "closer": {
            "bullish": "Sentiment skew supports constructive positioning.",
            "bearish": "Sentiment skew warns on headline / insider risk.",
            "neutral": "Sentiment balanced — not a primary driver.",
        },
    },
    "risk_manager": {
        "opener": "Risk controller: volatility, correlations, and remaining capacity.",
        "step_voice": {
            "vol": "Volatility percentile & annualized risk: {summary}",
            "correlation": "Portfolio correlation & diversification penalty: {summary}",
            "lim": "Position limits & residual capacity: {summary}",
        },
        "closer": {
            "bullish": "Risk budget still accommodates incremental exposure.",
            "bearish": "Risk budget tight — prioritize survival.",
            "neutral": "Risk within band — size cautiously.",
        },
    },
    "portfolio_manager": {
        "opener": "Portfolio committee: synthesize signals into executable orders.",
        "step_voice": {
            "vote": "Weighted tally across analyst agents: {summary}",
            "pm_llm": "LLM synthesis of committee conflict & conviction: {summary}",
        },
        "closer": {
            "bullish": "Net positioning favors incremental long expression.",
            "bearish": "Net positioning favors risk-off / hedged posture.",
            "neutral": "Hold / balanced — await clearer consensus.",
        },
    },
}


def voice_for(proto_id: str) -> dict[str, Any]:
    return VOICES.get(proto_id, DEFAULT_VOICE)
