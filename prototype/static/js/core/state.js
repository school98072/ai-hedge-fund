export const state = {
  currentView: 'dashboard',
  agents: [],
  market: null,
  portfolio: null,
  fx: null,
  analysisTickers: ['AAPL'],
  analysisSelectedAgents: [],
  /** nested: analysisAgentResults[agentProtoId][ticker] = { signal, confidence, reasoning, source, factors, ... } */
  analysisAgentResults: {},
  isAnalyzing: false,
  /** one-time dashboard stat card bindings */
  dashboardCardsBound: false,
};
