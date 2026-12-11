// Main Application Bootstrap & Router for StudyMate AI
import { apiFetch, showToast } from './api.js';
import { applyPreferences, NAV_ITEMS, state, updateTopbarStats } from './state.js';
import { renderAuthScreen } from './views/auth.js';
import { renderDashboard } from './views/dashboard.js';
import { renderLibrary } from './views/library.js';
import { renderStudio } from './views/studio.js';
import { openGlobalTutorDrawer, renderTutor } from './views/tutor.js';
import { renderVision } from './views/vision.js';
import { renderDiagrams } from './views/diagrams.js';
import { renderFlashcards } from './views/flashcards.js';
import { renderQuizzes } from './views/quizzes.js';
import { renderVideos } from './views/videos.js';
import { renderAudio } from './views/audio.js';
import { renderLearningPath } from './views/learning_path.js';
import { renderRevision } from './views/revision.js';
import { renderStudyVerse } from './views/studyverse.js';
import { renderResearch } from './views/research.js';
import { renderTogether } from './views/together.js';
import { renderProgress } from './views/progress.js';
import { renderSettings } from './views/settings.js';

function renderSidebar() {
  const nav = document.getElementById('sidebar-nav');
  let lastSection = '';
  nav.innerHTML = NAV_ITEMS.map((item) => {
    const header = item.section !== lastSection ? `<div class="nav-section-label">${item.section}</div>` : '';
    lastSection = item.section;
    return `
      ${header}
      <button class="nav-item ${state.currentView === item.id ? 'active' : ''}" data-view="${item.id}">
        <span class="nav-icon">${item.icon}</span>
        <span>${item.label}</span>
      </button>
    `;
  }).join('');

  nav.querySelectorAll('[data-view]').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.getElementById('sidebar')?.classList.remove('open');
      navigate(btn.dataset.view);
    });
  });
}

export async function navigate(viewId) {
  state.currentView = viewId;
  renderSidebar();

  const item = NAV_ITEMS.find((n) => n.id === viewId) || NAV_ITEMS[0];
  document.getElementById('page-title').textContent = `${item.icon} ${item.label}`;
  document.getElementById('page-subtitle').textContent = state.user ? `${state.user.full_name} · Your entire study world, organized in one place.` : '';

  const workspace = document.getElementById('workspace');
  workspace.innerHTML = `<div class="card">Loading ${item.label}...</div>`;

  const handlers = {
    dashboard: () => renderDashboard(workspace, navigate),
    library: () => renderLibrary(workspace, navigate),
    studio: () => renderStudio(workspace, navigate, 'studio'),
    notes: () => renderStudio(workspace, navigate, 'notes'),
    tutor: () => renderTutor(workspace, navigate),
    vision: () => renderVision(workspace, navigate),
    diagrams: () => renderDiagrams(workspace, navigate),
    flashcards: () => renderFlashcards(workspace, navigate),
    quizzes: () => renderQuizzes(workspace, navigate),
    videos: () => renderVideos(workspace, navigate),
    audio: () => renderAudio(workspace, navigate),
    learning_path: () => renderLearningPath(workspace, navigate),
    revision: () => renderRevision(workspace, navigate),
    studyverse: () => renderStudyVerse(workspace, navigate),
    research: () => renderResearch(workspace, navigate),
    together: () => renderTogether(workspace, navigate),
    progress: () => renderProgress(workspace, navigate),
    settings: () => renderSettings(workspace, navigate),
  };

  try {
    await (handlers[viewId] || handlers.dashboard)();
  } catch (err) {
    workspace.innerHTML = `<div class="card"><h3>Error</h3><p class="muted">${err.message}</p></div>`;
  }
}

function enterAuthenticatedApp() {
  document.getElementById('auth-screen').classList.add('hidden');
  document.getElementById('app-shell').classList.remove('hidden');
  applyPreferences(state.preferences);
  updateTopbarStats();
  navigate(state.currentView || 'dashboard');
}

function showAuth() {
  document.getElementById('app-shell').classList.add('hidden');
  document.getElementById('auth-screen').classList.remove('hidden');
  renderAuthScreen(enterAuthenticatedApp);
}

async function bootstrap() {
  document.getElementById('mobile-menu-btn')?.addEventListener('click', () => {
    document.getElementById('sidebar')?.classList.toggle('open');
  });
  document.getElementById('open-tutor-drawer-btn')?.addEventListener('click', () => openGlobalTutorDrawer(''));
  document.getElementById('logout-btn')?.addEventListener('click', async () => {
    await apiFetch('/api/auth/logout', { method: 'POST' });
    state.user = null;
    showToast('Logged out safely.', 'info');
    showAuth();
  });

  try {
    const me = await apiFetch('/api/auth/me');
    state.user = me.user;
    state.preferences = me.preferences;
    state.integrations = me.integrations;
    enterAuthenticatedApp();
  } catch {
    showAuth();
  }
}

bootstrap();

