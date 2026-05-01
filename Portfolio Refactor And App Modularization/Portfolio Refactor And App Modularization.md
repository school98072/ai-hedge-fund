## Portfolio Refactor And App Modularization  
**Goals**  
* Unified USD pricing for all holdings (Value, P&L, Weight, Day P&L).  
* New Value (USD) column before Weight in Holdings table.  
* Adding a position deducts Cash by shares * avg_cost * fx_to_usd.  
* Clear All resets to fully blank state (positions + cash + Day P&L + all Demo metrics).  
* Risk Metrics & Allocation chart driven by recomputed Value (USD).  
* Split ++prototype/static/js/app.js++ into Dashboard/Agents/Analysis/Portfolio modules. Clean dead code & duplicate DOM bindings.  
**Architecture After Refactor**  
```
flowchart LR
    Browser[Browser index.html] --> AppEntry[js/app.js entry]
    AppEntry --> CoreState[core/state.js]
    AppEntry --> CoreDom[core/dom.js]
    AppEntry --> Dashboard[views/dashboard.js]
    AppEntry --> Agents[views/agents.js]
    AppEntry --> Analysis[views/analysis.js]
    AppEntry --> Portfolio[views/portfolio.js]
    AppEntry --> Popups[ui/popups.js]
    AppEntry --> Bg[ui/canvas-bg.js]
    Portfolio --> Calc[utils/portfolio-calc.js]
    Dashboard --> Api[services/api-client.js]
    Analysis --> Api
    Portfolio --> Api
    Api -->|GET /api/fx| Server[prototype/server.py]
    Api -->|GET /api/market /api/quote /api/portfolio| Server
    Server --> Provider[market_data.LiveMarketProvider]

```
**1. Backend: FX endpoint**  
Add a unified FX provider with cache + fallback so frontend always gets a complete rate table.  
* ++prototype/market_data.py++  
    * Add FALLBACK_FX = {"USD":1.0,"NTD":0.031,"HKD":0.128,"JPY":0.0064,"CNY":0.138,"EUR":1.08,"GBP":1.27}.  
    * Add LiveMarketProvider.get_fx_rates() -> {"rates": {...}, "source": "live"|"fallback", "as_of": iso8601} with TTL 5 min.  
    * Live mode: fetch yfinance pairs TWD=X, HKD=X, JPY=X, CNY=X, EURUSD=X, GBPUSD=X; map to USD multipliers. Any failure -> fallback for that currency.  
* ++prototype/server.py++  
    * New GET /api/fx returning the provider response.  
**2. Frontend: API client extension**  
* ++prototype/static/js/services/api-client.js++  
    * Add getFxRates: () => requestJson('/api/fx').  
**3. Frontend: Module split (no behavior change in non-portfolio views)**  
New folders under prototype/static/js/:  
* core/state.js: exports shared state (currentView, agents, market, portfolio, fx, analysisTickers, analysisSelectedAgents, isAnalyzing).  
* core/dom.js: exports DOM cache (resolved on DOMContentLoaded).  
* views/dashboard.js: initDashboard, renderDashboard, renderTickerTape, renderMarketGrid, _drawSparkline.  
* views/agents.js: initAgents, renderAgents (move the DOM.agentFilters click binding inside initAgents to remove duplicate top-level binding from current file).  
* views/analysis.js: initAnalysis, runAnalysis, handleAnalysisEvent, renderTickerTags, updateRunButton.  
* views/portfolio.js: initPortfolio, renderPortfolio, renderAllocChart, initPortfolioForm (refactored), clearAllHoldings, enableCashEditing.  
* ui/popups.js: openPopup, closePopup, all show*Popup functions, metricPopupMap. Disable popup click when underlying detail object is null.  
* ui/canvas-bg.js: initCanvasBg.  
* utils/portfolio-calc.js: pure functions described in section 4.  
* ++prototype/static/js/app.js++: becomes a ~30-line entry that imports above and runs init() (clock + nav + view inits + initial fetches + setInterval refresh).  
* ++prototype/static/index.html++: already type="module". No change to script tag.  
Dead-code / duplicate cleanup applied during split:  
* Remove duplicated DOM.agentFilters.forEach(...) binding currently sitting outside renderAgents (also re-bound on each render via class toggle); single binding inside initAgents.  
* Remove unused state.invested writes (it is recomputed elsewhere).  
* Drop _drawSparkline setTimeout(0) and call directly after innerHTML write.  
* Verify each id in ++prototype/static/index.html++ is unique (metric-popup, add-holding-popup use different IDs already; just audit and document).  
**4. Portfolio logic refactor**  
**Data shape (frontend state.portfolio)**  
* Cash always stored and displayed in USD.  
* position shape extended:  
    * ticker, shares, currency, avg_cost (native), current (native), pnl_usd (derived), value_usd (derived), weight (derived).  
