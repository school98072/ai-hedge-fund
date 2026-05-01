import { state } from '../core/state.js';
import { openAgentBlackBox, closeAgentBlackBox } from './analysis-popup.js';
import { buildAgentResultCardHtml, aggregateAgentSource, sourceBadgeClass } from './analysis-card.js';

/** @type {{ all: any[], byProvider: Record<string, any[]> }} */
let llmModelCatalog = { all: [], byProvider: {} };

function _preferredNoKeyGeminiRow(rows) {
  const list = Array.isArray(rows) ? rows : [];
  return (
    list.find((r) => {
      const provider = String(r?.provider || '').toLowerCase();
      const label = String(r?.label || r?.model || '').toLowerCase();
      return provider.includes('google') && label.includes('gemini 3 pro') && r?.has_key === false;
    }) || null
  );
}

function _selectedModelRow(DOM) {
  if (!DOM.llmProvider || !DOM.llmModel) return null;
  return llmModelCatalog.all.find((r) => r.provider === DOM.llmProvider.value && r.model === DOM.llmModel.value) || null;
}

function _mergeAgentSlot(agentId, ticker, patch) {
  if (!state.analysisAgentResults[agentId]) state.analysisAgentResults[agentId] = {};
  const prev = state.analysisAgentResults[agentId][ticker] || {};
  const factors = patch.factors ?? prev.factors ?? [];
  const cot_steps = patch.cot_steps ?? prev.cot_steps ?? [];
  state.analysisAgentResults[agentId][ticker] = { ...prev, ...patch, factors, cot_steps };
}

export function updateRunButton(DOM) {
  const llmOk = DOM.llmProvider && DOM.llmModel;
  const selected = _selectedModelRow(DOM);
  const needsSessionKey = selected?.has_key === false;
  const sessionKeyOk = !needsSessionKey || Boolean(DOM.llmApiKey?.value?.trim());
  const canRun =
    state.analysisTickers.length > 0 &&
    state.analysisSelectedAgents.length > 0 &&
    !state.isAnalyzing &&
    (!llmOk || (DOM.llmProvider.value && DOM.llmModel.value)) &&
    sessionKeyOk;
  DOM.runBtn.disabled = !canRun;
}

export function renderTickerTags(DOM) {
  DOM.tickerTags.innerHTML = state.analysisTickers
    .map(
      (t) => `
    <div class="tag">
      ${t} <span class="tag-close" data-t="${t}">×</span>
    </div>
  `
    )
    .join('');

  document.querySelectorAll('.tag-close').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      state.analysisTickers = state.analysisTickers.filter((t) => t !== e.target.dataset.t);
      renderTickerTags(DOM);
    });
  });

  updateRunButton(DOM);
}

