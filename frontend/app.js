/* Memory Allocation Visualizer — frontend.
   The Python backend owns every piece of memory state; this file renders
   snapshots and animates the pointer walks. */

const $ = (id) => document.getElementById(id);

const els = {
  statusPill: $('statusPill'),
  statusText: $('statusText'),
  sessionId: $('sessionId'),
  heapSelect: $('heapSelect'),
  capSelect: $('capSelect'),
  valueInput: $('valueInput'),
  newSessionBtn: $('newSessionBtn'),
  stressBtn: $('stressBtn'),
  clearBtn: $('clearBtn'),

  arrayMemory: $('arrayMemory'),
  listMemory: $('listMemory'),
  arrayHint: $('arrayHint'),
  listHint: $('listHint'),
  arrayGauge: $('arrayGauge'),
  arrayGaugeLabel: $('arrayGaugeLabel'),
  listGauge: $('listGauge'),
  listGaugeLabel: $('listGaugeLabel'),
  arrayValues: $('arrayValues'),
  arrayCount: $('arrayCount'),
  listChain: $('listChain'),
  listCount: $('listCount'),
  arrayStats: $('arrayStats'),
  listStats: $('listStats'),
  arrayIndex: $('arrayIndex'),
  listIndex: $('listIndex'),
  raceIndex: $('raceIndex'),
  raceBtn: $('raceBtn'),
  raceOut: $('raceOut'),
  compareRows: $('compareRows'),
  logList: $('logList'),
  toasts: $('toasts'),
};

const HEAP_OPTIONS = [12, 16, 24, 32, 40];
const CAP_OPTIONS = [6, 8, 10, 12, 14, 16, 20];

