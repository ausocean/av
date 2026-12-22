'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
let step = 0, statusData = null, busy = false, inspectionBusy = false, live = false, livePending = null, currentFrame = null, trialFrame = null;
let points = { left: [], right: [] }, viewImages = {}, drag = null, currentROI = null;
const setup = $('#setup'), message = $('#message');
const splitDescription = $('#split-description').textContent;

function notice(text, error = false) {
  message.textContent = text;
  message.classList.toggle('error', error);
}

async function request(path, data) {
  const response = await fetch('/wizard/' + path, data === undefined ? { cache: 'no-store' } : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  if (!response.headers.get('content-type')?.includes('application/json'))
    throw Error('Wizard API unavailable. Open the HTTP preview server, not a local HTML file.');
  const value = await response.json();
  if (!response.ok)
    throw Error(value.error || 'Wizard request failed');
  return value;
}

async function action(name, data = {}) {
  if (busy)
    throw Error('Wait for the current action');
  busy = true;
  try {
    return await request(name, data);
  }
  finally {
    busy = false;
  }
}
const sides = ['left', 'right'];
// Discard responses that arrive after navigation, freezing or seeking.
let generation = 0, recordings = [], recordingBusy = false, bothLive = false;

function go(index) {
  if (live || trackingSelection) {
    freeze();
    request('stop-tracking', {}).catch(() => { });
  }
  generation++;
  drag = null;
  step = index;
  const wizard = index <= 2;
  for (const page of $$('[data-page]'))
    page.hidden = Number(page.dataset.page) !== index;
  for (const button of $$('nav button')) {
    const active = button.id === 'setup-tab' ? wizard : Number(button.dataset.go) === index;
    if (active)
      button.setAttribute('aria-current', button.closest('#steps') ? 'step' : 'page');
    else
      button.removeAttribute('aria-current');
  }
  $('#steps').hidden = !wizard;
  $('#focus-guide').hidden = index !== -1;
  $('#size-guide').hidden = index !== 3;
  $('#record-guide').hidden = index !== 5;
  $('#session-panel').hidden = index === -1 || index === 5;
  $('#coverage').hidden = index !== 1 && index !== 2;
  $('#review-calibration').hidden = index === 2;
  $('#auto-inspect').checked = index === 1 && !statusData?.offline &&
    !statusData?.session?.fit_directory && !statusData?.session?.review_source &&
    !$('#gallery-panel').open;
  if (index !== 1)
    $('#auto-save').checked = false;
  for (const side of sides) {
    const img = $('#' + side + ' img');
    if (index === -1 && !statusData?.offline)
      img.src = '/' + side + '.mjpg';
    else
      img.removeAttribute('src');
  }
  notice('');
  if ($('#auto-inspect').checked)
    inspect();
  if (index === 3) {
    controls();
    if (!currentFrame && source.value)
      seek();
  }
  if (index === 4 && currentFrame)
    resetView();
  if (index === 3 && trialFrame)
    clearTrial();
  window.scrollTo(0, 0);
}
for (const button of $$('[data-go]'))
  button.onclick = () => go(Number(button.dataset.go));
for (const nav of $$('nav')) {
  nav.onkeydown = event => {
    const buttons = [...nav.querySelectorAll('button:enabled')];
    const at = buttons.indexOf(event.target), count = buttons.length;
    const next = {
      ArrowRight: (at + 1) % count, ArrowLeft: (at + count - 1) % count,
      Home: 0, End: count - 1
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    buttons[next].click();
    buttons[next].focus();
  };
}
$('#setup-tab').onclick = () => go(-1);
$('#review-calibration').onclick = () => go(2);

function finish() {
  try {
    localStorage.setItem('ausocean.calibration', statusData.session.id);
  }
  catch { }
  go(3);
}
$('#finish').onclick = finish;

async function openSession(id) {
  try {
    await action('load', { id });
    resetView();
    clearTrial();
    await refresh();
    if (statusData.calibration_loaded)
      finish();
    else
      openCaptureSession();
  }
  catch (e) {
    notice(e.message, true);
  }
}

function openCaptureSession() {
  const session = statusData.session;
  if (session.review_source && !session.split_frozen)
    $('#gallery-panel').open = true;
  go(session.split_frozen ? 2 : 1);
}

$('#load-session').onclick = () => openSession($('#sessions').value);
let report;
$('#import').onclick = () => {
  $('#report').value = '';
  $('#confirm-import').checked = false;
  $('#report-info').textContent = '';
  $('#do-import').disabled = true;
  report = null;
  $('#import-dialog').showModal();
};
$('#cancel-import').onclick = () => $('#import-dialog').close();
$('#report').onchange = async (e) => {
  report = null;
  $('#do-import').disabled = true;
  $('#confirm-import').checked = false;
  try {
    const file = e.target.files[0];
    if (!file || file.size > 262000)
      throw Error();
    const value = JSON.parse(await file.text());
    const info = value.acquisition ? 'Saved acquisition settings will be checked.' : 'Legacy report. Assuming the current acquisition settings including 180° rotation.';
    $('#report-info').textContent = value.settings.medium + ' · ' + value.parameters.size.join(' × ') + ' · ' + info;
    report = value;
  }
  catch {
    $('#report-info').textContent = 'Choose a valid calibration.json up to 256 KB.';
  }
};
$('#confirm-import').onchange = e => $('#do-import').disabled = !report || !e.target.checked;
$('#do-import').onclick = async () => {
  $('#import-dialog').close();
  try {
    await action('import', { report, confirmed: $('#confirm-import').checked });
    await refresh();
    finish();
  }
  catch (e) {
    notice(e.message, true);
  }
};
const portFields = ['port_material', 'port_thickness_mm', 'left_port_distance_mm', 'right_port_distance_mm'];

function syncPortFields() {
  const none = setup.elements.port_layout.value === 'none';
  for (const name of portFields) {
    const field = setup.elements[name];
    field.disabled = none;
    field.required = !none;
    if (!none && !field.value)
      field.value = name === 'port_material' ? 'clear acrylic' : '5';
  }
}

function settings() {
  const result = {};
  for (const field of setup.elements) {
    if (field.name)
      result[field.name] = field.disabled ? null : field.type === 'checkbox' ? field.checked : field.type === 'number' ? Number(field.value) : field.value;
  }
  return result;
}

function boardSummary() {
  const c = Number(setup.elements.board_columns.value), r = Number(setup.elements.board_rows.value), s = Number(setup.elements.square_mm.value);
  $('#board-dimensions').textContent = `${c} × ${r} corners = ${c * r} points; ${(c - 1) * s} × ${(r - 1) * s} mm inner-corner span. Include the full board with a clear border in both views.`;
}
setup.oninput = () => {
  boardSummary();
  syncPortFields();
};

function fillSettings(values) {
  for (const field of setup.elements) {
    if (!field.name || !Object.hasOwn(values, field.name))
      continue;
    if (field.type === 'checkbox')
      field.checked = values[field.name];
    else
      field.value = values[field.name] ?? '';
  }
  syncPortFields();
}
try {
  const saved = JSON.parse(localStorage.getItem('ausocean.wizard.setup.v2'));
  if (saved)
    fillSettings(saved);
}
catch { }
boardSummary();
syncPortFields();
$('#save-draft').onclick = () => {
  if (!setup.reportValidity())
    return;
  try {
    localStorage.setItem('ausocean.wizard.setup.v2', JSON.stringify(settings()));
    notice('Setup draft saved in this browser. Session settings only change when you create a new session.');
  }
  catch {
    notice('Browser storage unavailable.', true);
  }
};
setup.onsubmit = async (e) => {
  e.preventDefault();
  try {
    await action('new', { settings: settings() });
    await refresh();
    go(1);
    notice('Session created. Check both ORIGIN markers before capturing poses.');
  }
  catch (e) {
    notice(e.message, true);
  }
};

function clearTrial() {
  trialFrame = null;
  for (const side of sides) {
    delete viewImages['trial-' + side];
    const canvas = $('#trial-' + side);
    canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height);
  }
  $('#trial-stationary').checked = false;
  $('#point-count').textContent = 'Select 4 endpoints';
}

function renderStatus(data) {
  const s = data.session, c = s?.coverage;
  const changed = statusData?.session?.id !== s?.id || statusData?.session?.fit_directory !== s?.fit_directory;
  statusData = data;
  if (changed) {
    resetView();
    clearTrial();
    viewImages = {};
    for (const side of sides)
      $('#board-' + side).hidden = true;
    $('#stationary').checked = false;
    $('#capture-distance').value = '';
    $('#gallery-panel').open = false;
    if (s) {
      fillSettings(s.settings);
      boardSummary();
    }
  }
  const running = data.job.state === 'running';
  const loaded = data.calibration_loaded && !running;
  $('#mode').textContent = data.offline ? 'Offline review' : data.acquisition.external_trigger ? 'External trigger · fixed exposure' : 'Free running · auto exposure / AWB';
  $('#finish').disabled = !loaded;
  $('#download-session').disabled = !s || running;
  $('#review-calibration').disabled = !s;
  $('#coverage').classList.toggle('hidden', !!s?.imported);
  $('#trial-requirement').hidden = loaded && s.settings.medium === 'air' && s.calibration.validation.status === 'PASS' && !data.offline;
  $('#setup-tab').disabled = data.offline;
  $('#inspect').disabled = $('#auto-inspect').disabled = !s || data.offline;
  $('#import').disabled = !data.dependencies.available || running;
  for (const button of $$('#steps button')) {
    const page = Number(button.dataset.go);
    button.disabled = running && page !== 2 || page >= 1 && !s || page < 1 && data.offline;
  }
  controls();
  const external = data.acquisition?.external_trigger === true;
  $('#stationary-confirmation').style.display = external ? 'none' : '';
  $('#capture-motion-guidance').textContent = external ? 'Pause at each pose. Trigger association is unverified.' : 'Hold the board and rig still before capture.';
  $('#connection').textContent = data.dependencies.available ? `OpenCV ${data.dependencies.opencv} · laptop processing` : 'Vision dependencies unavailable';
  $('#new-session').disabled = !data.dependencies.available || data.offline || running;
  if (!data.dependencies.available)
    notice(data.dependencies.error, true);
  const choices = $('#sessions');
  const selected = changed ? s?.id : choices.value;
  choices.replaceChildren(new Option('Saved calibrations…', ''));
  for (const item of data.sessions) {
    const state = item.review_copy ? 'review copy' : item.fitted ? item.validation : 'unfinished';
    choices.add(new Option([item.medium, item.id, item.size?.join('×'), state].filter(Boolean).join(' · '), item.id));
  }
  choices.value = selected || '';
  choices.onchange = () => $('#load-session').disabled = !choices.value || running;
  choices.onchange();
  // The random split reserves at least three or ten percent, rounded up.
  const goal = s?.settings.training_goal || 20;
  const required = Math.max(goal + 3, Math.ceil(goal / 0.9));
  const reserved = Math.max(3, Math.ceil((s?.pairs.length || 0) * 0.1));
  const reviewCopy = !!s?.review_source;
  $('#live-capture').hidden = reviewCopy;
  $('#saved-capture-heading').hidden = !reviewCopy;
  $('#capture-gallery').classList.toggle('review-copy', reviewCopy);
  const assigned = !!s?.split_frozen || reviewCopy;
  $('#count-label').textContent = assigned ? 'Training' : 'Retained';
  $('#medium-note').hidden = !s;
  if (s) {
    const validation = s.calibration?.validation;
    $('#medium-note').textContent = (s.settings.medium === 'air' ? 'Air calibration only. Use a separate wet fit underwater.' : 'Wet fit · exploratory. Check against a known length at working distance.') +
      (s.imported ? ' Imported for sizing. No local validation set.' : '') +
      ((validation?.threshold_status || validation?.status) === 'FAIL' ? ' Held-out check FAILED. Sizes unreliable.' : '');
  }
  $('#session-name').textContent = s ? s.id : 'No session loaded';
  $('#training-count').textContent = `${assigned ? c.training : s?.pairs.length || 0} / ${assigned ? goal : required}`;
  $('#heldout-count').textContent = assigned ? `${c?.heldout || 0} reserved` : `${reserved} random at fit`;
  const bars = $('#coverage-bars');
  bars.replaceChildren();
  for (const bar of c?.bars || []) {
    const row = document.createElement('div');
    row.className = 'bar-row';
    const head = document.createElement('div');
    head.className = 'bar-head';
    const label = document.createElement('span');
    label.textContent = bar.label;
    const value = document.createElement('span');
    value.textContent = bar.percent + '%';
    head.append(label, value);
    const progress = document.createElement('progress');
    progress.max = 100;
    progress.value = bar.percent;
    progress.setAttribute('aria-label', bar.label + ' coverage');
    row.append(head, progress);
    bars.append(row);
  }
  $('#fit-progress').value = data.job.percent;
  $('#fit-stage').textContent = data.job.stage;
  const frozen = s?.split_frozen || s?.fit_directory;
  const canFit = reviewCopy ? c.training >= goal && c.heldout >= 3 : (s?.pairs.length || 0) >= required;
  $('#capture').disabled = $('#auto-save').disabled = !s || !!frozen || reviewCopy || running || data.offline;
  if (frozen || reviewCopy)
    $('#auto-save').checked = false;
  $('#reprocess').disabled = !loaded || !s?.split_frozen;
  $('#fit').disabled = !s || data.calibration_loaded || running || !c || !canFit;
  $('#measure').disabled = !$('#trial-requirement').hidden;
  $('#freeze-trial').disabled = !loaded || data.offline;
  for (const id of ['export', 'export-trials'])
    $('#' + id).disabled = !s || data.job.state === 'running';
  $('#capture-hint').textContent = reviewCopy ? `Review copy of ${s.review_source.id}. Keep ${goal} training and at least three held-out pairs to fit.` : !s ? 'Start with rig setup.' : s.pairs.length < required ? 'Capture varied poses; validation pairs will be selected automatically.' : c.bars.filter(b => b.label !== 'Tape distance ranges').some(b => b.percent < 70) ? 'Inspect weak coverage bars; add varied poses if useful.' : 'Training goal reached. Fit when ready.';
  $('#review-copy').hidden = !s?.fit_directory || !s?.split_frozen;
  $('#review-copy').disabled = running;
  $('#split-description').textContent = reviewCopy
    ? 'Retained pairs keep their original training and held-out roles. The review fit reports rectification error on the previously evaluated held-out pairs.'
    : splitDescription;
  const tape = c?.tape_distance_mm;
  $('#tape-summary').textContent = tape?.minimum !== null && tape?.minimum !== undefined ? `Tape distances: ${tape.minimum}–${tape.maximum} mm. Near <${tape.near_below} / far >${tape.far_above} mm.` : 'Tape distances not entered. Size coverage is a distance proxy.';
  if (!s)
    return;
  renderGallery(s, !!frozen);
  const k = s.settings;
  $('#settings-summary').textContent = `${k.baseline_mm} mm nominal · ${k.board_columns} × ${k.board_rows} corners · ${k.square_mm} mm squares · ${k.medium} · ${k.port_layout === 'none' ? 'No port' : k.port_material + ' ' + k.port_thickness_mm + ' mm'}`;
  $('#test-instruction').textContent = `Use the stationary ${k.known_dimension_mm} mm target at the agreed ${k.test_distance_mm} mm distance. Freeze a fresh pair for every trial. Click A then B in left, then the same A then B in right.`;
  $('#acceptance').textContent = `D5 held-out geometry · ${s.calibration?.validation.status || 'NOT TESTED'}\nD6 three trials · ${s.d6?.status || 'NOT TESTED'}\nD3 association · BLOCKED\nPool · NOT TESTED`;
  const history = $('#capture-history');
  history.replaceChildren();
  for (const a of [...s.attempts].reverse()) {
    const row = document.createElement('p');
    row.textContent = `${a.id} · ${a.role} · ${a.status}${a.distance_mm ? ' · tape distance ' + a.distance_mm + ' mm' : ''}${a.error ? ' · ' + a.error : ''}`;
    history.append(row);
  }
  const output = $('#calibration-result');
  output.replaceChildren();
  if (s.calibration && !s.imported) {
    const v = s.calibration.validation, m = s.calibration.metrics;
    const p = document.createElement('p');
    p.className = 'big';
    const result = v.threshold_status ? `${v.threshold_status} on review threshold` : v.status;
    p.textContent = `${result} · ${v.percent_le_5_px.toFixed(1)}% of ${v.corners} corners ≤5 px across ${v.pairs} held-out pairs. Mean ${v.mean_px.toFixed(2)} / median ${v.median_px.toFixed(2)} / max ${v.max_px.toFixed(2)} px.`;
    const q = document.createElement('p');
    q.textContent = `Fitted baseline ${m.fitted_baseline_mm.toFixed(2)} mm; nominal ${m.nominal_baseline_mm} mm. Stereo RMS ${m.stereo_rms_px.toFixed(3)} px. Parameters and maps saved and reloaded.`;
    output.append(p, q);
  }
  if (s.imported)
    output.textContent = 'Imported calibration for sizing only. The original report is available below.';
  const files = $('#files');
  files.replaceChildren();
  for (const file of s.files.filter(f => f.endsWith('.json') || f.endsWith('.npz') || f.endsWith('guides.jpg'))) {
    const link = document.createElement('a');
    link.href = fileURL(file);
    link.textContent = file.split('/').pop();
    link.target = '_blank';
    link.rel = 'noopener';
    files.append(link);
  }
  const guide = s.files.find(f => f.endsWith('guides.jpg'));
  $('#fit-image').hidden = !guide;
  if (guide && $('#fit-image').dataset.file !== guide) {
    $('#fit-image').src = fileURL(guide);
    $('#fit-image').dataset.file = guide;
  }
  const trials = $('#trials');
  trials.replaceChildren();
  for (const [i, t] of s.trials.entries()) {
    const row = document.createElement('tr');
    for (const text of [String(i + 1) + (i >= 3 ? ' · extra' : ''), t.length_mm === undefined ? 'Invalid' : t.length_mm.toFixed(1) + ' mm', t.known_mm + ' mm', t.percent_error === undefined ? t.error : t.percent_error.toFixed(1) + '%', t.status]) {
      const cell = document.createElement('td');
      cell.textContent = text;
      row.append(cell);
    }
    trials.append(row);
  }
  $('#trial-summary').textContent = s.d6 ? `First-three acceptance run: ${s.d6.status}. ${s.trials.length} total attempts retained. D3 remains BLOCKED.` : 'No trials yet.';
}
let galleryKey = '', gallerySession = '';

function renderGallery(s, frozen) {
  const removed = new Set((s.excluded_pairs || []).map(p => p.id));
  const entries = [...s.pairs, ...(s.excluded_pairs || [])].sort((a, b) => b.id.localeCompare(a.id));
  const key = JSON.stringify([s.id, frozen, entries.map(p => [p.id, p.role, removed.has(p.id), !!p.flip_right_origin])]);
  if (key === galleryKey)
    return;
  galleryKey = key;
  const gallery = $('#capture-gallery');
  const sameSession = gallerySession === s.id;
  const scrollTop = sameSession ? gallery.scrollTop : 0;
  const checked = new Map(sameSession ? [...gallery.querySelectorAll('input:checked')].map(c => [c.value, c.dataset.removed]) : []);
  const focused = sameSession && gallery.contains(document.activeElement) ? document.activeElement.dataset.originPair : undefined;
  gallerySession = s.id;
  gallery.replaceChildren();
  $('#gallery-count').textContent = `${s.pairs.length} retained · ${removed.size} deleted`;
  for (const pair of entries) {
    const card = document.createElement('div');
    card.className = 'capture-card';
    const actions = document.createElement('div');
    actions.className = 'actions';
    const label = document.createElement('label');
    label.className = 'check';
    const check = document.createElement('input');
    check.type = 'checkbox';
    check.value = pair.id;
    const deleted = removed.has(pair.id);
    const flipped = !!pair.flip_right_origin;
    check.dataset.removed = String(deleted);
    check.checked = checked.get(pair.id) === check.dataset.removed;
    check.disabled = frozen;
    label.append(check, document.createTextNode(`${pair.id} · ${deleted ? 'Deleted' : (s.split_frozen || s.review_source) ? pair.role : 'Awaiting random split'}`));
    const reverse = document.createElement('button');
    reverse.textContent = 'Reverse origin corner';
    reverse.setAttribute('aria-label', `Reverse origin corner for pair ${pair.id} on the right`);
    reverse.setAttribute('aria-pressed', String(flipped));
    reverse.dataset.originPair = pair.id;
    reverse.disabled = frozen || deleted;
    reverse.onclick = () => reverseOrigin(s.id, pair.id, !flipped);
    actions.append(label, reverse);
    card.append(actions);
    const views = document.createElement('div');
    views.className = 'capture-views';
    for (const side of sides) {
      const view = document.createElement('div');
      view.className = 'capture-view';
      const annotated = document.createElement('a');
      annotated.href = `/wizard/capture-preview/${encodeURIComponent(s.id)}/${encodeURIComponent(pair.id)}/${side}`;
      if (side === 'right')
        annotated.search = `?flipped=${flipped}`;
      annotated.target = '_blank';
      annotated.rel = 'noopener';
      const original = document.createElement('a');
      original.href = fileURL(`captures/${pair.id}/${side}.jpg`);
      original.target = '_blank';
      original.rel = 'noopener';
      original.textContent = side === 'left' ? 'Left original' : 'Right original';
      const caption = document.createElement('small');
      caption.append(original);
      const img = document.createElement('img');
      img.alt = `Capture ${pair.id} ${side} with corner overlay`;
      img.loading = 'lazy';
      if (s.image_size)
        img.style.aspectRatio = s.image_size.join(' / ');
      img.onerror = () => {
        img.onerror = null;
        img.alt = `Capture ${pair.id} ${side}`;
        annotated.href = img.src = original.href;
        caption.append(' · Overlay unavailable');
      };
      img.src = annotated.href;
      annotated.append(img);
      view.append(annotated, caption);
      views.append(view);
    }
    card.append(views);
    gallery.append(card);
    if (focused === pair.id)
      reverse.focus({ preventScroll: true });
  }
  gallery.scrollTop = scrollTop;
  for (const id of ['delete-selected', 'restore-selected', 'select-all', 'select-last'])
    $('#' + id).disabled = frozen;
}

$('#review-copy').onclick = async () => {
  try {
    await action('review-copy', { id: statusData.session.id });
    await refresh();
    openCaptureSession();
  }
  catch (e) {
    notice(e.message, true);
  }
};

async function reverseOrigin(sessionId, id, flipped) {
  try {
    await action('reverse-origin', { session_id: sessionId, id, flipped });
    await refresh();
  }
  catch (e) {
    notice(e.message, true);
  }
}
$('#gallery-panel').ontoggle = () => {
  if ($('#gallery-panel').open) {
    $('#auto-save').checked = false;
    $('#auto-inspect').checked = false;
  }
};

function selectGallery(last) {
  const checks = Array.from($('#capture-gallery').querySelectorAll('input'));
  let n = 0;
  for (const c of checks) {
    c.checked = c.dataset.removed === 'false' && (!last || n < 50);
    if (c.checked)
      n++;
  }
}
$('#select-all').onclick = () => selectGallery(false);
$('#select-last').onclick = () => selectGallery(true);

async function editGallery(restore) {
  $('#auto-save').checked = false;
  $('#auto-inspect').checked = false;
  const ids = Array.from($('#capture-gallery').querySelectorAll('input:checked')).filter(c => c.dataset.removed === String(restore)).map(c => c.value);
  try {
    const result = await action('edit-captures', { ids, restore });
    notice(`${result.changed} pairs ${restore ? 'restored' : 'deleted from calibration'}. Raw files preserved.`);
    await refresh();
  }
  catch (e) {
    notice(e.message, true);
  }
}
$('#delete-selected').onclick = () => editGallery(false);
$('#restore-selected').onclick = () => editGallery(true);

function fileURL(file) {
  return `/wizard/file/${encodeURIComponent(statusData.session.id)}/${file.split('/').map(encodeURIComponent).join('/')}`;
}

async function refresh() {
  try {
    renderStatus(await request('status'));
  }
  catch (e) {
    $('#connection').textContent = 'Preview server unavailable';
    notice('Open this wizard through the running preview server. ' + e.message, true);
  }
}

async function inspect() {
  if (inspectionBusy || busy || step !== 1 || !statusData?.session || statusData.offline)
    return;
  const token = generation;
  inspectionBusy = true;
  try {
    const distance = $('#capture-distance').value;
    const save = $('#auto-save').checked;
    const data = await request('inspect', save ? { auto_save: true, role: $('#capture-role').value, stationary: $('#stationary').checked, distance_mm: distance === '' ? null : Number(distance) } : undefined);
    if (token !== generation)
      return;
    for (const side of sides) {
      $('#board-' + side).src = data.images[side];
      $('#board-' + side).hidden = false;
    }
    $('#detection').textContent = data.detected_both ? 'Configured pattern detected in both views. Check ORIGIN correspondence.' : 'Full board not detected in both views.';
    if (data.auto_save) {
      const saved = data.auto_save;
      if (saved.state === 'saved') {
        notice(`Automatically saved pose ${saved.pair_id} for calibration. Move the board to vary coverage.`);
        await refresh();
      }
      else if (saved.state === 'stopped') {
        $('#auto-save').checked = false;
        $('#auto-inspect').checked = false;
        notice('Automatic saving stopped: ' + saved.reason, true);
      }
      else
        $('#detection').textContent = saved.reason;
    }
  }
  catch (e) {
    $('#detection').textContent = e.message;
  }
  finally {
    inspectionBusy = false;
  }
}
$('#auto-save').onchange = () => {
  if ($('#auto-save').checked) {
    $('#auto-inspect').checked = true;
    inspect();
  }
};
$('#inspect').onclick = inspect;
$('#capture').onclick = async () => {
  try {
    const distance = $('#capture-distance').value;
    await action('capture', { role: $('#capture-role').value, stationary: $('#stationary').checked, distance_mm: distance === '' ? null : Number(distance) });
    notice('Pose saved. Move to a new position/orientation for the next independent capture.');
  }
  catch (e) {
    notice(e.message, true);
  }
  finally {
    $('#stationary').checked = false;
    await refresh();
  }
};
$('#reprocess').onclick = async () => {
  resetView();
  $('#auto-save').checked = false;
  $('#auto-inspect').checked = false;
  try {
    await action('reprocess', {});
    notice('Reprocessing existing captures. Original fit and trial records are archived; the held-out split is unchanged.');
    await refresh();
  }
  catch (e) {
    notice(e.message, true);
  }
};
$('#fit').onclick = async () => {
  try {
    await action('fit');
    notice('Calibration started. Split is now frozen; the progress bar reports completed processing stages.');
    await refresh();
  }
  catch (e) {
    notice(e.message, true);
  }
};

async function exportEvidence() {
  try {
    const result = await action('export');
    const link = document.createElement('a');
    link.href = result.url;
    link.download = '';
    link.click();
    notice('Evidence ZIP download requested.');
  }
  catch (e) {
    notice(e.message, true);
  }
}
$('#download-session').onclick = exportEvidence;
$('#export').onclick = exportEvidence;
$('#export-trials').onclick = exportEvidence;

async function loadImage(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

function draw(canvas, image, selected = [], roi = null) {
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  canvas.style.aspectRatio = String(canvas.width / canvas.height);
  const ctx = canvas.getContext('2d');
  ctx.drawImage(image, 0, 0);
  ctx.strokeStyle = '#98ffe0';
  ctx.fillStyle = '#98ffe0';
  ctx.lineWidth = 3;
  ctx.font = '22px system-ui';
  if (roi)
    ctx.strokeRect(...roi);
  for (const [i, p] of selected.entries()) {
    ctx.beginPath();
    ctx.arc(p[0], p[1], 6, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillText(i === 0 ? 'A' : 'B', p[0] + 9, p[1] - 9);
  }
  if (selected.length === 2) {
    ctx.beginPath();
    ctx.moveTo(...selected[0]);
    ctx.lineTo(...selected[1]);
    ctx.stroke();
  }
}

function position(canvas, e) {
  const r = canvas.getBoundingClientRect();
  return [Math.max(0, Math.min(canvas.width - 1, (e.clientX - r.left) * canvas.width / r.width)), Math.max(0, Math.min(canvas.height - 1, (e.clientY - r.top) * canvas.height / r.height))];
}
$('#freeze-trial').onclick = async () => {
  resetView();
  clearTrial();
  try {
    if (livePending)
      await livePending;
    await request('stop-tracking', {});
    const frame = await action('live');
    trialFrame = frame;
    points = { left: [], right: [] };
    for (const side of ['left', 'right']) {
      viewImages['trial-' + side] = await loadImage(frame.images[side]);
      draw($('#trial-' + side), viewImages['trial-' + side]);
    }
    $('#point-count').textContent = 'Click A then B in each image';
    $('#trial-stationary').checked = false;
    notice('Pair frozen. Select the identical physical endpoints in each view.');
  }
  catch (e) {
    notice(e.message, true);
  }
};
for (const side of ['left', 'right'])
  $('#trial-' + side).onclick = e => {
    if (!trialFrame)
      return;
    if (points[side].length >= 2)
      points[side] = [];
    points[side].push(position($('#trial-' + side), e));
    draw($('#trial-' + side), viewImages['trial-' + side], points[side]);
    $('#point-count').textContent = `Left ${points.left.length}/2 · Right ${points.right.length}/2`;
  };
$('#clear-points').onclick = () => {
  points = { left: [], right: [] };
  for (const side of ['left', 'right'])
    if (viewImages['trial-' + side])
      draw($('#trial-' + side), viewImages['trial-' + side]);
  $('#point-count').textContent = 'Select 4 endpoints';
};
$('#measure').onclick = async () => {
  try {
    if (!trialFrame)
      throw Error('Capture a fresh trial pair first');
    const result = await action('measure', { frame_id: trialFrame.frame_id, left: points.left, right: points.right, stationary_at_distance: $('#trial-stationary').checked });
    notice(`Trial saved: ${result.status}${result.length_mm !== undefined ? ' · ' + result.length_mm.toFixed(1) + ' mm · error ' + result.percent_error.toFixed(1) + '%' : ' · ' + result.error}`);
    await refresh();
  }
  catch (e) {
    notice(e.message, true);
  }
};
const views = $('#views');
for (const button of $$('[data-view]'))
  button.onclick = () => {
    const selected = button.dataset.view;
    for (const b of $$('[data-view]'))
      b.setAttribute('aria-pressed', String(b === button));
    views.classList.toggle('single', selected !== 'both');
    for (const side of ['left', 'right'])
      document.getElementById(side).classList.toggle('hidden', selected !== 'both' && selected !== side);
  };
$('#native').onclick = function () {
  const on = document.body.classList.toggle('native');
  this.setAttribute('aria-pressed', String(on));
};
$('#reconnect').onclick = () => {
  for (const side of ['left', 'right'])
    $(`#${side} img`).src = `/${side}.mjpg?t=${Date.now()}`;
};

async function recordingAction(action) {
  if (recordingBusy)
    return;
  recordingBusy = true;
  $('#record').disabled = true;
  $('#stop').disabled = true;
  try {
    const response = await fetch(`/record/${action}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    const data = await response.json();
    if (!response.ok)
      throw Error(data.error || 'Recording request failed');
  }
  catch (error) {
    notice(error.message, true);
  }
  finally {
    recordingBusy = false;
    await update();
  }
}
$('#record').onclick = () => recordingAction('start');
$('#stop').onclick = () => recordingAction('stop');
const source = $('#source'), canvas = $('#roi-canvas');
let trackingSelection = false;

function controls() {
  const recorded = !!source.value;
  const enabled = statusData?.calibration_loaded && statusData.job.state !== 'running';
  $('#playback').hidden = !recorded;
  $('#stop-tracking').hidden = recorded || !!statusData?.offline || !(trackingSelection || currentFrame?.tracking.state === 'tracking');
  for (const id of ['start-live', 'pause-live', 'draw-roi', 'stop-tracking']) {
    if (id !== 'stop-tracking') $('#' + id).hidden = recorded || !!statusData?.offline;
    $('#' + id).disabled = !enabled;
  }
  $('#pause-live').disabled = !live;
  $('#start-live').disabled = !enabled || live;
  $('#save-view').disabled = !currentFrame || !enabled || !!drag;
  $('#empty').hidden = !!currentFrame;
  $('#empty').textContent = !enabled ? 'Load or create a calibration' : recorded ? 'Select a recorded frame' : statusData.offline ? 'Select a recording' : 'Start live to measure';
}

function showTracking(result = {}) {
  currentROI = result.roi || null;
  const size = result.size;
  for (const name of ['width', 'height', 'depth']) {
    $('#' + name).textContent = size ? size[name + '_mm'].toFixed(1) + ' mm' : '—';
  }
  $('#support').textContent = size ? Math.round(size.valid_fraction * 100) + '%' : '—';
  $('#roi-output').textContent = result.error || (size ? (result.state === 'tracking' ? 'Tracking' : 'Frozen') + ' · projected size at median depth' : '');
  $('#roi-output').classList.toggle('error', !!result.error);
}

function freeze() {
  generation++;
  live = false;
  trackingSelection = false;
  $('#live-rate').textContent = currentFrame ? 'Frozen' : '';
  if (currentROI && currentFrame?.tracking.state === 'tracking') {
    showTracking({ ...currentFrame.tracking, state: 'frozen' });
  }
  controls();
}

function resetView() {
  currentFrame = null;
  drag = null;
  freeze();
  showTracking();
  canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height);
  $('#rect-right').hidden = $('#disparity-image').hidden = true;
}

async function displayFrame(path, data, token) {
  const start = performance.now();
  const frame = await request(path, data);
  const left = await loadImage(frame.images.left);
  if (generation !== token || step !== 3)
    return;
  currentFrame = frame;
  viewImages.left = left;
  $('#rect-right').src = frame.images.right;
  $('#disparity-image').src = frame.images.disparity;
  $('#rect-right').hidden = $('#disparity-image').hidden = false;
  showTracking(frame.tracking);
  draw(canvas, left, [], currentROI);
  $('#live-rate').textContent = live ? ((performance.now() - start) / 1000).toFixed(2) + ' s / update' : 'Frozen';
  controls();
}

async function liveLoop() {
  const token = ++generation;
  live = true;
  notice('');
  controls();
  while (live && token === generation) {
    try {
      livePending = displayFrame('live', {}, token);
      await livePending;
    }
    catch (e) {
      if (token === generation) {
        resetView();
        notice(e.message, true);
      }
      return;
    }
    finally {
      livePending = null;
    }
    await new Promise(resolve => setTimeout(resolve, 150));
  }
}
$('#start-live').onclick = async () => {
  freeze();
  try {
    await request('stop-tracking', {});
    if (!source.value && step === 3)
      liveLoop();
  }
  catch (e) {
    notice(e.message, true);
  }
};
$('#pause-live').onclick = freeze;
$('#draw-roi').onclick = async () => {
  freeze();
  const token = generation;
  try {
    if (livePending)
      await livePending;
    await request('stop-tracking', {});
    await displayFrame('live', {}, token);
    if (token !== generation)
      return;
    trackingSelection = true;
    controls();
    notice('Draw a rectangle within 15 seconds to start live tracking.');
  }
  catch (e) {
    notice(e.message, true);
  }
};
$('#stop-tracking').onclick = async () => {
  freeze();
  try {
    await action('stop-tracking', {frame_id: currentFrame?.frame_id});
    if (currentFrame) currentFrame.tracking = {state: 'off'};
    controls();
    showTracking();
    if (currentFrame)
      draw(canvas, viewImages.left);
    notice('Tracking stopped.');
  }
  catch (e) {
    notice(e.message, true);
  }
};
$('#save-view').onclick = async () => {
  freeze();
  try {
    const saved = await action('save-view', { frame_id: currentFrame.frame_id });
    notice('Saved raw images, rectification, disparity and measurement details in ' + saved.directory);
    await refresh();
  }
  catch (e) {
    notice(e.message, true);
  }
};

function rectangle(e) {
  const [x, y] = position(canvas, e), [a, b] = drag.start;
  return [Math.min(x, a), Math.min(y, b), Math.abs(x - a), Math.abs(y - b)].map(Math.round);
}
canvas.onpointerdown = e => {
  if (!currentFrame || busy || drag || e.button !== 0)
    return;
  const track = trackingSelection;
  freeze();
  drag = { start: position(canvas, e), track, pointer: e.pointerId };
  $('#save-view').disabled = true;
  canvas.setPointerCapture(e.pointerId);
  showTracking();
  notice('');
};
canvas.onpointermove = e => {
  if (drag?.pointer === e.pointerId)
    draw(canvas, viewImages.left, [], rectangle(e));
};
canvas.onpointerup = async (e) => {
  if (drag?.pointer !== e.pointerId)
    return;
  const roi = rectangle(e), track = drag.track, token = generation;
  drag = null;
  try {
    const result = await action(track ? 'roi' : 'size', { frame_id: currentFrame.frame_id, roi });
    if (token !== generation)
      return;
    currentFrame.tracking = result;
    controls();
    showTracking(result);
    draw(canvas, viewImages.left, [], roi);
    if (track)
      liveLoop();
  }
  catch (e) {
    if (token === generation) {
      controls();
      showTracking({...currentFrame.tracking, state: 'frozen'});
      draw(canvas, viewImages.left, [], currentROI);
      notice(e.message, true);
    }
  }
};
canvas.onpointercancel = () => {
  drag = null;
  controls();
  if (currentFrame) {
    showTracking({...currentFrame.tracking, state: 'frozen'});
    draw(canvas, viewImages.left, [], currentROI);
  }
};
const slider = $('#seek'), index = $('#index'), offset = $('#offset');

async function seek() {
  resetView();
  notice('');
  const item = recordings.find(r => r.id === source.value);
  if (!item)
    return;
  const token = generation;
  slider.max = index.max = item.frames.left;
  const left = index.valueAsNumber, right = left + offset.valueAsNumber;
  slider.value = left;
  $('#indices').textContent = 'L ' + left + '/' + item.frames.left + ' · R ' + right + '/' + item.frames.right;
  $('#prev').disabled = left <= 1;
  $('#next').disabled = left >= item.frames.left;
  if (!statusData?.calibration_loaded) {
    notice('Load a matching calibration to measure this recording.');
    return;
  }
  try {
    await displayFrame('recorded', { id: item.id, left, right }, token);
  }
  catch (e) {
    if (token === generation)
      notice(e.message, true);
  }
}
source.onchange = () => {
  index.value = 1;
  offset.value = 0;
  seek();
};
slider.onchange = () => {
  index.value = slider.value;
  seek();
};
index.onchange = offset.onchange = seek;
$('#prev').onclick = () => {
  index.stepDown();
  seek();
};
$('#next').onclick = () => {
  index.stepUp();
  seek();
};
let recordingKey = '';

function renderRecordings(data) {
  const current = data.current;
  const active = current?.state === 'recording';
  $('#record').disabled = recordingBusy || !bothLive || active || current?.state === 'exporting';
  $('#stop').disabled = recordingBusy || !(active || current?.state === 'error' && !current.stopped_utc);
  $('#record-status').classList.toggle('active', active);
  $('#record-status').textContent = current ?
    current.state + ' · L ' + current.frames.left + ' / R ' + current.frames.right + ' ' + current.error : '';
  const key = JSON.stringify(data.sessions);
  if (key === recordingKey)
    return;
  recordingKey = key;
  recordings = data.sessions;
  const selected = source.value;
  source.replaceChildren(new Option(statusData.offline ? 'Select recording…' : 'Live cameras', ''));
  const list = $('#recordings');
  list.textContent = recordings.length ? '' : 'No recordings saved yet.';
  for (const item of recordings) {
    const row = document.createElement('div');
    row.className = 'session actions';
    row.append(item.id + ' · ' + item.frames.left + ' left / ' + item.frames.right + ' right · ' + item.state);
    if (item.error)
      row.append(item.error);
    if (['ready', 'error'].includes(item.state) && item.frames.left && item.frames.right) {
      source.add(new Option(item.id, item.id));
      const open = document.createElement('button');
      open.textContent = 'Open in sizing';
      open.onclick = () => {
        source.value = item.id;
        index.value = 1;
        offset.value = 0;
        resetView();
        go(3);
      };
      row.append(open);
    }
    if (!['recording', 'exporting'].includes(item.state)) {
      for (const name of [...item.videos.map(side => side + '.mp4'), ...(item.frames_zip ? ['frames.zip'] : [])]) {
        const link = document.createElement('a');
        link.href = '/download/' + encodeURIComponent(item.id) + '/' + encodeURIComponent(name);
        link.download = '';
        link.textContent = name;
        row.append(link);
      }
    }
    list.append(row);
  }
  source.value = selected;
  if (selected && !source.value)
    resetView();
}

async function update() {
  try {
    const [state, data] = await Promise.all(['/status', '/recording'].map(async (url) => (await fetch(url)).json()));
    bothLive = state.left.live && state.right.live;
    for (const side of sides) {
      const status = state[side], feed = $('[data-feed=' + side + ']');
      feed.classList.toggle('on', status.live);
      feed.textContent = (side === 'left' ? 'Left' : 'Right') + ' · ' + (status.live ? status.frames + ' frames' : statusData.offline ? 'offline' : status.frames ? 'stale' : 'waiting');
      const view = $('#' + side);
      view.classList.toggle('stale', !status.live);
      view.querySelector('img').hidden = !status.frames;
      view.querySelector('.viewport span').hidden = status.live;
    }
    $('#stream-info').textContent = sides.map(side => {
      const s = state[side];
      return s.error ? side + ' · ' + s.error + ' · reconnecting' : s.reconnects ? side + ' · ' + s.reconnects + ' reconnects' : '';
    }).filter(Boolean).join(' / ');
    renderRecordings(data);
  }
  catch (e) {
    bothLive = false;
    $('#record').disabled = $('#stop').disabled = true;
    $('#record-status').textContent = 'Server unavailable';
    for (const feed of $$('[data-feed]')) {
      feed.classList.remove('on');
      feed.textContent = feed.dataset.feed + ' disconnected';
    }
    for (const side of sides)
      $('#' + side).classList.add('stale');
  }
}

async function initialize() {
  await refresh();
  if (!statusData) {
    setTimeout(initialize, 3000);
    return;
  }
  await update();
  let last;
  try {
    last = localStorage.getItem('ausocean.calibration');
  }
  catch { }
  if (statusData.calibration_loaded)
    go(3);
  else if (statusData.session)
    openCaptureSession();
  else {
    if (last && statusData.sessions.some(s => s.fitted && s.id === last))
      await openSession(last);
    if (!statusData.session) {
      const error = message.textContent;
      go(statusData.offline ? 3 : -1);
      if (error)
        notice(error, true);
    }
  }
  if (!statusData.dependencies.available)
    notice(statusData.dependencies.error, true);
  setInterval(update, 1500);
  setInterval(() => {
    if (!busy && statusData.job.state === 'running')
      refresh();
    if ($('#auto-inspect').checked)
      inspect();
  }, 2000);
}
initialize();
