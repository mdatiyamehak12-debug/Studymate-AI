// Smart Revision Centre (Spaced Repetition, Weak Topics) & Exam Preparation
import { apiFetch, aiNotConfiguredBanner, escapeHtml, renderMarkdown, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderRevision(container, navigate) {
  const [fRes, revRes, examRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/revision/summary'),
    apiFetch('/api/exams'),
  ]);
  state.folders = fRes.folders;
  let rev = revRes;
  let exams = examRes.exams;
  let activeExam = exams[0] || null;

  function draw() {
    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div class="grid grid-3" style="margin-bottom:18px;">
        <div class="card"><div class="stat-label">Cards Due Now</div><div class="stat-value">${rev.due_cards.length}</div><div class="muted">Spaced repetition queue</div></div>
        <div class="card"><div class="stat-label">Forgotten Cards</div><div class="stat-value">${rev.forgotten_cards.length}</div><div class="muted">Needs extra practice</div></div>
        <div class="card"><div class="stat-label">Daily Goal Progress</div><div class="stat-value">${rev.today_minutes} / ${rev.daily_goal_minutes}m</div><div class="muted">Keep revision consistent</div></div>
      </div>

      <div class="grid grid-2" style="align-items:start;margin-bottom:18px;">
        <div class="card">
          <div class="card-header">
            <span class="card-title">🧠 Due Spaced Repetition Queue</span>
            <button class="btn btn-sm btn-primary" data-nav="flashcards">Open Flashcards</button>
          </div>
          ${rev.due_cards.length ? rev.due_cards.slice(0, 8).map((c) => `
            <div style="padding:10px;border:1px solid var(--border-color);border-radius:10px;margin-bottom:8px;">
              <div style="font-weight:600;font-size:13.5px;">${escapeHtml(c.question)}</div>
              <div class="muted" style="font-size:11.5px;">${escapeHtml(c.folder_name)} · ${escapeHtml(c.deck_title)}</div>
            </div>
          `).join('') : '<div class="muted">All scheduled flashcards are reviewed for now!</div>'}
        </div>

        <div class="card">
          <div class="card-header">
            <span class="card-title">⚠️ Weak Topics & Forgotten Cards</span>
            <button class="btn btn-sm" data-nav="quizzes">Practice Quiz</button>
          </div>
          ${rev.weak_topics.length ? rev.weak_topics.map((w) => `
            <div style="display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--border-color);">
              <span>${escapeHtml(w.topic)}</span>
              <span class="pill pill-danger">${w.mistake_frequency} mistake(s)</span>
            </div>
          `).join('') : '<div class="muted">No weak topics flagged yet — take quizzes to detect gaps automatically.</div>'}
          ${rev.forgotten_cards.length ? `
            <div style="margin-top:12px;">
              <strong style="font-size:12.5px;">Most Forgotten Cards:</strong>
              ${rev.forgotten_cards.slice(0, 4).map((c) => `<div class="muted" style="font-size:12px;margin-top:4px;">• ${escapeHtml(c.question)} (${c.mistake_count} misses)</div>`).join('')}
            </div>
          ` : ''}
        </div>
      </div>

      <!-- Exam Preparation Section -->
      <div class="card">
        <div class="card-header" style="flex-wrap:wrap;">
          <div>
            <h2 class="card-title">📅 Exam Preparation & Study Timetables</h2>
            <div class="muted">Track exam dates, chapter completion, study timetables, and AI-predicted practice questions.</div>
          </div>
        </div>

        <form id="exam-create-form" class="grid grid-4" style="gap:10px;align-items:end;background:var(--bg-elevated);padding:14px;border-radius:12px;margin-bottom:18px;">
          <div>
            <label class="field-label">Subject</label>
            <select id="ex-folder">
              ${state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)}</option>`).join('')}
            </select>
          </div>
          <div>
            <label class="field-label">Examination Title</label>
            <input class="input" id="ex-title" required placeholder="e.g. Molecular Biology Midterm" />
          </div>
          <div>
            <label class="field-label">Exam Date</label>
            <input class="input" type="date" id="ex-date" required />
          </div>
          <div>
            <label class="field-label">Syllabus Chapters (comma-separated)</label>
            <input class="input" id="ex-chapters" placeholder="DNA Replication, Lac Operon, PCR" />
          </div>
          <button class="btn btn-primary" type="submit" style="grid-column:span 4;">+ Create Exam & Generate Study Timetable</button>
        </form>

        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
          ${exams.map((ex) => `
            <button class="btn btn-sm ${activeExam?.id === ex.id ? 'btn-primary' : ''}" data-exid="${ex.id}">
              ${escapeHtml(ex.title)} (${escapeHtml(ex.exam_date)})
            </button>
          `).join('')}
        </div>

        ${activeExam ? `
          <div class="grid grid-2" style="gap:16px;">
            <div>
              <h4 style="margin-bottom:8px;">Chapter Preparation Progress</h4>
              ${activeExam.syllabus_chapters.map((ch, idx) => `
                <label style="display:flex;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid var(--border-color);cursor:pointer;">
                  <input type="checkbox" data-ex-ch="${idx}" ${ch.completed ? 'checked' : ''} />
                  <span style="${ch.completed ? 'text-decoration:line-through;opacity:0.65;' : ''}">${escapeHtml(ch.name)}</span>
                </label>
              `).join('')}

              <h4 style="margin:14px 0 8px;">Study Timetable</h4>
              ${activeExam.timetable.map((t) => `
                <div style="display:flex;justify-content:space-between;font-size:12.5px;padding:6px 0;border-bottom:1px solid var(--border-color);">
                  <span><strong>${escapeHtml(t.date)}</strong> · ${escapeHtml(t.chapter)}</span>
                  <span class="muted">${escapeHtml(t.task)}</span>
                </div>
              `).join('')}
            </div>

            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                <h4>AI Practice & Predicted Questions</h4>
                <button class="btn btn-sm btn-primary" id="gen-ex-pred-btn">✨ Generate 2/5/10-Mark Predictions</button>
              </div>
              <div class="ai-banner" style="padding:8px 12px;font-size:12px;">
                <div><strong>Important Notice:</strong> Questions below are AI-generated study predictions based on your syllabus — they are not guaranteed examination questions.</div>
              </div>
              ${activeExam.predicted_questions.length ? activeExam.predicted_questions.map((q) => `
                <div style="padding:12px;border:1px solid var(--border-color);border-radius:10px;margin-bottom:10px;">
                  <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
                    <span class="pill pill-warn">AI Prediction · ${q.marks}-Mark</span>
                  </div>
                  <strong>${escapeHtml(q.question)}</strong>
                  <div class="muted" style="margin-top:6px;">${renderMarkdown(q.model_answer)}</div>
                </div>
              `).join('') : '<div class="muted">Click "Generate 2/5/10-Mark Predictions" to create exam-style practice questions.</div>'}
            </div>
          </div>
        ` : '<div class="muted">Add an upcoming exam above to generate a personalized study timetable.</div>'}
      </div>
    `;

    container.querySelectorAll('[data-nav]').forEach((b) => b.addEventListener('click', () => navigate(b.dataset.nav)));
    container.querySelectorAll('[data-exid]').forEach((b) => b.addEventListener('click', () => {
      activeExam = exams.find((x) => x.id === Number(b.dataset.exid));
      draw();
    }));

    container.querySelector('#exam-create-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const res = await apiFetch('/api/exams', {
        method: 'POST',
        body: {
          folder_id: Number(container.querySelector('#ex-folder').value),
          title: container.querySelector('#ex-title').value,
          exam_date: container.querySelector('#ex-date').value,
          chapters: container.querySelector('#ex-chapters').value,
        },
      });
      exams = [res.exam, ...exams];
      activeExam = res.exam;
      showToast('Exam timetable created!', 'success');
      draw();
    });

    container.querySelectorAll('[data-ex-ch]').forEach((chk) => chk.addEventListener('change', async () => {
      const res = await apiFetch(`/api/exams/${activeExam.id}/chapter-toggle`, {
        method: 'PUT',
        body: { index: Number(chk.dataset.exCh) },
      });
      activeExam.syllabus_chapters = res.syllabus_chapters;
      draw();
    }));

    container.querySelector('#gen-ex-pred-btn')?.addEventListener('click', async () => {
      const btn = container.querySelector('#gen-ex-pred-btn');
      btn.disabled = true;
      btn.textContent = 'Generating Predictions...';
      try {
        const res = await apiFetch(`/api/exams/${activeExam.id}/predictions`, { method: 'POST' });
        activeExam.predicted_questions = res.predicted_questions;
        applyGamificationDelta(res.gamification);
        showToast('AI predicted questions generated!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '✨ Generate 2/5/10-Mark Predictions';
      }
    });
  }

  draw();
}

