import { escapeHtml as h } from './view.js';
import './school-pilot.css';

const metricNames = { F: 'Мақсаттық функция', D_K: 'Апталық үлестен ауытқу', B: 'Сабақ уақытының айыбы', Z: 'Қатар тұрған күрделі сабақтар' };
type Metric = keyof typeof metricNames;
type Metrics = Record<Metric, string | number> & { hours: string | number };
type Stage = 'before' | 'after';
type Mode = Stage | 'comparison';
type GridRow = { day: string; lesson: number; classes: Record<string, string> };
type Conflict = { status: string; classes: string[]; day: string; lesson: number; resource: string };
type Pilot = {
  date: string;
  classes: string[];
  fixedSlots: number;
  featuredSlots: string[];
  changedSlots: number;
  metrics: Record<Stage, Metrics> & {
    F_improvement_percent_decimal: string;
    solver: { status: string; objective: string; best_bound: string; objective_scale: string; bound_on_F: string };
  };
  perClass: Record<string, Record<Stage, Metrics>>;
  grids: Record<Stage, GridRow[]>;
  conflicts: Conflict[];
};

const weekdays: Record<string, string> = {
  Monday: 'Дүйсенбі', Tuesday: 'Сейсенбі', Wednesday: 'Сәрсенбі', Thursday: 'Бейсенбі', Friday: 'Жұма',
};
const subjectNames: Record<string, string> = {
  'матем': 'Математика', 'матем(с)': 'Математика (с)', 'қазақ т': 'Қазақ тілі', 'орыс т': 'Орыс тілі',
  'ағыл': 'Ағылшын тілі', 'ағылш': 'Ағылшын тілі', 'инфор': 'Информатика', 'информ': 'Информатика',
  'физ': 'Физика', 'физика': 'Физика', 'химия': 'Химия', 'био': 'Биология', 'биол': 'Биология',
  'биолог': 'Биология', 'тарих': 'Тарих', 'геогр': 'География', 'дене': 'Дене шынықтыру',
  'бәд': 'БӘД', 'құқық': 'Құқық', 'зжт/жк': 'ЗжТ/ЖК',
};
const resources: Record<string, string> = {
  math_teacher: 'Математика мұғалімі',
  informatics_physics_teacher: 'Информатика және физика мұғалімі',
  russian_teacher: 'Орыс тілі мұғалімі',
  pe: 'Спорт залы / алаңы',
  physics: 'Физика кабинеті',
  chemistry: 'Химия кабинеті',
  biology: 'Биология кабинеті',
  english_groups: 'Ағылшын тілі кабинеттері мен мұғалімдері',
  informatics_groups: 'Информатика кабинеттері мен мұғалімдері',
};
const conflictBasis: Record<string, string> = {
  teacher_overlap_inferred: 'Тарификацияда бір үміткер көрсетілген',
  teacher_overlap_conditional: 'Мұғалім тағайындауына тәуелді',
  concurrent_room_type_demand: 'Бір типтегі ресурсқа қатар сұраныс',
  parallel_group_resources_unverified: 'Топтарға бөлінген жағдайда',
};
const modes: Record<Mode, string> = { comparison: 'Салыстыру', before: 'Бастапқы', after: 'Оңтайландырылған' };
const downloads = {
  'original_grid.csv': 'Бастапқы кесте',
  'optimized_grid.csv': 'Оңтайландырылған кесте',
  'metrics_exact.json': 'Дәл көрсеткіштер',
  'metrics_by_class.csv': 'Сыныптар бойынша көрсеткіштер',
  'solver_excerpt.txt': 'Шешкіш журналы',
  'paper_paragraph_kk.txt': 'Мақалаға арналған мәтін',
};
const number = (value: number, maximumFractionDigits = 2) =>
  new Intl.NumberFormat('kk-KZ', { maximumFractionDigits, useGrouping: false }).format(value);
const decimal = (value: string | number) => {
  const [numerator, denominator = '1'] = String(value).split('/');
  return Number(numerator) / Number(denominator);
};
const formatted = (value: string | number, metric: Metric) => number(decimal(value), metric === 'F' ? 6 : 2);
const classLabel = (value: string) => `${value.slice(0, -1)} «${value.slice(-1).toUpperCase()}»`;
const subject = (value: string) => subjectNames[value.toLocaleLowerCase('kk-KZ')] ?? value;
const metricKeys = Object.keys(metricNames) as Metric[];
const metricLabel = (key: Metric) => key === 'D_K' ? 'D<sub>K</sub>' : key;
let pending: Promise<Pilot> | undefined;
let selectedClass = '11в';
let mode: Mode = 'comparison';

function metrics(pilot: Pilot) {
  return `<dl class="school-metrics">${metricKeys.map((key) => `<div>
    <dt>${metricLabel(key)} <span>${metricNames[key]}</span></dt>
    <dd><span>${formatted(pilot.metrics.before[key], key)}</span> <span aria-hidden="true">→</span>
      <strong>${formatted(pilot.metrics.after[key], key)}</strong></dd>
  </div>`).join('')}</dl>`;
}

