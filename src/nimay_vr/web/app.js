/* Nimay VR Optimizer - frontend.
   Snakker med Python via pywebview-broen. Faller tilbake til HTTP hvis appen
   kjoeres i en vanlig nettleser (nyttig under utvikling). */

'use strict';

const NAV = [
  { group: 'Drift', items: [
    { id: 'preflight', label: 'VR-klar', ico: '✓' },
    { id: 'overview',  label: 'Oversikt',          ico: '◈' },
    { id: 'live',      label: 'Sanntid',           ico: '◉' },
    { id: 'benchmark', label: 'Benchmark',         ico: '▤' },
  ]},
  { group: 'Konfigurasjon', items: [
    { id: 'msfs',      label: 'MSFS 2024',         ico: '✈' },
    { id: 'vd',        label: 'Virtual Desktop',   ico: '⊞' },
    { id: 'dlss',      label: 'DLSS',              ico: '◭' },
    { id: 'ofxr',      label: 'OFXR Bridge',       ico: '⚡' },
    { id: 'glass',     label: 'Glass Cockpit',     ico: '▦' },
    { id: 'optishade', label: 'OptiShade',         ico: '◐' },
  ]},
  { group: 'Styring', items: [
    { id: 'profiles',  label: 'Profiler',          ico: '❐' },
    { id: 'ai',        label: 'AI-optimalisering', ico: '✦' },
    { id: 'history',   label: 'Historikk',         ico: '≡' },
    { id: 'backups',   label: 'Sikkerhetskopier',  ico: '⛁' },
  ]},
];

const state = {
  page: 'overview',
  overview: null,
  settings: [],
  live: {},
  series: {},
  timer: null,
  busy: false,
};

/* ------------------------------------------------------------------ API */
function bridgeReady() {
  return !!(window.pywebview && window.pywebview.api && window.pywebview.api.call);
}

async function call(method, params = {}) {
  if (bridgeReady()) {
    const r = await window.pywebview.api.call(method, params);
    if (!r || r.ok === false) throw new Error((r && r.error) || 'Ukjent feil');
    return r.result;
  }
  const token = localStorage.getItem('nimay_token') || '';
  const res = await fetch('/api/call', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Nimay-Token': token },
    body: JSON.stringify({ method, params }),
  });
  const j = await res.json();
  if (!j.ok) throw new Error(j.error || 'Ukjent feil');
  return j.result;
}

/* ------------------------------------------------------------------ hjelpere */
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function fmt(v, d = 1) {
  if (v === null || v === undefined || v === '') return '–';
  const n = Number(v);
  if (Number.isNaN(n)) return esc(v);
  return n.toFixed(d);
}
function fmtInt(v) {
  if (v === null || v === undefined || v === '') return '–';
  const n = Number(v);
  return Number.isNaN(n) ? esc(v) : n.toLocaleString('nb-NO', { maximumFractionDigits: 0 });
}
function pill(text, cls = '') { return `<span class="badge ${cls}">${esc(text)}</span>`; }
function impactBadge(i) {
  const map = { high: ['høy', 'danger'], medium: ['middels', 'warn'], low: ['lav', ''], none: ['ingen', ''] };
  const [t, c] = map[i] || ['–', ''];
  return pill(t, c);
}
function toast(msg, kind = '') {
  const t = $('#toast');
  t.textContent = msg;
  t.className = `toast ${kind}`;
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add('hidden'), 4200);
}
async function guard(fn, okMsg) {
  if (state.busy) return;
  state.busy = true;
  try {
    const r = await fn();
    if (okMsg) toast(okMsg, 'ok');
    return r;
  } catch (e) {
    toast(e.message || String(e), 'danger');
  } finally {
    state.busy = false;
  }
}

function parseMaybeJson(v) {
  if (typeof v !== 'string') return v || {};
  try { return JSON.parse(v); } catch { return {}; }
}

/* ------------------------------------------------------------------ navigasjon */
function buildNav() {
  const nav = $('#nav');
  nav.innerHTML = NAV.map(g => `
    <div class="nav-group">${esc(g.group)}</div>
    ${g.items.map(it => `
      <div class="nav-item" data-page="${it.id}">
        <span class="nav-ico">${it.ico}</span>
        <span>${esc(it.label)}</span>
        <span class="nav-badge hidden" data-badge="${it.id}"></span>
      </div>`).join('')}
  `).join('');
  nav.querySelectorAll('.nav-item').forEach(el => {
    el.addEventListener('click', () => go(el.dataset.page));
  });
}

const PAGE_SUB = {
  preflight: 'Forhåndssjekk før VR: VRAM-konkurrenter, OFXR-lag, headsett og økt-hygiene',
  overview: 'Sanntidsstatus, konflikter og anbefalinger fra faktiske målinger',
  live: 'Ekte renderte bilder, levert VR-FPS, GPU og latenstid',
  benchmark: 'Repeterbare målinger med scenario, fly og vær',
  msfs: 'Innstillinger som leses og verifiseres mot UserCfg.opt',
  vd: 'Virtual Desktop og VDXR – hva som gjelder og hvor det endres',
  dlss: 'Super Resolution-versjon og preset for MSFS 2024',
  ofxr: 'Frame generation-konfigurasjon og live status',
  glass: 'Glass Cockpit DLSS Fix – status, innstillinger og logg',
  optishade: 'Bildeeffekter og hvorfor installasjonen er et brukersteg',
  profiles: 'Lagrede innstillingssett for ulike scenarier',
  ai: 'Mål, finn flaskehals, endre, mål på nytt, behold eller reverser',
  history: 'Alle endringer og flyturer',
  backups: 'Sikkerhetskopier og tilbakerulling',
};

function setActive(page) {
  document.querySelectorAll('.nav-item').forEach(el =>
    el.classList.toggle('active', el.dataset.page === page));
  const item = NAV.flatMap(g => g.items).find(i => i.id === page);
  $('#page-title').textContent = item ? item.label : page;
  $('#page-sub').textContent = PAGE_SUB[page] || '';
}

function go(page) {
  state.page = page;
  setActive(page);
  render();
}

