// Quiz Studio — MCQ Generator, Interactive Runner, Scoring, Explanations & History
import { apiFetch, aiNotConfiguredBanner, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';
import { openGlobalTutorDrawer } from './tutor.js';

export async function renderQuizzes(container) {
  const [dRes, qRes] = await Promise.all([
    apiFetch('/api/library/documents'),
    apiFetch('/api/quizzes'),
  ]);
  state.documents = dRes.documents;
  let quizzes = qRes.quizzes;
  let attempts = qRes.attempts;
  let activeQuiz = quizzes[0] || null;
  let selectedAnswers = {};
  let lastResult = null;

  function draw() {
    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div style="display:grid;grid-template-columns:300px 1fr;gap:18px;align-items:start;">
        <div class="card">
          <div class="card-header"><span class="card-title">✅ Quiz Studio</span></div>
          <div style="background:var(--bg-elevated);padding:12px;border-radius:12px;margin-bottom:14px;">
            <strong style="font-size:13px;">Generate Quiz from PDF</strong>
            <select id="qz-doc" style="margin:8px 0;">
              ${state.documents.length ? state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.title)}</option>`).join('') : '<option value="">Upload a PDF first</option>'}
            </select>
            <select id="qz-diff" style="margin-bottom:8px;">
              <option value="easy">Easy</option>
              <option value="medium" selected>Medium</option>
              <option value="hard">Hard (Exam Level)</option>
            </select>
            <button class="btn btn-sm btn-primary" id="gen-qz-btn" style="width:100%;">✨ Generate 8 MCQs</button>
          </div>

          <div style="font-weight:700;font-size:12px;margin-bottom:6px;" class="muted">SAVED QUIZZES</div>
          <div style="display:flex;flex-direction:column;gap:4px;max-height:30vh;overflow-y:auto;margin-bottom:14px;">
            ${quizzes.length ? quizzes.map((q) => `
              <button class="nav-item ${activeQuiz?.id === q.id ? 'active' : ''}" data-qid="${q.id}" style="flex-direction:column;align-items:flex-start;">
                <span style="font-weight:600;font-size:13px;">${escapeHtml(q.title)}</span>
                <span style="font-size:11px;opacity:0.75;">${escapeHtml(q.folder_name)} · ${q.questions.length} Qs · ${escapeHtml(q.difficulty)}</span>
              </button>
            `).join('') : '<div class="muted">No quizzes generated yet.</div>'}
          </div>

          <div style="font-weight:700;font-size:12px;margin-bottom:6px;" class="muted">QUIZ HISTORY</div>
          <div style="display:flex;flex-direction:column;gap:6px;max-height:24vh;overflow-y:auto;">
            ${attempts.length ? attempts.map((a) => `
              <div style="padding:8px;border:1px solid var(--border-color);border-radius:8px;font-size:12px;">
                <strong>${escapeHtml(a.quiz_title)}</strong>
                <div class="muted">${a.score}/${a.total_questions} (${a.percentage}%)</div>
              </div>
            `).join('') : '<div class="muted">No attempts yet.</div>'}
          </div>
        </div>

        <div class="card">
          ${activeQuiz ? `
            <div class="card-header">
              <div>
                <h2 class="card-title">${escapeHtml(activeQuiz.title)}</h2>
                <span class="pill">${escapeHtml(activeQuiz.difficulty)}</span>
                <span class="pill">${activeQuiz.questions.length} Questions</span>
              </div>
              <button class="btn btn-sm" id="reset-quiz-btn">↺ Retake</button>
            </div>

            ${lastResult ? `
              <div style="padding:16px;border-radius:12px;background:var(--bg-elevated);margin-bottom:18px;border:1px solid var(--border-color);">
                <h3 style="font-size:20px;">Score: ${lastResult.score} / ${lastResult.total_questions} (${lastResult.percentage}%)</h3>
                ${lastResult.weak_topics.length ? `<div style="margin-top:8px;"><strong>Weak Topics Detected:</strong> ${lastResult.weak_topics.map((t) => `<span class="pill pill-warn">${escapeHtml(t)}</span>`).join(' ')}</div>` : '<div class="pill pill-success" style="margin-top:8px;">Perfect Mastery!</div>'}
              </div>
            ` : ''}

            <div style="display:flex;flex-direction:column;gap:16px;">
              ${activeQuiz.questions.map((q, idx) => {
                const resItem = lastResult?.breakdown?.[idx];
                return `
                  <div style="padding:14px;border:1px solid var(--border-color);border-radius:12px;">
                    <div style="font-weight:700;margin-bottom:10px;">Q${idx + 1}. ${escapeHtml(q.question)}</div>
                    <div style="display:flex;flex-direction:column;gap:6px;">
                      ${(q.options || []).map((opt, oIdx) => {
                        const checked = Number(selectedAnswers[idx]) === oIdx;
                        let border = 'var(--border-color)';
                        if (resItem) {
                          if (oIdx === Number(resItem.correct_index)) border = 'var(--success)';
                          else if (checked && !resItem.is_correct) border = 'var(--danger)';
                        }
                        return `
                          <label style="display:flex;align-items:center;gap:10px;padding:8px 12px;border-radius:8px;border:1.5px solid ${border};cursor:pointer;background:rgba(255,255,255,0.03);">
                            <input type="radio" name="q_${idx}" value="${oIdx}" ${checked ? 'checked' : ''} ${lastResult ? 'disabled' : ''} />
                            <span>${escapeHtml(opt)}</span>
                          </label>
                        `;
                      }).join('')}
                    </div>
                    ${resItem ? `
                      <div style="margin-top:10px;padding:10px;border-radius:8px;background:rgba(99,102,241,0.1);font-size:13px;">
                        <strong>${resItem.is_correct ? '✅ Correct!' : '❌ Incorrect.'}</strong> ${escapeHtml(resItem.explanation)}
                        ${!resItem.is_correct ? `<div style="margin-top:8px;"><button class="btn btn-sm btn-primary" data-explain-wrong="${idx}">🎓 Ask AI Tutor why my answer was wrong</button></div>` : ''}
                      </div>
                    ` : ''}
                  </div>
                `;
              }).join('')}
            </div>

            ${!lastResult ? `<button class="btn btn-primary" id="submit-quiz-btn" style="margin-top:18px;width:100%;">Submit & Grade Quiz</button>` : ''}
          ` : `<div class="muted" style="padding:48px;text-align:center;">Generate a quiz from any uploaded PDF on the left to start practicing.</div>`}
        </div>
      </div>
    `;

    container.querySelectorAll('[data-qid]').forEach((b) => b.addEventListener('click', () => {
      activeQuiz = quizzes.find((q) => q.id === Number(b.dataset.qid));
      selectedAnswers = {};
      lastResult = null;
      draw();
    }));

    container.querySelector('#reset-quiz-btn')?.addEventListener('click', () => { selectedAnswers = {}; lastResult = null; draw(); });

    container.querySelectorAll('input[type="radio"]').forEach((inp) => inp.addEventListener('change', (e) => {
      const idx = e.target.name.split('_')[1];
      selectedAnswers[idx] = Number(e.target.value);
    }));

    container.querySelector('#gen-qz-btn')?.addEventListener('click', async () => {
      const docId = container.querySelector('#qz-doc').value;
      if (!docId) return showToast('Select a PDF first.', 'error');
      const btn = container.querySelector('#gen-qz-btn');
      btn.disabled = true;
      btn.textContent = 'Generating Quiz...';
      try {
        const res = await apiFetch('/api/quizzes/generate', {
          method: 'POST',
          body: { document_id: Number(docId), difficulty: container.querySelector('#qz-diff').value, count: 8 },
        });
        applyGamificationDelta(res.gamification);
        const qList = await apiFetch('/api/quizzes');
        quizzes = qList.quizzes;
        attempts = qList.attempts;
        activeQuiz = res.quiz;
        selectedAnswers = {};
        lastResult = null;
        showToast('Quiz generated!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '✨ Generate 8 MCQs';
      }
    });

    container.querySelector('#submit-quiz-btn')?.addEventListener('click', async () => {
      const res = await apiFetch(`/api/quizzes/${activeQuiz.id}/submit`, { method: 'POST', body: { answers: selectedAnswers } });
      lastResult = res;
      applyGamificationDelta(res.gamification);
      const qList = await apiFetch('/api/quizzes');
      attempts = qList.attempts;
      showToast(`Quiz graded: ${res.score}/${res.total_questions} (${res.percentage}%)`, 'success');
      draw();
    });

    container.querySelectorAll('[data-explain-wrong]').forEach((b) => b.addEventListener('click', () => {
      const item = lastResult.breakdown[Number(b.dataset.explainWrong)];
      const q = activeQuiz.questions[item.index];
      const chosenTxt = q.options[item.chosen_index] ?? 'No answer';
      const rightTxt = q.options[item.correct_index];
      openGlobalTutorDrawer(`I got this quiz question wrong:\nQuestion: ${q.question}\nMy Answer: ${chosenTxt}\nCorrect Answer: ${rightTxt}\nPlease explain clearly why the correct answer is right and where my reasoning went wrong.`);
    }));
  }

  draw();
}