export function handleAnalysisEvent(DOM, data) {
  if (data.progress != null) {
    DOM.progressBar.style.width = `${data.progress * 100}%`;
  }

  if (data.type === 'agent_start') {
    return;
  }

  if (data.type === 'agent_factor') {
    const aid = data.agent_id;
    const t = data.ticker;
    if (!aid || !t) return;
    if (!state.analysisAgentResults[aid]) state.analysisAgentResults[aid] = {};
    if (!state.analysisAgentResults[aid][t]) state.analysisAgentResults[aid][t] = { factors: [] };
    const slot = state.analysisAgentResults[aid][t];
    if (!Array.isArray(slot.factors)) slot.factors = [];
    slot.factors.push({
      key: data.key,
      name: data.name,
      score: data.score,
      max_score: data.max_score,
      details: data.details,
      metrics: data.metrics,
    });
    return;
  }

  let html = '';

  if (data.type === 'agent_result' && data.agent && data.signals) {
    // Append-only: merge into state and add one card — never clear the feed here (per-agent errors must keep prior cards).
    for (const [ticker, sig] of Object.entries(data.signals)) {
      _mergeAgentSlot(data.agent.id, ticker, sig);
    }
    html = buildAgentResultCardHtml({ agent: data.agent, signals: data.signals });
  } else if (data.type === 'risk_result') {
    for (const [ticker, r] of Object.entries(data.risk || {})) {
      _mergeAgentSlot('risk_manager', ticker, {
        signal: 'neutral',
        confidence: 0.55,
        reasoning:
          r.reasoning ||
          `Risk score ${r.risk_score}; position limit ${r.position_limit}; stop ${r.stop_loss}`,
        source: r.source || 'calc',
        factors: r.factors || [],
        cot_steps: r.cot_steps || [],
        total_score: r.risk_score,
        max_score: 1,
      });
    }
    html = buildAgentResultCardHtml({
      agent: data.agent,
      signals: Object.fromEntries(
        Object.entries(data.risk || {}).map(([t, r]) => [
          t,
          {
            signal: 'neutral',
            confidence: 0.55,
            reasoning:
              r.reasoning ||
              `Risk score ${r.risk_score}; position limit ${r.position_limit}; stop ${r.stop_loss}`,
            source: r.source || 'calc',
            factors: r.factors || [],
            cot_steps: r.cot_steps || [],
            total_score: r.risk_score,
            max_score: 1,
            token_usage: null,
          },
        ])
      ),
    });
  } else if (data.type === 'final_decision') {
    DOM.progressBar.style.width = `100%`;
    for (const [ticker, d] of Object.entries(data.decisions || {})) {
      _mergeAgentSlot('portfolio_manager', ticker, {
        signal: String(d.action || '').toLowerCase().includes('buy')
          ? 'bullish'
          : String(d.action || '').toLowerCase().includes('sell')
            ? 'bearish'
            : 'neutral',
        confidence: Number(d.confidence) <= 1 ? Number(d.confidence) : Number(d.confidence) / 100,
        reasoning:
          d.reasoning || `Action ${d.action} qty ${d.quantity} @ target ${d.target_price}`,
        source: d.source || 'calc',
        token_usage: d.token_usage || null,
        factors: d.factors || [],
        cot_steps: d.cot_steps || [],
        total_score: null,
        max_score: null,
        action: d.action,
        quantity: d.quantity,
        target_price: d.target_price,
      });
    }
    const pmAgent = {
      ...data.agent,
      name: 'Final Committee Decision',
      title: 'Portfolio Manager',
    };
    html = buildAgentResultCardHtml({
      agent: pmAgent,
      signals: Object.fromEntries(
        Object.entries(data.decisions || {}).map(([ticker, d]) => {
          const isBuy = String(d.action || '').includes('BUY');
          const isSell = String(d.action || '').includes('SELL');
          const sigClass = isBuy ? 'bullish' : isSell ? 'bearish' : 'neutral';
          const conf = Number(d.confidence) <= 1 ? Number(d.confidence) : Number(d.confidence) / 100;
          return [
            ticker,
            {
              signal: sigClass,
              confidence: conf,
              reasoning:
                d.reasoning || `Action ${d.action} qty ${d.quantity} @ target ${d.target_price}`,
              source: d.source || 'calc',
              token_usage: d.token_usage || null,
              factors: d.factors || [],
              cot_steps: d.cot_steps || [],
              total_score: null,
              max_score: null,
              action: d.action,
              quantity: d.quantity,
              target_price: d.target_price,
            },
          ];
        })
      ),
    });
  }

  if (html) {
    const wrapper = document.createElement('div');
    wrapper.innerHTML = html;

    if (DOM.emptyState?.parentNode) {
      DOM.emptyState.parentNode.removeChild(DOM.emptyState);
    }

    DOM.resultsFeed.appendChild(wrapper.firstElementChild);
    DOM.resultsFeed.scrollTop = DOM.resultsFeed.scrollHeight;
  }
}

function _setLlmKeyChip(DOM) {
  if (!DOM.llmKeyChip || !DOM.llmProvider) return;
  const row = _selectedModelRow(DOM);
  const sessionInput = Boolean(DOM.llmApiKey?.value?.trim());
  const ok = sessionInput || row?.has_key !== false;
  DOM.llmKeyChip.textContent = ok ? (sessionInput ? 'KEY: configured (session input)' : 'KEY: configured') : 'KEY: missing';
  DOM.llmKeyChip.classList.toggle('llm-key-missing', !ok);
}

function _fillModelsForProvider(DOM) {
  if (!DOM.llmModel || !DOM.llmProvider) return;
  const p = DOM.llmProvider.value;
  const list = llmModelCatalog.byProvider[p] || [];
  DOM.llmModel.innerHTML = list
    .map(
      (r) =>
        `<option value="${r.model}">${r.label || r.model}${r.has_key === false ? ' (no key)' : ''}</option>`
    )
    .join('');
  if (list.length && !list.some((r) => r.model === DOM.llmModel.value)) {
    DOM.llmModel.value = list[0].model;
  }
}

