// My Progress & Student Gamification View
import { apiFetch, escapeHtml } from '../api.js';

export async function renderProgress(container) {
  const data = await apiFetch('/api/gamification/summary');
  const lvlPct = Math.min(100, Math.round(((data.xp % 200) / 200) * 100));

  container.innerHTML = `
    <div class="grid grid-3" style="margin-bottom:18px;">
      <div class="card"><div class="stat-label">Scholar Level</div><div class="stat-value">Level ${data.level}</div><div class="muted">${data.xp} / ${data.next_level_xp} XP</div><div style="height:6px;background:rgba(148,163,184,0.2);border-radius:99px;margin-top:8px;"><div style="width:${lvlPct}%;height:100%;background:var(--accent);border-radius:99px;"></div></div></div>
      <div class="card"><div class="stat-label">Study Streak</div><div class="stat-value">🔥 ${data.streak_days} Days</div><div class="muted">Keep studying daily to level up!</div></div>
      <div class="card"><div class="stat-label">Unlocked Badges</div><div class="stat-value">${data.badges.filter((b) => b.unlocked).length} / ${data.badges.length}</div><div class="muted">Milestones earned</div></div>
    </div>

    <div class="grid grid-2" style="margin-bottom:18px;">
      <div class="card">
        <div class="card-header"><span class="card-title">🎯 Weekly Challenges</span></div>
        ${data.weekly_challenges.map((c) => {
          const pct = Math.min(100, Math.round((c.current / Math.max(c.target, 1)) * 100));
          return `
            <div style="margin-bottom:14px;">
              <div style="display:flex;justify-content:space-between;font-size:13px;"><strong>${escapeHtml(c.title)}</strong><span>${c.current}/${c.target}</span></div>
              <div style="height:7px;background:rgba(148,163,184,0.2);border-radius:99px;margin-top:5px;"><div style="width:${pct}%;height:100%;background:var(--success);border-radius:99px;"></div></div>
            </div>
          `;
        }).join('')}
      </div>

      <div class="card">
        <div class="card-header"><span class="card-title">📚 Subject Completion Levels</span></div>
        ${data.subjects.map((s) => `
          <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--border-color);">
            <strong>${escapeHtml(s.name)}</strong>
            <span class="muted">${s.docs} PDFs · ${s.notes} Notes · ${s.quizzes} Quizzes</span>
          </div>
        `).join('')}
      </div>
    </div>

    <div class="card">
      <div class="card-header"><span class="card-title">🏅 Achievement Badges</span></div>
      <div class="grid grid-4" style="gap:12px;">
        ${data.badges.map((b) => `
          <div class="card" style="padding:14px;opacity:${b.unlocked ? 1 : 0.45};background:${b.unlocked ? 'var(--bg-elevated)' : 'transparent'};">
            <div style="font-size:24px;margin-bottom:6px;">${b.unlocked ? '🏆' : '🔒'}</div>
            <strong style="font-size:14px;">${escapeHtml(b.title)}</strong>
            <p class="muted" style="font-size:12px;margin-top:4px;">${escapeHtml(b.description)}</p>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

