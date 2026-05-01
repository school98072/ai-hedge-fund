const requestJson = async (url, options) => {
  const response = await fetch(url, options);
  if (!response.ok) {
    throw new Error(`Request failed (${response.status}): ${url}`);
  }
  return response.json();
};

export const apiClient = {
  getAgents: () => requestJson('/api/agents'),
  getMarket: () => requestJson('/api/market'),
  getPortfolio: () => requestJson('/api/portfolio'),
  getFxRates: () => requestJson('/api/fx'),
  getLlmModels: () => requestJson('/api/llm/models'),
  getDataSources: () => requestJson('/api/data-sources'),
  searchTickers: (query) => requestJson(`/api/search?q=${encodeURIComponent(query)}`),
  getQuote: (symbol) => requestJson(`/api/quote/${encodeURIComponent(symbol)}`),
  analyze: ({ tickers, agents, provider, model, providerApiKey, dataSource }) =>
    fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        tickers,
        agents,
        provider,
        model,
        provider_api_key: providerApiKey || '',
        data_source: dataSource || { id: 'yfinance' },
      }),
    }),
};
