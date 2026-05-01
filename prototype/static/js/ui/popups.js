import { state } from '../core/state.js';
import { fmt } from '../utils/formatters.js';

let domRef = null;

function openPopup(html) {
  if (!domRef) return;
  domRef.popupContent.innerHTML = html;
  domRef.popupOverlay.classList.add('active');
}

function closePopup() {
  if (!domRef) return;
  domRef.popupOverlay.classList.remove('active');
}

export function initPopups(DOM) {
  domRef = DOM;
  DOM.popupClose.addEventListener('click', closePopup);
  DOM.popupOverlay.addEventListener('click', (e) => {
    if (e.target === DOM.popupOverlay) closePopup();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closePopup();
  });
}

export function showWinRatePopup() {
  const pf = state.portfolio;
  if (!pf?.win_rate_detail) return;
  const d = pf.win_rate_detail;

  const tradesHtml = d.recent_trades
    .map((t) => {
      const cls = t.result === 'win' ? 'win-row' : 'loss-row';
      const color = t.result === 'win' ? 'green' : 'red';
      return `
      <tr class="${cls}">
        <td style="font-weight:600">${t.ticker}</td>
        <td>${fmt.currencyDec(t.entry)}</td>
        <td>${fmt.currencyDec(t.exit)}</td>
        <td class="${color}">${t.pnl_pct > 0 ? '+' : ''}${t.pnl_pct.toFixed(2)}%</td>
        <td><span style="font-size:10px; text-transform:uppercase; font-weight:700" class="${color}">${t.result}</span></td>
      </tr>
    `;
    })
    .join('');

  openPopup(`
    <div class="popup-title">📈 Win Rate Calculation</div>
    <div class="popup-subtitle">How is ${d.win_rate}% computed?</div>

    <div class="popup-result">
      <div class="popup-result-value">${d.win_rate}%</div>
      <div class="popup-result-label">Overall Win Rate</div>
    </div>

    <div class="popup-formula-box">
      <div class="popup-formula">Win Rate = Winning Trades ÷ Total Trades × 100%</div>
      <div class="popup-formula-sub">
        = <span class="hl-green">${d.winning_trades}</span> ÷ <span class="hl">${d.total_trades}</span> × 100%
      </div>
      <div class="popup-formula-sub">
        = <span class="hl-purple">${(d.winning_trades / d.total_trades).toFixed(4)}</span> × 100%
      </div>
      <div class="popup-formula-sub">
        = <span class="hl-green">${d.win_rate}%</span>
      </div>
    </div>

    <div style="display:flex; gap:12px; margin-bottom:20px">
      <div style="flex:1; text-align:center; padding:12px; background:rgba(63,185,80,0.1); border:1px solid rgba(63,185,80,0.2); border-radius:8px">
        <div style="font-size:24px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${d.winning_trades}</div>
        <div style="font-size:10px; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.5px">Winning Trades</div>
      </div>
      <div style="flex:1; text-align:center; padding:12px; background:rgba(248,81,73,0.1); border:1px solid rgba(248,81,73,0.2); border-radius:8px">
        <div style="font-size:24px; font-weight:700; font-family:var(--font-mono); color:var(--accent-red)">${d.losing_trades}</div>
        <div style="font-size:10px; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.5px">Losing Trades</div>
      </div>
      <div style="flex:1; text-align:center; padding:12px; background:rgba(0,212,255,0.1); border:1px solid rgba(0,212,255,0.2); border-radius:8px">
        <div style="font-size:24px; font-weight:700; font-family:var(--font-mono); color:var(--accent-cyan)">${d.total_trades}</div>
        <div style="font-size:10px; color:var(--text-muted); text-transform:uppercase; letter-spacing:0.5px">Total Trades</div>
      </div>
    </div>

    <div class="popup-divider"></div>
    <div class="popup-section-title">Recent Trades Sample</div>
    <table class="popup-table">
      <thead><tr><th>Ticker</th><th>Entry</th><th>Exit</th><th>P&L</th><th>Result</th></tr></thead>
      <tbody>${tradesHtml}</tbody>
    </table>
  `);
}