/* ------------------------------------------------------------------ toppills */
function renderPills() {
  const av = state.overview?.availability || {};
  const ofx = state.overview?.ofxr?.status || {};
  const pills = [];
  const vr = av.vr_session;
  pills.push(`<div class="pill ${vr ? 'ok' : 'warn'}"><span class="dot ${vr ? 'ok' : 'warn'}"></span>
    ${vr ? `VR <b>${esc(av.vr_runtime || 'aktiv')}</b>` : 'VR <b>ikke tilkoblet</b>'}</div>`);
  pills.push(`<div class="pill ${ofx.armed ? 'ok' : 'warn'}">OFXR <b>${ofx.armed ? 'armert' : 'av'}</b>
    · <b>${ofx.multiplier || '–'}x</b></div>`);
  const gpu = av.gpu_util_pct ?? state.live?.gpu_util;
  pills.push(`<div class="pill">GPU <b>${gpu != null ? fmt(gpu, 0) + '%' : '–'}</b></div>`);
  const conflicts = state.overview?.conflicts?.length || 0;
  if (conflicts) {
    pills.push(`<div class="pill danger">⚠ <b>${conflicts}</b> konflikt${conflicts > 1 ? 'er' : ''}</div>`);
  }
  $('#pills').innerHTML = pills.join('');
}

/* ------------------------------------------------------------------ grafer */
function drawChart(canvas, series, opts = {}) {
  if (!canvas) return;
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, w, h);

  const all = series.flatMap(s => s.values.filter(v => v != null).map(Number));
  if (!all.length) {
    ctx.fillStyle = '#4A5A6A';
    ctx.font = '11px Segoe UI';
    ctx.fillText('Ingen data ennå', 10, h / 2);
    return;
  }
  const max = opts.max ?? (Math.max(...all) * 1.12 || 1);
  const min = opts.min ?? 0;

  ctx.strokeStyle = '#1A2430'; ctx.lineWidth = 1;
  for (let i = 0; i <= 3; i++) {
    const y = (h - 8) * (i / 3) + 4;
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }

  const n = Math.max(...series.map(s => s.values.length));
  series.forEach(s => {
    ctx.beginPath();
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 1.8;
    ctx.lineJoin = 'round';
    let started = false;
    s.values.forEach((v, i) => {
      if (v == null) return;
      const x = n <= 1 ? 0 : (i / (n - 1)) * (w - 2) + 1;
      const y = h - 6 - ((Number(v) - min) / (max - min || 1)) * (h - 14);
      if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
    });
    ctx.stroke();
  });

  ctx.fillStyle = '#5C6B7A'; ctx.font = '10px Consolas';
  ctx.fillText(fmtInt(max), 4, 11);
}

/* ------------------------------------------------------------------ visninger */
const views = {};

/* ---- Oversikt ---- */
/* ---- VR-klar (forhaandssjekk) ---- */
// Etter en av/på-handling bytter knappen plass med motstykket sitt. Uten en
// kort sperre kan et raskt dobbeltklikk rekke aa trykke den NYE knappen og
// dermed gjore det motsatte av det man ba om. Maalt 2026-12-02: det skjedde.
let autoCooldownUntil = 0;
function autoCooldownOk() {
  const now = Date.now();
  if (now < autoCooldownUntil) return false;
  autoCooldownUntil = now + 2500;
  return true;
}

views.preflight = async () => {
  const [res, auto] = await Promise.all([
    call('preflight', { require_session: false }),
    call('preflight_autostart').catch(() => ({ entries: [] })),
  ]);
  state.preflight = res;
  const checks = res.checks || [];
  const entries = auto.entries || [];

  const sevClass = (c) => (!c.ok ? (c.severity === 'blocker' ? 'high' : 'medium') : 'info');
  const sevLabel = (c) => (!c.ok ? (c.severity === 'blocker' ? 'STOPP' : 'ADVARSEL') : 'OK');

  const head = `
    <div class="card">
      <div class="card-head">
        <div>
          <div class="card-title">Status</div>
          <div class="card-sub">${esc(res.summary || '')}</div>
        </div>
        ${res.ok ? pill('Klar', 'ok') : pill('Ikke klar', 'danger')}
      </div>
      <div class="btn-row">
        <button class="btn primary" data-pf="recheck">Sjekk på nytt</button>
        <button class="btn" data-pf="ofxr">Start OFXR Bridge</button>
        <button class="btn danger" data-pf="kill">Frigjør VRAM</button>
      </div>
    </div>`;

  const rows = checks.map(c => `
    <div class="rec ${sevClass(c)}">
      <div class="rec-title">${pill(sevLabel(c), !c.ok ? (c.severity === 'blocker' ? 'danger' : 'warn') : 'ok')}
        ${esc(c.title)}</div>
      <div class="rec-body">${esc(c.detail || '')}</div>
      ${!c.ok && c.fix ? `<div class="rec-meta">Fiks: ${esc(c.fix)}</div>` : ''}
    </div>`).join('');

  const autoBlock = entries.length ? `
    <div class="card">
      <div class="card-head">
        <div>
          <div class="card-title">Autostart som starter VRAM-konkurrenter</div>
          <div class="card-sub">Disse starter på nytt etter at du har stoppet dem. «Frigjør VRAM» stopper dem
            for denne økta; «Deaktiver» endrer autostarten til et annet prosjekt – bruk det bare hvis du
            virkelig vil at de skal slutte å starte.</div>
        </div>
      </div>
      ${entries.map(e => `
        <div class="rec ${e.disabled_by_app ? 'info' : 'medium'}">
          <div class="rec-title">${esc(e.name)}
            ${pill(e.kind === 'task' ? 'planlagt oppgave' : 'Run-nokkel', 'accent')}
            ${e.disabled_by_app ? pill('deaktivert av appen', 'ok') : pill(e.state || '', 'warn')}</div>
          <div class="rec-meta">${esc(e.command || '')}</div>
          <div class="btn-row" style="margin-top:8px">
            ${e.disabled_by_app
              ? `<button class="btn" data-auto-restore="${esc(e.name)}" data-auto-kind="${esc(e.kind)}">Gjenopprett</button>`
              : `<button class="btn danger" data-auto-disable="${esc(e.name)}" data-auto-kind="${esc(e.kind)}">Deaktiver</button>`}
          </div>
        </div>`).join('')}
    </div>` : '';

  return {
    html: `<div class="grid">${head}${autoBlock}
      <div class="card">
        <div class="card-head"><div>
          <div class="card-title">Sjekker</div>
          <div class="card-sub">${checks.filter(c => c.ok).length} av ${checks.length} OK</div>
        </div></div>
        ${rows}
      </div></div>`,
    mount() {
      document.querySelectorAll('[data-pf]').forEach(btn => {
        btn.addEventListener('click', () => guard(async () => {
          const what = btn.dataset.pf;
          if (what === 'recheck') { await render(); toast('Sjekket på nytt', 'ok'); return; }
          if (what === 'ofxr') { await call('preflight_start_ofxr'); }
          if (what === 'kill') { await call('preflight_kill'); }
          await render();
        }, what === 'kill' ? 'VRAM frigjort' : (what === 'ofxr' ? 'OFXR Bridge startet' : '')));
      });
      document.querySelectorAll('[data-auto-disable]').forEach(btn => {
        btn.addEventListener('click', () => guard(async () => {
          if (!autoCooldownOk()) return;
          await call('preflight_disable_autostart',
            { name: btn.dataset.autoDisable, kind: btn.dataset.autoKind });
          await render();
        }, 'Autostart deaktivert'));
      });
      document.querySelectorAll('[data-auto-restore]').forEach(btn => {
        btn.addEventListener('click', () => guard(async () => {
          if (!autoCooldownOk()) return;
          await call('preflight_restore_autostart',
            { name: btn.dataset.autoRestore, kind: btn.dataset.autoKind });
          await render();
        }, 'Autostart gjenopprettet'));
      });
    },
  };
};

