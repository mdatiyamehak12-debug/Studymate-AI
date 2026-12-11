// AI Studio ("TRANSFORM MY PDF") & My Notes + Interactive Mind Map Explorer
import { apiFetch, aiNotConfiguredBanner, escapeHtml, renderMarkdown, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

function renderMindMapTree(node, depth = 0) {
  if (!node) return '';
  const colors = ['#6366f1', '#06b6d4', '#10b981', '#f59e0b'];
  const c = colors[depth % colors.length];
  return `
    <div style="margin-left:${depth * 20}px;margin-top:8px;border-left:3px solid ${c};padding-left:12px;">
      <div style="padding:8px 12px;border-radius:10px;background:var(--bg-elevated);border:1px solid var(--border-color);display:inline-block;max-width:100%;">
        <strong style="color:${c};">${escapeHtml(node.label || 'Concept')}</strong>
        ${node.summary ? `<div class="muted" style="font-size:12px;margin-top:2px;">${escapeHtml(node.summary)}</div>` : ''}
      </div>
      ${(node.children || []).map((ch) => renderMindMapTree(ch, depth + 1)).join('')}
    </div>
  `;
}

export async function renderStudio(container, navigate, initialTab = 'studio') {
  const [fRes, dRes, nRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/library/documents'),
    apiFetch('/api/studio/notes'),
  ]);
  state.folders = fRes.folders;
  state.documents = dRes.documents;
  let notes = nRes.notes;
  let activeNote = notes[0] || null;
  let selectedDocId = state.selectedDocForStudio || (state.documents[0]?.id ?? '');
  let mindMapZoom = 1;

  function draw() {
    if (initialTab === 'notes') {
      drawNotesView();
    } else {
      drawStudioView();
    }
  }

  function drawStudioView() {
    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div class="card" style="margin-bottom:18px;">
        <div class="card-header" style="flex-wrap:wrap;">
          <div>
            <h2 class="card-title">✨ AI PDF Transformation Studio — TRANSFORM MY PDF</h2>
            <p class="muted">Select any uploaded PDF and transform it into Smart Notes, Summaries, Flashcards, Quizzes, Study Videos, Audio, or Mind Maps — automatically saved in its subject folder.</p>
          </div>
          <button class="btn btn-sm" data-nav="notes">📝 Open My Notes (${notes.length})</button>
        </div>

        <div class="grid grid-2" style="gap:14px;align-items:end;background:var(--bg-elevated);padding:16px;border-radius:12px;">
          <div>
            <label class="field-label">Select Uploaded PDF</label>
            <select id="studio-doc-select">
              ${state.documents.length ? state.documents.map((d) => `
                <option value="${d.id}" ${Number(selectedDocId) === d.id ? 'selected' : ''}>
                  ${escapeHtml(d.title)} (${escapeHtml(d.folder_name)} · ${d.page_count}p)
                </option>
              `).join('') : '<option value="">No PDFs uploaded yet — upload in My Library first</option>'}
            </select>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-primary" id="btn-smart-notes">📝 Smart Notes</button>
            <button class="btn" id="btn-sum-short">⚡ Short Summary</button>
            <button class="btn" id="btn-sum-detailed">📖 Detailed Summary</button>
            <button class="btn" id="btn-sum-chapter">📑 Chapter-Wise</button>
            <button class="btn" id="btn-mindmap">🧠 Mind Map</button>
            <button class="btn" id="btn-gen-cards">🃏 Flashcards</button>
            <button class="btn" id="btn-gen-quiz">✅ Quiz</button>
            <button class="btn" id="btn-gen-video">🎬 5m Video</button>
          </div>
        </div>
      </div>

      <div id="studio-output-area" class="card">
        ${activeNote ? `
          <div class="card-header" style="flex-wrap:wrap;">
            <div>
              <span class="pill">${escapeHtml(activeNote.note_type)}</span>
              <strong style="margin-left:8px;">${escapeHtml(activeNote.title)}</strong>
              <div class="muted" style="font-size:12px;">Saved in ${escapeHtml(activeNote.folder_name || 'Subject Folder')}</div>
            </div>
            <div style="display:flex;gap:8px;">
              <a class="btn btn-sm" href="/api/studio/notes/${activeNote.id}/download">⬇ Download .md</a>
              <button class="btn btn-sm btn-primary" id="studio-to-audio">🎧 Convert to Audio</button>
            </div>
          </div>
          ${activeNote.note_type === 'mindmap' && activeNote.mindmap?.root ? `
            <div style="margin-bottom:12px;display:flex;gap:8px;align-items:center;">
              <button class="btn btn-sm" id="mm-zoom-in">🔍+ Zoom In</button>
              <button class="btn btn-sm" id="mm-zoom-out">🔍- Zoom Out</button>
              <button class="btn btn-sm" id="mm-zoom-reset">Reset</button>
            </div>
            <div style="overflow:auto;padding:14px;border:1px solid var(--border-color);border-radius:12px;background:rgba(0,0,0,0.2);">
              <div id="mm-canvas" style="transform:scale(${mindMapZoom});transform-origin:top left;transition:transform 0.2s;">
                ${renderMindMapTree(activeNote.mindmap.root)}
              </div>
            </div>
          ` : renderMarkdown(activeNote.content_markdown)}
        ` : `<div class="muted">Choose a PDF and click any transformation button above to generate structured learning materials.</div>`}
      </div>
    `;

    container.querySelector('[data-nav="notes"]')?.addEventListener('click', () => navigate('notes'));
    const docSel = container.querySelector('#studio-doc-select');
    docSel?.addEventListener('change', () => { selectedDocId = docSel.value; state.selectedDocForStudio = Number(docSel.value); });

    async function runNoteTransform(endpoint, payload, label) {
      if (!selectedDocId) return showToast('Please upload and select a PDF first.', 'error');
      const area = container.querySelector('#studio-output-area');
      area.innerHTML = `<div class="card-title">⏳ Generating ${label}... Please wait.</div>`;
      try {
        const res = await apiFetch(endpoint, { method: 'POST', body: { document_id: Number(selectedDocId), ...payload } });
        applyGamificationDelta(res.gamification);
        if (res.note) {
          activeNote = res.note;
          notes = [res.note, ...notes];
          showToast(`${label} saved to ${res.note.folder_name}!`, 'success');
          draw();
        }
      } catch (err) {
        showToast(err.message, 'error');
        draw();
      }
    }

    container.querySelector('#btn-smart-notes')?.addEventListener('click', () => runNoteTransform('/api/studio/transform/notes', { mode: 'smart_notes' }, 'Smart Notes'));
    container.querySelector('#btn-sum-short')?.addEventListener('click', () => runNoteTransform('/api/studio/transform/notes', { mode: 'summary_short' }, 'Short Summary'));
    container.querySelector('#btn-sum-detailed')?.addEventListener('click', () => runNoteTransform('/api/studio/transform/notes', { mode: 'summary_detailed' }, 'Detailed Summary'));
    container.querySelector('#btn-sum-chapter')?.addEventListener('click', () => runNoteTransform('/api/studio/transform/notes', { mode: 'summary_chapter' }, 'Chapter-wise Summary'));
    container.querySelector('#btn-mindmap')?.addEventListener('click', () => runNoteTransform('/api/studio/transform/mindmap', {}, 'Interactive Mind Map'));

    container.querySelector('#btn-gen-cards')?.addEventListener('click', async () => {
      if (!selectedDocId) return showToast('Select a PDF first.', 'error');
      try {
        showToast('Generating flashcards...', 'info');
        const res = await apiFetch('/api/flashcards/generate', { method: 'POST', body: { document_id: Number(selectedDocId), count: 10 } });
        applyGamificationDelta(res.gamification);
        showToast('Flashcard deck created!', 'success');
        navigate('flashcards');
      } catch (err) { showToast(err.message, 'error'); }
    });

    container.querySelector('#btn-gen-quiz')?.addEventListener('click', async () => {
      if (!selectedDocId) return showToast('Select a PDF first.', 'error');
      try {
        showToast('Generating quiz MCQs...', 'info');
        const res = await apiFetch('/api/quizzes/generate', { method: 'POST', body: { document_id: Number(selectedDocId), count: 8 } });
        applyGamificationDelta(res.gamification);
        showToast('Quiz generated!', 'success');
        navigate('quizzes');
      } catch (err) { showToast(err.message, 'error'); }
    });

    container.querySelector('#btn-gen-video')?.addEventListener('click', async () => {
      if (!selectedDocId) return showToast('Select a PDF first.', 'error');
      try {
        showToast('Generating 5-minute Study Video script & storyboard...', 'info');
        const res = await apiFetch('/api/videos/generate', { method: 'POST', body: { document_id: Number(selectedDocId), duration_minutes: 5 } });
        applyGamificationDelta(res.gamification);
        showToast('Study Video ready!', 'success');
        navigate('videos');
      } catch (err) { showToast(err.message, 'error'); }
    });

    container.querySelector('#studio-to-audio')?.addEventListener('click', async () => {
      if (!activeNote) return;
      try {
        await apiFetch('/api/audio', { method: 'POST', body: { note_id: activeNote.id } });
        showToast('Audio note created!', 'success');
        navigate('audio');
      } catch (err) { showToast(err.message, 'error'); }
    });

    container.querySelector('#mm-zoom-in')?.addEventListener('click', () => { mindMapZoom = Math.min(1.6, mindMapZoom + 0.15); draw(); });
    container.querySelector('#mm-zoom-out')?.addEventListener('click', () => { mindMapZoom = Math.max(0.6, mindMapZoom - 0.15); draw(); });
    container.querySelector('#mm-zoom-reset')?.addEventListener('click', () => { mindMapZoom = 1; draw(); });
  }

  function drawNotesView() {
    container.innerHTML = `
      <div style="display:grid;grid-template-columns:300px 1fr;gap:18px;align-items:start;">
        <div class="card">
          <div class="card-header">
            <span class="card-title">📝 My Notes (${notes.length})</span>
            <button class="btn btn-sm btn-primary" id="new-custom-note">+ New</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;max-height:70vh;overflow-y:auto;">
            ${notes.length ? notes.map((n) => `
              <button class="nav-item ${activeNote?.id === n.id ? 'active' : ''}" data-note-id="${n.id}" style="flex-direction:column;align-items:flex-start;gap:2px;">
                <span style="font-weight:600;font-size:13px;">${escapeHtml(n.title)}</span>
                <span style="font-size:11px;opacity:0.75;">${escapeHtml(n.folder_name)} · ${escapeHtml(n.note_type)}</span>
              </button>
            `).join('') : '<div class="muted">No notes yet. Create one or transform a PDF in AI Studio!</div>'}
          </div>
        </div>

        <div class="card">
          ${activeNote ? `
            <div class="card-header" style="flex-wrap:wrap;">
              <input class="input" id="note-edit-title" value="${escapeHtml(activeNote.title)}" style="max-width:420px;font-weight:700;" />
              <div style="display:flex;gap:8px;">
                <button class="btn btn-sm btn-primary" id="save-note-btn">💾 Save Changes</button>
                <a class="btn btn-sm" href="/api/studio/notes/${activeNote.id}/download">⬇ Download</a>
                <button class="btn btn-sm" id="note-to-audio-btn">🎧 Audio</button>
                <button class="btn btn-sm btn-danger" id="del-note-btn">🗑 Delete</button>
              </div>
            </div>
            <div class="grid grid-2" style="gap:16px;">
              <div>
                <label class="field-label">Markdown Editor</label>
                <textarea id="note-edit-md" rows="20" style="font-family:'JetBrains Mono',monospace;font-size:12.5px;">${escapeHtml(activeNote.content_markdown)}</textarea>
              </div>
              <div>
                <label class="field-label">Formatted Preview</label>
                <div style="padding:14px;border:1px solid var(--border-color);border-radius:12px;max-height:460px;overflow-y:auto;">
                  ${activeNote.note_type === 'mindmap' && activeNote.mindmap?.root ? renderMindMapTree(activeNote.mindmap.root) : renderMarkdown(activeNote.content_markdown)}
                </div>
              </div>
            </div>
          ` : `<div class="muted" style="padding:32px;text-align:center;">Select a note or click "+ New" to start writing.</div>`}
        </div>
      </div>
    `;

    container.querySelectorAll('[data-note-id]').forEach((b) => b.addEventListener('click', () => {
      activeNote = notes.find((n) => n.id === Number(b.dataset.noteId));
      drawNotesView();
    }));

    container.querySelector('#new-custom-note')?.addEventListener('click', async () => {
      const folderId = state.folders[0]?.id;
      if (!folderId) return showToast('Create a folder in My Library first.', 'error');
      const title = prompt('Note title:');
      if (!title) return;
      const res = await apiFetch('/api/studio/notes', {
        method: 'POST',
        body: { folder_id: folderId, title, content_markdown: `# ${title}\n\nStart writing your notes here...`, note_type: 'custom' },
      });
      notes = [res.note, ...notes];
      activeNote = res.note;
      drawNotesView();
    });

    container.querySelector('#save-note-btn')?.addEventListener('click', async () => {
      const title = container.querySelector('#note-edit-title').value;
      const content_markdown = container.querySelector('#note-edit-md').value;
      const res = await apiFetch(`/api/studio/notes/${activeNote.id}`, { method: 'PUT', body: { title, content_markdown } });
      activeNote = res.note;
      notes = notes.map((n) => (n.id === activeNote.id ? activeNote : n));
      showToast('Note saved!', 'success');
      drawNotesView();
    });

    container.querySelector('#del-note-btn')?.addEventListener('click', async () => {
      if (!confirm('Delete this note?')) return;
      await apiFetch(`/api/studio/notes/${activeNote.id}`, { method: 'DELETE' });
      notes = notes.filter((n) => n.id !== activeNote.id);
      activeNote = notes[0] || null;
      drawNotesView();
    });

    container.querySelector('#note-to-audio-btn')?.addEventListener('click', async () => {
      await apiFetch('/api/audio', { method: 'POST', body: { note_id: activeNote.id } });
      showToast('Audio note generated!', 'success');
      navigate('audio');
    });
  }

  draw();
}