function _syncDataSourceKeyUi(DOM) {
  const sel = DOM.dataSourceSelect?.value || 'yfinance';
  const need = sel === 'financialdatasets';
  if (DOM.dataSourceKeyLabel) DOM.dataSourceKeyLabel.style.display = need ? 'block' : 'none';
  if (DOM.dataSourceKey) DOM.dataSourceKey.style.display = need ? 'block' : 'none';
}

async function _loadDataSources(DOM, apiClient) {
  if (!DOM.dataSourceSelect) return;
  try {
    const res = await apiClient.getDataSources();
    const rows = res.data_sources || [];
    DOM.dataSourceSelect.innerHTML = rows.map((d) => `<option value="${d.id}">${d.label}</option>`).join('');
    if (!DOM.dataSourceSelect.value) DOM.dataSourceSelect.value = 'yfinance';
  } catch (e) {
    console.error(e);
    DOM.dataSourceSelect.innerHTML =
      '<option value="yfinance">Yahoo Finance</option><option value="financialdatasets">FinancialDatasets.ai</option>';
  }
  _syncDataSourceKeyUi(DOM);
}

async function _loadLlmModels(DOM, apiClient) {
  try {
    const rows = await apiClient.getLlmModels();
    const preferredRow = _preferredNoKeyGeminiRow(rows);
    llmModelCatalog.all = rows;
    const by = {};
    for (const r of rows) {
      if (!by[r.provider]) by[r.provider] = [];
      by[r.provider].push(r);
    }
    llmModelCatalog.byProvider = by;
    const providers = [...new Set(rows.map((r) => r.provider))].filter(Boolean);
    if (DOM.llmProvider) {
      DOM.llmProvider.innerHTML = providers.map((p) => `<option value="${p}">${p}</option>`).join('');
      if (preferredRow && providers.includes(preferredRow.provider)) {
        DOM.llmProvider.value = preferredRow.provider;
      } else if (!DOM.llmProvider.value && providers.length) {
        DOM.llmProvider.value = providers[0];
      }
    }
    _fillModelsForProvider(DOM);
    if (
      preferredRow &&
      DOM.llmProvider &&
      DOM.llmModel &&
      DOM.llmProvider.value === preferredRow.provider &&
      Array.from(DOM.llmModel.options).some((o) => o.value === preferredRow.model)
    ) {
      DOM.llmModel.value = preferredRow.model;
    }
    _setLlmKeyChip(DOM);
  } catch (e) {
    console.error(e);
    if (DOM.llmProvider) DOM.llmProvider.innerHTML = '<option>OpenAI</option>';
    if (DOM.llmModel) DOM.llmModel.innerHTML = '<option value="gpt-4.1">GPT-4.1</option>';
  }
}

export async function runAnalysis(DOM, apiClient) {
  state.isAnalyzing = true;
  /** Reset agent slots only at run start — never clear `analysisAgentResults` or `resultsFeed` inside SSE handlers. */
  state.analysisAgentResults = {};
  closeAgentBlackBox();
  const llmKey = DOM.llmApiKey?.value?.trim() || '';
  const dsId = DOM.dataSourceSelect?.value || 'yfinance';
  const dsKey = DOM.dataSourceKey?.value?.trim() || '';
  if (DOM.llmApiKey) DOM.llmApiKey.value = '';
  if (DOM.dataSourceKey) DOM.dataSourceKey.value = '';
  if (DOM.llmProvider) DOM.llmProvider.disabled = true;
  if (DOM.llmModel) DOM.llmModel.disabled = true;
  if (DOM.llmApiKey) DOM.llmApiKey.disabled = true;
  if (DOM.dataSourceSelect) DOM.dataSourceSelect.disabled = true;
  if (DOM.dataSourceKey) DOM.dataSourceKey.disabled = true;
  updateRunButton(DOM);
  DOM.runBtn.classList.add('loading');

  /** Only place we wipe prior cards; mid-run failures must still append new cards. */
  DOM.resultsFeed.innerHTML = '';
  DOM.progressWrap.style.display = 'block';
  DOM.progressBar.style.width = '0%';

  try {
    const res = await apiClient.analyze({
      tickers: state.analysisTickers,
      agents: state.analysisSelectedAgents,
      provider: DOM.llmProvider?.value || 'OpenAI',
      model: DOM.llmModel?.value || 'gpt-4.1',
      providerApiKey: llmKey,
      dataSource: { id: dsId, api_key: dsKey },
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      const chunk = decoder.decode(value);
      const lines = chunk.split('\n\n');

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const dataStr = line.replace('data: ', '');
        if (dataStr === '[DONE]') continue;

        try {
          const data = JSON.parse(dataStr);
          handleAnalysisEvent(DOM, data);
        } catch (e) {
          console.error('Parse error:', e);
        }
      }
    }
  } catch (err) {
    console.error(err);
    DOM.resultsFeed.innerHTML = `<div class="empty-state" style="color:var(--accent-red)"><div class="empty-icon">⚠️</div><p>Analysis failed. Check console.</p></div>`;
  } finally {
    state.isAnalyzing = false;
    if (DOM.llmProvider) DOM.llmProvider.disabled = false;
    if (DOM.llmModel) DOM.llmModel.disabled = false;
    if (DOM.llmApiKey) DOM.llmApiKey.disabled = false;
    if (DOM.dataSourceSelect) DOM.dataSourceSelect.disabled = false;
    if (DOM.dataSourceKey) DOM.dataSourceKey.disabled = false;
    _setLlmKeyChip(DOM);
    updateRunButton(DOM);
    DOM.runBtn.classList.remove('loading');
    setTimeout(() => {
      DOM.progressWrap.style.display = 'none';
    }, 1000);
  }
}