views.overview = async () => {
  const o = state.overview;
  const av = o.availability || {};
  const st = o.ofxr?.status || {};
  const dlss = o.dlss || {};
  const sim = o.sim || {};
  const latest = state.live || {};

  const metric = (label, value, unit, note) => `
    <div class="card"><div class="metric">
      <div class="metric-label">${esc(label)}</div>
      <div class="metric-value">${value}${unit ? `<span class="metric-unit">${unit}</span>` : ''}</div>
      <div class="metric-note">${esc(note || '')}</div>
    </div></div>`;

  const conflicts = (o.conflicts || []).map(c => `
    <div class="rec ${c.severity}">
      <div class="rec-title">${esc(c.title)}</div>
      <div class="rec-body">${esc(c.detail)}</div>
      <div class="rec-meta">Tiltak: ${esc(c.fix || '')}</div>
    </div>`).join('') || '<div class="empty">Ingen konflikter funnet.</div>';

  const recs = (o.recommendations || []).map(r => `
    <div class="rec ${r.severity}">
      <div class="rec-title">${esc(r.title)}</div>
      <div class="rec-body">${esc(r.rationale)}</div>
      ${r.setting ? `<div class="rec-meta">${esc(r.setting)}: ${esc(r.current ?? '–')} → ${esc(r.suggested)}</div>` : ''}
    </div>`).join('') || '<div class="empty">Ingen anbefalinger ennå.</div>';

  const benches = (o.recent_benchmarks || []).slice(0, 5).map(b => {
    const m = parseMaybeJson(b.metrics_json ?? b.metrics);
    return `<tr>
      <td>#${b.id}</td><td>${esc(b.name)}</td>
      <td class="num">${fmt(m.native_fps_avg)}</td>
      <td class="num">${fmt(m.output_fps_avg)}</td>
      <td class="num">${fmt(m.latency_avg_ms)}</td>
      <td>${pill(b.verdict || '–', b.verdict === 'gyldig' ? 'ok' : 'warn')}</td></tr>`;
  }).join('') || '<tr><td colspan="6" class="muted">Ingen benchmarks ennå</td></tr>';

  return {
    html: `
      <div class="grid c4">
        ${metric('Native FPS', fmt(latest.native_fps ?? st.app_fps), '', 'spillets egne bilder')}
        ${metric('Levert VR-FPS', fmt(latest.output_fps ?? st.output_fps), '', 'bilder headsettet faktisk får')}
        ${metric('Multiplikator', st.multiplier ?? '–', '×', 'OFXR frame generation')}
        ${metric('Rammelatenstid', fmt(latest.latency_ms ?? st.latency_ms), 'ms', 'gjennom pipelinen')}
      </div>

      <div class="grid c2" style="margin-top:14px">
        <div class="card">
          <div class="card-head"><div><div class="card-title">System</div>
            <div class="card-sub">Faktiske verdier lest fra maskinen</div></div>
            ${pill(av.gpu_nvml ? 'NVML OK' : 'NVML feil', av.gpu_nvml ? 'ok' : 'danger')}</div>
          <div class="kv">
            <div class="k">GPU</div><div class="v">${esc(av.gpu_name || '–')}</div>
            <div class="k">MSFS-versjon</div><div class="v">${esc(sim.exe_version || '–')} · build ${esc(sim.steam_build_id || '–')}</div>
            <div class="k">DLSS Super Resolution</div><div class="v">${esc(dlss.sr_version || '–')}</div>
            <div class="k">DLSS Frame Generation</div><div class="v">${esc(dlss.fg_version || '–')}</div>
            <div class="k">OFXR build</div><div class="v">${esc(st.build ?? '–')}</div>
            <div class="k">Headsett-Hz</div><div class="v">${esc(st.display_hz ?? '–')}</div>
            <div class="k">Appens eget minne</div><div class="v">${fmt(o.app_resources?.mem_mb, 0)} MB · CPU ${fmt(o.app_resources?.cpu_pct, 1)}%</div>
          </div>
        </div>
        <div class="card">
          <div class="card-head"><div><div class="card-title">Konflikter</div>
            <div class="card-sub">Komponenter som ikke kan være aktive samtidig</div></div>
            ${pill(`${(o.conflicts || []).length}`, (o.conflicts || []).length ? 'danger' : 'ok')}</div>
          ${conflicts}
        </div>
      </div>

      <div class="sec-title">Anbefalinger basert på målinger</div>
      <div class="card">${recs}</div>

      <div class="sec-title">Siste benchmarks</div>
      <div class="card">
        <table><thead><tr><th>#</th><th>Navn</th><th class="num">Native</th>
          <th class="num">Levert</th><th class="num">Lat ms</th><th>Verdikt</th></tr></thead>
          <tbody>${benches}</tbody></table>
      </div>`,
    mount() {},
  };
};

