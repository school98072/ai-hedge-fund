/** Normalize currency codes for FX lookup (UI may use TWD / NTD). */
export function normalizeCurrency(currency) {
  if (!currency) return 'USD';
  const c = String(currency).toUpperCase();
  if (c === 'TWD') return 'NTD';
  return c;
}

/** amount_native * rate -> USD */
export function toUsd(amountNative, currency, fxRates) {
  const ccy = normalizeCurrency(currency);
  const rate = fxRates?.[ccy] ?? fxRates?.USD ?? 1;
  return amountNative * rate;
}

export function computePositionDerived(pos, fxRates) {
  const shares = Number(pos.shares) || 0;
  const current = Number(pos.current) || 0;
  const avgCost = Number(pos.avg_cost) || 0;
  const ccy = pos.currency || 'USD';
  const valueUsd = toUsd(shares * current, ccy, fxRates);
  const pnlUsd = toUsd((current - avgCost) * shares, ccy, fxRates);
  return { value_usd: valueUsd, pnl_usd: pnlUsd };
}

/**
 * Mutates portfolio: sets position.value_usd, pnl_usd, weight;
 * portfolio.total_value, cost_basis_usd, total_pnl_usd, day_pnl, total_return_pct.
 */
export function recalcPortfolio(portfolio, fxRates) {
  if (!portfolio || !fxRates) return portfolio;
  const rates = fxRates;
  let sumValueUsd = 0;
  let sumPnlUsd = 0;
  let costBasisUsd = 0;

  for (const p of portfolio.positions || []) {
    const shares = Number(p.shares) || 0;
    const avgCost = Number(p.avg_cost) || 0;
    const ccy = p.currency || 'USD';
    const { value_usd, pnl_usd } = computePositionDerived(p, rates);
    p.value_usd = value_usd;
    p.pnl_usd = pnl_usd;
    sumValueUsd += value_usd;
    sumPnlUsd += pnl_usd;
    costBasisUsd += toUsd(shares * avgCost, ccy, rates);
  }

  const cash = Number(portfolio.cash) || 0;
  portfolio.total_value = cash + sumValueUsd;
  portfolio.cost_basis_usd = costBasisUsd;
  portfolio.total_pnl_usd = sumPnlUsd;
  portfolio.day_pnl = sumPnlUsd;
  portfolio.total_return_pct =
    costBasisUsd > 0 ? (sumPnlUsd / costBasisUsd) * 100 : 0;

  const tv = portfolio.total_value;
  for (const p of portfolio.positions || []) {
    p.weight = tv > 0 ? (p.value_usd / tv) * 100 : 0;
  }

  portfolio.allocation = buildAllocationFromPositions(portfolio, ALLOCATION_PALETTE);
  return portfolio;
}

const ALLOCATION_PALETTE = [
  '#00d4ff',
  '#8b5cf6',
  '#3fb950',
  '#f78166',
  '#f85149',
  '#a371f7',
  '#79c0ff',
  '#ffa657',
];

function hashStr(s) {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h << 5) - h + s.charCodeAt(i);
  return Math.abs(h);
}

/** Build [{ label, value, color }] for chart: tickers by value_usd % + Cash */
export function buildAllocationFromPositions(portfolio, palette = ALLOCATION_PALETTE) {
  if (!portfolio) return [];
  const cash = Number(portfolio.cash) || 0;
  const positions = portfolio.positions || [];
  const slices = [];

  positions.forEach((p, i) => {
    const v = Math.abs(Number(p.value_usd) || 0);
    if (v < 1e-9 && Math.abs(Number(p.shares) || 0) < 1e-9) return;
    const ticker = p.ticker || `pos-${i}`;
    const color = palette[hashStr(ticker) % palette.length];
    slices.push({ label: ticker, value: v, color });
  });

  if (cash > 0) {
    slices.push({ label: 'Cash', value: cash, color: '#484f58' });
  }

  const total = slices.reduce((s, a) => s + a.value, 0);
  if (total <= 0) return [];

  return slices.map((a) => ({
    label: a.label,
    value: (a.value / total) * 100,
    color: a.color,
  }));
}

export function blankPortfolio() {
  return {
    total_value: 0,
    cash: 0,
    day_pnl: 0,
    total_return_pct: 0,
    cost_basis_usd: 0,
    total_pnl_usd: 0,
    positions: [],
    allocation: [],
    metrics: {
      sharpe_ratio: null,
      max_drawdown: null,
      win_rate: null,
      beta: null,
      alpha: null,
      volatility: null,
    },
    win_rate_detail: null,
    sharpe_detail: null,
    max_drawdown_detail: null,
    beta_detail: null,
    alpha_detail: null,
    volatility_detail: null,
  };
}