export function showSharpePopup() {
  const pf = state.portfolio;
  if (!pf?.sharpe_detail) return;
  const d = pf.sharpe_detail;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const maxAbs = Math.max(...d.monthly_returns.map((v) => Math.abs(v)), 0.1);

  const barsHtml = d.monthly_returns
    .map((v, i) => {
      const pct = (Math.abs(v) / maxAbs) * 100;
      const cls = v >= 0 ? 'positive' : 'negative';
      const color = v >= 0 ? 'green' : 'red';
      return `
      <div class="popup-bar-col">
        <div class="popup-bar-val ${color}">${v > 0 ? '+' : ''}${v}%</div>
        <div class="popup-bar ${cls}" style="height:${pct}%"></div>
        <div class="popup-bar-label">${months[i]}</div>
      </div>
    `;
    })
    .join('');

  const avgReturn = (d.monthly_returns.reduce((a, b) => a + b, 0) / d.monthly_returns.length).toFixed(2);
  const variance = (
    d.monthly_returns.reduce((a, b) => a + Math.pow(b - parseFloat(avgReturn), 2), 0) / d.monthly_returns.length
  ).toFixed(4);
  const monthlyStd = Math.sqrt(parseFloat(variance)).toFixed(2);

  openPopup(`
    <div class="popup-title">⚡ Sharpe Ratio Calculation</div>
    <div class="popup-subtitle">Risk-adjusted return over ${d.period} period</div>

    <div class="popup-result">
      <div class="popup-result-value">${d.sharpe_ratio}</div>
      <div class="popup-result-label">Annualized Sharpe Ratio</div>
    </div>

    <div class="popup-formula-box">
      <div class="popup-formula">Sharpe = (Rp − Rf) ÷ σp</div>
      <div class="popup-formula-sub">
        <span class="hl">Rp</span> = Portfolio Return = <span class="hl-green">${d.portfolio_return}%</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">Rf</span> = Risk-Free Rate (10Y UST) = <span class="hl-orange">${d.risk_free_rate}%</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">σp</span> = Annualized Std Dev = <span class="hl-purple">${d.annualized_std}%</span>
      </div>
    </div>

    <div class="popup-formula-box" style="border-color: rgba(0,212,255,0.25)">
      <div class="popup-section-title" style="margin-bottom:8px; text-align:left">Step-by-step</div>
      <div class="popup-formula-sub" style="text-align:left">
        <strong>Step 1:</strong> Excess Return = Rp − Rf<br>
        &nbsp;&nbsp;= <span class="hl-green">${d.portfolio_return}%</span> − <span class="hl-orange">${d.risk_free_rate}%</span> = <span class="hl">${d.excess_return}%</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 2:</strong> Monthly Std Dev = <span class="hl-purple">${monthlyStd}%</span><br>
        &nbsp;&nbsp;(from ${d.monthly_returns.length} monthly return observations)
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 3:</strong> Annualized σ = Monthly σ × √12<br>
        &nbsp;&nbsp;= <span class="hl-purple">${monthlyStd}%</span> × <span class="hl">3.464</span> ≈ <span class="hl-purple">${d.annualized_std}%</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 4:</strong> Sharpe = ${d.excess_return}% ÷ ${d.annualized_std}%<br>
        &nbsp;&nbsp;= <span class="hl-green">${d.sharpe_ratio}</span>
      </div>
    </div>

    <div class="popup-divider"></div>
    <div class="popup-section-title">Monthly Returns (${d.period})</div>
    <div class="popup-bars">
      ${barsHtml}
    </div>

    <div style="display:flex; gap:12px; margin-top:16px">
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${avgReturn}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Avg Monthly</div>
      </div>
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-purple)">${d.annualized_std}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Annual Vol</div>
      </div>
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-orange)">${d.risk_free_rate}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Risk-Free</div>
      </div>
    </div>
  `);
}

