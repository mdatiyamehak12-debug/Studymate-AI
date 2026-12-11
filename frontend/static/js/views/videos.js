// AI Study Video Studio — 2/5/10-Min Scripts, Scene Storyboard Player, Subtitles & Video Service Status
import { apiFetch, aiNotConfiguredBanner, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderVideos(container) {
  const [dRes, vRes] = await Promise.all([
    apiFetch('/api/library/documents'),
    apiFetch('/api/videos'),
  ]);
  state.documents = dRes.documents;
  let videos = vRes.videos;
  let activeVideo = videos[0] || null;
  let sceneIdx = 0;
  let playing = false;

  function speakScene(text) {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(text);
    utt.onend = () => {
      if (playing && activeVideo && sceneIdx + 1 < (activeVideo.script?.scenes?.length || 0)) {
        sceneIdx += 1;
        draw();
        speakScene(activeVideo.script.scenes[sceneIdx].narration);
      } else {
        playing = false;
        draw();
      }
    };
    window.speechSynthesis.speak(utt);
  }

  function draw() {
    const scenes = activeVideo?.script?.scenes || [];
    const currentScene = scenes[sceneIdx] || null;

    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div style="display:grid;grid-template-columns:300px 1fr;gap:18px;align-items:start;">
        <div class="card">
          <div class="card-header"><span class="card-title">🎬 AI Study Videos</span></div>
          <div style="background:var(--bg-elevated);padding:12px;border-radius:12px;margin-bottom:14px;">
            <label class="field-label">Source PDF</label>
            <select id="vid-doc" style="margin-bottom:8px;">
              ${state.documents.length ? state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.title)}</option>`).join('') : '<option value="">Upload a PDF first</option>'}
            </select>
            <label class="field-label">Format Duration</label>
            <select id="vid-dur" style="margin-bottom:8px;">
              <option value="2">2-Minute Quick Explainer</option>
              <option value="5" selected>5-Minute Standard Lecture</option>
              <option value="10">10-Minute Deep Dive</option>
            </select>
            <button class="btn btn-sm btn-primary" id="gen-vid-btn" style="width:100%;">✨ Generate Study Video</button>
          </div>
          <div class="muted" style="font-size:11.5px;margin-bottom:8px;">
            External Video Render Service: <strong>${state.integrations?.video_service_configured ? state.integrations.video_provider : 'Not Configured (Interactive Storyboard + Narration Ready)'}</strong>
          </div>
          <div style="display:flex;flex-direction:column;gap:4px;">
            ${videos.map((v) => `
              <button class="nav-item ${activeVideo?.id === v.id ? 'active' : ''}" data-vid-id="${v.id}" style="flex-direction:column;align-items:flex-start;">
                <span style="font-weight:600;font-size:13px;">${escapeHtml(v.title)}</span>
                <span style="font-size:11px;opacity:0.75;">${v.duration_minutes} min · ${v.script?.scenes?.length || 0} scenes</span>
              </button>
            `).join('')}
          </div>
        </div>

        <div class="card">
          ${activeVideo && currentScene ? `
            <div class="card-header" style="flex-wrap:wrap;">
              <div>
                <h2 class="card-title">${escapeHtml(activeVideo.title)}</h2>
                <div class="muted">${escapeHtml(activeVideo.script?.learning_objective || '')}</div>
              </div>
              <div style="display:flex;gap:8px;">
                <button class="btn btn-sm btn-primary" id="vid-play-btn">${playing ? '⏹ Stop Narration' : '▶ Play Storyboard & Narration'}</button>
                <button class="btn btn-sm" id="vid-dl-vtt">⬇ Subtitles (.vtt)</button>
              </div>
            </div>

            ${activeVideo.external_video_url ? `<video src="${activeVideo.external_video_url}" controls style="width:100%;border-radius:12px;margin-bottom:14px;"></video>` : ''}

            <!-- Animated Visual Scene Stage -->
            <div style="padding:28px;border-radius:16px;background:linear-gradient(135deg,#0f172a,#1e1b4b);border:1px solid var(--border-color);min-height:270px;display:flex;flex-direction:column;justify-content:space-between;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <span class="pill">Scene ${sceneIdx + 1} / ${scenes.length}</span>
                <span class="pill pill-success">${escapeHtml(currentScene.diagram_hint || 'visual')}</span>
              </div>
              <div style="margin:18px 0;">
                <h3 style="font-size:22px;color:#fff;margin-bottom:10px;">${escapeHtml(currentScene.heading)}</h3>
                <ul style="padding-left:20px;color:#cbd5e1;font-size:14.5px;display:flex;flex-direction:column;gap:6px;">
                  ${(currentScene.key_bullets || []).map((b) => `<li>${escapeHtml(b)}</li>`).join('')}
                </ul>
                <div class="muted" style="margin-top:12px;font-size:12px;">🎨 Visual Illustration Cue: ${escapeHtml(currentScene.visual_prompt || '')}</div>
              </div>
              <div style="padding:10px 14px;border-radius:10px;background:rgba(0,0,0,0.55);color:#f8fafc;font-size:13.5px;text-align:center;">
                “${escapeHtml(currentScene.narration)}”
              </div>
            </div>

            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:14px;">
              ${scenes.map((sc, idx) => `
                <button class="btn btn-sm ${sceneIdx === idx ? 'btn-primary' : ''}" data-sc-idx="${idx}">Scene ${idx + 1}</button>
              `).join('')}
            </div>
          ` : `<div class="muted" style="padding:48px;text-align:center;">Generate a 2, 5, or 10-minute educational video from any uploaded PDF.</div>`}
        </div>
      </div>
    `;

    container.querySelectorAll('[data-vid-id]').forEach((b) => b.addEventListener('click', () => {
      window.speechSynthesis?.cancel();
      playing = false;
      activeVideo = videos.find((v) => v.id === Number(b.dataset.vidId));
      sceneIdx = 0;
      draw();
    }));

    container.querySelectorAll('[data-sc-idx]').forEach((b) => b.addEventListener('click', () => {
      sceneIdx = Number(b.dataset.scIdx);
      draw();
    }));

    container.querySelector('#vid-play-btn')?.addEventListener('click', () => {
      if (playing) {
        playing = false;
        window.speechSynthesis?.cancel();
        draw();
      } else {
        playing = true;
        draw();
        speakScene(currentScene.narration);
      }
    });

    container.querySelector('#vid-dl-vtt')?.addEventListener('click', () => {
      const blob = new Blob([activeVideo.subtitles_vtt || ''], { type: 'text/vtt' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `${activeVideo.title}.vtt`;
      a.click();
    });

    container.querySelector('#gen-vid-btn')?.addEventListener('click', async () => {
      const docId = container.querySelector('#vid-doc').value;
      if (!docId) return showToast('Select a PDF first.', 'error');
      const btn = container.querySelector('#gen-vid-btn');
      btn.disabled = true;
      btn.textContent = 'Generating Script & Scenes...';
      try {
        const res = await apiFetch('/api/videos/generate', {
          method: 'POST',
          body: { document_id: Number(docId), duration_minutes: Number(container.querySelector('#vid-dur').value) },
        });
        applyGamificationDelta(res.gamification);
        videos = [res.video, ...videos];
        activeVideo = res.video;
        sceneIdx = 0;
        showToast('Study video script & storyboard created!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '✨ Generate Study Video';
      }
    });
  }

  draw();
}

