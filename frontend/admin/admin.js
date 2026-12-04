const byId = (id) => document.getElementById(id);
const dateNames = {D1: 'Дүйсенбі', D2: 'Сейсенбі', D3: 'Сәрсенбі', D4: 'Бейсенбі', D5: 'Жұма', D6: 'Сенбі'};
const metricNames = {
  F_decimal: 'F жүктеме индексі', AD: 'Күндік ауытқу AD', B: 'Сабақ реттілігінің айыбы B', Z: 'Күрделі сабақ жұптары Z',
  peak: 'Күндік ең жоғары жүктеме', fairness: 'Сыныптар шыңдарының айырмасы', teacher_gaps: 'Мұғалімдердің бос сабақтары',
  pupil_gaps: 'Оқушылардың бос сабақтары', preferences: 'Тілектер айыбы', changes: 'Ауыстырылған блоктар',
  comparison_blocks: 'Салыстырылатын блоктар',
};
const neutralMetrics = new Set(['changes', 'comparison_blocks']);
const reviewNames = {
  group_teacher_order: 'Топ мұғалімдерінің ретін көрсетіңіз',
  labor_teacher_split: 'Ұлдар мен қыздарға мұғалім тағайындаңыз',
  outside_class_hours: 'Қосымша сағаттар мен бос емес уақытты нақтылаңыз',
  safety_teacher: 'ЗжТ/ЖК мұғалімдерін тағайындаңыз',
  missing_teacher: 'Мұғалім өрісі бос', missing_subject: 'Пән өрісі бос',
  multiple_tariff_rows: 'Бір сынып пен пәнге бірнеше тағайындау',
  class_tariff_hours_differ: 'Кесте мен тарифтегі сағат саны сәйкес емес',
  tariff_total_mismatch: 'Жолдағы сағат жиыны сәйкес емес',
  missing_tariff_assignment: 'Сабақтың тариф жолы жоқ',
  profile_assignment_required: 'Бейіндік сабаққа тағайындау қажет',
  unallocated_profile_or_extra_hours: 'Сыныпқа бекітілмеген бейіндік немесе қосымша сағат',
  teacher_without_class_hours: 'Мұғалім жолында сағат жоқ',
  period_number: 'Сабақ нөмірін нақтылаңыз', unknown_tariff_subject: 'Тарифтегі белгісіз пән',
  unknown_timetable_subject: 'Кестедегі белгісіз пән',
  tariff_without_scheduled_course: 'Кестеде сабағы жоқ тарифтік сағаттар',
  teacher_conflict: 'Мұғалімнің бір уақытта екі сабағы бар', room_conflict: 'Кабинет бір уақытта екі рет бос емес',
  pupil_conflict: 'Сыныптың бір уақытта екі сабағы бар', fixed_lesson: 'Бекітілген сабақ орнынан жылжыған',
  unconfirmed: 'Мектептің растауы қажет', source_review: 'Бастапқы деректерді келісу қажет',
  schema: 'Өрісті сызба бойынша толтырыңыз', missing_block: 'Сабақ кестеге қойылмаған', unknown_block: 'Белгісіз сабақ',
  unknown_slot: 'Кестеде мұндай сабақ уақыты жоқ', pupil_curriculum_hours: 'Оқу жоспарындағы сағат саны сәйкес емес',
  teacher_availability: 'Мұғалім бұл уақытта бос емес', room_availability: 'Кабинет бұл уақытта қолжетімсіз',
  class_availability: 'Сынып бұл уақытта қолжетімсіз', course_availability: 'Бұл пәнді осы уақытқа қоюға болмайды',
  block_availability: 'Бұл сабақты осы уақытқа қоюға болмайды', home_not_released: 'Сынып кабинеті әлі босамаған',
  language_room_choice: 'Тіл тобына бос кабинет жоқ',
  unexpected_room_choice: 'Кабинет артық таңдалған', room_pupil_capacity: 'Кабинетке оқушылар сыймайды',
  start_at_first: 'Сабақ бірінші сабақтан басталмайды', pupil_gaps: 'Оқушыларда бос сабақ бар',
  heavy_daily_limit: 'Бір күнде күрделі сабақ тым көп', course_daily_limit: 'Бір күнде бір пән тым көп',
  double_lesson: 'Қосарланған сабаққа рұқсат жоқ', daily_limit: 'Күндік шек бұзылған', weekly_limit: 'Апталық шек бұзылған',
};
const stageNames = {
  feasibility: 'Жарамды кесте ізделуде', cognitive: 'Есептік жүктеме азайтылуда',
  preparing: 'Дайындық', peak: 'Күндік ең жоғары жүктеме азайтылуда', fairness: 'Сыныптар арасындағы теңгерім',
  teacher_gaps: 'Мұғалімдердің бос сабақтары азайтылуда', pupil_gaps: 'Оқушылардың бос сабақтары азайтылуда',
  changes: 'Ауыстырулар саны азайтылуда', preferences: 'Тілектер ескерілуде',
};
const statusNames = {
  IDLE: 'Іске қосуды күтуде', OPTIMAL: 'Оңтайлы кесте табылды', FEASIBLE: 'Жарамды кесте табылды',
  INFEASIBLE: 'Шектеулер бір-біріне қайшы', UNKNOWN: 'Уақыт шегі бітті, тексерілген шешім жоқ',
  MODEL_INVALID: 'Модель баптауында қате', INPUT_INVALID: 'Алдымен кіріс деректерін түзетіңіз',
  VALIDATION_FAILED: 'Тәуелсіз тексеру нәтижені қабылдамады', ERROR: 'Әрекет қатемен аяқталды',
  STALE: 'Кесте табылды, бірақ іздеу кезінде нұсқа өзгерді',
};
const policyFields = {
  pupil_gaps: ['Рұқсат етілген', 'Тыйым салынған', 'pupil_gaps'],
  doubles: ['Рұқсат етілген', 'Тыйым салынған', 'double_lessons'],
  start_at_first: ['Міндетті', 'Міндетті емес', 'bell_schedule'],
  unsplit_informatics: ['Информатика кабинеті', 'Бекітілген кабинет', 'informatics_unsplit_room'],
};
const groupNames = {g1: '1-топ', g2: '2-топ', boys: 'ұлдар', girls: 'қыздар'};
const roomNames = {gym: 'спорт залы', free: 'бос кабинет', computer: 'компьютер сыныбы',
  labor_boys: 'шеберхана (ұлдар)', labor_girls: 'шеберхана (қыздар)'};