export function showMaxDrawdownPopup() {
  const pf = state.portfolio;
  if (!pf?.max_drawdown_detail) return;
  const d = pf.max_drawdown_detail;

  const seriesHtml = d.drawdown_series
    .map((p) => {
      const barPct = (Math.abs(p.dd_pct) / Math.abs(d.max_drawdown)) * 100;
      const color =
        p.dd_pct <= -5 ? 'var(--accent-red)' : p.dd_pct < 0 ? 'var(--accent-orange)' : 'var(--accent-green)';
      return `
      <div style="display:flex; align-items:center; gap:8px; margin-bottom:4px">
        <span style="font-size:11px; font-family:var(--font-mono); color:var(--text-muted); min-width:80px">${p.date}</span>
        <div style="flex:1; height:14px; background:rgba(255,255,255,0.05); border-radius:3px; overflow:hidden; position:relative">
          <div style="width:${p.dd_pct <= 0 ? barPct : 0}%; height:100%; background:${color}; border-radius:3px; opacity:0.7"></div>
        </div>
        <span style="font-size:11px; font-family:var(--font-mono); min-width:48px; text-align:right" class="${p.dd_pct < 0 ? 'red' : 'green'}">${p.dd_pct > 0 ? '+' : ''}${p.dd_pct.toFixed(2)}%</span>
      </div>
    `;
    })
    .join('');

  openPopup(`
    <div class="popup-title">📉 Max Drawdown Calculation</div>
    <div class="popup-subtitle">Largest peak-to-trough decline</div>

    <div class="popup-result">
      <div class="popup-result-value" style="background:linear-gradient(135deg, var(--accent-red), var(--accent-orange)); -webkit-background-clip:text; color:transparent">${d.max_drawdown}%</div>
      <div class="popup-result-label">Maximum Drawdown</div>
    </div>

    <div class="popup-formula-box">
      <div class="popup-formula">MDD = (Trough − Peak) ÷ Peak × 100%</div>
      <div class="popup-formula-sub">
        = (<span class="hl-orange">${fmt.currency(d.trough_value)}</span> − <span class="hl-green">${fmt.currency(d.peak_value)}</span>) ÷ <span class="hl-green">${fmt.currency(d.peak_value)}</span> × 100%
      </div>
      <div class="popup-formula-sub">
        = <span class="hl-orange">${fmt.currency(d.trough_value - d.peak_value)}</span> ÷ <span class="hl-green">${fmt.currency(d.peak_value)}</span> × 100%
      </div>
      <div class="popup-formula-sub">
        = <span class="hl" style="color:var(--accent-red)">${d.max_drawdown}%</span>
      </div>
    </div>

    <div style="display:flex; gap:12px; margin-bottom:20px">
      <div style="flex:1; text-align:center; padding:12px; background:rgba(63,185,80,0.1); border:1px solid rgba(63,185,80,0.2); border-radius:8px">
        <div style="font-size:14px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${d.peak_date}</div>
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${fmt.currency(d.peak_value)}</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Peak</div>
      </div>
      <div style="flex:1; text-align:center; padding:12px; background:rgba(248,81,73,0.1); border:1px solid rgba(248,81,73,0.2); border-radius:8px">
        <div style="font-size:14px; font-weight:700; font-family:var(--font-mono); color:var(--accent-red)">${d.trough_date}</div>
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-red)">${fmt.currency(d.trough_value)}</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Trough</div>
      </div>
      <div style="flex:1; text-align:center; padding:12px; background:rgba(0,212,255,0.1); border:1px solid rgba(0,212,255,0.2); border-radius:8px">
        <div style="font-size:14px; font-weight:700; font-family:var(--font-mono); color:var(--accent-cyan)">${d.recovery_date}</div>
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-cyan)">${d.recovery_days} days</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Recovery</div>
      </div>
    </div>

    <div class="popup-divider"></div>
    <div class="popup-section-title">Drawdown Timeline</div>
    ${seriesHtml}
  `);
}

