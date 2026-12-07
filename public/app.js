'use strict';

/* =====================================================================
   Order Receiving Tracker: frontend
   Sections: helpers · icons · theme · shell · dialogs/drawer · api
             · login · dashboard · orders · upload · order detail · boot
   ===================================================================== */

// ---------- helpers ----------
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = (n) => Number(n || 0).toLocaleString();
const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
const todayStr = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
function fmtDate(s) {
  if (!s) return '—';
  const str = String(s);
  const d = str.length === 10 ? new Date(+str.slice(0, 4), +str.slice(5, 7) - 1, +str.slice(8, 10)) : new Date(str.replace(' ', 'T') + 'Z');
  return Number.isNaN(d.getTime()) ? esc(str.slice(0, 10)) : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}
// Company logo: one image for light surfaces (dark lettering) and one for dark surfaces (white lettering); CSS picks by theme.
const xlogo = (cls = '') => `<span class="xlogo ${cls}"><img class="on-light" src="/logo-light-bg.png" alt="X TEL"><img class="on-dark" src="/logo-dark-bg.png" alt="" aria-hidden="true"></span>`;
// How long an order has been waiting, counted in calendar days from the day it was ordered (uploaded).
function ageChip(s) {
  if (!s) return '';
  const str = String(s);
  const d = new Date(str.length === 10 ? str + 'T00:00:00' : str.replace(' ', 'T') + 'Z');
  if (Number.isNaN(d.getTime())) return '';
  const midnight = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.max(0, Math.round((midnight(new Date()) - midnight(d)) / 86400000));
  const tone = days >= 14 ? 'old' : days >= 7 ? 'aging' : '';
  return `<span class="age ${tone}" data-tip="Days since this order was placed">${days === 0 ? 'Ordered today' : `Ordered ${num(days)} day${days === 1 ? '' : 's'} ago`}</span>`;
}
const initials = (n) => String(n || '?').trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

