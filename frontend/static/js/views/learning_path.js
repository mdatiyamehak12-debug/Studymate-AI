// My Learning Path — AI Roadmap, Topic Completion & Quick Launchers
import { apiFetch, aiNotConfiguredBanner, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderLearningPath(container, navigate) {
  const [dRes, lpRes] = await Promise.all([
    apiFetch('/api/library/documents'),
    apiFetch('/api/learning-paths'),
  ]);
  state.documents = dRes.documents;
  let paths = lpRes.learning_paths;
  let activePath = paths[0] || null;

  function draw() {
    const topics = activePath?.topics || [];
    const doneCount = topics.filter((t) => t.completed).length;
    const pct = topics.length ? Math.round((doneCount / topics.length) * 100) : 0;
    const nextTopic = topics.find((t) => !t.completed);

    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div style="display:grid;grid-template-columns:300px 1fr;gap:18px;align-items:start;">
        <div class="card">
          <div class="card-header"><span class="card-title">🗺️ MY LEARNING PATH</span></div>
          <div style="background:var(--bg-elevated);padding:12px;border-radius:12px;margin-bottom:14px;">
            <label class="field-label">Analyze Large PDF into Roadmap</label>
            <select id="lp-doc" style="margin-bottom:8px;">
              ${state.documents.length ? state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.title)}</option>`).join('') : '<option value="">Upload a PDF first</option>'}
            </select>
            <button class="btn btn-sm btn-primary" id="gen-lp-btn" style="width:100%;">✨ Generate Learning Path</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:5px;">
            ${paths.map((p) => `
              <button class="nav-item ${activePath?.id === p.id ? 'active' : ''}" data-lpid="${p.id}" style="flex-direction:column;align-items:flex-start;">
                <span style="font-weight:600;font-size:13px;">${escapeHtml(p.title)}</span>
                <span style="font-size:11px;opacity:0.75;">${escapeHtml(p.folder_name)} · ${p.topics.filter((t) => t.completed).length}/${p.topics.length} done</span>
              </button>
            `).join('')}
          </div>
        </div>

        <div class="card">
          ${activePath ? `
            <div class="card-header" style="flex-wrap:wrap;">
              <div>
                <h2 class="card-title">${escapeHtml(activePath.title)}</h2>
                <div class="muted">${doneCount} of ${topics.length} topics completed (${pct}%)</div>
              </div>
              <div style="display:flex;gap:8px;">
                <button class="btn btn-sm" data-nav="studio">📝 Notes</button>
                <button class="btn btn-sm" data-nav="flashcards">🃏 Flashcards</button>
                <button class="btn btn-sm" data-nav="quizzes">✅ Quiz</button>
                <button class="btn btn-sm btn-primary" data-nav="tutor">🎓 AI Tutor</button>
              </div>
            </div>

            <div style="height:8px;background:rgba(148,163,184,0.2);border-radius:99px;margin-bottom:16px;">
              <div style="width:${pct}%;height:100%;background:var(--success);border-radius:99px;transition:width 0.3s;"></div>
            </div>

            ${nextTopic ? `
              <div style="padding:12px 16px;border-radius:12px;background:rgba(99,102,241,0.14);border:1px solid var(--accent);margin-bottom:16px;">
                <strong>Recommended Next Topic:</strong> ${escapeHtml(nextTopic.title)}
                <div class="muted" style="font-size:12.5px;">${escapeHtml(nextTopic.recommended_action || '')}</div>
              </div>
            ` : '<div class="pill pill-success" style="margin-bottom:14px;">🎉 All topics in this learning path completed!</div>'}

            <div style="display:flex;flex-direction:column;gap:10px;">
              ${topics.map((t) => `
                <div style="padding:14px;border:1px solid var(--border-color);border-radius:12px;background:${t.completed ? 'rgba(16,185,129,0.08)' : 'var(--bg-elevated)'};">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                    <label style="display:flex;align-items:center;gap:10px;cursor:pointer;">
                      <input type="checkbox" data-toggle-done="${escapeHtml(t.id)}" ${t.completed ? 'checked' : ''} />
                      <strong>${t.order}. ${escapeHtml(t.title)}</strong>
                    </label>
                    <div style="display:flex;gap:6px;align-items:center;">
                      <span class="pill">${t.estimated_minutes || 20} min</span>
                      <span class="pill ${t.difficulty === 'hard' ? 'pill-danger' : 'pill-warn'}">${escapeHtml(t.difficulty || 'medium')}</span>
                      <button class="btn btn-sm ${t.is_difficult ? 'btn-danger' : ''}" data-toggle-diff="${escapeHtml(t.id)}">${t.is_difficult ? '⚠ Marked Difficult' : 'Flag Difficult'}</button>
                    </div>
                  </div>
                  <div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;">
                    ${(t.subtopics || []).map((st) => `<span class="pill">${escapeHtml(st)}</span>`).join('')}
                  </div>
                </div>
              `).join('')}
            </div>
          ` : `<div class="muted" style="padding:48px;text-align:center;">Select a PDF on the left to build your structured Learning Roadmap.</div>`}
        </div>
      </div>
    `;

    container.querySelectorAll('[data-nav]').forEach((b) => b.addEventListener('click', () => navigate(b.dataset.nav)));
    container.querySelectorAll('[data-lpid]').forEach((b) => b.addEventListener('click', () => {
      activePath = paths.find((p) => p.id === Number(b.dataset.lpid));
      draw();
    }));

    container.querySelector('#gen-lp-btn')?.addEventListener('click', async () => {
      const docId = container.querySelector('#lp-doc').value;
      if (!docId) return showToast('Select a PDF first.', 'error');
      const btn = container.querySelector('#gen-lp-btn');
      btn.disabled = true;
      btn.textContent = 'Analyzing Chapters...';
      try {
        const res = await apiFetch('/api/learning-paths/generate', { method: 'POST', body: { document_id: Number(docId) } });
        applyGamificationDelta(res.gamification);
        paths = [res.learning_path, ...paths];
        activePath = res.learning_path;
        showToast('Learning Path created!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '✨ Generate Learning Path';
      }
    });

    container.querySelectorAll('[data-toggle-done]').forEach((chk) => chk.addEventListener('change', async () => {
      const res = await apiFetch(`/api/learning-paths/${activePath.id}/topic`, {
        method: 'PUT',
        body: { topic_id: chk.dataset.toggleDone, completed: chk.checked },
      });
      activePath.topics = res.topics;
      applyGamificationDelta(res.gamification);
      draw();
    }));

    container.querySelectorAll('[data-toggle-diff]').forEach((btn) => btn.addEventListener('click', async () => {
      const t = activePath.topics.find((x) => String(x.id) === btn.dataset.toggleDiff);
      const res = await apiFetch(`/api/learning-paths/${activePath.id}/topic`, {
        method: 'PUT',
        body: { topic_id: btn.dataset.toggleDiff, is_difficult: !t.is_difficult },
      });
      activePath.topics = res.topics;
      draw();
    }));
  }

  draw();
}