function schedule(pilot: Pilot) {
  const locked = new Set(pilot.featuredSlots);
  const periods = [...new Set(pilot.grids.before.map((row) => row.lesson))];
  const grid = (stage: Stage) => new Map(pilot.grids[stage].map((row) => [
    `${row.day}:${row.lesson}`, subject(row.classes[selectedClass]),
  ]));
  const before = grid('before');
  const after = grid('after');
  return `<div class="school-table-scroll"><table class="school-table school-schedule-table">
    <caption class="sr-only">${h(classLabel(selectedClass))} · ${modes[mode]}</caption>
    <thead><tr><th scope="col">Сабақ</th>${Object.values(weekdays).map((day) => `<th scope="col">${day}</th>`).join('')}</tr></thead>
    <tbody>${periods.map((lesson) => `<tr><th scope="row">${lesson}</th>${Object.keys(weekdays).map((day) => {
      const key = `${day}:${lesson}`;
      const oldSubject = before.get(key);
      const newSubject = after.get(key);
      const changed = oldSubject !== newSubject;
      const pinned = selectedClass === '11в' && locked.has(key);
      const value = mode === 'before' ? oldSubject : newSubject;
      const comparison = mode === 'comparison' && changed;
      return `<td class="${comparison ? 'school-changed' : ''}"${pinned ? ' data-pinned="true"' : ''}>
        ${comparison ? `<small class="school-previous"><span class="sr-only">Бастапқы: </span>${h(oldSubject || '—')}</small>` : ''}
        <span>${comparison ? '<span class="sr-only">Оңтайландырылған: </span>' : ''}${h(value || '—')}</span>
        ${pinned ? '<small class="school-pinned">Бекітілген</small>' : ''}
      </td>`;
    }).join('')}</tr>`).join('')}</tbody>
  </table></div>`;
}

function classMetrics(pilot: Pilot) {
  return `<div class="school-table-scroll"><table class="school-table school-class-metrics">
    <thead><tr><th scope="col">Сынып</th><th scope="col">Апталық сабақ</th>
      ${metricKeys.map((key) => `<th scope="col">${metricLabel(key)}</th>`).join('')}</tr></thead>
    <tbody>${pilot.classes.map((classId) => {
      const { before, after } = pilot.perClass[classId];
      return `<tr><th scope="row">${h(classLabel(classId))}</th><td>${number(decimal(after.hours), 0)}</td>
        ${metricKeys.map((key) => `<td>${formatted(before[key], key)} → <strong>${formatted(after[key], key)}</strong></td>`).join('')}</tr>`;
    }).join('')}</tbody>
  </table></div>`;
}

function conflicts(rows: Conflict[]) {
  return `<div class="school-table-scroll"><table class="school-table">
    <thead><tr><th scope="col">Сыныптар</th><th scope="col">Күн</th><th scope="col">Сабақ</th><th scope="col">Ресурс</th><th scope="col">Негізі</th></tr></thead>
    <tbody>${rows.map((row) => `<tr><td>${h(row.classes.map(classLabel).join(', '))}</td><td>${h(weekdays[row.day])}</td>
      <td>${row.lesson}</td><td>${h(resources[row.resource])}</td><td>${h(conflictBasis[row.status])}</td></tr>`).join('')}</tbody>
  </table></div>`;
}

