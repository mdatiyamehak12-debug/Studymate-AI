// StudyVerse Personalization Studio (10 Themes, Custom Wallpaper, Fonts, Blur, Brightness) + Virtual Study Room (Pomodoro + Web Audio Ambient Sounds)
import { apiFetch, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, applyPreferences, state, STUDYVERSE_THEMES } from '../state.js';

const STUDY_ROOMS = [
  { id: 'hogwarts-library', name: 'Magical Library', desc: 'Candlelit mahogany shelves & quiet parchment', bg: 'linear-gradient(135deg,#1f130c,#451a03)' },
  { id: 'cozy-cafe', name: 'Cozy Rainy Café', desc: 'Warm espresso glow & gentle rain ambiance', bg: 'linear-gradient(135deg,#1c1917,#44403c)' },
  { id: 'futuristic-lab', name: 'Futuristic Study Lab', desc: 'Holographic focus grid & deep synth hum', bg: 'linear-gradient(135deg,#042f2e,#0f172a)' },
  { id: 'university-library', name: 'University Reading Hall', desc: 'Classic oak desks & scholarly calm', bg: 'linear-gradient(135deg,#1e293b,#312e81)' },
  { id: 'aesthetic-bedroom', name: 'Aesthetic Study Desk', desc: 'Soft twilight lamp & lo-fi serenity', bg: 'linear-gradient(135deg,#3b0764,#831843)' },
];

// Synthesized Web Audio ambient noise (zero copyrighted audio dependencies)
let audioCtx = null;
let noiseNode = null;
let activeSound = 'none';

function toggleAmbientSound(type) {
  if (noiseNode) {
    try { noiseNode.stop(); } catch {}
    noiseNode.disconnect();
    noiseNode = null;
  }
  if (type === 'none' || type === activeSound) {
    activeSound = 'none';
    return 'none';
  }
  const AudioCtor = window.AudioContext || window.webkitAudioContext;
  if (!AudioCtor) return 'none';
  if (!audioCtx) audioCtx = new AudioCtor();

  const bufferSize = audioCtx.sampleRate * 2;
  const buffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
  const data = buffer.getChannelData(0);
  let lastOut = 0.0;
  for (let i = 0; i < bufferSize; i++) {
    const white = Math.random() * 2 - 1;
    // Brown/pink filtered noise for soothing rain / library / fireplace texture
    lastOut = (lastOut + (0.03 * white)) / 1.03;
    data[i] = lastOut * (type === 'rain' ? 2.4 : type === 'fireplace' ? 3.2 : 1.6);
  }
  const source = audioCtx.createBufferSource();
  source.buffer = buffer;
  source.loop = true;

  const filter = audioCtx.createBiquadFilter();
  filter.type = 'lowpass';
  filter.frequency.value = type === 'rain' ? 1200 : type === 'fireplace' ? 500 : 800;

  const gain = audioCtx.createGain();
  gain.gain.value = 0.18;

  source.connect(filter);
  filter.connect(gain);
  gain.connect(audioCtx.destination);
  source.start();
  noiseNode = source;
  activeSound = type;
  return type;
}

