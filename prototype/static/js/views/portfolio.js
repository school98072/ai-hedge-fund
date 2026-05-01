import { state } from '../core/state.js';
import { fmt } from '../utils/formatters.js';
import { apiClient } from '../services/api-client.js';
import {
  recalcPortfolio,
  blankPortfolio,
  toUsd,
} from '../utils/portfolio-calc.js';
import { metricPopupMap } from '../ui/popups.js';
import { closeMetricEditor, openMetricEditor } from './metrics-config.js';

let quoteIntervalId = null;

function recalcAndRender(DOM) {
  if (!state.portfolio || !state.fx?.rates) return;
  recalcPortfolio(state.portfolio, state.fx.rates);
  renderPortfolio(DOM);
}

export function renderAllocChart(DOM, alloc) {
  const canvas = DOM.allocChart;
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  const cx = w / 2;
  const cy = h / 2;
  const r = Math.min(cx, cy) - 10;

  ctx.clearRect(0, 0, w, h);

  if (!alloc?.length) {
    DOM.allocLegend.innerHTML =
      '<span style="color:var(--text-muted);font-size:12px">No positions — add holdings or set cash</span>';
    return;
  }

  let total = alloc.reduce((sum, a) => sum + a.value, 0);
  if (total <= 0) {
    DOM.allocLegend.innerHTML =
      '<span style="color:var(--text-muted);font-size:12px">No allocation</span>';
    return;
  }

  let startAngle = -Math.PI / 2;

  alloc.forEach((a) => {
    const sliceAngle = (a.value / total) * 2 * Math.PI;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, r, startAngle, startAngle + sliceAngle);
    ctx.closePath();
    ctx.fillStyle = a.color;
    ctx.fill();

    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(startAngle) * r, cy + Math.sin(startAngle) * r);
    ctx.strokeStyle = '#18181b';
    ctx.lineWidth = 2;
    ctx.stroke();

    startAngle += sliceAngle;
  });

  ctx.globalCompositeOperation = 'destination-out';
  ctx.beginPath();
  ctx.arc(cx, cy, r * 0.65, 0, 2 * Math.PI);
  ctx.fill();
  ctx.globalCompositeOperation = 'source-over';

  DOM.allocLegend.innerHTML = alloc
    .map(
      (a) => `
    <div class="legend-item">
      <div class="legend-label">
        <div class="legend-color" style="background:${a.color}"></div>
        ${a.label}
      </div>
      <div class="legend-val">${a.value.toFixed(1)}%</div>
    </div>
  `
    )
    .join('');
}

function formatMetricCell(k, v) {
  if (v === null || v === undefined) return '—';
  if (typeof v === 'number' && !k.includes('ratio') && !k.includes('beta') && !k.includes('alpha')) {
    return `${v}%`;
  }
  return String(v);
}

