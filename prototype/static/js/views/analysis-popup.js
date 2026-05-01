import { state } from '../core/state.js';

let activeOverlay = null;
let escHandler = null;

function escClose(e) {
  if (e.key === 'Escape') closeAgentBlackBox();
}

function _esc(s) {
  return String(s ?? '').replace(/</g, '&lt;');
}

/** Guess value type for metrics grid (display-only). */
function _metricKind(key, val) {
  const k = String(key).toLowerCase();
  if (k.includes('_source')) return 'skip';
  if (typeof val === 'boolean') return 'bool';
  if (typeof val !== 'number' || Number.isNaN(val)) return 'text';
  if (k.includes('pct') || k.includes('percent') || k.includes('margin') || k.includes('rate') || k.endsWith('_yield'))
    return 'pct';
  if (k.includes('price') || k.includes('cap') || k.includes('revenue') || k.includes('cash') || k.includes('debt'))
    return 'usd';
  if (k.includes('count') || k.includes('shares') || k.includes('days') || k.includes('limit')) return 'count';
  if (Math.abs(val) <= 25 && (k.includes('ratio') || k.includes('beta') || k.includes('pe') || k.includes('pb')))
    return 'ratio';
  return 'ratio';
}

function _formatMetricVal(kind, val) {
  if (kind === 'skip') return null;
  if (kind === 'text') return _esc(val);
  if (kind === 'bool') return val ? 'Yes' : 'No';
  if (kind === 'pct') return `${(Number(val) * (Math.abs(Number(val)) <= 1 ? 100 : 1)).toFixed(2)}%`;
  if (kind === 'usd') {
    const n = Number(val);
    if (Math.abs(n) >= 1e9) return `$${(n / 1e9).toFixed(2)}B`;
    if (Math.abs(n) >= 1e6) return `$${(n / 1e6).toFixed(2)}M`;
    if (Math.abs(n) >= 1e3) return `$${(n / 1e3).toFixed(2)}K`;
    return `$${n.toFixed(2)}`;
  }
  if (kind === 'count') return `${Math.round(Number(val))}`;
  return Number(val).toFixed(3);
}

function _metricsGrid(metrics) {
  if (!metrics || typeof metrics !== 'object') return '';
  const rows = Object.entries(metrics)
    .filter(([k, v]) => v !== null && v !== undefined && String(v) !== '' && _metricKind(k, v) !== 'skip')
    .slice(0, 48)
    .map(([k, v]) => {
      const kind = _metricKind(k, v);
      const disp = _formatMetricVal(kind, v);
      if (disp === null) return '';
      const unit =
        kind === 'pct' ? '%' : kind === 'usd' ? 'USD' : kind === 'count' ? 'count' : kind === 'ratio' ? 'ratio' : '';
      return `<div class="agent-bb-mgrid-row" data-unit="${unit}">
        <span class="agent-bb-mgrid-k">${_esc(k)}</span>
        <span class="agent-bb-mgrid-u mono">${unit}</span>
        <span class="agent-bb-mgrid-v mono">${disp}</span>
      </div>`;
    })
    .join('');
  return rows ? `<div class="agent-bb-mgrid">${rows}</div>` : '';
}

function _factorSignalChip(f) {
  const max = Number(f.max_score) > 0 ? Number(f.max_score) : 10;
  const sc = (Number(f.score) || 0) / max;
  if (sc >= 0.62) return '<span class="ac-signal-chip ac-signal-bullish small">bullish</span>';
  if (sc <= 0.38) return '<span class="ac-signal-chip ac-signal-bearish small">bearish</span>';
  return '<span class="ac-signal-chip ac-signal-neutral small">neutral</span>';
}

function _factorRow(f) {
  const max = Number(f.max_score) > 0 ? Number(f.max_score) : 10;
  const sc = Math.min(1, (Number(f.score) || 0) / max);
  const chip = _factorSignalChip(f);
  return `
    <details class="agent-bb-factor">
      <summary class="agent-bb-factor-sum">
        <span class="agent-bb-fn">${_esc(f.name || f.key)}</span>
        ${chip}
        <span class="agent-bb-fs mono">${(Number(f.score) || 0).toFixed(1)} / ${max.toFixed(1)}</span>
      </summary>
      <div class="agent-bb-bar"><div class="agent-bb-bar-fill" style="width:${(sc * 100).toFixed(0)}%"></div></div>
      <p class="agent-bb-details">${_esc(f.details || '')}</p>
      ${_metricsGrid(f.metrics)}
    </details>
  `;
}

function _collectSources(slot) {
  const out = new Map();
  const factors = Array.isArray(slot.factors) ? slot.factors : [];
  for (const f of factors) {
    const m = f.metrics;
    if (!m || typeof m !== 'object') continue;
    const src = m._data_source;
    if (!src) continue;
    const set = out.get(src) || new Set();
    set.add(String(f.name || f.key || 'factor'));
    out.set(src, set);
  }
  if (out.size === 0 && slot.source && slot.source !== 'mock') {
    out.set(String(slot.source), new Set(['agent output']));
  }
  return out;
}