/* ---- Sanntid ---- */
views.live = async () => {
  const s = state.live || {};
  const av = state.overview?.availability || {};
  return {
    html: `
      <div class="grid c4">
        <div class="card"><div class="metric"><div class="metric-label">Native FPS</div>
          <div class="metric-value" id="m-native">${fmt(s.native_fps)}</div>
          <div class="metric-note">ekte renderte bilder</div></div></div>
        <div class="card"><div class="metric"><div class="metric-label">Levert VR-FPS</div>
          <div class="metric-value" id="m-output">${fmt(s.output_fps)}</div>
          <div class="metric-note">faktisk vist i headsettet</div></div></div>
        <div class="card"><div class="metric"><div class="metric-label">Frame generation</div>
          <div class="metric-value" id="m-mult">${s.multiplier ?? '–'}<span class="metric-unit">×</span></div>
          <div class="metric-note" id="m-gen">${s.generating == null ? 'ingen sesjon' : (s.generating ? 'genererer' : 'stoppet')}</div></div></div>
        <div class="card"><div class="metric"><div class="metric-label">Latenstid</div>
          <div class="metric-value" id="m-lat">${fmt(s.latency_ms)}<span class="metric-unit">ms</span></div>
          <div class="metric-note">ikke panel-latenstid</div></div></div>
      </div>

      <div class="grid c2" style="margin-top:14px">
        <div class="card">
          <div class="card-head"><div class="card-title">FPS over tid</div></div>
          <canvas class="chart" id="ch-fps"></canvas>
          <div class="legend"><span><i style="background:#4CC2FF"></i>Native</span>
            <span><i style="background:#2DD4BF"></i>Levert</span></div>
        </div>
        <div class="card">
          <div class="card-head"><div class="card-title">GPU og VRAM</div></div>
          <canvas class="chart" id="ch-gpu"></canvas>
          <div class="legend"><span><i style="background:#F5A524"></i>GPU %</span>
            <span><i style="background:#A78BFA"></i>VRAM %</span></div>
        </div>
      </div>

      <div class="sec-title">Logging</div>
      <div class="card">
        <div class="btn-row">
          <button class="btn primary" id="btn-log-start">Start logging</button>
          <button class="btn" id="btn-log-stop">Stopp logging</button>
          <span class="muted" id="log-state">${av.logging ? `logger (tur ${av.flight_id})` : 'ikke aktiv'}</span>
        </div>
        <div class="hint" style="margin-top:10px">
          Logging lagrer ett sample per sekund til databasen. Uten en aktiv VR-sesjon
          vises ingen FPS-tall – det er med vilje, slik at ingen data er oppdiktet.
        </div>
      </div>`,
    mount() {
      $('#btn-log-start')?.addEventListener('click', () => guard(async () => {
        await call('logging_start', {});
        toast('Logging startet', 'ok'); refreshLive();
      }));
      $('#btn-log-stop')?.addEventListener('click', () => guard(async () => {
        await call('logging_stop', {});
        toast('Logging stoppet', 'ok'); refreshLive();
      }));
      drawLiveCharts();
    },
  };
};

function drawLiveCharts() {
  const s = state.series || {};
  drawChart($('#ch-fps'), [
    { values: s.native_fps || [], color: '#4CC2FF' },
    { values: s.output_fps || [], color: '#2DD4BF' },
  ]);
  const vramPct = (s.vram_used_mb || []).map(v => v == null ? null : (v / 16000) * 100);
  drawChart($('#ch-gpu'), [
    { values: s.gpu_util || [], color: '#F5A524' },
    { values: vramPct, color: '#A78BFA' },
  ], { max: 100 });
}

async function refreshLive() {
  try {
    const [latest, series, av] = await Promise.all([
      call('telemetry_latest'), call('telemetry_series', { limit: 180 }),
      call('telemetry_availability'),
    ]);
    state.live = latest || {};
    state.series = series || {};
    if (state.page === 'live') {
      const set = (id, val, unit = '') => {
        const el = document.getElementById(id);
        if (el) el.innerHTML = `${val}${unit ? `<span class="metric-unit">${unit}</span>` : ''}`;
      };
      set('m-native', fmt(state.live.native_fps));
      set('m-output', fmt(state.live.output_fps));
      set('m-mult', state.live.multiplier ?? '–', '×');
      set('m-lat', fmt(state.live.latency_ms), 'ms');
      const gen = document.getElementById('m-gen');
      if (gen) gen.textContent = state.live.generating == null ? 'ingen sesjon'
        : (state.live.generating ? 'genererer' : 'stoppet');
      const ls = document.getElementById('log-state');
      if (ls) ls.textContent = av.logging ? `logger (tur ${av.flight_id})` : 'ikke aktiv';
      drawLiveCharts();
    }
    renderPills();
  } catch (e) { /* stille - vi vil ikke spamme */ }
}