export function showBetaPopup() {
  const pf = state.portfolio;
  if (!pf?.beta_detail) return;
  const d = pf.beta_detail;

  const pairsHtml = d.monthly_pairs
    .map((p) => {
      return `
      <tr>
        <td style="color:var(--text-muted)">${p.month}</td>
        <td class="${p.port >= 0 ? 'green' : 'red'}">${p.port > 0 ? '+' : ''}${p.port.toFixed(1)}%</td>
        <td class="${p.bench >= 0 ? 'green' : 'red'}">${p.bench > 0 ? '+' : ''}${p.bench.toFixed(1)}%</td>
      </tr>
    `;
    })
    .join('');

  openPopup(`
    <div class="popup-title">📊 Beta Calculation</div>
    <div class="popup-subtitle">Systematic risk relative to ${d.benchmark} (${d.period})</div>

    <div class="popup-result">
      <div class="popup-result-value">${d.beta}</div>
      <div class="popup-result-label">Portfolio Beta</div>
    </div>

    <div class="popup-formula-box">
      <div class="popup-formula">β = Cov(Rp, Rm) ÷ Var(Rm)</div>
      <div class="popup-formula-sub">
        <span class="hl">Cov(Rp, Rm)</span> = Covariance of portfolio & market = <span class="hl-green">${d.covariance}</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">Var(Rm)</span> = Variance of market returns = <span class="hl-orange">${d.benchmark_variance}</span>
      </div>
    </div>

    <div class="popup-formula-box" style="border-color: rgba(0,212,255,0.25)">
      <div class="popup-section-title" style="margin-bottom:8px; text-align:left">Step-by-step</div>
      <div class="popup-formula-sub" style="text-align:left">
        <strong>Step 1:</strong> Cov(Rp, Rm) = <span class="hl-green">${d.covariance}</span><br>
        &nbsp;&nbsp;(from ${d.monthly_pairs.length} monthly return observations)
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 2:</strong> Var(Rm) = <span class="hl-orange">${d.benchmark_variance}</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 3:</strong> β = ${d.covariance} ÷ ${d.benchmark_variance}<br>
        &nbsp;&nbsp;= <span class="hl-green">${d.beta}</span>
      </div>
    </div>

    <div style="display:flex; gap:12px; margin-bottom:20px">
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${d.portfolio_return}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Portfolio Return</div>
      </div>
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-purple)">${d.benchmark_return}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">${d.benchmark} Return</div>
      </div>
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-cyan)">${d.correlation}</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Correlation</div>
      </div>
    </div>

    <div class="popup-divider"></div>
    <div class="popup-section-title">Monthly Returns Comparison</div>
    <table class="popup-table">
      <thead><tr><th>Month</th><th>Portfolio</th><th>${d.benchmark}</th></tr></thead>
      <tbody>${pairsHtml}</tbody>
    </table>

    <div style="margin-top:16px; padding:12px; background:rgba(139,92,246,0.1); border:1px solid rgba(139,92,246,0.2); border-radius:8px; font-size:12px; color:var(--text-muted)">
      💡 <strong style="color:var(--accent-purple)">Interpretation:</strong> ${d.interpretation}
    </div>
  `);
}