function _sourcesFooter(slot) {
  const m = _collectSources(slot);
  if (!m.size) return '';
  const parts = [];
  for (const [src, labels] of m) {
    const labelList = [...labels].slice(0, 6).join(', ');
    const human =
      src === 'yfinance'
        ? `yfinance (Yahoo Finance: ${labelList})`
        : src === 'financialdatasets'
          ? `FinancialDatasets.ai (${labelList})`
          : `${src} (${labelList})`;
    parts.push(human);
  }
  return `<footer class="agent-bb-sources"><strong>Sources:</strong> ${parts.join(' · ')}</footer>`;
}

function _reasoningArticle(text) {
  const raw = String(text || '').trim();
  if (!raw) return '<article class="agent-bb-reason-article"><p class="agent-bb-muted">—</p></article>';
  const chunks = raw.split(/\s*\|\s*|\n\n+/).filter(Boolean);
  const paras = (chunks.length ? chunks : [raw]).map((p) => `<p>${_esc(p.trim())}</p>`).join('');
  return `<article class="agent-bb-reason-article">${paras}</article>`;
}

/** Split merged reasoning: persona CoT body vs trailing unmatched LLM sentences. */
function _splitFreeformNote(reasoning) {
  const raw = String(reasoning || '');
  const marker = '\n\nFree-form note:\n';
  const i = raw.indexOf(marker);
  if (i === -1) return { main: raw.trim(), freeform: '' };
  return {
    main: raw.slice(0, i).trim(),
    freeform: raw.slice(i + marker.length).trim(),
  };
}

function _cotStepRow(step) {
  const max = Number(step.max_score) > 0 ? Number(step.max_score) : 10;
  const sc = Math.min(1, (Number(step.score) || 0) / max);
  const llm = step.llm_fragment
    ? `<div class="cot-step-llm" role="note"><span class="cot-llm-tag">LLM</span> ${_esc(step.llm_fragment)}</div>`
    : '';
  const metrics = _metricsGrid(step.metrics);
  const details = String(step.raw_details || '').trim();
  return `
    <li class="cot-step">
      <div class="cot-step-head">
        <span class="cot-step-num">Step ${step.n}</span>
        <span class="cot-step-title">${_esc(step.label)}</span>
      </div>
      <p class="cot-step-voice">${_esc(step.voice_line)}</p>
      <div class="cot-step-bar"><div class="cot-step-bar-fill" style="width:${(sc * 100).toFixed(0)}%"></div></div>
      <span class="cot-step-score mono">${(Number(step.score) || 0).toFixed(2)} / ${max.toFixed(2)}</span>
      ${llm}
      ${
        details || metrics
          ? `<details class="cot-step-raw"><summary class="cot-step-raw-sum">Raw details &amp; metrics</summary>
          ${details ? `<p class="cot-step-details">${_esc(details)}</p>` : ''}
          ${metrics}
        </details>`
          : ''
      }
    </li>`;
}

function _cotSection(steps) {
  const arr = Array.isArray(steps) ? steps : [];
  if (!arr.length) return '';
  const items = arr.map(_cotStepRow).join('');
  return `
    <h4 class="agent-bb-h4">Chain of thought</h4>
    <ol class="cot-list">${items}</ol>`;
}

/**
 * @param {string} agentId prototype agent id (e.g. warren_buffett)
 * @param {string} ticker
 */