/* ---- Generisk innstillingsvisning ---- */
function settingRow(d) {
  const readonly = d.scope !== 'app';
  let control = '';
  if (readonly) {
    control = `<span class="mono muted">${esc(d.current ?? (d.scope === 'physical' ? 'kun fysisk' : 'leses i GUI'))}</span>`;
  } else if (d.kind === 'enum' && Array.isArray(d.allowed)) {
    control = `<select data-set="${esc(d.id)}">${d.allowed.map(a =>
      `<option ${String(a) === String(d.current) ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select>`;
  } else if (d.kind === 'bool') {
    control = `<select data-set="${esc(d.id)}">
      <option value="1" ${d.current === '1' ? 'selected' : ''}>På</option>
      <option value="0" ${d.current === '0' ? 'selected' : ''}>Av</option></select>`;
  } else {
    control = `<input data-set="${esc(d.id)}" value="${esc(d.current ?? '')}">`;
  }
  const tag = d.scope === 'physical' ? '<span class="tag-physical">kun headsett</span>'
    : d.scope === 'gui-only' ? '<span class="tag-gui">annet program</span>' : '';
  const sessionTag = d.persistent === false
    ? '<span class="tag-gui" title="Simulatoren nullstiller denne ved oppstart">kun denne okta</span>' : '';
  const err = d.error ? `<div class="settings-desc">${esc(d.error)}</div>` : '';
  return `<div class="settings-row">
    <div>
      <div class="settings-label">${esc(d.label)}
        ${d.requires_restart ? '<span class="tag-gui">krever omstart</span>' : ''}${sessionTag}${tag}</div>
      <div class="settings-desc">${esc(d.description || '')}</div>${err}
    </div>
    <div class="settings-control">${control}</div>
  </div>`;
}

function settingsView(group) {
  const rows = state.settings.filter(s => s.group === group);
  const editable = rows.filter(r => r.scope === 'app').length;
  return {
    html: `
      <div class="card">
        <div class="card-head">
          <div><div class="card-title">${esc(group)}</div>
            <div class="card-sub">${rows.length} innstillinger · ${editable} kan endres av appen</div></div>
        </div>
        <div id="settings-list">${rows.map(settingRow).join('') || '<div class="empty">Ingen innstillinger i denne gruppen.</div>'}</div>
      </div>
      <div class="hint" style="margin-top:12px">
        Endringer verifiseres ved å lese verdien tilbake fra filen etter skriving.
        Innstillinger merket «kun headsett» eller «annet program» kan ikke endres her –
        de vises bare, slik at du vet hva som faktisk gjelder.
      </div>`,
    mount() {
      document.querySelectorAll('[data-set]').forEach(el => {
        el.addEventListener('change', () => guard(async () => {
          const id = el.dataset.set;
          const r = await call('setting_set', { setting_id: id, value: el.value, reason: 'Endret i GUI' });
          if (r && r.ok) {
            toast(`${id}: ${r.old} → ${r.new} (verifisert)`, 'ok');
          } else {
            toast((r && r.error) || 'Kunne ikke endre', 'danger');
          }
          await loadSettings();
          render();
        }));
      });
    },
  };
}

views.msfs = async () => settingsView('MSFS 2024');
views.dlss = async () => settingsView('DLSS');
views.ofxr = async () => {
  const v = settingsView('OFXR Bridge');
  const st = state.overview?.ofxr?.status || {};
  const tray = state.overview?.ofxr?.tray || {};
  const extra = `
    <div class="grid c2" style="margin-top:14px">
      <div class="card">
        <div class="card-head"><div class="card-title">Live status.json</div>
          ${pill(tray.running ? 'tray kjører' : 'tray stoppet', tray.running ? 'ok' : 'warn')}</div>
        <div class="kv">
          <div class="k">Armert</div><div class="v">${esc(st.armed)}</div>
          <div class="k">Multiplikator</div><div class="v">${esc(st.multiplier)}×</div>
          <div class="k">Genererer</div><div class="v">${esc(st.generating)}</div>
          <div class="k">Native FPS</div><div class="v">${fmt(st.app_fps)}</div>
          <div class="k">Levert FPS</div><div class="v">${fmt(st.output_fps)}</div>
          <div class="k">Frisk (alder)</div><div class="v">${st.age_s != null ? st.age_s + ' s' : '–'}</div>
          <div class="k">Fil</div><div class="v" style="font-size:10px">${esc(st.path || '')}</div>
        </div>
        <div class="btn-row" style="margin-top:12px">
          <button class="btn" id="btn-ofxr-start">Start tray</button>
          <button class="btn" id="btn-ofxr-stop">Stopp tray</button>
        </div>
      </div>
      <div class="card">
        <div class="card-head"><div class="card-title">Slik leses tallene</div></div>
        <div class="hint">
          <b>Native FPS</b> er bildene spillet faktisk rendrer.<br>
          <b>Levert VR-FPS</b> er bildene headsettet faktisk får – inkludert genererte bilder.<br>
          <b>Multiplikator</b> er hvor mange bilder OFXR lager per ekte bilde.<br><br>
          Hvis <span class="mono">native × multiplikator</span> er høyere enn levert FPS, rekker
          ikke GPU-en å generere alle bildene. Da hjelper det å senke spillets last, ikke å
          øke multiplikatoren.
        </div>
      </div>
    </div>`;
  return { html: v.html + extra, mount() {
    v.mount();
    $('#btn-ofxr-start')?.addEventListener('click', () => guard(async () => {
      const r = await call('conflicts'); // ingen direkte metode: bruk setting for aa verifisere
      toast('OFXR tray styres via Oppsett/AI i denne versjonen. Bruk tray-ikonet i Windows.',
        'warn');
    }));
  }};
};

views.vd = async () => {
  const vd = state.overview?.virtual_desktop || {};
  const rows = state.settings.filter(s => s.group === 'Virtual Desktop');
  return {
    html: `
      <div class="grid c2">
        <div class="card">
          <div class="card-head"><div class="card-title">Virtual Desktop</div></div>
          <div class="kv">
            <div class="k">Streamer-versjon</div><div class="v">${esc(vd.streamer_version || '–')}</div>
            <div class="k">OpenXR-runtime (register)</div><div class="v">${esc(vd.openxr_runtime ?? '–')}</div>
            <div class="k">Foretrukket codec</div><div class="v">${esc(vd.preferred_codec ?? '–')}</div>
            <div class="k">Siste tilkobling</div><div class="v">${esc(vd.last_connect || '–')}</div>
          </div>
          <div class="hint" style="margin-top:10px">${esc(vd.note || '')}</div>
        </div>
        <div class="card">
          <div class="card-head"><div class="card-title">Målkonfigurasjon</div></div>
          <div class="hint">
            90 Hz · VR Graphics Quality <b>Ultra</b> · SSW <b>av</b> · Sharpening <b>50 %</b> ·
            Performance Overlay <b>på</b> under testing.<br><br>
            Disse settes i headsettet eller i VD-menyen og kan ikke skrives fra Windows.
            Appen viser dem som «kun headsett» slik at det er tydelig hva som gjelder.
          </div>
        </div>
      </div>
      <div class="sec-title">Innstillinger</div>
      <div class="card">${rows.map(settingRow).join('') || '<div class="empty">–</div>'}</div>`,
    mount() {},
  };
};

views.glass = async () => {
  let gs = {};
  try { gs = await call('glass_status'); } catch {}
  const rows = state.settings.filter(s => s.group === 'Glass Cockpit Fix');
  const status = gs.status_text ? `<pre class="mono" style="white-space:pre-wrap;font-size:11px;color:#A7B4C2;margin:0">${esc(gs.status_text)}</pre>` : '<div class="empty">Ingen statusfil funnet.</div>';
  const log = (gs.log_tail || []).slice(-14).map(l => `<div class="log-line">${esc(l)}</div>`).join('') || '<div class="empty">Ingen logg.</div>';
  return {
    html: `
      <div class="grid c2">
        <div class="card">
          <div class="card-head"><div class="card-title">Installasjon</div>
            ${pill(gs.installed ? (gs.variant || 'installert') : 'ikke installert', gs.installed ? 'ok' : 'danger')}</div>
          <div class="kv">
            <div class="k">Ini</div><div class="v" style="font-size:10px">${esc(gs.ini || '–')}</div>
            <div class="k">Logg</div><div class="v" style="font-size:10px">${esc(gs.log_path || '–')}</div>
          </div>
          <div class="sec-title" style="margin-top:14px">Innstillinger</div>
          ${rows.map(settingRow).join('') || '<div class="empty">–</div>'}
        </div>
        <div class="card">
          <div class="card-head"><div class="card-title">Status fra fiksen</div></div>
          <div style="max-height:260px;overflow:auto">${status}</div>
          <div class="sec-title">Siste logglinjer</div>
          <div style="max-height:200px;overflow:auto">${log}</div>
        </div>
      </div>`,
    mount() {
      document.querySelectorAll('[data-set]').forEach(el => {
        el.addEventListener('change', () => guard(async () => {
          await call('setting_set', { setting_id: el.dataset.set, value: el.value, reason: 'GUI' });
          await loadSettings(); render();
        }));
      });
    },
  };
};

views.optishade = async () => {
  let os_ = {};
  try { os_ = await call('optishade_status'); } catch {}
  return {
    html: `
      <div class="card">
        <div class="card-head"><div class="card-title">OptiShade</div>
          ${pill(os_.installed ? 'installert' : 'ikke installert', os_.installed ? 'ok' : 'warn')}</div>
        <div class="kv">
          <div class="k">Installasjonsmappe</div><div class="v" style="font-size:10px">${esc(os_.install_path || '–')}</div>
          <div class="k">Installer lastet ned</div><div class="v">${os_.installer_downloaded ? 'ja' : 'nei'}</div>
          <div class="k">Fil</div><div class="v" style="font-size:10px">${esc(os_.installer_path || '–')}</div>
          <div class="k">Signert</div><div class="v">${os_.installer_signed ? 'ja' : 'nei (forventet)'}</div>
        </div>
      </div>
      <div class="card" style="margin-top:14px">
        <div class="card-head"><div class="card-title">Hvorfor installeres den ikke automatisk?</div></div>
        <div class="hint">
          Installasjonsprogrammet er <b>usignert</b> og åpner et eget vindu der du må godta
          en brukeravtale og velge komponenter. Det kan og skal ikke en automatisk prosess
          gjøre på dine vegne.<br><br>
          <b>Viktig når du installerer:</b><br>
          1. Slett <span class="mono">E:\\SteamLibrary\\steamapps\\common\\MSFS2024\\dxgi.dll</span> først,
          slik at Glass Cockpit Fix ikke finnes i to varianter.<br>
          2. Aktiver <b>Glass Cockpit</b>-komponenten.<br>
          3. La <b>OptiMFG</b> stå <b>av</b> – det er en andre frame generator og kan ikke kjøre
          samtidig med OFXR Bridge.<br>
          4. Ikke aktiver Neural Rendering (DLSS 5).
        </div>
      </div>`,
    mount() {},
  };
};

/* ---- Benchmark ---- */
views.benchmark = async () => {
  const results = await call('benchmark_results', { limit: 25 });
  const av = state.overview?.availability || {};
  const scenarios = state.overview?.scenarios || [];
  const rows = results.map(b => {
    const m = parseMaybeJson(b.metrics_json ?? b.metrics);
    return `<tr>
      <td>#${b.id}</td><td>${esc(b.name)}</td><td>${esc(b.scenario || '–')}</td>
      <td class="num">${fmt(m.native_fps_avg)}</td>
      <td class="num">${fmt(m.output_fps_avg)}</td>
      <td class="num">${fmt(m.native_fps_p1_low)}</td>
      <td class="num">${fmt(m.latency_avg_ms)}</td>
      <td class="num">${fmt(m.vram_avg_mb, 0)}</td>
      <td>${pill(b.verdict || '–', b.verdict === 'gyldig' ? 'ok' : 'warn')}</td></tr>`;
  }).join('') || '<tr><td colspan="9" class="muted">Ingen benchmarks ennå</td></tr>';

  return {
    html: `
      <div class="card">
        <div class="card-head"><div><div class="card-title">Ny benchmark</div>
          <div class="card-sub">${av.vr_session ? 'VR-sesjon aktiv – målingene blir gyldige' : 'Ingen VR-sesjon – resultatet blir merket utilstrekkelig'}</div></div>
          ${pill(av.vr_session ? 'VR aktiv' : 'VR mangler', av.vr_session ? 'ok' : 'warn')}</div>
        <div class="form-row">
          <label class="field">Navn<input id="b-name" value="Gate ENGM"></label>
          <label class="field">Scenario<select id="b-scenario">
            <option value="">(velg)</option>
            ${scenarios.map(s => `<option>${esc(s)}</option>`).join('')}</select></label>
          <label class="field">Fly<input id="b-aircraft" placeholder="Cessna 172 G1000"></label>
          <label class="field">Flyplass<input id="b-airport" placeholder="ENGM"></label>
          <label class="field">Vær<input id="b-weather" placeholder="Clear, 12:00"></label>
          <label class="field">Varighet (s)<input id="b-seconds" type="number" value="60"></label>
        </div>
        <div class="btn-row" style="margin-top:12px">
          <button class="btn primary" id="b-start">Start benchmark</button>
          <button class="btn" id="b-stop">Stopp</button>
          <span class="muted" id="b-state">${av.logging ? `logger (tur ${av.flight_id})` : 'ikke aktiv'}</span>
        </div>
      </div>

      <div class="sec-title">Resultater</div>
      <div class="card"><div class="table-wrap">
        <table><thead><tr><th>#</th><th>Navn</th><th>Scenario</th>
          <th class="num">Native</th><th class="num">Levert</th><th class="num">1 % low</th>
          <th class="num">Lat ms</th><th class="num">VRAM</th><th>Verdikt</th></tr></thead>
          <tbody>${rows}</tbody></table></div></div>

      <div class="sec-title">Sammenlign</div>
      <div class="card">
        <div class="btn-row">
          <input id="c-a" type="number" placeholder="Benchmark A" style="width:130px">
          <input id="c-b" type="number" placeholder="Benchmark B" style="width:130px">
          <button class="btn" id="c-run">Sammenlign</button>
        </div>
        <div id="c-out" style="margin-top:12px"></div>
      </div>`,
    mount() {
      $('#b-start')?.addEventListener('click', () => guard(async () => {
        const r = await call('benchmark_start', {
          name: $('#b-name').value || 'Benchmark',
          scenario: $('#b-scenario').value,
          aircraft: $('#b-aircraft').value,
          airport: $('#b-airport').value,
          weather: $('#b-weather').value,
        });
        if (!r.ok) return toast(r.error, 'danger');
        toast(`Benchmark #${r.benchmark_id} startet`, 'ok');
        const secs = Number($('#b-seconds').value) || 60;
        setTimeout(async () => {
          await guard(async () => {
            const res = await call('benchmark_stop', {});
            toast(res.ok ? 'Benchmark ferdig – gyldig' :
              `Ferdig, men utilstrekkelig: ${(res.warnings || []).join('; ')}`,
              res.ok ? 'ok' : 'warn');
            render();
          });
        }, secs * 1000);
      }));
      $('#b-stop')?.addEventListener('click', () => guard(async () => {
        const res = await call('benchmark_stop', {});
        toast(res.ok ? 'Benchmark ferdig' : `Utilstrekkelig: ${(res.warnings || []).join('; ')}`,
          res.ok ? 'ok' : 'warn');
        render();
      }));
      $('#c-run')?.addEventListener('click', () => guard(async () => {
        const a = Number($('#c-a').value), b = Number($('#c-b').value);
        const r = await call('benchmark_compare', { a, b });
        if (!r.ok) return toast(r.error, 'danger');
        $('#c-out').innerHTML = `<table><thead><tr><th>Måling</th><th class="num">A</th>
          <th class="num">B</th><th class="num">Endring</th></tr></thead><tbody>
          ${Object.entries(r.deltas).map(([k, v]) => `<tr><td>${esc(k)}</td>
            <td class="num">${fmt(v.a, 2)}</td><td class="num">${fmt(v.b, 2)}</td>
            <td class="num">${v.pct == null ? '–' : (v.pct > 0 ? '+' : '') + fmt(v.pct, 1) + ' %'}</td></tr>`).join('')}
          </tbody></table>`;
      }));
    },
  };
};

