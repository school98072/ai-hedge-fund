import { state } from '../core/state.js';

const METRIC_CONFIG = {
  sharpe_ratio: {
    title: 'Sharpe Ratio',
    detailKey: 'sharpe_detail',
    fields: [
      { key: 'portfolio_return', label: 'Portfolio Return (%)', type: 'number', step: 'any' },
      { key: 'risk_free_rate', label: 'Risk-Free Rate (%)', type: 'number', step: 'any' },
      { key: 'annualized_std', label: 'Annualized Std Dev (%)', type: 'number', step: 'any' },
    ],
    apply: (v) => {
      const excess = v.portfolio_return - v.risk_free_rate;
      const sharpe = v.annualized_std !== 0 ? excess / v.annualized_std : 0;
      return {
        metricValue: Number(sharpe.toFixed(2)),
        detailPatch: {
          portfolio_return: v.portfolio_return,
          risk_free_rate: v.risk_free_rate,
          excess_return: Number(excess.toFixed(2)),
          annualized_std: v.annualized_std,
          sharpe_ratio: Number(sharpe.toFixed(2)),
        },
      };
    },
  },
  max_drawdown: {
    title: 'Max Drawdown',
    detailKey: 'max_drawdown_detail',
    fields: [
      { key: 'peak_value', label: 'Peak Value (USD)', type: 'number', step: 'any' },
      { key: 'peak_date', label: 'Peak Date', type: 'text' },
      { key: 'trough_value', label: 'Trough Value (USD)', type: 'number', step: 'any' },
      { key: 'trough_date', label: 'Trough Date', type: 'text' },
      { key: 'recovery_date', label: 'Recovery Date', type: 'text' },
      { key: 'recovery_days', label: 'Recovery Days', type: 'number', step: '1' },
    ],
    apply: (v, currentDetail) => {
      const mdd = v.peak_value !== 0 ? ((v.trough_value - v.peak_value) / v.peak_value) * 100 : 0;
      return {
        metricValue: Number(mdd.toFixed(2)),
        detailPatch: {
          max_drawdown: Number(mdd.toFixed(2)),
          peak_value: v.peak_value,
          peak_date: v.peak_date,
          trough_value: v.trough_value,
          trough_date: v.trough_date,
          recovery_date: v.recovery_date,
          recovery_days: v.recovery_days,
          drawdown_series: Array.isArray(currentDetail?.drawdown_series)
            ? currentDetail.drawdown_series
            : [],
        },
      };
    },
  },
  win_rate: {
    title: 'Win Rate',
    detailKey: 'win_rate_detail',
    fields: [
      { key: 'total_trades', label: 'Total Trades', type: 'number', step: '1' },
      { key: 'winning_trades', label: 'Winning Trades', type: 'number', step: '1' },
    ],
    apply: (v, currentDetail) => {
      const total = Math.max(0, Math.round(v.total_trades));
      const wins = Math.max(0, Math.min(total, Math.round(v.winning_trades)));
      const losses = total - wins;
      const wr = total > 0 ? (wins / total) * 100 : 0;
      return {
        metricValue: Number(wr.toFixed(2)),
        detailPatch: {
          total_trades: total,
          winning_trades: wins,
          losing_trades: losses,
          win_rate: Number(wr.toFixed(2)),
          recent_trades: Array.isArray(currentDetail?.recent_trades) ? currentDetail.recent_trades : [],
        },
      };
    },
  },
  beta: {
    title: 'Beta',
    detailKey: 'beta_detail',
    fields: [
      { key: 'benchmark', label: 'Benchmark', type: 'text' },
      { key: 'period', label: 'Period', type: 'text' },
      { key: 'portfolio_return', label: 'Portfolio Return (%)', type: 'number', step: 'any' },
      { key: 'benchmark_return', label: 'Benchmark Return (%)', type: 'number', step: 'any' },
      { key: 'covariance', label: 'Covariance', type: 'number', step: 'any' },
      { key: 'benchmark_variance', label: 'Benchmark Variance', type: 'number', step: 'any' },
      { key: 'correlation', label: 'Correlation', type: 'number', step: 'any' },
    ],
    apply: (v, currentDetail) => {
      const beta = v.benchmark_variance !== 0 ? v.covariance / v.benchmark_variance : 0;
      return {
        metricValue: Number(beta.toFixed(2)),
        detailPatch: {
          benchmark: v.benchmark || 'Benchmark',
          period: v.period || '1Y',
          portfolio_return: v.portfolio_return,
          benchmark_return: v.benchmark_return,
          covariance: v.covariance,
          benchmark_variance: v.benchmark_variance,
          correlation: v.correlation,
          beta: Number(beta.toFixed(2)),
          interpretation:
            beta >= 1
              ? `Portfolio is ${(beta - 1) * 100 >= 0 ? '+' : ''}${((beta - 1) * 100).toFixed(0)}% more volatile than benchmark`
              : `Portfolio is ${((1 - beta) * 100).toFixed(0)}% less volatile than benchmark`,
          monthly_pairs: Array.isArray(currentDetail?.monthly_pairs) ? currentDetail.monthly_pairs : [],
        },
      };
    },
  },
  alpha: {
    title: 'Alpha',
    detailKey: 'alpha_detail',
    fields: [
      { key: 'period', label: 'Period', type: 'text' },
      { key: 'portfolio_return', label: 'Portfolio Return (%)', type: 'number', step: 'any' },
      { key: 'risk_free_rate', label: 'Risk-Free Rate (%)', type: 'number', step: 'any' },
      { key: 'benchmark_return', label: 'Benchmark Return (%)', type: 'number', step: 'any' },
      { key: 'beta', label: 'Beta', type: 'number', step: 'any' },
    ],
    apply: (v) => {
      const expected = v.risk_free_rate + v.beta * (v.benchmark_return - v.risk_free_rate);
      const alpha = v.portfolio_return - expected;
      return {
        metricValue: Number(alpha.toFixed(2)),
        detailPatch: {
          period: v.period || '1Y',
          portfolio_return: v.portfolio_return,
          risk_free_rate: v.risk_free_rate,
          benchmark_return: v.benchmark_return,
          beta: v.beta,
          expected_return: Number(expected.toFixed(2)),
          alpha: Number(alpha.toFixed(2)),
          interpretation:
            alpha >= 0
              ? `Portfolio outperformed expected risk-adjusted return by ${alpha.toFixed(2)}%`
              : `Portfolio underperformed expected risk-adjusted return by ${Math.abs(alpha).toFixed(2)}%`,
        },
      };
    },
  },
  volatility: {
    title: 'Volatility',
    detailKey: 'volatility_detail',
    fields: [
      { key: 'period', label: 'Period', type: 'text' },
      { key: 'monthly_std', label: 'Monthly Std Dev (%)', type: 'number', step: 'any' },
      { key: 'benchmark_volatility', label: 'Benchmark Volatility (%)', type: 'number', step: 'any' },
    ],
    apply: (v, currentDetail) => {
      const annualized = v.monthly_std * Math.sqrt(12);
      const monthlyReturns = Array.isArray(currentDetail?.monthly_returns) ? currentDetail.monthly_returns : [];
      const avgMonthly =
        monthlyReturns.length > 0 ? monthlyReturns.reduce((a, b) => a + b, 0) / monthlyReturns.length : 0;
      return {
        metricValue: Number(annualized.toFixed(2)),
        detailPatch: {
          period: v.period || '1Y',
          monthly_std: v.monthly_std,
          annualized_volatility: Number(annualized.toFixed(2)),
          benchmark_volatility: v.benchmark_volatility,
          avg_monthly_return: Number(avgMonthly.toFixed(2)),
          daily_std: Number((annualized / Math.sqrt(252)).toFixed(2)),
          monthly_returns: monthlyReturns,
          interpretation:
            annualized > v.benchmark_volatility
              ? 'Portfolio volatility is above benchmark'
              : 'Portfolio volatility is below benchmark',
        },
      };
    },
  },
};

