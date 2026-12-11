// Interactive Scientific Diagram Studio (Verified SVG + Clickable Components + Step Animation + Zoom)
import { apiFetch, escapeHtml, showToast } from '../api.js';
import { openGlobalTutorDrawer } from './tutor.js';

export async function renderDiagrams(container) {
  const listRes = await apiFetch('/api/diagrams');
  const summaries = listRes.diagrams;
  let activeDiagram = null;
  let selectedComponent = null;
  let activeStepIndex = -1;
  let zoom = 1;
  let stepTimer = null;

  async function loadDiagram(id) {
    if (stepTimer) { clearInterval(stepTimer); stepTimer = null; }
    const res = await apiFetch(`/api/diagrams/${id}`);
    activeDiagram = res.diagram;
    selectedComponent = activeDiagram.components[0] || null;
    activeStepIndex = -1;
    zoom = 1;
    draw();
  }

  function applyHighlights() {
    const svgWrap = container.querySelector('#diag-svg-wrap');
    if (!svgWrap) return;
    const stepHighlights = activeStepIndex >= 0 ? (activeDiagram.steps[activeStepIndex]?.highlight || []) : null;
    svgWrap.querySelectorAll('.diag-node').forEach((node) => {
      const cid = node.getAttribute('data-component-id');
      node.classList.remove('active', 'dimmed');
      if (stepHighlights) {
        if (stepHighlights.includes(cid)) node.classList.add('active');
        else node.classList.add('dimmed');
      } else if (selectedComponent && selectedComponent.id === cid) {
        node.classList.add('active');
      }
    });
  }

  function draw() {
    container.innerHTML = `
      <div class="card" style="margin-bottom:18px;">
        <div class="card-header" style="flex-wrap:wrap;">
          <div>
            <h2 class="card-title">🧬 Interactive Scientific Diagram Studio</h2>
            <p class="muted">Scientifically verified structured diagrams. Click components, run step-by-step animations, zoom, or ask the AI Tutor.</p>
          </div>
          <div style="display:flex;gap:8px;">
            <input class="input" id="diag-topic-search" placeholder="Search topic (e.g. PCR, Bioreactor, Lac Operon)..." style="width:270px;" />
            <button class="btn btn-primary" id="diag-find-btn">Generate / Open</button>
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${summaries.map((d) => `
            <button class="btn btn-sm ${activeDiagram?.id === d.id ? 'btn-primary' : ''}" data-diag-id="${d.id}">
              ${escapeHtml(d.title)}
            </button>
          `).join('')}
        </div>
      </div>

      ${activeDiagram ? `
        <div style="display:grid;grid-template-columns:1.35fr 0.65fr;gap:18px;align-items:start;">
          <div class="card">
            <div class="card-header" style="flex-wrap:wrap;">
              <div>
                <span class="pill">${escapeHtml(activeDiagram.category)}</span>
                <strong style="margin-left:8px;">${escapeHtml(activeDiagram.title)}</strong>
              </div>
              <div style="display:flex;gap:6px;">
                <button class="btn btn-sm" id="diag-zoom-in">🔍+</button>
                <button class="btn btn-sm" id="diag-zoom-out">🔍-</button>
                <button class="btn btn-sm" id="diag-zoom-reset">100%</button>
                <button class="btn btn-sm btn-primary" id="diag-animate-btn">${stepTimer ? '⏸ Pause' : '▶ Step Animation'}</button>
              </div>
            </div>
            <p class="muted" style="margin-bottom:12px;">${escapeHtml(activeDiagram.summary)}</p>

            <div class="diagram-viewport">
              <div id="diag-svg-wrap" style="transform:scale(${zoom});transform-origin:center center;transition:transform 0.2s;">
                ${activeDiagram.svg}
              </div>
            </div>

            <div style="margin-top:12px;display:flex;gap:6px;flex-wrap:wrap;">
              ${activeDiagram.steps.map((s, idx) => `
                <button class="btn btn-sm ${activeStepIndex === idx ? 'btn-primary' : ''}" data-step-idx="${idx}">
                  Step ${s.step}: ${escapeHtml(s.title)}
                </button>
              `).join('')}
              ${activeStepIndex >= 0 ? `<button class="btn btn-sm" id="diag-clear-step">Show All</button>` : ''}
            </div>
            ${activeStepIndex >= 0 ? `
              <div style="margin-top:10px;padding:10px 14px;border-radius:10px;background:var(--bg-elevated);border-left:4px solid var(--warning);">
                <strong>Step ${activeDiagram.steps[activeStepIndex].step}: ${escapeHtml(activeDiagram.steps[activeStepIndex].title)}</strong>
                <div class="muted" style="margin-top:4px;">${escapeHtml(activeDiagram.steps[activeStepIndex].description)}</div>
              </div>
            ` : ''}
          </div>

          <div class="card">
            <div class="card-header"><span class="card-title">Component Inspector</span></div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px;">
              ${activeDiagram.components.map((c) => `
                <button class="btn btn-sm ${selectedComponent?.id === c.id ? 'btn-primary' : ''}" data-comp-id="${c.id}">
                  ${escapeHtml(c.label)}
                </button>
              `).join('')}
            </div>

            ${selectedComponent ? `
              <div style="padding:14px;border-radius:12px;background:var(--bg-elevated);border:1px solid var(--border-color);">
                <span class="pill pill-success">${escapeHtml(selectedComponent.role)}</span>
                <h3 style="margin:8px 0 6px;">${escapeHtml(selectedComponent.label)}</h3>
                <p style="font-size:13.5px;margin-bottom:10px;">${escapeHtml(selectedComponent.function)}</p>
                <div style="padding:8px 10px;border-radius:8px;background:rgba(245,158,11,0.12);font-size:12.5px;margin-bottom:12px;">
                  <strong>Exam Tip:</strong> ${escapeHtml(selectedComponent.exam_tip)}
                </div>
                <button class="btn btn-primary btn-sm" id="ask-ai-comp-btn" style="width:100%;">
                  🎓 Ask AI Tutor about ${escapeHtml(selectedComponent.label)}
                </button>
              </div>
            ` : ''}
          </div>
        </div>
      ` : ''}
    `;

    applyHighlights();

    container.querySelectorAll('[data-diag-id]').forEach((b) => b.addEventListener('click', () => loadDiagram(b.dataset.diagId)));
    container.querySelector('#diag-find-btn')?.addEventListener('click', async () => {
      const topic = container.querySelector('#diag-topic-search').value.trim();
      if (!topic) return;
      const res = await apiFetch(`/api/diagrams?topic=${encodeURIComponent(topic)}`);
      if (res.matched) {
        loadDiagram(res.matched.id);
      } else {
        showToast('Topic not in verified SVG library yet — opening AI Tutor Diagram Generator!', 'info');
        openGlobalTutorDrawer(`Generate a detailed labeled scientific diagram and component explanation for: ${topic}`);
      }
    });

    container.querySelector('#diag-svg-wrap')?.querySelectorAll('.diag-node').forEach((node) => {
      node.addEventListener('click', () => {
        const cid = node.getAttribute('data-component-id');
        const found = activeDiagram.components.find((c) => c.id === cid);
        if (found) {
          selectedComponent = found;
          activeStepIndex = -1;
          draw();
        }
      });
    });

    container.querySelectorAll('[data-comp-id]').forEach((b) => b.addEventListener('click', () => {
      selectedComponent = activeDiagram.components.find((c) => c.id === b.dataset.compId);
      activeStepIndex = -1;
      draw();
    }));

    container.querySelectorAll('[data-step-idx]').forEach((b) => b.addEventListener('click', () => {
      activeStepIndex = Number(b.dataset.stepIdx);
      draw();
    }));
    container.querySelector('#diag-clear-step')?.addEventListener('click', () => { activeStepIndex = -1; draw(); });

    container.querySelector('#diag-zoom-in')?.addEventListener('click', () => { zoom = Math.min(1.8, zoom + 0.15); draw(); });
    container.querySelector('#diag-zoom-out')?.addEventListener('click', () => { zoom = Math.max(0.7, zoom - 0.15); draw(); });
    container.querySelector('#diag-zoom-reset')?.addEventListener('click', () => { zoom = 1; draw(); });

    container.querySelector('#diag-animate-btn')?.addEventListener('click', () => {
      if (stepTimer) {
        clearInterval(stepTimer);
        stepTimer = null;
        draw();
        return;
      }
      activeStepIndex = 0;
      draw();
      stepTimer = setInterval(() => {
        activeStepIndex = (activeStepIndex + 1) % activeDiagram.steps.length;
        draw();
      }, 2600);
    });

    container.querySelector('#ask-ai-comp-btn')?.addEventListener('click', () => {
      openGlobalTutorDrawer(`In ${activeDiagram.title}, explain the role and exam-important details of "${selectedComponent.label}".`);
    });
  }

  await loadDiagram(summaries[0].id);
}

