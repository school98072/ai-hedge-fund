"""
Bridge prototype Analysis SSE to src/agents: real factor trees, LLM/calc/mock sources.
Does not modify src/.
"""

from __future__ import annotations

import contextlib
import contextvars
import copy
import json
import math
import os
import re
import random
import threading
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from dotenv import load_dotenv

from prototype.agent_voices import DEFAULT_VOICE, voice_for

_analysis_state_cv: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "prototype_analysis_state", default=None
)
_tools_api_patch_lock = threading.Lock()

load_dotenv()

REASONING_MAX_CHARS = 8000

_PLACEHOLDERS = frozenset(
    {
        "",
        "your-financial-datasets-api-key",
        "your-openai-api-key",
        "your-anthropic-api-key",
        "your-deepseek-api-key",
        "your-groq-api-key",
        "your-google-api-key",
        "your-xai-api-key",
        "your-moonshot-api-key",
        "your-gigachat-api-key",
        "your-openrouter-api-key",
        "your-azure-openai-api-key",
    }
)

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

PROTO_TO_SRC = {
    "warren_buffett": "warren_buffett_agent",
    "charlie_munger": "charlie_munger_agent",
    "ben_graham": "ben_graham_agent",
    "michael_burry": "michael_burry_agent",
    "cathie_wood": "cathie_wood_agent",
    "peter_lynch": "peter_lynch_agent",
    "phil_fisher": "phil_fisher_agent",
    "stanley_druckenmiller": "stanley_druckenmiller_agent",
    "bill_ackman": "bill_ackman_agent",
    "nassim_taleb": "nassim_taleb_agent",
    "aswath_damodaran": "aswath_damodaran_agent",
    "mohnish_pabrai": "mohnish_pabrai_agent",
    "rakesh_jhunjhunwala": "rakesh_jhunjhunwala_agent",
    "fundamentals": "fundamentals_analyst_agent",
    "technicals": "technical_analyst_agent",
    "valuation": "valuation_analyst_agent",
    "sentiment": "sentiment_analyst_agent",
    "risk_manager": "risk_management_agent",
    "portfolio_manager": "portfolio_manager",
}


def _is_real_key(val: str | None) -> bool:
    if not val or not str(val).strip():
        return False
    return str(val).strip().lower() not in _PLACEHOLDERS


def collect_api_keys() -> dict[str, str]:
    keys = [
        "FINANCIAL_DATASETS_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "DEEPSEEK_API_KEY",
        "GROQ_API_KEY",
        "GOOGLE_API_KEY",
        "XAI_API_KEY",
        "MOONSHOT_API_KEY",
        "KIMI_API_KEY",
        "OPENROUTER_API_KEY",
        "GIGACHAT_API_KEY",
        "AZURE_OPENAI_API_KEY",
    ]
    return {k: (os.getenv(k) or "") for k in keys}


def has_financial_dataset_key(api_keys: dict[str, str] | None = None) -> bool:
    if api_keys is not None:
        return _is_real_key(api_keys.get("FINANCIAL_DATASETS_API_KEY"))
    return _is_real_key(os.getenv("FINANCIAL_DATASETS_API_KEY"))


def _data_api(state: dict[str, Any]):
    """Resolve API module from provider id (no module objects on state — must be deep-copy safe)."""
    from prototype.data_sources import get_provider_module

    return get_provider_module(data_provider_id(state))


def data_provider_id(state: dict[str, Any]) -> str:
    return str((state.get("metadata") or {}).get("data_provider_id") or "yfinance")


def _tag_metrics(state: dict[str, Any], metrics: Any) -> dict[str, Any]:
    m = metrics if isinstance(metrics, dict) else {}
    return {**m, "_data_source": data_provider_id(state)}


def has_data_for_gurus(state: dict[str, Any]) -> bool:
    """Gurus need structured financials: yfinance shim satisfies; FinancialDatasets needs a real key."""
    if data_provider_id(state) == "yfinance":
        return True
    req = (state.get("metadata") or {}).get("request")
    keys = getattr(req, "api_keys", {}) or {}
    return _is_real_key(keys.get("FINANCIAL_DATASETS_API_KEY"))


@contextlib.contextmanager
def _patch_tools_api_for_yfinance(state: dict[str, Any]):
    """src/agents/* import get_prices etc. from src.tools.api — temporarily swap to yfinance when selected."""
    if data_provider_id(state) != "yfinance":
        yield
        return
    import src.tools.api as api_mod
    import prototype.data_sources.yfinance_api as yf

    names = [
        "get_prices",
        "prices_to_df",
        "get_financial_metrics",
        "search_line_items",
        "get_insider_trades",
        "get_company_news",
        "get_market_cap",
        "get_price_data",
    ]
    saved: dict[str, Any] = {}
    with _tools_api_patch_lock:
        for n in names:
            if hasattr(api_mod, n) and hasattr(yf, n):
                saved[n] = getattr(api_mod, n)
                setattr(api_mod, n, getattr(yf, n))
        try:
            yield
        finally:
            for n, fn in saved.items():
                setattr(api_mod, n, fn)


def provider_env_key(provider: str) -> str | None:
    m = {
        "OpenAI": "OPENAI_API_KEY",
        "Anthropic": "ANTHROPIC_API_KEY",
        "DeepSeek": "DEEPSEEK_API_KEY",
        "Groq": "GROQ_API_KEY",
        "Google": "GOOGLE_API_KEY",
        "xAI": "XAI_API_KEY",
        "Kimi": "MOONSHOT_API_KEY",
        "OpenRouter": "OPENROUTER_API_KEY",
        "GigaChat": "GIGACHAT_API_KEY",
        "Azure OpenAI": "AZURE_OPENAI_API_KEY",
        "Ollama": None,
        "Alibaba": None,
        "Meta": None,
        "Mistral": None,
    }
    return m.get(provider)


def llm_key_configured(model_provider: str, api_keys: dict[str, str] | None = None) -> bool:
    envk = provider_env_key(model_provider)
    if envk is None:
        return True
    if api_keys is not None:
        return _is_real_key(api_keys.get(envk))
    return _is_real_key(os.getenv(envk))


def default_portfolio(tickers: list[str], cash: float = 1_000_000.0) -> dict[str, Any]:
    return {
        "cash": cash,
        "margin_requirement": 0.5,
        "margin_used": 0.0,
        "equity": cash,
        "positions": {
            t: {
                "long": 0,
                "short": 0,
                "long_cost_basis": 0.0,
                "short_cost_basis": 0.0,
                "short_margin_used": 0.0,
            }
            for t in tickers
        },
        "realized_gains": {t: {"long": 0.0, "short": 0.0} for t in tickers},
    }


def build_state(
    tickers: list[str],
    start_date: str,
    end_date: str,
    model_name: str,
    model_provider: str,
    portfolio: dict[str, Any] | None = None,
    override_api_keys: dict[str, str] | None = None,
    data_provider_id: str = "yfinance",
) -> dict[str, Any]:
    pf = portfolio or default_portfolio(tickers)
    merged_keys = collect_api_keys()
    if override_api_keys:
        for k, v in override_api_keys.items():
            if isinstance(v, str) and v.strip():
                merged_keys[k] = v.strip()
    req = SimpleNamespace(api_keys=merged_keys)
    return {
        "messages": [],
        "data": {
            "tickers": tickers,
            "portfolio": pf,
            "start_date": start_date,
            "end_date": end_date,
            "analyst_signals": {},
        },
        "metadata": {
            "model_name": model_name,
            "model_provider": model_provider,
            "show_reasoning": False,
            "request": req,
            "data_provider_id": data_provider_id,
        },
    }


def _norm_conf(c: Any) -> float:
    try:
        x = float(c)
    except (TypeError, ValueError):
        return 0.55
    if x > 1.5:
        return min(0.99, max(0.05, x / 100.0))
    return min(0.99, max(0.05, x))


def _fac(name: str, key: str, d: dict[str, Any]) -> dict[str, Any]:
    score = float(d.get("score") or 0)
    mx = d.get("max_score")
    max_score = float(mx) if mx is not None and float(mx) > 0 else 10.0
    details = str(d.get("details") or "")
    metrics = d.get("metrics")
    if metrics is not None and hasattr(metrics, "model_dump"):
        metrics = metrics.model_dump()
    elif hasattr(metrics, "__dict__") and not isinstance(metrics, dict):
        try:
            metrics = dict(metrics)
        except Exception:
            metrics = None
    if isinstance(metrics, dict):
        st = _analysis_state_cv.get()
        if st is not None:
            metrics = {**metrics, "_data_source": data_provider_id(st)}
    return {
        "key": key,
        "name": name,
        "score": score,
        "max_score": max_score,
        "details": details,
        "metrics": metrics if isinstance(metrics, dict) else None,
    }


