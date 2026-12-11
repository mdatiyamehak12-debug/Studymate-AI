// Flashcards Studio — 3D Flip Animation, Difficulty Filter & SM-2 Revision Mode
import { apiFetch, aiNotConfiguredBanner, escapeHtml, showToast } from '../api.js';
import { applyGamificationDelta, state } from '../state.js';

export async function renderFlashcards(container) {
  const [fRes, dRes, deckRes] = await Promise.all([
    apiFetch('/api/library/folders'),
    apiFetch('/api/library/documents'),
    apiFetch('/api/flashcards/decks'),
  ]);
  state.folders = fRes.folders;
  state.documents = dRes.documents;
  let decks = deckRes.decks;
  let activeDeck = null;
  let cards = [];
  let cardIndex = 0;
  let flipped = false;
  let diffFilter = 'all';

  async function openDeck(deckId) {
    const res = await apiFetch(`/api/flashcards/decks/${deckId}`);
    activeDeck = res.deck;
    cards = res.cards;
    cardIndex = 0;
    flipped = false;
    draw();
  }

  function filteredCards() {
    if (diffFilter === 'all') return cards;
    return cards.filter((c) => c.difficulty === diffFilter);
  }

  function draw() {
    const visible = filteredCards();
    const current = visible[cardIndex] || null;

    container.innerHTML = `
      ${aiNotConfiguredBanner(state.integrations)}
      <div style="display:grid;grid-template-columns:300px 1fr;gap:18px;align-items:start;">
        <div class="card">
          <div class="card-header">
            <span class="card-title">🃏 Flashcard Decks</span>
            <button class="btn btn-sm" id="manual-deck-btn">+ Custom</button>
          </div>
          <div style="background:var(--bg-elevated);padding:12px;border-radius:12px;margin-bottom:12px;">
            <strong style="font-size:13px;">AI Flashcard Generator</strong>
            <select id="fc-doc-select" style="margin:8px 0;">
              ${state.documents.length ? state.documents.map((d) => `<option value="${d.id}">${escapeHtml(d.title)}</option>`).join('') : '<option value="">Upload a PDF first</option>'}
            </select>
            <select id="fc-diff-select" style="margin-bottom:8px;">
              <option value="mixed">Mixed (Easy, Medium, Difficult)</option>
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="difficult">Difficult</option>
            </select>
            <button class="btn btn-sm btn-primary" id="gen-fc-btn" style="width:100%;">✨ Generate 10 Flashcards</button>
          </div>

          <div style="display:flex;flex-direction:column;gap:5px;max-height:52vh;overflow-y:auto;">
            ${decks.length ? decks.map((dk) => `
              <div style="display:flex;gap:4px;">
                <button class="nav-item ${activeDeck?.id === dk.id ? 'active' : ''}" data-deck-id="${dk.id}" style="flex:1;flex-direction:column;align-items:flex-start;gap:2px;">
                  <span style="font-weight:600;font-size:13px;">${escapeHtml(dk.title)}</span>
                  <span style="font-size:11px;opacity:0.75;">${escapeHtml(dk.folder_name)} · ${dk.card_count} cards (${dk.due_count} due)</span>
                </button>
                <button class="btn btn-sm btn-danger" data-del-deck="${dk.id}">🗑</button>
              </div>
            `).join('') : '<div class="muted">No decks yet. Generate from a PDF or create one manually!</div>'}
          </div>
        </div>

        <div class="card">
          ${activeDeck ? `
            <div class="card-header" style="flex-wrap:wrap;">
              <div>
                <h2 class="card-title">${escapeHtml(activeDeck.title)}</h2>
                <div class="muted">Click the card to flip. Rate recall to schedule Spaced Repetition (SM-2).</div>
              </div>
              <div style="display:flex;gap:6px;">
                ${['all', 'easy', 'medium', 'difficult'].map((lv) => `
                  <button class="btn btn-sm ${diffFilter === lv ? 'btn-primary' : ''}" data-diff="${lv}">${lv.toUpperCase()}</button>
                `).join('')}
              </div>
            </div>

            ${current ? `
              <div style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;">
                <span class="pill">Card ${cardIndex + 1} of ${visible.length}</span>
                <span class="pill ${current.difficulty === 'difficult' ? 'pill-danger' : current.difficulty === 'easy' ? 'pill-success' : 'pill-warn'}">${escapeHtml(current.difficulty)}</span>
              </div>

              <div class="flashcard-stage ${flipped ? 'flipped' : ''}" id="fc-stage">
                <div class="flashcard-inner">
                  <div class="flashcard-face">
                    <div class="pill" style="margin-bottom:12px;">QUESTION (Click to Flip)</div>
                    <h3 style="font-size:20px;max-width:600px;">${escapeHtml(current.question)}</h3>
                    ${current.hint ? `<p class="muted" style="margin-top:12px;">💡 Hint: ${escapeHtml(current.hint)}</p>` : ''}
                  </div>
                  <div class="flashcard-face flashcard-back">
                    <div class="pill pill-success" style="margin-bottom:12px;">ANSWER</div>
                    <p style="font-size:17px;max-width:620px;font-weight:500;">${escapeHtml(current.answer)}</p>
                  </div>
                </div>
              </div>

              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px;flex-wrap:wrap;gap:10px;">
                <div style="display:flex;gap:8px;">
                  <button class="btn btn-sm" id="fc-prev">← Prev</button>
                  <button class="btn btn-sm" id="fc-next">Next →</button>
                </div>
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  <button class="btn btn-sm btn-danger" data-rate="1">Again (Forgot)</button>
                  <button class="btn btn-sm" data-rate="2">Hard</button>
                  <button class="btn btn-sm btn-primary" data-rate="3">Good</button>
                  <button class="btn btn-sm" style="background:rgba(16,185,129,0.2);border-color:var(--success);" data-rate="4">Easy</button>
                </div>
              </div>
            ` : '<div class="muted" style="padding:36px;text-align:center;">No cards match this difficulty filter.</div>'}
          ` : `<div class="muted" style="padding:48px;text-align:center;">Select a flashcard deck on the left or generate one from your PDFs.</div>`}
        </div>
      </div>
    `;

    container.querySelectorAll('[data-deck-id]').forEach((b) => b.addEventListener('click', () => openDeck(Number(b.dataset.deckId))));
    container.querySelectorAll('[data-del-deck]').forEach((b) => b.addEventListener('click', async () => {
      if (!confirm('Delete this deck?')) return;
      await apiFetch(`/api/flashcards/decks/${b.dataset.delDeck}`, { method: 'DELETE' });
      decks = decks.filter((d) => d.id !== Number(b.dataset.delDeck));
      if (activeDeck?.id === Number(b.dataset.delDeck)) { activeDeck = null; cards = []; }
      draw();
    }));

    container.querySelector('#gen-fc-btn')?.addEventListener('click', async () => {
      const docId = container.querySelector('#fc-doc-select').value;
      if (!docId) return showToast('Select a PDF first.', 'error');
      const btn = container.querySelector('#gen-fc-btn');
      btn.disabled = true;
      btn.textContent = 'Generating...';
      try {
        const res = await apiFetch('/api/flashcards/generate', {
          method: 'POST',
          body: { document_id: Number(docId), difficulty: container.querySelector('#fc-diff-select').value, count: 10 },
        });
        applyGamificationDelta(res.gamification);
        const list = await apiFetch('/api/flashcards/decks');
        decks = list.decks;
        await openDeck(res.deck.id);
        showToast('Flashcards generated & saved!', 'success');
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = '✨ Generate 10 Flashcards';
      }
    });

    container.querySelector('#manual-deck-btn')?.addEventListener('click', async () => {
      const folderId = state.folders[0]?.id;
      if (!folderId) return showToast('Create a folder in My Library first.', 'error');
      const title = prompt('Deck title:');
      const q = prompt('First card Question:');
      const a = prompt('First card Answer:');
      if (!title || !q || !a) return;
      const res = await apiFetch('/api/flashcards/decks', {
        method: 'POST',
        body: { folder_id: folderId, title, cards: [{ question: q, answer: a, difficulty: 'medium' }] },
      });
      const list = await apiFetch('/api/flashcards/decks');
      decks = list.decks;
      await openDeck(res.deck.id);
    });

    container.querySelector('#fc-stage')?.addEventListener('click', () => { flipped = !flipped; draw(); });
    container.querySelectorAll('[data-diff]').forEach((b) => b.addEventListener('click', () => { diffFilter = b.dataset.diff; cardIndex = 0; flipped = false; draw(); }));
    container.querySelector('#fc-prev')?.addEventListener('click', () => { cardIndex = (cardIndex - 1 + visible.length) % visible.length; flipped = false; draw(); });
    container.querySelector('#fc-next')?.addEventListener('click', () => { cardIndex = (cardIndex + 1) % visible.length; flipped = false; draw(); });

    container.querySelectorAll('[data-rate]').forEach((b) => b.addEventListener('click', async () => {
      if (!current) return;
      const res = await apiFetch(`/api/flashcards/cards/${current.id}/review`, { method: 'POST', body: { rating: Number(b.dataset.rate) } });
      applyGamificationDelta(res.gamification);
      showToast(`Scheduled next review in ${res.card.interval_days} day(s)!`, 'success');
      if (cardIndex < visible.length - 1) cardIndex += 1;
      else cardIndex = 0;
      flipped = false;
      draw();
    }));
  }

  if (decks.length) await openDeck(decks[0].id);
  else draw();
}

