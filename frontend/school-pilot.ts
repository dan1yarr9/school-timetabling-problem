import { escapeHtml as h } from './view.js';
import { applyPaperLinks, paperLink } from './paper';
import type { Bundle } from './types';
import './school-pilot.css';

const metricNames = { F: 'Мақсаттық функция', D_K: 'Апталық үлестен ауытқу', B: 'Сабақ уақытының айыбы', Z: 'Қатар тұрған күрделі сабақтар' };
type Metric = keyof typeof metricNames;
type Component = Exclude<Metric, 'F'>;
type Metrics = Record<Metric, string | number> & { hours: string | number };
type Stage = 'before' | 'after';
type GridRow = { day: string; lesson: number; classes: Record<string, string> };
type Conflict = { status: string; classes: string[]; day: string; lesson: number; resource: string };
type Derived = {
  display: Record<Stage, Record<Metric, string>>;
  F_improvement_percent: string;
  change_percent: Record<Component, string>;
  F_delta: string;
  contribution_F: Record<Component, string>;
  contribution_share_percent: Record<Component, string | null>;
};
type ClassDerived = Derived & { W: number; J: number; changed_slots: string[] };
type Pilot = {
  date: string;
  classes: string[];
  defaultClass: string;
  bestClass: string;
  fixedSlots: number;
  featuredSlots: string[];
  changedSlots: number;
  metrics: Record<Stage, Metrics> & {
    F_improvement_percent_decimal: string;
    solver: { status: string; objective: string; best_bound: string; objective_scale: string; bound_on_F: string };
  };
  derived: Derived;
  scale: { W: number; J: number; Mmax: number; J_class: number };
  weights: { wD: string; wB: string; wZ: string };
  solverRun: { native_status: string; time_limit: number; workers: number; solve_time: number; solver_seed: number };
  perClass: Record<string, Record<Stage, Metrics>>;
  classDerived: Record<string, ClassDerived>;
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
const stageTitles: Record<Stage, string> = { before: 'Бастапқы кесте', after: 'Оңтайландырылған кесте' };
const downloads = {
  'original_grid.csv': 'Бастапқы кесте',
  'optimized_grid.csv': 'Оңтайландырылған кесте',
  'metrics_exact.json': 'Дәл көрсеткіштер',
  'metrics_by_class.csv': 'Сыныптар бойынша көрсеткіштер',
  'solver_excerpt.txt': 'Шешкіш журналы',
  'paper_paragraph_kk.txt': 'Мақалаға арналған мәтін',
};
const metricKeys = Object.keys(metricNames) as Metric[];
const componentKeys: Component[] = ['D_K', 'B', 'Z'];
const metricLabel = (key: Metric) => key === 'D_K' ? 'D<sub>K</sub>' : key;

// Kazakh notation: decimal comma, no grouping inside identifiers.
const comma = (value: string) => value.replace('.', ',');
const trimmed = (value: string) => value.includes('.') ? value.replace(/0+$/, '').replace(/\.$/, '') : value;
/** A fixed-point string produced by the build, shown with at most two decimals. */
const percent = (value: string) => comma(trimmed(Number(value).toFixed(2)));
const shown = (key: Metric, value: string) => comma(key === 'D_K' ? trimmed(value) : value);
const grouped = (value: string) => value.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
const classLabel = (value: string) => `${value.slice(0, -1)} «${value.slice(-1).toUpperCase()}»`;
const subject = (value: string) => subjectNames[value.toLocaleLowerCase('kk-KZ')] ?? value;
/** Signed relative change in the metric's own direction: − means it decreased. */
const signedChange = (reduction: string) => {
  const value = Number(reduction);
  if (value === 0) return '0%';
  return `${value > 0 ? '−' : '+'}${percent(String(Math.abs(value)))}%`;
};
const signedF = (reduction: string) => {
  const value = Number(reduction);
  return `${value > 0 ? '−' : value < 0 ? '+' : ''}${comma(Math.abs(value).toFixed(6))}`;
};

let pending: Promise<Pilot> | undefined;
let selectedClass: string | undefined;

/** The class shown on the school pilot page, for the assistant's context. */
export const schoolClass = () => selectedClass;

function headline(pilot: Pilot, best: ClassDerived) {
  const { solver } = pilot.metrics;
  const { before, after } = pilot.derived.display;
  return `<dl class="school-key-results" aria-label="Мектеп пилотының негізгі нәтижелері">
    <div><dt>Сақталған сабақ орны</dt><dd>${h(String(pilot.metrics.after.hours))}</dd>
      <p>${pilot.classes.length} сынып · әр пәннің апталық сағаты өзгерген жоқ</p></div>
    <div class="school-key-primary"><dt>F көрсеткішінің төмендеуі</dt><dd>${percent(pilot.derived.F_improvement_percent)}%</dd>
      <p>${comma(before.F)} → ${comma(after.F)}</p></div>
    <div><dt>Күрделі сабақтар жұбы</dt><dd>${h(before.Z)} → ${h(after.Z)}</dd>
      <p>Z · F төмендеуінің ${percent(pilot.derived.contribution_share_percent.Z ?? '0')}%-ы</p></div>
    <div><dt>CP-SAT мәртебесі</dt><dd class="school-status">${h(solver.status)}</dd>
      <p>Пилот моделінде дәл минимум</p></div>
  </dl>
  <p class="school-key-note">Ең үлкен салыстырмалы төмендеу — ${h(classLabel(pilot.bestClass))}:
    F ${signedChange(best.F_improvement_percent)}, Z ${h(best.display.before.Z)} → ${h(best.display.after.Z)}.
    <a href="#school-class-heading">Кестені қарау ↓</a></p>`;
}

function certificate(pilot: Pilot) {
  const { solver } = pilot.metrics;
  const run = pilot.solverRun;
  return `<section class="school-certificate" aria-labelledby="school-certificate-heading">
    <div>
      <p class="small-label">Математикалық сертификат</p>
      <h2 id="school-certificate-heading">Оңтайлылық дәлелі</h2>
      <p class="school-certificate-equation"><span>Objective</span> = <span>Best bound</span> = <strong>${grouped(h(solver.objective))}</strong></p>
      <p class="mono school-certificate-scale">I = U · F, U = ${grouped(h(solver.objective_scale))} · F<sub>min</sub> = ${h(solver.bound_on_F)} = ${comma(pilot.derived.display.after.F)}</p>
    </div>
    <div class="school-certificate-text">
      <p><strong>Objective</strong> — табылған кестенің бүтін санға келтірілген мақсат мәні.
        <strong>Best bound</strong> — CP-SAT кез келген жарамды кесте үшін дәлелдеген төменгі шек:
        модельдің шектеулерін сақтайтын бірде-бір кестенің мәні одан кіші бола алмайды.</p>
      <p>Екі сан тең болғандықтан, табылған кестеден жақсы кесте жоқ. F = ${comma(pilot.derived.display.after.F)} —
        осы модельдегі дәл минимум, жай ғана «жақсы шешім» емес.</p>
      <p class="school-caveat">Дәлел пилот моделіне қатысты: ${pilot.fixedSlots} сабақ бекітілген, жаратылыстану пәндеріне шартты кабинет алынды,
        сабақ сынып деңгейінде есептелді. Ол толық мектеп кестесінің оңтайлылығын және оқушылардың нақты шаршауының азаюын дәлелдемейді.</p>
      <p class="school-certificate-meta">CP-SAT · уақыт шегі ${run.time_limit} с · ${run.workers} ағын ·
        шешілу уақыты ${comma(run.solve_time.toFixed(2))} с · ${paperLink('optimality-certificate', '2.2-бөлім')}</p>
    </div>
  </section>`;
}

function components(pilot: Pilot) {
  const { before, after } = pilot.derived.display;
  return `<section class="school-section" aria-labelledby="school-components-heading">
    <div class="school-section-heading"><div><h2 id="school-components-heading">F құрамдас бөліктері</h2>
      <p>Алты сыныптың жиынтық көрсеткіштері (W = ${pilot.scale.W}, J = ${pilot.scale.J}). Барлық төрт көрсеткіш үшін кіші мән жақсы.</p></div>
      ${paperLink('table-3', '3-кесте')}</div>
    <dl class="school-metrics">${metricKeys.map((key) => `<div>
      <dt>${metricLabel(key)} <span>${metricNames[key]}</span></dt>
      <dd><span>${shown(key, before[key])}</span> <span aria-hidden="true">→</span>
        <strong>${shown(key, after[key])}</strong></dd>
      ${key === 'F' ? '' : `<p>ΔF үлесі: ${percent(pilot.derived.contribution_share_percent[key as Component] ?? '0')}%</p>`}
    </div>`).join('')}</dl>
    <p class="school-formula-note">F = w<sub>D</sub>·D<sub>K</sub>/(2W) + w<sub>B</sub>·B/(W·M<sub>max</sub>) + w<sub>Z</sub>·Z/J;
      w<sub>D</sub> = ${h(pilot.weights.wD)}, w<sub>B</sub> = w<sub>Z</sub> = ${h(pilot.weights.wB)} — 225 сауалнама жауабынан. ${paperLink('objective', '(11) формула')}</p>
  </section>`;
}

function grid(pilot: Pilot, stage: Stage, changed: Set<string>) {
  const pinned = new Set(selectedClass === '11в' ? pilot.featuredSlots : []);
  const periods = [...new Set(pilot.grids[stage].map((row) => row.lesson))];
  const cells = new Map(pilot.grids[stage].map((row) => [`${row.day}:${row.lesson}`, row.classes[selectedClass!]]));
  return `<figure class="school-grid" data-stage="${stage}">
    <figcaption><h3>${stageTitles[stage]}</h3></figcaption>
    <div class="school-table-scroll"><table class="school-table school-schedule-table">
      <caption class="sr-only">${h(classLabel(selectedClass!))} · ${stageTitles[stage]}</caption>
      <thead><tr><th scope="col"><abbr title="Сабақ">№</abbr></th>${Object.values(weekdays).map((day) => `<th scope="col">${day}</th>`).join('')}</tr></thead>
      <tbody>${periods.map((lesson) => `<tr><th scope="row">${lesson}</th>${Object.keys(weekdays).map((day) => {
        const key = `${day}:${lesson}`;
        const value = cells.get(key);
        const isChanged = changed.has(key);
        return `<td${isChanged ? ' class="school-changed" data-changed="true"' : ''}${value ? '' : ' data-empty="true"'}${pinned.has(key) ? ' data-pinned="true"' : ''}>
          ${value ? h(subject(value)) : '<span aria-label="Бос орын">—</span>'}${isChanged ? '<span class="sr-only"> (пәні өзгерген)</span>' : ''}
          ${pinned.has(key) ? '<small class="school-pinned">Бекітілген</small>' : ''}
        </td>`;
      }).join('')}</tr>`).join('')}</tbody>
    </table></div>
  </figure>`;
}

function tradeOff(item: ClassDerived) {
  const contribution = item.contribution_F;
  const increased = componentKeys.filter((key) => Number(contribution[key]) < 0);
  const decreased = componentKeys.filter((key) => Number(contribution[key]) > 0);
  const label = (key: Component) => key === 'D_K' ? 'D<sub>K</sub>' : key;
  const sum = (keys: Component[]) => keys.reduce((total, key) => total + Number(contribution[key]), 0);
  if (!increased.length) {
    return `<p>${decreased.map(label).join(', ')} азайды, қалған құрамдар өзгерген жоқ. Сондықтан F төмендеді: ΔF = ${signedF(item.F_delta)}.</p>`;
  }
  return `<p>${increased.map(label).join(', ')} өсті: бұл F-ке ${increased.map((key) => `${signedF(contribution[key])}`).join(', ')} қосты.
    Бірақ ${decreased.map(label).join(' және ')} азаюы F-ті ${comma(sum(decreased).toFixed(6))} төмендетті.
    Төмендеу өсуден көп, сондықтан таза өзгеріс ΔF = ${signedF(item.F_delta)}.
    Көп критерийлі оңтайландыруда бір құрамның аздап нашарлауы жалпы бағаны жақсартуы мүмкін.</p>`;
}

function classPanel(pilot: Pilot) {
  const item = pilot.classDerived[selectedClass!];
  const display = item.display;
  const rows: [Metric, string][] = [
    ['F', item.F_improvement_percent], ['Z', item.change_percent.Z], ['D_K', item.change_percent.D_K], ['B', item.change_percent.B],
  ];
  const maximum = Math.max(...componentKeys.map((key) => Math.abs(Number(item.contribution_F[key]))), 1e-9);
  return `<div class="school-class-summary">
    <dl class="school-class-values">${rows.map(([key, change]) => `<div data-metric="${key}">
      <dt>${metricLabel(key)}</dt>
      <dd><span>${shown(key, display.before[key])} → <strong>${shown(key, display.after[key])}</strong></span>
        <b class="${Number(change) < 0 ? 'school-worse' : 'school-better'}">${signedChange(change)}</b></dd>
    </div>`).join('')}</dl>
    <div class="school-tradeoff">
      <h3>Неге F төмендеді?</h3>
      <div class="school-contributions" role="img" aria-label="Әр құрамның F өзгерісіне үлесі">
        ${componentKeys.map((key) => {
          const value = Number(item.contribution_F[key]);
          return `<div><span>${metricLabel(key)}</span><span class="school-bar-track"><i class="${value < 0 ? 'school-worse' : 'school-better'}" style="width:${Math.abs(value) / maximum * 100}%"></i></span><span class="mono">${signedF(item.contribution_F[key])}</span></div>`;
        }).join('')}
      </div>
      ${tradeOff(item)}
    </div>
  </div>`;
}

function classSection(pilot: Pilot) {
  const item = pilot.classDerived[selectedClass!];
  const changed = new Set(item.changed_slots);
  const hours = pilot.perClass[selectedClass!].after.hours;
  const best = selectedClass === pilot.bestClass;
  return `<div class="school-class-heading">
      <div><h3>${h(classLabel(selectedClass!))}${best ? ' <span class="school-best">Ең үлкен салыстырмалы төмендеу</span>' : ''}</h3>
        <p>${h(String(hours))} сабақ · пәні өзгерген ${changed.size} орын · сабақ өтетін уақыт ұяшықтары сақталды</p></div>
      <ul class="school-legend" aria-label="Шартты белгілер">
        <li><i class="school-swatch-changed" aria-hidden="true"></i>Пәні өзгерген орын</li>
        <li><span aria-hidden="true">—</span> Бос орын (сабақ жоқ)</li>
        ${selectedClass === '11в' ? '<li><small class="school-pinned">Бекітілген</small> Орны өзгертілмейтін сабақ</li>' : ''}
      </ul>
    </div>
    <div class="school-grids">${grid(pilot, 'before', changed)}${grid(pilot, 'after', changed)}</div>
    ${classPanel(pilot)}`;
}

function classMetrics(pilot: Pilot) {
  return `<div class="school-table-scroll"><table class="school-table school-class-metrics">
    <thead><tr><th scope="col">Сынып</th><th scope="col">Сабақ</th><th scope="col">Өзгерген орын</th>
      ${metricKeys.map((key) => `<th scope="col">${metricLabel(key)}</th>`).join('')}<th scope="col">F өзгерісі</th></tr></thead>
    <tbody>${pilot.classes.map((classId) => {
      const item = pilot.classDerived[classId];
      return `<tr${classId === pilot.bestClass ? ' class="school-best-row"' : ''}${classId === selectedClass ? ' aria-current="true"' : ''}>
        <th scope="row"><button type="button" class="text-button" data-select-class="${h(classId)}">${h(classLabel(classId))}</button></th>
        <td>${h(String(pilot.perClass[classId].after.hours))}</td><td>${item.changed_slots.length}</td>
        ${metricKeys.map((key) => `<td>${shown(key, item.display.before[key])} → <strong>${shown(key, item.display.after[key])}</strong></td>`).join('')}
        <td><strong>${signedChange(item.F_improvement_percent)}</strong></td></tr>`;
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

function supplementary(pilot: Pilot, bundle?: Bundle) {
  if (!bundle) return '';
  const { stats, runs } = bundle;
  const valid = (backend: string) => runs.filter((run) => run.backend === backend && run.validation_status === 'VALID').length;
  const total = (backend: string) => runs.filter((run) => run.backend === backend).length;
  const mean = stats.pairs.reduce((sum, pair) => sum + pair.improvement_percent, 0) / stats.pairs.length;
  const instances = new Set(stats.pairs.map((pair) => pair.instance_id)).size;
  const best = stats.minimum_run.split('_').slice(0, 2).join('_');
  return `<section class="school-section school-supplementary" aria-labelledby="school-supplementary-heading">
    <div class="school-section-heading"><div><p class="small-label">Қосымша тәжірибелер</p>
      <h2 id="school-supplementary-heading">Модельдік мектептер: S6, S12, S24</h2>
      <p>Синтетикалық даналар масштабталуды және CP-SAT пен SCIP шешкіштерін салыстыруға арналған. Олар мектеп пилотының нәтижесін алмастырмайды.</p></div>
      ${paperLink('2.4', '2.4-бөлім')}</div>
    <dl class="school-supplementary-metrics">
      <div><dt>Есептеу</dt><dd>${stats.total_runs}</dd><p>${stats.valid_runs} VALID</p></div>
      <div><dt>CP-SAT VALID</dt><dd>${valid('CP-SAT')}/${total('CP-SAT')}</dd><p>SCIP VALID: ${valid('SCIP')}/${total('SCIP')}</p></div>
      <div><dt>F төмендеуінің медианасы</dt><dd>${comma(stats.median_improvement_percent.toFixed(2))}%</dd>
        <p>${stats.improving_pairs}/${stats.comparable_pairs} жұпта төмендеді · ${instances} дана · орташа ${comma(mean.toFixed(2))}%</p></div>
      <div><dt>Ең төмен F</dt><dd>${comma(stats.minimum_F_float.toFixed(6))}</dd><p>${h(best)} · CP-SAT optimization</p></div>
    </dl>
    <p class="school-caveat">Мұнда салыстыру baseline (алғашқы жарамды кесте) мен 600 секундтық optimization арасында жүргізілді,
      сондықтан медиана (${comma(stats.median_improvement_percent.toFixed(2))}%) пилоттың ${percent(pilot.derived.F_improvement_percent)}%-ымен тікелей салыстырылмайды: пилотта бастапқы нүкте — мектептің нақты кестесі. Optimization нәтижелері FEASIBLE: глобалдық минимум дәлелденген жоқ.</p>
    <a class="button" href="#overview">Қосымша тәжірибелерді ашу →</a>
  </section>`;
}

function page(root: HTMLElement, pilot: Pilot, bundle?: Bundle) {
  selectedClass ??= pilot.defaultClass;
  const teacherConflicts = pilot.conflicts.filter((row) => row.status.startsWith('teacher_overlap'));
  const otherConflicts = pilot.conflicts.filter((row) => !row.status.startsWith('teacher_overlap'));
  const date = pilot.date.split('-').reverse().join('.');
  const best = pilot.classDerived[pilot.bestClass];
  root.innerHTML = `<article class="school-page">
    <header class="school-hero">
      <p class="small-label">Негізгі тәжірибе · <time datetime="${h(pilot.date)}">${h(date)}</time> күнгі мектеп кестесі · 10–11-сыныптар</p>
      <h1>Мектеп кестесін оңтайландыру</h1>
      <p>Мектептің алты сыныбының нақты апталық кестесі CP-SAT арқылы қайта бөлінді. Сабақ өтетін уақыт ұяшықтары мен әр пәннің апталық сағаты сақталды,
        ал пән қиындығы мен сабақ орнына негізделген F бағасы төмендеді.</p>
    </header>
    ${headline(pilot, best)}
    ${certificate(pilot)}
    ${components(pilot)}
    <section class="school-section" aria-labelledby="school-class-heading">
      <div class="school-section-heading"><div><h2 id="school-class-heading">Сынып кестесі: дейін және кейін</h2>
        <p>${pilot.classes.length} сынып · ${pilot.metrics.after.hours} сабақ орны сақталды · барлығы ${pilot.changedSlots} орында пән ауысты</p></div>
        <div class="school-controls">
          <label for="school-class">Сынып <select id="school-class">${pilot.classes.map((id) =>
            `<option value="${h(id)}"${id === selectedClass ? ' selected' : ''}>${h(classLabel(id))}</option>`).join('')}</select></label>
          ${paperLink('2.3', '4–5-кестелер')}
        </div>
      </div>
      <div data-school-class aria-live="polite">${classSection(pilot)}</div>
    </section>
    <section class="school-section" aria-labelledby="school-metrics-heading">
      <div class="school-section-heading"><div><h2 id="school-metrics-heading">Алты сыныптың көрсеткіштері</h2>
        <p>Бастапқы → оңтайландырылған. Әр сыныптың F мәні өз жүктемесі бойынша нормаланған (J = ${pilot.scale.J_class}).</p></div>
        ${paperLink('table-3', '3-кесте')}</div>
      <div data-school-metrics>${classMetrics(pilot)}</div>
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
        <p>Тәуелсіз скрипт екі кестені CSV-ден қайта оқып, F, D<sub>K</sub>, B, Z мәндерін рационал арифметикамен есептейді.</p>
        <ul>
          <li>${pilot.fixedSlots} сабақтың пәні бекітілген. 11 «В» сыныбының ағылшын тілі мен информатика слоттары сақталды.</li>
          <li>Физика, химия және биология үшін пәнге бір шартты кабинет қолданылды. 7–9-сыныптардағы аттас сабақтар сол кабинеттің слотын жабады.</li>
          <li>Бір слоттағы сабақ сынып деңгейінде есептелді. Топтарға бөліну, нақты кабинеттер мен мұғалімдердің толық қолжетімділігі тексеруді қажет етеді.</li>
          <li>«ЗжТ/ЖК» сабағына 8 балл берілді.</li>
        </ul>
        <p class="mono">python3 scripts/verify_research_claims.py</p>
      </div>
      <div><h3>Файлдар</h3>
        <ul class="school-downloads">${Object.entries(downloads).map(([filename, label]) =>
          `<li><a href="/school-pilot/${filename}" download>${label}</a></li>`).join('')}
          <li>${paperLink('annotation', 'Зерттеу жұмысы (PDF)')}</li></ul>
      </div>
    </section>
    ${supplementary(pilot, bundle)}
  </article>`;
  const selector = root.querySelector<HTMLSelectElement>('#school-class')!;
  const section = root.querySelector<HTMLElement>('[data-school-class]')!;
  const table = root.querySelector<HTMLElement>('[data-school-metrics]')!;
  const choose = (classId: string) => {
    selectedClass = classId;
    selector.value = classId;
    section.innerHTML = classSection(pilot);
    table.innerHTML = classMetrics(pilot);
  };
  selector.addEventListener('change', () => choose(selector.value));
  table.addEventListener('click', (event) => {
    const button = (event.target as HTMLElement).closest<HTMLButtonElement>('[data-select-class]');
    if (!button) return;
    choose(button.dataset.selectClass!);
    root.querySelector('#school-class-heading')!.scrollIntoView({ block: 'start' });
    selector.focus({ preventScroll: true });
  });
  void applyPaperLinks(root);
}

export function mountSchoolPilot(root: HTMLElement, bundle?: Bundle) {
  root.innerHTML = '<div class="loading-state" role="status">Мектеп кестесі жүктелуде…</div>';
  pending ??= fetch('/school-pilot/summary.json').then((response) => {
    if (!response.ok) throw new Error('School pilot unavailable');
    return response.json() as Promise<Pilot>;
  });
  void pending.then((pilot) => {
    if (root.dataset.view === 'school') page(root, pilot, bundle);
  }, () => {
    pending = undefined;
    if (root.dataset.view === 'school') {
      root.innerHTML = '<div role="alert" class="empty"><strong>Мектеп кестесі жүктелмеді.</strong> <a href="#overview">Қосымша тәжірибелер</a></div>';
    }
  });
}
