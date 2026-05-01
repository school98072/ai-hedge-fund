/**
 * Analysis result cards — score gauge, signal chip, top factors (presentational).
 */

export function aggregateAgentSource(signals) {
  const srcs = Object.values(signals || {})
    .map((s) => s && s.source)
    .filter(Boolean);
  if (srcs.includes('error')) return 'ERROR';
  if (srcs.includes('mock')) return 'MOCK';
  if (srcs.includes('llm')) return 'LLM';
  return 'CALC';
}

export function sourceBadgeClass(src) {
  if (src === 'ERROR') return 'agent-bb-src-error';
  if (src === 'LLM') return 'agent-bb-src-llm';
  if (src === 'MOCK') return 'agent-bb-src-mock';
  return 'agent-bb-src-calc';
}

function _tokenUsageText(tokenUsage) {
  if (!tokenUsage || typeof tokenUsage !== 'object') return '';
  const total = Number(tokenUsage.total_tokens || 0);
  if (!total) return '';
  const mark = tokenUsage.estimated ? 'est.' : 'actual';
  return `Tokens: ${total.toLocaleString()} (${mark})`;
}

function _topFactors(factors, n = 3) {
  const arr = Array.isArray(factors) ? [...factors] : [];
  arr.sort((a, b) => (Number(b.score) || 0) - (Number(a.score) || 0));
  return arr.slice(0, n);
}

function _factorChipClass(f) {
  const max = Number(f.max_score) > 0 ? Number(f.max_score) : 10;
  const sc = (Number(f.score) || 0) / max;
  if (sc >= 0.62) return 'ac-factor-chip ac-chip-bull';
  if (sc <= 0.38) return 'ac-factor-chip ac-chip-bear';
  return 'ac-factor-chip ac-chip-neutral';
}

function _factorTile(f) {
  const max = Number(f.max_score) > 0 ? Number(f.max_score) : 10;
  const sc = Math.min(1, (Number(f.score) || 0) / max);
  const name = String(f.name || f.key || 'Factor').replace(/</g, '&lt;');
  return `
    <div class="ac-factor-tile">
      <div class="ac-factor-tile-head">
        <span class="ac-factor-name">${name}</span>
        <span class="${_factorChipClass(f)}">${sc >= 0.62 ? '+' : sc <= 0.38 ? '−' : '~'}</span>
      </div>
      <div class="ac-mini-bar"><div class="ac-mini-bar-fill" style="width:${(sc * 100).toFixed(0)}%"></div></div>
    </div>`;
}

function _tickerBlock(ticker, sig) {
  const isErr = sig?.source === 'error';
  const isDemo = Boolean(sig?.is_demo || sig?.source === 'mock');
  const maxSc = Number(sig.max_score);
  const tot = Number(sig.total_score);
  const hasScore = sig.total_score != null && sig.max_score != null && maxSc > 0;
  const pct = hasScore ? Math.min(100, Math.round((tot / maxSc) * 100)) : null;
  const sigClass = String(sig.signal || 'neutral').toLowerCase();
  const safeSig = ['bullish', 'bearish', 'neutral'].includes(sigClass) ? sigClass : 'neutral';
  const conf = Number(sig.confidence) <= 1 ? Math.round(Number(sig.confidence) * 100) : Math.round(Number(sig.confidence));
  const tops = isDemo || isErr ? [] : _topFactors(sig.factors, 3);
  const tiles = tops.map(_factorTile).join('');
  const tokenTxt = _tokenUsageText(sig.token_usage);
  const cot0 =
    Array.isArray(sig.cot_steps) && sig.cot_steps.length && sig.cot_steps[0].voice_line
      ? String(sig.cot_steps[0].voice_line)
      : '';
  const reasonPreview = isErr
    ? 'Data fetch failed for this agent — see details'
    : cot0
      ? cot0.replace(/</g, '&lt;').slice(0, 220)
      : String(sig.reasoning || '')
          .replace(/</g, '&lt;')
          .slice(0, 220);
  let gauge;
  if (isErr) {
    gauge = `<div class="ac-gauge ac-summary-line ac-error-summary"><span class="ac-gauge-label">${reasonPreview}</span></div>`;
  } else if (!isDemo && pct == null && reasonPreview) {
    const fullLen = cot0 ? cot0.length : String(sig.reasoning || '').length;
    gauge = `<div class="ac-gauge ac-summary-line"><span class="ac-gauge-label">${reasonPreview}${fullLen > 220 ? '…' : ''}</span></div>`;
  } else if (isDemo || pct == null) {
    gauge = `<div class="ac-gauge ac-gauge-na"><span class="ac-gauge-label">No aggregate score for this view</span></div>`;
  } else {
    gauge = `<div class="ac-gauge">
          <div class="ac-gauge-bar"><div class="ac-gauge-fill" style="width:${pct}%"></div></div>
          <span class="ac-gauge-pct">${pct}%</span>
        </div>`;
  }

  return `
    <div class="ac-ticker-block">
      <div class="ac-ticker-head">
        <span class="ac-ticker">${ticker}</span>
        <span class="ac-signal-chip ac-signal-${safeSig}">${safeSig}</span>
        <span class="ac-conf">Conf ${conf}%</span>
      </div>
      ${gauge}
      ${tiles ? `<div class="ac-factor-strip">${tiles}</div>` : ''}
      ${tokenTxt ? `<div class="ac-token-line">${tokenTxt}</div>` : ''}
      <div class="ac-breakdown-hint">View full breakdown</div>
    </div>`;
}

/**
 * @param {{ agent: any, signals: Record<string, any> }} data
 */
export function buildAgentResultCardHtml(data) {
  const { agent, signals } = data;
  const anyDemo = Object.values(signals || {}).some((s) => s?.is_demo || s?.source === 'mock');
  const anyErr = Object.values(signals || {}).some((s) => s?.source === 'error');
  const agg = aggregateAgentSource(signals);
  const badgeClass = sourceBadgeClass(agg);
  const blocks = Object.entries(signals || {})
    .map(([ticker, sig]) => _tickerBlock(ticker, sig))
    .join('');

  return `
    <div class="result-card result-card-blackbox ${anyDemo ? 'result-card-demo' : ''} ${anyErr ? 'result-card-error' : ''}" data-agent-id="${agent.id}" tabindex="0" role="button" title="Open full breakdown">
      ${anyDemo ? `<div class="analysis-demo-banner">DEMO DATA – Not derived from real financial sources</div>` : ''}
      <div class="rc-header ac-card-header">
        <div class="rc-icon">${agent.icon}</div>
        <div>
          <div class="rc-title">${agent.name}</div>
          <div class="ac-subtitle">${agent.title} · Analysis</div>
        </div>
        <span class="agent-bb-card-badge ${badgeClass}">${agg}</span>
      </div>
      <div class="ac-body">${blocks}</div>
    </div>`;
}