export function renderPortfolio(DOM) {
  if (!state.portfolio) return;
  const pf = state.portfolio;

  if (state.fx?.rates) {
    recalcPortfolio(pf, state.fx.rates);
  }

  DOM.pfValue.textContent = fmt.currency(pf.total_value || 0);
  const pnl = pf.day_pnl ?? pf.total_pnl_usd ?? 0;
  DOM.pfPnl.textContent = (pnl >= 0 ? '+' : '') + fmt.currency(pnl);
  DOM.pfPnl.className = 'stat-value mono ' + (pnl >= 0 ? 'green' : 'red');
  DOM.pfCash.textContent = fmt.currency(pf.cash || 0);
  const ret = pf.total_return_pct ?? 0;
  DOM.pfReturn.textContent = fmt.pct(ret);
  DOM.pfReturn.className = 'stat-value mono ' + (ret >= 0 ? 'green' : 'red');

  DOM.holdingsBody.innerHTML = (pf.positions || [])
    .map((p) => {
      const ticker = p.ticker || '';
      const letter = ticker[0] || '?';
      const pnlUsd = p.pnl_usd ?? 0;
      const isPos = pnlUsd >= 0;
      const valUsd = p.value_usd ?? 0;
      return `
      <tr>
        <td class="ticker-cell">
          <button
            type="button"
            class="holding-delete-btn"
            data-del="${ticker}"
            title="Remove ${ticker}"
            aria-label="Remove ${ticker}"
            style="width:20px;height:20px;border:1px solid var(--border-color);border-radius:6px;background:rgba(248,81,73,0.08);color:var(--accent-red);font-size:12px;line-height:1;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;"
          >×</button>
          <div style="width:24px; height:24px; border-radius:4px; background:var(--bg-hover); display:flex; align-items:center; justify-content:center; font-size:10px;">${letter}</div>
          ${ticker}
        </td>
        <td>${fmt.num(p.shares)}</td>
        <td class="mono" style="font-size:11px; color:var(--text-muted)">${p.currency || 'USD'}</td>
        <td>${fmt.money(p.avg_cost, p.currency)}</td>
        <td>${fmt.money(p.current, p.currency)}</td>
        <td class="mono">${fmt.currency(valUsd)}</td>
        <td class="${isPos ? 'green' : 'red'}">${isPos ? '+' : ''}${fmt.currency(pnlUsd)}</td>
        <td>${(p.weight ?? 0).toFixed(1)}%</td>
      </tr>
    `;
    })
    .join('');

  DOM.metricsList.innerHTML = Object.entries(pf.metrics || {})
    .map(
      ([k, v]) => `
    <div class="metric-row" data-metric="${k}">
      <span class="metric-label">${k.replace(/_/g, ' ').toUpperCase()}</span>
      <span class="metric-val">${formatMetricCell(k, v)}</span>
      <button type="button" class="metric-edit-btn" data-edit="${k}" title="Edit metric">✎</button>
    </div>
  `
    )
    .join('');

  DOM.metricsList.querySelectorAll('.metric-row').forEach((row) => {
    const key = row.dataset.metric;
    const entry = metricPopupMap[key];
    const editBtn = row.querySelector('.metric-edit-btn');

    editBtn?.addEventListener('click', (event) => {
      event.stopPropagation();
      openMetricEditor(DOM, key, () => renderPortfolio(DOM));
    });

    if (entry && pf[entry.key]) {
      row.classList.add('popup-enabled');
      row.style.cursor = 'pointer';
      row.addEventListener('click', () => entry.fn());
    }
  });

  DOM.holdingsBody.querySelectorAll('.holding-delete-btn').forEach((btn) => {
    btn.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopPropagation();
      const t = btn.dataset.del;
      if (!t || !state.portfolio?.positions) return;
      state.portfolio.positions = state.portfolio.positions.filter((p) => p.ticker !== t);
      if (state.fx?.rates) {
        recalcPortfolio(state.portfolio, state.fx.rates);
      }
      renderPortfolio(DOM);
    });
  });

  renderAllocChart(DOM, pf.allocation || []);
}

function initClearAll(DOM) {
  DOM.clearHoldingsBtn?.addEventListener('click', () => {
    if (
      !confirm(
        'Clear ALL portfolio data (holdings, cash, P&L, and demo risk metrics)? This cannot be undone.'
      )
    ) {
      return;
    }
    state.portfolio = blankPortfolio();
    if (state.fx?.rates) {
      recalcPortfolio(state.portfolio, state.fx.rates);
    }
    closeMetricEditor(DOM);
    renderPortfolio(DOM);
  });
}

