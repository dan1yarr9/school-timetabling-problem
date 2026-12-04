const byId = (id) => document.getElementById(id);
const dateNames = {D1: 'Понедельник', D2: 'Вторник', D3: 'Среда', D4: 'Четверг', D5: 'Пятница'};
const metricNames = {
  AD: 'Дневное отклонение AD', B: 'Штраф за позицию B', Z: 'Пары сложных уроков Z', F_decimal: 'Индекс F',
  peak: 'Дневной пик', fairness: 'Разброс пиков классов', teacher_gaps: 'Окна преподавателей',
  pupil_gaps: 'Окна учеников', changes: 'Перемещённые блоки', comparison_blocks: 'Сопоставимые блоки',
  preferences: 'Штраф за пожелания',
};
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
  teacher_conflict: 'Преподаватель занят', room_conflict: 'Кабинет занят', pupil_conflict: 'Ученики заняты',
  fixed_lesson: 'Закреплённый урок перемещён', unconfirmed: 'Нужно подтверждение школы',
  source_review: 'Нужно согласование исходных данных', schema: 'Заполните поле по схеме',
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

let input = null;
let template = null;
let current = null;
let versions = [];
let pollTimer = null;

function notify(message, error = false) {
  const notice = byId('notice');
  notice.textContent = message;
  notice.dataset.error = String(error);
  notice.hidden = false;
}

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
    throw new Error(errors || payload.detail || 'Ошибка запроса');
  }
  return payload;
}

function run(id, action) {
  byId(id).addEventListener('click', async () => {
    try {
      await action();
    } catch (error) {
      notify(error.message, true);
    }
  });
}

function setOptions(select, items, currentValue) {
  select.replaceChildren(...items.map(([value, label]) => new Option(label, value)));
  if (currentValue !== undefined && items.some(([value]) => String(value) === String(currentValue))) {
    select.value = currentValue;
  }
}

function table(target, columns, rows) {
  const container = byId(target);
  container.replaceChildren();
  if (!rows.length) return;
  const region = document.createElement('div');
  region.className = 'table-region';
  region.tabIndex = 0;
  const view = document.createElement('table');
  const head = view.createTHead().insertRow();
  for (const title of columns) {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = title;
    head.append(th);
  }
  const body = view.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    values.forEach((value) => { row.insertCell().textContent = value ?? '—'; });
  }
  region.append(view);
  container.append(region);
}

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
    notify('Конфигурация загружена. Запустите проверку перед поиском.');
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

function inputTable(target, errors) {
  table(target, ['Проверка', 'Поле', 'Описание'],
    (errors || []).map((item) => [reviewNames[item.code] || item.code, item.location, item.detail]));
}

run('check-input', async () => {
  if (!input) throw new Error('Выберите согласованный файл конфигурации');
  const result = await request('/api/audit', {input});
  inputTable('input-report', result.errors);
  notify(result.valid ? `Входные данные прошли проверку. Учебных блоков: ${result.blocks}` : 'Исправьте входные данные.', !result.valid);
});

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
    inputTable('search-report', state.input?.errors || (state.diagnostics || []).map((detail) =>
      ({code: 'Модель', location: '', detail})));
    if (state.detail) notify(state.detail, true);
    if (state.unsaved) notify(`Результат не записан в историю и сохранён в файл: ${state.unsaved}`, true);
    if (state.revision) await loadVersions(state.revision);
  } catch (error) {
    notify(error.message, true);
    pollTimer = setTimeout(poll, 3000);
  }
}

run('solve', async () => {
  if (!input) throw new Error('Сначала загрузите согласованную конфигурацию');
  await request('/api/solve', {...solverSettings(), input});
  await poll();
});
run('synthetic', async () => {
  await request('/api/solve', {...solverSettings(), synthetic: true});
  await poll();
});
run('reoptimize', async () => {
  await request('/api/reoptimize', solverSettings());
  await poll();
});

async function loadVersions(selected) {
  versions = await request('/api/versions');
  setOptions(byId('version'), versions.map((item) => [item.id,
    `Версия ${item.id} · ${item.approved ? 'утверждена' : 'черновик'} · ${item.created.slice(0, 16).replace('T', ' ')} UTC`]), selected);
  if (versions.length) await loadSchedule();
  else byId('release-status').textContent = 'Проверенных версий пока нет.';
}

