"""Editor page (P16-T07, D-09): one self-contained HTML document generated from Python.

The JavaScript only draws the plan from GET /api/instance, sends moves to POST /api/move, starts and watches
comparison jobs and shows the report that ``fms compare --html`` wrote (GET /api/jobs/<id>/report). It never
checks admissibility, computes metrics or decides a verdict: every rule lives in Python (fms.layout.move,
fms.layout.compare, fms.editor.report). The page carries no external resource and no "://" at all.
"""
import html
import json

from fms.editor import strings
from fms.layout.compare import PICK_POLICIES, VEHICLE_POLICIES

TEXT_KEYS = ('EDITOR_PAGE_NOTE', 'EDITOR_PLAN_HEADING', 'EDITOR_PLAN_HINT', 'EDITOR_RESET', 'EDITOR_COMPARE',
             'EDITOR_BUDGET_LABEL', 'EDITOR_CANCEL', 'EDITOR_AB_HEADING', 'EDITOR_MOVE_ACCEPTED',
             'EDITOR_MOVE_REJECTED', 'EDITOR_MOVE_ERROR', 'EDITOR_RESET_DONE', 'EDITOR_JOB_STARTED',
             'EDITOR_JOB_STATE', 'EDITOR_JOB_ERROR', 'EDITOR_REPORT_TITLE', 'EDITOR_LEGEND',
             'EDITOR_POLICY_A_LABEL', 'EDITOR_POLICY_B_LABEL', 'EDITOR_POLICY_NONE_A', 'EDITOR_POLICY_NONE_B',
             'EDITOR_POLICY_HELP')

STYLE = """
body{font-family:sans-serif;margin:1em;color:#222}
#plan{border:1px solid #999;background:#fafafa;width:100%;max-width:1100px;height:auto;touch-action:none}
#plan .machine,#plan .arm{cursor:grab}
#plan text{font-size:0.45px;pointer-events:none}
#move-status{min-height:1.5em;margin:0.5em 0;white-space:pre-wrap}
#move-status.rejected{color:#a00}
#move-status.accepted{color:#060}
#controls{margin:0.5em 0}
#ab-panel{margin-top:1em;border-top:1px solid #999;padding-top:0.5em}
#ab-panel iframe{width:100%;height:900px;border:1px solid #ccc}
.hint{color:#555;font-size:0.9em}
"""