****utils/portfolio-calc.js (pure)****  
* toUsd(amountNative, currency, fxRates) -> amountNative * (fxRates[currency] ?? 1).  
* computePositionDerived(pos, fxRates) -> returns {value_usd, pnl_usd}.  
* recalcPortfolio(portfolio, fxRates):  
    * Sets each position value_usd, pnl_usd.  
    * total_value = cash + Σ value_usd.  
    * total_pnl = Σ pnl_usd.  
    * Each position weight = value_usd / total_value * 100.  
    * Returns updated copy.  
* buildAllocationFromPositions(portfolio, palette):  
    * One slice per ticker by value_usd, plus a Cash slice for cash.  
    * Color cycled from palette deterministic by ticker hash.  
**Add Holding flow (++prototype/static/js/views/portfolio.js++)**  
* On submit:  
    * costUsd = shares * avg_cost * fxRates[currency].  
    * state.portfolio.cash -= costUsd (allow negative if user wants leverage; warn if cash < 0).  
    * Upsert position with the existing weighted-average-cost rules.  
    * recalcPortfolio -> renderPortfolio().  
* Live price indicator continues to call apiClient.getQuote(sym). Currency from quote is used as the position currency.  
**Clear All**  
* New button beside + Add Holding in ++prototype/static/index.html++:  
    * <button id="clear-holdings-btn" class="filter-btn" ...>Clear All</button>  
* Confirmation dialog reuses metric-popup-overlay (or simple window.confirm) with destructive copy.  
* On confirm, replace state.portfolio with blank object:  
    * cash: 0, total_value: 0, day_pnl: 0, total_return_pct: 0, positions: [], allocation: []  
    * metrics: {sharpe_ratio: null, max_drawdown: null, win_rate: null, beta: null, alpha: null, volatility: null}  
    * All *_detail: null.  
* Re-render: rows show —; popups disabled when detail is null (handled in ui/popups.js).  
**Editable Cash**  
* After Clear All, cash is 0; user needs to set initial cash. Click on #pf-cash card -> inline <input type=number> + Save/Cancel; on save updates state.portfolio.cash (USD) and recalculates.  
**Real-time price sync**  
* New setInterval (10s) on Portfolio view active:  
    * For each unique ticker in positions: apiClient.getQuote(ticker); update position.current.  
    * recalcPortfolio + renderPortfolio only if any current changed.  
* Skip when view inactive or state.portfolio.positions.length === 0.  
**Holdings table**  
* ++prototype/static/index.html++ header becomes:  
    * Ticker | Shares | Currency | Avg Cost | Current | Value (USD) | P&L (USD) | Weight  
* renderPortfolio writes value_usd & pnl_usd cells (USD via fmt.currency/fmt.currencyDec).  
* Day P&L card and Total Return derive from total_pnl_usd (Day P&L) and total_pnl_usd / cost_basis_usd.  
**Risk Metrics & Allocation**  
* Allocation chart no longer uses backend pf.allocation. Driven by buildAllocationFromPositions.  
* Risk Metrics rows render the live metrics object; if a value is null show — and skip popup binding.  
**5. Initial fetch sequencing**  
In app.js entry:  
1. apiClient.getFxRates() (cache state.fx).  
2. apiClient.getAgents() and apiClient.getMarket() and apiClient.getPortfolio() in parallel.  
3. recalcPortfolio(state.portfolio, state.fx.rates).  
4. Init each view module.  
5. Periodic refresh: market every 5s, FX every 5min, portfolio quotes every 10s.  
**6. Verification**  
Manual checklist after implementation:  
* /api/fx returns rates for at least USD/NTD/HKD/JPY (live or fallback).  
* Holdings table shows new Value (USD) column; numbers tie out: Σ value_usd + cash = Total Value.  
* Adding a position with currency=USD deducts cash exactly by shares * avg_cost.  
* Adding a position with currency=NTD deducts cash by shares * avg_cost * fx[NTD].  
* Clear All -> table empty, all stat cards show 0/—, popups inert.  
* Set cash inline to e.g. 100000, then add a position -> Total Value, Weight, Allocation chart all consistent.  
* All four nav views render without console errors after split.  
**Out of scope (call out)**  
* No persistence: refactor stays in-memory; backend /api/portfolio still seeds initial demo data, ignored after Clear All.  
* No live Sharpe/Beta computation; those remain — after Clear All until backend provides series-based metrics.  
  
![14 To-dos •Completed In Order](Attachments/6DC095D8-883E-4EB1-93AF-C6E017CB712A.png)  