async function loadSchedule() {
  const id = byId('version').value;
  const next = await request(`/api/schedule?version=${id}`);
  if (id !== byId('version').value) return;
  current = next;
  const label = current.approved ? 'Утверждено' : current.validation.approvable ?
    'Проверено, ожидает утверждения' : 'Черновик';
  byId('release-status').textContent = `${label} · ${current.validation.class_lessons} классных уроков` +
    (current.assumptions.length ? ' · синтетические или неподтверждённые параметры' : '');
  byId('release-status').className = current.approved ? '' : 'warning';
  const head = current.id === versions[0].id;
  for (const control of ['edit', 'edit-xlsx', 'reoptimize']) byId(control).disabled = !head;
  byId('restore').disabled = head;
  byId('approve-controls').hidden = !head || !current.validation.approvable || current.approved;
  byId('edit-panel').hidden = false;
  byId('export-links').hidden = false;
  byId('ru-export').href = `/api/export?version=${id}&lang=ru`;
  byId('kk-export').href = `/api/export?version=${id}&lang=kk`;
  setOptions(byId('block'), [...new Map(current.rows.map((row) => [row.block,
    `${row.class_id} · ${row.subject} · ${row.slot}${row.fixed ? ' · закреплён' : ''}`])).entries()]);
  setOptions(byId('slot'), Object.entries(current.days).flatMap(([day, slots]) => slots.map(
    (slot, index) => [slot, `${dateNames[day] || day} · ${index + 1}`])));
  updateSlot();
  renderSchedule(true);
  table('metrics', ['Метрика', 'Исходное', 'Текущее'], Object.entries(metricNames).map(([key, label]) => {
    const baseline = current.reference_metrics?.[key];
    const present = current.metrics?.[key];
    return [label, key === 'F_decimal' && baseline != null ? baseline.toFixed(6) : baseline,
      key === 'F_decimal' && present != null ? present.toFixed(6) : present];
  }));
}

function renderSchedule(updateOptions = false) {
  if (!current) return;
  const view = byId('view').value;
  const select = byId('resource');
  byId('resource-label').hidden = view === 'school';
  if (view === 'school') {
    const matrix = new Map();
    for (const row of current.rows) {
      const key = `${row.slot}/${row.class_id}`;
      const entry = matrix.get(key) || [];
      entry.push(row.subject + (row.group ? ` · ${row.group}` : ''));
      matrix.set(key, entry);
    }
    table('schedule-data', ['День', 'Урок', ...current.classes], Object.entries(current.days).flatMap(
      ([day, slots]) => slots.map((slot, index) =>
        [dateNames[day] || day, index + 1, ...current.classes.map((cls) => (matrix.get(`${slot}/${cls}`) || []).join('\n'))])));
    return;
  }
  const resourceKey = {class_id: 'classes', teacher: 'teachers', room: 'rooms'}[view];
  if (updateOptions) setOptions(select, current[resourceKey].map((key) => [key, key]), select.value);
  table('schedule-data', ['День', 'Урок', 'Класс', 'Предмет', 'Группа', 'Преподаватель', 'Кабинет'],
    current.rows.filter((row) => row[view] === select.value).map((row) => [
      dateNames[row.day] || row.day, row.period, row.class_id, row.subject, row.group, row.teacher, row.room]));
}

function updateSlot() {
  const row = current?.rows.find((item) => item.block === byId('block').value);
  if (row) byId('slot').value = row.slot;
  byId('pin').value = '';
  byId('pin').disabled = Boolean(row?.mandatory);
  byId('slot').disabled = Boolean(row?.mandatory);
}

byId('version').addEventListener('change', () => loadSchedule().catch((error) => notify(error.message, true)));
byId('view').addEventListener('change', () => renderSchedule(true));
byId('resource').addEventListener('change', () => renderSchedule());
byId('block').addEventListener('change', updateSlot);

async function mutate(path, body, message) {
  const result = await request(`/api/${path}`, body);
  await loadVersions(result.revision);
  notify(message);
}

run('edit', () => {
  const block = byId('block').value;
  const pin = byId('pin').value;
  return mutate('edit', {parent: current.id, moves: {[block]: byId('slot').value},
    pins: pin ? {[block]: pin === 'true'} : {}}, 'Изменение проверено. Сохранена новая версия.');
});
run('edit-xlsx', async () => mutate('edit', {parent: current.id, workbook: await fileBase64('edit-book')},
  'Правки из XLSX проверены. Сохранена новая версия.'));
run('restore', () => mutate('restore', {parent: versions[0].id, version: current.id}, 'Восстановление сохранено как новая версия.'));
run('approve', () => mutate('approve', {parent: current.id, record: byId('approval').value}, 'Утверждённая версия сохранена.'));

loadVersions().catch((error) => notify(error.message, true));
poll();