def _one_line_summary(details: str, max_len: int = 280) -> str:
    d = (details or "").strip().replace("\n", " ")
    if len(d) <= max_len:
        return d
    return d[: max_len - 1] + "…"


def _factor_keyword_tokens(f: dict[str, Any]) -> set[str]:
    raw = f"{(f.get('key') or '').replace('_', ' ')} {(f.get('name') or '')}".lower()
    return {t for t in re.findall(r"[a-z]{3,}", raw)}


def _sentence_tokens(sentence: str) -> set[str]:
    return {t for t in re.findall(r"[a-z]{3,}", sentence.lower())}


def _segment_llm_for_factors(
    llm_text: str | None, factors: list[dict[str, Any]]
) -> tuple[dict[str, list[str]], list[str]]:
    """Map LLM sentences to factor keys by lexical overlap; remainder → general commentary."""
    if not llm_text or not str(llm_text).strip():
        return {}, []
    parts = re.split(r"(?<=[.!?])\s+", str(llm_text).strip())
    by_key: dict[str, list[str]] = {}
    general: list[str] = []
    fac_tokens = [(f.get("key") or "", _factor_keyword_tokens(f)) for f in factors if f.get("key")]
    if not fac_tokens:
        return {}, [p for p in parts if p.strip()]
    for sent in parts:
        s = sent.strip()
        if not s:
            continue
        st = _sentence_tokens(s)
        best_k = None
        best_score = 0
        for key, fts in fac_tokens:
            if not fts:
                continue
            sc = len(st & fts)
            if sc > best_score:
                best_score = sc
                best_k = key
        if best_k is not None and best_score >= 1:
            by_key.setdefault(str(best_k), []).append(s)
        else:
            general.append(s)
    return by_key, general