const viewNames = {class_id: 'Сынып', teacher: 'Мұғалім', room: 'Кабинет'};
const serverDetails = [
  [/^Schedule changed during the operation/, 'Іс-әрекет кезінде кесте өзгерді. Соңғы нұсқаны қайта жүктеңіз.'],
  [/^Optimization is already running/, 'Оңтайландыру қазір жүріп жатыр.'],
  [/^Requested schedule version does not exist/, 'Сұралған кесте нұсқасы жоқ.'],
  [/^Placement rejected/, 'Орналастыруды тексеру қабылдамады.'],
  [/^Input data needs correction/, 'Кіріс деректерін түзету қажет.'],
  [/^Import a workbook pair first/, 'Алдымен екі жұмыс кітабын жүктеңіз.'],
  [/^Provide a school approval record/, 'Бекіту туралы шешімнің нөмірін не сілтемесін енгізіңіз (1–300 таңба).'],
  [/^Unlock this block before moving it/, 'Сабақты жылжыту үшін алдымен бекітуден босатыңыз.'],
  [/^A school fixed lesson/, 'Мектеп бекіткен сабақтың уақытын мұнда өзгертуге болмайды.'],
  [/^Uncompressed Excel workbook exceeds/, 'Excel файлы ашылғанда 100 МиБ-тан асады.'],
  [/^Time limit must be between/, 'Уақыт шегі 0-ден 3600 секундқа дейін болуы керек.'],
  [/^Internal error/, 'Сервердің ішкі қатесі. Сервер журналын қараңыз.'],
  [/^This endpoint only accepts requests/, 'Сұрау тек жергілікті әкімші интерфейсінен қабылданады.'],
  [/^Use the loopback URL/, 'Іске қосу кезінде көрсетілген жергілікті мекенжайды пайдаланыңыз.'],
  [/^Search failed before the result could be saved/, 'Іздеу нәтиже сақталмай тұрып тоқтады.'],
];
const translateDetail = (text) => serverDetails.find(([pattern]) => pattern.test(text ?? ''))?.[1] ?? text;
const icons = {
  pin: '<path d="M9 4h6l-1 6 3 3H7l3-3z"/><path d="M12 13v7"/>',
  lock: '<rect x="5" y="11" width="14" height="9" rx="1"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
};

let input = null;
let template = null;
let current = null;
let versions = [];
let pollTimer = null;
let watching = false;
let blocks = new Map();
let slotLabels = new Map();
let selected = null;
let dragged = null;
const pending = {moves: new Map(), pins: new Map()};

