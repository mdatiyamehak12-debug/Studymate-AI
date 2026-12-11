// API Client for StudyMate AI

export async function apiFetch(path, options = {}) {
  const opts = {
    credentials: 'include',
    headers: { ...(options.headers || {}) },
    ...options,
  };
  if (opts.body && !(opts.body instanceof FormData) && !opts.headers['Content-Type']) {
    opts.headers['Content-Type'] = 'application/json';
    if (typeof opts.body !== 'string') {
      opts.body = JSON.stringify(opts.body);
    }
  }
  const resp = await fetch(path, opts);
  const contentType = resp.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    const err = new Error((data && data.error) || `Request failed (${resp.status})`);
    err.status = resp.status;
    err.payload = data;
    throw err;
  }
  return data;
}

export function showToast(message, type = 'info') {
  const stack = document.getElementById('toast-stack');
  if (!stack) return;
  const el = document.createElement('div');
  el.className = 'toast';
  const border = type === 'error' ? '#ef4444' : type === 'success' ? '#10b981' : 'var(--accent)';
  el.style.borderLeft = `4px solid ${border}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

export function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function renderMarkdown(md) {
  if (!md) return '';
  let html = escapeHtml(md);
  html = html.replace(/```([\s\S]*?)```/g, '<pre style="background:rgba(0,0,0,0.35);padding:10px;border-radius:8px;overflow:auto;"><code>$1</code></pre>');
  html = html.replace(/^### (.*)$/gm, '<h3>$1</h3>');
  html = html.replace(/^## (.*)$/gm, '<h2>$1</h2>');
  html = html.replace(/^# (.*)$/gm, '<h1>$1</h1>');
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  html = html.replace(/^- (.*)$/gm, '<li>$1</li>');
  html = html.replace(/(<li>.*<\/li>\n?)+/g, (m) => `<ul>${m}</ul>`);
  html = html.replace(/\n\n/g, '</p><p>');
  return `<div class="markdown-body"><p>${html}</p></div>`;
}

export function aiNotConfiguredBanner(integrations, onGoSettings) {
  if (integrations && integrations.llm_configured) return '';
  return `
    <div class="ai-banner">
      <div>
        <strong>AI Provider Not Configured:</strong> External LLM/Vision keys are not set yet. Deterministic features (Library, PDF extraction, Diagrams, Flashcard SRS, StudyVerse, Study Room, Research Search) work now; add a <code>GEMINI_API_KEY</code> or <code>OPENAI_API_KEY</code> in Settings to enable live AI generation.
      </div>
      <button class="btn btn-sm btn-primary" data-nav="settings">Configure AI</button>
    </div>
  `;
}

export function openModal(title, bodyHtml) {
  const root = document.getElementById('modal-root');
  root.innerHTML = `
    <div class="modal-backdrop" id="active-modal-backdrop">
      <div class="modal-box">
        <div class="card-header">
          <h3 class="card-title">${escapeHtml(title)}</h3>
          <button class="btn btn-sm" id="close-modal-btn">✕ Close</button>
        </div>
        <div>${bodyHtml}</div>
      </div>
    </div>
  `;
  document.getElementById('close-modal-btn').onclick = closeModal;
  document.getElementById('active-modal-backdrop').onclick = (e) => {
    if (e.target.id === 'active-modal-backdrop') closeModal();
  };
}

export function closeModal() {
  const root = document.getElementById('modal-root');
  if (root) root.innerHTML = '';
}

