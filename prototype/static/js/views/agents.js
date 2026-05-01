import { state } from '../core/state.js';

export function renderAgents(DOM, filter = 'all') {
  DOM.agentFilters.forEach((b) => {
    b.classList.toggle('active', b.dataset.filter === filter);
  });

  const filtered =
    filter === 'all' ? state.agents : state.agents.filter((a) => a.category === filter);

  DOM.agentsGrid.innerHTML = filtered
    .map(
      (a) => `
    <div class="agent-card">
      <div class="ac-header">
        <div class="ac-icon">${a.icon}</div>
        <div class="ac-info">
          <div class="ac-name">${a.name}</div>
          <div class="ac-title">${a.title}</div>
        </div>
      </div>
      <div class="ac-desc">${a.strategy}</div>
      <div class="ac-tech-box">
        <div class="tb-item"><strong>🧠 Reasoning:</strong> ${a.reasoning}</div>
        <div class="tb-item"><strong>⚙️ Model:</strong> ${a.model}</div>
        <div class="tb-item"><strong>📊 Data Sources:</strong> ${a.data_sources.join(', ')}</div>
      </div>
      <div class="ac-tags">
        <span class="ac-tag">${a.category}</span>
        <span class="ac-tag">Active</span>
      </div>
    </div>
  `
    )
    .join('');
}

export function initAgents(DOM) {
  DOM.agentFilters.forEach((btn) => {
    btn.addEventListener('click', (e) => {
      const target = e.target.closest('.filter-btn');
      if (!target?.dataset.filter) return;
      renderAgents(DOM, target.dataset.filter);
    });
  });
}