function defaultDetail(metricKey) {
  switch (metricKey) {
    case 'sharpe_ratio':
      return { portfolio_return: 0, risk_free_rate: 0, annualized_std: 1, excess_return: 0, sharpe_ratio: 0 };
    case 'max_drawdown':
      return {
        peak_value: 0,
        peak_date: '',
        trough_value: 0,
        trough_date: '',
        recovery_date: '',
        recovery_days: 0,
        max_drawdown: 0,
        drawdown_series: [],
      };
    case 'win_rate':
      return { total_trades: 0, winning_trades: 0, losing_trades: 0, win_rate: 0, recent_trades: [] };
    case 'beta':
      return {
        benchmark: 'S&P 500',
        period: '1Y',
        portfolio_return: 0,
        benchmark_return: 0,
        covariance: 0,
        benchmark_variance: 1,
        correlation: 0,
        beta: 0,
        interpretation: 'Portfolio beta neutral to benchmark',
        monthly_pairs: [],
      };
    case 'alpha':
      return {
        period: '1Y',
        portfolio_return: 0,
        risk_free_rate: 0,
        benchmark_return: 0,
        beta: 0,
        expected_return: 0,
        alpha: 0,
        interpretation: 'No alpha',
      };
    case 'volatility':
      return {
        period: '1Y',
        monthly_std: 0,
        annualized_volatility: 0,
        benchmark_volatility: 0,
        avg_monthly_return: 0,
        daily_std: 0,
        monthly_returns: [],
        interpretation: 'Volatility not configured',
      };
    default:
      return {};
  }
}