/* ---------- Shared helpers ---------- */

let noticeTimer = null;

function notify(message, error = false) {
  const notice = byId('notice');
  notice.textContent = message;
  notice.dataset.error = String(error);
  notice.title = 'Жасыру';
  notice.hidden = false;
  clearTimeout(noticeTimer);
  if (!error) noticeTimer = setTimeout(() => { notice.hidden = true; }, 6000);
}

byId('notice').addEventListener('click', () => { byId('notice').hidden = true; });

async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok) {
    const errors = payload.errors?.slice(0, 4).map((row) =>
      `${reviewNames[row.code] ?? row.code} ${row.location} · ${row.detail}`).join(' / ');
    const failure = new Error(errors || translateDetail(payload.detail) || 'Сұрау орындалмады');
    failure.errors = payload.errors;
    throw failure;
  }
  return payload;
}

function run(id, action) {
  const button = byId(id);
  button.addEventListener('click', async () => {
    button.setAttribute('aria-busy', 'true');
    try {
      await action();
    } catch (error) {
      notify(error.message, true);
    } finally {
      button.removeAttribute('aria-busy');
    }
  });
}

function setOptions(select, items, currentValue) {
  select.replaceChildren(...items.map(([value, label]) => new Option(label, value)));
  if (currentValue !== undefined && items.some(([value]) => String(value) === String(currentValue))) {
    select.value = currentValue;
  }
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function table(target, columns, rows, numeric = new Set()) {
  const container = byId(target);
  container.replaceChildren();
  if (!rows.length) return;
  const region = element('div', 'table-region');
  region.tabIndex = 0;
  const view = document.createElement('table');
  const head = view.createTHead().insertRow();
  columns.forEach((title, index) => {
    const th = element('th', numeric.has(index) ? 'num' : '', title);
    th.scope = 'col';
    head.append(th);
  });
  const body = view.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    values.forEach((value, index) => {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? '—';
      if (numeric.has(index)) cell.className = 'num';
    });
  }
  region.append(view);
  container.append(region);
}

function issueTable(target, errors) {
  table(target, ['Тексеру', 'Қайда', 'Толығырақ'], (errors || []).map((item) =>
    [reviewNames[item.code] || item.code, readable(item.location), readable(translateDetail(item.detail))]));
}

function readable(text) {
  return String(text ?? '').replace(/\b[A-Z]\d+P\d+\b/g, (slot) => slotLabels.get(slot) || slot);
}

function room(name) {
  if (!name) return '—';
  if (name.startsWith('home-')) return `${name.slice(5)} каб.`;
  return roomNames[name] || name;
}

/* ---------- Tabs ---------- */

const panels = ['import', 'search', 'schedule', 'comparison'];

function showTab(name) {
  const tab = panels.includes(name) ? name : (versions.length ? 'schedule' : 'import');
  for (const id of panels) byId(id).hidden = id !== tab;
  for (const link of document.querySelectorAll('#tabs a')) {
    if (link.dataset.tab === tab) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
}

window.addEventListener('hashchange', () => showTab(location.hash.slice(1)));

/* ---------- Import and configuration ---------- */

async function fileBase64(id) {
  const file = byId(id).files[0];
  if (!file) throw new Error('XLSX файлын таңдаңыз');
  if (file.size > 8 * 1024 * 1024) throw new Error('Файлдың ең үлкен көлемі 8 МиБ');
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(new Error('Файлды оқу мүмкін болмады'));
    reader.readAsDataURL(file);
  });
}

async function detect(edition) {
  const [tariff, timetable] = await Promise.all([fileBase64('tariff'), fileBase64('workbook')]);
  const report = await request('/api/import', {tariff, timetable, edition});
  setOptions(byId('edition'), report.editions.map((item) => [
    item.id, `${item.date || item.school_year || 'Күні белгісіз'} · ${item.sheet} · ${item.first_row}-жол · ${item.class_lessons} сабақ`,
  ]), edition);
  byId('editions').hidden = false;
  byId('review-links').hidden = !edition;
  template = report.template;
  table('issues', ['Мәселе', 'Сынып', 'Пән', 'Ұяшықтар', 'Келісу коды'],
    report.issues.map((issue) => [reviewNames[issue.code] || issue.code, issue.class_id ?? issue.classes?.join(', '), issue.subject,
      issue.sources.map((item) => `${item.sheet}!${item.cell}`).join('\n'), issue.id]));
  notify(edition ? `Келісуді қажет ететін мәселелер: ${report.issues.length}` : `Табылған нұсқалар: ${report.editions.length}. Керегін таңдаңыз.`);
}

