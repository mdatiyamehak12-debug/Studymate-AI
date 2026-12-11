// Advanced AI Tutor (RAG + 10 Quick Actions + Teach Me This Chapter) & Global Quick Drawer
import { apiFetch, aiNotConfiguredBanner, escapeHtml, renderMarkdown, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

const QUICK_ACTIONS = [
  { id: 'explain_simply', label: 'Explain Simply' },
  { id: 'explain_detail', label: 'Explain in Detail' },
  { id: 'give_examples', label: 'Give Examples' },
  { id: 'analogy', label: 'Explain with Analogy' },
  { id: 'generate_diagram', label: 'Generate Diagram' },
  { id: 'mark_2', label: 'Give 2-Mark Answer' },
  { id: 'mark_5', label: 'Give 5-Mark Answer' },
  { id: 'mark_10', label: 'Give 10-Mark Answer' },
  { id: 'test_knowledge', label: 'Test My Knowledge' },
  { id: 'explain_again', label: 'Explain Again' },
];

export async function renderTutor(container, _navigate, initialPrompt = '') {
  const [fRes, dRes, sRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/library/documents'),
    apiFetch('/api/tutor/sessions'),
  ]);
  state.folders = fRes.folders;
  state.documents = dRes.documents;
  let sessions = sRes.sessions;
  let activeSessionId = state.activeTutorSessionId || (sessions[0]?.id ?? null);
  let messages = [];
  let activeSession = null;

  async function loadMessages() {
    if (!activeSessionId) { messages = []; activeSession = null; return; }
    try {
      const res = await apiFetch(`/api/tutor/sessions/${activeSessionId}/messages`);
      activeSession = res.session;
      messages = res.messages;
    } catch {
      messages = [];
    }
  }

  await loadMessages();

  function draw() {
    const isTeachMode = activeSession?.mode === 'teach_chapter';
    const chapterTopics = activeSession?.chapter_state?.topics || [];
    const currentIdx = activeSession?.chapter_state?.current_index || 0;

    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div style="display:grid;grid-template-columns:280px 1fr;gap:18px;align-items:start;">
        <!-- Sessions Sidebar -->
        <div class="card">
          <div class="card-header">
            <span class="card-title">🎓 Tutor History</span>
            <button class="btn btn-sm btn-primary" id="new-tutor-chat">+ New Chat</button>
          </div>
          <div style="background:var(--bg-elevated);padding:12px;border-radius:12px;margin-bottom:12px;">
            <strong style="font-size:13px;">📖 TEACH ME THIS CHAPTER</strong>
            <p class="muted" style="font-size:11.5px;margin:4px 0 8px;">Interactive step-by-step mastery tutor</p>
            <select id="teach-doc-select" style="margin-bottom:8px;">
              ${state.documents.length ? state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.title)}</option>`).join('') : '<option value="">Upload a PDF first</option>'}
            </select>
            <button class="btn btn-sm btn-accent-cta" id="start-teach-btn" style="width:100%;">Start Guided Chapter</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px;max-height:52vh;overflow-y:auto;">
            ${sessions.map((s) => `
              <button class="nav-item ${activeSessionId === s.id ? 'active' : ''}" data-sid="${s.id}" style="flex-direction:column;align-items:flex-start;gap:2px;">
                <span style="font-weight:600;font-size:12.5px;">${s.mode === 'teach_chapter' ? '📖 ' : '💬 '}${escapeHtml(s.title)}</span>
                <span style="font-size:10.5px;opacity:0.7;">${escapeHtml(s.folder_name || 'General')}</span>
              </button>
            `).join('')}
          </div>
        </div>

        <!-- Chat Workspace -->
        <div class="card">
          <div class="card-header" style="flex-wrap:wrap;">
            <div>
              <h2 class="card-title">${isTeachMode ? '📖 Teach Me This Chapter' : '🎓 Personal University AI Tutor'}</h2>
              <div class="muted" style="font-size:12px;">Uses Retrieval-Augmented Generation (RAG) with page citations & source transparency.</div>
            </div>
            <div style="display:flex;gap:8px;">
              <select id="tutor-folder-scope" style="width:170px;">
                <option value="">All Subject PDFs</option>
                ${state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)}</option>`).join('')}
              </select>
              <select id="tutor-doc-scope" style="width:190px;">
                <option value="">Any PDF in scope</option>
                ${state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.title)}</option>`).join('')}
              </select>
            </div>
          </div>

          ${isTeachMode && chapterTopics.length ? `
            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;padding:10px;background:var(--bg-elevated);border-radius:10px;">
              ${chapterTopics.map((t, i) => `
                <span class="pill ${i === currentIdx ? 'pill-warn' : (activeSession.chapter_state.completed_indices || []).includes(i) ? 'pill-success' : ''}">
                  ${i + 1}. ${escapeHtml(t.title)}
                </span>
              `).join('')}
            </div>
          ` : ''}

          <div class="chat-stream" id="tutor-chat-stream">
            ${messages.length ? messages.map((m) => `
              <div class="chat-msg ${m.role}">
                ${m.role === 'assistant' ? `
                  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
                    <span class="pill ${m.knowledge_source === 'document_supported' ? 'pill-success' : m.knowledge_source === 'hybrid' ? 'pill-warn' : ''}">
                      ${m.knowledge_source === 'document_supported' ? '📄 PDF-Supported' : m.knowledge_source === 'hybrid' ? '📄+🌐 PDF + General Knowledge' : '🌐 General Knowledge'}
                    </span>
                    ${(m.citations || []).map((c) => `<span class="pill">📖 ${escapeHtml(c.document_title)} · p.${c.page_number}</span>`).join('')}
                  </div>
                  ${renderMarkdown(m.content)}
                ` : escapeHtml(m.content)}
              </div>
            `).join('') : `<div class="muted" style="padding:36px;text-align:center;">Ask any question about your uploaded PDFs, or click a quick-action button below!</div>`}
          </div>

          <!-- 10 Quick Action Buttons -->
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin:12px 0;">
            ${QUICK_ACTIONS.map((a) => `<button class="btn btn-sm" data-qa="${a.id}">${a.label}</button>`).join('')}
          </div>

          <form id="tutor-send-form" style="display:flex;gap:10px;">
            <input class="input" id="tutor-input" value="${escapeHtml(initialPrompt)}" placeholder="${isTeachMode ? 'Answer the check question or ask for clarification...' : 'Ask your AI university teacher anything...'}" />
            <button class="btn btn-primary" type="submit" id="tutor-send-btn">Send →</button>
          </form>
        </div>
      </div>
    `;

    const stream = container.querySelector('#tutor-chat-stream');
    if (stream) stream.scrollTop = stream.scrollHeight;

    container.querySelectorAll('[data-sid]').forEach((b) => b.addEventListener('click', async () => {
      activeSessionId = Number(b.dataset.sid);
      state.activeTutorSessionId = activeSessionId;
      await loadMessages();
      draw();
    }));

    container.querySelector('#new-tutor-chat')?.addEventListener('click', async () => {
      const res = await apiFetch('/api/tutor/sessions', { method: 'POST', body: { title: 'New Tutor Conversation' } });
      sessions = [res.session, ...sessions];
      activeSessionId = res.session.id;
      state.activeTutorSessionId = activeSessionId;
      messages = [];
      activeSession = res.session;
      draw();
    });

    container.querySelector('#start-teach-btn')?.addEventListener('click', async () => {
      const docId = container.querySelector('#teach-doc-select').value;
      if (!docId) return showToast('Upload and select a PDF first.', 'error');
      showToast('Preparing guided chapter breakdown...', 'info');
      try {
        const res = await apiFetch('/api/tutor/teach-chapter/start', { method: 'POST', body: { document_id: Number(docId) } });
        applyGamificationDelta(res.gamification);
        activeSessionId = res.session_id;
        state.activeTutorSessionId = activeSessionId;
        const sList = await apiFetch('/api/tutor/sessions');
        sessions = sList.sessions;
        await loadMessages();
        draw();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });

    async function send(actionType = '') {
      const inputEl = container.querySelector('#tutor-input');
      const text = inputEl.value.trim();
      if (!text && !actionType) return;
      const sendBtn = container.querySelector('#tutor-send-btn');
      sendBtn.disabled = true;
      sendBtn.textContent = 'Thinking...';
      try {
        if (isTeachMode && !actionType) {
          const res = await apiFetch(`/api/tutor/teach-chapter/${activeSessionId}/respond`, { method: 'POST', body: { message: text } });
          applyGamificationDelta(res.gamification);
        } else {
          const folder_id = container.querySelector('#tutor-folder-scope').value || null;
          const document_id = container.querySelector('#tutor-doc-scope').value || null;
          const res = await apiFetch('/api/tutor/chat', {
            method: 'POST',
            body: {
              session_id: activeSessionId,
              message: text,
              action_type: actionType,
              folder_id: folder_id ? Number(folder_id) : null,
              document_id: document_id ? Number(document_id) : null,
            },
          });
          applyGamificationDelta(res.gamification);
          activeSessionId = res.session_id;
          state.activeTutorSessionId = activeSessionId;
        }
        initialPrompt = '';
        const sList = await apiFetch('/api/tutor/sessions');
        sessions = sList.sessions;
        await loadMessages();
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        sendBtn.disabled = false;
        sendBtn.textContent = 'Send →';
      }
    }

    container.querySelector('#tutor-send-form')?.addEventListener('submit', (e) => { e.preventDefault(); send(''); });
    container.querySelectorAll('[data-qa]').forEach((b) => b.addEventListener('click', () => send(b.dataset.qa)));
  }

  draw();
}

