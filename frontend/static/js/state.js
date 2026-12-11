// Global Reactive Store & StudyVerse Theme Engine

export const STUDYVERSE_THEMES = [
  { id: 'hogwarts-library', name: 'Magical Library', badge: 'Wizardry', preview: 'linear-gradient(135deg,#2a1810,#78350f)', mode: 'dark' },
  { id: 'superhero-stark', name: 'Hero Lab', badge: 'Superhero', preview: 'linear-gradient(135deg,#0f172a,#dc2626)', mode: 'dark' },
  { id: 'doomsday-futuristic', name: 'Doomsday Tech', badge: 'Futuristic', preview: 'linear-gradient(135deg,#04110f,#10b981)', mode: 'dark' },
  { id: 'dark-academia', name: 'Dark Academia', badge: 'Classic', preview: 'linear-gradient(135deg,#171412,#a16207)', mode: 'dark' },
  { id: 'pinterest-aesthetic', name: 'Pinterest Aesthetic', badge: 'Warm', preview: 'linear-gradient(135deg,#faf5f0,#fbcfe8)', mode: 'light' },
  { id: 'minimal-lavender', name: 'Minimal Lavender', badge: 'Calm', preview: 'linear-gradient(135deg,#f5f3ff,#a855f7)', mode: 'light' },
  { id: 'coquette-pink', name: 'Coquette Pink', badge: 'Soft', preview: 'linear-gradient(135deg,#fff1f5,#ec4899)', mode: 'light' },
  { id: 'ocean-blue', name: 'Ocean Blue', badge: 'Deep', preview: 'linear-gradient(135deg,#061826,#0284c7)', mode: 'dark' },
  { id: 'nature-green', name: 'Nature Green', badge: 'Botanical', preview: 'linear-gradient(135deg,#071912,#16a34a)', mode: 'dark' },
  { id: 'midnight-dark', name: 'Midnight Dark', badge: 'Default', preview: 'linear-gradient(135deg,#090d16,#6366f1)', mode: 'dark' },
];

export const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: '🏠', section: 'Core' },
  { id: 'library', label: 'My Library', icon: '📚', section: 'Core' },
  { id: 'studio', label: 'AI Studio', icon: '✨', section: 'AI & Study' },
  { id: 'tutor', label: 'AI Tutor', icon: '🎓', section: 'AI & Study' },
  { id: 'vision', label: 'Ask with Image', icon: '🖼️', section: 'AI & Study' },
  { id: 'diagrams', label: 'Diagram Studio', icon: '🧬', section: 'AI & Study' },
  { id: 'notes', label: 'My Notes', icon: '📝', section: 'Materials' },
  { id: 'flashcards', label: 'Flashcards', icon: '🃏', section: 'Materials' },
  { id: 'quizzes', label: 'Quiz Studio', icon: '✅', section: 'Materials' },
  { id: 'videos', label: 'Study Videos', icon: '🎬', section: 'Media & Revision' },
  { id: 'audio', label: 'Audio Learning', icon: '🎧', section: 'Media & Revision' },
  { id: 'learning_path', label: 'Learning Path', icon: '🗺️', section: 'Media & Revision' },
  { id: 'revision', label: 'Revision Centre', icon: '🧠', section: 'Media & Revision' },
  { id: 'studyverse', label: 'StudyVerse', icon: '🎨', section: 'Environment' },
  { id: 'research', label: 'Research Explorer', icon: '🔬', section: 'Environment' },
  { id: 'together', label: 'Study Together', icon: '🤝', section: 'Environment' },
  { id: 'progress', label: 'My Progress', icon: '🏆', section: 'Account' },
  { id: 'settings', label: 'Settings', icon: '⚙️', section: 'Account' },
];

export const state = {
  user: null,
  preferences: null,
  integrations: null,
  currentView: 'dashboard',
  folders: [],
  documents: [],
  selectedFolderId: null,
  selectedDocForStudio: null,
  tutorDrawerOpen: false,
  activeTutorSessionId: null,
};

export function applyPreferences(prefs) {
  if (!prefs) return;
  const body = document.body;
  body.setAttribute('data-theme', prefs.theme_id || 'midnight-dark');
  body.classList.remove('mode-light', 'mode-dark', 'btn-rounded', 'btn-pill', 'btn-sharp', 'card-glass', 'card-solid', 'card-outlined', 'sidebar-solid', 'sidebar-translucent', 'sidebar-gradient');
  body.classList.add(prefs.color_mode === 'light' ? 'mode-light' : 'mode-dark');
  body.classList.add(`btn-${prefs.button_style || 'rounded'}`);
  body.classList.add(`card-${prefs.card_style || 'glass'}`);
  body.classList.add(`sidebar-${prefs.sidebar_style || 'solid'}`);

  const root = document.documentElement;
  root.style.setProperty('--font-main', `'${prefs.font_family || 'Inter'}', sans-serif`);
  root.style.setProperty('--bg-brightness', String(prefs.bg_brightness ?? 1));
  root.style.setProperty('--bg-blur', `${prefs.bg_blur ?? 0}px`);
  if (prefs.accent_color) {
    root.style.setProperty('--accent', prefs.accent_color);
  } else {
    root.style.removeProperty('--accent');
  }

  const wp = document.getElementById('wallpaper-layer');
  if (wp) {
    if (prefs.wallpaper_url) {
      wp.style.backgroundImage = `url("${prefs.wallpaper_url}")`;
    } else {
      wp.style.backgroundImage = '';
    }
  }
}

export function updateTopbarStats() {
  if (!state.user) return;
  const xpEl = document.getElementById('topbar-xp-pill');
  const streakEl = document.getElementById('topbar-streak-pill');
  const aiEl = document.getElementById('topbar-ai-pill');
  if (xpEl) xpEl.textContent = `⚡ ${state.user.xp || 0} XP · Lv.${state.user.level || 1}`;
  if (streakEl) streakEl.textContent = `🔥 ${state.user.streak_days || 0}d Streak`;
  if (aiEl && state.integrations) {
    if (state.integrations.llm_configured) {
      aiEl.className = 'pill pill-success';
      aiEl.textContent = `AI Ready (${state.integrations.provider})`;
    } else {
      aiEl.className = 'pill pill-warn';
      aiEl.textContent = 'AI Key Needed';
    }
  }
}

export function applyGamificationDelta(g) {
  if (!g || !state.user) return;
  if (typeof g.total_xp === 'number') state.user.xp = g.total_xp;
  if (typeof g.level === 'number') state.user.level = g.level;
  if (typeof g.streak_days === 'number') state.user.streak_days = g.streak_days;
  updateTopbarStats();
}