function initCashEdit(DOM) {
  const card = DOM.pfCashCard;
  if (!card) return;
  card.style.cursor = 'pointer';
  card.title = 'Click to edit cash (USD)';

  card.addEventListener('click', (e) => {
    if (e.target.closest('input') || e.target.closest('button')) return;
    if (!state.portfolio || card.dataset.editing === '1') return;
    card.dataset.editing = '1';

    const statBody = DOM.pfCash.closest('.stat-body');
    if (!statBody) return;

    const statVal = DOM.pfCash;
    const cur = Number(state.portfolio.cash) || 0;
    statVal.style.display = 'none';

    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:8px;align-items:center;margin-top:4px;flex-wrap:wrap';
    const input = document.createElement('input');
    input.type = 'number';
    input.step = 'any';
    input.className = 'tag-input';
    input.style.cssText = 'flex:1;min-width:100px;font-size:14px';
    input.value = String(cur);

    const save = document.createElement('button');
    save.type = 'button';
    save.className = 'filter-btn';
    save.textContent = 'Save';
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.className = 'filter-btn';
    cancel.textContent = 'Cancel';

    row.appendChild(input);
    row.appendChild(save);
    row.appendChild(cancel);
    statBody.appendChild(row);
    input.focus();

    const teardown = () => {
      row.remove();
      statVal.style.display = '';
      delete card.dataset.editing;
    };

    const apply = () => {
      const v = parseFloat(input.value);
      if (!Number.isNaN(v)) {
        state.portfolio.cash = v;
        recalcAndRender(DOM);
      }
      teardown();
    };

    save.addEventListener('click', apply);
    cancel.addEventListener('click', () => teardown());
    input.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') apply();
      if (ev.key === 'Escape') teardown();
    });
  });
}