export function initAnalysis(DOM, apiClient) {
  renderTickerTags(DOM);

  DOM.tickerInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.value.trim()) {
      const val = e.target.value.trim().toUpperCase();
      if (!state.analysisTickers.includes(val)) {
        state.analysisTickers.push(val);
        renderTickerTags(DOM);
      }
      e.target.value = '';
    }
  });

  DOM.tickerWrap.addEventListener('click', () => DOM.tickerInput.focus());

  DOM.quickPicks.forEach((btn) => {
    btn.addEventListener('click', (e) => {
      const t = e.target.dataset.t;
      if (!state.analysisTickers.includes(t)) {
        state.analysisTickers.push(t);
        renderTickerTags(DOM);
      }
    });
  });

  const analyzableAgents = state.agents.filter((a) => a.category !== 'mgmt');
  state.analysisSelectedAgents = analyzableAgents.map((a) => a.id);

  DOM.agentToggles.innerHTML = analyzableAgents
    .map(
      (a) => `
    <label class="agent-toggle">
      <input type="checkbox" class="at-checkbox" value="${a.id}" checked>
      <span class="at-label">${a.icon} ${a.name}</span>
    </label>
  `
    )
    .join('');

  document.querySelectorAll('.at-checkbox').forEach((cb) => {
    cb.addEventListener('change', (e) => {
      if (e.target.checked) {
        state.analysisSelectedAgents.push(e.target.value);
      } else {
        state.analysisSelectedAgents = state.analysisSelectedAgents.filter((id) => id !== e.target.value);
      }
      updateRunButton(DOM);
    });
  });

  _loadDataSources(DOM, apiClient).then(() => updateRunButton(DOM));
  _loadLlmModels(DOM, apiClient).then(() => updateRunButton(DOM));
  if (DOM.dataSourceSelect) {
    DOM.dataSourceSelect.addEventListener('change', () => {
      _syncDataSourceKeyUi(DOM);
      if (DOM.dataSourceKey) DOM.dataSourceKey.value = '';
      updateRunButton(DOM);
    });
  }
  if (DOM.dataSourceKey) {
    DOM.dataSourceKey.addEventListener('input', () => updateRunButton(DOM));
  }
  if (DOM.llmProvider) {
    DOM.llmProvider.addEventListener('change', () => {
      _fillModelsForProvider(DOM);
      if (DOM.llmApiKey) DOM.llmApiKey.value = '';
      _setLlmKeyChip(DOM);
      updateRunButton(DOM);
    });
  }
  if (DOM.llmModel) {
    DOM.llmModel.addEventListener('change', () => {
      _setLlmKeyChip(DOM);
      updateRunButton(DOM);
    });
  }
  if (DOM.llmApiKey) {
    DOM.llmApiKey.addEventListener('input', () => {
      _setLlmKeyChip(DOM);
      updateRunButton(DOM);
    });
  }

  DOM.resultsFeed.addEventListener('click', (e) => {
    const card = e.target.closest?.('.result-card-blackbox');
    if (!card || !card.dataset.agentId) return;
    const agentId = card.dataset.agentId;
    const tick =
      state.analysisTickers.find((t) => state.analysisAgentResults[agentId]?.[t]) ||
      Object.keys(state.analysisAgentResults[agentId] || {})[0];
    if (tick) openAgentBlackBox(DOM, agentId, tick);
  });

  updateRunButton(DOM);
  DOM.runBtn.addEventListener('click', () => runAnalysis(DOM, apiClient));
}
