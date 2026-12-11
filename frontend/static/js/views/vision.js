// Ask with Image (Vision AI Screenshot & Diagram Analyzer)
import { apiFetch, aiNotConfiguredBanner, escapeHtml, renderMarkdown, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderVision(container) {
  const [fRes, hRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/vision/history'),
  ]);
  state.folders = fRes.folders;
  let history = hRes.history;
  let latestResult = null;

  function draw() {
    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div class="grid grid-2" style="align-items:start;">
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">🖼️ ASK WITH IMAGE — Screenshot & Diagram AI</h2>
          </div>
          <p class="muted" style="margin-bottom:14px;">
            Upload textbook diagrams, screenshots, handwritten notes, scientific illustrations, or tough exam questions. Vision AI extracts text, identifies components, explains step-by-step, and links to your uploaded PDFs.
          </p>
          <form id="vision-form">
            <div class="form-group">
              <label class="field-label">Upload Image (PNG, JPEG, WEBP)</label>
              <input class="input" type="file" id="vision-file" accept="image/*" required />
            </div>
            <div class="form-group">
              <label class="field-label">Subject Context (Optional PDF Cross-Reference)</label>
              <select id="vision-folder">
                <option value="">All Subject Folders</option>
                ${state.folders.map((f) => `<option value="${f.id}">${escapeHtml(f.name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label class="field-label">Your Question</label>
              <textarea id="vision-prompt" rows="3" placeholder="e.g. Explain every component in this DNA replication diagram."></textarea>
            </div>
            <button class="btn btn-primary" type="submit" id="vision-submit-btn">🔍 Analyze Image with Vision AI</button>
          </form>
        </div>

        <div class="card">
          <div class="card-header"><span class="card-title">Analysis Result</span></div>
          ${latestResult ? `
            <img src="${latestResult.image_url}" alt="Uploaded study image" style="max-height:220px;border-radius:10px;margin-bottom:12px;border:1px solid var(--border-color);" />
            ${latestResult.extracted_text ? `<div style="margin-bottom:10px;"><strong>Extracted Text:</strong> <span class="muted">${escapeHtml(latestResult.extracted_text)}</span></div>` : ''}
            ${renderMarkdown(latestResult.analysis_markdown)}
            ${(latestResult.citations || []).length ? `<div style="margin-top:10px;display:flex;gap:6px;flex-wrap:wrap;">${latestResult.citations.map((c) => `<span class="pill">📖 ${escapeHtml(c.document_title)} p.${c.page_number}</span>`).join('')}</div>` : ''}
          ` : `<div class="muted">Upload an image on the left to inspect its components and explanation here.</div>`}
        </div>
      </div>

      <div class="card" style="margin-top:18px;">
        <div class="card-header"><span class="card-title">Recent Visual Queries</span></div>
        <div class="grid grid-3">
          ${history.length ? history.map((h) => `
            <div class="card" style="padding:12px;background:var(--bg-elevated);">
              <img src="${h.image_path}" style="width:100%;height:120px;object-fit:cover;border-radius:8px;margin-bottom:8px;" />
              <strong style="font-size:13px;">${escapeHtml(h.prompt)}</strong>
              <button class="btn btn-sm" style="margin-top:8px;width:100%;" data-view-vis="${h.id}">View Explanation</button>
            </div>
          `).join('') : '<div class="muted">No image analyses yet.</div>'}
        </div>
      </div>
    `;

    container.querySelector('#vision-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const file = container.querySelector('#vision-file').files[0];
      if (!file) return;
      const btn = container.querySelector('#vision-submit-btn');
      btn.disabled = true;
      btn.textContent = 'Analyzing Image...';
      const fd = new FormData();
      fd.append('file', file);
      fd.append('prompt', container.querySelector('#vision-prompt').value || 'Explain every component in this diagram step by step.');
      const fid = container.querySelector('#vision-folder').value;
      if (fid) fd.append('folder_id', fid);
      try {
        latestResult = await apiFetch('/api/vision/analyze', { method: 'POST', body: fd });
        applyGamificationDelta(latestResult.gamification);
        const h = await apiFetch('/api/vision/history');
        history = h.history;
        showToast('Image analyzed!', 'success');
        draw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '🔍 Analyze Image with Vision AI';
      }
    });

    container.querySelectorAll('[data-view-vis]').forEach((b) => b.addEventListener('click', () => {
      const item = history.find((x) => x.id === Number(b.dataset.viewVis));
      if (item) {
        latestResult = {
          image_url: item.image_path,
          extracted_text: item.extracted_text,
          analysis_markdown: item.analysis_markdown,
          citations: item.citations,
        };
        draw();
      }
    }));
  }

  draw();
}