// ---------- icons (inline SVG, stroke style) ----------
const ICONS = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  orders: '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M3.3 7.5L12 12.5l8.7-5"/><path d="M12 22V12.5"/>',
  upload: '<path d="M12 15V4"/><path d="M7 9l5-5 5 5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
  half: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  plus: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  note: '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
  logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3"/><path d="M10 8l-4 4 4 4"/><path d="M6 12h10"/>',
  download: '<path d="M12 4v11"/><path d="M7 11l5 5 5-5"/><path d="M4 19h16"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6"/>',
  alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17.5v.01"/>',
  chevron: '<path d="M9 6l6 6-6 6"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  inbox: '<path d="M3 13l3-8h12l3 8"/><path d="M3 13v6h18v-6h-5l-1 2h-6l-1-2z"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  truck: '<path d="M3 6h11v10H3z"/><path d="M14 9h4l3 3v4h-7z"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
  list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
};
const ic = (n, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ''}</svg>`;

// Status = icon + label + colour, so meaning never depends on colour alone.
const STATUS = {
  fulfilled: { label: 'Fulfilled', icon: 'check', color: 'var(--fulfilled)' },
  partial: { label: 'Partially received', icon: 'half', color: 'var(--partial)' },
  pending: { label: 'Pending', icon: 'clock', color: 'var(--pending)' },
  excess: { label: 'Excess', icon: 'plus', color: 'var(--excess)' },
};
const STATUS_ORDER = ['fulfilled', 'partial', 'pending', 'excess'];
const pill = (s) => `<span class="pill" style="--c:${STATUS[s].color}">${ic(STATUS[s].icon)}${STATUS[s].label}</span>`;
const meter = (received, ordered) => {
  const p = Math.min(pct(received, ordered), 100);
  return `<div class="meter ${received >= ordered ? 'done' : ''}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${p}"><i style="width:${p}%"></i></div>`;
};

// ---------- theme ----------
const root = document.documentElement;
const effectiveTheme = () => root.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
function renderThemeButtons() {
  const dark = effectiveTheme() === 'dark';
  $('#themeBtn').innerHTML = `${ic(dark ? 'sun' : 'moon')}${dark ? 'Light' : 'Dark'}`;
  $('#themeBtn2').innerHTML = ic(dark ? 'sun' : 'moon');
  $('#logoutBtn').innerHTML = `${ic('logout')}Log out`;
  $('#logoutBtn2').innerHTML = ic('logout');
}
function toggleTheme() {
  const next = effectiveTheme() === 'dark' ? 'light' : 'dark';
  root.dataset.theme = next;
  try { localStorage.setItem('theme', next); } catch { /* private mode */ }
  renderThemeButtons();
}

// ---------- toast & tooltip ----------
function toast(msg, isErr) {
  const t = $('#toast');
  t.innerHTML = `${ic(isErr ? 'alert' : 'check')}<span>${esc(msg)}</span>`;
  t.className = 'show' + (isErr ? ' err' : '');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.className = ''), 3800);
}
const tip = $('#tip');
function showTip(el) {
  tip.textContent = el.dataset.tip;
  tip.classList.add('show');
  const r = el.getBoundingClientRect();
  const w = tip.offsetWidth;
  tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + 'px';
  tip.style.top = Math.max(8, r.top - tip.offsetHeight - 8) + 'px';
}
document.addEventListener('mouseover', (e) => { const t = e.target.closest?.('[data-tip]'); if (t) showTip(t); });
document.addEventListener('mouseout', (e) => { if (e.target.closest?.('[data-tip]')) tip.classList.remove('show'); });
document.addEventListener('focusin', (e) => { const t = e.target.closest?.('[data-tip]'); if (t) showTip(t); });
document.addEventListener('focusout', () => tip.classList.remove('show'));

// ---------- confirm dialog & drawer ----------
function confirmDialog({ title, message, confirmText = 'Confirm', danger = false }) {
  return new Promise((resolve) => {
    const d = $('#dlg');
    d.innerHTML = `<form method="dialog" class="dlg-in">
      <h2>${esc(title)}</h2><p class="muted">${esc(message)}</p>
      <div class="dlg-actions"><button class="btn" value="cancel">Cancel</button>
      <button class="btn primary ${danger ? 'danger-solid' : ''}" value="ok" autofocus>${esc(confirmText)}</button></div></form>`;
    d.returnValue = '';
    d.onclose = () => resolve(d.returnValue === 'ok');
    d.showModal();
  });
}

// Asks for one line of text. Resolves with the text, or null if cancelled.
function promptDialog({ title, label, value = '', confirmText = 'Save', maxLength = 80 }) {
  return new Promise((resolve) => {
    const d = $('#dlg');
    d.innerHTML = `<form method="dialog" class="dlg-in">
      <h2>${esc(title)}</h2>
      <label class="field" for="dlgInput" style="margin-top:6px">${esc(label)}</label>
      <input id="dlgInput" name="v" value="${esc(value)}" maxlength="${maxLength}" required autocomplete="off">
      <div class="dlg-actions"><button class="btn" value="cancel" formnovalidate>Cancel</button>
      <button class="btn primary" value="ok">${esc(confirmText)}</button></div></form>`;
    d.returnValue = '';
    d.onclose = () => resolve(d.returnValue === 'ok' ? d.querySelector('#dlgInput').value.trim() : null);
    d.showModal();
    const inp = d.querySelector('#dlgInput'); inp.focus(); inp.select();
  });
}

let lastFocus = null;
let onDrawerClose = null;
function openDrawer(html, onClose) {
  const d = $('#drawer');
  if (d.hidden) lastFocus = document.activeElement;
  onDrawerClose = onClose || null;
  d.innerHTML = html;
  d.hidden = false;
  $('#scrim').hidden = false;
  document.body.style.overflow = 'hidden';
}
function closeDrawer() {
  if ($('#drawer').hidden) return;
  $('#drawer').hidden = true;
  $('#scrim').hidden = true;
  document.body.style.overflow = '';
  const cb = onDrawerClose; onDrawerClose = null;
  if (cb) cb();
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
}
$('#scrim').addEventListener('click', closeDrawer);
document.addEventListener('keydown', (e) => {
  const drawer = $('#drawer');
  if (drawer.hidden || $('#dlg').open) return;
  if (e.key === 'Escape') return closeDrawer();
  if (e.key === 'Tab') { // keep focus inside the panel
    const f = $$('button, input, textarea, select, a[href]', drawer).filter((x) => !x.disabled && x.offsetParent !== null);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
});

// ---------- api ----------
let me = null;
async function api(path, opts = {}) {
  const init = { method: opts.method || 'GET', headers: {} };
  if (opts.json !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.json); }
  if (opts.form) init.body = opts.form;
  const res = await fetch('/api' + path, init);
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON */ }
  if (res.status === 401 && path !== '/login') { me = null; showLogin(); throw Object.assign(new Error('Please log in'), { handled: true }); }
  if (!res.ok) throw Object.assign(new Error(data?.error || 'Request failed'), { status: res.status, data });
  return data;
}
const fail = (e) => { if (!e.handled) toast(e.message, true); };
const guard = (fn) => async (...a) => { try { await fn(...a); } catch (e) { fail(e); } };

// Asks first, then deletes. Resolves true only if the order was actually deleted.
async function deleteOrderFlow({ id, order_no, lines, received }) {
  const ok = await confirmDialog({
    title: `Delete ${order_no}?`,
    message: `This removes the order (${num(lines)} line${lines === 1 ? '' : 's'}, ${num(received)} unit${received === 1 ? '' : 's'} already received) from the dashboard, the orders list and reports. It cannot be undone from the app.`,
    confirmText: 'Delete order', danger: true,
  });
  if (!ok) return false;
  await api(`/orders/${id}`, { method: 'DELETE' });
  toast(`${order_no} deleted`);
  return true;
}

// ---------- shell & routing ----------
const view = $('#view');
let navToken = 0; // guards against a slow page overwriting a newer one

function renderNav(active) {
  const items = [
    { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' },
    { id: 'orders', label: 'Orders', icon: 'orders' },
    ...(me.role === 'orderer' ? [{ id: 'upload', label: 'Upload order', icon: 'upload' }] : []),
  ];
  const html = items.map((i) => `<a href="#/${i.id}" ${i.id === active ? 'aria-current="page"' : ''}>${ic(i.icon)}<span>${i.label}</span></a>`).join('');
  $('#nav').innerHTML = html;
  $('#tabbar').innerHTML = html;
}

function showLogin() {
  $('#shell').hidden = true;
  closeDrawer();
  const el = $('#login');
  el.hidden = false;
  el.innerHTML = `
    <section class="login-art" aria-hidden="true">
      <div class="brand"><span class="logo"></span><span>Order Receiving</span></div>
      <div>
        <h2>Know exactly what has arrived, and what hasn't.</h2>
        <p>Upload an order sheet, let the store confirm each delivery, and see pending, partial and fulfilled items in one place.</p>
        <ul>
          <li>${ic('upload')} Upload orders from Excel</li>
          <li>${ic('truck')} Record full or partial deliveries with dates</li>
          <li>${ic('note')} Leave notes and feedback on any line</li>
        </ul>
      </div>
      <small>Order Receiving Tracker</small>
    </section>
    <section class="login-form-wrap">
      <form class="login-form" id="loginForm" novalidate>
        <h1>Welcome back</h1>
        <p class="muted">Log in to continue.</p>
        <label class="field" for="email">Email</label>
        <input id="email" type="email" autocomplete="username" autocapitalize="none" required>
        <label class="field" for="password">Password</label>
        <input id="password" type="password" autocomplete="current-password" required>
        <div class="form-error" id="loginErr" role="alert" hidden></div>
        <p style="margin-top:20px"><button class="btn primary block" id="loginBtn" type="submit">Log in</button></p>
      </form>
    </section>`;
  $('#email').focus();
  $('#loginForm').onsubmit = async (e) => {
    e.preventDefault();
    const box = $('#loginErr'), btn = $('#loginBtn');
    if (!$('#email').value || !$('#password').value) { box.innerHTML = `${ic('alert')}<span>Enter your email and password.</span>`; box.hidden = false; return; }
    btn.disabled = true; btn.textContent = 'Logging in…'; box.hidden = true;
    try {
      me = await api('/login', { method: 'POST', json: { email: $('#email').value, password: $('#password').value } });
      start();
    } catch (err) {
      box.innerHTML = `${ic('alert')}<span>${esc(err.message)}</span>`; box.hidden = false;
      btn.disabled = false; btn.textContent = 'Log in';
    }
  };
}

function start() {
  $('#login').hidden = true;
  $('#login').innerHTML = '';
  $('#shell').hidden = false;
  $('#avatar').textContent = initials(me.name);
  $('#uname').textContent = me.name;
  $('#urole').textContent = me.role === 'store' ? 'Store' : 'Orderer';
  renderThemeButtons();
  if (!location.hash || location.hash === '#/') location.hash = me.role === 'store' ? '#/orders' : '#/dashboard';
  route();
}

async function logout() {
  try { await api('/logout', { method: 'POST' }); } catch { /* ignore */ }
  me = null; location.hash = ''; showLogin();
}
$('#themeBtn').onclick = $('#themeBtn2').onclick = toggleTheme;
$('#logoutBtn').onclick = $('#logoutBtn2').onclick = logout;
window.addEventListener('hashchange', () => { if (me) route(); });

function route() {
  closeDrawer();
  const [page, id] = location.hash.replace(/^#\/?/, '').split('/');
  const token = ++navToken;
  const go = (active, fn) => { renderNav(active); document.title = ({ dashboard: 'Dashboard', orders: 'Orders', upload: 'Upload order' }[active] || 'Order') + ' · Receiving'; fn(token); window.scrollTo(0, 0); };
  if (page === 'dashboard') return go('dashboard', viewDashboard);
  if (page === 'orders') return go('orders', viewOrders);
  if (page === 'upload' && me.role === 'orderer') return go('upload', viewUpload);
  if (page === 'order' && /^\d+$/.test(id)) return go('orders', (t) => viewOrder(Number(id), t));
  location.hash = '#/dashboard';
}

const skeleton = (h = 120) => `<div class="skeleton" style="height:${h}px;margin-bottom:16px"></div>`;
const empty = (icon, title, text, action = '') => `<div class="empty"><div class="big">${ic(icon)}</div><h3>${esc(title)}</h3><p>${esc(text)}</p>${action ? `<p style="margin-top:14px">${action}</p>` : ''}</div>`;

// ---------- segmented bar (status split of lines) ----------
function segBar(counts, unit = 'items') {
  const total = STATUS_ORDER.reduce((s, k) => s + (counts[k] || 0), 0);
  if (!total) return '<p class="muted small">No items yet.</p>';
  const parts = STATUS_ORDER.filter((k) => counts[k] > 0);
  const label = parts.map((k) => `${STATUS[k].label} ${counts[k]}`).join(', ');
  return `
    <div class="seg" role="img" aria-label="${esc(`${total} ${unit}: ${label}`)}">
      ${parts.map((k) => {
        const p = pct(counts[k], total);
        return `<div class="seg-part ${k}" tabindex="0" style="flex:${counts[k]};background:${STATUS[k].color}" data-tip="${esc(`${STATUS[k].label}: ${counts[k]} of ${total} ${unit} (${p}%)`)}">${p >= 12 ? p + '%' : ''}</div>`;
      }).join('')}
    </div>
    <div class="legend">${parts.map((k) => `<span><i style="--c:${STATUS[k].color}"></i>${STATUS[k].label}</span>`).join('')}</div>
    <table class="sr-only"><caption>${esc(unit)} by status</caption><thead><tr><th>Status</th><th>Count</th></tr></thead>
      <tbody>${parts.map((k) => `<tr><td>${STATUS[k].label}</td><td>${counts[k]}</td></tr>`).join('')}</tbody></table>`;
}

// ---------- dashboard ----------
async function viewDashboard(token) {
  view.innerHTML = `<div class="page-head"><div><h1>Dashboard</h1></div></div>${skeleton(190)}${skeleton(260)}`;
  let d, orders;
  try { [d, orders] = await Promise.all([api('/dashboard'), api('/orders')]); } catch (e) { return fail(e); }
  if (token !== navToken) return;
  const hr = new Date().getHours();
  const greet = hr < 12 ? 'Good morning' : hr < 18 ? 'Good afternoon' : 'Good evening';
  const counts = { fulfilled: d.fulfilled, partial: d.partial, pending: d.pending, excess: d.excess };
  const tile = (label, n, sub, color) => `<div class="tile"><div class="l">${color ? `<i class="dot" style="--c:${color}"></i>` : ''}${label}</div><div class="n">${num(n)}</div><div class="s">${sub}</div></div>`;
  const items = d.pendingItems;
  // Group the lines that are still to arrive by order (newest order first), joined with each order's own details.
  const orderById = new Map(orders.map((o) => [o.id, o]));
  const groups = [];
  for (const l of items) {
    let g = groups.find((x) => x.id === l.order_id);
    if (!g) { g = { id: l.order_id, no: l.order_no, order: orderById.get(l.order_id), lines: [] }; groups.push(g); }
    g.lines.push(l);
  }
  groups.sort((a, b) => b.id - a.id);
  view.innerHTML = `
    <div class="page-head"><div><h1>${greet}, ${esc(me.name.split(' ')[0])}</h1>
      <p class="sub">${d.pending + d.partial ? `${num(d.pending + d.partial)} item${d.pending + d.partial === 1 ? '' : 's'} still waiting on a delivery.` : (d.lines ? 'Everything ordered has arrived.' : 'No orders yet.')}</p></div>
      ${me.role === 'orderer' ? `<a class="btn primary" href="#/upload">${ic('upload')}Upload order</a>` : `<a class="btn primary" href="#/orders">${ic('truck')}Receive deliveries</a>`}</div>

    <div class="grid dash-top">
      <section class="card card-pad" aria-labelledby="h-prog">
        <h2 id="h-prog" class="muted" style="font-size:13.5px;font-weight:600">Units received</h2>
        <div class="hero" style="margin-top:8px">${d.percent}%<small> &nbsp;${num(d.unitsReceived)} of ${num(d.unitsOrdered)} units</small></div>
        <p class="small muted" style="margin:14px 0 6px">Order items by status</p>
        ${segBar(counts, 'items')}
        ${d.excess ? `<div class="callout info" style="margin-bottom:0">${ic('plus')}<span>${d.excess} item${d.excess === 1 ? '' : 's'} received more than ordered.</span></div>` : ''}
      </section>
      <div class="tiles">
        ${tile('Orders', d.orders, `${d.ordersFulfilled} fully received`)}
        ${tile('Order Items', d.lines, 'across all orders')}
        ${tile('Pending orders', d.ordersPending, 'nothing received yet', 'var(--pending)')}
        ${tile('Partially received orders', d.ordersPartial, 'some items received', 'var(--partial)')}
      </div>
    </div>

    <section class="card" style="margin-bottom:16px">
      <div class="card-head"><h2>Still to arrive <span class="muted" style="font-weight:500">(${num(items.length)} item${items.length === 1 ? '' : 's'} in ${num(groups.length)} order${groups.length === 1 ? '' : 's'})</span></h2>
        ${groups.length ? '<span class="small muted">Select an order to see what is inside</span>' : ''}</div>
      ${groups.length ? `<div class="grp-list">${groups.map((g) => {
        const units = g.lines.reduce((s, l) => s + l.pending, 0);
        const o = g.order;
        return `<details class="grp">
          <summary>
            <span class="grp-chev">${ic('chevron')}</span>
            <span class="grp-main"><span class="cell-title">${esc(g.no)}</span><span class="cell-sub">${o ? esc(o.file_name) + ' · ' + fmtDate(o.uploaded_at) : ''}</span></span>
            <span class="grp-stat"><strong>${num(g.lines.length)}</strong> item${g.lines.length === 1 ? '' : 's'} · <strong>${num(units)}</strong> unit${units === 1 ? '' : 's'} to come</span>
            ${o ? `<span class="grp-side">${ageChip(o.uploaded_at)}<span class="grp-meter">${meter(o.received, o.ordered)}<span class="cell-sub">${o.percent}% received</span></span></span>` : ''}
          </summary>
          <div class="grp-body">
            <div class="table-wrap cards"><table>
              <thead><tr><th>Item</th><th>Model</th><th>Color</th><th class="num">Ordered</th><th class="num">Received</th><th class="num">Pending</th><th>Status</th></tr></thead>
              <tbody>${g.lines.map((l) => `<tr class="row" tabindex="0" data-order="${g.id}">
                <td class="main"><span class="cell-title">${esc(l.item)}</span>${l.note ? ` <span class="note-flag" data-tip="${esc(l.note)}">${ic('note')}</span>` : ''}</td>
                <td data-l="Model">${esc(l.model) || '—'}</td><td data-l="Color">${esc(l.color) || '—'}</td>
                <td class="num" data-l="Ordered">${num(l.ordered_qty)}</td><td class="num" data-l="Received">${num(l.received)}</td>
                <td class="num" data-l="Pending"><strong>${num(l.pending)}</strong></td><td>${pill(l.status)}</td></tr>`).join('')}</tbody></table></div>
            <div class="grp-foot"><a class="btn sm primary" href="#/order/${g.id}">Open full order ${ic('chevron')}</a></div>
          </div></details>`;
      }).join('')}</div>`
        : empty('check', 'All caught up', 'Every ordered item has been received.')}
    </section>

    <section class="card">
      <div class="card-head"><h2>Recent orders</h2><a class="small" href="#/orders">View all</a></div>
      ${orders.length ? `<div class="table-wrap cards"><table>
        <thead><tr><th>Order</th><th>Uploaded</th><th>Progress</th><th>Status</th></tr></thead>
        <tbody>${orders.slice(0, 5).map((o) => `<tr class="row" tabindex="0" data-order="${o.id}">
          <td class="main"><span class="cell-title">${esc(o.order_no)}</span><div class="cell-sub">${esc(o.file_name)}</div></td>
          <td data-l="Uploaded">${fmtDate(o.uploaded_at)}</td>
          <td><div class="meter-cell">${meter(o.received, o.ordered)}<span class="cell-sub">${num(o.received)} / ${num(o.ordered)} units · ${o.percent}%</span></div></td>
          <td>${pill(o.status)}</td></tr>`).join('')}</tbody></table></div>`
        : empty('inbox', 'No orders yet', me.role === 'orderer' ? 'Upload an Excel order sheet to get started.' : 'The orderer has not uploaded an order yet.',
          me.role === 'orderer' ? `<a class="btn primary" href="#/upload">${ic('upload')}Upload order</a>` : '')}
    </section>`;
  $$('tr.row', view).forEach((r) => {
    const open = () => { location.hash = `#/order/${r.dataset.order}`; };
    r.onclick = open;
    r.onkeydown = (e) => { if (e.key === 'Enter') open(); };
  });
}