/* ---- Profiler ---- */
views.profiles = async () => {
  const profs = await call('profiles_list');
  const rows = profs.map(p => `<tr>
    <td>${esc(p.name)}</td><td>${p.builtin ? pill('innebygd', 'accent') : pill('egen')}</td>
    <td class="num">${Object.keys(p.settings || {}).length}</td>
    <td>${esc(p.description || '')}</td>
    <td><button class="btn" data-apply="${esc(p.name)}">Bruk</button></td></tr>`).join('');
  return {
    html: `
      <div class="card">
        <div class="card-head"><div class="card-title">Profiler</div></div>
        <div class="table-wrap"><table><thead><tr><th>Navn</th><th>Type</th>
          <th class="num">Innstillinger</th><th>Beskrivelse</th><th></th></tr></thead>
          <tbody>${rows || '<tr><td colspan="5" class="muted">Ingen</td></tr>'}</tbody></table></div>
        <div class="btn-row" style="margin-top:12px">
          <input id="p-name" placeholder="Navn på ny profil" style="width:220px">
          <button class="btn primary" id="p-save">Lagre nåværende som profil</button>
        </div>
      </div>`,
    mount() {
      document.querySelectorAll('[data-apply]').forEach(b => b.addEventListener('click', () =>
        guard(async () => {
          const r = await call('profile_apply', { name: b.dataset.apply });
          toast(r.ok ? `Brukte profil «${r.profile}» (${r.applied} innstillinger)` :
            `Delvis: ${JSON.stringify(r.failed || r.error)}`, r.ok ? 'ok' : 'warn');
          await loadSettings(); render();
        })));
      $('#p-save')?.addEventListener('click', () => guard(async () => {
        const name = $('#p-name').value.trim();
        if (!name) return toast('Skriv et navn', 'warn');
        await call('profile_save', { name, description: 'Lagret fra GUI' });
        toast(`Profil «${name}» lagret`, 'ok'); render();
      }));
    },
  };
};

