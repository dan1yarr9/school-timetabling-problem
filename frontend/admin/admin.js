const byId = (id) => document.getElementById(id);
const dateNames = {D1: 'Понедельник', D2: 'Вторник', D3: 'Среда', D4: 'Четверг', D5: 'Пятница', D6: 'Суббота'};
const metricNames = {
  F_decimal: 'Индекс нагрузки F', AD: 'Дневное отклонение AD', B: 'Штраф за позицию B', Z: 'Пары сложных уроков Z',
  peak: 'Дневной пик', fairness: 'Разброс пиков классов', teacher_gaps: 'Окна преподавателей',
  pupil_gaps: 'Окна учеников', preferences: 'Штраф за пожелания', changes: 'Перемещённые блоки',
  comparison_blocks: 'Сопоставимые блоки',
};
const neutralMetrics = new Set(['changes', 'comparison_blocks']);
const reviewNames = {
  group_teacher_order: 'Указать порядок преподавателей групп',
  labor_teacher_split: 'Назначить преподавателей мальчикам и девочкам',
  outside_class_hours: 'Уточнить дополнительные часы и занятые слоты',
  safety_teacher: 'Назначить преподавателей ЗжТ/ЖК',
  missing_teacher: 'Отсутствует преподаватель', missing_subject: 'Отсутствует предмет',
  multiple_tariff_rows: 'Несколько назначений по одному предмету и классу',
  class_tariff_hours_differ: 'Часы в расписании и тарификации расходятся',
  tariff_total_mismatch: 'Не сходится сумма строки',
  missing_tariff_assignment: 'Не найдено назначение в тарификации',
  profile_assignment_required: 'Уточнить назначение профильного урока',
  unallocated_profile_or_extra_hours: 'Дополнительные часы без привязки к классу',
  teacher_without_class_hours: 'Строка преподавателя без часов',
  period_number: 'Уточнить номер урока', unknown_tariff_subject: 'Неизвестный предмет тарификации',
  unknown_timetable_subject: 'Неизвестный предмет расписания',
  tariff_without_scheduled_course: 'Часы без уроков в сетке',
  teacher_conflict: 'Преподаватель ведёт два урока одновременно', room_conflict: 'Кабинет занят дважды',
  pupil_conflict: 'У класса два урока одновременно', fixed_lesson: 'Закреплённый урок перемещён',
  unconfirmed: 'Нужно подтверждение школы', source_review: 'Нужно согласование исходных данных',
  schema: 'Заполните поле по схеме', missing_block: 'Урок не размещён', unknown_block: 'Неизвестный урок',
  unknown_slot: 'Неизвестный урок в сетке', pupil_curriculum_hours: 'Не совпадают часы по учебному плану',
  teacher_availability: 'Преподаватель недоступен в это время', room_availability: 'Кабинет недоступен в это время',
  class_availability: 'Класс недоступен в это время', course_availability: 'Предмет нельзя ставить в это время',
  block_availability: 'Урок нельзя ставить в это время', home_not_released: 'Домашний кабинет ещё занят',
  language_room_choice: 'Нет свободного кабинета для языковой группы',
  unexpected_room_choice: 'Лишний выбор кабинета', room_pupil_capacity: 'Кабинет не вмещает учеников',
  start_at_first: 'Уроки начинаются не с первого', pupil_gaps: 'Окно у учеников',
  heavy_daily_limit: 'Слишком много сложных уроков за день', course_daily_limit: 'Слишком много уроков предмета за день',
  double_lesson: 'Сдвоенный урок запрещён', daily_limit: 'Нарушен дневной лимит', weekly_limit: 'Нарушен недельный лимит',
};
const stageNames = {
  feasibility: 'Поиск допустимой сетки', cognitive: 'Снижение расчётной нагрузки',
  preparing: 'Подготовка', peak: 'Снижение дневного пика', fairness: 'Баланс между классами',
  teacher_gaps: 'Сокращение окон преподавателей', pupil_gaps: 'Сокращение окон учеников',
  changes: 'Сокращение числа переносов', preferences: 'Учёт пожеланий',
};
const statusNames = {
  IDLE: 'Ожидает запуска', OPTIMAL: 'Найдено оптимальное расписание', FEASIBLE: 'Найдено допустимое расписание',
  INFEASIBLE: 'Ограничения несовместимы', UNKNOWN: 'Лимит исчерпан без проверенного решения',
  MODEL_INVALID: 'Ошибка конфигурации модели', INPUT_INVALID: 'Сначала исправьте входные данные',
  VALIDATION_FAILED: 'Независимая проверка отклонила результат', ERROR: 'Операция завершилась ошибкой',
  STALE: 'Расписание найдено, но версия изменилась во время поиска',
};
const policyFields = {
  pupil_gaps: ['Разрешены', 'Запрещены', 'pupil_gaps'],
  doubles: ['Разрешены', 'Запрещены', 'double_lessons'],
  start_at_first: ['Обязательно', 'Необязательно', 'bell_schedule'],
  unsplit_informatics: ['Кабинет информатики', 'Закреплённый кабинет', 'informatics_unsplit_room'],
};
const groupNames = {g1: 'гр. 1', g2: 'гр. 2', boys: 'мальчики', girls: 'девочки'};
const roomNames = {gym: 'спортзал', free: 'свободный кабинет', computer: 'компьютерный класс',
  labor_boys: 'мастерская (мальчики)', labor_girls: 'мастерская (девочки)'};
