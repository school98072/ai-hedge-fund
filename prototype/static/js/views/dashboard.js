import { state } from '../core/state.js';
import { fmt } from '../utils/formatters.js';
import { showSharpePopup, showWinRatePopup } from '../ui/popups.js';

export function initClock(DOM) {
  const updateClock = () => {
    const now = new Date();
    const nyTime = now.toLocaleTimeString('en-US', {
      hour12: false,
      timeZone: 'America/New_York',
    });
    const nyTz = now
      .toLocaleString('en-US', {
        timeZone: 'America/New_York',
        timeZoneName: 'short',
      })
      .split(' ')
      .pop();
    const hkTime = now.toLocaleTimeString('en-US', {
      hour12: false,
      timeZone: 'Asia/Hong_Kong',
    });
    DOM.clock.textContent = nyTime + ' ' + nyTz + '  |  ' + hkTime + ' HKT';
  };
  updateClock();
  setInterval(updateClock, 1000);
}

function formatMetricVal(k, v) {
  if (v === null || v === undefined) return '—';
  if (typeof v === 'number' && !k.includes('ratio') && !k.includes('beta') && !k.includes('alpha')) {
    return `${v}%`;
  }
  return String(v);
}

export function renderDashboard(DOM) {
  if (!state.portfolio || !state.market || !state.agents.length) return;

  DOM.statAum.textContent = fmt.currency(state.portfolio.total_value);
  DOM.statAgents.textContent = state.agents.length;
  const m = state.portfolio.metrics || {};
  DOM.statWinrate.textContent = formatMetricVal('win_rate', m.win_rate);
  DOM.statSharpe.textContent = formatMetricVal('sharpe_ratio', m.sharpe_ratio);

  if (!state.dashboardCardsBound) {
    state.dashboardCardsBound = true;
    document.getElementById('stat-winrate-card')?.addEventListener('click', showWinRatePopup);
    document.getElementById('stat-sharpe-card')?.addEventListener('click', showSharpePopup);
  }

  renderTickerTape(DOM);
  renderMarketGrid(DOM);

  DOM.agentChips.innerHTML = state.agents
    .map(
      (a) => `
    <div class="agent-chip">
      <span>${a.icon}</span> ${a.name}
    </div>
  `
    )
    .join('');
}

export function renderTickerTape(DOM) {
  if (!state.market) return;
  const content = Object.entries(state.market)
    .map(([ticker, data]) => {
      const colorClass = data.change >= 0 ? 'green' : 'red';
      return `
      <div class="ticker-item">
        <span class="ticker-sym">${ticker}</span>
        <span>${fmt.currencyDec(data.price)}</span>
        <span class="${colorClass}">${fmt.pct(data.change_pct)}</span>
      </div>
    `;
    })
    .join('<span style="color:var(--text-muted); margin: 0 12px">•</span>');

  DOM.tickerTape.innerHTML =
    content + '<span style="color:var(--text-muted); margin: 0 12px">•</span>' + content;
}

function drawSparkline(canvas, data, isPositive) {
  if (!data?.length) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;

  ctx.clearRect(0, 0, w, h);

  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;

  ctx.beginPath();
  data.forEach((val, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - ((val - min) / range) * h;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });

  ctx.strokeStyle = isPositive ? '#3fb950' : '#f85149';
  ctx.lineWidth = 2;
  ctx.stroke();

  const gradient = ctx.createLinearGradient(0, 0, 0, h);
  gradient.addColorStop(0, isPositive ? 'rgba(63, 185, 80, 0.2)' : 'rgba(248, 81, 73, 0.2)');
  gradient.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.lineTo(w, h);
  ctx.lineTo(0, h);
  ctx.fillStyle = gradient;
  ctx.fill();
}

export function renderMarketGrid(DOM) {
  if (!state.market) return;
  DOM.marketGrid.innerHTML = Object.entries(state.market)
    .map(([ticker, data]) => {
      const colorClass = data.change >= 0 ? 'green' : 'red';
      return `
      <div class="market-card">
        <div class="mc-header">
          <div>
            <div class="mc-sym">${ticker}</div>
            <div style="font-size:11px; color:var(--text-muted)">${data.name}</div>
          </div>
          <div style="text-align:right">
            <div class="mc-price">${fmt.currencyDec(data.price)}</div>
            <div style="font-size:12px" class="${colorClass}">${fmt.pct(data.change_pct)}</div>
          </div>
        </div>
        <canvas class="mc-spark" width="280" height="40" id="spark-${ticker}"></canvas>
      </div>
    `;
    })
    .join('');

  Object.entries(state.market).forEach(([ticker, data]) => {
    const canvas = document.getElementById(`spark-${ticker}`);
    if (canvas && data.sparkline?.length) {
      drawSparkline(canvas, data.sparkline, data.change >= 0);
    }
  });
}