def _compose_cot(
    proto_id: str,
    signal: str,
    factors: list[dict[str, Any]],
    llm_by_key: dict[str, list[str]] | None = None,
    general_fragments: list[str] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    cfg = voice_for(proto_id)
    opener = str(cfg.get("opener") or DEFAULT_VOICE.get("opener") or "").strip()
    step_voice: dict[str, str] = dict(cfg.get("step_voice") or {})
    closer_map: dict[str, str] = dict(cfg.get("closer") or DEFAULT_VOICE.get("closer") or {})
    default_tpl = str(step_voice.get("_default") or "{summary}")
    llm_by_key = llm_by_key or {}
    general_fragments = general_fragments or []

    cot_steps: list[dict[str, Any]] = []
    step_lines: list[str] = []
    sig_norm = str(signal or "neutral").lower()
    if sig_norm not in ("bullish", "bearish", "neutral"):
        sig_norm = "neutral"

    for i, f in enumerate(factors, start=1):
        key = str(f.get("key") or "")
        label = str(f.get("name") or key or "Factor")
        summary = _one_line_summary(str(f.get("details") or ""))
        tpl = step_voice.get(key) or default_tpl
        try:
            voice_line = tpl.format(summary=summary)
        except Exception:
            voice_line = f"{label}: {summary}"
        frags = llm_by_key.get(key, [])
        llm_joined = " ".join(frags).strip()
        cot_steps.append(
            {
                "n": i,
                "key": key,
                "label": label,
                "score": f.get("score"),
                "max_score": f.get("max_score"),
                "voice_line": voice_line,
                "raw_details": str(f.get("details") or ""),
                "llm_fragment": llm_joined,
                "metrics": f.get("metrics"),
            }
        )
        block = f"Step {i} · {label}: {voice_line}"
        if frags:
            block += "\n  → " + "\n  → ".join(frags)
        step_lines.append(block)

    body = "\n\n".join(step_lines)
    if general_fragments:
        body += "\n\nFree-form note:\n" + "\n".join(f"  → {g.strip()}" for g in general_fragments if g.strip())

    closer = closer_map.get(sig_norm) or closer_map.get("neutral") or ""
    reasoning_parts = [p for p in (opener, body, closer) if p]
    reasoning = "\n\n".join(reasoning_parts).strip()
    if len(reasoning) > REASONING_MAX_CHARS:
        reasoning = reasoning[: REASONING_MAX_CHARS - 1] + "…"
    return reasoning, cot_steps


def _guru_reasoning_cot(
    proto_id: str,
    sig: str,
    factors: list[dict[str, Any]],
    llm_text: str | None,
) -> tuple[str, list[dict[str, Any]]]:
    by_key, general = _segment_llm_for_factors(llm_text, factors)
    return _compose_cot(proto_id, sig, factors, by_key, general)


def _pm_action_signal(action: str) -> str:
    a = str(action).upper()
    if "BUY" in a:
        return "bullish"
    if "SELL" in a:
        return "bearish"
    return "neutral"


def _error_signal(proto_id: str, ticker: str, exc: BaseException) -> dict[str, Any]:
    msg = str(exc).strip() or exc.__class__.__name__
    friendly = (
        f"This agent ({proto_id}) could not finish for {ticker}: {msg}. "
        "Try Yahoo Finance vs FinancialDatasets.ai, wait if rate-limited, or retry with fewer tickers."
    )
    return {
        "signal": "neutral",
        "confidence": 0.5,
        "reasoning": friendly,
        "source": "error",
        "is_demo": False,
        "total_score": None,
        "max_score": None,
        "factors": [],
        "cot_steps": [],
        "error": msg,
    }


def _signal_from_ratio(ratio: float) -> tuple[str, float]:
    if ratio >= 0.62:
        return "bullish", min(0.95, 0.45 + ratio * 0.5)
    if ratio <= 0.38:
        return "bearish", min(0.95, 0.45 + (1 - ratio) * 0.5)
    return "neutral", 0.55


def _extract_token_usage_from_obj(obj: Any) -> dict[str, Any] | None:
    if obj is None:
        return None
    candidates = []
    for attr in ("token_usage", "usage", "usage_metadata", "response_metadata"):
        if hasattr(obj, attr):
            candidates.append(getattr(obj, attr))
    if isinstance(obj, dict):
        for key in ("token_usage", "usage", "usage_metadata", "response_metadata"):
            if key in obj:
                candidates.append(obj.get(key))
    for c in candidates:
        if isinstance(c, dict):
            if "token_usage" in c and isinstance(c["token_usage"], dict):
                c = c["token_usage"]
            out = {
                "prompt_tokens": c.get("prompt_tokens") or c.get("input_tokens"),
                "completion_tokens": c.get("completion_tokens") or c.get("output_tokens"),
                "total_tokens": c.get("total_tokens"),
                "estimated": False,
            }
            if out["total_tokens"] is None:
                p = out["prompt_tokens"] or 0
                q = out["completion_tokens"] or 0
                out["total_tokens"] = p + q if (p or q) else None
            if out["total_tokens"] is not None:
                return out
    return None


def _estimate_token_usage(reasoning: str) -> dict[str, Any]:
    completion_tokens = max(1, math.ceil(len(reasoning or "") / 4))
    # We do not have full prompt text at adapter layer; keep this transparent.
    return {
        "prompt_tokens": None,
        "completion_tokens": completion_tokens,
        "total_tokens": completion_tokens,
        "estimated": True,
    }


def _token_usage_for_output(output_obj: Any, reasoning: str, source: str) -> dict[str, Any] | None:
    if source != "llm":
        return None
    usage = _extract_token_usage_from_obj(output_obj)
    if usage is not None:
        return usage
    return _estimate_token_usage(reasoning)


def _mock_guru(ticker: str) -> dict[str, Any]:
    sig = random.choices(["bullish", "bearish", "neutral"], weights=[45, 30, 25])[0]
    pool = BULLISH_REASONS if sig == "bullish" else (BEARISH_REASONS if sig == "bearish" else NEUTRAL_REASONS)
    return {
        "signal": sig,
        "confidence": round(random.uniform(0.55, 0.92), 2),
        "reasoning": random.choice(pool),
        "source": "mock",
        "is_demo": True,
        "demo_warning": (
            "DEMO DATA – Not derived from real financial sources. "
            "Select Yahoo Finance (yfinance) as the data source, or provide a FinancialDatasets.ai API key for verified inputs."
        ),
        "total_score": None,
        "max_score": None,
        "factors": [],
        "black_box_note": (
            "No verified fundamentals were loaded for this run. "
            "Use Yahoo Finance (yfinance) or configure FinancialDatasets.ai."
        ),
    }


def _yield_factors(proto_id: str, ticker: str, factors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for f in factors:
        out.append(
            {
                "type": "agent_factor",
                "agent_id": proto_id,
                "ticker": ticker,
                "key": f.get("key"),
                "name": f.get("name"),
                "score": f.get("score"),
                "max_score": f.get("max_score"),
                "details": f.get("details"),
                "metrics": f.get("metrics"),
            }
        )
    return out


def _run_quant_technicals(proto_id: str, tickers: list[str], state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents.technicals import technical_analyst_agent

    st = copy.deepcopy(state)
    st["data"]["analyst_signals"] = {}
    tok = _analysis_state_cv.set(st)
    try:
        with _patch_tools_api_for_yfinance(st):
            technical_analyst_agent(st)
    finally:
        _analysis_state_cv.reset(tok)
    raw = st["data"]["analyst_signals"].get("technical_analyst_agent", {})
    events: list[dict[str, Any]] = []
    signals: dict[str, Any] = {}
    for t in tickers:
        row = raw.get(t) or {}
        reasoning = row.get("reasoning") or {}
        factors = []
        mapping = [
            ("trend_following", "Trend following"),
            ("mean_reversion", "Mean reversion"),
            ("momentum", "Momentum"),
            ("volatility", "Volatility"),
            ("statistical_arbitrage", "Statistical arbitrage"),
        ]
        for k, label in mapping:
            block = reasoning.get(k) or {}
            sig = block.get("signal", "neutral")
            conf = block.get("confidence", 50)
            metrics = block.get("metrics") or {}
            score = 2 + (1 if sig == "bullish" else -1 if sig == "bearish" else 0)
            factors.append(
                {
                    "key": k,
                    "name": label,
                    "score": float(score),
                    "max_score": 3.0,
                    "details": f"Signal: {sig}; model confidence {conf}%",
                    "metrics": _tag_metrics(st, metrics),
                }
            )
        events.extend(_yield_factors(proto_id, t, factors))
        reasoning_str, cot_steps = _compose_cot(proto_id, row.get("signal", "neutral"), factors, {}, [])
        signals[t] = {
            "signal": row.get("signal", "neutral"),
            "confidence": _norm_conf(row.get("confidence", 0)),
            "reasoning": reasoning_str,
            "cot_steps": cot_steps,
            "reasoning_raw_json": reasoning,
            "source": "calc",
            "total_score": sum(f["score"] for f in factors),
            "max_score": sum(f["max_score"] for f in factors),
            "factors": factors,
        }
    return events, signals


def _run_quant_fundamentals(proto_id: str, tickers: list[str], state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents.fundamentals import fundamentals_analyst_agent

    st = copy.deepcopy(state)
    st["data"]["analyst_signals"] = {}
    tok = _analysis_state_cv.set(st)
    try:
        with _patch_tools_api_for_yfinance(st):
            fundamentals_analyst_agent(st)
    finally:
        _analysis_state_cv.reset(tok)
    raw = st["data"]["analyst_signals"].get("fundamentals_analyst_agent", {})
    events: list[dict[str, Any]] = []
    signals: dict[str, Any] = {}
    for t in tickers:
        row = raw.get(t) or {}
        reasoning = row.get("reasoning") or {}
        factors = []
        for key, label in [
            ("profitability_signal", "Profitability"),
            ("growth_signal", "Growth"),
            ("financial_health_signal", "Financial health"),
            ("price_ratios_signal", "Valuation ratios"),
        ]:
            block = reasoning.get(key) or {}
            sig = block.get("signal", "neutral")
            details = block.get("details", "")
            score = 2 + (1 if sig == "bullish" else -1 if sig == "bearish" else 0)
            factors.append(
                {
                    "key": key,
                    "name": label,
                    "score": float(score),
                    "max_score": 3.0,
                    "details": details,
                    "metrics": _tag_metrics(st, {"signal": sig}),
                }
            )
        events.extend(_yield_factors(proto_id, t, factors))
        reasoning_str, cot_steps = _compose_cot(proto_id, row.get("signal", "neutral"), factors, {}, [])
        signals[t] = {
            "signal": row.get("signal", "neutral"),
            "confidence": _norm_conf(row.get("confidence", 0)),
            "reasoning": reasoning_str,
            "cot_steps": cot_steps,
            "reasoning_raw_json": reasoning,
            "source": "calc",
            "total_score": sum(f["score"] for f in factors),
            "max_score": sum(f["max_score"] for f in factors),
            "factors": factors,
        }
    return events, signals


def _run_quant_valuation(proto_id: str, tickers: list[str], state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents.valuation import valuation_analyst_agent

    st = copy.deepcopy(state)
    st["data"]["analyst_signals"] = {}
    tok = _analysis_state_cv.set(st)
    try:
        with _patch_tools_api_for_yfinance(st):
            valuation_analyst_agent(st)
    finally:
        _analysis_state_cv.reset(tok)
    raw = st["data"]["analyst_signals"].get("valuation_analyst_agent", {})
    events: list[dict[str, Any]] = []
    signals: dict[str, Any] = {}
    for t in tickers:
        row = raw.get(t) or {}
        reasoning = row.get("reasoning") or {}
        factors = []
        for key, label in reasoning.items():
            if not isinstance(label, dict):
                continue
            sig = label.get("signal", "neutral")
            details = str(label.get("details", ""))
            metrics = label.get("metrics") if isinstance(label.get("metrics"), dict) else {}
            score = 2 + (1 if sig == "bullish" else -1 if sig == "bearish" else 0)
            factors.append(
                {
                    "key": key,
                    "name": key.replace("_", " ").title(),
                    "score": float(score),
                    "max_score": 3.0,
                    "details": details,
                    "metrics": _tag_metrics(st, metrics),
                }
            )
        events.extend(_yield_factors(proto_id, t, factors))
        reasoning_str, cot_steps = _compose_cot(proto_id, row.get("signal", "neutral"), factors, {}, [])
        signals[t] = {
            "signal": row.get("signal", "neutral"),
            "confidence": _norm_conf(row.get("confidence", 0)),
            "reasoning": reasoning_str,
            "cot_steps": cot_steps,
            "reasoning_raw_json": reasoning,
            "source": "calc",
            "total_score": sum(f["score"] for f in factors),
            "max_score": sum(f["max_score"] for f in factors) or 1.0,
            "factors": factors,
        }
    return events, signals


def _run_quant_sentiment(proto_id: str, tickers: list[str], state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents.sentiment import sentiment_analyst_agent

    st = copy.deepcopy(state)
    st["data"]["analyst_signals"] = {}
    tok = _analysis_state_cv.set(st)
    try:
        with _patch_tools_api_for_yfinance(st):
            sentiment_analyst_agent(st)
    finally:
        _analysis_state_cv.reset(tok)
    raw = st["data"]["analyst_signals"].get("sentiment_analyst_agent", {})
    events: list[dict[str, Any]] = []
    signals: dict[str, Any] = {}
    for t in tickers:
        row = raw.get(t) or {}
        reasoning = row.get("reasoning") or {}
        factors = []
        for key, label in [("insider_trading", "Insider trading"), ("news_sentiment", "News sentiment")]:
            block = reasoning.get(key) or {}
            sig = block.get("signal", "neutral")
            details = f"Signal {sig}; articles/trades metrics in metrics JSON"
            metrics = block.get("metrics") if isinstance(block.get("metrics"), dict) else {}
            score = 2 + (1 if sig == "bullish" else -1 if sig == "bearish" else 0)
            factors.append(
                {
                    "key": key,
                    "name": label,
                    "score": float(score),
                    "max_score": 3.0,
                    "details": details,
                    "metrics": _tag_metrics(st, metrics),
                }
            )
        events.extend(_yield_factors(proto_id, t, factors))
        reasoning_str, cot_steps = _compose_cot(proto_id, row.get("signal", "neutral"), factors, {}, [])
        signals[t] = {
            "signal": row.get("signal", "neutral"),
            "confidence": _norm_conf(row.get("confidence", 0)),
            "reasoning": reasoning_str,
            "cot_steps": cot_steps,
            "reasoning_raw_json": reasoning,
            "source": "calc",
            "total_score": sum(f["score"] for f in factors),
            "max_score": sum(f["max_score"] for f in factors),
            "factors": factors,
        }
    return events, signals


def _run_warren_buffett(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import warren_buffett as wb

    tok = _analysis_state_cv.set(state)
    try:
        dp = _data_api(state)
        events: list[dict[str, Any]] = []
        api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
        end_date = state["data"]["end_date"]
        metrics = dp.get_financial_metrics(ticker, end_date, period="ttm", limit=10, api_key=api_key)
        financial_line_items = dp.search_line_items(
            ticker,
            [
                "capital_expenditure",
                "depreciation_and_amortization",
                "net_income",
                "outstanding_shares",
                "total_assets",
                "total_liabilities",
                "shareholders_equity",
                "dividends_and_other_cash_distributions",
                "issuance_or_purchase_of_equity_shares",
                "gross_profit",
                "revenue",
                "free_cash_flow",
            ],
            end_date,
            period="ttm",
            limit=10,
            api_key=api_key,
        )
        market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
        fa = wb.analyze_fundamentals(metrics)
        ca = wb.analyze_consistency(financial_line_items)
        ma = wb.analyze_moat(metrics)
        pp = wb.analyze_pricing_power(financial_line_items, metrics)
        bv = wb.analyze_book_value_growth(financial_line_items)
        mg = wb.analyze_management_quality(financial_line_items)
        iv = wb.calculate_intrinsic_value(financial_line_items)
        total_score = (
            fa["score"] + ca["score"] + ma["score"] + mg["score"] + pp["score"] + bv["score"]
        )
        max_possible = (
            10 + ma["max_score"] + mg["max_score"] + 5 + 5
        )
        intrinsic_value = iv.get("intrinsic_value")
        margin_of_safety = None
        if intrinsic_value and market_cap:
            margin_of_safety = (intrinsic_value - market_cap) / market_cap
        analysis_data = {
            "ticker": ticker,
            "score": total_score,
            "max_score": max_possible,
            "fundamental_analysis": fa,
            "consistency_analysis": ca,
            "moat_analysis": ma,
            "pricing_power_analysis": pp,
            "book_value_analysis": bv,
            "management_analysis": mg,
            "intrinsic_value_analysis": iv,
            "market_cap": market_cap,
            "margin_of_safety": margin_of_safety,
        }
        factors = [
            _fac("Fundamentals", "fundamentals", fa),
            _fac("Consistency", "consistency", ca),
            _fac("Economic moat", "moat", ma),
            _fac("Pricing power", "pricing_power", pp),
            _fac("Book value growth", "book_value", bv),
            _fac("Management quality", "management", mg),
            _fac("Intrinsic value", "intrinsic_value", {**iv, "score": 0, "max_score": 0, "details": f"IV={intrinsic_value}, MOS={margin_of_safety}"}),
        ]
        events.extend(_yield_factors(proto_id, ticker, factors))
        ratio = total_score / max_possible if max_possible else 0
        sig, conf = _signal_from_ratio(ratio)
        llm_text: str | None = None
        source = "calc"
        token_usage = None
        if has_llm:
            out = wb.generate_buffett_output(ticker=ticker, analysis_data=analysis_data, state=state, agent_id="warren_buffett_agent")
            sig = out.signal
            conf = _norm_conf(out.confidence)
            llm_text = out.reasoning or ""
            source = "llm"
            token_usage = _token_usage_for_output(out, llm_text, source)
        reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
        return events, {
            "signal": sig,
            "confidence": conf,
            "reasoning": reasoning,
            "cot_steps": cot_steps,
            "source": source,
            "token_usage": token_usage,
            "total_score": total_score,
            "max_score": max_possible,
            "factors": factors,
        }
    finally:
        _analysis_state_cv.reset(tok)


# --- Guru runners (financial + optional LLM) ---


def _run_ben_graham(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import ben_graham as bg

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="annual", limit=10, api_key=api_key)
    line_items = dp.search_line_items(
        ticker,
        [
            "earnings_per_share",
            "revenue",
            "net_income",
            "book_value_per_share",
            "total_assets",
            "total_liabilities",
            "current_assets",
            "current_liabilities",
            "dividends_and_other_cash_distributions",
            "outstanding_shares",
        ],
        end_date,
        period="annual",
        limit=10,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    ea = bg.analyze_earnings_stability(metrics, line_items)
    sa = bg.analyze_financial_strength(line_items)
    va = bg.analyze_valuation_graham(line_items, market_cap)
    total = ea["score"] + sa["score"] + va["score"]
    max_s = 15.0
    analysis_data = {ticker: {"signal": None, "score": total, "max_score": max_s, "earnings_analysis": ea, "strength_analysis": sa, "valuation_analysis": va}}
    if total >= 0.7 * max_s:
        pre_sig = "bullish"
    elif total <= 0.3 * max_s:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    analysis_data[ticker]["signal"] = pre_sig
    factors = [_fac("Earnings stability", "earnings", ea), _fac("Financial strength", "strength", sa), _fac("Graham valuation", "valuation", va)]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(max(0.35, min(0.95, total / max_s)))
    if has_llm:
        out = bg.generate_graham_output(ticker=ticker, analysis_data=analysis_data, state=state, agent_id="ben_graham_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_charlie_munger(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import charlie_munger as cm

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="annual", limit=10, api_key=api_key)
    financial_line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "net_income",
            "operating_income",
            "return_on_invested_capital",
            "gross_margin",
            "operating_margin",
            "free_cash_flow",
            "capital_expenditure",
            "cash_and_equivalents",
            "total_debt",
            "shareholders_equity",
            "outstanding_shares",
            "research_and_development",
            "goodwill_and_intangible_assets",
        ],
        end_date,
        period="annual",
        limit=10,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    insider_trades = dp.get_insider_trades(ticker, end_date, limit=100, api_key=api_key)
    company_news = dp.get_company_news(ticker, end_date, limit=10, api_key=api_key)
    moat_analysis = cm.analyze_moat_strength(metrics, financial_line_items)
    management_analysis = cm.analyze_management_quality(financial_line_items, insider_trades)
    predictability_analysis = cm.analyze_predictability(financial_line_items)
    valuation_analysis = cm.calculate_munger_valuation(financial_line_items, market_cap)
    total_score = (
        moat_analysis["score"] * 0.35
        + management_analysis["score"] * 0.25
        + predictability_analysis["score"] * 0.25
        + valuation_analysis["score"] * 0.15
    )
    max_possible_score = 10.0
    if total_score >= 7.5:
        signal = "bullish"
    elif total_score <= 5.5:
        signal = "bearish"
    else:
        signal = "neutral"
    ad = {
        "signal": signal,
        "score": total_score,
        "max_score": max_possible_score,
        "moat_analysis": moat_analysis,
        "management_analysis": management_analysis,
        "predictability_analysis": predictability_analysis,
        "valuation_analysis": valuation_analysis,
        "news_sentiment": cm.analyze_news_sentiment(company_news) if company_news else "No news data available",
    }
    factors = [
        _fac("Moat strength", "moat", moat_analysis),
        _fac("Management quality", "management", management_analysis),
        _fac("Predictability", "predictability", predictability_analysis),
        _fac("Valuation", "valuation", valuation_analysis),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    conf_hint = cm.compute_confidence(ad, signal)
    llm_text: str | None = None
    sig_out, conf_out = signal, _norm_conf(conf_hint)
    if has_llm:
        out = cm.generate_munger_output(
            ticker=ticker,
            analysis_data=ad,
            state=state,
            agent_id="charlie_munger_agent",
            confidence_hint=conf_hint,
        )
        sig_out, conf_out = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig_out, factors, llm_text)
    return events, {
        "signal": sig_out,
        "confidence": conf_out,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total_score,
        "max_score": max_possible_score,
        "factors": factors,
    }


def _run_michael_burry(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from datetime import datetime as dt

    from src.agents import michael_burry as mb

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    start_date = (dt.fromisoformat(end_date) - timedelta(days=365)).date().isoformat()
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="ttm", limit=5, api_key=api_key)
    line_items = dp.search_line_items(
        ticker,
        [
            "free_cash_flow",
            "net_income",
            "total_debt",
            "cash_and_equivalents",
            "total_assets",
            "total_liabilities",
            "outstanding_shares",
            "issuance_or_purchase_of_equity_shares",
        ],
        end_date,
        api_key=api_key,
    )
    insider_trades = dp.get_insider_trades(ticker, end_date=end_date, start_date=start_date, api_key=api_key)
    news = dp.get_company_news(ticker, end_date=end_date, start_date=start_date, limit=250, api_key=api_key)
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    va = mb._analyze_value(metrics, line_items, market_cap)
    ba = mb._analyze_balance_sheet(metrics, line_items)
    ia = mb._analyze_insider_activity(insider_trades)
    ca = mb._analyze_contrarian_sentiment(news)
    total_score = va["score"] + ba["score"] + ia["score"] + ca["score"]
    max_score = va["max_score"] + ba["max_score"] + ia["max_score"] + ca["max_score"]
    if total_score >= 0.7 * max_score:
        pre_sig = "bullish"
    elif total_score <= 0.3 * max_score:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    analysis_data = {
        ticker: {
            "signal": pre_sig,
            "score": total_score,
            "max_score": max_score,
            "value_analysis": va,
            "balance_sheet_analysis": ba,
            "insider_analysis": ia,
            "contrarian_analysis": ca,
            "market_cap": market_cap,
        }
    }
    factors = [
        _fac("Deep value", "value", va),
        _fac("Balance sheet", "balance_sheet", ba),
        _fac("Insider activity", "insiders", ia),
        _fac("Contrarian sentiment", "sentiment", ca),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total_score / max_score if max_score else 0.5)
    if has_llm:
        out = mb._generate_burry_output(ticker=ticker, analysis_data=analysis_data, state=state, agent_id="michael_burry_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total_score,
        "max_score": max_score,
        "factors": factors,
    }


def _run_cathie_wood(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import cathie_wood as cw

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="annual", limit=5, api_key=api_key)
    financial_line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "gross_margin",
            "operating_margin",
            "debt_to_equity",
            "free_cash_flow",
            "total_assets",
            "total_liabilities",
            "dividends_and_other_cash_distributions",
            "outstanding_shares",
            "research_and_development",
            "capital_expenditure",
            "operating_expense",
        ],
        end_date,
        period="annual",
        limit=5,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    d1 = cw.analyze_disruptive_potential(metrics, financial_line_items)
    d2 = cw.analyze_innovation_growth(metrics, financial_line_items)
    d3 = cw.analyze_cathie_wood_valuation(financial_line_items, market_cap)
    total = d1["score"] + d2["score"] + d3["score"]
    max_s = 15.0
    pre_sig = "bullish" if total >= 0.7 * max_s else ("bearish" if total <= 0.3 * max_s else "neutral")
    analysis_data = {
        ticker: {
            "signal": pre_sig,
            "score": total,
            "max_score": max_s,
            "disruptive_analysis": d1,
            "innovation_analysis": d2,
            "valuation_analysis": d3,
        }
    }
    factors = [_fac("Disruptive potential", "disruptive", d1), _fac("Innovation growth", "innovation", d2), _fac("Growth valuation", "valuation", d3)]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total / max_s)
    if has_llm:
        out = cw.generate_cathie_wood_output(ticker=ticker, analysis_data=analysis_data, state=state, agent_id="cathie_wood_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_peter_lynch(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import peter_lynch as pl

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    financial_line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "earnings_per_share",
            "net_income",
            "operating_income",
            "gross_margin",
            "operating_margin",
            "free_cash_flow",
            "capital_expenditure",
            "cash_and_equivalents",
            "total_debt",
            "shareholders_equity",
            "outstanding_shares",
        ],
        end_date,
        period="annual",
        limit=5,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    insider = dp.get_insider_trades(ticker, end_date, limit=50, api_key=api_key)
    news = dp.get_company_news(ticker, end_date, limit=50, api_key=api_key)
    g = pl.analyze_lynch_growth(financial_line_items)
    f = pl.analyze_lynch_fundamentals(financial_line_items)
    v = pl.analyze_lynch_valuation(financial_line_items, market_cap)
    s = pl.analyze_sentiment(news)
    ins = pl.analyze_insider_activity(insider)
    total = (
        g["score"] * 0.30
        + v["score"] * 0.25
        + f["score"] * 0.20
        + s["score"] * 0.15
        + ins["score"] * 0.10
    )
    max_s = 10.0
    if total >= 7.5:
        pre_sig = "bullish"
    elif total <= 4.5:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    ad_t = {
        "signal": pre_sig,
        "score": total,
        "max_score": max_s,
        "growth_analysis": g,
        "valuation_analysis": v,
        "fundamentals_analysis": f,
        "sentiment_analysis": s,
        "insider_activity": ins,
    }
    factors = [_fac("Growth", "growth", g), _fac("Fundamentals", "fundamentals", f), _fac("Valuation", "valuation", v), _fac("News sentiment", "news", s), _fac("Insiders", "insiders", ins)]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total / max_s)
    if has_llm:
        out = pl.generate_lynch_output(ticker=ticker, analysis_data=ad_t, state=state, agent_id="peter_lynch_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_phil_fisher(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import phil_fisher as pf

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    _ = dp.get_financial_metrics(ticker, end_date, period="annual", limit=5, api_key=api_key)
    financial_line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "net_income",
            "operating_income",
            "return_on_equity",
            "return_on_assets",
            "operating_margin",
            "gross_margin",
            "free_cash_flow",
            "capital_expenditure",
            "cash_and_equivalents",
            "total_debt",
            "shareholders_equity",
            "outstanding_shares",
            "research_and_development",
            "goodwill_and_intangible_assets",
        ],
        end_date,
        period="annual",
        limit=5,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    insider = dp.get_insider_trades(ticker, end_date, limit=100, api_key=api_key)
    news = dp.get_company_news(ticker, end_date, limit=10, api_key=api_key)
    a1 = pf.analyze_fisher_growth_quality(financial_line_items)
    a2 = pf.analyze_margins_stability(financial_line_items)
    a3 = pf.analyze_management_efficiency_leverage(financial_line_items)
    a4 = pf.analyze_fisher_valuation(financial_line_items, market_cap)
    a5 = pf.analyze_insider_activity(insider)
    a6 = pf.analyze_sentiment(news)
    total = a1["score"] + a2["score"] + a3["score"] + a4["score"] + a5["score"] + a6["score"]
    max_s = 10.0
    if total >= 7.5:
        pre_sig = "bullish"
    elif total <= 4.5:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    ad_full = {
        ticker: {
            "signal": pre_sig,
            "score": total,
            "max_score": max_s,
            "growth_quality": a1,
            "margins_stability": a2,
            "management_efficiency": a3,
            "valuation_analysis": a4,
            "insider_activity": a5,
            "sentiment_analysis": a6,
        }
    }
    factors = [
        _fac("Growth quality", "growth", a1),
        _fac("Margins", "margins", a2),
        _fac("Management & leverage", "mgmt", a3),
        _fac("Valuation", "val", a4),
        _fac("Insiders", "ins", a5),
        _fac("Sentiment", "sent", a6),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total / max_s)
    if has_llm:
        out = pf.generate_fisher_output(ticker=ticker, analysis_data=ad_full, state=state, agent_id="phil_fisher_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_stanley_druckenmiller(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import stanley_druckenmiller as sd

    dp = _data_api(state)
    data = state["data"]
    end_date = data["end_date"]
    start_date = data["start_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="annual", limit=5, api_key=api_key)
    _ = metrics
    financial_line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "earnings_per_share",
            "net_income",
            "operating_income",
            "gross_margin",
            "operating_margin",
            "free_cash_flow",
            "capital_expenditure",
            "cash_and_equivalents",
            "total_debt",
            "shareholders_equity",
            "outstanding_shares",
            "ebit",
            "ebitda",
        ],
        end_date,
        period="annual",
        limit=5,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    insider = dp.get_insider_trades(ticker, end_date, limit=50, api_key=api_key)
    news = dp.get_company_news(ticker, end_date, limit=50, api_key=api_key)
    prices = dp.get_prices(ticker, start_date=start_date, end_date=end_date, api_key=api_key)
    prices_list = list(prices) if prices else []
    a1 = sd.analyze_growth_and_momentum(financial_line_items, prices_list)
    a2 = sd.analyze_sentiment(news)
    a3 = sd.analyze_insider_activity(insider)
    a4 = sd.analyze_risk_reward(financial_line_items, prices_list)
    a5 = sd.analyze_druckenmiller_valuation(financial_line_items, market_cap)
    total = (
        a1["score"] * 0.35
        + a4["score"] * 0.20
        + a5["score"] * 0.20
        + a2["score"] * 0.15
        + a3["score"] * 0.10
    )
    max_s = 10.0
    if total >= 7.5:
        pre_sig = "bullish"
    elif total <= 4.5:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    ad_full = {
        ticker: {
            "signal": pre_sig,
            "score": total,
            "max_score": max_s,
            "growth_momentum_analysis": a1,
            "sentiment_analysis": a2,
            "insider_activity": a3,
            "risk_reward_analysis": a4,
            "valuation_analysis": a5,
        }
    }
    factors = [
        _fac("Growth & momentum", "gm", a1),
        _fac("Sentiment", "sent", a2),
        _fac("Insiders", "ins", a3),
        _fac("Risk/reward", "rr", a4),
        _fac("Valuation", "val", a5),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total / max_s)
    if has_llm:
        out = sd.generate_druckenmiller_output(
            ticker=ticker, analysis_data=ad_full, state=state, agent_id="stanley_druckenmiller_agent"
        )
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_bill_ackman(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import bill_ackman as ba

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="annual", limit=5, api_key=api_key)
    line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "operating_margin",
            "debt_to_equity",
            "free_cash_flow",
            "total_assets",
            "total_liabilities",
            "dividends_and_other_cash_distributions",
            "outstanding_shares",
        ],
        end_date,
        period="annual",
        limit=5,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key) or 0.0
    a1 = ba.analyze_business_quality(metrics, line_items)
    a2 = ba.analyze_financial_discipline(metrics, line_items)
    a3 = ba.analyze_activism_potential(line_items)
    a4 = ba.analyze_valuation(line_items, market_cap)
    total = a1["score"] + a2["score"] + a3["score"] + a4["score"]
    max_s = 20.0
    if total >= 0.7 * max_s:
        pre_sig = "bullish"
    elif total <= 0.3 * max_s:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    ad_full = {
        ticker: {
            "signal": pre_sig,
            "score": total,
            "max_score": max_s,
            "quality_analysis": a1,
            "balance_sheet_analysis": a2,
            "activism_analysis": a3,
            "valuation_analysis": a4,
        }
    }
    factors = [
        _fac("Business quality", "bq", a1),
        _fac("Financial discipline", "fd", a2),
        _fac("Activism potential", "ap", a3),
        _fac("Valuation", "val", a4),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total / max_s)
    if has_llm:
        out = ba.generate_ackman_output(ticker=ticker, analysis_data=ad_full, state=state, agent_id="bill_ackman_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_nassim_taleb(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from datetime import datetime as dt

    import pandas as pd

    from src.agents import nassim_taleb as nt

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    start_date = (dt.fromisoformat(end_date) - timedelta(days=365)).date().isoformat()
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    prices = dp.get_prices(ticker, state["data"]["start_date"], end_date, api_key=api_key)
    prices_df = dp.prices_to_df(prices) if prices else pd.DataFrame()
    metrics = dp.get_financial_metrics(ticker, end_date, period="ttm", limit=10, api_key=api_key)
    line_items = dp.search_line_items(ticker, ["free_cash_flow", "net_income", "total_debt", "cash_and_equivalents", "total_assets", "total_liabilities", "revenue", "operating_income", "research_and_development", "capital_expenditure", "outstanding_shares"], end_date, period="ttm", limit=5, api_key=api_key)
    insider = dp.get_insider_trades(ticker, end_date=end_date, start_date=start_date, api_key=api_key)
    news = dp.get_company_news(ticker, end_date=end_date, start_date=start_date, limit=100, api_key=api_key)
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    t1 = nt.analyze_tail_risk(prices_df)
    t2 = nt.analyze_antifragility(metrics, line_items, market_cap)
    t3 = nt.analyze_convexity(metrics, line_items, prices_df, market_cap)
    t4 = nt.analyze_fragility(metrics, line_items)
    t5 = nt.analyze_skin_in_game(insider)
    t6 = nt.analyze_volatility_regime(prices_df)
    t7 = nt.analyze_black_swan_sentinel(news, prices_df)
    total = t1["score"] + t2["score"] + t3["score"] + t4["score"] + t5["score"] + t6["score"] + t7["score"]
    max_s = float(
        t1["max_score"] + t2["max_score"] + t3["max_score"] + t4["max_score"] + t5["max_score"] + t6["max_score"] + t7["max_score"]
    )
    ad = {
        "ticker": ticker,
        "score": total,
        "max_score": max_s,
        "tail_risk_analysis": t1,
        "antifragility_analysis": t2,
        "convexity_analysis": t3,
        "fragility_analysis": t4,
        "skin_in_game_analysis": t5,
        "volatility_regime_analysis": t6,
        "black_swan_analysis": t7,
        "market_cap": market_cap,
    }
    factors = [
        _fac("Tail risk", "tail", t1),
        _fac("Antifragility", "antifragile", t2),
        _fac("Convexity", "convex", t3),
        _fac("Fragility", "fragile", t4),
        _fac("Skin in the game", "skin", t5),
        _fac("Volatility regime", "vol", t6),
        _fac("Black swan sentinel", "swan", t7),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    sig, conf = _signal_from_ratio(total / max_s if max_s else 0.5)
    llm_text: str | None = None
    source = "calc"
    token_usage = None
    if has_llm:
        out = nt.generate_taleb_output(ticker=ticker, analysis_data=ad, state=state, agent_id="nassim_taleb_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_aswath_damodaran(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import aswath_damodaran as ad

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="ttm", limit=5, api_key=api_key)
    line_items = dp.search_line_items(
        ticker,
        ["free_cash_flow", "ebit", "interest_expense", "capital_expenditure", "depreciation_and_amortization", "outstanding_shares", "net_income", "total_debt"],
        end_date,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    g = ad.analyze_growth_and_reinvestment(metrics, line_items)
    r = ad.analyze_risk_profile(metrics, line_items)
    iv = ad.calculate_intrinsic_value_dcf(metrics, line_items, r)
    rv = ad.analyze_relative_valuation(metrics)
    total = g["score"] + r["score"] + rv["score"]
    max_s = float(g["max_score"] + r["max_score"] + rv["max_score"])
    intrinsic_value = iv.get("intrinsic_value")
    margin_of_safety = (intrinsic_value - market_cap) / market_cap if intrinsic_value and market_cap else None
    if margin_of_safety is not None and margin_of_safety >= 0.25:
        pre_sig = "bullish"
    elif margin_of_safety is not None and margin_of_safety <= -0.25:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    ad_full = {
        ticker: {
            "signal": pre_sig,
            "score": total,
            "max_score": max_s,
            "margin_of_safety": margin_of_safety,
            "growth_analysis": g,
            "risk_analysis": r,
            "relative_val_analysis": rv,
            "intrinsic_val_analysis": iv,
            "market_cap": market_cap,
        }
    }
    factors = [
        _fac("Growth & reinvestment", "growth", g),
        _fac("Risk profile", "risk", r),
        _fac("Relative valuation", "relative", rv),
        _fac("DCF intrinsic value", "dcf", {**iv, "details": f"IV={intrinsic_value}, MOS={margin_of_safety}"}),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(
        0.55 if margin_of_safety is None else min(0.95, max(0.35, 0.5 + float(margin_of_safety)))
    )
    if has_llm:
        out = ad.generate_damodaran_output(
            ticker=ticker, analysis_data=ad_full, state=state, agent_id="aswath_damodaran_agent"
        )
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_mohnish_pabrai(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import mohnish_pabrai as mp

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    _ = dp.get_financial_metrics(ticker, end_date, period="annual", limit=8, api_key=api_key)
    line_items = dp.search_line_items(
        ticker,
        [
            "revenue",
            "gross_profit",
            "gross_margin",
            "operating_income",
            "operating_margin",
            "net_income",
            "free_cash_flow",
            "total_debt",
            "cash_and_equivalents",
            "current_assets",
            "current_liabilities",
            "shareholders_equity",
            "capital_expenditure",
            "depreciation_and_amortization",
            "outstanding_shares",
        ],
        end_date,
        period="annual",
        limit=8,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    a1 = mp.analyze_downside_protection(line_items)
    a2 = mp.analyze_pabrai_valuation(line_items, market_cap)
    a3 = mp.analyze_double_potential(line_items, market_cap)
    total = a1["score"] * 0.45 + a2["score"] * 0.35 + a3["score"] * 0.20
    max_s = 10.0
    if total >= 7.5:
        pre_sig = "bullish"
    elif total <= 4.0:
        pre_sig = "bearish"
    else:
        pre_sig = "neutral"
    ad_full = {
        ticker: {
            "signal": pre_sig,
            "score": total,
            "max_score": max_s,
            "downside_protection": a1,
            "valuation": a2,
            "double_potential": a3,
            "market_cap": market_cap,
        }
    }
    factors = [_fac("Downside protection", "downside", a1), _fac("Valuation", "val", a2), _fac("Double potential", "double", a3)]
    events.extend(_yield_factors(proto_id, ticker, factors))
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(total / max_s)
    if has_llm:
        out = mp.generate_pabrai_output(ticker=ticker, analysis_data=ad_full, state=state, agent_id="mohnish_pabrai_agent")
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total,
        "max_score": max_s,
        "factors": factors,
    }


def _run_rakesh_jhunjhunwala(proto_id: str, ticker: str, state: dict[str, Any], has_llm: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents import rakesh_jhunjhunwala as rj

    dp = _data_api(state)
    end_date = state["data"]["end_date"]
    api_key = state["metadata"]["request"].api_keys.get("FINANCIAL_DATASETS_API_KEY")
    events: list[dict[str, Any]] = []
    metrics = dp.get_financial_metrics(ticker, end_date, period="ttm", limit=5, api_key=api_key)
    financial_line_items = dp.search_line_items(
        ticker,
        [
            "net_income",
            "earnings_per_share",
            "ebit",
            "operating_income",
            "revenue",
            "operating_margin",
            "total_assets",
            "total_liabilities",
            "current_assets",
            "current_liabilities",
            "free_cash_flow",
            "dividends_and_other_cash_distributions",
            "issuance_or_purchase_of_equity_shares",
        ],
        end_date,
        api_key=api_key,
    )
    market_cap = dp.get_market_cap(ticker, end_date, api_key=api_key)
    growth_analysis = rj.analyze_growth(financial_line_items)
    profitability_analysis = rj.analyze_profitability(financial_line_items)
    balancesheet_analysis = rj.analyze_balance_sheet(financial_line_items)
    cashflow_analysis = rj.analyze_cash_flow(financial_line_items)
    management_analysis = rj.analyze_management_actions(financial_line_items)
    intrinsic_value = rj.calculate_intrinsic_value(financial_line_items, market_cap)
    total_score = (
        growth_analysis["score"]
        + profitability_analysis["score"]
        + balancesheet_analysis["score"]
        + cashflow_analysis["score"]
        + management_analysis["score"]
    )
    max_score = 24.0
    margin_of_safety = (
        (intrinsic_value - market_cap) / market_cap if intrinsic_value and market_cap else None
    )
    if margin_of_safety is not None and margin_of_safety >= 0.30:
        pre_sig = "bullish"
    elif margin_of_safety is not None and margin_of_safety <= -0.30:
        pre_sig = "bearish"
    else:
        quality_score = rj.assess_quality_metrics(financial_line_items)
        if quality_score >= 0.7 and total_score >= max_score * 0.6:
            pre_sig = "bullish"
        elif quality_score <= 0.4 or total_score <= max_score * 0.3:
            pre_sig = "bearish"
        else:
            pre_sig = "neutral"
    intrinsic_value_analysis = rj.analyze_rakesh_jhunjhunwala_style(
        financial_line_items, intrinsic_value=intrinsic_value, current_price=market_cap
    )
    ad_t = {
        "signal": pre_sig,
        "score": total_score,
        "max_score": max_score,
        "margin_of_safety": margin_of_safety,
        "growth_analysis": growth_analysis,
        "profitability_analysis": profitability_analysis,
        "balancesheet_analysis": balancesheet_analysis,
        "cashflow_analysis": cashflow_analysis,
        "management_analysis": management_analysis,
        "intrinsic_value_analysis": intrinsic_value_analysis,
        "intrinsic_value": intrinsic_value,
        "market_cap": market_cap,
    }
    factors = [
        _fac("Growth", "growth", growth_analysis),
        _fac("Profitability", "prof", profitability_analysis),
        _fac("Balance sheet", "bs", balancesheet_analysis),
        _fac("Cash flow", "cf", cashflow_analysis),
        _fac("Management", "mgmt", management_analysis),
        _fac("Style / IV", "style", intrinsic_value_analysis),
    ]
    events.extend(_yield_factors(proto_id, ticker, factors))
    if margin_of_safety is not None:
        calc_conf = min(max(abs(margin_of_safety) * 150, 20), 95)
    else:
        calc_conf = min(max((total_score / max_score) * 100, 10), 80)
    source = "calc"
    token_usage = None
    llm_text: str | None = None
    sig, conf = pre_sig, _norm_conf(calc_conf)
    if has_llm:
        out = rj.generate_jhunjhunwala_output(
            ticker=ticker, analysis_data=ad_t, state=state, agent_id="rakesh_jhunjhunwala_agent"
        )
        sig, conf = out.signal, _norm_conf(out.confidence)
        llm_text = out.reasoning or ""
        source = "llm"
        token_usage = _token_usage_for_output(out, llm_text, source)
    reasoning, cot_steps = _guru_reasoning_cot(proto_id, sig, factors, llm_text)
    return events, {
        "signal": sig,
        "confidence": conf,
        "reasoning": reasoning,
        "cot_steps": cot_steps,
        "source": source,
        "token_usage": token_usage,
        "total_score": total_score,
        "max_score": max_score,
        "factors": factors,
    }


GURU_RUNNERS: dict[str, Callable[..., tuple[list[dict[str, Any]], dict[str, Any]]]] = {
    "warren_buffett": _run_warren_buffett,
    "ben_graham": _run_ben_graham,
    "charlie_munger": _run_charlie_munger,
    "michael_burry": _run_michael_burry,
    "cathie_wood": _run_cathie_wood,
    "peter_lynch": _run_peter_lynch,
    "phil_fisher": _run_phil_fisher,
    "stanley_druckenmiller": _run_stanley_druckenmiller,
    "bill_ackman": _run_bill_ackman,
    "nassim_taleb": _run_nassim_taleb,
    "aswath_damodaran": _run_aswath_damodaran,
    "mohnish_pabrai": _run_mohnish_pabrai,
    "rakesh_jhunjhunwala": _run_rakesh_jhunjhunwala,
}


def analyze_single_proto_agent(
    proto_id: str,
    tickers: list[str],
    state: dict[str, Any],
    model_provider: str,
) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """
    Returns (sse_events_without_type_wrapper, signals_by_ticker, src_signal_key).
    """
    api_keys = getattr(state.get("metadata", {}).get("request"), "api_keys", {}) or {}
    has_llm = llm_key_configured(model_provider, api_keys)
    gurus_have_data = has_data_for_gurus(state)
    events: list[dict[str, Any]] = []
    signals: dict[str, Any] = {}

    if proto_id in ("fundamentals", "technicals", "valuation", "sentiment"):
        try:
            if proto_id == "technicals":
                ev, sig = _run_quant_technicals(proto_id, tickers, state)
            elif proto_id == "fundamentals":
                ev, sig = _run_quant_fundamentals(proto_id, tickers, state)
            elif proto_id == "valuation":
                ev, sig = _run_quant_valuation(proto_id, tickers, state)
            else:
                ev, sig = _run_quant_sentiment(proto_id, tickers, state)
        except Exception as e:
            ev = []
            sig = {t: _error_signal(proto_id, t, e) for t in tickers}
        return ev, sig, PROTO_TO_SRC[proto_id]

    if proto_id in GURU_RUNNERS:
        if not gurus_have_data:
            for t in tickers:
                signals[t] = _mock_guru(t)
            return events, signals, PROTO_TO_SRC[proto_id]
        runner = GURU_RUNNERS[proto_id]
        for t in tickers:
            try:
                with _patch_tools_api_for_yfinance(state):
                    tok = _analysis_state_cv.set(state)
                    try:
                        ev_t, sig_t = runner(proto_id, t, state, has_llm)
                    finally:
                        _analysis_state_cv.reset(tok)
            except Exception as e:
                ev_t, sig_t = [], _error_signal(proto_id, t, e)
            events.extend(ev_t)
            signals[t] = sig_t
        return events, signals, PROTO_TO_SRC[proto_id]

    raise ValueError(f"Unknown analyst proto_id: {proto_id}")


def run_risk_manager(state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents.risk_manager import risk_management_agent

    tickers = list(state["data"].get("tickers") or [])
    try:
        tok = _analysis_state_cv.set(state)
        try:
            with _patch_tools_api_for_yfinance(state):
                risk_management_agent(state)
        finally:
            _analysis_state_cv.reset(tok)
    except Exception as e:
        return [], {t: _error_signal("risk_manager", t, e) for t in tickers}

    raw = state["data"]["analyst_signals"].get("risk_management_agent", {})
    events: list[dict[str, Any]] = []
    risk_out: dict[str, Any] = {}
    for t, row in raw.items():
        vm = row.get("volatility_metrics") or {}
        cm = row.get("correlation_metrics") or {}
        rs = row.get("reasoning") or {}
        factors_evt = [
            {
                "key": "volatility",
                "name": "Volatility",
                "score": float(vm.get("volatility_percentile", 50)),
                "max_score": 100.0,
                "details": f"Annualized vol: {vm.get('annualized_volatility', 0):.2%}",
                "metrics": _tag_metrics(state, dict(vm)),
            },
            {
                "key": "correlation",
                "name": "Correlation",
                "score": 50.0
                if cm.get("avg_correlation_with_active") is None
                else float(cm["avg_correlation_with_active"]) * 50 + 50,
                "max_score": 100.0,
                "details": json.dumps(cm, default=str)[:1200],
                "metrics": _tag_metrics(state, dict(cm)),
            },
            {
                "key": "limits",
                "name": "Position limits",
                "score": float(rs.get("remaining_limit", 0) or 0),
                "max_score": float(rs.get("position_limit", 1) or 1),
                "details": str(rs.get("risk_adjustment", "")),
                "metrics": _tag_metrics(state, dict(rs) if isinstance(rs, dict) else {}),
            },
        ]
        for f in factors_evt:
            events.append({"type": "agent_factor", "agent_id": "risk_manager", "ticker": t, **{k: f[k] for k in f}})
        factors_bb = [
            _fac(
                "Volatility",
                "vol",
                {
                    "score": row.get("volatility_metrics", {}).get("volatility_percentile", 0),
                    "max_score": 100,
                    "details": f"Annualized vol: {vm.get('annualized_volatility', 0):.2%}; percentile view above.",
                },
            ),
            _fac(
                "Correlation",
                "correlation",
                {
                    "score": 50.0
                    if cm.get("avg_correlation_with_active") is None
                    else float(cm["avg_correlation_with_active"]) * 50 + 50,
                    "max_score": 100.0,
                    "details": json.dumps(cm, default=str)[:1200],
                    "metrics": cm,
                },
            ),
            _fac(
                "Limits",
                "lim",
                {
                    "score": row.get("remaining_position_limit", 0),
                    "max_score": max(1.0, float(row.get("remaining_position_limit", 1) or 1)),
                    "details": "Remaining dollar position capacity",
                },
            ),
        ]
        reasoning_str, cot_steps = _compose_cot("risk_manager", "neutral", factors_bb, {}, [])
        risk_out[t] = {
            "risk_score": round(float(row.get("volatility_metrics", {}).get("annualized_volatility", 0.25)), 3),
            "position_limit": int(float(row.get("remaining_position_limit", 0)) or 0),
            "stop_loss": round(float(row.get("volatility_metrics", {}).get("daily_volatility", 0.05)) * 2, 3),
            "source": "calc",
            "total_score": None,
            "max_score": None,
            "reasoning": reasoning_str,
            "cot_steps": cot_steps,
            "factors": factors_bb,
        }
    return events, risk_out


def deterministic_pm(
    tickers: list[str],
    analyst_signals: dict[str, Any],
    risk_row: dict[str, Any],
    portfolio: dict[str, Any],
    price_fn: Callable[[str], float],
) -> dict[str, Any]:
    """When LLM unavailable: vote analyst signals into BUY/SELL/HOLD."""
    decisions = {}
    for t in tickers:
        bull = bear = 0.0
        for agent_key, per in analyst_signals.items():
            if agent_key.startswith("risk_management") or agent_key.startswith("portfolio_manager"):
                continue
            row = per.get(t) if isinstance(per, dict) else None
            if not row:
                continue
            sig = row.get("signal")
            conf = float(row.get("confidence") or 0.5)
            w = conf if conf <= 1 else conf / 100.0
            if sig == "bullish":
                bull += w
            elif sig == "bearish":
                bear += w
        action = "HOLD"
        if bull > bear + 0.25:
            action = "BUY"
        elif bear > bull + 0.25:
            action = "SELL"
        px = max(0.01, float(price_fn(t)))
        risk_info = risk_row.get(t) or {}
        max_usd = float(risk_info.get("position_limit", 0) or 0)
        qty = int(min(200, max(10, max_usd / px))) if action == "BUY" else (int(portfolio.get("positions", {}).get(t, {}).get("long", 0) or 0) if action == "SELL" else 0)
        if action == "SELL" and qty == 0:
            action = "HOLD"
        decisions[t] = {
            "action": action,
            "quantity": qty,
            "confidence": round(min(0.95, max(0.5, abs(bull - bear))), 2),
            "target_price": round(px * (1.05 if action == "BUY" else 0.95 if action == "SELL" else 1.0), 2),
            "source": "calc",
            "factors": [
                {
                    "key": "vote",
                    "name": "Analyst vote tally",
                    "score": bull,
                    "max_score": max(1e-6, bull + bear),
                    "details": f"bullish_weight={bull:.2f}, bearish_weight={bear:.2f}",
                    "metrics": {"bull": bull, "bear": bear},
                }
            ],
        }
    return decisions


def run_portfolio_manager(
    state: dict[str, Any],
    has_llm: bool,
    price_fn: Callable[[str], float],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from src.agents.portfolio_manager import portfolio_management_agent

    if has_llm:
        out = portfolio_management_agent(state)
        state["messages"] = out.get("messages", state.get("messages", []))
        state["data"] = out.get("data", state["data"])
        raw = json.loads(state["messages"][-1].content) if state.get("messages") else {}
        decisions = {}
        for t, d in raw.items():
            reasoning_text = d.get("reasoning", "")
            factors = [
                {"key": "pm_llm", "name": "Portfolio manager (LLM)", "score": 1, "max_score": 1, "details": d.get("reasoning", ""), "metrics": d}
            ]
            bk, gen = _segment_llm_for_factors(str(reasoning_text or ""), factors)
            sig_pm = _pm_action_signal(str(d.get("action", "hold")))
            reasoning_str, cot_steps = _compose_cot("portfolio_manager", sig_pm, factors, bk, gen)
            decisions[t] = {
                "action": str(d.get("action", "hold")).upper(),
                "quantity": int(d.get("quantity", 0)),
                "confidence": _norm_conf(d.get("confidence", 0.7)),
                "target_price": round(price_fn(t) * 1.02, 2),
                "source": "llm",
                "token_usage": _estimate_token_usage(str(reasoning_text)),
                "factors": factors,
                "reasoning": reasoning_str,
                "cot_steps": cot_steps,
            }
        return [], decisions
    risk_raw = state["data"]["analyst_signals"].get("risk_management_agent", {})
    decisions = deterministic_pm(
        state["data"]["tickers"],
        state["data"]["analyst_signals"],
        risk_raw,
        state["data"]["portfolio"],
        price_fn,
    )
    for _t, row in decisions.items():
        sig_pm = _pm_action_signal(row["action"])
        facs = row.get("factors") or []
        reasoning_str, cot_steps = _compose_cot("portfolio_manager", sig_pm, facs, {}, [])
        row["reasoning"] = reasoning_str
        row["cot_steps"] = cot_steps
    return [], decisions


def load_llm_models_json() -> list[dict[str, Any]]:
    root = Path(__file__).resolve().parents[1] / "src" / "llm"
    out: list[dict[str, Any]] = []
    for name in ("api_models.json", "ollama_models.json"):
        p = root / name
        if not p.exists():
            continue
        out.extend(json.loads(p.read_text()))
    return out


def llm_models_for_api() -> list[dict[str, Any]]:
    rows = load_llm_models_json()
    res = []
    for r in rows:
        prov = r.get("provider") or ""
        envk = provider_env_key(prov)
        has_key = True if envk is None else _is_real_key(os.getenv(envk))
        res.append(
            {
                "provider": prov,
                "model": r.get("model_name"),
                "label": r.get("display_name") or r.get("model_name"),
                "has_key": has_key,
            }
        )
    return res
