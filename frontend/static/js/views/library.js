// My Library — Subject-wise Digital Document Management & PDF Preview
import { apiFetch, escapeHtml, openModal, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderLibrary(container, navigate) {
  let searchQ = '';
  let sortBy = 'date_desc';

  async function loadAndDraw() {
    const [fRes, dRes] = await Promise.all([
      apiFetch('/api/library/folders'),
      apiFetch(`/api/library/documents?${state.selectedFolderId ? `folder_id=${state.selectedFolderId}&` : ''}q=${encodeURIComponent(searchQ)}&sort=${sortBy}`),
    ]);
    state.folders = fRes.folders;
    state.documents = dRes.documents;

    const rootFolders = state.folders.filter((f) => !f.parent_id);
    const childrenOf = (pid) => state.folders.filter((f) => f.parent_id === pid);

    container.innerHTML = `
      <div style="display:grid;grid-template-columns:300px 1fr;gap:18px;align-items:start;">
        <!-- Folder Tree -->
        <div class="card">
          <div class="card-header">
            <span class="card-title">📁 Subjects & Units</span>
            <button class="btn btn-sm btn-primary" id="new-subject-btn">+ Subject</button>
          </div>
          <button class="nav-item ${!state.selectedFolderId ? 'active' : ''}" id="all-folders-btn">📚 All Documents</button>
          <div style="margin-top:8px;display:flex;flex-direction:column;gap:4px;">
            ${rootFolders.map((root) => `
              <div>
                <div style="display:flex;align-items:center;gap:4px;">
                  <button class="nav-item ${state.selectedFolderId === root.id ? 'active' : ''}" data-folder-id="${root.id}" style="flex:1;">
                    <span style="width:10px;height:10px;border-radius:50%;background:${escapeHtml(root.color)};display:inline-block;"></span>
                    <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(root.name)}</span>
                    <span class="muted" style="font-size:11px;">${root.document_count}</span>
                  </button>
                  <button class="btn btn-sm" title="Add Unit/Subfolder" data-add-sub="${root.id}">+</button>
                  <button class="btn btn-sm" title="Rename Folder" data-ren-folder="${root.id}">✎</button>
                  <button class="btn btn-sm btn-danger" title="Delete Folder" data-del-folder="${root.id}">🗑</button>
                </div>
                <div style="padding-left:18px;margin-top:2px;display:flex;flex-direction:column;gap:2px;">
                  ${childrenOf(root.id).map((sub) => `
                    <div style="display:flex;align-items:center;gap:4px;">
                      <button class="nav-item ${state.selectedFolderId === sub.id ? 'active' : ''}" data-folder-id="${sub.id}" style="flex:1;padding:6px 10px;font-size:12.5px;">
                        ↳ ${escapeHtml(sub.name)} <span class="muted" style="margin-left:auto;font-size:11px;">${sub.document_count}</span>
                      </button>
                      <button class="btn btn-sm" data-ren-folder="${sub.id}">✎</button>
                      <button class="btn btn-sm btn-danger" data-del-folder="${sub.id}">🗑</button>
                    </div>
                  `).join('')}
                </div>
              </div>
            `).join('')}
          </div>
        </div>

        <!-- Document Area -->
        <div style="display:flex;flex-direction:column;gap:16px;">
          <div class="card">
            <div class="card-header" style="flex-wrap:wrap;">
              <div>
                <h2 class="card-title">My Digital Library</h2>
                <div class="muted">Upload PDFs, organize by subject/unit, preview, search & launch AI Studio.</div>
              </div>
              <button class="btn btn-accent-cta" data-nav="studio">✨ TRANSFORM MY PDF</button>
            </div>

            <form id="pdf-upload-form" class="grid grid-3" style="gap:10px;align-items:end;background:var(--bg-elevated);padding:14px;border-radius:12px;margin-bottom:14px;">
              <div>
                <label class="field-label">Target Subject / Unit</label>
                <select id="upload-folder-id" required>
                  ${state.folders.map((f) => `<option value="${f.id}" ${state.selectedFolderId === f.id ? 'selected' : ''}>${f.parent_id ? '↳ ' : ''}${escapeHtml(f.name)}</option>`).join('')}
                </select>
              </div>
              <div>
                <label class="field-label">Select Multiple PDFs</label>
                <input class="input" type="file" id="upload-files" accept="application/pdf,.pdf" multiple required />
              </div>
              <div>
                <label class="field-label">Tags (comma-separated)</label>
                <input class="input" type="text" id="upload-tags" placeholder="unit1, exam, enzymes" />
              </div>
              <div style="grid-column:span 2;">
                <label class="field-label">Description</label>
                <input class="input" type="text" id="upload-desc" placeholder="Optional chapter notes or syllabus description" />
              </div>
              <button class="btn btn-primary" type="submit" id="upload-submit-btn">📤 Upload & Extract PDFs</button>
            </form>

            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <input class="input" id="lib-search" style="flex:1;min-width:200px;" value="${escapeHtml(searchQ)}" placeholder="Search PDFs by title, filename, tags, or description..." />
              <select id="lib-sort" style="width:200px;">
                <option value="date_desc" ${sortBy === 'date_desc' ? 'selected' : ''}>Newest First</option>
                <option value="date_asc" ${sortBy === 'date_asc' ? 'selected' : ''}>Oldest First</option>
                <option value="name_asc" ${sortBy === 'name_asc' ? 'selected' : ''}>Name (A–Z)</option>
                <option value="name_desc" ${sortBy === 'name_desc' ? 'selected' : ''}>Name (Z–A)</option>
              </select>
              <button class="btn" id="lib-search-btn">🔍 Search</button>
            </div>
          </div>

          <div class="grid grid-2">
            ${state.documents.length ? state.documents.map((doc) => `
              <div class="card">
                <div style="display:flex;justify-content:space-between;gap:10px;align-items:flex-start;">
                  <div>
                    <div style="font-weight:700;font-size:15px;">📄 ${escapeHtml(doc.title)}</div>
                    <div class="muted" style="font-size:12px;">${escapeHtml(doc.folder_name)} · ${doc.page_count} pages · ${(doc.file_size / 1024).toFixed(1)} KB</div>
                  </div>
                  <span class="pill ${doc.extracted_text_status === 'extracted' ? 'pill-success' : 'pill-warn'}">${escapeHtml(doc.extracted_text_status)}</span>
                </div>
                ${doc.description ? `<p class="muted" style="margin-top:8px;">${escapeHtml(doc.description)}</p>` : ''}
                <div style="display:flex;gap:5px;flex-wrap:wrap;margin:10px 0;">
                  ${(doc.tags || []).map((t) => `<span class="pill">#${escapeHtml(t)}</span>`).join('')}
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;">
                  <button class="btn btn-sm btn-accent-cta" data-transform="${doc.id}">✨ Transform</button>
                  <button class="btn btn-sm btn-primary" data-preview="${doc.id}">👁️ Preview PDF</button>
                  <a class="btn btn-sm" href="${doc.download_url}">⬇ Download</a>
                  <button class="btn btn-sm" data-text="${doc.id}">📃 Extracted Text</button>
                  <button class="btn btn-sm" data-rename-doc="${doc.id}">✎ Rename</button>
                  <button class="btn btn-sm btn-danger" data-del-doc="${doc.id}">🗑</button>
                </div>
              </div>
            `).join('') : `<div class="card" style="grid-column:span 2;text-align:center;padding:36px;"><p class="muted">No PDFs in this view yet. Upload your study PDFs above!</p></div>`}
          </div>
        </div>
      </div>
    `;

    // Event bindings
    container.querySelector('#all-folders-btn')?.addEventListener('click', () => { state.selectedFolderId = null; loadAndDraw(); });
    container.querySelectorAll('[data-folder-id]').forEach((el) => {
      el.addEventListener('click', () => { state.selectedFolderId = Number(el.dataset.folderId); loadAndDraw(); });
    });
    container.querySelector('#new-subject-btn')?.addEventListener('click', async () => {
      const name = prompt('New Subject Folder name (e.g. Genetics):');
      if (!name) return;
      await apiFetch('/api/library/folders', { method: 'POST', body: { name, color: '#8b5cf6' } });
      showToast('Subject folder created!', 'success');
      loadAndDraw();
    });
    container.querySelectorAll('[data-add-sub]').forEach((b) => b.addEventListener('click', async () => {
      const name = prompt('Unit / Subfolder name (e.g. Unit 3):');
      if (!name) return;
      await apiFetch('/api/library/folders', { method: 'POST', body: { name, parent_id: Number(b.dataset.addSub) } });
      loadAndDraw();
    }));
    container.querySelectorAll('[data-ren-folder]').forEach((b) => b.addEventListener('click', async () => {
      const name = prompt('Rename folder to:');
      if (!name) return;
      await apiFetch(`/api/library/folders/${b.dataset.renFolder}`, { method: 'PUT', body: { name } });
      loadAndDraw();
    }));
    container.querySelectorAll('[data-del-folder]').forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('Delete this folder and all PDFs inside it?')) return;
      await apiFetch(`/api/library/folders/${b.dataset.delFolder}`, { method: 'DELETE' });
      if (state.selectedFolderId === Number(b.dataset.delFolder)) state.selectedFolderId = null;
      loadAndDraw();
    }));

    container.querySelector('#pdf-upload-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const files = container.querySelector('#upload-files').files;
      if (!files.length) return;
      const fd = new FormData();
      fd.append('folder_id', container.querySelector('#upload-folder-id').value);
      fd.append('tags', container.querySelector('#upload-tags').value);
      fd.append('description', container.querySelector('#upload-desc').value);
      for (const f of files) fd.append('files', f);
      const btn = container.querySelector('#upload-submit-btn');
      btn.disabled = true;
      btn.textContent = 'Uploading & Extracting...';
      try {
        const res = await apiFetch('/api/library/documents/upload', { method: 'POST', body: fd });
        applyGamificationDelta(res.gamification);
        showToast(`Uploaded ${res.documents.length} PDF(s) & indexed for RAG!`, 'success');
        loadAndDraw();
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '📤 Upload & Extract PDFs';
      }
    });

    container.querySelector('#lib-search-btn')?.addEventListener('click', () => {
      searchQ = container.querySelector('#lib-search').value;
      sortBy = container.querySelector('#lib-sort').value;
      loadAndDraw();
    });
    container.querySelector('#lib-sort')?.addEventListener('change', (e) => {
      sortBy = e.target.value;
      loadAndDraw();
    });

    container.querySelectorAll('[data-nav="studio"], [data-transform]').forEach((el) => {
      el.addEventListener('click', () => {
        if (el.dataset.transform) state.selectedDocForStudio = Number(el.dataset.transform);
        navigate('studio');
      });
    });

    container.querySelectorAll('[data-preview]').forEach((b) => b.addEventListener('click', () => {
      const doc = state.documents.find((d) => d.id === Number(b.dataset.preview));
      openModal(`PDF Preview — ${doc.title}`, `<iframe src="${doc.preview_url}" style="width:100%;height:72vh;border:none;border-radius:10px;background:#fff;"></iframe>`);
    }));

    container.querySelectorAll('[data-text]').forEach((b) => b.addEventListener('click', async () => {
      const res = await apiFetch(`/api/library/documents/${b.dataset.text}/text`);
      const textHtml = res.chunks.length
        ? res.chunks.map((c) => `<div style="margin-bottom:12px;padding:10px;border:1px solid var(--border-color);border-radius:10px;"><div class="pill" style="margin-bottom:6px;">Page ${c.page_number}</div><div>${escapeHtml(c.content)}</div></div>`).join('')
        : '<p class="muted">No selectable text was found in this PDF.</p>';
      openModal(`Extracted Text — ${res.document.title}`, textHtml);
    }));

    container.querySelectorAll('[data-rename-doc]').forEach((b) => b.addEventListener('click', async () => {
      const title = prompt('New document title:');
      if (!title) return;
      await apiFetch(`/api/library/documents/${b.dataset.renameDoc}`, { method: 'PUT', body: { title } });
      loadAndDraw();
    }));

    container.querySelectorAll('[data-del-doc]').forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('Delete this PDF permanently?')) return;
      await apiFetch(`/api/library/documents/${b.dataset.delDoc}`, { method: 'DELETE' });
      showToast('Document deleted.', 'info');
      loadAndDraw();
    }));
  }

  await loadAndDraw();
}