// ---------- orders list ----------
async function viewOrders(token) {
  view.innerHTML = `<div class="page-head"><div><h1>Orders</h1></div></div>${skeleton(300)}`;
  let orders;
  try { orders = await api('/orders'); } catch (e) { return fail(e); }
  if (token !== navToken) return;
  const ui = { status: 'all', q: '' };
  view.innerHTML = `
    <div class="page-head"><div><h1>Orders</h1><p class="sub">${me.role === 'store' ? 'Open an order to record what has arrived.' : 'Track delivery progress for every order.'}</p></div>
      ${me.role === 'orderer' ? `<a class="btn primary" href="#/upload">${ic('upload')}Upload order</a>` : ''}</div>
    <section class="card">
      <div class="toolbar">
        <div class="search">${ic('search')}<input id="oq" type="search" placeholder="Search orders" aria-label="Search orders"></div>
        <div class="filters" id="ofilters" role="group" aria-label="Filter by status"></div>
      </div>
      <div id="otable"></div>
    </section>`;
  function draw() {
    const c = orders.reduce((a, o) => ((a[o.status] = (a[o.status] || 0) + 1), a), {});
    $('#ofilters').innerHTML = [['all', 'All orders', orders.length], ...['pending', 'partial', 'fulfilled'].map((s) => [s, STATUS[s].label, c[s] || 0])]
      .map(([k, l, n]) => `<button class="filter" type="button" data-s="${k}" aria-pressed="${ui.status === k}">${l} <b>${n}</b></button>`).join('');
    $$('#ofilters .filter').forEach((b) => (b.onclick = () => { ui.status = b.dataset.s; draw(); }));
    const q = ui.q.trim().toLowerCase();
    const rows = orders.filter((o) => (ui.status === 'all' || o.status === ui.status) && (!q || `${o.order_no} ${o.file_name} ${o.orderer_name}`.toLowerCase().includes(q)));
    $('#otable').innerHTML = rows.length ? `<div class="table-wrap cards"><table>
      <thead><tr><th>Order</th><th>Uploaded</th><th class="hide-md">By</th><th class="num">Items</th><th>Progress</th><th>Status</th><th></th></tr></thead>
      <tbody>${rows.map((o) => `<tr class="row" tabindex="0" data-id="${o.id}">
        <td class="main"><span class="cell-title">${esc(o.order_no)}</span><div class="cell-sub">${esc(o.file_name)}</div></td>
        <td data-l="Uploaded">${fmtDate(o.uploaded_at)}${o.status === 'pending' || o.status === 'partial' ? `<div class="cell-sub">${ageChip(o.uploaded_at)}</div>` : ''}</td><td data-l="By" class="hide-sm hide-md">${esc(o.orderer_name)}</td>
        <td class="num" data-l="Items">${num(o.lines)}</td>
        <td><div class="meter-cell">${meter(o.received, o.ordered)}<span class="cell-sub">${num(o.received)} / ${num(o.ordered)} units · ${o.percent}%</span></div></td>
        <td>${pill(o.status)}</td>
        <td class="num hide-sm">${o.hasNotes ? `<span class="note-flag" data-tip="This order has notes">${ic('note')}</span>` : ''}${me.role === 'orderer' ? `<button class="icon-btn del-order" type="button" data-id="${o.id}" aria-label="Delete ${esc(o.order_no)}" data-tip="Delete order">${ic('trash')}</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`
      : orders.length ? empty('search', 'No orders match', 'Try a different search or filter.')
        : empty('inbox', 'No orders yet', me.role === 'orderer' ? 'Upload an Excel order sheet to create your first order.' : 'The orderer has not uploaded an order yet.',
          me.role === 'orderer' ? `<a class="btn primary" href="#/upload">${ic('upload')}Upload order</a>` : '');
    $$('#otable .del-order').forEach((b) => (b.onclick = guard(async (e) => {
      e.stopPropagation(); // do not also open the order
      const o = orders.find((x) => x.id === Number(b.dataset.id));
      if (o && await deleteOrderFlow({ id: o.id, order_no: o.order_no, lines: o.lines, received: o.received })) {
        orders = orders.filter((x) => x.id !== o.id);
        draw();
      }
    })));
    $$('#otable tr.row').forEach((r) => {
      const open = () => { location.hash = '#/order/' + r.dataset.id; };
      r.onclick = open; r.onkeydown = (e) => { if (e.key === 'Enter' && e.target === r) open(); };
    });
  }
  $('#oq').oninput = (e) => { ui.q = e.target.value; draw(); };
  draw();
}

// ---------- upload ----------
function viewUpload() {
  let file = null, mode = null, confirmDup = false;
  const stepper = (n) => `<div class="steps" aria-label="Progress">
      <span class="step ${n === 1 ? 'on' : 'done'}"><b>${n > 1 ? '✓' : '1'}</b>Choose file</span><span class="sep"></span>
      <span class="step ${n === 2 ? 'on' : ''}"><b>2</b>Review</span><span class="sep"></span>
      <span class="step"><b>3</b>Save</span></div>`;

  function drawChoose(err) {
    view.innerHTML = `
      <div class="page-head"><div><h1>Upload order</h1><p class="sub">Add an Excel order sheet. We check it before anything is saved.</p></div></div>
      ${stepper(1)}
      <label class="drop" id="drop" for="file">
        <div class="big">${ic('upload')}</div>
        <strong>Drop your Excel file here, or click to browse</strong>
        <span class="muted">.xlsx or .csv, up to 5 MB. Columns: <b>Item, Model, Color, Quantity</b> (Model and Color can be empty)</span>
        <input class="sr-only" type="file" id="file" accept=".xlsx,.csv">
      </label>
      <div class="template-row"><span class="muted">Not sure how to prepare the sheet?</span>
        <a class="btn sm" href="/api/orders-template" data-tip="Blank Excel sheet with the right columns and instructions">${ic('download')}Download template</a></div>
      ${err ? `<div class="callout err" role="alert">${ic('alert')}<span>${esc(err)}</span></div>` : ''}`;
    const drop = $('#drop'), input = $('#file');
    input.onchange = () => pick(input.files[0]);
    ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); }));
    ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
    drop.addEventListener('drop', (e) => pick(e.dataTransfer.files[0]));
  }

  function pick(f) {
    if (!f) return;
    file = f; mode = null; confirmDup = false;
    preview();
  }

  async function preview() {
    view.innerHTML = `<div class="page-head"><div><h1>Upload order</h1></div></div>${stepper(2)}${skeleton(200)}`;
    const fd = new FormData();
    fd.append('file', file);
    if (mode) fd.append('mode', mode);
    let r;
    try { r = await api('/orders/preview', { method: 'POST', form: fd }); } catch (e) { file = null; if (!e.handled) drawChoose(e.message); return; }
    const units = r.lines.reduce((s, l) => s + l.quantity, 0);
    const blocked = r.errors.length > 0 || r.lines.length === 0;
    const needsMode = r.duplicates.length > 0 && !mode;
    view.innerHTML = `
      <div class="page-head"><div><h1>Review order</h1><p class="sub">Check the lines below, then save.</p></div></div>
      ${stepper(2)}
      <section class="card card-pad" style="margin-bottom:16px">
        <div class="file-row"><div class="big">${ic('file')}</div>
          <div style="flex:1;min-width:0"><strong>${esc(r.fileName)}</strong><div class="cell-sub">${r.sheet ? 'Sheet “' + esc(r.sheet) + '”' : ''}</div></div>
          <button class="btn sm" id="change" type="button">Choose another file</button></div>
      </section>
      <div class="sum">
        <div class="tile"><div class="l">Items</div><div class="n">${num(r.lines.length)}</div></div>
        <div class="tile"><div class="l">Total units</div><div class="n">${num(units)}</div></div>
        <div class="tile"><div class="l">Problems</div><div class="n" style="color:${r.errors.length ? 'var(--crit)' : 'inherit'}">${num(r.errors.length)}</div></div>
      </div>
      ${r.errors.length ? `<div class="callout err" role="alert">${ic('alert')}<div><strong>Fix ${r.errors.length} problem${r.errors.length === 1 ? '' : 's'} in the file, then choose it again:</strong><ul>${r.errors.slice(0, 50).map((e) => `<li>${e.row ? 'Row ' + e.row + ': ' : ''}${esc(e.message)}</li>`).join('')}</ul>${r.errors.length > 50 ? `<p class="small">…and ${r.errors.length - 50} more.</p>` : ''}</div></div>` : ''}
      ${r.alreadyUploaded ? `<div class="callout warn">${ic('alert')}<div>This exact file was already uploaded as <strong>${esc(r.alreadyUploaded.order_no)}</strong>.
        <label style="display:flex;gap:8px;margin-top:6px;font-weight:500"><input type="checkbox" id="confirmDup" ${confirmDup ? 'checked' : ''} style="min-height:0;accent-color:var(--accent)"> Upload it again anyway</label></div></div>` : ''}
      ${r.duplicates.length ? `<div class="callout warn">${ic('alert')}<div style="flex:1"><strong>Some lines repeat the same item, model and color.</strong>
        <ul>${r.duplicates.map((d) => `<li>${esc(d.item)} · ${esc(d.model) || '—'} · ${esc(d.color) || '—'}: rows ${d.rows.join(', ')} (total ${num(d.total)})</li>`).join('')}</ul>
        <label class="opt"><input type="radio" name="mode" value="merge" ${mode === 'merge' ? 'checked' : ''}><span><strong>Merge into one line</strong><br><span class="muted small">Add the quantities together</span></span></label>
        <label class="opt"><input type="radio" name="mode" value="keep" ${mode === 'keep' ? 'checked' : ''}><span><strong>Keep as separate lines</strong><br><span class="muted small">Receive each one on its own</span></span></label></div></div>` : ''}
      ${r.lines.length ? `<section class="card" style="margin-bottom:16px"><div class="card-head"><h2>Lines found</h2></div>
        <div class="table-wrap cards"><table><thead><tr><th>Row</th><th>Item</th><th>Model</th><th>Color</th><th class="num">Quantity</th></tr></thead>
        <tbody>${r.lines.slice(0, 200).map((l) => `<tr><td data-l="Row">${l.mergedRows ? l.mergedRows.join(' + ') : l.row}</td><td class="main"><span class="cell-title">${esc(l.item)}</span></td><td data-l="Model">${esc(l.model) || '—'}</td><td data-l="Color">${esc(l.color) || '—'}</td><td class="num" data-l="Quantity">${num(l.quantity)}</td></tr>`).join('')}</tbody></table></div>
        ${r.lines.length > 200 ? `<p class="small muted" style="padding:12px 20px">Showing the first 200 of ${num(r.lines.length)} lines.</p>` : ''}</section>` : ''}
      <section class="card card-pad">
        <label class="field" for="note" style="margin-top:0">Note for the store <span class="muted" style="font-weight:500">(optional)</span></label>
        <textarea id="note" maxlength="1000" placeholder="Anything the store should know about this order"></textarea>
        <div class="actions" style="margin-top:14px"><button class="btn primary" id="save" ${blocked || needsMode ? 'disabled' : ''}>Save order</button>
          ${needsMode ? '<span class="muted small" style="align-self:center">Choose merge or keep above first.</span>' : ''}</div>
      </section>`;
    $('#change').onclick = () => { file = null; drawChoose(); };
    $$('input[name=mode]').forEach((el) => (el.onchange = () => { mode = el.value; preview(); }));
    const cd = $('#confirmDup'); if (cd) cd.onchange = () => (confirmDup = cd.checked);
    $('#save').onclick = async (ev) => {
      if (r.alreadyUploaded && !confirmDup) return toast('Tick “Upload it again anyway” to save a duplicate file', true);
      ev.target.disabled = true;
      const fd2 = new FormData();
      fd2.append('file', file);
      if (mode) fd2.append('mode', mode);
      if (confirmDup) fd2.append('confirmDuplicateFile', 'true');
      fd2.append('note', $('#note').value);
      try {
        const out = await api('/orders', { method: 'POST', form: fd2 });
        toast(`Order saved with ${out.lines} line${out.lines === 1 ? '' : 's'}`);
        location.hash = '#/order/' + out.id;
      } catch (e) { ev.target.disabled = false; fail(e); }
    };
  }
  drawChoose();
}