/* ---- AI ---- */
views.ai = async () => {
  const st = await call('optimize_status');
  const recs = await call('recommendations');
  const av = state.overview?.availability || {};
  const logHtml = (st.log || []).slice(-14).map(l => {
    const cls = l.kind === 'keep' ? 'keep' : l.kind === 'revert' ? 'revert'
      : l.kind === 'error' ? 'error' : '';
    return `<div class="log-line ${cls}"><span class="t">${esc((l.ts || '').slice(11, 19))}</span>${esc(l.message)}</div>`;
  }).join('') || '<div class="empty">Ingen aktivitet ennå.</div>';
  const recHtml = recs.map(r => `<div class="rec ${r.severity}">
      <div class="rec-title">${esc(r.title)}</div>
      <div class="rec-body">${esc(r.rationale)}</div>
      ${r.setting ? `<div class="rec-meta">${esc(r.setting)}: ${esc(r.current ?? '–')} → ${esc(r.suggested)}</div>` : ''}
      ${r.verify ? `<div class="rec-meta">Verifiser: ${esc(r.verify)}</div>` : ''}
    </div>`).join('') || '<div class="empty">Ingen anbefalinger.</div>';

  return {
    html: `
      <div class="card">
        <div class="card-head"><div><div class="card-title">AI-optimalisering</div>
          <div class="card-sub">Mål → flaskehals → endring → ny måling → behold eller reverser</div></div>
          ${pill(st.state, st.running ? 'accent' : '')}</div>
        ${av.vr_session ? '' : `<div class="hint" style="color:#F5A524;margin-bottom:10px">
          Ingen VR-sesjon. Optimalisering nekter å kjøre uten ekte VR-data – den vil ikke gjette.</div>`}
        <div class="form-row">
          <label class="field">Maks steg<input id="o-steps" type="number" value="3"></label>
          <label class="field">Måletid per steg (s)<input id="o-secs" type="number" value="60"></label>
          <label class="field">Min forbedring (%)<input id="o-thr" type="number" value="2"></label>
        </div>
        <div class="btn-row" style="margin-top:12px">
          <button class="btn primary" id="o-start" ${av.vr_session ? '' : 'disabled'}>Start optimalisering</button>
          <button class="btn danger" id="o-stop">Stopp</button>
          <span class="muted" id="o-step">${esc(st.current_step || '')}</span>
        </div>
      </div>
      <div class="grid c2" style="margin-top:14px">
        <div class="card"><div class="card-head"><div class="card-title">Fremdrift</div></div>${logHtml}
          <div class="kv" style="margin-top:10px"><div class="k">Beholdt</div><div class="v">${st.kept}</div>
          <div class="k">Reversert</div><div class="v">${st.reverted}</div></div></div>
        <div class="card"><div class="card-head"><div class="card-title">Anbefalinger</div></div>${recHtml}</div>
      </div>`,
    mount() {
      $('#o-start')?.addEventListener('click', () => guard(async () => {
        const r = await call('optimize_start', {
          max_steps: Number($('#o-steps').value) || 3,
          measure_seconds: Number($('#o-secs').value) || 60,
          min_improvement_pct: Number($('#o-thr').value) || 2,
        });
        toast(r.ok ? 'Optimalisering startet' : r.error, r.ok ? 'ok' : 'danger');
        setTimeout(render, 1200);
      }));
      $('#o-stop')?.addEventListener('click', () => guard(async () => {
        await call('optimize_stop'); toast('Stopper etter inneværende steg', 'warn'); render();
      }));
    },
  };
};