export function showAlphaPopup() {
  const pf = state.portfolio;
  if (!pf?.alpha_detail) return;
  const d = pf.alpha_detail;

  openPopup(`
    <div class="popup-title">🎯 Alpha (Jensen's Alpha)</div>
    <div class="popup-subtitle">Excess return vs. risk-adjusted expectation (${d.period})</div>

    <div class="popup-result">
      <div class="popup-result-value" style="background:linear-gradient(135deg, var(--accent-green), var(--accent-cyan)); -webkit-background-clip:text; color:transparent">+${d.alpha}%</div>
      <div class="popup-result-label">Jensen's Alpha</div>
    </div>

    <div class="popup-formula-box">
      <div class="popup-formula">α = Rp − [Rf + β × (Rm − Rf)]</div>
      <div class="popup-formula-sub">
        <span class="hl">Rp</span> = Portfolio Return = <span class="hl-green">${d.portfolio_return}%</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">Rf</span> = Risk-Free Rate = <span class="hl-orange">${d.risk_free_rate}%</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">β</span> = Portfolio Beta = <span class="hl-purple">${d.beta}</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">Rm</span> = Market Return (S&P 500) = <span class="hl">${d.benchmark_return}%</span>
      </div>
    </div>

    <div class="popup-formula-box" style="border-color: rgba(0,212,255,0.25)">
      <div class="popup-section-title" style="margin-bottom:8px; text-align:left">Step-by-step</div>
      <div class="popup-formula-sub" style="text-align:left">
        <strong>Step 1:</strong> Market Risk Premium = Rm − Rf<br>
        &nbsp;&nbsp;= <span class="hl">${d.benchmark_return}%</span> − <span class="hl-orange">${d.risk_free_rate}%</span> = <span class="hl-green">${(d.benchmark_return - d.risk_free_rate).toFixed(2)}%</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 2:</strong> Expected Return = Rf + β × (Rm − Rf)<br>
        &nbsp;&nbsp;= <span class="hl-orange">${d.risk_free_rate}%</span> + <span class="hl-purple">${d.beta}</span> × <span class="hl-green">${(d.benchmark_return - d.risk_free_rate).toFixed(2)}%</span><br>
        &nbsp;&nbsp;= <span class="hl-orange">${d.risk_free_rate}%</span> + <span class="hl">${(d.beta * (d.benchmark_return - d.risk_free_rate)).toFixed(2)}%</span><br>
        &nbsp;&nbsp;= <span class="hl-purple">${d.expected_return}%</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 3:</strong> α = Rp − Expected Return<br>
        &nbsp;&nbsp;= <span class="hl-green">${d.portfolio_return}%</span> − <span class="hl-purple">${d.expected_return}%</span><br>
        &nbsp;&nbsp;= <span class="hl-green">+${d.alpha}%</span>
      </div>
    </div>

    <div style="display:flex; gap:12px; margin-bottom:16px">
      <div style="flex:1; text-align:center; padding:12px; background:rgba(63,185,80,0.1); border:1px solid rgba(63,185,80,0.2); border-radius:8px">
        <div style="font-size:20px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${d.portfolio_return}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Actual Return</div>
      </div>
      <div style="flex:1; text-align:center; padding:12px; background:rgba(139,92,246,0.1); border:1px solid rgba(139,92,246,0.2); border-radius:8px">
        <div style="font-size:20px; font-weight:700; font-family:var(--font-mono); color:var(--accent-purple)">${d.expected_return}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Expected (CAPM)</div>
      </div>
      <div style="flex:1; text-align:center; padding:12px; background:rgba(0,212,255,0.1); border:1px solid rgba(0,212,255,0.2); border-radius:8px">
        <div style="font-size:20px; font-weight:700; font-family:var(--font-mono); color:var(--accent-cyan)">+${d.alpha}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Alpha (excess)</div>
      </div>
    </div>

    <div style="padding:12px; background:rgba(63,185,80,0.1); border:1px solid rgba(63,185,80,0.2); border-radius:8px; font-size:12px; color:var(--text-muted)">
      💡 <strong style="color:var(--accent-green)">Interpretation:</strong> ${d.interpretation}
    </div>
  `);
}