export function initPortfolioForm(DOM) {
  if (!DOM.addHoldingBtn) return;

  const tickerInput = document.getElementById('holding-ticker');
  const sharesInput = document.getElementById('holding-shares');
  const avgCostInput = document.getElementById('holding-avg-cost');
  const currencyInput = document.getElementById('holding-currency');
  const currentPriceInput = document.getElementById('holding-current-price');
  let selectedTickerPrice = null;
  let selectedTickerCurrency = 'USD';
  let searchTimeout = null;

  const inferCurrencyFromTicker = (sym) => {
    const s = String(sym || '').toUpperCase();
    if (s.endsWith('.TW')) return 'NTD';
    if (s.endsWith('.HK')) return 'HKD';
    if (s.endsWith('.SS') || s.endsWith('.SZ')) return 'CNY';
    if (s.endsWith('.T') || s.endsWith('.JP')) return 'JPY';
    return 'USD';
  };

  DOM.addHoldingBtn.addEventListener('click', () => {
    DOM.addHoldingOverlay.classList.add('active');
  });

  DOM.addHoldingClose.addEventListener('click', () => {
    DOM.addHoldingOverlay.classList.remove('active');
    DOM.tickerAutocomplete.style.display = 'none';
  });

  DOM.addHoldingOverlay.addEventListener('click', (e) => {
    if (e.target === DOM.addHoldingOverlay) {
      DOM.addHoldingOverlay.classList.remove('active');
      DOM.tickerAutocomplete.style.display = 'none';
    }
  });

  tickerInput.addEventListener('input', (e) => {
    const q = e.target.value.trim();
    DOM.livePriceIndicator.style.display = 'none';
    selectedTickerPrice = null;
    selectedTickerCurrency = inferCurrencyFromTicker(q);
    if (currencyInput) currencyInput.value = selectedTickerCurrency;
    if (currentPriceInput) currentPriceInput.value = '';

    if (!q) {
      DOM.tickerAutocomplete.style.display = 'none';
      return;
    }

    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(async () => {
      try {
        const suggestions = await apiClient.searchTickers(q);

        if (suggestions.length > 0) {
          DOM.tickerAutocomplete.innerHTML = suggestions
            .map(
              (s) => `
            <div class="autocomplete-item" data-sym="${s.symbol}">
              <span class="ac-sym">${s.symbol}</span>
              <span class="ac-name">${s.shortname}</span>
            </div>
          `
            )
            .join('');
          DOM.tickerAutocomplete.style.display = 'block';
        } else {
          DOM.tickerAutocomplete.style.display = 'none';
        }
      } catch (err) {
        console.error('Search failed', err);
      }
    }, 300);
  });

  async function updateLivePrice(sym) {
    try {
      const quote = await apiClient.getQuote(sym);
      if (quote && !quote.error) {
        selectedTickerPrice = quote.price;
        selectedTickerCurrency = quote.currency || 'USD';
        if (currencyInput) currencyInput.value = selectedTickerCurrency;
        const source = String(quote.source || 'live').toLowerCase();
        const sourceLabel = source === 'fallback' ? 'FALLBACK' : 'LIVE';
        DOM.livePriceIndicator.textContent = `${fmt.money(quote.price, selectedTickerCurrency)} · ${sourceLabel}`;
        DOM.livePriceIndicator.style.color =
          source === 'fallback' ? 'var(--accent-orange)' : 'var(--accent-green)';
        DOM.livePriceIndicator.style.display = 'block';
        const hasManualCurrent = currentPriceInput?.value && !Number.isNaN(parseFloat(currentPriceInput.value));
        if (!hasManualCurrent || source === 'fallback') {
          currentPriceInput.value = quote.price;
        }
        const hasUserPrice = avgCostInput.value && !Number.isNaN(parseFloat(avgCostInput.value));
        if (!hasUserPrice || source === 'fallback') {
          avgCostInput.value = quote.price;
        }
        tickerInput.setCustomValidity('');
      } else {
        selectedTickerPrice = null;
        selectedTickerCurrency = inferCurrencyFromTicker(sym);
        if (currencyInput) currencyInput.value = selectedTickerCurrency;
        DOM.livePriceIndicator.style.display = 'none';
      }
    } catch (err) {
      console.error('Quote fetch failed', err);
    }
  }

  currencyInput?.addEventListener('change', () => {
    selectedTickerCurrency = currencyInput.value || selectedTickerCurrency || 'USD';
    if (currentPriceInput?.value) {
      const manual = parseFloat(currentPriceInput.value);
      if (!Number.isNaN(manual)) {
        DOM.livePriceIndicator.textContent = `${fmt.money(manual, selectedTickerCurrency)} · MANUAL`;
        DOM.livePriceIndicator.style.color = 'var(--accent-purple)';
        DOM.livePriceIndicator.style.display = 'block';
      }
    }
  });

  currentPriceInput?.addEventListener('input', () => {
    const manual = parseFloat(currentPriceInput.value);
    if (!Number.isNaN(manual)) {
      selectedTickerPrice = manual;
      DOM.livePriceIndicator.textContent = `${fmt.money(manual, selectedTickerCurrency)} · MANUAL`;
      DOM.livePriceIndicator.style.color = 'var(--accent-purple)';
      DOM.livePriceIndicator.style.display = 'block';
    }
  });

  DOM.tickerAutocomplete.addEventListener('click', async (e) => {
    const item = e.target.closest('.autocomplete-item');
    if (item) {
      const sym = item.dataset.sym;
      tickerInput.value = sym;
      DOM.tickerAutocomplete.style.display = 'none';
      await updateLivePrice(sym);
    }
  });

  tickerInput.addEventListener('change', async (e) => {
    const sym = e.target.value.trim().toUpperCase();
    if (sym && !selectedTickerPrice) {
      await updateLivePrice(sym);
    }
  });

  document.addEventListener('click', (e) => {
    if (!tickerInput.contains(e.target) && !DOM.tickerAutocomplete.contains(e.target)) {
      DOM.tickerAutocomplete.style.display = 'none';
    }
  });

  DOM.addHoldingForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!state.portfolio) return;

    if (!state.fx?.rates) {
      try {
        state.fx = await apiClient.getFxRates();
      } catch (err) {
        alert('Could not load FX rates. Try again.');
        return;
      }
    }
    const rates = state.fx.rates;

    const ticker = tickerInput.value.trim().toUpperCase();
    const shares = parseFloat(sharesInput.value);
    const avgCost = parseFloat(avgCostInput.value);

    if (!ticker || Number.isNaN(shares) || Number.isNaN(avgCost)) return;

    let currentPrice = selectedTickerPrice;
    const manualCurrentPrice = currentPriceInput ? parseFloat(currentPriceInput.value) : Number.NaN;
    if (!Number.isNaN(manualCurrentPrice)) {
      currentPrice = manualCurrentPrice;
    }
    const currency = currencyInput?.value || selectedTickerCurrency || inferCurrencyFromTicker(ticker) || 'USD';

    if (currentPrice == null) {
      try {
        const quote = await apiClient.getQuote(ticker);
        if (quote && !quote.error) {
          currentPrice = quote.price;
          selectedTickerCurrency = quote.currency || currency;
          if (currencyInput) currencyInput.value = selectedTickerCurrency;
        } else {
          alert(`Invalid ticker: ${ticker}. Please select from suggestions or verify symbol.`);
          return;
        }
      } catch (err) {
        alert('Network error while validating ticker.');
        return;
      }
    }

    const tradeCurrency = currencyInput?.value || selectedTickerCurrency || currency;
    const costUsd = toUsd(shares * avgCost, tradeCurrency, rates);
    state.portfolio.cash -= costUsd;
    if (state.portfolio.cash < 0) {
      console.warn('Cash balance is negative (leverage / overdraft).');
    }

    const existingIdx = state.portfolio.positions.findIndex((p) => p.ticker === ticker);
    if (existingIdx >= 0) {
      const p = state.portfolio.positions[existingIdx];
      const oldShares = p.shares;
      const newShares = oldShares + shares;

      if (Math.abs(newShares) < 1e-6) {
        state.portfolio.positions.splice(existingIdx, 1);
      } else {
        if ((oldShares > 0 && shares > 0) || (oldShares < 0 && shares < 0)) {
          p.avg_cost =
            (p.avg_cost * Math.abs(oldShares) + avgCost * Math.abs(shares)) / Math.abs(newShares);
        } else {
          if (Math.abs(shares) > Math.abs(oldShares)) {
            p.avg_cost = avgCost;
          }
        }
        p.shares = newShares;
        p.current = currentPrice;
        p.currency = tradeCurrency;
      }
    } else if (Math.abs(shares) > 1e-6) {
      state.portfolio.positions.push({
        ticker,
        shares,
        currency: tradeCurrency,
        avg_cost: avgCost,
        current: currentPrice,
        weight: 0,
      });
    }

    recalcPortfolio(state.portfolio, rates);

    DOM.addHoldingOverlay.classList.remove('active');
    DOM.addHoldingForm.reset();
    selectedTickerPrice = null;
    selectedTickerCurrency = 'USD';
    if (currencyInput) currencyInput.value = 'USD';
    if (currentPriceInput) currentPriceInput.value = '';
    renderPortfolio(DOM);
  });
}

export function startQuotePolling(DOM) {
  if (quoteIntervalId) clearInterval(quoteIntervalId);
  quoteIntervalId = setInterval(async () => {
    if (state.currentView !== 'portfolio') return;
    const pf = state.portfolio;
    if (!pf?.positions?.length || !state.fx?.rates) return;

    const tickers = [...new Set(pf.positions.map((p) => p.ticker))];
    let changed = false;

    for (const t of tickers) {
      try {
        const quote = await apiClient.getQuote(t);
        if (quote?.error || quote?.price == null) continue;
        const np = Number(quote.price);
        pf.positions.forEach((p) => {
          if (p.ticker === t && Number(p.current) !== np) {
            p.current = np;
            changed = true;
          }
        });
      } catch (_) {
        /* ignore */
      }
    }

    if (changed) {
      recalcPortfolio(pf, state.fx.rates);
      renderPortfolio(DOM);
    }
  }, 10000);
}

export function initPortfolio(DOM) {
  initPortfolioForm(DOM);
  initClearAll(DOM);
  initCashEdit(DOM);
  startQuotePolling(DOM);
}