function page(root: HTMLElement, pilot: Pilot) {
  const teacherConflicts = pilot.conflicts.filter((row) => row.status.startsWith('teacher_overlap'));
  const otherConflicts = pilot.conflicts.filter((row) => !row.status.startsWith('teacher_overlap'));
  const { solver } = pilot.metrics;
  const date = pilot.date.split('-').reverse().join('.');
  root.innerHTML = `<article class="school-page">
    <header class="school-hero">
      <div>
        <p class="small-label"><time datetime="${h(pilot.date)}">${h(date)}</time> · 10–11-сыныптар</p>
        <h1>Мектептің сабақ кестесі</h1>
        <p>10–11-сыныптардың апталық сабақ кестесі</p>
      </div>
      <div class="school-result"><strong>−${number(Number(pilot.metrics.F_improvement_percent_decimal))}%</strong>
        <span>Пилоттағы F төмендеуі</span>
      </div>
    </header>
    ${metrics(pilot)}
    <section class="school-section" aria-labelledby="school-schedule-heading">
      <div class="school-section-heading"><div><h2 id="school-schedule-heading">Апта кестесі</h2>
        <p>${pilot.classes.length} сынып · ${pilot.metrics.after.hours} сабақ орны сақталды · ${pilot.changedSlots} орындағы пән ауысты</p></div>
        <div class="school-controls">
          <label for="school-class">Сынып <select id="school-class">${pilot.classes.map((id) =>
            `<option value="${h(id)}"${id === selectedClass ? ' selected' : ''}>${h(classLabel(id))}</option>`).join('')}</select></label>
          <fieldset class="school-modes"><legend class="sr-only">Кесте нұсқасы</legend>${Object.entries(modes).map(([id, label]) =>
            `<label><input type="radio" name="school-mode" value="${id}"${id === mode ? ' checked' : ''}><span>${label}</span></label>`).join('')}</fieldset>
        </div>
      </div>
      <div data-school-grid>${schedule(pilot)}</div>
    </section>
    <section class="school-section" aria-labelledby="school-metrics-heading">
      <div class="school-section-heading"><div><h2 id="school-metrics-heading">Сыныптар бойынша көрсеткіштер</h2>
        <p>Бастапқы → оңтайландырылған. F әр сынып үшін жеке нормаланған.</p></div></div>
      ${classMetrics(pilot)}
    </section>
    <section class="school-section" aria-labelledby="school-conflicts-heading">
      <div class="school-section-heading"><div><h2 id="school-conflicts-heading">Тексеруді қажет ететін қабаттасулар</h2>
        <p>Мұғалімдер бойынша ${teacherConflicts.length} жағдай. Топтар мен нақты тағайындауларды растау қажет.</p></div></div>
      ${conflicts(teacherConflicts)}
      <details class="school-details"><summary>Кабинеттер мен топтар бойынша ${otherConflicts.length} жағдай</summary>
        <p>Қатар тұрған сұранысты бағалау үшін нақты кабинеттер, жабдық және сыйымдылық қажет.</p>${conflicts(otherConflicts)}
      </details>
      <details class="school-details"><summary>Тарификациямен салыстыру</summary>
        <ul>
          <li>11 «В» ағылшын тілі мен информатикасында екі мұғалімге екі сағаттан көрсетілген. Топтың құрамы мен тағайындау нақтыланады.</li>
          <li>10 «В» орыс тілі бойынша екі мұғалім көрсетілген. Қай сабаққа кім кіретіні нақтыланады.</li>
          <li>10 «Б» және 10 «В» кестесінде тарихтың үш сабағы мен бір құқық сабағы бар. Тарификацияда тарихқа төрт сағат көрсетілген.</li>
          <li>10 «В» және 11 «В» сыныптарында бес математика сабағы мен екі «матем(с)» сабағы бар. Қосымша сабақтардың тағайындаулары нақтыланады.</li>
        </ul>
      </details>
    </section>
    <section class="school-section school-verification" aria-labelledby="school-evidence-heading">
      <div><h2 id="school-evidence-heading">Пилотты тексеру</h2>
        <p>CP-SAT · <strong>${h(solver.status)}</strong> · Мақсат ${h(solver.objective)} · Төменгі шек ${h(solver.best_bound)}</p>
        <p class="mono">I = ${h(solver.objective_scale)} × F · F шегі ${h(solver.bound_on_F)}</p>
        <ul>
          <li>${pilot.fixedSlots} сабақтың пәні бекітілген. 11 «В» сыныбының ағылшын тілі мен информатика слоттары сақталды.</li>
          <li>Физика, химия және биология үшін пәнге бір шартты кабинет қолданылды. 7–9-сыныптардағы аттас сабақтар сол кабинеттің слотын жабады.</li>
          <li>Бір слоттағы сабақ сынып деңгейінде есептелді. Топтарға бөліну, нақты кабинеттер мен мұғалімдердің толық қолжетімділігі тексеруді қажет етеді.</li>
          <li>«ЗжТ/ЖК» сабағына 8 балл берілді.</li>
        </ul>
      </div>
      <div><h3>Файлдар</h3>
        <ul class="school-downloads">${Object.entries(downloads).map(([filename, label]) =>
          `<li><a href="/school-pilot/${filename}" download>${label}</a></li>`).join('')}</ul>
        <a class="button" href="#overview">Синтетикалық тәжірибелер ↗</a>
      </div>
    </section>
  </article>`;
  const selector = root.querySelector<HTMLSelectElement>('#school-class')!;
  const grid = root.querySelector<HTMLElement>('[data-school-grid]')!;
  selector.addEventListener('change', () => {
    selectedClass = selector.value;
    grid.innerHTML = schedule(pilot);
  });
  root.querySelector<HTMLElement>('.school-modes')!.addEventListener('change', (event) => {
    mode = (event.target as HTMLInputElement).value as Mode;
    grid.innerHTML = schedule(pilot);
  });
}

export function mountSchoolPilot(root: HTMLElement) {
  root.innerHTML = '<div class="loading-state" role="status">Мектеп кестесі жүктелуде…</div>';
  pending ??= fetch('/school-pilot/summary.json').then((response) => {
    if (!response.ok) throw new Error('School pilot unavailable');
    return response.json() as Promise<Pilot>;
  });
  void pending.then((pilot) => {
    if (root.dataset.view === 'school') page(root, pilot);
  }, () => {
    pending = undefined;
    if (root.dataset.view === 'school') {
      root.innerHTML = '<div role="alert" class="empty"><strong>Мектеп кестесі жүктелмеді.</strong> <a href="#overview">Синтетикалық тәжірибелер</a></div>';
    }
  });
}