export function openGlobalTutorDrawer(prefillPrompt = '') {
  const drawer = document.getElementById('tutor-drawer');
  drawer.classList.remove('hidden');
  drawer.innerHTML = `
    <div style="padding:16px;border-bottom:1px solid var(--border-color);display:flex;justify-content:space-between;align-items:center;">
      <strong>🎓 Quick AI Tutor</strong>
      <button class="btn btn-sm" id="close-drawer-btn">✕</button>
    </div>
    <div id="drawer-messages" style="flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;">
      <div class="muted">Ask a quick question from anywhere on StudyMate AI. Answers cite your uploaded PDFs!</div>
    </div>
    <form id="drawer-form" style="padding:14px;border-top:1px solid var(--border-color);display:flex;gap:8px;">
      <input class="input" id="drawer-input" value="${escapeHtml(prefillPrompt)}" placeholder="Ask AI Tutor..." />
      <button class="btn btn-primary btn-sm" type="submit">Ask</button>
    </form>
  `;
  drawer.querySelector('#close-drawer-btn').onclick = () => drawer.classList.add('hidden');
  drawer.querySelector('#drawer-form').onsubmit = async (e) => {
    e.preventDefault();
    const inp = drawer.querySelector('#drawer-input');
    const q = inp.value.trim();
    if (!q) return;
    inp.value = '';
    const stream = drawer.querySelector('#drawer-messages');
    stream.innerHTML += `<div class="chat-msg user">${escapeHtml(q)}</div>`;
    try {
      const res = await apiFetch('/api/tutor/chat', {
        method: 'POST',
        body: { session_id: state.activeTutorSessionId, message: q, folder_id: state.selectedFolderId },
      });
      state.activeTutorSessionId = res.session_id;
      applyGamificationDelta(res.gamification);
      const m = res.assistant_message;
      stream.innerHTML += `<div class="chat-msg assistant">${renderMarkdown(m.content)}</div>`;
      stream.scrollTop = stream.scrollHeight;
    } catch (err) {
      stream.innerHTML += `<div class="chat-msg assistant" style="border-color:var(--danger);">${escapeHtml(err.message)}</div>`;
    }
  };
}