const prevSignatures = { array: new Map(), list: new Map() };
let session = null;
let busy = false;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const hex = (i) => '0x' + Number(i).toString(16).padStart(2, '0');
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ------------------------------------------------------------------ api */
async function api(path, options = {}) {
  let res;
  try {
    res = await fetch('/api' + path, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    });
  } catch (err) {
    throw new Error('Cannot reach the Python backend — is uvicorn running?');
  }
  let data = null;
  try {
    data = await res.json();
  } catch (err) {
    data = null;
  }
  if (!res.ok) {
    const detail = data && data.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => d.msg || JSON.stringify(d)).join(', ')
      : detail || `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data;
}

/* -------------------------------------------------------------- chrome */
function setStatus(online, text) {
  els.statusPill.classList.toggle('online', online === true);
  els.statusPill.classList.toggle('offline', online === false);
  els.statusText.textContent = text;
}

function toast(message, kind = 'ok') {
  const node = document.createElement('div');
  node.className = 'toast' + (kind === 'err' ? ' err' : '');
  node.textContent = message;
  els.toasts.appendChild(node);
  while (els.toasts.children.length > 3) els.toasts.firstElementChild.remove();
  setTimeout(() => node.remove(), 4800);
}

function setBusy(value) {
  busy = value;
  document.querySelectorAll('.btn').forEach((b) => { b.disabled = value; });
}

/* ------------------------------------------------------------- selects */
function buildSelects() {
  els.heapSelect.innerHTML = HEAP_OPTIONS
    .map((n) => `<option value="${n}"${n === 24 ? ' selected' : ''}>${n} words</option>`)
    .join('');
  syncCapacityOptions();
  if ([...els.capSelect.options].some((o) => o.value === '12')) els.capSelect.value = '12';
  els.heapSelect.addEventListener('change', syncCapacityOptions);
}

function applyConfigToSelects(snapshot) {
  els.heapSelect.value = String(snapshot.heap_slots);
  syncCapacityOptions();
  els.capSelect.value = String(snapshot.array.stats.capacity);
}

function syncCapacityOptions() {
  const heap = Number(els.heapSelect.value);
  const current = Number(els.capSelect.value);
  const caps = CAP_OPTIONS.filter((c) => c <= heap);
  els.capSelect.innerHTML = caps.map((c) => `<option value="${c}">${c} words</option>`).join('');
  els.capSelect.value = caps.includes(current) ? String(current) : String(caps[caps.length - 1] ?? caps[0]);
}

/* -------------------------------------------------------------- render */
function render(snapshot) {
  session = snapshot;
  els.sessionId.textContent = snapshot.id;
  renderMemory('array', snapshot.array.slots);
  renderMemory('list', snapshot.list.slots);
  renderArray(snapshot);
  renderList(snapshot);
  renderStats(snapshot);
  renderCompare(snapshot);
  renderLog(snapshot.log);
}

function renderMemory(side, slots) {
  const wrap = side === 'array' ? els.arrayMemory : els.listMemory;
  const previous = prevSignatures[side];
  const next = new Map();

  wrap.innerHTML = slots.map((slot) => {
    const key = `${slot.state}|${slot.role}|${slot.value}`;
    const changed = previous.get(slot.index) !== key;
    next.set(slot.index, key);

    const classes = ['cell', slot.state];
    if (slot.role) classes.push(slot.role);
    if (changed && slot.state !== 'free') classes.push('pulse');

    let content = '·';
    if (slot.state === 'used' && slot.role === 'next') {
      content = slot.value === null ? 'NULL' : `→${hex(slot.value)}`;
    } else if (slot.state === 'used') {
      content = slot.value;
    } else if (slot.state === 'reserved') {
      content = 'rsv';
    }

    const roleName = slot.state === 'used'
      ? (slot.role === 'next' ? 'next pointer' : 'data')
      : slot.state;
    const title = `word ${hex(slot.index)} · ${roleName}${slot.value !== null && slot.value !== undefined ? ' · ' + slot.value : ''}`;

    return `<div class="${classes.join(' ')}" data-index="${slot.index}" title="${esc(title)}">
      <span class="addr">${hex(slot.index)}</span>
      <span class="val">${esc(content)}</span>
    </div>`;
  }).join('');

  prevSignatures[side] = next;
}

function renderArray(snapshot) {
  const { values, stats } = snapshot.array;
  const reservedEnd = Math.max(0, stats.block_words - 1);

  els.arrayValues.innerHTML = values.length
    ? values.map((v, i) => `<span class="value-chip" data-i="${i}"><i>[${i}]</i>${v}</span>`).join('')
    : '<span class="empty">empty — append an element</span>';
  els.arrayCount.textContent = `${values.length} / ${stats.capacity}`;
  els.arrayGauge.style.width = `${stats.capacity ? (values.length / stats.capacity) * 100 : 0}%`;
  els.arrayGaugeLabel.textContent = `${values.length} of ${stats.capacity} reserved words in use`;
  els.arrayHint.textContent = `block 0x00–${hex(reservedEnd)} (${stats.capacity} words) · ${stats.free_words} free after it`;
}

function renderList(snapshot) {
  const stats = snapshot.list.stats;
  const nodesByAddr = new Map(snapshot.list.nodes.map((n) => [n.addr, n]));
  const chain = snapshot.list.chain;

  if (!chain.length) {
    els.listChain.innerHTML = '<span class="empty">head → NULL — list is empty</span>';
  } else {
    const parts = ['<span class="head-tag">head</span>'];
    chain.forEach((addr) => {
      const node = nodesByAddr.get(addr);
      parts.push(`<span class="node" data-addr="${addr}"><b>${node.value}</b><i>${hex(addr)}</i></span>`);
      parts.push('<span class="arrow">→</span>');
    });
    parts.push('<span class="null">NULL</span>');
    els.listChain.innerHTML = parts.join('');
  }

  els.listCount.textContent = `${stats.elements}`;
  els.listGauge.style.width = `${stats.utilization_pct}%`;
  els.listGaugeLabel.textContent = `${stats.words_used}/${snapshot.heap_slots} words used · ${stats.elements} node(s)`;
  els.listHint.textContent = `largest free run: ${stats.largest_free_run} word(s) · ${stats.fragmentation_pct}% fragmented`;
}

function stat(label, value, suffix = '') {
  return `<div class="stat"><span>${label}</span><b>${value}${suffix ? `<small>${suffix}</small>` : ''}</b></div>`;
}

function renderStats(snapshot) {
  const a = snapshot.array.stats;
  const l = snapshot.list.stats;

  els.arrayStats.innerHTML = [
    stat('Elements', `${a.elements}<small>/${a.capacity}</small>`),
    stat('Words used', a.words_used, 'words'),
    stat('Block reserved', a.block_words, 'words'),
    stat('Internal waste', a.internal_waste, 'unused'),
    stat('Free heap', a.free_words, 'words'),
    stat('Random read', 1, 'hop'),
    stat('Refused ops', a.failures, ''),
  ].join('');

  els.listStats.innerHTML = [
    stat('Nodes', l.elements, ''),
    stat('Words used', l.words_used, 'words'),
    stat('Pointer overhead', l.overhead_words, 'words'),
    stat('Free heap', l.free_words, 'words'),
    stat('Largest free run', l.largest_free_run, 'words'),
    stat('Fragmentation', `${l.fragmentation_pct}%`, ''),
    stat('Avg read', l.avg_hops, 'hops'),
    stat('Refused ops', l.failures, ''),
  ].join('');
}

function renderCompare(snapshot) {
  const a = snapshot.array.stats;
  const l = snapshot.list.stats;

  const rows = [
    { label: 'Elements stored', a: a.elements, b: l.elements, goal: 'max' },
    { label: 'Words in use', a: a.words_used, b: l.words_used, goal: 'min' },
    { label: 'Overhead words', a: a.overhead_words, b: l.overhead_words, goal: 'min' },
    { label: 'Free words left', a: a.free_words, b: l.free_words, goal: 'max' },
    { label: 'Largest free block', a: a.largest_free_run, b: l.largest_free_run, goal: 'max' },
    { label: 'Avg random-access hops', a: a.avg_hops, b: l.avg_hops, goal: 'min' },
  ];

  els.compareRows.innerHTML = rows.map((row) => {
    const max = Math.max(row.a, row.b, 1);
    const best = row.a === row.b ? null : (row.goal === 'min' ? (row.a < row.b ? 'a' : 'b') : (row.a > row.b ? 'a' : 'b'));
    return `<div class="crow${best === 'a' ? ' best-a' : best === 'b' ? ' best-b' : ''}">
      <span class="label">${row.label}</span>
      <div class="bars">
        <div class="bar-track"><i class="a" style="width:${(row.a / max) * 100}%"></i><span class="v">${row.a}</span></div>
        <div class="bar-track"><i class="b" style="width:${(row.b / max) * 100}%"></i><span class="v">${row.b}</span></div>
      </div>
    </div>`;
  }).join('');
}

function renderLog(log) {
  if (!log.length) {
    els.logList.innerHTML = '<li class="empty">No actions yet.</li>';
    return;
  }
  els.logList.innerHTML = [...log].reverse().map((entry) => `<li class="${entry.side}${entry.ok ? '' : ' failed'}">
      <span class="side">${entry.ok ? entry.side : 'refused'}</span>
      <span>${esc(entry.text)}</span>
    </li>`).join('');
}

/* ------------------------------------------------------------- actions */
async function runAction(side, action) {
  if (!session || busy) return;
  const indexEl = side === 'array' ? els.arrayIndex : els.listIndex;
  const index = indexEl.value === '' ? null : Number(indexEl.value);
  const value = els.valueInput.value === '' ? null : Number(els.valueInput.value);

  setBusy(true);
  try {
    const snapshot = await api(`/sessions/${session.id}/action`, {
      method: 'POST',
      body: JSON.stringify({ side, action, index, value }),
    });
    els.valueInput.value = '';
    render(snapshot);
    const last = snapshot.log[snapshot.log.length - 1];
    if (last) toast(last.text, 'ok');
  } catch (err) {
    toast(err.message, 'err');
    if (session) render(await api(`/sessions/${session.id}`).catch(() => session));
  } finally {
    setBusy(false);
  }
}

async function runStress() {
  if (!session || busy) return;
  setBusy(true);
  try {
    const snapshot = await api(`/sessions/${session.id}/stress`, {
      method: 'POST',
      body: JSON.stringify({ ops: 10 }),
    });
    render(snapshot);
    const last = snapshot.log[snapshot.log.length - 1];
    toast(last ? last.text : 'Random workload done.', 'ok');
  } catch (err) {
    toast(err.message, 'err');
  } finally {
    setBusy(false);
  }
}

async function clearBoth() {
  if (!session || busy) return;
  setBusy(true);
  try {
    const snapshot = await api(`/sessions/${session.id}/action`, {
      method: 'POST',
      body: JSON.stringify({ side: 'system', action: 'clear' }),
    });
    render(snapshot);
    toast('Both heaps cleared — every word is free again.', 'ok');
  } catch (err) {
    toast(err.message, 'err');
  } finally {
    setBusy(false);
  }
}

async function newSession() {
  if (busy) return;
  setBusy(true);
  try {
    const snapshot = await api('/sessions', {
      method: 'POST',
      body: JSON.stringify({
        heap_slots: Number(els.heapSelect.value),
        array_capacity: Number(els.capSelect.value),
        warm_start: true,
      }),
    });
    prevSignatures.array.clear();
    prevSignatures.list.clear();
    render(snapshot);
    applyConfigToSelects(snapshot);
    toast(`New simulation: ${snapshot.heap_slots}-word heaps, ${snapshot.array.stats.capacity}-word array block.`, 'ok');
  } catch (err) {
    toast(err.message, 'err');
  } finally {
    setBusy(false);
  }
}

/* ---------------------------------------------------------------- race */
function raceItem(side, result) {
  const label = side === 'array' ? 'Array · base + index' : 'Linked list · follow next';
  if (result.error) {
    return `<div class="race-item ${side}"><h4>${label}</h4><p class="bad">${esc(result.error)}</p></div>`;
  }
  return `<div class="race-item ${side}">
    <h4>${label}</h4>
    <div class="race-big"><b>${result.steps}</b><span>${result.steps === 1 ? 'hop' : 'hops'}</span></div>
    <p class="race-value">read <b>${result.value}</b> at index ${result.index}</p>
    <p>${esc(result.detail)}</p>
  </div>`;
}

function renderRace(a, l) {
  const parts = [raceItem('array', a), raceItem('list', l)];

  if (!a.error && !l.error) {
    const diff = l.steps - a.steps;
    if (diff > 0) {
      parts.push(`<div class="verdict"><span class="win-badge">array wins</span>
        <span>One address calculation vs <b>${l.steps}</b> dependent loads — the array saves <b>${diff}</b> hop${diff === 1 ? '' : 's'}.</span></div>`);
    } else if (diff < 0) {
      parts.push(`<div class="verdict list-win"><span class="win-badge">list wins</span>
        <span>Index ${a.index} was reachable faster through the chain — unusual, but possible for tiny indexes.</span></div>`);
    } else {
      parts.push(`<div class="verdict"><span class="win-badge">tie</span>
        <span>Both needed <b>${a.steps}</b> hop${a.steps === 1 ? '' : 's'} to reach index ${a.index}.</span></div>`);
    }
  }
  els.raceOut.innerHTML = parts.join('');
}

async function fetchAccess(side, index) {
  try {
    return await api(`/sessions/${session.id}/access`, {
      method: 'POST',
      body: JSON.stringify({ side, index }),
    });
  } catch (err) {
    return { error: err.message, side };
  }
}

async function flashCell(side, index, hold = 650) {
  const wrap = side === 'array' ? els.arrayMemory : els.listMemory;
  const cell = wrap.querySelector(`.cell[data-index="${index}"]`);
  if (cell) {
    cell.classList.add('hop');
    setTimeout(() => cell.classList.remove('hop'), hold);
  }
  const chip = els.listChain.querySelector(`.node[data-addr="${index}"]`);
  if (chip) {
    chip.classList.add('hop');
    setTimeout(() => chip.classList.remove('hop'), hold);
  }
}

async function animateRace(a, l) {
  if (!a.error) {
    await sleep(80);
    await flashCell('array', a.addresses[0], 800);
  }
  if (!l.error) {
    await sleep(120);
    for (const addr of l.addresses) {
      await flashCell('list', addr, 520);
      await sleep(200);
    }
  }
}

async function runRace() {
  if (!session || busy) return;
  const index = Number(els.raceIndex.value);
  if (!Number.isInteger(index) || index < 0) {
    toast('Race index must be a whole number, 0 or greater.', 'err');
    return;
  }
  setBusy(true);
  try {
    const [a, l] = await Promise.all([fetchAccess('array', index), fetchAccess('list', index)]);
    renderRace(a, l);
    setBusy(false);
    await animateRace(a, l);
  } catch (err) {
    toast(err.message, 'err');
    setBusy(false);
  }
}

/* ---------------------------------------------------------------- wire */
function wireEvents() {
  document.querySelectorAll('.controls .btn[data-action]').forEach((btn) => {
    btn.addEventListener('click', () => runAction(btn.dataset.side, btn.dataset.action));
  });
  els.newSessionBtn.addEventListener('click', newSession);
  els.stressBtn.addEventListener('click', runStress);
  els.clearBtn.addEventListener('click', clearBoth);
  els.raceBtn.addEventListener('click', runRace);
  els.raceIndex.addEventListener('keydown', (e) => { if (e.key === 'Enter') runRace(); });
}

/* ----------------------------------------------------------------- init */
async function init() {
  buildSelects();
  wireEvents();
  setBusy(true);
  try {
    const health = await api('/health');
    setStatus(true, `${health.detail} · v1.0`);
    const snapshot = await api('/sessions', {
      method: 'POST',
      body: JSON.stringify({ heap_slots: 24, array_capacity: 12, warm_start: true }),
    });
    render(snapshot);
    applyConfigToSelects(snapshot);
  } catch (err) {
    setStatus(false, 'backend offline');
    toast(err.message, 'err');
    els.logList.innerHTML = `<li class="empty">Start the backend with:<br><code>cd backend &amp;&amp; uvicorn main:app --port 3000</code></li>`;
  } finally {
    setBusy(false);
  }
}

init();