run('detect', () => detect());
run('review', () => detect(byId('edition').value));
run('template', () => {
  const blob = new Blob([JSON.stringify(template, null, 2)], {type: 'application/json'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'school-review-template.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

byId('configuration').addEventListener('change', async () => {
  const file = byId('configuration').files[0];
  input = null;
  byId('policies').disabled = true;
  if (!file) return;
  try {
    input = JSON.parse(await file.text());
    if (!input?.rules) throw new Error('Баптауда мектеп ережелері жоқ');
    byId('policies').disabled = false;
    for (const [key, [first, second]] of Object.entries(policyFields)) {
      const computer = key === 'unsplit_informatics';
      setOptions(byId(key), [['', 'Растауды қажет етеді'], [computer ? 'computer' : 'true', first],
        [computer ? 'home' : 'false', second]], input.rules[key] ?? '');
    }
    notify('Баптау жүктелді. Іздеу алдында оны тексеріңіз.');
  } catch (error) {
    input = null;
    notify(error.message, true);
  }
});

for (const [key, [, , confirmation]] of Object.entries(policyFields)) {
  byId(key).addEventListener('change', (event) => {
    const {value} = event.target;
    input.rules[key] = value === '' ? null : key === 'unsplit_informatics' ? value : value === 'true';
    if (input.confirmations) delete input.confirmations[confirmation];
    notify('Ереже өзгерді. Жұмыс іске қосылуы үшін келісу жазбасын жаңарту қажет.');
  });
}

run('check-input', async () => {
  if (!input) throw new Error('Келісілген баптау файлын таңдаңыз');
  const result = await request('/api/audit', {input});
  issueTable('input-report', result.errors);
  notify(result.valid ? `Кіріс деректері тексеруден өтті. Оқу блоктары: ${result.blocks}` : 'Кіріс деректерін түзетіңіз.', !result.valid);
});

/* ---------- Search ---------- */

function solverSettings() {
  return {parent: versions[0]?.id ?? null, limit: Number(byId('limit').value),
    workers: Number(byId('workers').value), seed: Number(byId('seed').value)};
}

async function poll() {
  clearTimeout(pollTimer);
  try {
    const state = await request('/api/status');
    const isRunning = state.status === 'RUNNING';
    for (const id of ['solve', 'synthetic', 'reoptimize']) byId(id).disabled = isRunning;
    byId('search-status').textContent = isRunning ?
      `${stageNames[state.stage] || state.stage} · ${Math.round(state.elapsed ?? 0)} с` :
      `${statusNames[state.status] || state.status}${state.elapsed ? ` · ${state.elapsed.toFixed(1)} с` : ''}`;
    if (isRunning) {
      pollTimer = setTimeout(poll, 1000);
      return;
    }
    issueTable('search-report', state.input?.errors || (state.diagnostics || []).map((detail) =>
      ({code: 'Модель', location: '', detail})));
    if (state.detail) notify(translateDetail(state.detail), true);
    if (state.status !== 'RUNNING') watching = watching && Boolean(state.revision);
    if (state.unsaved) notify(`Нәтиже тарихқа жазылмады, файлға сақталды: ${state.unsaved}`, true);
    if (watching && state.revision) {
      watching = false;
      await loadVersions(state.revision);
      notify(`${state.revision}-нұсқа дайын. Ол «Кесте» қойындысында ашылды.`);
    }
  } catch (error) {
    notify(error.message, true);
    pollTimer = setTimeout(poll, 3000);
  }
}

run('solve', async () => {
  if (!input) throw new Error('Алдымен «Бастапқы деректер» қойындысында келісілген баптауды жүктеңіз');
  await request('/api/solve', {...solverSettings(), input});
  watching = true;
  await poll();
});
run('synthetic', async () => {
  await request('/api/solve', {...solverSettings(), synthetic: true});
  watching = true;
  await poll();
});
run('reoptimize', async () => {
  if (!confirmDiscard()) return;
  await request('/api/reoptimize', solverSettings());
  watching = true;
  location.hash = '#search';
  await poll();
});

/* ---------- Versions ---------- */

async function loadVersions(selectedVersion) {
  versions = await request('/api/versions');
  setOptions(byId('version'), versions.map((item) => [item.id,
    `${item.id}-нұсқа · ${item.approved ? 'бекітілген' : 'жоба'} · ${item.created.slice(0, 16).replace('T', ' ')} UTC`]),
  selectedVersion);
  byId('empty-schedule').hidden = versions.length > 0;
  byId('version').disabled = !versions.length;
  if (versions.length) await loadSchedule();
  if (selectedVersion !== undefined) location.hash = '#schedule';
  showTab(location.hash.slice(1));
}

const isHead = () => current && current.id === versions[0]?.id;

async function loadSchedule() {
  const id = byId('version').value;
  const next = await request(`/api/schedule?version=${id}`);
  if (id !== byId('version').value) return;
  current = next;
  clearPending();
  indexBlocks();
  const badge = byId('release-status');
  badge.textContent = current.approved ? 'Бекітілді' : current.validation.approvable ?
    'Тексерілді, бекітуді күтуде' : current.assumptions.length ? 'Жоба · синтетикалық деректер' : 'Жоба';
  badge.dataset.state = current.approved ? 'approved' : 'draft';
  const head = isHead();
  byId('version-actions').hidden = false;
  byId('restore-controls').hidden = head;
  for (const control of ['edit-xlsx', 'reoptimize']) byId(control).disabled = !head;
  byId('approve-controls').hidden = !head || !current.validation.approvable || current.approved;
  byId('export-links').hidden = false;
  byId('ru-export').href = `/api/export?version=${id}&lang=ru`;
  byId('kk-export').href = `/api/export?version=${id}&lang=kk`;
  byId('edit-hint').textContent = !head ?
    'Бұл мұрағаттағы нұсқа, оны тек қарауға болады.' :
    'Сабақты басқа ұяшыққа сүйреңіз немесе сабақты, содан кейін жаңа орынды басыңыз. Орында сол сыныптың ' +
    'сабағы болса, сабақтар орын ауыстырады. Сақтау алдында барлық өзгеріс толық тексеруден өтеді.' +
    (current.approved ? ' Сақталған түзетулер жаңа жоба болады, бекітілген нұсқа өзгермейді.' : '');
  byId('edit-report').replaceChildren();
  renderSchedule(true);
  renderMetrics();
}

/* ---------- Schedule model ---------- */

function indexBlocks() {
  blocks = new Map();
  slotLabels = new Map();
  for (const [day, slots] of Object.entries(current.days)) {
    slots.forEach((slot, index) => slotLabels.set(slot, `${dateNames[day] || day}, ${index + 1}-сабақ`));
  }
  for (const row of current.rows) {
    const info = blocks.get(row.block) || {block: row.block, slot: row.slot, rows: [], classes: new Set(),
      fixed: row.fixed, mandatory: row.mandatory};
    info.rows.push(row);
    info.classes.add(row.class_id);
    blocks.set(row.block, info);
  }
}

const slotOf = (block) => pending.moves.get(block) ?? blocks.get(block).slot;
const isPinned = (block) => pending.pins.has(block) ? pending.pins.get(block) :
  blocks.get(block).fixed && !blocks.get(block).mandatory;
const isMovable = (block) => isHead() && !blocks.get(block).mandatory && !isPinned(block);

function setMove(block, slot) {
  if (slot === blocks.get(block).slot) pending.moves.delete(block);
  else pending.moves.set(block, slot);
}

function sharesClass(a, b) {
  for (const cls of blocks.get(a).classes) if (blocks.get(b).classes.has(cls)) return true;
  return false;
}

function canDrop(block, slot, cls) {
  if (!block || !isMovable(block)) return false;
  if (cls && !blocks.get(block).classes.has(cls)) return false;
  return slotOf(block) !== slot;
}

function move(block, slot) {
  const from = slotOf(block);
  const displaced = [...blocks.keys()].filter((other) =>
    other !== block && slotOf(other) === slot && sharesClass(block, other));
  const stuck = displaced.find((other) => !isMovable(other));
  if (stuck) {
    notify(`Бұл орында бекітілген сабақ тұр (${describe(stuck)}). Алдымен оны бекітуден босатыңыз.`, true);
    return;
  }
  setMove(block, slot);
  for (const other of displaced) setMove(other, from);
  selected = null;
  notify(displaced.length ? `Сабақтар орын ауыстырды: ${slotLabels.get(from)} ↔ ${slotLabels.get(slot)}.` :
    `Сабақ жылжытылды: ${slotLabels.get(slot)}.`);
  renderSchedule();
}

function clearPending() {
  pending.moves.clear();
  pending.pins.clear();
  selected = null;
}

function pendingCount() {
  return pending.moves.size + pending.pins.size;
}

function confirmDiscard() {
  return !pendingCount() || window.confirm('Кестедегі сақталмаған өзгерістер жоғалады. Жалғастырасыз ба?');
}

function describe(block) {
  const info = blocks.get(block);
  const row = info.rows[0];
  return `${[...info.classes].join(', ')} · ${row.subject_kk || row.subject}${row.group ? ` · ${groupNames[row.group] || row.group}` : ''}`;
}

/* ---------- Schedule rendering ---------- */

function lessonButton(block, view, column) {
  const info = blocks.get(block);
  const rows = info.rows.filter((row) => view === 'school' || view === 'class_id' ?
    row.class_id === column : row[view] === column);
  const shown = rows.length ? rows : info.rows;
  const first = shown[0];
  const button = element('button', 'lesson');
  button.type = 'button';
  button.dataset.block = block;
  const title = element('span', 'subject');
  title.append(element('span', '', first.subject_kk || first.subject));
  const pinned = isPinned(block);
  if (info.mandatory || pinned) {
    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    icon.setAttribute('viewBox', '0 0 24 24');
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML = info.mandatory ? icons.lock : icons.pin;
    title.append(icon);
  }
  button.append(title);
  const group = (row) => row.group ? groupNames[row.group] || row.group : '';
  const classes = [...info.classes].join(', ');
  const lines = view === 'school' ? [shown.map(group).filter(Boolean).join(', ')] :
    view === 'class_id' ? shown.map((row) => [group(row), row.teacher, room(row.room)].filter(Boolean).join(' · ')) :
      view === 'teacher' ? shown.map((row) => [classes, group(row), room(row.room)].filter(Boolean).join(' · ')) :
        shown.map((row) => [classes, group(row), row.teacher].filter(Boolean).join(' · '));
  for (const line of lines.filter(Boolean)) button.append(element('span', 'meta', line));
  button.classList.toggle('pinned', pinned);
  button.classList.toggle('mandatory', info.mandatory);
  button.classList.toggle('moved', pending.moves.has(block));
  button.classList.toggle('selected', selected === block);
  button.draggable = isMovable(block);
  const state = info.mandatory ? 'мектеп шешімімен бекітілген' : pinned ? 'бекітілген' :
    pending.moves.has(block) ? `жылжытылды, бұрын: ${slotLabels.get(info.slot)}` : '';
  button.title = [describe(block), ...info.rows.map((row) => `${row.teacher} · ${room(row.room)}`), state]
    .filter(Boolean).join('\n');
  button.setAttribute('aria-label', `${describe(block)}, ${slotLabels.get(slotOf(block))}${state ? `, ${state}` : ''}`);
  button.setAttribute('aria-pressed', String(selected === block));
  return button;
}

function cell(slot, cls, contents, view, column) {
  const td = document.createElement('td');
  td.dataset.slot = slot;
  if (cls) td.dataset.class = cls;
  for (const block of contents) td.append(lessonButton(block, view, column));
  if (selected && canDrop(selected, slot, cls)) {
    td.classList.add('target');
    td.tabIndex = 0;
    td.setAttribute('aria-label', `Осында жылжыту: ${slotLabels.get(slot)}`);
  }
  return td;
}

function renderSchedule(updateOptions = false) {
  if (!current) return;
  const view = byId('view').value;
  const select = byId('resource');
  byId('resource-label').hidden = view === 'school';
  if (view !== 'school') {
    byId('resource-name').textContent = viewNames[view];
    const resourceKey = {class_id: 'classes', teacher: 'teachers', room: 'rooms'}[view];
    if (updateOptions) {
      setOptions(select, current[resourceKey].map((key) => [key, view === 'room' ? room(key) : key]), select.value);
    }
  }
  const byCell = new Map();
  for (const [block, info] of blocks) {
    const slot = slotOf(block);
    const keys = view === 'school' ? [...info.classes] :
      info.rows.some((row) => row[view] === select.value) ? [select.value] : [];
    for (const key of keys) {
      const list = byCell.get(`${slot}|${key}`) || [];
      list.push(block);
      byCell.set(`${slot}|${key}`, list);
    }
  }
  const sorted = (list) => (list || []).sort();
  const grid = element('table', `grid${view === 'school' ? '' : ' days'}`);
  const head = grid.createTHead().insertRow();
  head.append(element('th', 'period', '№'));
  const body = grid.createTBody();
  if (view === 'school') {
    for (const cls of current.classes) head.append(element('th', '', cls));
    for (const [day, slots] of Object.entries(current.days)) {
      const dayRow = element('tr', 'day');
      const dayCell = element('th', '', dateNames[day] || day);
      dayCell.colSpan = current.classes.length + 1;
      dayRow.append(dayCell);
      body.append(dayRow);
      slots.forEach((slot, index) => {
        const row = body.insertRow();
        row.append(element('th', 'period', String(index + 1)));
        for (const cls of current.classes) row.append(cell(slot, cls, sorted(byCell.get(`${slot}|${cls}`)), view, cls));
      });
    }
  } else {
    const dayList = Object.entries(current.days);
    for (const [day] of dayList) head.append(element('th', '', dateNames[day] || day));
    const periods = Math.max(...dayList.map(([, slots]) => slots.length));
    const cls = view === 'class_id' ? select.value : null;
    for (let index = 0; index < periods; index += 1) {
      const row = body.insertRow();
      row.append(element('th', 'period', String(index + 1)));
      for (const [, slots] of dayList) {
        const slot = slots[index];
        row.append(slot ? cell(slot, cls, sorted(byCell.get(`${slot}|${select.value}`)), view, select.value) :
          document.createElement('td'));
      }
    }
  }
  const region = element('div', `grid-region${isHead() ? '' : ' readonly'}`);
  region.append(grid);
  const previous = byId('schedule-data').firstElementChild;
  const scroll = previous && !updateOptions ? [previous.scrollLeft, previous.scrollTop] : [0, 0];
  byId('schedule-data').replaceChildren(region);
  [region.scrollLeft, region.scrollTop] = scroll;
  renderSelection();
  renderPending();
}

function renderSelection() {
  const panel = byId('selection');
  panel.hidden = !selected;
  if (!selected) return;
  const info = blocks.get(selected);
  const text = byId('selection-text');
  text.replaceChildren();
  text.append(element('b', '', describe(selected)), ` · ${slotLabels.get(slotOf(selected))}`);
  if (pending.moves.has(selected)) text.append(` (бұрын: ${slotLabels.get(info.slot)})`);
  text.append(element('br'), info.rows.map((row) =>
    `${row.group ? `${groupNames[row.group] || row.group}: ` : ''}${row.teacher}, ${room(row.room)}`).join('; '));
  const hint = !isHead() ? '' : info.mandatory ? 'Уақытын мектеп шешімі белгілеген, мұнда өзгермейді.' :
    isPinned(selected) ? 'Сабақ бекітілген. Жылжыту үшін бекітуден босатыңыз.' :
      'Сабақты жылжыту үшін белгіленген ұяшықты басыңыз. Esc таңдауды алып тастайды.';
  if (hint) text.append(element('br'), hint);
  const pin = byId('pin-toggle');
  pin.hidden = !isHead() || info.mandatory;
  pin.textContent = isPinned(selected) ? 'Бекітуден босату' : 'Осы орынға бекіту';
}

function renderPending() {
  const moves = pending.moves.size;
  const pins = pending.pins.size;
  byId('pending').hidden = moves + pins === 0;
  byId('pending-text').textContent = `Сақталмаған: ${[
    moves ? `${moves} жылжыту` : '',
    pins ? `${pins} бекіту өзгерісі` : '',
  ].filter(Boolean).join(', ')}`;
}

function renderMetrics() {
  const format = (key, value) => {
    if (value == null) return null;
    if (key === 'F_decimal') return Number(value.toFixed(4));
    const [numerator, denominator] = String(value).split('/').map(Number);
    const number = denominator ? numerator / denominator : numerator;
    return Number.isInteger(number) ? number : Number(number.toFixed(1));
  };
  const rows = Object.entries(metricNames).map(([key, label]) => {
    const baseline = format(key, current.reference_metrics?.[key]);
    const present = format(key, current.metrics?.[key]);
    let change = '—';
    if (baseline != null && present != null && !neutralMetrics.has(key)) {
      const delta = present - baseline;
      const percent = baseline ? ` (${delta > 0 ? '+' : ''}${(delta / baseline * 100).toFixed(1)}%)` : '';
      change = element('span', delta < 0 ? 'better' : delta > 0 ? 'worse' : '',
        delta === 0 ? 'өзгеріссіз' : `${delta > 0 ? '+' : ''}${Number(delta.toFixed(4))}${percent}`);
    }
    return [label, baseline, present, change];
  });
  table('metrics', ['Көрсеткіш', 'Салыстыру негізі', `${current.id}-нұсқа`, 'Өзгеріс'], rows, new Set([1, 2, 3]));
}

/* ---------- Schedule interaction ---------- */

byId('schedule-data').addEventListener('click', (event) => {
  const lesson = event.target.closest('.lesson');
  const td = event.target.closest('td');
  if (selected && td?.classList.contains('target') && (!lesson || lesson.dataset.block !== selected)) {
    move(selected, td.dataset.slot);
    return;
  }
  if (!lesson) return;
  selected = selected === lesson.dataset.block ? null : lesson.dataset.block;
  renderSchedule();
  if (selected) byId('schedule-data').querySelector(`[data-block="${CSS.escape(selected)}"]`)?.focus();
});

byId('schedule-data').addEventListener('keydown', (event) => {
  const td = event.target.closest?.('td.target');
  if (td && event.target === td && (event.key === 'Enter' || event.key === ' ')) {
    event.preventDefault();
    move(selected, td.dataset.slot);
  }
});

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && selected) {
    selected = null;
    renderSchedule();
  }
});

byId('schedule-data').addEventListener('dragstart', (event) => {
  const lesson = event.target.closest('.lesson');
  if (!lesson) return;
  dragged = lesson.dataset.block;
  event.dataTransfer.setData('text/plain', dragged);
  event.dataTransfer.effectAllowed = 'move';
  lesson.classList.add('dragging');
});

byId('schedule-data').addEventListener('dragend', () => {
  dragged = null;
  for (const node of document.querySelectorAll('.dragging, .drop')) node.classList.remove('dragging', 'drop');
});

byId('schedule-data').addEventListener('dragover', (event) => {
  const td = event.target.closest('td');
  if (!td?.dataset.slot || !canDrop(dragged, td.dataset.slot, td.dataset.class)) return;
  event.preventDefault();
  for (const node of document.querySelectorAll('.drop')) if (node !== td) node.classList.remove('drop');
  td.classList.add('drop');
});

byId('schedule-data').addEventListener('drop', (event) => {
  const td = event.target.closest('td');
  if (!td?.dataset.slot || !canDrop(dragged, td.dataset.slot, td.dataset.class)) return;
  event.preventDefault();
  move(dragged, td.dataset.slot);
});

byId('pin-toggle').addEventListener('click', () => {
  const info = blocks.get(selected);
  const next = !isPinned(selected);
  if (next === (info.fixed && !info.mandatory)) pending.pins.delete(selected);
  else pending.pins.set(selected, next);
  renderSchedule();
});

byId('selection-clear').addEventListener('click', () => {
  selected = null;
  renderSchedule();
});

byId('discard').addEventListener('click', () => {
  clearPending();
  byId('edit-report').replaceChildren();
  notify('Өзгерістер болдырылмады.');
  renderSchedule();
});

byId('version').addEventListener('change', (event) => {
  if (!confirmDiscard()) {
    event.target.value = current.id;
    return;
  }
  loadSchedule().catch((error) => notify(error.message, true));
});
byId('view').addEventListener('change', () => renderSchedule(true));
byId('resource').addEventListener('change', () => renderSchedule(true));
window.addEventListener('beforeunload', (event) => {
  if (pending.moves.size + pending.pins.size) event.preventDefault();
});

async function mutate(path, body, message) {
  const result = await request(`/api/${path}`, body);
  clearPending();
  await loadVersions(result.revision);
  notify(message);
}

run('edit', async () => {
  try {
    await mutate('edit', {parent: current.id, moves: Object.fromEntries(pending.moves),
      pins: Object.fromEntries(pending.pins)}, 'Өзгерістер тексеруден өтіп, жаңа нұсқа ретінде сақталды.');
  } catch (error) {
    if (!error.errors) throw error;
    issueTable('edit-report', error.errors);
    byId('edit-report').scrollIntoView({block: 'nearest', behavior: 'smooth'});
    notify(`Тексеру ${error.errors.length} мәселе тапты. ` +
      'Өзгерістер сақталмады: оларды түзетіңіз немесе болдырмаңыз.', true);
  }
});
run('edit-xlsx', async () => {
  if (!confirmDiscard()) return;
  await mutate('edit', {parent: current.id, workbook: await fileBase64('edit-book')},
    'XLSX түзетулері тексеріліп, жаңа нұсқа ретінде сақталды.');
});
run('restore', () => mutate('restore', {parent: versions[0].id, version: current.id},
  'Таңдалған нұсқа қалпына келтіріліп, ағымдағы нұсқа болды.'));
run('approve', () => mutate('approve', {parent: current.id, record: byId('approval').value},
  'Кесте бекітілді.'));

showTab(location.hash.slice(1));
loadVersions().catch((error) => notify(error.message, true));
poll();