// ---------- order detail ----------
async function viewOrder(id, token) {
  view.innerHTML = `${skeleton(40)}${skeleton(180)}${skeleton(320)}`;
  const isStore = me.role === 'store';
  const ui = { status: 'all', q: '', itemId: null, editing: null };
  let data;

  try { data = await api('/orders/' + id); } catch (e) { if (!e.handled) view.innerHTML = empty('alert', 'Could not open this order', e.message, '<a class="btn" href="#/orders">Back to orders</a>'); return; }
  if (token !== navToken) return;

  const itemById = (i) => data.items.find((l) => l.id === i);
  const hist = (i) => data.receipts.filter((r) => r.order_item_id === i);

  function shell() {
    const { order } = data;
    view.innerHTML = `
      <div class="crumbs"><a href="#/orders">Orders</a>${ic('chevron')}<span id="crumbName">${esc(order.order_no)}</span></div>
      <div class="page-head">
        <div><div class="title-row"><h1 id="orderTitle">${esc(order.order_no)}</h1>${me.role === 'orderer' ? `<button class="icon-btn" id="renameOrder" type="button" aria-label="Rename order" data-tip="Rename order">${ic('edit')}</button>` : ''}<span id="ostatus"></span></div>
          <p class="sub">Uploaded ${fmtDate(order.uploaded_at)} by ${esc(order.orderer_name)} · ${esc(order.file_name)}</p></div>
        <div class="actions">
          <a class="btn" href="/api/orders/${id}/export?filter=pending" data-tip="Download the lines still to arrive as a PDF">${ic('download')}Pending Items</a>
          <a class="btn" href="/api/orders/${id}/export" data-tip="Download every line as a PDF">${ic('download')}Order overview</a>
          ${me.role === 'orderer' ? `<button class="btn danger" id="delOrder" type="button">${ic('trash')}Delete</button>` : ''}
        </div>
      </div>
      <div id="summary"></div>
      <section class="card card-pad note-card" style="margin-bottom:16px">
        <label class="field" for="orderNote" style="margin-top:0">${ic('note')}Order note</label>
        <textarea id="orderNote" maxlength="1000" placeholder="Overall note or feedback about this order">${esc(order.note)}</textarea>
        <div class="actions" style="margin-top:10px"><button class="btn" id="saveOrderNote" type="button">Save note</button></div>
      </section>
      <section class="card">
        <div class="toolbar">
          <div class="search">${ic('search')}<input id="q" type="search" placeholder="Search item, model, color" aria-label="Search lines"></div>
          <div class="filters" id="filters" role="group" aria-label="Filter by status"></div>
        </div>
        <div id="lines"></div>
      </section>`;
    $('#q').oninput = (e) => { ui.q = e.target.value; drawLines(); };
    if ($('#delOrder')) $('#delOrder').onclick = guard(async () => {
      const received = data.items.reduce((s, l) => s + l.received, 0);
      if (await deleteOrderFlow({ id, order_no: data.order.order_no, lines: data.items.length, received })) location.hash = '#/orders';
    });
    if ($('#renameOrder')) $('#renameOrder').onclick = guard(async () => {
      const name = await promptDialog({ title: 'Rename order', label: 'Order name', value: data.order.order_no });
      if (name === null || name === data.order.order_no) return;
      const out = await api(`/orders/${id}/name`, { method: 'PATCH', json: { name } });
      data.order.order_no = out.order_no;
      $('#orderTitle').textContent = out.order_no; $('#crumbName').textContent = out.order_no;
      toast('Order renamed');
    });
    $('#saveOrderNote').onclick = guard(async () => {
      await api(`/orders/${id}/note`, { method: 'PATCH', json: { note: $('#orderNote').value } });
      toast('Note saved');
    });
  }

  function drawSummary() {
    const items = data.items;
    const counts = items.reduce((a, l) => ((a[l.status] = (a[l.status] || 0) + 1), a), {});
    const ordered = items.reduce((s, l) => s + l.ordered_qty, 0);
    const received = items.reduce((s, l) => s + Math.min(l.received, l.ordered_qty), 0);
    $('#ostatus').innerHTML = pill(data.order.status);
    $('#summary').innerHTML = `<div class="grid dash-top">
      <section class="card card-pad"><h2 class="muted" style="font-size:13.5px;font-weight:600">Delivery progress</h2>
        <div class="hero" style="margin-top:8px;font-size:44px">${pct(received, ordered)}%<small> &nbsp;${num(received)} of ${num(ordered)} units</small></div>
        ${segBar(counts)}</section>
      <div class="tiles">
        <div class="tile"><div class="l">Items</div><div class="n">${num(items.length)}</div></div>
        <div class="tile"><div class="l"><i class="dot" style="--c:var(--fulfilled)"></i>Fulfilled</div><div class="n">${num(counts.fulfilled || 0)}</div></div>
        <div class="tile"><div class="l"><i class="dot" style="--c:var(--partial)"></i>Partially received</div><div class="n">${num(counts.partial || 0)}</div></div>
        <div class="tile"><div class="l"><i class="dot" style="--c:var(--pending)"></i>Pending</div><div class="n">${num(counts.pending || 0)}</div></div>
      </div></div>`;
  }

  function drawLines() {
    const items = data.items;
    const c = items.reduce((a, l) => ((a[l.status] = (a[l.status] || 0) + 1), a), {});
    $('#filters').innerHTML = [['all', 'All', items.length], ...['pending', 'partial', 'fulfilled', 'excess'].filter((s) => s !== 'excess' || c.excess).map((s) => [s, STATUS[s].label, c[s] || 0])]
      .map(([k, l, n]) => `<button class="filter" type="button" data-s="${k}" aria-pressed="${ui.status === k}">${l} <b>${n}</b></button>`).join('');
    $$('#filters .filter').forEach((b) => (b.onclick = () => { ui.status = b.dataset.s; drawLines(); }));
    const q = ui.q.trim().toLowerCase();
    const rows = items.filter((l) => (ui.status === 'all' || l.status === ui.status) && (!q || `${l.item} ${l.model} ${l.color}`.toLowerCase().includes(q)));
    $('#lines').innerHTML = rows.length ? `<div class="table-wrap cards"><table>
      <thead><tr><th>Item</th><th>Model</th><th>Color</th><th class="num">Ordered</th><th>Received</th><th class="num">Pending</th><th class="hide-md">Last received</th><th>Status</th><th></th></tr></thead>
      <tbody>${rows.map((l) => `<tr class="row" tabindex="0" data-id="${l.id}" aria-label="${esc(l.item)}, ${STATUS[l.status].label}">
        <td class="main"><span class="cell-title">${esc(l.item)}</span>${l.note ? ` <span class="note-flag" data-tip="${esc(l.note)}">${ic('note')}</span>` : ''}</td>
        <td data-l="Model">${esc(l.model) || '—'}</td><td data-l="Color">${esc(l.color) || '—'}</td>
        <td class="num" data-l="Ordered">${num(l.ordered_qty)}</td>
        <td><div class="meter-cell">${meter(l.received, l.ordered_qty)}<span class="cell-sub">${num(l.received)} of ${num(l.ordered_qty)}</span></div></td>
        <td class="num" data-l="Pending"><strong>${num(l.pending)}</strong></td>
        <td data-l="Last received" class="hide-md">${fmtDate(l.last_received)}</td>
        <td>${pill(l.status)}</td>
        <td class="num hide-sm"><button class="btn sm ${isStore && l.pending > 0 ? 'primary' : ''}" type="button" data-open="${l.id}">${isStore ? (l.pending > 0 ? 'Receive' : 'View') : 'Details'}</button></td></tr>`).join('')}</tbody></table></div>`
      : empty('search', 'No lines match', 'Try a different search or filter.');
    $$('#lines tr.row').forEach((r) => {
      const open = () => openLine(Number(r.dataset.id));
      r.onclick = open;
      r.onkeydown = (e) => { if (e.key === 'Enter' && e.target === r) open(); };
    });
    $$('#lines [data-open]').forEach((b) => (b.onclick = (e) => { e.stopPropagation(); openLine(Number(b.dataset.open)); }));
  }

  // --- side panel for one line ---
  function drawDrawer() {
    const l = itemById(ui.itemId);
    if (!l) return closeDrawer();
    const h = hist(l.id);
    const histHtml = h.length ? `<ul class="hist">${h.map((r) => ui.editing === r.id
      ? `<li><div class="hist-edit"><div class="form-row">
          <div><label class="field" style="margin-top:0" for="eq">Quantity</label><input id="eq" type="number" min="1" step="1" value="${r.qty_received}" style="width:90px"></div>
          <div><label class="field" style="margin-top:0" for="ed">Date</label><input id="ed" type="date" value="${esc(r.received_date)}" max="${todayStr()}"></div></div>
          <label class="field" for="en">Note</label><input id="en" type="text" maxlength="1000" value="${esc(r.note)}" style="width:100%">
          <div class="actions" style="margin-top:12px"><button class="btn primary sm" data-act="save-edit" data-rid="${r.id}">Save</button><button class="btn sm" data-act="cancel-edit">Cancel</button></div></div></li>`
      : `<li><span class="qty">+${num(r.qty_received)}</span> on ${fmtDate(r.received_date)} <span class="muted">· ${esc(r.received_by_name)}</span>
          ${isStore ? `<span class="row-actions"><button class="icon-btn" style="width:30px;height:30px" data-act="edit" data-rid="${r.id}" aria-label="Edit this entry">${ic('edit')}</button><button class="icon-btn" style="width:30px;height:30px" data-act="del" data-rid="${r.id}" aria-label="Delete this entry">${ic('trash')}</button></span>` : ''}
          ${r.note ? `<div class="cell-sub">“${esc(r.note)}”</div>` : ''}</li>`).join('')}</ul>`
      : '<p class="muted">Nothing received yet.</p>';
    const keepQ = $('#rq')?.value, keepD = $('#rd')?.value, keepN = $('#rn')?.value;
    openDrawer(`
      <div class="d-head"><div style="min-width:0">
        <div class="cell-sub">${esc(data.order.order_no)}</div><h2 id="drawerTitle">${esc(l.item)}</h2>
        <div class="chips">${l.model ? `<span class="chip">Model ${esc(l.model)}</span>` : ''}${l.color ? `<span class="chip">${esc(l.color)}</span>` : ''}${pill(l.status)}</div></div>
        <button class="icon-btn" id="dclose" aria-label="Close panel">${ic('x')}</button></div>
      <div class="d-body">
        <div class="kv"><div><b>${num(l.ordered_qty)}</b><span>Ordered</span></div><div><b>${num(l.received)}</b><span>Received</span></div><div><b>${num(l.pending)}</b><span>Pending</span></div></div>
        <div style="margin-top:12px">${meter(l.received, l.ordered_qty)}</div>
        ${isStore ? `<div class="d-sec"><h3>Record a delivery</h3>
          <div class="form-row">
            <div><label class="field" style="margin-top:0" for="rq">Quantity received</label>
              <div class="stepper"><button type="button" data-step="-1" aria-label="Decrease">−</button><input id="rq" type="number" min="1" step="1" inputmode="numeric" placeholder="0"><button type="button" data-step="1" aria-label="Increase">+</button></div></div>
            <div><label class="field" style="margin-top:0" for="rd">Date received</label><input id="rd" type="date" value="${todayStr()}" max="${todayStr()}"></div>
          </div>
          <label class="field" for="rn">Note <span class="muted" style="font-weight:500">(optional, e.g. “2 boxes dented”)</span></label>
          <input id="rn" type="text" maxlength="1000" style="width:100%">
          <div class="actions" style="margin-top:14px"><button class="btn primary" id="rgo" type="button">Save delivery</button>
            ${l.pending > 0 ? `<button class="btn" id="rall" type="button">Receive all ${num(l.pending)} remaining</button>` : ''}</div></div>` : ''}
        <div class="d-sec"><h3>Delivery history</h3>${histHtml}</div>
        <div class="d-sec"><h3>Note on this line</h3>
          <textarea id="ln" maxlength="1000" placeholder="Add a note or feedback about this item">${esc(l.note)}</textarea>
          <div class="actions" style="margin-top:10px"><button class="btn" id="lns" type="button">Save note</button></div></div>
      </div>`, () => { ui.itemId = null; ui.editing = null; });
    if (keepQ !== undefined) { $('#rq').value = keepQ; $('#rd').value = keepD; $('#rn').value = keepN; }
    bindDrawer(l);
  }

  async function post(path, method, body) {
    try { await api(path, { method, json: body }); }
    catch (e) {
      if (e.data?.needsConfirm && await confirmDialog({ title: 'More than ordered', message: e.message, confirmText: 'Record excess' })) return post(path, method, { ...body, confirmExcess: true });
      throw e;
    }
  }
  async function reload(focusSel) {
    data = await api('/orders/' + id);
    drawSummary(); drawLines();
    if (ui.itemId) { drawDrawer(); if (focusSel) $(focusSel)?.focus(); }
  }

  function bindDrawer(l) {
    $('#dclose').onclick = closeDrawer;
    if (!$('#dclose').dataset.focused) { $('#dclose').dataset.focused = '1'; ($('#rq') || $('#dclose')).focus({ preventScroll: true }); }
    $$('[data-step]').forEach((b) => (b.onclick = () => { const i = $('#rq'); i.value = Math.max(1, (parseInt(i.value, 10) || 0) + Number(b.dataset.step)); }));
    const save = (qty) => guard(async () => {
      if (!Number.isInteger(qty) || qty < 1) { toast('Enter a whole quantity of 1 or more', true); $('#rq').focus(); return; }
      await post(`/items/${l.id}/receipts`, 'POST', { qty, date: $('#rd').value, note: $('#rn').value });
      toast(`Recorded ${num(qty)} received`);
      $('#rq').value = ''; $('#rn').value = ''; // saved: start the next entry blank
      ui.itemId = l.id; await reload();
      const nxt = itemById(l.id);
      if (nxt && !(nxt.pending > 0)) $('#dclose')?.focus();
    })();
    if ($('#rgo')) $('#rgo').onclick = () => save(parseInt($('#rq').value, 10));
    if ($('#rq')) $('#rq').onkeydown = (e) => { if (e.key === 'Enter') save(parseInt($('#rq').value, 10)); };
    if ($('#rall')) $('#rall').onclick = () => save(l.pending);
    $('#lns').onclick = guard(async () => {
      await api(`/items/${l.id}/note`, { method: 'PATCH', json: { note: $('#ln').value } });
      toast('Note saved'); await reload();
    });
    $$('[data-act]').forEach((b) => (b.onclick = guard(async () => {
      const act = b.dataset.act, rid = Number(b.dataset.rid);
      if (act === 'edit') { ui.editing = rid; drawDrawer(); $('#eq')?.focus(); }
      else if (act === 'cancel-edit') { ui.editing = null; drawDrawer(); }
      else if (act === 'save-edit') {
        const qty = parseInt($('#eq').value, 10);
        if (!Number.isInteger(qty) || qty < 1) return toast('Enter a whole quantity of 1 or more', true);
        await post(`/receipts/${rid}`, 'PATCH', { qty, date: $('#ed').value, note: $('#en').value });
        ui.editing = null; toast('Entry updated'); await reload();
      } else if (act === 'del') {
        if (!(await confirmDialog({ title: 'Delete this entry?', message: 'It will be removed from the totals but stays in the audit log.', confirmText: 'Delete', danger: true }))) return;
        await api(`/receipts/${rid}`, { method: 'DELETE' });
        toast('Entry deleted'); await reload();
      }
    })));
  }

  function openLine(itemId) {
    ui.itemId = itemId; ui.editing = null;
    const d = $('#drawer'); d.hidden = true; d.innerHTML = ''; // fresh panel: nothing typed for another line carries over
    drawDrawer();
  }

  shell(); drawSummary(); drawLines();
}

// ---------- boot ----------
(async () => {
  try { me = await api('/me'); start(); } catch { if (!me) showLogin(); }
})();
