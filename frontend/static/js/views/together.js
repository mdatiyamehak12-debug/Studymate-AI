// Study Together — Secure Folder/Note Sharing, Collaborative Spaces & Quiz Challenges
import { apiFetch, escapeHtml, renderMarkdown, showToast } from '../api.js';
import { state } from '../state.js';

export async function renderTogether(container) {
  const [fRes, nRes, qRes, tRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/studio/notes'),
    apiFetch('/api/quizzes'),
    apiFetch('/api/together/spaces'),
  ]);
  state.folders = fRes.folders;
  let notes = nRes.notes;
  let quizzes = qRes.quizzes;
  let spaces = tRes.spaces;
  let challenges = tRes.challenges;
  let joinedSpace = null;
  let joinedChallenge = null;
  let challengeAnswers = {};
  let challengeResult = null;

  function draw() {
    container.innerHTML = `
      <div class="grid grid-2" style="align-items:start;margin-bottom:18px;">
        <div class="card">
          <div class="card-header"><span class="card-title">🤝 Create Shared Study Space</span></div>
          <form id="create-space-form">
            <div class="form-group">
              <label class="field-label">Space Title</label>
              <input class="input" id="sp-title" required placeholder="e.g. Biotech Finals Group" />
            </div>
            <div class="grid grid-2" style="gap:10px;">
              <div class="form-group">
                <label class="field-label">Share Subject Folder</label>
                <select id="sp-folder">
                  <option value="">None</option>
                  ${state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)}</option>`).join('')}
                </select>
              </div>
              <div class="form-group">
                <label class="field-label">Share Specific Note</label>
                <select id="sp-note">
                  <option value="">None</option>
                  ${notes.map((n) => `<option value="${n.id}">${escapeHtml(n.title)}</option>`).join('')}
                </select>
              </div>
            </div>
            <div class="form-group">
              <label class="field-label">Access Permission</label>
              <select id="sp-perm">
                <option value="collaborate">Collaborate (View + Group Discussion)</option>
                <option value="view">View Only</option>
              </select>
            </div>
            <button class="btn btn-primary" type="submit">🔗 Generate Share Link Token</button>
          </form>

          <div style="margin-top:16px;">
            <strong style="font-size:12.5px;">Your Shared Spaces</strong>
            ${spaces.map((s) => `
              <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--border-color);">
                <div>
                  <strong>${escapeHtml(s.title)}</strong>
                  <div class="muted" style="font-size:11.5px;">Token: <code>${escapeHtml(s.share_token)}</code> · ${escapeHtml(s.permission)}</div>
                </div>
                <button class="btn btn-sm" data-open-token="${escapeHtml(s.share_token)}">Open</button>
              </div>
            `).join('')}
          </div>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title">🏆 Quiz Challenges & Friend Join</span></div>
          <form id="create-ch-form" style="display:flex;gap:8px;margin-bottom:14px;">
            <select id="ch-quiz" style="flex:1;">
              ${quizzes.length ? quizzes.map((q) => `<option value="${q.id}">${escapeHtml(q.title)}</option>`).join('') : '<option value="">Create a quiz first</option>'}
            </select>
            <button class="btn btn-primary btn-sm" type="submit">Create Challenge</button>
          </form>

          ${challenges.map((c) => `
            <div style="padding:8px 0;border-bottom:1px solid var(--border-color);display:flex;justify-content:space-between;align-items:center;">
              <div>
                <strong>${escapeHtml(c.title)}</strong>
                <div class="muted" style="font-size:11.5px;">Code: <code>${escapeHtml(c.challenge_code)}</code> · ${c.leaderboard.length} entries</div>
              </div>
              <button class="btn btn-sm" data-open-ch="${escapeHtml(c.challenge_code)}">Play</button>
            </div>
          `).join('')}

          <div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--border-color);">
            <label class="field-label">Join by Share Token or Quiz Challenge Code</label>
            <div style="display:flex;gap:8px;">
              <input class="input" id="join-code-input" placeholder="Paste space token or QUIZ-XXXXXX" />
              <button class="btn btn-primary btn-sm" id="join-code-btn">Join</button>
            </div>
          </div>
        </div>
      </div>

      ${joinedSpace ? `
        <div class="card" style="margin-bottom:18px;">
          <div class="card-header">
            <div><h3 class="card-title">Collaborative Space: ${escapeHtml(joinedSpace.title)}</h3><div class="muted">Hosted by ${escapeHtml(joinedSpace.owner_name)} · Permission: ${escapeHtml(joinedSpace.permission)}</div></div>
          </div>
          ${joinedSpace.note_content ? `<div style="margin-bottom:14px;padding:12px;border:1px solid var(--border-color);border-radius:10px;"><h4>${escapeHtml(joinedSpace.note_title)}</h4>${renderMarkdown(joinedSpace.note_content)}</div>` : ''}
          ${(joinedSpace.folder_notes || []).length ? `<div style="margin-bottom:14px;"><strong>Shared Folder Notes:</strong> ${(joinedSpace.folder_notes || []).map((n) => `<span class="pill">${escapeHtml(n.title)}</span>`).join(' ')}</div>` : ''}
          <div class="chat-stream" style="max-height:240px;">
            ${joinedSpace.messages.map((m) => `<div class="chat-msg assistant"><strong>${escapeHtml(m.author)}:</strong> ${escapeHtml(m.message)}</div>`).join('')}
          </div>
          ${joinedSpace.permission === 'collaborate' ? `
            <form id="sp-msg-form" style="display:flex;gap:8px;margin-top:10px;">
              <input class="input" id="sp-msg-inp" placeholder="Share a study tip or ask the group..." required />
              <button class="btn btn-primary btn-sm" type="submit">Post</button>
            </form>
          ` : ''}
        </div>
      ` : ''}

      ${joinedChallenge ? `
        <div class="card">
          <div class="card-header"><h3 class="card-title">⚡ ${escapeHtml(joinedChallenge.title)} (${escapeHtml(joinedChallenge.challenge_code)})</h3></div>
          <div class="grid grid-2">
            <div>
              ${joinedChallenge.questions.map((q, idx) => `
                <div style="margin-bottom:12px;">
                  <strong>Q${idx + 1}. ${escapeHtml(q.question)}</strong>
                  ${(q.options || []).map((o, oi) => `
                    <label style="display:block;margin-top:4px;cursor:pointer;">
                      <input type="radio" name="chq_${idx}" value="${oi}" ${Number(challengeAnswers[idx]) === oi ? 'checked' : ''} /> ${escapeHtml(o)}
                    </label>
                  `).join('')}
                </div>
              `).join('')}
              <button class="btn btn-primary" id="submit-ch-btn">Submit Challenge Score</button>
              ${challengeResult ? `<div class="pill pill-success" style="margin-left:10px;">You scored ${challengeResult.score}/${challengeResult.total} (${challengeResult.percentage}%)</div>` : ''}
            </div>
            <div>
              <h4>Leaderboard</h4>
              ${(joinedChallenge.leaderboard || []).map((row, i) => `
                <div style="display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid var(--border-color);">
                  <span>#${i + 1} ${escapeHtml(row.player_name)}</span>
                  <strong>${row.score}/${row.total} (${row.percentage}%)</strong>
                </div>
              `).join('')}
            </div>
          </div>
        </div>
      ` : ''}
    `;

    container.querySelector('#create-space-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const fVal = container.querySelector('#sp-folder').value;
      const nVal = container.querySelector('#sp-note').value;
      const res = await apiFetch('/api/together/spaces', {
        method: 'POST',
        body: {
          title: container.querySelector('#sp-title').value,
          folder_id: fVal ? Number(fVal) : null,
          note_id: nVal ? Number(nVal) : null,
          permission: container.querySelector('#sp-perm').value,
        },
      });
      spaces = [res.space, ...spaces];
      showToast(`Share token created: ${res.space.share_token}`, 'success');
      draw();
    });

    container.querySelector('#create-ch-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const qid = container.querySelector('#ch-quiz').value;
      if (!qid) return showToast('Create a quiz first.', 'error');
      const res = await apiFetch('/api/together/challenges', { method: 'POST', body: { quiz_id: Number(qid) } });
      challenges = [res.challenge, ...challenges];
      showToast(`Challenge code: ${res.challenge.challenge_code}`, 'success');
      draw();
    });

    async function openToken(tok) {
      const res = await apiFetch(`/api/together/spaces/${encodeURIComponent(tok)}`);
      joinedSpace = res.space;
      draw();
    }
    async function openChallenge(code) {
      const res = await apiFetch(`/api/together/challenges/${encodeURIComponent(code)}`);
      joinedChallenge = res.challenge;
      challengeAnswers = {};
      challengeResult = null;
      draw();
    }

    container.querySelectorAll('[data-open-token]').forEach((b) => b.addEventListener('click', () => openToken(b.dataset.openToken)));
    container.querySelectorAll('[data-open-ch]').forEach((b) => b.addEventListener('click', () => openChallenge(b.dataset.openCh)));
    container.querySelector('#join-code-btn')?.addEventListener('click', async () => {
      const val = container.querySelector('#join-code-input').value.trim();
      if (!val) return;
      try {
        if (val.toUpperCase().startsWith('QUIZ-')) await openChallenge(val.toUpperCase());
        else await openToken(val);
      } catch (err) { showToast(err.message, 'error'); }
    });

    container.querySelector('#sp-msg-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const res = await apiFetch(`/api/together/spaces/${joinedSpace.share_token}/messages`, {
        method: 'POST',
        body: { message: container.querySelector('#sp-msg-inp').value },
      });
      joinedSpace.messages = res.messages;
      draw();
    });

    container.querySelectorAll('input[type="radio"]').forEach((r) => r.addEventListener('change', (e) => {
      challengeAnswers[e.target.name.split('_')[1]] = Number(e.target.value);
    }));

    container.querySelector('#submit-ch-btn')?.addEventListener('click', async () => {
      const res = await apiFetch(`/api/together/challenges/${joinedChallenge.challenge_code}`, {
        method: 'POST',
        body: { player_name: state.user.full_name, answers: challengeAnswers },
      });
      challengeResult = res;
      joinedChallenge.leaderboard = res.leaderboard;
      draw();
    });
  }

  draw();
}