const viewNames = {class_id: 'Класс', teacher: 'Преподаватель', room: 'Кабинет'};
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
  notice.title = 'Скрыть';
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
    const failure = new Error(errors || payload.detail || 'Ошибка запроса');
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
  table(target, ['Проверка', 'Где', 'Подробности'], (errors || []).map((item) =>
    [reviewNames[item.code] || item.code, readable(item.location), readable(item.detail)]));
}

function readable(text) {
  return String(text ?? '').replace(/\b[A-Z]\d+P\d+\b/g, (slot) => slotLabels.get(slot) || slot);
}

function room(name) {
  if (!name) return '—';
  if (name.startsWith('home-')) return `каб. ${name.slice(5)}`;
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
  if (!file) throw new Error('Выберите файл XLSX');
  if (file.size > 8 * 1024 * 1024) throw new Error('Максимальный размер файла 8 МиБ');
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(new Error('Файл не удалось прочитать'));
    reader.readAsDataURL(file);
  });
}

async function detect(edition) {
  const [tariff, timetable] = await Promise.all([fileBase64('tariff'), fileBase64('workbook')]);
  const report = await request('/api/import', {tariff, timetable, edition});
  setOptions(byId('edition'), report.editions.map((item) => [
    item.id, `${item.date || item.school_year || 'Дата неизвестна'} · ${item.sheet} · строка ${item.first_row} · ${item.class_lessons} уроков`,
  ]), edition);
  byId('editions').hidden = false;
  byId('review-links').hidden = !edition;
  template = report.template;
  table('issues', ['Проблема', 'Класс', 'Предмет', 'Ячейки', 'Код согласования'],
    report.issues.map((issue) => [reviewNames[issue.code] || issue.code, issue.class_id ?? issue.classes?.join(', '), issue.subject,
      issue.sources.map((item) => `${item.sheet}!${item.cell}`).join('\n'), issue.id]));
  notify(edition ? `Требуют согласования: ${report.issues.length}` : `Найдено редакций: ${report.editions.length}. Выберите нужную.`);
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
    if (!input?.rules) throw new Error('В конфигурации отсутствуют правила школы');
    byId('policies').disabled = false;
    for (const [key, [first, second]] of Object.entries(policyFields)) {
      const computer = key === 'unsplit_informatics';
      setOptions(byId(key), [['', 'Требует подтверждения'], [computer ? 'computer' : 'true', first],
        [computer ? 'home' : 'false', second]], input.rules[key] ?? '');
    }
    notify('Конфигурация загружена. Проверьте её перед поиском.');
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
    notify('Правило изменено. Для рабочего запуска требуется обновить запись о согласовании.');
  });
}

run('check-input', async () => {
  if (!input) throw new Error('Выберите согласованный файл конфигурации');
  const result = await request('/api/audit', {input});
  issueTable('input-report', result.errors);
  notify(result.valid ? `Входные данные прошли проверку. Учебных блоков: ${result.blocks}` : 'Исправьте входные данные.', !result.valid);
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
      `${stageNames[state.stage] || state.stage} · ${Math.round(state.elapsed ?? 0)} сек.` :
      `${statusNames[state.status] || state.status}${state.elapsed ? ` · ${state.elapsed.toFixed(1)} сек.` : ''}`;
    if (isRunning) {
      pollTimer = setTimeout(poll, 1000);
      return;
    }
    issueTable('search-report', state.input?.errors || (state.diagnostics || []).map((detail) =>
      ({code: 'Модель', location: '', detail})));
    if (state.detail) notify(state.detail, true);
    if (state.status !== 'RUNNING') watching = watching && Boolean(state.revision);
    if (state.unsaved) notify(`Результат не записан в историю и сохранён в файл: ${state.unsaved}`, true);
    if (watching && state.revision) {
      watching = false;
      await loadVersions(state.revision);
      notify(`Готова версия ${state.revision}. Она открыта на вкладке «Расписание».`);
    }
  } catch (error) {
    notify(error.message, true);
    pollTimer = setTimeout(poll, 3000);
  }
}

run('solve', async () => {
  if (!input) throw new Error('Сначала загрузите согласованную конфигурацию на вкладке «Исходные данные»');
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
    `Версия ${item.id} · ${item.approved ? 'утверждена' : 'черновик'} · ${item.created.slice(0, 16).replace('T', ' ')} UTC`]),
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
  badge.textContent = current.approved ? 'Утверждено' : current.validation.approvable ?
    'Проверено, ожидает утверждения' : current.assumptions.length ? 'Черновик · синтетические данные' : 'Черновик';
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
    'Это архивная версия, она открыта только для просмотра.' :
    'Перетащите урок в другую ячейку или щёлкните по уроку, а затем по новому месту. Если место занято уроком ' +
    'того же класса, уроки поменяются местами. Перед сохранением все изменения проходят полную проверку.' +
    (current.approved ? ' Сохранённые правки станут новым черновиком, утверждённая версия не изменится.' : '');
  byId('edit-report').replaceChildren();
  renderSchedule(true);
  renderMetrics();
}