/* ---- Historikk ---- */
views.history = async () => {
  const [changes, flights] = await Promise.all([
    call('history_changes', { limit: 100 }), call('history_flights', { limit: 50 })]);
  const ch = changes.map(c => `<tr>
    <td class="mono">${esc((c.ts_utc || '').slice(0, 19))}</td>
    <td>${esc(c.actor)}</td><td>${esc(c.setting)}</td>
    <td class="mono">${esc(c.old_value ?? '–')} → ${esc(c.new_value ?? '–')}</td>
    <td>${c.verified ? pill('verifisert', 'ok') : pill('uverifisert', 'warn')}</td>
    <td>${c.kept == null ? '–' : (c.kept ? pill('beholdt', 'ok') : pill('reversert', 'warn'))}</td></tr>`).join('')
    || '<tr><td colspan="6" class="muted">Ingen endringer</td></tr>';
  const fl = flights.map(f => `<tr><td>#${f.id}</td>
    <td class="mono">${esc((f.started_utc || '').slice(0, 19))}</td>
    <td>${esc(f.aircraft || '–')}</td><td>${esc(f.airport || '–')}</td>
    <td>${esc(f.weather || '–')}</td><td>${esc(f.phase || '–')}</td></tr>`).join('')
    || '<tr><td colspan="6" class="muted">Ingen turer</td></tr>';
  return {
    html: `
      <div class="card"><div class="card-head"><div class="card-title">Endringshistorikk</div></div>
        <div class="table-wrap"><table><thead><tr><th>Tid</th><th>Aktør</th><th>Innstilling</th>
          <th>Før → etter</th><th>Status</th><th>Utfall</th></tr></thead><tbody>${ch}</tbody></table></div></div>
      <div class="sec-title">Flyturer</div>
      <div class="card"><div class="table-wrap"><table><thead><tr><th>#</th><th>Start</th>
        <th>Fly</th><th>Flyplass</th><th>Vær</th><th>Fase</th></tr></thead><tbody>${fl}</tbody></table></div></div>`,
    mount() {},
  };
};

/* ---- Sikkerhetskopier ---- */
views.backups = async () => {
  const list = await call('backups_list');
  const rows = list.map(b => `<tr><td>${esc(b.name)}</td><td class="num">${b.files}</td>
    <td class="mono">${esc(b.when)}</td><td class="mono" style="font-size:10px">${esc(b.path)}</td></tr>`).join('')
    || '<tr><td colspan="4" class="muted">Ingen sikkerhetskopier</td></tr>';
  return {
    html: `
      <div class="card">
        <div class="card-head"><div><div class="card-title">Sikkerhetskopier</div>
          <div class="card-sub">Konfigurasjoner og DLL-er tas vare på før hver endring</div></div>
          <button class="btn primary" id="bk-new">Lag ny</button></div>
        <div class="table-wrap"><table><thead><tr><th>Navn</th><th class="num">Filer</th>
          <th>Tid</th><th>Sti</th></tr></thead><tbody>${rows}</tbody></table></div>
      </div>
      <div class="card" style="margin-top:14px">
        <div class="card-head"><div class="card-title">Rollback</div></div>
        <div class="hint">Reverserer den siste registrerte innstillingsendringen ved å skrive
          den gamle verdien tilbake og verifisere at den faktisk står der.</div>
        <div class="btn-row" style="margin-top:10px">
          <button class="btn danger" id="rb-last">Reverser siste endring</button>
        </div>
      </div>`,
    mount() {
      $('#bk-new')?.addEventListener('click', () => guard(async () => {
        const r = await call('backup_create');
        toast(`Sikkerhetskopi: ${r.path}`, 'ok'); render();
      }));
      $('#rb-last')?.addEventListener('click', () => guard(async () => {
        const r = await call('rollback_last');
        toast(r.ok ? `Reversert: ${r.old} → ${r.new}` : (r.error || 'Ingen endring'),
          r.ok ? 'ok' : 'warn');
        await loadSettings(); render();
      }));
    },
  };
};

/* ------------------------------------------------------------------ render */
async function loadOverview() {
  state.overview = await call('overview');
}
async function loadSettings() {
  state.settings = await call('settings_list');
}

async function render() {
  const fn = views[state.page];
  if (!fn) return;
  $('#view').innerHTML = '<div class="empty">Laster …</div>';
  try {
    if (!state.overview) await loadOverview();
    if (!state.settings.length) await loadSettings();
    const v = await fn();
    $('#view').innerHTML = v.html;
    if (v.mount) v.mount();
    renderPills();
    const av = state.overview?.availability || {};
    $('#foot-state').textContent = av.logging ? 'Logger' : (av.vr_session ? 'VR aktiv' : 'Klar');
    $('#foot-dot').className = 'dot ' + (av.vr_session ? 'ok' : 'warn');
    $('#foot-version').textContent = `v${state.overview?.app?.version || '–'} · ${av.gpu_name || ''}`;
  } catch (e) {
    $('#view').innerHTML = `<div class="card"><div class="rec high">
      <div class="rec-title">Kunne ikke laste</div>
      <div class="rec-body">${esc(e.message)}</div></div></div>`;
  }
}

async function boot() {
  buildNav();
  setActive('overview');
  await render();
  setInterval(async () => {
    try { await loadOverview(); renderPills(); } catch {}
  }, 4000);
  setInterval(refreshLive, 1000);
  refreshLive();
}

window.addEventListener('pywebviewready', boot, { once: true });
window.addEventListener('DOMContentLoaded', () => {
  setTimeout(() => { if (!state.overview) boot(); }, 700);
});
