// Research Paper Explorer — OpenAlex / arXiv Academic Search & AI Methodology Breakdown
import { apiFetch, aiNotConfiguredBanner, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderResearch(container) {
  const [fRes, savedRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/research/papers'),
  ]);
  state.folders = fRes.folders;
  let searchResults = [];
  let savedPapers = savedRes.papers;
  let activePaper = savedPapers[0] || null;

  function draw() {
    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div class="card" style="margin-bottom:18px;">
        <div class="card-header"><h2 class="card-title">🔬 Academic Research Paper Explorer</h2></div>
        <form id="res-search-form" style="display:flex;gap:10px;flex-wrap:wrap;">
          <input class="input" id="res-query" style="flex:1;min-width:240px;" placeholder="Search peer-reviewed papers (e.g. CRISPR Cas9 prime editing, bioreactor kLa)..." required />
          <select id="res-source" style="width:160px;">
            <option value="openalex">OpenAlex</option>
            <option value="arxiv">arXiv Preprints</option>
          </select>
          <button class="btn btn-primary" type="submit" id="res-search-btn">Search Academic Sources</button>
        </form>
        ${searchResults.length ? `
          <div class="grid grid-2" style="margin-top:16px;gap:12px;">
            ${searchResults.map((p, idx) => `
              <div class="card" style="padding:14px;background:var(--bg-elevated);">
                <div style="display:flex;justify-content:space-between;gap:8px;">
                  <strong style="font-size:14px;">${escapeHtml(p.title)}</strong>
                  <span class="pill">${p.year || 'N/A'}</span>
                </div>
                <div class="muted" style="font-size:11.5px;margin:4px 0;">${escapeHtml((p.authors || []).join(', '))}</div>
                <p class="muted" style="font-size:12px;max-height:72px;overflow:hidden;">${escapeHtml(p.abstract || 'No abstract available.')}</p>
                <div style="display:flex;gap:8px;margin-top:10px;">
                  <button class="btn btn-sm btn-primary" data-save-res="${idx}">+ Save to Research Folder</button>
                  ${p.url ? `<a class="btn btn-sm" href="${escapeHtml(p.url)}" target="_blank" rel="noopener">↗ Source</a>` : ''}
                </div>
              </div>
            `).join('')}
          </div>
        ` : ''}
      </div>

      <div style="display:grid;grid-template-columns:320px 1fr;gap:18px;align-items:start;">
        <div class="card">
          <div class="card-header"><span class="card-title">Saved Papers (${savedPapers.length})</span></div>
          <div style="display:flex;flex-direction:column;gap:5px;max-height:55vh;overflow-y:auto;">
            ${savedPapers.length ? savedPapers.map((p) => `
              <button class="nav-item ${activePaper?.id === p.id ? 'active' : ''}" data-saved-pid="${p.id}" style="flex-direction:column;align-items:flex-start;">
                <span style="font-weight:600;font-size:13px;">${escapeHtml(p.title)}</span>
                <span style="font-size:11px;opacity:0.75;">${escapeHtml(p.source)} · ${p.year || ''}</span>
              </button>
            `).join('') : '<div class="muted">Save papers from search above to analyze methodology & findings.</div>'}
          </div>
        </div>

        <div class="card">
          ${activePaper ? `
            <div class="card-header">
              <div>
                <h3 class="card-title">${escapeHtml(activePaper.title)}</h3>
                <div class="muted">${escapeHtml((activePaper.authors || []).join(', '))} · ${activePaper.year || ''}</div>
              </div>
            </div>
            <p style="font-size:13.5px;margin-bottom:14px;">${escapeHtml(activePaper.abstract || 'No abstract stored.')}</p>
            <form id="res-analyze-form" style="display:flex;gap:8px;margin-bottom:14px;">
              <input class="input" id="res-q" placeholder="Ask a specific question about this paper (or leave blank for full breakdown)..." />
              <button class="btn btn-primary" type="submit" id="res-analyze-btn">✨ AI Analyze Paper</button>
            </form>
            ${activePaper.analysis?.summary ? `
              <div style="display:flex;flex-direction:column;gap:10px;background:var(--bg-elevated);padding:14px;border-radius:12px;">
                <div><strong>Summary:</strong> <div class="muted">${escapeHtml(activePaper.analysis.summary)}</div></div>
                <div><strong>Methodology:</strong> <div class="muted">${escapeHtml(activePaper.analysis.methodology)}</div></div>
                <div><strong>Key Findings:</strong><ul>${(activePaper.analysis.key_findings || []).map((f) => `<li class="muted">${escapeHtml(f)}</li>`).join('')}</ul></div>
                <div><strong>Limitations:</strong><ul>${(activePaper.analysis.limitations || []).map((l) => `<li class="muted">${escapeHtml(l)}</li>`).join('')}</ul></div>
                ${activePaper.analysis.answer_to_question ? `<div><strong>Answer:</strong> <div class="muted">${escapeHtml(activePaper.analysis.answer_to_question)}</div></div>` : ''}
              </div>
            ` : ''}
          ` : '<div class="muted" style="padding:36px;text-align:center;">Select a saved paper to view its abstract and AI analysis.</div>'}
        </div>
      </div>
    `;

    container.querySelector('#res-search-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = container.querySelector('#res-search-btn');
      btn.disabled = true;
      btn.textContent = 'Searching...';
      try {
        const res = await apiFetch(`/api/research/search?q=${encodeURIComponent(container.querySelector('#res-query').value)}&source=${container.querySelector('#res-source').value}`);
        searchResults = res.papers;
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = 'Search Academic Sources';
      }
    });

    container.querySelectorAll('[data-save-res]').forEach((b) => b.addEventListener('click', async () => {
      const p = searchResults[Number(b.dataset.saveRes)];
      const res = await apiFetch('/api/research/papers', { method: 'POST', body: { ...p, folder_id: state.folders[0]?.id || null } });
      savedPapers = [res.paper, ...savedPapers];
      activePaper = res.paper;
      showToast('Paper saved to your Research Explorer!', 'success');
      draw();
    }));

    container.querySelectorAll('[data-saved-pid]').forEach((b) => b.addEventListener('click', () => {
      activePaper = savedPapers.find((p) => p.id === Number(b.dataset.savedPid));
      draw();
    }));

    container.querySelector('#res-analyze-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = container.querySelector('#res-analyze-btn');
      btn.disabled = true;
      btn.textContent = 'Analyzing...';
      try {
        const res = await apiFetch(`/api/research/papers/${activePaper.id}/analyze`, {
          method: 'POST',
          body: { question: container.querySelector('#res-q').value },
        });
        activePaper.analysis = res.analysis;
        applyGamificationDelta(res.gamification);
        showToast('Paper analysis complete!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '✨ AI Analyze Paper';
      }
    });
  }

  draw();
}