function readInputValue(input, type) {
  if (type === 'number') {
    const n = Number(input.value);
    return Number.isFinite(n) ? n : 0;
  }
  return input.value.trim();
}

let activeOverlay = null;

function getFieldRoot() {
  return activeOverlay || document;
}

export function closeMetricEditor(DOM) {
  if (activeOverlay) {
    activeOverlay.remove();
    activeOverlay = null;
  }
  if (DOM?.metricEditPanel) {
    DOM.metricEditPanel.hidden = true;
    DOM.metricEditPanel.innerHTML = '';
  }
}

export function openMetricEditor(DOM, metricKey, onSaved) {
  if (!state.portfolio) return;
  const cfg = METRIC_CONFIG[metricKey];
  if (!cfg) return;

  closeMetricEditor(DOM);
  const pf = state.portfolio;
  const currentDetail = pf[cfg.detailKey] || defaultDetail(metricKey);
  const fieldsHtml = cfg.fields
    .map((field) => {
      const value = currentDetail[field.key] ?? '';
      const safeValue = field.type === 'number' ? String(Number(value) || 0) : String(value);
      return `
      <label class="metric-edit-field">
        <span>${field.label}</span>
        <input
          data-field="${field.key}"
          type="${field.type || 'text'}"
          ${field.step ? `step="${field.step}"` : ''}
          value="${safeValue.replace(/"/g, '&quot;')}"
          class="tag-input metric-edit-input"
        >
      </label>
    `;
    })
    .join('');

  activeOverlay = document.createElement('div');
  activeOverlay.className = 'metric-edit-overlay';
  activeOverlay.innerHTML = `
    <div class="metric-edit-modal" role="dialog" aria-modal="true" aria-label="Edit ${cfg.title}">
      <div class="metric-edit-head">
        <div class="metric-edit-title">Edit ${cfg.title}</div>
        <button type="button" class="metric-edit-close" aria-label="Close">×</button>
      </div>
      <div class="metric-edit-grid">${fieldsHtml}</div>
      <div class="metric-edit-actions">
        <button type="button" class="filter-btn metric-edit-cancel">Cancel</button>
        <button type="button" class="filter-btn active metric-edit-save">Save</button>
      </div>
    </div>
  `;
  document.body.appendChild(activeOverlay);

  const readValues = () => {
    const out = {};
    cfg.fields.forEach((f) => {
      const input = getFieldRoot().querySelector(`[data-field="${f.key}"]`);
      out[f.key] = readInputValue(input, f.type);
    });
    return out;
  };

  const onCancel = () => closeMetricEditor(DOM);
  const onSave = () => {
    const values = readValues();
    const { metricValue, detailPatch } = cfg.apply(values, currentDetail);
    if (!pf.metrics) pf.metrics = {};
    pf.metrics[metricKey] = metricValue;
    pf[cfg.detailKey] = { ...(pf[cfg.detailKey] || defaultDetail(metricKey)), ...detailPatch };
    closeMetricEditor(DOM);
    if (typeof onSaved === 'function') onSaved();
  };

  activeOverlay.querySelector('.metric-edit-close')?.addEventListener('click', onCancel);
  activeOverlay.querySelector('.metric-edit-cancel')?.addEventListener('click', onCancel);
  activeOverlay.querySelector('.metric-edit-save')?.addEventListener('click', onSave);
  activeOverlay.querySelector('.metric-edit-grid input')?.focus();
}

