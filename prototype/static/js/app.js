import { state } from './core/state.js';
import { getDOM } from './core/dom.js';
import { apiClient } from './services/api-client.js';
import { recalcPortfolio } from './utils/portfolio-calc.js';
import { initCanvasBg } from './ui/canvas-bg.js';
import { initPopups } from './ui/popups.js';
import {
  initClock,
  renderDashboard,
  renderMarketGrid,
  renderTickerTape,
} from './views/dashboard.js';
import { initAgents, renderAgents } from './views/agents.js';
import { initAnalysis } from './views/analysis.js';
import { initPortfolio, renderPortfolio } from './views/portfolio.js';

const CLIENT_FX_FALLBACK = {
  rates: {
    USD: 1.0,
    NTD: 0.031,
    TWD: 0.031,
    HKD: 0.128,
    JPY: 0.0064,
    CNY: 0.138,
    EUR: 1.08,
    GBP: 1.27,
  },
  source: 'client_fallback',
  as_of: '',
};

async function fetchAgents() {
  try {
    state.agents = await apiClient.getAgents();
  } catch (e) {
    console.error(e);
  }
}

async function fetchMarket() {
  try {
    state.market = await apiClient.getMarket();
  } catch (e) {
    console.error(e);
  }
}

async function fetchPortfolio() {
  try {
    state.portfolio = await apiClient.getPortfolio();
  } catch (e) {
    console.error(e);
  }
}

async function fetchFx() {
  try {
    state.fx = await apiClient.getFxRates();
  } catch (e) {
    console.error(e);
    state.fx = CLIENT_FX_FALLBACK;
  }
}

function initNavigation(DOM) {
  DOM.sidebarToggle.addEventListener('click', () => {
    DOM.sidebar.classList.toggle('collapsed');
  });

  DOM.navItems.forEach((item) => {
    item.addEventListener('click', () => {
      const viewId = item.dataset.view;
      if (viewId === state.currentView) return;

      DOM.navItems.forEach((n) => n.classList.remove('active'));
      item.classList.add('active');

      DOM.views.forEach((v) => v.classList.remove('active'));
      document.getElementById(`${viewId}-view`).classList.add('active');

      DOM.pageTitle.textContent = item.querySelector('.nav-label').textContent;

      state.currentView = viewId;

      if (viewId === 'portfolio' && state.portfolio && state.fx?.rates) {
        renderPortfolio(DOM);
      }
    });
  });
}

async function init() {
  const DOM = getDOM();
  initPopups(DOM);
  initClock(DOM);
  initNavigation(DOM);
  initCanvasBg();

  await fetchFx();
  await Promise.all([fetchAgents(), fetchMarket(), fetchPortfolio()]);

  if (state.portfolio && state.fx?.rates) {
    recalcPortfolio(state.portfolio, state.fx.rates);
  }

  renderDashboard(DOM);
  initAgents(DOM);
  renderAgents(DOM);
  initAnalysis(DOM, apiClient);
  initPortfolio(DOM);
  renderPortfolio(DOM);

  setInterval(async () => {
    await fetchMarket();
    if (state.currentView === 'dashboard') {
      renderTickerTape(DOM);
      renderMarketGrid(DOM);
    }
  }, 5000);

  setInterval(async () => {
    try {
      state.fx = await apiClient.getFxRates();
      if (state.portfolio && state.fx?.rates) {
        recalcPortfolio(state.portfolio, state.fx.rates);
        if (state.currentView === 'portfolio') {
          renderPortfolio(DOM);
        }
      }
    } catch (e) {
      console.error(e);
    }
  }, 5 * 60 * 1000);
}

init();
