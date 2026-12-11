// Settings — Profile, Server-Side AI Integrations & Backup Export
import { apiFetch, escapeHtml, showToast } from '../api.js';
import { state, updateTopbarStats } from '../state.js';

export async function renderSettings(container) {
  const intRes = await apiFetch('/api/auth/integrations');
  state.integrations = intRes.integrations;
  updateTopbarStats();

  const integ = state.integrations;

  container.innerHTML = `
    <div class="grid grid-2" style="align-items:start;">
      <div class="card">
        <div class="card-header"><span class="card-title">👤 Student Profile</span></div>
        <form id="profile-form">
          <div class="form-group">
            <label class="field-label">Full Name</label>
            <input class="input" id="set-name" value="${escapeHtml(state.user.full_name)}" required />
          </div>
          <div class="grid grid-2" style="gap:10px;">
            <div class="form-group">
              <label class="field-label">University</label>
              <input class="input" id="set-univ" value="${escapeHtml(state.user.university || '')}" />
            </div>
            <div class="form-group">
              <label class="field-label">Major</label>
              <input class="input" id="set-major" value="${escapeHtml(state.user.major || '')}" />
            </div>
          </div>
          <div class="grid grid-2" style="gap:10px;">
            <div class="form-group">
              <label class="field-label">Year of Study</label>
              <input class="input" id="set-year" value="${escapeHtml(state.user.year_of_study || '')}" placeholder="e.g. 3rd Year B.Sc" />
            </div>
            <div class="form-group">
              <label class="field-label">Daily Study Goal (minutes)</label>
              <input class="input" type="number" id="set-goal" value="${state.user.daily_goal_minutes || 60}" min="10" max="720" />
            </div>
          </div>
          <button class="btn btn-primary" type="submit">Save Profile</button>
        </form>

        <div style="margin-top:20px;padding-top:16px;border-top:1px solid var(--border-color);">
          <h4 style="margin-bottom:6px;">Backup & Data Recovery</h4>
          <p class="muted" style="margin-bottom:10px;">Export all your folders, notes, flashcards, quizzes, exam plans, and study logs as JSON.</p>
          <a class="btn btn-sm" href="/api/auth/backup">⬇ Download Account Backup (.json)</a>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <span class="card-title">🔌 AI Integrations (Encrypted Server-Side)</span>
          <span class="pill ${integ.llm_configured ? 'pill-success' : 'pill-warn'}">${integ.llm_configured ? 'Connected' : 'Not Configured'}</span>
        </div>
        <p class="muted" style="margin-bottom:12px;">
          Keys entered here are encrypted on the server and never sent back to browser scripts. You may also configure keys via <code>.env</code>.
        </p>
        <form id="integ-form">
          <div class="grid grid-2" style="gap:10px;">
            <div class="form-group">
              <label class="field-label">Primary AI Provider</label>
              <select id="int-provider">
                <option value="gemini" ${integ.provider === 'gemini' ? 'selected' : ''}>Google Gemini</option>
                <option value="openai" ${integ.provider === 'openai' ? 'selected' : ''}>OpenAI / Compatible</option>
              </select>
            </div>
            <div class="form-group">
              <label class="field-label">TTS Engine</label>
              <select id="int-tts">
                <option value="browser" ${integ.tts_provider === 'browser' ? 'selected' : ''}>Browser Speech Synthesis (Free)</option>
                <option value="openai" ${integ.tts_provider === 'openai' ? 'selected' : ''}>OpenAI Neural TTS (tts-1)</option>
              </select>
            </div>
          </div>
          <div class="form-group">
            <label class="field-label">Gemini API Key ${integ.has_gemini_key ? '(✓ Configured)' : ''}</label>
            <input class="input" type="password" id="int-gemini-key" placeholder="Leave blank to keep existing" />
          </div>
          <div class="form-group">
            <label class="field-label">OpenAI / Compatible API Key ${integ.has_openai_key ? '(✓ Configured)' : ''}</label>
            <input class="input" type="password" id="int-openai-key" placeholder="Leave blank to keep existing" />
          </div>
          <div class="grid grid-2" style="gap:10px;">
            <div class="form-group">
              <label class="field-label">Text Model</label>
              <input class="input" id="int-text-model" value="${escapeHtml(integ.text_model || '')}" />
            </div>
            <div class="form-group">
              <label class="field-label">Vision Model</label>
              <input class="input" id="int-vision-model" value="${escapeHtml(integ.vision_model || '')}" />
            </div>
          </div>
          <div class="form-group">
            <label class="field-label">External Video Render Service (Optional)</label>
            <select id="int-video-prov" style="margin-bottom:8px;">
              <option value="none" ${integ.video_provider === 'none' ? 'selected' : ''}>None (Use Interactive Storyboard)</option>
              <option value="custom" ${integ.video_provider === 'custom' ? 'selected' : ''}>Custom Video Webhook / API</option>
            </select>
            <input class="input" id="int-video-url" placeholder="Video Render Endpoint URL (optional)" style="margin-bottom:6px;" />
            <input class="input" type="password" id="int-video-key" placeholder="Video API Key (optional)" />
          </div>
          <button class="btn btn-primary" type="submit">Save Integration Settings</button>
        </form>
      </div>
    </div>
  `;

  container.querySelector('#profile-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const res = await apiFetch('/api/auth/profile', {
      method: 'PUT',
      body: {
        full_name: container.querySelector('#set-name').value,
        university: container.querySelector('#set-univ').value,
        major: container.querySelector('#set-major').value,
        year_of_study: container.querySelector('#set-year').value,
        daily_goal_minutes: Number(container.querySelector('#set-goal').value),
      },
    });
    state.user = res.user;
    showToast('Profile saved!', 'success');
  });

  container.querySelector('#integ-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      ai_provider: container.querySelector('#int-provider').value,
      tts_provider: container.querySelector('#int-tts').value,
      text_model: container.querySelector('#int-text-model').value,
      vision_model: container.querySelector('#int-vision-model').value,
      video_provider: container.querySelector('#int-video-prov').value,
    };
    const gk = container.querySelector('#int-gemini-key').value.trim();
    const ok = container.querySelector('#int-openai-key').value.trim();
    const vu = container.querySelector('#int-video-url').value.trim();
    const vk = container.querySelector('#int-video-key').value.trim();
    if (gk) payload.gemini_api_key = gk;
    if (ok) payload.openai_api_key = ok;
    if (vu) payload.video_api_url = vu;
    if (vk) payload.video_api_key = vk;

    const res = await apiFetch('/api/auth/integrations', { method: 'PUT', body: payload });
    state.integrations = res.integrations;
    updateTopbarStats();
    showToast('AI integration settings saved!', 'success');
    renderSettings(container);
  });
}