/* ---------- Schedule model ---------- */

function indexBlocks() {
  blocks = new Map();
  slotLabels = new Map();
  for (const [day, slots] of Object.entries(current.days)) {
    slots.forEach((slot, index) => slotLabels.set(slot, `${dateNames[day] || day}, ${index + 1}-й урок`));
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
    notify(`На этом месте закреплённый урок (${describe(stuck)}). Сначала открепите его.`, true);
    return;
  }
  setMove(block, slot);
  for (const other of displaced) setMove(other, from);
  selected = null;
  notify(displaced.length ? `Уроки поменялись местами: ${slotLabels.get(from)} ↔ ${slotLabels.get(slot)}.` :
    `Урок перенесён на ${slotLabels.get(slot)}.`);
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
  return !pendingCount() || window.confirm('Несохранённые изменения расписания будут потеряны. Продолжить?');
}

function describe(block) {
  const info = blocks.get(block);
  const row = info.rows[0];
  return `${[...info.classes].join(', ')} · ${row.subject}${row.group ? ` · ${groupNames[row.group] || row.group}` : ''}`;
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
  title.append(element('span', '', first.subject));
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
  const state = info.mandatory ? 'закреплён решением школы' : pinned ? 'закреплён' :
    pending.moves.has(block) ? `перенесён, было: ${slotLabels.get(info.slot)}` : '';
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
    td.setAttribute('aria-label', `Перенести сюда: ${slotLabels.get(slot)}`);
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
  if (pending.moves.has(selected)) text.append(` (было: ${slotLabels.get(info.slot)})`);
  text.append(element('br'), info.rows.map((row) =>
    `${row.group ? `${groupNames[row.group] || row.group}: ` : ''}${row.teacher}, ${room(row.room)}`).join('; '));
  const hint = !isHead() ? '' : info.mandatory ? 'Время задано решением школы и здесь не меняется.' :
    isPinned(selected) ? 'Урок закреплён. Открепите его, чтобы перенести.' :
      'Щёлкните по подсвеченной ячейке, чтобы перенести урок. Esc снимает выделение.';
  if (hint) text.append(element('br'), hint);
  const pin = byId('pin-toggle');
  pin.hidden = !isHead() || info.mandatory;
  pin.textContent = isPinned(selected) ? 'Открепить' : 'Закрепить на этом месте';
}

function renderPending() {
  const moves = pending.moves.size;
  const pins = pending.pins.size;
  byId('pending').hidden = moves + pins === 0;
  byId('pending-text').textContent = `Не сохранено: ${[
    moves ? `${moves} ${plural(moves, 'перенос', 'переноса', 'переносов')}` : '',
    pins ? `${pins} ${plural(pins, 'изменение закрепления', 'изменения закрепления', 'изменений закрепления')}` : '',
  ].filter(Boolean).join(', ')}`;
}

function plural(count, one, few, many) {
  const tens = count % 100;
  const units = count % 10;
  if (tens >= 11 && tens <= 14) return many;
  if (units === 1) return one;
  return units >= 2 && units <= 4 ? few : many;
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
        delta === 0 ? 'без изменений' : `${delta > 0 ? '+' : ''}${Number(delta.toFixed(4))}${percent}`);
    }
    return [label, baseline, present, change];
  });
  table('metrics', ['Метрика', 'База сравнения', `Версия ${current.id}`, 'Изменение'], rows, new Set([1, 2, 3]));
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
  notify('Изменения отменены.');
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
      pins: Object.fromEntries(pending.pins)}, 'Изменения прошли проверку и сохранены как новая версия.');
  } catch (error) {
    if (!error.errors) throw error;
    issueTable('edit-report', error.errors);
    byId('edit-report').scrollIntoView({block: 'nearest', behavior: 'smooth'});
    notify(`Проверка нашла ${error.errors.length} ${plural(error.errors.length, 'проблему', 'проблемы', 'проблем')}. ` +
      'Изменения не сохранены: исправьте их или отмените.', true);
  }
});
run('edit-xlsx', async () => {
  if (!confirmDiscard()) return;
  await mutate('edit', {parent: current.id, workbook: await fileBase64('edit-book')},
    'Правки из XLSX проверены и сохранены как новая версия.');
});
run('restore', () => mutate('restore', {parent: versions[0].id, version: current.id},
  'Выбранная версия восстановлена и стала текущей.'));
run('approve', () => mutate('approve', {parent: current.id, record: byId('approval').value},
  'Расписание утверждено.'));

showTab(location.hash.slice(1));
loadVersions().catch((error) => notify(error.message, true));
poll();
