// Customizable Study Dashboard View
import { apiFetch, escapeHtml, aiNotConfiguredBanner, showToast } from '../api.js';
import { state } from '../state.js';

export async function renderDashboard(container, navigate) {
  container.innerHTML = `<div class="card">Loading your study dashboard...</div>`;
  try {
    const data = await apiFetch('/api/dashboard/summary');
    const s = data.stats;
    const layout = (state.preferences?.dashboard_layout || [
      { id: 'stats', title: 'Study Overview', visible: true, size: 'full', order: 0 },
      { id: 'quick_actions', title: 'Quick Shortcuts', visible: true, size: 'half', order: 1 },
      { id: 'weekly_chart', title: 'Weekly Progress', visible: true, size: 'half', order: 2 },
      { id: 'recent_docs', title: 'Recent Documents', visible: true, size: 'half', order: 3 },
      { id: 'upcoming_exams', title: 'Upcoming Examinations', visible: true, size: 'half', order: 4 },
      { id: 'recommended', title: 'Recommended Next', visible: true, size: 'full', order: 5 },
    ]).slice().sort((a, b) => a.order - b.order);

    const maxMins = Math.max(30, ...data.weekly_chart.map((d) => d.minutes));
    const goalPct = Math.min(100, Math.round((s.today_minutes / Math.max(s.daily_goal_minutes, 1)) * 100));

    const widgetRenderers = {
      stats: () => `
        <div class="grid grid-4">
          <div class="card"><div class="stat-label">Subjects</div><div class="stat-value">${s.total_subjects}</div><div class="muted">Active folders</div></div>
          <div class="card"><div class="stat-label">Uploaded PDFs</div><div class="stat-value">${s.total_pdfs}</div><div class="muted">${s.total_notes} generated notes</div></div>
          <div class="card"><div class="stat-label">Flashcards & Quizzes</div><div class="stat-value">${s.total_flashcards} / ${s.completed_quizzes}</div><div class="muted">${s.due_flashcards} due for review</div></div>
          <div class="card"><div class="stat-label">Daily Study Goal</div><div class="stat-value">${s.today_minutes} / ${s.daily_goal_minutes}m</div><div style="height:6px;background:rgba(148,163,184,0.2);border-radius:99px;margin-top:8px;"><div style="width:${goalPct}%;height:100%;background:var(--success);border-radius:99px;"></div></div></div>
        </div>
      `,
      quick_actions: () => `
        <div class="card">
          <div class="card-header"><span class="card-title">⚡ Quick Shortcuts</span></div>
          <div style="display:flex;flex-wrap:wrap;gap:9px;">
            <button class="btn btn-accent-cta" data-nav="studio">✨ TRANSFORM MY PDF</button>
            <button class="btn btn-primary" data-nav="library">📤 Upload PDFs</button>
            <button class="btn" data-nav="tutor">🎓 Ask AI Tutor</button>
            <button class="btn" data-nav="vision">🖼️ Ask with Image</button>
            <button class="btn" data-nav="diagrams">🧬 Diagram Studio</button>
            <button class="btn" data-nav="studyverse">🎧 Open Study Room</button>
          </div>
        </div>
      `,
      weekly_chart: () => `
        <div class="card">
          <div class="card-header"><span class="card-title">📊 Weekly Study Progress</span><span class="pill">${s.streak_days}d streak</span></div>
          <div style="display:flex;align-items:flex-end;gap:10px;height:140px;padding-top:12px;">
            ${data.weekly_chart.map((d) => {
              const h = Math.max(8, Math.round((d.minutes / maxMins) * 100));
              return `
                <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;">
                  <span style="font-size:11px;" class="muted">${d.minutes}m</span>
                  <div style="width:100%;height:${h}px;border-radius:8px 8px 4px 4px;background:linear-gradient(180deg,var(--accent),var(--accent-2));"></div>
                  <span style="font-size:10px;" class="muted">${d.date.slice(5)}</span>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      `,
      recent_docs: () => `
        <div class="card">
          <div class="card-header"><span class="card-title">📄 Recent Documents</span><button class="btn btn-sm" data-nav="library">Open Library</button></div>
          ${data.recent_documents.length ? data.recent_documents.map((d) => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--border-color);">
              <div>
                <div style="font-weight:600;font-size:13.5px;">${escapeHtml(d.title)}</div>
                <div class="muted" style="font-size:11.5px;">${escapeHtml(d.folder_name)} · ${d.page_count} pages</div>
              </div>
              <button class="btn btn-sm btn-primary" data-transform-doc="${d.id}">Transform</button>
            </div>
          `).join('') : `<div class="muted">No PDFs uploaded yet. Head to My Library to upload your first chapter!</div>`}
        </div>
      `,
      upcoming_exams: () => `
        <div class="card">
          <div class="card-header"><span class="card-title">📅 Upcoming Examinations</span><button class="btn btn-sm" data-nav="revision">Exam Prep</button></div>
          ${data.upcoming_exams.length ? data.upcoming_exams.map((e) => `
            <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--border-color);">
              <div><strong>${escapeHtml(e.title)}</strong><div class="muted" style="font-size:11.5px;">${escapeHtml(e.folder_name)}</div></div>
              <span class="pill pill-warn">${escapeHtml(e.exam_date)}</span>
            </div>
          `).join('') : `<div class="muted">No upcoming exams added yet. Add exam dates in Revision Centre.</div>`}
        </div>
      `,
      recommended: () => `
        <div class="card">
          <div class="card-header"><span class="card-title">🧭 Recommended Next Activities</span></div>
          <div class="grid grid-3">
            ${data.recommendations.length ? data.recommendations.map((r) => `
              <div class="card" style="padding:14px;background:var(--bg-elevated);">
                <strong>${escapeHtml(r.title)}</strong>
                <p class="muted" style="margin:6px 0 10px;">${escapeHtml(r.detail)}</p>
                <button class="btn btn-sm btn-primary" data-nav="${r.action}">Open →</button>
              </div>
            `).join('') : `<div class="muted">You're all caught up! Explore Diagram Studio or Research Explorer.</div>`}
          </div>
        </div>
      `,
    };

    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div class="card" style="margin-bottom:18px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div>
          <h2 style="font-size:22px;font-weight:800;">Welcome back, ${escapeHtml(state.user.full_name)} 👋</h2>
          <p class="muted">${escapeHtml(state.user.university || 'StudyMate Scholar')} ${state.user.major ? `· ${escapeHtml(state.user.major)}` : ''}</p>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-sm" id="customize-dash-btn">🎛️ Customize Layout</button>
          <button class="btn btn-accent-cta" data-nav="studio">✨ TRANSFORM MY PDF</button>
        </div>
      </div>

      <div id="dash-widgets" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;">
        ${layout.filter((w) => w.visible).map((w) => `
          <div style="grid-column:${w.size === 'full' ? 'span 2' : 'span 1'};">
            ${widgetRenderers[w.id] ? widgetRenderers[w.id]() : ''}
          </div>
        `).join('')}
      </div>
    `;

    container.querySelectorAll('[data-nav]').forEach((el) => {
      el.addEventListener('click', () => navigate(el.getAttribute('data-nav')));
    });
    container.querySelectorAll('[data-transform-doc]').forEach((el) => {
      el.addEventListener('click', () => {
        state.selectedDocForStudio = Number(el.getAttribute('data-transform-doc'));
        navigate('studio');
      });
    });

    container.querySelector('#customize-dash-btn')?.addEventListener('click', () => {
      const panel = document.createElement('div');
      panel.className = 'card';
      panel.style.marginBottom = '18px';
      panel.innerHTML = `
        <div class="card-header"><span class="card-title">Customize Dashboard Widgets</span><button class="btn btn-sm btn-primary" id="save-dash-layout">Save Layout</button></div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${layout.map((w, idx) => `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px;border:1px solid var(--border-color);border-radius:10px;">
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
                <input type="checkbox" class="w-vis" data-idx="${idx}" ${w.visible ? 'checked' : ''} />
                <strong>${escapeHtml(w.title)}</strong>
              </label>
              <div style="display:flex;gap:6px;">
                <select class="w-size" data-idx="${idx}" style="width:auto;padding:4px 8px;">
                  <option value="half" ${w.size === 'half' ? 'selected' : ''}>Half Width</option>
                  <option value="full" ${w.size === 'full' ? 'selected' : ''}>Full Width</option>
                </select>
                <button class="btn btn-sm w-up" data-idx="${idx}">↑</button>
                <button class="btn btn-sm w-down" data-idx="${idx}">↓</button>
              </div>
            </div>
          `).join('')}
        </div>
      `;
      container.prepend(panel);
      panel.querySelectorAll('.w-up').forEach((b) => b.addEventListener('click', () => {
        const i = Number(b.getAttribute('data-idx'));
        if (i > 0) {
          [layout[i - 1], layout[i]] = [layout[i], layout[i - 1]];
          layout.forEach((x, k) => (x.order = k));
          state.preferences.dashboard_layout = layout;
          renderDashboard(container, navigate);
        }
      }));
      panel.querySelectorAll('.w-down').forEach((b) => b.addEventListener('click', () => {
        const i = Number(b.getAttribute('data-idx'));
        if (i < layout.length - 1) {
          [layout[i + 1], layout[i]] = [layout[i], layout[i + 1]];
          layout.forEach((x, k) => (x.order = k));
          state.preferences.dashboard_layout = layout;
          renderDashboard(container, navigate);
        }
      }));
      panel.querySelector('#save-dash-layout').addEventListener('click', async () => {
        panel.querySelectorAll('.w-vis').forEach((c) => { layout[Number(c.dataset.idx)].visible = c.checked; });
        panel.querySelectorAll('.w-size').forEach((sEl) => { layout[Number(sEl.dataset.idx)].size = sEl.value; });
        await apiFetch('/api/auth/preferences', { method: 'PUT', body: { dashboard_layout: layout } });
        state.preferences.dashboard_layout = layout;
        showToast('Dashboard layout saved to your account!', 'success');
        renderDashboard(container, navigate);
      });
    });
  } catch (err) {
    container.innerHTML = `<div class="card">Error loading dashboard: ${escapeHtml(err.message)}</div>`;
  }
}