export function openAgentBlackBox(DOM, agentId, ticker) {
  closeAgentBlackBox();
  const agent = (state.agents || []).find((a) => a.id === agentId);
  const slot = state.analysisAgentResults?.[agentId]?.[ticker];
  if (!slot) return;

  const isMock = slot.source === 'mock' || slot.is_demo;
  const isErr = slot.source === 'error';
  const srcUpper = isErr ? 'ERROR' : (slot.source || 'calc').toUpperCase();
  const badgeClass =
    isErr ? 'agent-bb-src-error' : srcUpper === 'LLM' ? 'agent-bb-src-llm' : srcUpper === 'MOCK' ? 'agent-bb-src-mock' : 'agent-bb-src-calc';
  const factors = Array.isArray(slot.factors) ? slot.factors : [];
  const cotSteps = Array.isArray(slot.cot_steps) ? slot.cot_steps : [];
  const note = slot.black_box_note ? `<p class="agent-bb-muted agent-bb-note">${_esc(slot.black_box_note)}</p>` : '';

  let bodyInner;
  if (isMock) {
    const warn = slot.demo_warning || 'Demo data — not derived from verified financial feeds.';
    bodyInner = `
      <div class="agent-bb-demo-panel">
        <div class="analysis-demo-banner analysis-demo-banner-inline">DEMO DATA – Not real inference</div>
        <p class="agent-bb-demo-text">${_esc(warn)}</p>
        ${note}
        <div class="agent-bb-cta-row">
          <button type="button" class="btn-primary agent-bb-cta-yf">Use Yahoo Finance (free)</button>
          <button type="button" class="btn-secondary agent-bb-cta-fd">Configure FinancialDatasets.ai key</button>
        </div>
      </div>
    `;
  } else if (isErr) {
    const hint =
      'If Yahoo Finance is rate-limiting you, wait and retry or switch data source. For richer fundamentals, add a FinancialDatasets.ai API key in the sidebar.';
    bodyInner = `
      <div class="agent-bb-error-panel">
        <div class="analysis-error-banner analysis-error-banner-inline">Data fetch failed — no fabricated metrics</div>
        <p class="agent-bb-error-msg">${_esc(slot.reasoning || slot.error || 'Unknown error')}</p>
        <p class="agent-bb-muted">${_esc(hint)}</p>
      </div>
    `;
  } else {
    const { freeform } = _splitFreeformNote(slot.reasoning);
    const factorsHtml = factors.length
      ? factors.map(_factorRow).join('')
      : note || '<p class="agent-bb-muted">No factor breakdown for this run.</p>';
    const cotHtml = _cotSection(cotSteps);
    const freeformHtml = freeform.trim()
      ? `<h4 class="agent-bb-h4">Free-form note</h4>${_reasoningArticle(freeform)}`
      : '';
    const reasoningFallback =
      cotSteps.length === 0 ? `<h4 class="agent-bb-h4">Reasoning</h4>${_reasoningArticle(slot.reasoning)}` : '';
    bodyInner = `
      ${cotHtml}
      <h4 class="agent-bb-h4">Factors</h4>
      <div class="agent-bb-factors">${factorsHtml}</div>
      ${freeformHtml}
      ${reasoningFallback}
    `;
  }

  const total = slot.total_score != null ? Number(slot.total_score).toFixed(2) : '—';
  const maxs = slot.max_score != null ? Number(slot.max_score).toFixed(2) : '—';
  const confPct = Math.round(
    (Number(slot.confidence) <= 1 ? Number(slot.confidence) * 100 : Number(slot.confidence)) || 0
  );
  const tok = slot.token_usage || null;
  const tokenText =
    tok && Number(tok.total_tokens || 0) > 0
      ? `${Number(tok.total_tokens).toLocaleString()} tokens (${tok.estimated ? 'est.' : 'actual'})`
      : '—';

  const overlay = document.createElement('div');
  overlay.className = 'metric-edit-overlay agent-bb-overlay';
  overlay.innerHTML = `
    <div class="metric-edit-modal agent-bb-modal" role="dialog" aria-modal="true" aria-labelledby="agent-bb-title">
      <div class="agent-bb-head">
        <div id="agent-bb-title" class="agent-bb-title">${agent?.icon || '🤖'} ${agent?.name || agentId} · <span class="mono">${ticker}</span></div>
        <span class="agent-bb-badge ${badgeClass}">${srcUpper}</span>
        <button type="button" class="agent-bb-close" aria-label="Close">&times;</button>
      </div>
      <div class="agent-bb-summary">
        <div>Signal: <strong>${_esc(slot.signal || '—')}</strong></div>
        <div>Confidence: <strong>${confPct}%</strong></div>
        <div>Score: <strong>${total}</strong> / <strong>${maxs}</strong></div>
        <div>LLM Tokens: <strong>${tokenText}</strong></div>
      </div>
      <div class="agent-bb-body">
        ${bodyInner}
      </div>
      ${isMock || isErr ? '' : _sourcesFooter(slot)}
      <div class="agent-bb-actions">
        <button type="button" class="btn-primary agent-bb-done">Close</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);
  activeOverlay = overlay;

  const close = () => closeAgentBlackBox();
  overlay.querySelector('.agent-bb-close').addEventListener('click', close);
  overlay.querySelector('.agent-bb-done').addEventListener('click', close);
  overlay.querySelector('.agent-bb-cta-yf')?.addEventListener('click', () => {
    if (DOM.dataSourceSelect) DOM.dataSourceSelect.value = 'yfinance';
    if (DOM.dataSourceKey) DOM.dataSourceKey.value = '';
    close();
  });
  overlay.querySelector('.agent-bb-cta-fd')?.addEventListener('click', () => {
    if (DOM.dataSourceSelect) DOM.dataSourceSelect.value = 'financialdatasets';
    DOM.dataSourceKey?.focus();
    close();
  });
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) close();
  });
  escHandler = escClose;
  window.addEventListener('keydown', escHandler);
}

export function closeAgentBlackBox() {
  if (escHandler) {
    window.removeEventListener('keydown', escHandler);
    escHandler = null;
  }
  if (activeOverlay?.parentNode) activeOverlay.parentNode.removeChild(activeOverlay);
  activeOverlay = null;
}