SCRIPT = """
const T = __TEXTS__;
const token = new URLSearchParams(location.search).get('token') || '';
const svg = document.getElementById('plan');
const moveStatus = document.getElementById('move-status');
const jobStatus = document.getElementById('job-status');
const cancelButton = document.getElementById('cancel');
const compareButton = document.getElementById('compare');
const reportBox = document.getElementById('report');
let inst = null, drag = null, jobId = null, poll = null;

function api(method, path, body) {
  const opts = {method: method, headers: {'X-FMS-Token': token}};
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  return fetch(path, opts).then(r => r.json().then(d => ({status: r.status, body: d})));
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function sy(y) { return inst.layout.height - y; }

function circle(cls, x, y, r, extra) {
  return '<circle class="' + cls + '" cx="' + x + '" cy="' + sy(y) + '" r="' + r + '"' + (extra || '') + '></circle>';
}

function label(x, y, text) {
  return '<text x="' + x + '" y="' + sy(y) + '" text-anchor="middle" dominant-baseline="middle">' + esc(text) + '</text>';
}

function draw() {
  const L = inst.layout;
  svg.setAttribute('viewBox', '0 0 ' + L.width + ' ' + L.height);
  let s = '<rect x="0" y="0" width="' + L.width + '" height="' + L.height + '" fill="#fff" stroke="#999" stroke-width="0.05"></rect>';
  (inst.obstacles || []).forEach(o => {
    if (o.position && o.radius) s += circle('obstacle', o.position[0], o.position[1], o.radius, ' fill="#555"');
  });
  (inst.parking_slots || []).forEach(p => {
    s += circle('parking', p.position[0], p.position[1], p.radius, ' fill="none" stroke="#bbb" stroke-width="0.04"');
  });
  (inst.docks || []).forEach(d => {
    s += '<rect class="dock" x="' + (d.position[0] - d.radius) + '" y="' + (sy(d.position[1]) - d.radius) +
      '" width="' + 2 * d.radius + '" height="' + 2 * d.radius + '" fill="#dde8ff" stroke="#46c" stroke-width="0.04"></rect>';
    s += label(d.position[0], d.position[1], d.id);
  });
  ['source', 'sink'].forEach(k => {
    if (L[k]) {
      s += circle(k, L[k][0], L[k][1], 0.4, ' fill="#ffd" stroke="#aa0" stroke-width="0.05"');
      s += label(L[k][0], L[k][1], k);
    }
  });
  (inst.arms || []).forEach(a => {
    s += circle('reach', a.position[0], a.position[1], a.reach, ' fill="none" stroke="#c80" stroke-dasharray="0.15 0.1" stroke-width="0.04"');
  });
  (inst.buffers || []).forEach(b => {
    s += circle('buffer', b.position[0], b.position[1], b.radius, ' fill="#9c9" stroke="#363" stroke-width="0.03"');
  });
  (inst.machines || []).forEach(m => {
    s += '<g class="machine" data-kind="machine" data-id="' + esc(m.id) + '">' +
      circle('body', m.position[0], m.position[1], m.radius, ' fill="#8ab" stroke="#246" stroke-width="0.05"') +
      label(m.position[0], m.position[1], m.id) + '</g>';
  });
  (inst.arms || []).forEach(a => {
    s += '<g class="arm" data-kind="arm" data-id="' + esc(a.id) + '">' +
      circle('body', a.position[0], a.position[1], Math.max(a.radius, 0.3), ' fill="#fb6" stroke="#a50" stroke-width="0.05"') +
      label(a.position[0], a.position[1], a.id) + '</g>';
  });
  svg.innerHTML = s;
}

function load() {
  return api('GET', '/api/instance').then(r => { inst = r.body.instance; draw(); });
}

function toModel(evt) {
  const pt = svg.createSVGPoint();
  pt.x = evt.clientX;
  pt.y = evt.clientY;
  const p = pt.matrixTransform(svg.getScreenCTM().inverse());
  return [Math.round(p.x * 100) / 100, Math.round((inst.layout.height - p.y) * 100) / 100];
}

svg.addEventListener('pointerdown', evt => {
  const g = evt.target.closest('[data-kind]');
  if (!g || !inst) return;
  drag = {g: g, kind: g.getAttribute('data-kind'), id: g.getAttribute('data-id'), start: toModel(evt), at: null};
  svg.setPointerCapture(evt.pointerId);
  evt.preventDefault();
});

svg.addEventListener('pointermove', evt => {
  if (!drag) return;
  drag.at = toModel(evt);
  const dx = drag.at[0] - drag.start[0], dy = -(drag.at[1] - drag.start[1]);
  drag.g.setAttribute('transform', 'translate(' + dx + ' ' + dy + ')');
});

svg.addEventListener('pointerup', evt => {
  if (!drag) return;
  const d = drag;
  drag = null;
  if (!d.at) { d.g.removeAttribute('transform'); return; }
  const list = d.kind === 'machine' ? inst.machines : inst.arms;
  const item = list.find(e => e.id === d.id);
  const x = Math.round((item.position[0] + d.at[0] - d.start[0]) * 100) / 100;
  const y = Math.round((item.position[1] + d.at[1] - d.start[1]) * 100) / 100;
  api('POST', '/api/move', {kind: d.kind, id: d.id, x: x, y: y}).then(r => {
    if (r.status !== 200) {
      moveStatus.className = 'rejected';
      moveStatus.textContent = T.EDITOR_MOVE_ERROR + ' ' + (r.body.error || r.status);
    } else if (r.body.status === 'ACCEPTED') {
      moveStatus.className = 'accepted';
      moveStatus.textContent = T.EDITOR_MOVE_ACCEPTED.replace('%s', d.id).replace('%s', x + ', ' + y);
    } else {
      moveStatus.className = 'rejected';
      moveStatus.textContent = T.EDITOR_MOVE_REJECTED.replace('%s', d.id).replace('%s', x + ', ' + y) + '\\n' +
        r.body.reasons.map(e => '- ' + e.code + ': ' + e.detail).join('\\n');
    }
    return load();
  });
});

document.getElementById('reset').addEventListener('click', () => {
  api('POST', '/api/reset').then(r => {
    inst = r.body.instance;
    draw();
    moveStatus.className = '';
    moveStatus.textContent = T.EDITOR_RESET_DONE;
  });
});

function showJob(job) {
  jobStatus.textContent = T.EDITOR_JOB_STATE.replace('%s', job.state).replace('%s', job.exit_code === null ? '-' : job.exit_code);
  cancelButton.disabled = job.state !== 'RUNNING';
  compareButton.disabled = job.state === 'RUNNING';
  if (job.state === 'RUNNING') return;
  clearInterval(poll);
  poll = null;
  if (job.state === 'DONE') {
    reportBox.innerHTML = '<iframe title="' + esc(T.EDITOR_REPORT_TITLE) + '" src="/api/jobs/' + job.job_id +
      '/report?token=' + encodeURIComponent(token) + '"></iframe>';
  }
}

function watch() {
  api('GET', '/api/jobs/' + jobId).then(r => { if (r.status === 200) showJob(r.body); });
}

compareButton.addEventListener('click', () => {
  const budget = Number(document.getElementById('budget').value);
  const policyA = document.getElementById('policy-a').value || null;
  const policyB = document.getElementById('policy-b').value || null;
  reportBox.innerHTML = '';
  api('POST', '/api/compare', {budget_seconds: budget, policy_a: policyA, policy_b: policyB}).then(r => {
    if (r.status !== 202) {
      jobStatus.textContent = T.EDITOR_JOB_ERROR + ' ' + (r.body.error || r.status);
      return;
    }
    jobId = r.body.job_id;
    jobStatus.textContent = T.EDITOR_JOB_STARTED;
    compareButton.disabled = true;
    cancelButton.disabled = false;
    poll = setInterval(watch, 1000);
  });
});

cancelButton.addEventListener('click', () => {
  if (jobId) api('POST', '/api/jobs/' + jobId + '/cancel').then(r => { if (r.status === 200) showJob(r.body); });
});

load();
"""

