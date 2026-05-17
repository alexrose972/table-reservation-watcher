/* ── State ─────────────────────────────────────────────── */
let dateCount = 0;
const MAX_DATES = 3;

/* ── Init ──────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  addDateRow();  // start with one row

  document.getElementById('add-date-btn').addEventListener('click', addDateRow);
  document.getElementById('add-form').addEventListener('submit', handleSubmit);
  document.getElementById('lookup-btn').addEventListener('click', () => {
    const email = document.getElementById('lookup-email').value.trim();
    if (email) loadWatches(`/api/watches?email=${encodeURIComponent(email)}`);
  });
  document.getElementById('view-all-btn').addEventListener('click', () => {
    loadWatches('/api/watches/all');
  });
  document.getElementById('lookup-email').addEventListener('keydown', e => {
    if (e.key === 'Enter') document.getElementById('lookup-btn').click();
  });
});

/* ── Date rows ─────────────────────────────────────────── */
function addDateRow() {
  if (dateCount >= MAX_DATES) return;
  const idx = dateCount++;
  const today = new Date().toISOString().split('T')[0];

  const row = document.createElement('div');
  row.className = 'date-row';
  row.dataset.idx = idx;
  row.innerHTML = `
    <input class="input input-date" type="date" name="d_date_${idx}" min="${today}" required>
    <span class="sep">FROM</span>
    <input class="input input-time" type="time" name="d_from_${idx}" required>
    <span class="sep">TO</span>
    <input class="input input-time" type="time" name="d_to_${idx}" required>
    ${idx > 0 ? `<button type="button" class="btn-remove" onclick="removeDateRow(this)">×</button>` : ''}
  `;
  document.getElementById('dates-list').appendChild(row);

  if (dateCount >= MAX_DATES) {
    document.getElementById('add-date-btn').classList.add('hidden');
  }
}

function removeDateRow(btn) {
  btn.closest('.date-row').remove();
  dateCount--;
  document.getElementById('add-date-btn').classList.remove('hidden');
}

/* ── Submit ────────────────────────────────────────────── */
async function handleSubmit(e) {
  e.preventDefault();
  const form = e.target;
  const btn  = document.getElementById('submit-btn');
  showMsg('', '');

  const dates = [];
  document.querySelectorAll('#dates-list .date-row').forEach(row => {
    const i = row.dataset.idx;
    const date       = form.querySelector(`[name="d_date_${i}"]`)?.value;
    const time_start = form.querySelector(`[name="d_from_${i}"]`)?.value;
    const time_end   = form.querySelector(`[name="d_to_${i}"]`)?.value;
    if (date && time_start && time_end) dates.push({ date, time_start, time_end });
  });

  if (!dates.length) return showMsg('error', 'Add at least one date.');

  const payload = {
    restaurant_name: form.restaurant_name.value.trim(),
    url:             form.url.value.trim(),
    party_size:      parseInt(form.party_size.value),
    email:           form.email.value.trim(),
    dates,
  };

  btn.disabled    = true;
  btn.textContent = 'ADDING…';

  try {
    const res  = await fetch('/api/watches', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(payload),
    });
    const data = await res.json();

    if (res.ok) {
      showMsg('success', `Watch added for ${esc(payload.restaurant_name)}. We'll email ${esc(payload.email)} when a slot opens.`);
      form.reset();
      document.getElementById('dates-list').innerHTML = '';
      dateCount = 0;
      addDateRow();

      document.getElementById('lookup-email').value = payload.email;
      loadWatches(`/api/watches?email=${encodeURIComponent(payload.email)}`);
    } else {
      showMsg('error', data.detail || 'Something went wrong — please try again.');
    }
  } catch {
    showMsg('error', 'Network error — please try again.');
  } finally {
    btn.disabled    = false;
    btn.textContent = 'START WATCHING';
  }
}

/* ── Load watches ──────────────────────────────────────── */
async function loadWatches(url) {
  const list = document.getElementById('watches-list');
  list.innerHTML = '<div class="empty">LOADING…</div>';
  try {
    const res    = await fetch(url);
    const watches = await res.json();
    if (!res.ok) throw new Error();
    list.innerHTML = watches.length
      ? watches.map(renderCard).join('')
      : '<div class="empty">NO WATCHES FOUND</div>';
  } catch {
    list.innerHTML = '<div class="empty">COULD NOT LOAD WATCHES</div>';
  }
}

/* ── Render card ───────────────────────────────────────── */
function renderCard(w) {
  const expired = ['expired', 'found'].includes(w.status);
  const cls     = expired ? 'watch-card expired' : `watch-card ${w.status}`;

  const imgHtml = w.image_url
    ? `<img src="${esc(w.image_url)}" alt="${esc(w.restaurant_name)}"
            onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'card-img-placeholder',textContent:'${esc(w.restaurant_name[0])}'}))">`
    : `<div class="card-img-placeholder">${esc(w.restaurant_name[0] || '?')}</div>`;

  const pillMap = { pending:'CONNECTING', active:'WATCHING', found:'FOUND', expired:'EXPIRED', error:'ERROR' };
  const pill    = `<span class="pill pill-${w.status}">${pillMap[w.status] || w.status.toUpperCase()}</span>`;

  const datesHtml = w.dates.map(d => `
    <div class="card-date">
      <span class="card-date-label">${fmtDate(d.date)}</span>
      <span class="card-date-time">${d.time_start} — ${d.time_end}</span>
    </div>`).join('');

  const foundHtml = (w.found_slots && Object.keys(w.found_slots).length)
    ? `<div class="found-banner"><strong>AVAILABLE —</strong> ${fmtFound(w.found_slots)}</div>` : '';

  return `
    <div class="${cls}">
      <div class="card-img">${imgHtml}</div>
      <div class="card-body">
        <div class="card-top">
          <div class="card-name">${esc(w.restaurant_name)}</div>
          ${pill}
        </div>
        <div class="card-meta">${w.party_size} ${w.party_size === 1 ? 'guest' : 'guests'}</div>
        <div class="card-dates">${datesHtml}</div>
        ${foundHtml}
      </div>
      <button class="card-del" onclick="deleteWatch('${w.id}','${esc(w.email)}')" title="Remove">×</button>
    </div>`;
}

/* ── Delete ────────────────────────────────────────────── */
async function deleteWatch(id, email) {
  if (!confirm('Remove this watch?')) return;
  try {
    await fetch(`/api/watches/${id}?email=${encodeURIComponent(email)}`, { method: 'DELETE' });
    loadWatches(`/api/watches?email=${encodeURIComponent(email)}`);
  } catch { /* silent */ }
}

/* ── Helpers ───────────────────────────────────────────── */
function fmtDate(s) {
  try {
    return new Date(s + 'T12:00:00').toLocaleDateString('en-US', { weekday:'short', month:'short', day:'numeric' });
  } catch { return s; }
}

function fmtFound(slots) {
  return Object.entries(slots)
    .map(([d, ts]) => `${fmtDate(d)}: ${ts.join(', ')}`)
    .join(' · ');
}

function esc(s) {
  return String(s)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function showMsg(type, text) {
  const el = document.getElementById('form-msg');
  if (!type) { el.classList.add('hidden'); return; }
  el.className  = `form-msg ${type}`;
  el.textContent = text;
  el.classList.remove('hidden');
}
