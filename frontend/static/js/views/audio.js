// Audio Learning Studio — Convert Notes to Speech with Playback Speed Control
import { apiFetch, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderAudio(container) {
  const [fRes, nRes, aRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/studio/notes'),
    apiFetch('/api/audio'),
  ]);
  state.folders = fRes.folders;
  let notes = nRes.notes;
  let audioNotes = aRes.audio_notes;
  let activeAudio = audioNotes[0] || null;
  let speed = 1.0;

  function draw() {
    container.innerHTML = `
      <div class="grid grid-2" style="align-items:start;">
        <div class="card">
          <div class="card-header"><span class="card-title">🎧 Convert Notes to Audio</span></div>
          <form id="audio-create-form">
            <div class="form-group">
              <label class="field-label">Convert Existing Smart Note (Recommended)</label>
              <select id="aud-note-id">
                <option value="">— Or type custom text below —</option>
                ${notes.map((n) => `<option value="${n.id}">${escapeHtml(n.title)} (${escapeHtml(n.folder_name)})</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label class="field-label">Subject Folder (for custom text)</label>
              <select id="aud-folder-id">
                ${state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label class="field-label">Custom Title & Text (Optional)</label>
              <input class="input" id="aud-title" placeholder="e.g. Lac Operon Audio Revision" style="margin-bottom:8px;" />
              <textarea id="aud-text" rows="4" placeholder="Paste summary or key points to listen while revising..."></textarea>
            </div>
            <button class="btn btn-primary" type="submit">🔊 Create Audio Note</button>
          </form>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title">Audio Player (${audioNotes.length})</span></div>
          ${activeAudio ? `
            <div style="padding:16px;border-radius:12px;background:var(--bg-elevated);margin-bottom:14px;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong>${escapeHtml(activeAudio.title)}</strong>
                <span class="pill">${escapeHtml(activeAudio.tts_engine)} TTS</span>
              </div>
              <div style="margin:12px 0;">
                <label class="field-label">Playback Speed: <strong id="speed-lbl">${speed}x</strong></label>
                <input type="range" id="aud-speed" min="0.75" max="2" step="0.25" value="${speed}" />
              </div>
              ${activeAudio.audio_url ? `
                <audio id="server-audio-el" controls src="${activeAudio.audio_url}" style="width:100%;"></audio>
              ` : `
                <div style="display:flex;gap:8px;">
                  <button class="btn btn-primary btn-sm" id="speak-play">▶ Play Speech</button>
                  <button class="btn btn-sm" id="speak-pause">⏸ Pause</button>
                  <button class="btn btn-sm" id="speak-stop">⏹ Stop</button>
                </div>
              `}
              <p class="muted" style="margin-top:12px;max-height:140px;overflow-y:auto;font-size:12.5px;">${escapeHtml(activeAudio.source_text.slice(0, 800))}</p>
            </div>
          ` : '<div class="muted" style="margin-bottom:14px;">Create an audio note on the left to start listening!</div>'}

          <div style="display:flex;flex-direction:column;gap:6px;max-height:240px;overflow-y:auto;">
            ${audioNotes.map((a) => `
              <button class="nav-item ${activeAudio?.id === a.id ? 'active' : ''}" data-aud-id="${a.id}">
                🎧 <span style="flex:1;text-align:left;">${escapeHtml(a.title)}</span>
                <span class="muted" style="font-size:11px;">${escapeHtml(a.folder_name)}</span>
              </button>
            `).join('')}
          </div>
        </div>
      </div>
    `;

    container.querySelector('#audio-create-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const noteId = container.querySelector('#aud-note-id').value;
        const res = await apiFetch('/api/audio', {
          method: 'POST',
          body: {
            note_id: noteId ? Number(noteId) : null,
            folder_id: Number(container.querySelector('#aud-folder-id').value),
            title: container.querySelector('#aud-title').value,
            source_text: container.querySelector('#aud-text').value,
          },
        });
        applyGamificationDelta(res.gamification);
        audioNotes = [res.audio_note, ...audioNotes];
        activeAudio = res.audio_note;
        showToast('Audio note ready!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });

    container.querySelectorAll('[data-aud-id]').forEach((b) => b.addEventListener('click', () => {
      window.speechSynthesis?.cancel();
      activeAudio = audioNotes.find((a) => a.id === Number(b.dataset.audId));
      draw();
    }));

    const speedInp = container.querySelector('#aud-speed');
    speedInp?.addEventListener('input', () => {
      speed = Number(speedInp.value);
      container.querySelector('#speed-lbl').textContent = `${speed}x`;
      const el = container.querySelector('#server-audio-el');
      if (el) el.playbackRate = speed;
    });

    container.querySelector('#speak-play')?.addEventListener('click', () => {
      if (!('speechSynthesis' in window)) return showToast('Browser speech synthesis unavailable.', 'error');
      window.speechSynthesis.cancel();
      const utt = new SpeechSynthesisUtterance(activeAudio.source_text);
      utt.rate = speed;
      window.speechSynthesis.speak(utt);
    });
    container.querySelector('#speak-pause')?.addEventListener('click', () => window.speechSynthesis?.pause());
    container.querySelector('#speak-stop')?.addEventListener('click', () => window.speechSynthesis?.cancel());
  }

  draw();
}