BODY = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>{style}</style></head>
<body><h1>{title}</h1><p class="hint">{note}</p>
<h2>{plan_heading}</h2><p class="hint">{hint}</p><p class="hint">{legend}</p>
<svg id="plan" viewBox="0 0 1 1"></svg>
<div id="move-status" role="status"></div>
<div id="controls"><button type="button" id="reset">{reset}</button>
<label>{budget_label} <input type="number" id="budget" min="0.1" step="0.1" value="5"></label>
<label>{policy_a_label} <select id="policy-a">{options_a}</select></label>
<label>{policy_b_label} <select id="policy-b">{options_b}</select></label>
<button type="button" id="compare">{compare}</button>
<button type="button" id="cancel" disabled>{cancel}</button> <span id="job-status"></span></div>
<p class="hint">{policy_help}</p>
<section id="ab-panel"><h2>{ab_heading}</h2><div id="report"></div></section>
<script>{script}</script></body></html>
"""


def _texts_json():
    texts = {key: getattr(strings, key) for key in TEXT_KEYS}
    return json.dumps(texts, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')


def _options(none_label):
    e = lambda s: html.escape(s, quote=True)  # noqa: E731
    combos = ['%s:%s' % (pick, vehicle) for pick in PICK_POLICIES for vehicle in VEHICLE_POLICIES]
    return ''.join('<option value="%s">%s</option>' % (e(value), e(label))
                   for value, label in [('', none_label)] + [(c, c) for c in combos])


def render_page():
    """Return the editor page (str). It is the same for every request of a session."""
    e = lambda s: html.escape(s, quote=True)  # noqa: E731
    return BODY.format(title=e(strings.EDITOR_TITLE), style=STYLE, note=e(strings.EDITOR_PAGE_NOTE),
                       plan_heading=e(strings.EDITOR_PLAN_HEADING), hint=e(strings.EDITOR_PLAN_HINT),
                       legend=e(strings.EDITOR_LEGEND), reset=e(strings.EDITOR_RESET),
                       budget_label=e(strings.EDITOR_BUDGET_LABEL), compare=e(strings.EDITOR_COMPARE),
                       cancel=e(strings.EDITOR_CANCEL), ab_heading=e(strings.EDITOR_AB_HEADING),
                       policy_a_label=e(strings.EDITOR_POLICY_A_LABEL),
                       policy_b_label=e(strings.EDITOR_POLICY_B_LABEL), policy_help=e(strings.EDITOR_POLICY_HELP),
                       options_a=_options(strings.EDITOR_POLICY_NONE_A),
                       options_b=_options(strings.EDITOR_POLICY_NONE_B),
                       script=SCRIPT.replace('__TEXTS__', _texts_json()))
