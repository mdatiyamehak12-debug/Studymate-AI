// Auth, Homepage & Password Recovery View
import { apiFetch, showToast } from '../api.js';
import { state, applyPreferences, updateTopbarStats } from '../state.js';

export function renderAuthScreen(onAuthenticated) {
  const root = document.getElementById('auth-screen');
  let mode = 'login'; // 'login' | 'register' | 'reset'
  let resetStep = 1;
  let resetEmail = '';
  let localCodeHint = '';

  function draw() {
    root.innerHTML = `
      <div class="landing-hero">
        <div>
          <div class="pill" style="margin-bottom:14px;">✨ Full-Stack AI Educational Platform</div>
          <h1 style="font-size:44px;font-weight:800;line-height:1.12;letter-spacing:-0.03em;margin-bottom:14px;">
            StudyMate AI
          </h1>
          <p style="font-size:20px;font-weight:600;color:var(--accent-2);margin-bottom:16px;">
            Your entire study world, organized in one place.
          </p>
          <p class="muted" style="font-size:15px;max-width:560px;margin-bottom:26px;">
            Organize subject-wise PDFs, transform chapters with Smart Notes, Flashcards, Quizzes, Interactive Scientific Diagrams, Study Videos, Audio Notes, RAG-powered AI Tutoring, Vision Screenshot Analysis, and StudyVerse themes.
          </p>
          <div class="grid grid-2" style="max-width:560px;gap:12px;">
            <div class="card" style="padding:14px;"><strong>📚 Subject Digital Library</strong><div class="muted">Unlimited subjects, units, PDF preview & RAG search</div></div>
            <div class="card" style="padding:14px;"><strong>🎓 University AI Tutor</strong><div class="muted">Page-cited answers + Teach Me This Chapter</div></div>
            <div class="card" style="padding:14px;"><strong>🧬 Interactive Diagrams</strong><div class="muted">Clickable DNA, PCR, Lac Operon, Bioreactor SVGs</div></div>
            <div class="card" style="padding:14px;"><strong>🎨 StudyVerse Themes</strong><div class="muted">10 customizable worlds + ambient Study Room</div></div>
          </div>
        </div>

        <div class="card" style="padding:28px;">
          <div style="display:flex;gap:8px;margin-bottom:20px;">
            <button class="btn ${mode === 'login' ? 'btn-primary' : ''}" id="tab-login" style="flex:1;">Sign In</button>
            <button class="btn ${mode === 'register' ? 'btn-primary' : ''}" id="tab-register" style="flex:1;">Create Account</button>
          </div>

          ${mode === 'login' ? `
            <form id="login-form">
              <div class="form-group">
                <label class="field-label">University / Personal Email</label>
                <input class="input" type="email" id="login-email" required placeholder="student@university.edu" />
              </div>
              <div class="form-group">
                <label class="field-label">Password</label>
                <input class="input" type="password" id="login-password" required placeholder="••••••••" />
              </div>
              <button class="btn btn-primary" type="submit" style="width:100%;margin-top:6px;">Enter StudyMate AI →</button>
              <div style="margin-top:12px;text-align:center;">
                <button type="button" id="goto-reset" class="btn btn-sm" style="background:transparent;border:none;color:var(--accent-2);">Forgot password? Recover account</button>
              </div>
            </form>
          ` : mode === 'register' ? `
            <form id="register-form">
              <div class="form-group">
                <label class="field-label">Full Name</label>
                <input class="input" type="text" id="reg-name" required placeholder="e.g. Aarav Sharma" />
              </div>
              <div class="form-group">
                <label class="field-label">Email Address</label>
                <input class="input" type="email" id="reg-email" required placeholder="student@university.edu" />
              </div>
              <div class="grid grid-2" style="gap:10px;">
                <div class="form-group">
                  <label class="field-label">University</label>
                  <input class="input" type="text" id="reg-univ" placeholder="Optional" />
                </div>
                <div class="form-group">
                  <label class="field-label">Major / Stream</label>
                  <input class="input" type="text" id="reg-major" placeholder="e.g. Biotechnology" />
                </div>
              </div>
              <div class="form-group">
                <label class="field-label">Password (min 6 chars)</label>
                <input class="input" type="password" id="reg-password" required minlength="6" placeholder="Create a strong password" />
              </div>
              <button class="btn btn-primary" type="submit" style="width:100%;">Create Private Study Library →</button>
            </form>
          ` : `
            <div>
              <h3 style="margin-bottom:10px;">Password Recovery</h3>
              ${resetStep === 1 ? `
                <form id="reset-req-form">
                  <div class="form-group">
                    <label class="field-label">Account Email</label>
                    <input class="input" type="email" id="reset-email" required placeholder="student@university.edu" />
                  </div>
                  <button class="btn btn-primary" type="submit" style="width:100%;">Generate Recovery Code</button>
                </form>
              ` : `
                ${localCodeHint ? `<div class="ai-banner" style="margin-bottom:12px;"><div>Recovery Code: <strong>${localCodeHint}</strong></div></div>` : ''}
                <form id="reset-confirm-form">
                  <div class="form-group">
                    <label class="field-label">Recovery Code</label>
                    <input class="input" type="text" id="reset-code" required placeholder="SM-XXXXXX" />
                  </div>
                  <div class="form-group">
                    <label class="field-label">New Password</label>
                    <input class="input" type="password" id="reset-new-pw" required minlength="6" />
                  </div>
                  <button class="btn btn-primary" type="submit" style="width:100%;">Reset Password</button>
                </form>
              `}
              <button class="btn btn-sm" id="back-to-login" style="margin-top:12px;width:100%;">← Back to Sign In</button>
            </div>
          `}
        </div>
      </div>
    `;

    root.querySelector('#tab-login')?.addEventListener('click', () => { mode = 'login'; draw(); });
    root.querySelector('#tab-register')?.addEventListener('click', () => { mode = 'register'; draw(); });
    root.querySelector('#goto-reset')?.addEventListener('click', () => { mode = 'reset'; resetStep = 1; draw(); });
    root.querySelector('#back-to-login')?.addEventListener('click', () => { mode = 'login'; draw(); });

    root.querySelector('#login-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch('/api/auth/login', {
          method: 'POST',
          body: {
            email: root.querySelector('#login-email').value,
            password: root.querySelector('#login-password').value,
          },
        });
        state.user = res.user;
        state.preferences = res.preferences;
        state.integrations = res.integrations;
        applyPreferences(res.preferences);
        updateTopbarStats();
        showToast(`Welcome back, ${res.user.full_name}!`, 'success');
        onAuthenticated();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });

    root.querySelector('#register-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        const res = await apiFetch('/api/auth/register', {
          method: 'POST',
          body: {
            full_name: root.querySelector('#reg-name').value,
            email: root.querySelector('#reg-email').value,
            university: root.querySelector('#reg-univ').value,
            major: root.querySelector('#reg-major').value,
            password: root.querySelector('#reg-password').value,
          },
        });
        state.user = res.user;
        state.preferences = res.preferences;
        state.integrations = res.integrations;
        applyPreferences(res.preferences);
        updateTopbarStats();
        showToast('Account & starter subject folders created!', 'success');
        onAuthenticated();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });

    root.querySelector('#reset-req-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      resetEmail = root.querySelector('#reset-email').value;
      try {
        const res = await apiFetch('/api/auth/password-reset/request', { method: 'POST', body: { email: resetEmail } });
        localCodeHint = res.local_recovery_code || '';
        resetStep = 2;
        draw();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });

    root.querySelector('#reset-confirm-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await apiFetch('/api/auth/password-reset/confirm', {
          method: 'POST',
          body: {
            email: resetEmail,
            code: root.querySelector('#reset-code').value,
            new_password: root.querySelector('#reset-new-pw').value,
          },
        });
        showToast('Password updated! Please sign in.', 'success');
        mode = 'login';
        draw();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  draw();
}

