/**
 * DOM references (call after document ready).
 * Agent filter buttons are scoped to `#agent-filters` so portfolio `.filter-btn`
 * (Add Holding / Clear All) are not included — `index.html` ids are unique per element.
 */
export function getDOM() {
  return {
    navItems: document.querySelectorAll('.nav-item'),
    views: document.querySelectorAll('.view'),
    clock: document.getElementById('clock'),
    sidebarToggle: document.getElementById('sidebar-toggle'),
    sidebar: document.getElementById('sidebar'),
    pageTitle: document.getElementById('page-title'),

    tickerTape: document.getElementById('ticker-tape'),
    statAum: document.getElementById('stat-aum'),
    statAgents: document.getElementById('stat-agents'),
    statWinrate: document.getElementById('stat-winrate'),
    statSharpe: document.getElementById('stat-sharpe'),
    marketGrid: document.getElementById('market-grid'),
    agentChips: document.getElementById('agent-chips'),

    agentsGrid: document.getElementById('agents-grid'),
    agentFilters: document.querySelectorAll('#agent-filters .filter-btn'),

    tickerInput: document.getElementById('ticker-input'),
    tickerTags: document.getElementById('ticker-tags'),
    tickerWrap: document.getElementById('ticker-input-wrap'),
    quickPicks: document.querySelectorAll('.qp'),
    agentToggles: document.getElementById('agent-toggles'),
    dataSourceSelect: document.getElementById('data-source'),
    dataSourceKeyLabel: document.getElementById('data-source-key-label'),
    dataSourceKey: document.getElementById('data-source-key'),
    llmProvider: document.getElementById('llm-provider'),
    llmModel: document.getElementById('llm-model'),
    llmApiKey: document.getElementById('llm-api-key'),
    llmKeyChip: document.getElementById('llm-key-chip'),
    runBtn: document.getElementById('run-btn'),
    progressWrap: document.getElementById('progress-wrap'),
    progressBar: document.getElementById('progress-bar'),
    resultsFeed: document.getElementById('results-feed'),
    emptyState: document.getElementById('empty-state'),

    pfValue: document.getElementById('pf-value'),
    pfPnl: document.getElementById('pf-pnl'),
    pfCash: document.getElementById('pf-cash'),
    pfCashCard: document.getElementById('pf-cash-card'),
    pfReturn: document.getElementById('pf-return'),
    holdingsBody: document.getElementById('holdings-body'),
    metricEditPanel: document.getElementById('metric-edit-panel'),
    metricsList: document.getElementById('metrics-list'),
    allocChart: document.getElementById('alloc-chart'),
    allocLegend: document.getElementById('alloc-legend'),

    popupOverlay: document.getElementById('metric-popup-overlay'),
    popupContent: document.getElementById('metric-popup-content'),
    popupClose: document.getElementById('metric-popup-close'),

    addHoldingBtn: document.getElementById('add-holding-btn'),
    clearHoldingsBtn: document.getElementById('clear-holdings-btn'),
    addHoldingOverlay: document.getElementById('add-holding-overlay'),
    addHoldingClose: document.getElementById('add-holding-close'),
    addHoldingForm: document.getElementById('add-holding-form'),
    tickerAutocomplete: document.getElementById('ticker-autocomplete'),
    livePriceIndicator: document.getElementById('live-price-indicator'),
  };
}