export async function renderStudyVerse(container, navigate) {
  let draft = { ...(state.preferences || {}) };
  let tab = 'themes'; // 'themes' | 'room'
  let pomoSeconds = 25 * 60;
  let pomoRunning = false;
  let pomoInterval = null;
  let studyGoalText = 'Finish 1 chapter & 10 flashcards';
  let focusMode = false;

  function draw() {
    const activeRoom = STUDY_ROOMS.find((r) => r.id === (draft.study_room_theme || 'hogwarts-library')) || STUDY_ROOMS[0];
    const mins = String(Math.floor(pomoSeconds / 60)).padStart(2, '0');
    const secs = String(pomoSeconds % 60).padStart(2, '0');

    container.innerHTML = `
      <div class="card" style="margin-bottom:18px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <div>
          <h2 class="card-title">🎨 StudyVerse — Personalization & Virtual Study Room</h2>
          <p class="muted">Customize your entire study atmosphere with live preview, or enter the Pomodoro Focus Room.</p>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn ${tab === 'themes' ? 'btn-primary' : ''}" id="sv-tab-themes">🎨 Theme Studio</button>
          <button class="btn ${tab === 'room' ? 'btn-primary' : ''}" id="sv-tab-room">🕯️ Virtual Study Room</button>
        </div>
      </div>

      ${tab === 'themes' ? `
        <div class="card" style="margin-bottom:18px;">
          <div class="card-header">
            <span class="card-title">10 Curated Theme Worlds (Live Preview)</span>
            <div style="display:flex;gap:8px;">
              <button class="btn btn-sm" id="sv-reset-btn">Reset Preview</button>
              <button class="btn btn-sm btn-primary" id="sv-save-btn">💾 Apply & Save to Account</button>
            </div>
          </div>
          <div class="grid grid-4" style="gap:12px;">
            ${STUDYVERSE_THEMES.map((t) => `
              <button class="card" data-theme-pick="${t.id}" data-theme-mode="${t.mode}" style="text-align:left;cursor:pointer;padding:12px;border:2px solid ${draft.theme_id === t.id ? 'var(--accent)' : 'var(--border-color)'};">
                <div style="height:54px;border-radius:10px;background:${t.preview};margin-bottom:8px;"></div>
                <div style="font-weight:700;font-size:13.5px;">${escapeHtml(t.name)}</div>
                <span class="pill" style="margin-top:4px;">${escapeHtml(t.badge)} · ${t.mode}</span>
              </button>
            `).join('')}
          </div>
        </div>

        <div class="grid grid-2">
          <div class="card">
            <div class="card-header"><span class="card-title">Typography, Colors & Surface Styles</span></div>
            <div class="grid grid-2" style="gap:12px;">
              <div class="form-group">
                <label class="field-label">Color Mode</label>
                <select id="sv-color-mode">
                  <option value="dark" ${draft.color_mode === 'dark' ? 'selected' : ''}>Dark Mode</option>
                  <option value="light" ${draft.color_mode === 'light' ? 'selected' : ''}>Light Mode</option>
                </select>
              </div>
              <div class="form-group">
                <label class="field-label">Font Family</label>
                <select id="sv-font">
                  ${['Inter', 'Poppins', 'Playfair Display', 'Merriweather', 'JetBrains Mono'].map((f) => `<option value="${f}" ${draft.font_family === f ? 'selected' : ''}>${f}</option>`).join('')}
                </select>
              </div>
              <div class="form-group">
                <label class="field-label">Button Style</label>
                <select id="sv-btn-style">
                  <option value="rounded" ${draft.button_style === 'rounded' ? 'selected' : ''}>Rounded</option>
                  <option value="pill" ${draft.button_style === 'pill' ? 'selected' : ''}>Pill</option>
                  <option value="sharp" ${draft.button_style === 'sharp' ? 'selected' : ''}>Sharp</option>
                </select>
              </div>
              <div class="form-group">
                <label class="field-label">Card Surface</label>
                <select id="sv-card-style">
                  <option value="glass" ${draft.card_style === 'glass' ? 'selected' : ''}>Frosted Glass</option>
                  <option value="solid" ${draft.card_style === 'solid' ? 'selected' : ''}>Solid</option>
                  <option value="outlined" ${draft.card_style === 'outlined' ? 'selected' : ''}>Minimal Outlined</option>
                </select>
              </div>
              <div class="form-group">
                <label class="field-label">Sidebar Appearance</label>
                <select id="sv-sidebar-style">
                  <option value="solid" ${draft.sidebar_style === 'solid' ? 'selected' : ''}>Default Glass</option>
                  <option value="translucent" ${draft.sidebar_style === 'translucent' ? 'selected' : ''}>Translucent</option>
                  <option value="gradient" ${draft.sidebar_style === 'gradient' ? 'selected' : ''}>Accent Gradient</option>
                </select>
              </div>
              <div class="form-group">
                <label class="field-label">Custom Accent Color</label>
                <input type="color" id="sv-accent" value="${draft.accent_color || '#6366f1'}" style="height:40px;padding:3px;" />
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-header"><span class="card-title">Personal Wallpaper, Brightness & Blur</span></div>
            <form id="wp-upload-form" style="margin-bottom:14px;">
              <label class="field-label">Upload Personal Background Wallpaper</label>
              <div style="display:flex;gap:8px;">
                <input class="input" type="file" id="wp-file" accept="image/*" required />
                <button class="btn btn-primary btn-sm" type="submit">Upload</button>
              </div>
            </form>
            <div class="form-group">
              <label class="field-label">Or Wallpaper Image URL</label>
              <div style="display:flex;gap:8px;">
                <input class="input" id="sv-wp-url" value="${escapeHtml(draft.wallpaper_url || '')}" placeholder="https://... or leave empty for theme gradient" />
                <button class="btn btn-sm" id="sv-clear-wp">Clear</button>
              </div>
            </div>
            <div class="form-group">
              <label class="field-label">Background Brightness (${draft.bg_brightness ?? 1})</label>
              <input type="range" id="sv-brightness" min="0.4" max="1.4" step="0.05" value="${draft.bg_brightness ?? 1}" />
            </div>
            <div class="form-group">
              <label class="field-label">Background Blur (${draft.bg_blur ?? 0}px)</label>
              <input type="range" id="sv-blur" min="0" max="20" step="1" value="${draft.bg_blur ?? 0}" />
            </div>
          </div>
        </div>
      ` : `
        <div class="card" style="background:${activeRoom.bg};padding:28px;border:1px solid rgba(255,255,255,0.18);">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:20px;">
            <div>
              <span class="pill">Virtual Study Room</span>
              <h2 style="font-size:26px;margin-top:6px;">${escapeHtml(activeRoom.name)}</h2>
              <p class="muted">${escapeHtml(activeRoom.desc)}</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              ${STUDY_ROOMS.map((r) => `<button class="btn btn-sm ${r.id === activeRoom.id ? 'btn-primary' : ''}" data-room-pick="${r.id}">${escapeHtml(r.name)}</button>`).join('')}
            </div>
          </div>

          <div class="grid grid-2" style="gap:18px;">
            <div class="card" style="text-align:center;">
              <div class="stat-label">POMODORO FOCUS TIMER</div>
              <div id="pomo-clock" style="font-size:56px;font-weight:800;font-family:'JetBrains Mono',monospace;margin:14px 0;">${mins}:${secs}</div>
              <div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin-bottom:14px;">
                <button class="btn btn-primary" id="pomo-toggle">${pomoRunning ? '⏸ Pause' : '▶ Start Focus'}</button>
                <button class="btn" id="pomo-reset">↺ Reset 25m</button>
                <button class="btn" id="pomo-complete">✓ Log 25m Study (+XP)</button>
              </div>
              <div class="form-group" style="text-align:left;">
                <label class="field-label">Session Study Goal</label>
                <input class="input" id="room-goal" value="${escapeHtml(studyGoalText)}" />
              </div>
            </div>

            <div class="card">
              <div class="card-header"><span class="card-title">🔊 Ambient Soundscape & Quick Access</span></div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;">
                ${[
                  { id: 'rain', label: '🌧️ Rainy Café' },
                  { id: 'fireplace', label: '🔥 Cozy Fireplace' },
                  { id: 'library', label: '📚 Library Hum' },
                  { id: 'none', label: '🔇 Mute' },
                ].map((s) => `<button class="btn btn-sm ${activeSound === s.id ? 'btn-primary' : ''}" data-sound="${s.id}">${s.label}</button>`).join('')}
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button class="btn btn-sm" data-nav="notes">📝 Quick Access Notes</button>
                <button class="btn btn-sm" data-nav="flashcards">🃏 Flashcards</button>
                <button class="btn btn-sm" id="toggle-focus-btn">${focusMode ? 'Exit Focus Mode' : '🖥️ Enter Focus Mode'}</button>
              </div>
            </div>
          </div>
        </div>
      `}
    `;

    container.querySelector('#sv-tab-themes')?.addEventListener('click', () => { tab = 'themes'; draw(); });
    container.querySelector('#sv-tab-room')?.addEventListener('click', () => { tab = 'room'; draw(); });
    container.querySelectorAll('[data-nav]').forEach((b) => b.addEventListener('click', () => navigate(b.dataset.nav)));

    // Live theme preview handlers
    container.querySelectorAll('[data-theme-pick]').forEach((b) => b.addEventListener('click', () => {
      draft.theme_id = b.dataset.themePick;
      draft.color_mode = b.dataset.themeMode;
      draft.accent_color = '';
      applyPreferences(draft);
      draw();
    }));

    const bindInput = (sel, key, parse = (v) => v) => {
      container.querySelector(sel)?.addEventListener('input', (e) => {
        draft[key] = parse(e.target.value);
        applyPreferences(draft);
      });
    };
    bindInput('#sv-color-mode', 'color_mode');
    bindInput('#sv-font', 'font_family');
    bindInput('#sv-btn-style', 'button_style');
    bindInput('#sv-card-style', 'card_style');
    bindInput('#sv-sidebar-style', 'sidebar_style');
    bindInput('#sv-accent', 'accent_color');
    bindInput('#sv-wp-url', 'wallpaper_url');
    bindInput('#sv-brightness', 'bg_brightness', Number);
    bindInput('#sv-blur', 'bg_blur', Number);

    container.querySelector('#sv-clear-wp')?.addEventListener('click', () => { draft.wallpaper_url = ''; applyPreferences(draft); draw(); });

    container.querySelector('#sv-reset-btn')?.addEventListener('click', () => {
      draft = { ...state.preferences };
      applyPreferences(draft);
      draw();
    });

    container.querySelector('#sv-save-btn')?.addEventListener('click', async () => {
      const res = await apiFetch('/api/auth/preferences', { method: 'PUT', body: draft });
      state.preferences = res.preferences;
      applyPreferences(state.preferences);
      showToast('StudyVerse customization saved to your account!', 'success');
    });

    container.querySelector('#wp-upload-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const file = container.querySelector('#wp-file').files[0];
      if (!file) return;
      const fd = new FormData();
      fd.append('file', file);
      const res = await apiFetch('/api/auth/wallpaper', { method: 'POST', body: fd });
      draft.wallpaper_url = res.wallpaper_url;
      state.preferences.wallpaper_url = res.wallpaper_url;
      applyPreferences(draft);
      showToast('Wallpaper uploaded!', 'success');
      draw();
    });

    // Study Room controls
    container.querySelectorAll('[data-room-pick]').forEach((b) => b.addEventListener('click', async () => {
      draft.study_room_theme = b.dataset.roomPick;
      await apiFetch('/api/auth/preferences', { method: 'PUT', body: { study_room_theme: draft.study_room_theme } });
      state.preferences.study_room_theme = draft.study_room_theme;
      draw();
    }));

    container.querySelectorAll('[data-sound]').forEach((b) => b.addEventListener('click', () => {
      toggleAmbientSound(b.dataset.sound);
      draw();
    }));

    container.querySelector('#pomo-toggle')?.addEventListener('click', () => {
      if (pomoRunning) {
        clearInterval(pomoInterval);
        pomoRunning = false;
        draw();
      } else {
        pomoRunning = true;
        draw();
        pomoInterval = setInterval(() => {
          pomoSeconds = Math.max(0, pomoSeconds - 1);
          const el = container.querySelector('#pomo-clock');
          if (el) el.textContent = `${String(Math.floor(pomoSeconds / 60)).padStart(2, '0')}:${String(pomoSeconds % 60).padStart(2, '0')}`;
          if (pomoSeconds === 0) {
            clearInterval(pomoInterval);
            pomoRunning = false;
            showToast('Pomodoro complete! Logging 25m study session...', 'success');
          }
        }, 1000);
      }
    });

    container.querySelector('#pomo-reset')?.addEventListener('click', () => {
      clearInterval(pomoInterval);
      pomoRunning = false;
      pomoSeconds = 25 * 60;
      draw();
    });

    container.querySelector('#pomo-complete')?.addEventListener('click', async () => {
      const res = await apiFetch('/api/study-room/log', { method: 'POST', body: { minutes: 25, room_theme: activeRoom.id } });
      applyGamificationDelta(res.gamification);
      showToast('+50 XP earned for 25-minute Study Room session!', 'success');
    });

    container.querySelector('#toggle-focus-btn')?.addEventListener('click', () => {
      focusMode = !focusMode;
      document.getElementById('sidebar')?.classList.toggle('hidden', focusMode);
      draw();
    });
  }

  draw();
}