export function showVolatilityPopup() {
  const pf = state.portfolio;
  if (!pf?.volatility_detail) return;
  const d = pf.volatility_detail;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const maxAbs = Math.max(...d.monthly_returns.map((v) => Math.abs(v)), 0.1);

  const barsHtml = d.monthly_returns
    .map((v, i) => {
      const pct = (Math.abs(v) / maxAbs) * 100;
      const cls = v >= 0 ? 'positive' : 'negative';
      const color = v >= 0 ? 'green' : 'red';
      return `
      <div class="popup-bar-col">
        <div class="popup-bar-val ${color}">${v > 0 ? '+' : ''}${v}%</div>
        <div class="popup-bar ${cls}" style="height:${pct}%"></div>
        <div class="popup-bar-label">${months[i]}</div>
      </div>
    `;
    })
    .join('');

  const mean = d.avg_monthly_return;
  const sumSqDiffs = d.monthly_returns.reduce((a, r) => a + Math.pow(r - mean, 2), 0);
  const variance = (sumSqDiffs / d.monthly_returns.length).toFixed(4);

  openPopup(`
    <div class="popup-title">🌊 Volatility Calculation</div>
    <div class="popup-subtitle">Annualized price fluctuation measure (${d.period})</div>

    <div class="popup-result">
      <div class="popup-result-value" style="background:linear-gradient(135deg, var(--accent-orange), var(--accent-red)); -webkit-background-clip:text; color:transparent">${d.annualized_volatility}%</div>
      <div class="popup-result-label">Annualized Volatility</div>
    </div>

    <div class="popup-formula-box">
      <div class="popup-formula">σ_annual = σ_monthly × √12</div>
      <div class="popup-formula-sub">
        <span class="hl">σ_monthly</span> = Std Dev of monthly returns = <span class="hl-purple">${d.monthly_std}%</span>
      </div>
      <div class="popup-formula-sub">
        <span class="hl">√12</span> = Annualization factor = <span class="hl">3.464</span>
      </div>
    </div>

    <div class="popup-formula-box" style="border-color: rgba(0,212,255,0.25)">
      <div class="popup-section-title" style="margin-bottom:8px; text-align:left">Step-by-step</div>
      <div class="popup-formula-sub" style="text-align:left">
        <strong>Step 1:</strong> Mean monthly return (μ) = Σ(Ri) ÷ n<br>
        &nbsp;&nbsp;= ${d.monthly_returns.join(' + ')} ÷ ${d.monthly_returns.length}<br>
        &nbsp;&nbsp;= <span class="hl-green">${mean.toFixed(2)}%</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 2:</strong> Variance = Σ(Ri − μ)² ÷ n<br>
        &nbsp;&nbsp;= <span class="hl-purple">${variance}</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 3:</strong> Monthly σ = √Variance<br>
        &nbsp;&nbsp;= √<span class="hl-purple">${variance}</span> = <span class="hl-purple">${d.monthly_std}%</span>
      </div>
      <div class="popup-formula-sub" style="text-align:left; margin-top:8px">
        <strong>Step 4:</strong> Annualized σ = Monthly σ × √12<br>
        &nbsp;&nbsp;= <span class="hl-purple">${d.monthly_std}%</span> × <span class="hl">3.464</span><br>
        &nbsp;&nbsp;= <span class="hl-orange">${d.annualized_volatility}%</span>
      </div>
    </div>

    <div class="popup-divider"></div>
    <div class="popup-section-title">Monthly Return Distribution</div>
    <div class="popup-bars">
      ${barsHtml}
    </div>

    <div style="display:flex; gap:12px; margin-top:16px">
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-green)">${mean.toFixed(2)}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Avg Monthly</div>
      </div>
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-purple)">${d.daily_std}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">Daily σ</div>
      </div>
      <div style="flex:1; text-align:center; padding:10px; background:rgba(0,0,0,0.3); border-radius:8px; border:1px solid var(--border-color)">
        <div style="font-size:16px; font-weight:700; font-family:var(--font-mono); color:var(--accent-orange)">${d.benchmark_volatility}%</div>
        <div style="font-size:9px; color:var(--text-muted); text-transform:uppercase">S&P 500 Vol</div>
      </div>
    </div>

    <div style="margin-top:16px; padding:12px; background:rgba(247,129,102,0.1); border:1px solid rgba(247,129,102,0.2); border-radius:8px; font-size:12px; color:var(--text-muted)">
      💡 <strong style="color:var(--accent-orange)">Interpretation:</strong> ${d.interpretation}
    </div>
  `);
}

/** Portfolio risk-metric rows → popup; rows only bind when `pf[detailKey]` is non-null. */
export const metricPopupMap = {
  sharpe_ratio: { fn: showSharpePopup, key: 'sharpe_detail' },
  max_drawdown: { fn: showMaxDrawdownPopup, key: 'max_drawdown_detail' },
  win_rate: { fn: showWinRatePopup, key: 'win_rate_detail' },
  beta: { fn: showBetaPopup, key: 'beta_detail' },
  alpha: { fn: showAlphaPopup, key: 'alpha_detail' },
  volatility: { fn: showVolatilityPopup, key: 'volatility_detail' },
};
