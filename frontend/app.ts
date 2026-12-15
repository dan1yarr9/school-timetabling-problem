import { renderToString } from 'katex';
import 'katex/dist/katex.min.css';
import {
  labels,
  days,
  subjects,
  escapeHtml as h,
  format as f,
  filterRuns,
  lessonCells,
  comparePair,
} from './view.js';
import { mountAssistant } from './assistant';
import { mountSchoolPilot, schoolClass } from './school-pilot';
import { applyPaperLinks, paperLink } from './paper';
import type {
  Bundle,
  Context,
  EventRecord,
  Instance,
  Lesson,
  LiveResult,
  LiveRun,
  Run,
  Timetable,
} from './types';
const $ = <T extends HTMLElement = HTMLElement>(selector: string) =>
  document.querySelector<T>(selector)!;
const main = $('#content');
const dayLabels: Record<string, string> = days;
const weekdayNames: Record<string, string> = {
  D1: 'Дүйсенбі', D2: 'Сейсенбі', D3: 'Сәрсенбі', D4: 'Бейсенбі', D5: 'Жұма',
};
const subjectLabels: Record<string, string> = subjects;
const routeLabels: Record<string, string> = { school: 'Мектеп пилоты', ...labels, overview: 'Қосымша тәжірибелер', timetable: 'Барлық кестелер', live: 'Есептеу', model: 'Модель', assistant: 'AI көмекші' };
const terminal = new Set([
  'COMPLETED',
  'FAILED',
  'CANCELLED',
  'NO_SOLUTION',
  'INVALID',
]);
const stateLabels: Record<string, string> = {
  RUNNING: 'Орындалуда',
  COMPLETED: 'Аяқталды',
  FAILED: 'Қате',
  CANCELLED: 'Тоқтатылды',
  NO_SOLUTION: 'NO_SOLUTION',
  INVALID: 'INVALID',
};
const stageLabels: Record<string, string> = {
  data: 'Деректер',
  model: 'Үлгі',
  solver: 'solver',
  validation: 'Тексеру',
  result: 'Нәтиже',
  timetable: 'Кесте',
  error: 'Қате',
  cancelled: 'Тоқтатылды',
  cancelling: 'Тоқтатылуда',
};
const stages = ['data', 'model', 'solver', 'validation', 'result', 'timetable'];
let data: Bundle;
let publishedData: Bundle;
let revisedData: Bundle | null = null;
let dataset = 'published';
const datasetLabel = () =>
  dataset === 'revised'
    ? 'P1 жаңа саясаты · Revised P1'
    : 'Жарияланған benchmark · тарихи';
const policyBadge = () =>
  dataset === 'revised'
    ? badge('P1 policy · VALID')
    : '<span class="source-label">contiguous only · P1 бос болуы мүмкін</span>';
const pairChoices = () =>
  data.runs.filter(
    (r) =>
      r.mode === 'baseline' &&
      data.runs.some(
        (o) =>
          o.instance_id === r.instance_id &&
          o.backend === r.backend &&
          o.mode === 'optimization',
      ),
  );
function chooseDataset(value: string) {
  dataset = value;
  data = dataset === 'revised' ? revisedData! : publishedData;
  state.run = data.stats.minimum_run;
  state.source = 'published';
  state.lesson = null;
  state.filters = {};
  state.inspectedRun = null;
  state.input = Object.keys(data.instances)[0];
  const pair =
    pairChoices().find(
      (r) => r.instance_id === 'S6_202' && r.backend === 'CP-SAT',
    ) || pairChoices()[0];
  state.pairInstance = pair.instance_id;
  state.pairBackend = pair.backend;
  render();
}
function datasetControl() {
  $('#dataset-control').innerHTML = `<label for="dataset-select" class="control-caption">Деректер көзі</label><select
    id="dataset-select"
    aria-label="Деректер көзі"
  >
    <option value="published" ${dataset === 'published' ? 'selected' : ''}>
      Жарияланған benchmark
    </option>
    <option
      value="revised"
      ${dataset === 'revised' ? 'selected' : ''}
      ${revisedData ? '' : 'disabled'}
    >
      P1 жаңа саясаты
    </option>
  </select>`;
  const select = $<HTMLSelectElement>('#dataset-select');
  select.onchange = () => {
    const focused = document.activeElement === select;
    chooseDataset(select.value);
    if (focused) $('#dataset-select').focus({ preventScroll: true });
  };
  $('#dataset-provenance').textContent = `${datasetLabel()} · ${
    dataset === 'revised' ? 'results/start_p1_study' : 'results/benchmark_600s'
  }`;
}
const state = {
  run: 'S6_202_CP-SAT_optimization',
  classId: 'C05',
  source: 'published',
  lesson: null as {
    day: string;
    period: string;
    runId: string;
  } | null,
  filters: {} as Record<string, string>,
  sort: 'run_id',
  ascending: true,
  inspectedRun: null as string | null,
  pairInstance: 'S6_202',
  pairBackend: 'CP-SAT',
  compareGrids: false,
  input: 'S6_202',
  preset: 'A',
  limit: 60,
  dossierTab: 'schedule',
};
let live: LiveRun | null = null;
let liveResult: LiveResult | null = null;
let history: LiveRun[] = [];
let events: EventRecord[] = [];
let eventSource: EventSource | null = null;
let pauseScroll = false;
let showRaw = false;
let eventFilter = '';
let runStarting = false;
let lastClock = performance.now();
let route = 'school';
let assistantSourceRoute = 'school';
let renderQueued = false;
let assistant: ReturnType<typeof mountAssistant> | null = null;
const badge = (value: string) =>
  `<span
    class="status ${
      ['VALID', 'P1 policy · VALID', 'Аяқталды'].includes(value)
        ? 'valid'
        : ['INVALID', 'FAILED', 'ERROR', 'Қате'].includes(value)
          ? 'error'
          : [
                'FEASIBLE',
                'NO_SOLUTION',
                'UNKNOWN',
                'NOT_SOLVED',
                'CANCELLED',
                'Тоқтатылды',
              ].includes(value)
            ? 'feasible'
            : ''
    }"
    >${h(value)}</span
  >`;
const field = (
  id: string,
  label: string,
  values: (string | number)[],
  selected: string | number,
  all = false,
) =>
  `<label class="field"
    ><span>${h(label)}</span
    ><select id="${id}">
      ${all ? '<option value="">Барлығы</option>' : ''}${values
        .map(
          (v) =>
            `<option value="${h(v)}" ${String(v) === String(selected) ? 'selected' : ''}>${h(v)}</option>`,
        )
        .join('')}
    </select></label
  >`;
const title = (eyebrow: string, name: string, tools = '') =>
  `<header class="view-title page-heading">
    <div class="page-heading-copy">
      <span class="small-label">${eyebrow}</span>
      <h1>${name}</h1>
      <p class="view-description">${h(({
        comparison: 'Бір деректер нұсқасындағы алғашқы жарамды және оңтайландырылған кестелер.',
        experiments: 'Сүзгілеңіз, салыстырыңыз және әр нәтиженің бастапқы деректерін тексеріңіз.',
        live: 'Параметрлерді таңдаңыз. Оқиғалар мен тәуелсіз тексеру нақты уақытта көрсетіледі.',
        model: 'Кестенің математикалық негізі: мақсат, шектеулер және дәл көрсеткіштер.',
        inputs: 'Модельге берілген нақты деректер, ресурстар және оқу жоспары.',
      } as Record<string, string>)[route] || '')}</p>
    </div>
    <div class="title-tools page-actions">${tools}${assistantEntry()}</div>
  </header>`;
const equipmentLabels: Record<string, string> = {
  lab: 'Зертхана',
  computers: 'Компьютер',
  gym: 'Спорт залы',
};
const equipmentName = (values: string[]) =>
  values.map((v) => equipmentLabels[v] || v).join(' / ') || '—';
const subjectName = (instance: Instance, id: string) =>
  subjectLabels[instance.subjects[id]?.category] || id;
const metricLine = (values: Record<string, unknown>) =>
  `<dl class="facts">
    ${Object.entries(values)
      .map(
        ([key, v]) =>
          `<div>
            <dt>${h(key)}</dt>
            <dd>${v}</dd>
          </div>`,
      )
      .join('')}
  </dl>`;
const metricRow = (values: Run['values']) =>
  ['F', 'D', 'B', 'Z']
    .map(
      (k) =>
        `<span
          ><small>${k}</small
          ><b>${f(values[k], k === 'F' ? 6 : k === 'D' ? 2 : 0)}</b></span
        >`,
    )
    .join('');
const announce = (message: string) => {
  $('#announcement').textContent = message;
};
const savedRun = () => data.runs.find((r) => r.run_id === state.run)!;
function selected(): {
  run: Run;
  instance: Instance;
  timetable: Timetable | undefined;
  published: boolean;
} {
  if (state.source === 'live' && live && liveResult?.timetable) {
    const r = {
      ...liveResult.result,
      run_id: live.id,
      instance_id: live.instance,
      seed: Number(live.instance.split('_')[1]),
      template: 'S6',
    };
    return {
      run: r,
      instance: (live.start_at_first_period ? revisedData : publishedData)!
        .instances[live.instance],
      timetable: liveResult.timetable,
      published: false,
    };
  }
  const run = savedRun();
  return {
    run,
    instance: data.instances[run.instance_id],
    timetable: data.timetables[run.run_id],
    published: true,
  };
}
function researchMetrics() {
  const stats = data.stats;
  return [
    [stats.total_runs, 'Benchmark іске қосу'],
    [`${stats.cp_sat_valid} / ${stats.cp_sat_total}`, 'CP-SAT VALID'],
    [stats.comparable_pairs, 'Салыстырмалы жұп'],
    [f(stats.minimum_F_float, 6), 'Ең төмен F'],
  ]
    .map(
      ([value, label]) =>
        `<div class="measurement">
          <strong>${value}</strong><span>${label}</span>
        </div>`,
    )
    .join('');
}
function runInspector(run: Run, published = true) {
  return `<div class="inspector-head">
      <span class="small-label"
        >${published ? datasetLabel() + ' · 600 s' : 'Live run'}</span
      >
      <h2>${h(run.instance_id)}</h2>
      <span>${h(run.backend)} · ${h(run.mode)}</span>
    </div>
    <div class="objective">
      <span>F · мақсат мәні</span
      ><strong>${f(run.values.F, 6)}</strong>${badge(run.validation_status)}
    </div>
    ${metricLine({
      'solver күйі': badge(run.native_status),
      Уақыт: `${f(run.solve_time, 2)} s`,
    })}
    <details>
      <summary>Техникалық деректер</summary>
      ${metricLine({
        D: f(run.values.D, 2),
        B: f(run.values.B, 0),
        Z: f(run.values.Z, 0),
        'Алғашқы шешім':
          run.first_solution_time == null
            ? '—'
            : `${f(run.first_solution_time, 2)} s`,
        'best bound · I': f(run.beta, 0),
        gap: run.gap == null ? '—' : `${f(run.gap * 100, 3)}%`,
        'Кіріс seed': h(run.seed),
        'solver seed': h(run.solver_seed),
        worker: h(run.configured_workers ?? run.workers),
        Айнымалылар: f(run.variables, 0),
        Шектеулер: f(run.constraints, 0),
      })}
      <p class="note">Алғашқы шешім уақыты Python сағатымен, жалпы уақыт шешкіштің wall_time мәнімен өлшенді, сондықтан baseline-да олар секундтың бөлігіне ажырауы мүмкін. gap — табылған F пен дәлелденген төменгі шектің салыстырмалы айырмасы; gap &gt; 0 болса, оптимум дәлелденбеген.</p>
    </details>
    <details>
      <summary>Дәл көрсеткіштер</summary>
      ${metricLine({
        F: h(run.F ?? '—'),
        D: h(run.D ?? '—'),
        B: h(run.B ?? '—'),
        Z: h(run.Z ?? '—'),
      })}
    </details>
    <details>
      <summary>Толық solver JSON</summary>
      <pre>${h(JSON.stringify(run, null, 2))}</pre>
    </details>
    ${
      run.mode === 'baseline'
        ? '<p class="note">baseline: алғашқы жарамды шешім. OPTIMAL — F минимумы дәлелденді деген сөз емес.</p>'
        : ''
    }`;
}
function emptyInspector() {
  return `<div class="inspector-head"><h2>Сабақ деректері</h2></div>
    <p class="inspector-hint">
      Сабақты таңдаңыз — мұғалім, кабинет және топ деректері осында ашылады.
    </p>
    <details>
      <summary>Іске қосу деректері</summary>
      ${runInspector(selected().run, selected().published)}
    </details>`;
}
function lessonInspector(
  run: Run,
  instance: Instance,
  timetable: Timetable,
  day: string,
  period: string,
) {
  const rows: Lesson[] = lessonCells(
    timetable.lessons,
    state.classId,
    day,
    period,
  );
  if (!rows.length) return runInspector(run, state.source === 'published');
  const lesson = rows[0];
  const cur = instance.curriculum[state.classId][lesson.subject];
  const [start, end] = instance.bells[`${day}:${period}`];
  return `<div class="inspector-head">
      <span class="small-label">ТАҢДАЛҒАН САБАҚ</span>
      <h2>${h(subjectName(instance, lesson.subject))}</h2>
      <span>${h(state.classId)} · ${dayLabels[day]} · ${period}</span>
    </div>
    ${metricLine({
      Қиындық: `L = ${cur.L}`,
      Уақыт: `${bellTime(start)}–${bellTime(end)}`,
      'Апталық сабақ': h(cur.h),
      Тексеру: badge(run.validation_status),
    })}${rows
      .map(
        (row) =>
          `<section class="group-detail">
            <h3>
              ${row.group ? h(row.group) : 'Толық сынып'}
              <small>${row.group ? 'Оқу тобы' : ''}</small>
            </h3>
            ${metricLine({
              Мұғалім: h(row.teacher),
              Кабинет: h(row.room),
              Оқушы: h(
                row.group
                  ? cur.groups?.[row.group]
                  : instance.classes[state.classId].size,
              ),
              Сыйымдылық: h(instance.rooms[row.room].capacity),
              Жабдық: h(equipmentName(instance.rooms[row.room].equipment)),
              'Мұғалім лимиті': `${instance.teachers[row.teacher].daily_cap[day]} / күн · ${instance.teachers[row.teacher].weekly_cap} / апта`,
            })}
          </section>`,
      )
      .join('')}<button id="inspect-run" class="text-button">
      Іске қосу деректері ↗
    </button>`;
}
function inspector() {
  const selection = selected();
  if (
    state.lesson &&
    selection.timetable &&
    state.lesson.runId === selection.run.run_id
  )
    return lessonInspector(
      selection.run,
      selection.instance,
      selection.timetable,
      state.lesson.day,
      state.lesson.period,
    );
  return emptyInspector();
}
function heatLevel(value: number, min: number, max: number) {
  if (max === min) return 2;
  return Math.round(4 * Math.min(1, Math.max(0, (value - min) / (max - min))));
}
function bellTime(minutes: number) {
  const hours = String(Math.floor(minutes / 60)).padStart(2, '0');
  return `${hours}:${String(minutes % 60).padStart(2, '0')}`;
}
function heatLegend(comparison = false) {
  return `<div class="heat-legend">
    <div class="heat-key"><span>Жеңіл</span><span class="heat-swatches" aria-hidden="true">${[0, 1, 2, 3, 4].map((level) => `<i class="heat-${level}"></i>`).join('')}</span><span>Ауыр</span></div>
    <p>Пән · қиындық L, 5–11 <span aria-hidden="true">/</span> Күн · жүктеме баллы, ${comparison ? 'екі кестеге ортақ шкала' : 'апта ішіндегі шкала'}</p>
  </div>`;
}
function grid(
  run: Run,
  timetable: Timetable | undefined,
  instance: Instance,
  classId: string,
  compact = false,
  counterpart?: Timetable,
) {
  if (!timetable)
    return `<div class="empty">
      <strong>Кесте алынбады</strong>${badge(run.validation_status)}<span
        >${h(run.native_status)} · ${h(run.instance_id)}</span
      >
    </div>`;
  const context = timetable.classes[classId];
  const week = Object.keys(instance.days);
  const periods = [...new Set(Object.values(instance.days).flat())];
  const loads = Object.values(context.daily_load).concat(
    Object.values(counterpart?.classes[classId]?.daily_load ?? {}),
  );
  const minimumLoad = Math.min(...loads);
  const maximumLoad = Math.max(...loads);
  return `<div class="table-scroll grid-scroll">
      <table class="timetable ${compact ? 'compact-grid' : ''}">
        <caption class="sr-only">
          ${h(classId)} · ${h(run.instance_id)} · ${h(run.mode)}
        </caption>
        <thead>
          <tr>
            <th scope="col">Сабақ</th>
            ${week
              .map((day) => {
                const load = context.daily_load[day];
                return `<th scope="col" class="day-load heat-${heatLevel(load, minimumLoad, maximumLoad)}" data-day="${day}">
                  <strong>${compact ? dayLabels[day] : weekdayNames[day] || dayLabels[day]}</strong>
                  <small>${f(load, 0)} балл</small>
                </th>`;
              })
              .join('')}
          </tr>
        </thead>
        <tbody>
          ${periods
            .map(
              (period) => {
                const starts = new Set(week.flatMap((day) => {
                  const bell = instance.bells[`${day}:${period}`];
                  return bell ? [bell[0]] : [];
                }));
                const start = starts.size === 1 ? [...starts][0] : undefined;
                return `<tr>
                  <th scope="row"><strong>${period}</strong>${compact || start === undefined ? '' : `<small>${bellTime(start)}</small>`}</th>
                  ${week
                    .map((day) => {
                      const rows: Lesson[] = lessonCells(
                        timetable.lessons,
                        classId,
                        day,
                        period,
                      );
                      if (!rows.length)
                        return '<td class="free"><span aria-label="Бос орын">—</span></td>';
                      const row = rows[0];
                      const difficulty =
                        instance.curriculum[classId][row.subject].L;
                      const peer = counterpart
                        ? lessonCells(counterpart.lessons, classId, day, period)
                        : [];
                      const changed =
                        counterpart && peer[0]?.subject !== row.subject;
                      const active =
                        state.lesson?.day === day &&
                        state.lesson?.period === period &&
                        state.lesson?.runId === run.run_id;
                      return `<td class="${changed ? 'changed' : ''}">
                        <button
                          class="lesson heat-${heatLevel(difficulty, 5, 11)} ${active ? 'selected' : ''} ${rows.length > 1 ? 'split' : ''}"
                          data-day="${day}"
                          data-period="${period}"
                          data-run="${h(run.run_id)}"
                          aria-pressed="${!!active}"
                          aria-label="${dayLabels[day]}, ${period}, ${h(subjectName(instance, row.subject))}, L ${difficulty}${rows.length > 1 ? ', split group' : ''}"
                        >
                          <span>${h(subjectName(instance, row.subject))}</span
                          ><small><b>L ${difficulty}</b>${rows.length > 1 ? '<span>G1 / G2</span>' : ''}</small>
                        </button>
                      </td>`;
                    })
                    .join('')}
                </tr>`;
              },
            )
            .join('')}
        </tbody>
      </table>
    </div>${compact ? '' : heatLegend()}
    <details class="grid-details">
      <summary>Жүктеме және сынып көрсеткіштері</summary>
      <div class="table-scroll">
        <table class="load-table">
          <tfoot>
            <tr>
              <th scope="row">Жүктеме<small>Нақты / мақсат</small></th>
              ${week
                .map(
                  (day) =>
                    `<td>
                      <strong>${context.daily_load[day]}</strong
                      ><small>/ ${f(context.daily_target[day], 2)}</small>
                    </td>`,
                )
                .join('')}
            </tr>
          </tfoot>
        </table>
      </div>
      <div class="grid-footer">
        <span
          >${badge(run.validation_status)}
          <span class="no-gap"
            >${context.no_gaps ? '✓ no-gap' : 'no-gap ✕'}</span
          ></span
        >
        <div class="inline-metrics">${metricRow(context.values)}</div>
        <span class="muted">Сынып көрсеткіштері</span>
      </div>
    </details>`;
}
function pairedSummary(instance: string, backend: string) {
  const [base, opt]: Run[] = comparePair(data.runs, instance, backend);
  if (!base || !opt)
    return `<p class="note">
      ${h(instance)} · ${h(backend)}: осы саясатта baseline / optimization жұбы
      жоқ.
    </p>`;
  const pair = data.stats.pairs.find(
    (p) => p.instance_id === instance && p.backend === backend,
  );
  const bar = (run: Run) =>
    run.values.F == null
      ? ''
      : `<div
          class="objective-bar"
          style="width:${Math.max(
            1,
            Math.min(
              100,
              (run.values.F / (base.values.F || run.values.F)) * 100,
            ),
          )}%"
        ></div>`;
  return `<div class="pair-summary">
    <div class="pair-heading">
      <div><span class="small-label">${h(instance)} · ${h(backend)}</span><p>Төмен F — тиімдірек кесте</p></div>
      <strong>${pair ? `↓ ${f(pair.improvement_percent, 2)}%` : '—'}</strong>
    </div>
    <div class="objective-comparison">
      <div>
        <span>baseline · алғашқы шешім</span>
        <strong>${f(base.values.F, 6)}</strong>
        <div class="bar-track" aria-hidden="true">${bar(base)}</div>
      </div>
      <div>
        <span>optimization · оңтайландыру</span>
        <strong>${f(opt.values.F, 6)}</strong>
        <div class="bar-track" aria-hidden="true">${bar(opt)}</div>
      </div>
    </div>
    <p class="note">F — оңтайландыру мақсаты. Мәні төмен болған сайын кесте жақсырақ.</p>
    <details>
      <summary>D, B, Z салыстыруы</summary>
      <table class="pair-values">${`<thead><tr><th></th><th>baseline</th><th></th><th>optimization</th></tr></thead>`}
        <tbody>
          ${['D', 'B', 'Z'].map((k) => `<tr><th scope="row">${k}</th><td>${f(base.values[k], k === 'D' ? 2 : 0)}</td><td class="arrow">→</td><td>${f(opt.values[k], k === 'D' ? 2 : 0)}</td></tr>`).join('')}
        </tbody>
      </table>
    </details>
    ${pair ? '' : `<p class="note">Салыстыру үшін екі VALID нәтиже қажет.</p>`}
  </div>`;
}
function calendarHeading(heading: string, run: Run, tools = '', showSolverStatus = false) {
  return `<header class="view-title calendar-heading">
    <div class="page-heading-copy">
      <h1>${h(heading)}</h1>
      <p class="calendar-source">${h(run.instance_id)} <span aria-hidden="true">·</span> ${h(run.backend)} ${badge(run.validation_status)}${showSolverStatus ? badge(run.native_status) : ''}</p>
    </div>
    <div id="calendar-title-tools" class="title-tools">${tools}</div>
  </header>`;
}
function calendarView(run: Run, timetable: Timetable | undefined, instance: Instance, classId: string, toolbar: string) {
  return `<section class="calendar-frame" aria-label="Апта кестесі">
    <div class="calendar-toolbar">${toolbar}</div>
    <div class="calendar-content">
      <div class="calendar-grid">${grid(run, timetable, instance, classId)}</div>
      <aside id="inspector" class="calendar-inspector" aria-label="Сабақ деректері" ${state.lesson ? '' : 'hidden'}>
        <button id="close-lesson" class="text-button" type="button" aria-label="Сабақ деректерін жабу">×</button>
        <div id="lesson-details">${state.lesson ? inspector() : ''}</div>
      </aside>
    </div>
  </section>`;
}
function overviewPage() {
  const run = data.runs.find((r) => r.run_id === data.stats.minimum_run)!;
  const timetable = data.timetables[run.run_id];
  const instance = data.instances[run.instance_id];
  if (!instance.classes[state.classId]) state.classId = Object.keys(instance.classes)[0];
  const classId = state.classId;
  const context = timetable.classes[classId];
  const maximum = Math.max(...Object.values(context.daily_load), ...Object.values(context.daily_target), 1);
  if (state.run !== run.run_id || state.source !== 'published') state.lesson = null;
  state.run = run.run_id;
  state.source = 'published';
  main.innerHTML = `
    ${calendarHeading('Апталық сабақ кестесі', run)}
    <div class="dossier-navigation">
      <div class="dossier-tabs" role="tablist" aria-label="Досье көрінісі">
        ${[['schedule', 'Апта кестесі'], ['evidence', 'Нәтиже мен дәлел'], ['method', 'Модель логикасы']].map(([id, label]) => `<button role="tab" id="dossier-tab-${id}" aria-controls="dossier-panel-${id}" aria-selected="${state.dossierTab === id}" tabindex="${state.dossierTab === id ? 0 : -1}" data-dossier-tab="${id}">${label}</button>`).join('')}
      </div>
      ${assistantEntry()}
    </div>
    <section id="dossier-panel-schedule" role="tabpanel" aria-labelledby="dossier-tab-schedule" ${state.dossierTab === 'schedule' ? '' : 'hidden'}>
      ${calendarView(run, timetable, instance, classId, `
        <div class="calendar-controls">${field('overview-class', 'Сынып', Object.keys(instance.classes), classId)}</div>
        <button type="button" id="download-overview" class="export-button"><span class="download-icon" aria-hidden="true"></span>Жүктеу</button>`)}
    </section>
    <section id="dossier-panel-evidence" role="tabpanel" aria-labelledby="dossier-tab-evidence" ${state.dossierTab === 'evidence' ? '' : 'hidden'}>
      <div class="evidence-summary">
        <p class="research-finding"><strong>−${f(data.stats.median_improvement_percent, 2)}%</strong> <span>Алғашқы жарамды кестеге қатысты F төмендеуінің медианасы</span></p>
        <a class="button" href="#experiments">${data.stats.total_runs} нәтижені қарау →</a>
      </div>
      <section class="overview-evidence" aria-label="Зерттеу дәлелдері">${researchMetrics()}</section>
      <div class="evidence-workspace">
      <article class="overview-comparison evidence-panel">
        <div class="section-head"><div><span class="small-label">Салыстырмалы жұп</span><h2>Оңтайландыруға дейін және кейін</h2></div><a class="quiet-link" href="#comparison">Талдау ↗</a></div>
        ${pairedSummary(state.pairInstance, state.pairBackend)}
      </article>
      <article class="representative load-exhibit evidence-panel">
        <div class="section-head"><div><span class="small-label">Ең төмен F</span><h2>${h(run.instance_id)} / ${h(classId)}</h2></div>${badge(run.validation_status)}</div>
        <div class="load-legend"><span><i class="load-key actual"></i>Күндік жүктеме</span><span><i class="load-key target"></i>Мақсатты жүктеме</span><span>балл</span></div>
        <div class="daily-load-chart" role="img" aria-label="${h(run.instance_id)} ${h(classId)}: күндік жүктеме және мақсат, балл">
          ${Object.keys(instance.days).map((day) => `<div class="daily-load-row"><span>${dayLabels[day]}</span><div class="daily-load-track"><span class="daily-load-bar" style="width:${context.daily_load[day] / maximum * 100}%"></span><span class="daily-load-target" style="left:${context.daily_target[day] / maximum * 100}%" aria-hidden="true"></span></div><span class="load-value">${f(context.daily_load[day], 0)} <small>/ ${f(context.daily_target[day], 1)}</small></span></div>`).join('')}
        </div>
        <div class="exhibit-footer"><span>Мектеп бойынша F <strong>${f(run.values.F, 6)}</strong></span><button class="text-button" id="preview-schedule">Кестені қарау →</button></div>
        <p class="note">Күндік жүктеме таңдалған сыныпқа, F бүкіл мектепке қатысты.</p>
      </article>
      </div>
      <p class="research-caveat">Синтетикалық мектептер. F төмендеуі физиологиялық әсерді дәлелдемейді. FEASIBLE жаһандық оптимумды дәлелдемейді.</p>
    </section>
    <section id="dossier-panel-method" class="method-workspace" role="tabpanel" aria-labelledby="dossier-tab-method" ${state.dossierTab === 'method' ? '' : 'hidden'}>
      <div class="method-intro"><h2>Екі шешкіш.<br>Бір тәуелсіз тексеру.</h2><p>Пәндер, мұғалімдер мен кабинеттердің рұқсат етілген тағайындаулары бір модельге біріктіріледі.</p><a class="button" href="#model">Математикалық модель ↗</a></div>
      <ol class="method-steps"><li><span>01</span><div><h3>Кіріс деректері</h3><p>Пәндер мен сағаттар · мұғалімдер · кабинеттер</p><a href="#inputs">Деректерді тексеру ↗</a></div></li><li><span>02</span><div><h3>Қатаң шектеулер + min F</h3><p>Күндік теңгерім · уақыт айыбы · іргелес қиын пәндер</p><div class="solver-pills"><span>CP-SAT</span><span>SCIP / MILP</span></div></div></li><li><span>03</span><div><h3>Тәуелсіз тексеру</h3><p>Тек тексеруден өткен кесте VALID деп белгіленеді.</p></div></li></ol>
    </section>`;
  const selectTab = (id: string, focus = false) => {
    state.dossierTab = id;
    document.querySelectorAll<HTMLButtonElement>('[data-dossier-tab]').forEach((button) => {
      const active = button.dataset.dossierTab === id;
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
      if (active && focus) button.focus();
    });
    document.querySelectorAll<HTMLElement>('[id^="dossier-panel-"]').forEach((panel) => { panel.hidden = panel.id !== `dossier-panel-${id}`; });
  };
  const tabs = [...document.querySelectorAll<HTMLButtonElement>('[data-dossier-tab]')];
  tabs.forEach((button, index) => {
    button.onclick = () => selectTab(button.dataset.dossierTab!);
    button.onkeydown = (event) => {
      let next = index;
      if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
      else if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = tabs.length - 1;
      else return;
      event.preventDefault();
      selectTab(tabs[next].dataset.dossierTab!, true);
    };
  });
  $('#preview-schedule').onclick = () => selectTab('schedule', true);
  $('#overview-class').onchange = () => {
    state.classId = $<HTMLSelectElement>('#overview-class').value;
    state.lesson = null;
    render();
    $('#overview-class').focus({ preventScroll: true });
  };
  $('#download-overview').onclick = () => downloadTimetable(run, timetable, classId);
  bindLessons();
}
function timetablePage() {
  const { run, timetable, instance, published } = selected();
  if (!instance.classes[state.classId])
    state.classId = Object.keys(instance.classes)[0];
  const validRuns = data.runs.filter((r) => r.hasOwnProperty('run_id'));
  main.innerHTML =
    calendarHeading('Апталық кесте', run, assistantEntry(), true) +
    calendarView(run, timetable, instance, state.classId, `<div class="controls specimen-toolbar calendar-controls">
      <label class="field run-field"
        ><span>benchmark нәтижесі</span
        ><select id="timetable-run">
          ${validRuns
            .map(
              (r) =>
                `<option value="${h(r.run_id)}" ${published && r.run_id === run.run_id ? 'selected' : ''}>${h(r.instance_id)} / ${h(r.backend)} / ${h(r.mode)}${r.validation_status !== 'VALID' ? ' / ' + r.validation_status : ''}</option>`,
            )
            .join('')}
        </select></label
      >${field(
        'timetable-class',
        'Сынып',
        Object.keys(instance.classes),
        state.classId,
      )}${
        liveResult?.timetable
          ? `<button id="show-live-result" class="${published ? '' : 'active-button'}">live run кестесі</button>`
          : ''
      }<span
        class="source-label"
        >${
          published
            ? (dataset === 'published' ? '600 s · P1 бос болуы мүмкін' : `${datasetLabel()} · 600 s`)
            : `live run · ${live?.time_limit} s · P1 policy: ${live?.start_at_first_period ? 'enabled' : 'disabled'}`
        }</span
      ></div><button type="button" id="download-timetable" class="export-button"><span class="download-icon" aria-hidden="true"></span>Жүктеу</button>`) +
    `<div class="below-grid schedule-reference">
            <div class="comparison-glance">
              <span class="small-label">МЕКТЕП КӨРСЕТКІШТЕРІ</span
              >${
                published
                  ? pairedSummary(run.instance_id, run.backend)
                  : `<div class="inline-metrics">${metricRow(run.values)}</div>`
              }<a
                href="#comparison"
                id="open-pair"
                >Толық салыстыру ↗</a
              >
            </div>
            <details class="reference-note">
              <summary>Кесте құрылымы</summary>
              <div class="structure-line">
                <b>5 × 7</b><span>Күн / сабақ орны</span>
              </div>
              <div class="structure-line">
                <b>30</b><span>Апталық сабақ</span>
              </div>
              <div class="structure-line">
                <b>12 + 12</b><span>split group</span>
              </div>
              ${paperLink('2.4', 'Модельдік мектептер')}
            </details>
    </div>${miniConsole()}`;
  $('#timetable-run').onchange = () => {
    state.run = $<HTMLSelectElement>('#timetable-run').value;
    state.source = 'published';
    state.lesson = null;
    render();
    $('#timetable-run').focus({ preventScroll: true });
  };
  $('#timetable-class').onchange = () => {
    state.classId = $<HTMLSelectElement>('#timetable-class').value;
    state.lesson = null;
    render();
    $('#timetable-class').focus({ preventScroll: true });
  };
  $('#open-pair').onclick = () => {
    state.pairInstance = run.instance_id;
    state.pairBackend = run.backend;
  };
  $('#download-timetable').onclick = () => {
    if (timetable) downloadTimetable(run, timetable, state.classId);
  };
  $<HTMLButtonElement>('#download-timetable').disabled = !timetable;
  const showLive = $('#show-live-result');
  if (showLive)
    showLive.onclick = () => {
      state.source = 'live';
      state.lesson = null;
      render();
    };
  bindLessons();
}
function downloadTimetable(run: Run, timetable: Timetable, classId: string) {
  download(`${run.instance_id}-${classId}-timetable.json`, timetable.lessons.filter((lesson) => lesson.class === classId));
}
function bindLessons() {
  const panel = $('#inspector');
  const details = $('#lesson-details') || panel;
  const lessons = [...main.querySelectorAll<HTMLButtonElement>('.lesson')];
  let trigger = lessons.find(button => button.classList.contains('selected'));
  const clearSelection = () => {
    state.lesson = null;
    for (const lesson of lessons) {
      lesson.classList.remove('selected');
      lesson.setAttribute('aria-pressed', 'false');
    }
  };
  const close = $('#close-lesson');
  if (close) {
    const dismiss = () => {
      clearSelection();
      panel.hidden = true;
      trigger?.focus({ preventScroll: true });
    };
    close.onclick = dismiss;
    close.closest('.calendar-frame')?.addEventListener('keydown', (event) => {
      if (event instanceof KeyboardEvent && event.key === 'Escape' && !panel.hidden) {
        event.preventDefault();
        dismiss();
      }
    });
  }
  lessons.forEach(
    (button) =>
      (button.onclick = () => {
        trigger = button;
        state.lesson = {
          day: button.dataset.day!,
          period: button.dataset.period!,
          runId: button.dataset.run!,
        };
        if (state.source !== 'live') state.run = button.dataset.run!;
        lessons.forEach((el) => {
          const active = el === button;
          el.classList.toggle('selected', active);
          el.setAttribute('aria-pressed', String(active));
        });
        details.innerHTML = inspector();
        panel.hidden = false;
        bindInspector(details, clearSelection);
        announce('Сабақ деректері жаңарды');
      }),
  );
  bindInspector(details, clearSelection);
}
function bindInspector(details: HTMLElement, clearSelection: () => void) {
  const button = $('#inspect-run');
  if (button)
    button.onclick = () => {
      clearSelection();
      details.innerHTML = runInspector(
        selected().run,
        selected().published,
      );
    };
}
function experimentsPage() {
  main.innerHTML =
    title(
      datasetLabel() + ' / 600 s',
      'Есептеу нәтижелері',
      '<button id="export-runs">JSON жүктеу ↓</button>',
    ) +
    `<div class="controls query-ribbon filters">
        <span class="toolbar-label">СҮЗГІЛЕР</span>
        ${[
          ['template', 'Көлем', ['S6', 'S12', 'S24']],
          ['seed', 'Кіріс seed', ['101', '202', '303']],
          ['backend', 'solver', ['CP-SAT', 'SCIP']],
          ['mode', 'Режим', ['baseline', 'optimization']],
          ['validation_status', 'Тексеру', ['VALID', 'NO_SOLUTION']],
          [
            'native_status',
            'solver күйі',
            ['OPTIMAL', 'FEASIBLE', 'UNKNOWN', 'NOT_SOLVED'],
          ],
        ]
          .map(([key, label, values]) =>
            field(
              ('filter-' + key) as string,
              label as string,
              values as string[],
              state.filters[key as string] || '',
              true,
            ),
          )
          .join('')}<button id="reset-filters" class="text-button">
          Тазалау</button
        ><span id="run-count" class="muted"></span>
      </div>
      <div class="analytical-layout">
        <section class="primary-region">
          <div class="table-scroll">
            <table id="runs-table" class="results-table"></table>
          </div>
          <p class="note">
            NO_SOLUTION — осы іске қосуда кесте алынбады. Математикалық
            жарамсыздық дәлелі емес.
          </p>
        </section>
        <aside id="inspector" class="inspector">
          ${
            state.inspectedRun
              ? runInspector(
                  data.runs.find((r) => r.run_id === state.inspectedRun)!,
                )
              : '<p class="inspector-hint">Нәтижені таңдаңыз — толық деректер осында ашылады.</p>'
          }
        </aside>
      </div>
      ${miniConsole()}`;
  document.querySelectorAll<HTMLSelectElement>('[id^="filter-"]').forEach(
    (el) =>
      (el.onchange = () => {
        state.filters[el.id.slice(7)] = el.value;
        renderResults();
      }),
  );
  $('#reset-filters').onclick = () => {
    state.filters = {};
    experimentsPage();
  };
  $('#export-runs').onclick = () =>
    download('benchmark.json', filterRuns(data.runs, state.filters));
  renderResults();
}
function renderResults() {
  const runs: Run[] = filterRuns(data.runs, state.filters);
  runs.sort((a, b) => {
    const av =
      state.sort in a.values
        ? a.values[state.sort]
        : a[state.sort as keyof Run];
    const bv =
      state.sort in b.values
        ? b.values[state.sort]
        : b[state.sort as keyof Run];
    if (av == null) return 1;
    if (bv == null) return -1;
    return (
      (typeof av === 'number' && typeof bv === 'number'
        ? av - bv
        : String(av).localeCompare(String(bv))) * (state.ascending ? 1 : -1)
    );
  });
  $('#run-count').textContent = `${runs.length} / ${data.stats.total_runs}`;
  const columns = [
    ['instance_id', 'Дана'],
    ['backend', 'Backend'],
    ['mode', 'Режим'],
    ['F', 'F'],
    ['improvement', 'Δ%'],
    ['validation_status', 'Күй'],
    ['solve_time', 'Уақыт, s'],
  ];
  $('#runs-table').innerHTML = `<caption class="sr-only">
      ${data.stats.total_runs} · ${datasetLabel()}
    </caption>
    <thead>
      <tr>
        ${columns
          .map(
            ([key, label]) =>
              `<th scope="col" aria-sort="${
                state.sort === key
                  ? state.ascending
                    ? 'ascending'
                    : 'descending'
                  : 'none'
              }">${
                key === 'improvement'
                  ? label
                  : `<button data-sort="${key}">${label}${state.sort === key ? (state.ascending ? ' ↑' : ' ↓') : ''}</button>`
              }</th>`,
          )
          .join('')}
        <th>Деректер</th>
      </tr>
    </thead>
    <tbody>
      ${
        runs
          .map((r) => {
            const pair = data.stats.pairs.find(
              (p) => p.instance_id === r.instance_id && p.backend === r.backend,
            );
            return `<tr
              class="${r.run_id === state.inspectedRun ? 'selected-row' : ''}"
            >
              <th scope="row">
                <button class="run-link" data-inspect="${h(r.run_id)}">
                  ${h(r.instance_id)}
                </button>
              </th>
              <td>${h(r.backend)}</td>
              <td>${h(r.mode)}</td>
              <td class="numeric objective-cell">${f(r.values.F, 6)}</td>
              <td class="numeric">
                ${
                  r.mode === 'optimization' && pair
                    ? f(pair.improvement_percent, 2)
                    : '—'
                }
              </td>
              <td>${badge(r.validation_status)}</td>
              <td class="numeric">${f(r.solve_time, 2)}</td>
              <td>
                <button class="text-button" data-inspect="${h(r.run_id)}">
                  Толығырақ →</button
                >${
                  r.validation_status === 'VALID'
                    ? `<a class="tiny-link" href="#timetable" data-open="${h(r.run_id)}" aria-label="${h(r.run_id)} кестесін ашу">Кесте ↗</a>`
                    : ''
                }
              </td>
            </tr>`;
          })
          .join('') ||
        '<tr><td colspan="8" class="empty">Нәтиже табылмады</td></tr>'
      }
    </tbody>`;
  document.querySelectorAll<HTMLButtonElement>('[data-sort]').forEach(
    (el) =>
      (el.onclick = () => {
        state.ascending =
          state.sort === el.dataset.sort ? !state.ascending : true;
        state.sort = el.dataset.sort!;
        renderResults();
      }),
  );
  document.querySelectorAll<HTMLButtonElement>('[data-inspect]').forEach(
    (el) =>
      (el.onclick = () => {
        state.run = el.dataset.inspect!;
        state.inspectedRun = state.run;
        state.source = 'published';
        state.lesson = null;
        $('#inspector').innerHTML = runInspector(savedRun());
        renderResults();
      }),
  );
  document.querySelectorAll<HTMLAnchorElement>('[data-open]').forEach(
    (el) =>
      (el.onclick = () => {
        state.run = el.dataset.open!;
        state.source = 'published';
        state.lesson = null;
      }),
  );
}
function comparisonPage() {
  const choices = pairChoices();
  if (
    !choices.some(
      (r) =>
        r.instance_id === state.pairInstance && r.backend === state.pairBackend,
    )
  ) {
    const first =
      choices.find((r) => r.instance_id === state.pairInstance) || choices[0];
    state.pairInstance = first.instance_id;
    state.pairBackend = first.backend;
  }
  const [base, opt]: Run[] = comparePair(
    data.runs,
    state.pairInstance,
    state.pairBackend,
  );
  const instance = data.instances[state.pairInstance];
  if (!instance.classes[state.classId])
    state.classId = Object.keys(instance.classes)[0];
  state.source = 'published';
  state.run = state.lesson?.runId === base.run_id ? base.run_id : opt.run_id;
  main.innerHTML =
    title('baseline → optimization / ' + datasetLabel(), 'Салыстыру') +
    `<div class="controls comparison-toolbar">
        <span class="toolbar-label">САЛЫСТЫРУ ЖҰБЫ</span>
        ${field(
          'pair-instance',
          'Дана',
          [...new Set(choices.map((r) => r.instance_id))],
          state.pairInstance,
        )}${field(
          'pair-backend',
          'solver',
          choices
            .filter((r) => r.instance_id === state.pairInstance)
            .map((r) => r.backend),
          state.pairBackend,
        )}${field(
          'pair-class',
          'Сынып',
          Object.keys(instance.classes),
          state.classId,
        )}<label
          class="toggle"
          ><input
            id="compare-grids"
            type="checkbox"
            ${state.compareGrids ? 'checked' : ''}
          />Екі кестені салыстыру</label
        >
      </div>
      <div class="analytical-layout">
        <section class="primary-region">
          ${pairedSummary(state.pairInstance, state.pairBackend)}
          <div class="pair-status">
            <span
              >baseline ${badge(base.native_status)}
              ${badge(base.validation_status)}</span
            ><span
              >optimization ${badge(opt.native_status)}
              ${badge(opt.validation_status)}</span
            >
          </div>
          ${
            state.compareGrids
              ? `${heatLegend(true)}<div class="synchronized-grids">
                    <section>
                      <div class="section-head">
                        <h2>baseline</h2>
                        <span>${h(state.classId)}</span>
                      </div>
                      ${grid(
                        base,
                        data.timetables[base.run_id],
                        instance,
                        state.classId,
                        true,
                        data.timetables[opt.run_id],
                      )}
                    </section>
                    <section>
                      <div class="section-head">
                        <h2>optimization</h2>
                        <span>${h(state.classId)}</span>
                      </div>
                      ${grid(
                        opt,
                        data.timetables[opt.run_id],
                        instance,
                        state.classId,
                        true,
                        data.timetables[base.run_id],
                      )}
                    </section>
                  </div>
                  <p class="note">
                    Жиекпен белгіленген орындарда пән өзгерген. Екі кесте бірге
                    жылжиды.
                  </p>`
              : `<div class="section-head">
                    <h2>optimization / ${h(state.classId)}</h2>
                    <a href="#timetable">Кестені ашу ↗</a>
                  </div>
                  ${grid(opt, data.timetables[opt.run_id], instance, state.classId)}`
          }
        </section>
        <aside id="inspector" class="inspector">${inspector()}</aside>
      </div>
      ${miniConsole()}`;
  $('#pair-instance').onchange = () => {
    state.pairInstance = $<HTMLSelectElement>('#pair-instance').value;
    state.lesson = null;
    render();
  };
  $('#pair-backend').onchange = () => {
    state.pairBackend = $<HTMLSelectElement>('#pair-backend').value;
    state.lesson = null;
    render();
  };
  $('#pair-class').onchange = () => {
    state.classId = $<HTMLSelectElement>('#pair-class').value;
    state.lesson = null;
    render();
  };
  $('#compare-grids').onchange = () => {
    state.compareGrids = $<HTMLInputElement>('#compare-grids').checked;
    render();
  };
  const scrolls = [
    ...document.querySelectorAll<HTMLElement>(
      '.synchronized-grids .grid-scroll',
    ),
  ];
  let syncing = false;
  scrolls.forEach(
    (el) =>
      (el.onscroll = () => {
        if (syncing) return;
        syncing = true;
        scrolls
          .filter((other) => other !== el)
          .forEach((other) => {
            other.scrollLeft = el.scrollLeft;
            other.scrollTop = el.scrollTop;
          });
        requestAnimationFrame(() => (syncing = false));
      }),
  );
  bindLessons();
}
function modelPage() {
  const latex = String.raw;
  const math = (source: string, displayMode = false) => renderToString(source, { displayMode });
  main.innerHTML =
    title(
      'МАТЕМАТИКАЛЫҚ ҮЛГІ',
      'Мақсат және шектеулер',
      '<a class="button" href="#inputs">Кіріс деректері →</a>' + paperLink('1.2', 'Толық зерттеу', 'button'),
    ) +
    `<div class="analytical-layout">
        <section class="primary-region">
          <div class="formula-main" tabindex="0">
            ${math(latex`\min_{q\in\mathcal{X}} F(q) = w_D E_K(q) + w_B B_n(q) + w_Z Z_n(q)`, true)}
          </div>
          <p class="formula-description">q — кесте, 𝒳 — жарамды кестелер жиыны, F — жиынтық баға.</p>
          <div class="formula-weights">
            <span>${math(latex`w_D = \frac{819}{2425},\quad w_B = w_Z = \frac{803}{2425}`)}</span>
            <span>${math(latex`I = U\cdot F,\quad U > 0`)} · Дәл бүтін мақсат</span>
          </div>
          <div class="table-scroll" tabindex="0">
          <table class="model-table">
            <thead>
              <tr>
                <th>Көрсеткіш</th>
                <th>Анықтама</th>
                <th>Қалыптау</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">${math(latex`D_K`)}</th>
                <td>
                  ${math(latex`D_K(q) = \sum_{c,d}\lvert W_{c,d} - W_c K_d\rvert`)}
                  <small>Күндік жүктеменің мақсаттан ауытқуы</small>
                </td>
                <td>${math(latex`E_K = \frac{D_K}{2 W}`)}</td>
              </tr>
              <tr>
                <th scope="row">B</th>
                <td>
                  ${math(latex`B = \sum_{c,s,d,p} L_{c,s} M_{d,p} x_{c,s,d,p}`)}
                  <small>Пән қиындығы × сабақ орнының айыбы</small>
                </td>
                <td>${math(latex`B_n = \frac{B}{W M_{\max}}`)}</td>
              </tr>
              <tr>
                <th scope="row">Z</th>
                <td>
                  ${math(latex`Z = \sum_{c,d,p:\;p+1\in P_d} z_{c,d,p} z_{c,d,p+1}`)}
                  <small>Қатар келген күрделі пән жұптары · L ≥ 9</small>
                </td>
                <td>${math(latex`Z_n = \frac{Z}{J}`)}</td>
              </tr>
            </tbody>
          </table>
          </div>
          <p class="formula-description">
            ${math(latex`W = \sum_c W_c`)} — барлық сыныптың апталық жүктемесі.
            J — іргелес сабақ орындарының жұптары, P<sub>d</sub> — күндегі сабақ орындары.
          </p>
          <div class="equation-row model-profiles">
            <div class="model-equation" tabindex="0">${math(latex`K = (0{,}18;\,0{,}23;\,0{,}23;\,0{,}20;\,0{,}16),\quad \sum_d K_d = 1`)}</div>
            <div class="model-equation" tabindex="0">${math(latex`M_{\mathrm{P1}\text{–}\mathrm{P7}} = (1;\,0;\,0;\,1;\,1;\,2;\,2)`)}</div>
          </div>
          <div class="section-head">
            <h2>Кестенің айнымалылары</h2>
          </div>
          <div class="model-equations">
            <div>
              <p>Пән тағайындау және сабақ орнының толуы</p>
              <div class="model-equation" tabindex="0">${math(latex`o_{c,d,p} = \sum_s x_{c,s,d,p},\qquad \sum_{p\in P_d} o_{c,d,p} \in \{6,7\}`)}</div>
            </div>
            <div>
              <p>Әр топқа мұғалім мен кабинет тағайындау</p>
              <div class="model-equation" tabindex="0">${math(latex`\sum_t y^T_{c,s,d,p,g,t} = x_{c,s,d,p} = \sum_r y^R_{c,s,d,p,g,r}\quad (\forall g \in G_{s,c})`)}</div>
            </div>
            <div>
              <p>Бір уақытта мұғалім мен кабинетті бір ғана топ пайдаланады</p>
              <div class="model-equation" tabindex="0">${math(latex`\sum_{c,s,g} y^T_{c,s,d,p,g,t} \le 1,\qquad \sum_{c,s,g} y^R_{c,s,d,p,g,r} \le 1`)}</div>
            </div>
          </div>
          <div class="section-head">
            <h2>Қатаң шектеулер</h2>
            <span>CP-SAT / SCIP</span>
          </div>
          <div class="constraint-list">
            ${[
              ['lesson counts', 'Апталық сағат дәл орындалады'],
              ['teacher collision', 'Бір уақытта бір сабақ'],
              ['room collision', 'Бір уақытта бір сабақ'],
              ['qualification', 'Пәнге сәйкес мұғалім'],
              ['capacity / equipment', 'Топ көлемі және қажетті жабдық'],
              ['availability', 'Рұқсат етілген уақыт'],
              ['split groups', 'G1 / G2 синхронды, ресурстары бөлек'],
              ['daily caps', 'Сынып 6–7 · пән ≤ 2'],
              ['teacher caps', 'Күн ≤ 5 · апта ≤ 20'],
              ['no-gap', 'Күніне ең көбі бір тұтас блок'],
            ]
              .map(
                ([term, label]) =>
                  `<div><b>${term}</b><span>${label}</span></div>`,
              )
              .join('')}
          </div>
          <div class="no-gap-example">
            <span>1111110 ✓</span
            ><span>0111111 ${dataset === 'revised' ? '✕' : '✓'}</span
            ><span
              >${dataset === 'revised' ? 'P1 policy: enabled' : 'contiguous only'}</span
            ><span>1110111 ✕</span>
          </div>
          <div class="section-head">
            <h2>Төменгі шекара және тұрақтылық</h2>
            ${paperLink('lower-bound-heading', '(12)–(15)')}
          </div>
          <div class="model-equations">
            <div>
              <p>Бүтін жүктеменің төменгі шекарасы</p>
              <div class="model-equation" tabindex="0">${math(latex`D_K(q) \ge D^{\mathrm{LB}} = \sum_c 2\left(m_c - \sum_{i=1}^{m_c} f_{c,(i)}\right)`)}</div>
              <div class="model-equation" tabindex="0">${math(latex`f_{c,d} = W_c K_d - \lfloor W_c K_d \rfloor,\qquad m_c = \sum_d f_{c,d}`)}</div>
              <small>f<sub>c,(i)</sub> — кему ретімен сұрыпталған бөлшек бөліктер.</small>
            </div>
            <div>
              <p>Жүктеме профилі өзгергендегі рет тұрақтылығы</p>
              <div class="model-equation" tabindex="0">${math(latex`\lvert E_K(q) - E_{K^\prime}(q)\rvert \le \frac{\rho}{2},\qquad \Delta > \rho \Rightarrow E_{K^\prime}(u) > E_{K^\prime}(v)`)}</div>
              <div class="model-equation" tabindex="0">${math(latex`\rho = \sum_d \lvert K_d - K_d^\prime\rvert,\qquad \Delta = E_K(u) - E_K(v)`)}</div>
            </div>
          </div>
        </section>
        <aside class="inspector">
          <div class="inspector-head">
            <span class="small-label">ПАРАМЕТРЛЕР</span>
            <h2>synchronized_groups_v3</h2>
          </div>
          ${metricLine({
            'Оқушы / сынып': '24',
            'Сабақ / апта': '30',
            'Жүктеме / апта': '259',
            'split group': '12 + 12',
            'Күн × орын': '5 × 7',
            K: '0.18 / 0.23 / 0.23 / 0.20 / 0.16',
            'M · P1–P7': '1 / 0 / 0 / 1 / 1 / 2 / 2',
            Сауалнама: '225',
            'Cronbach α': '0.917687',
            'Дәл мақсат': 'I = U · F',
          })}
          <p class="note">
            D/B/Z — пән жүктемесінің орналасу өлшемдері. Физиологиялық әсерді
            дәлелдемейді.
          </p>
        </aside>
      </div>
      ${miniConsole()}`;
}
function inputsPage() {
  const instance = data.instances[state.input];
  main.innerHTML =
    title(
      'КАНОНДЫҚ КІРІС ДЕРЕКТЕРІ',
      'Деректер',
      '<button id="download-input">JSON жүктеу ↓</button>',
    ) +
    `<div class="controls inventory-toolbar">
        <span class="toolbar-label">ДЕРЕКТЕР НҰСҚАСЫ</span>
        ${field(
          'input-instance',
          'Дана',
          Object.keys(data.instances),
          state.input,
        )}<span
          class="muted"
          >seed 101 / 202 / 303 · ресурс сәйкестіктерін алмастыру</span
        >
      </div>
      <div class="analytical-layout">
        <section class="primary-region">
          <div class="section-head">
            <h2>Оқу жоспары</h2>
            <span>Барлық көлемде бірдей</span>
          </div>
          <table class="results-table">
            <thead>
              <tr>
                <th>Пән</th>
                <th>h</th>
                <th>L</th>
                <th>Топ</th>
              </tr>
            </thead>
            <tbody>
              ${Object.entries(
                instance.curriculum[Object.keys(instance.classes)[0]],
              )
                .map(
                  ([subject, cur]) =>
                    `<tr>
                      <th scope="row">${h(subjectName(instance, subject))}</th>
                      <td>${cur.h}</td>
                      <td>${cur.L}</td>
                      <td>${cur.groups ? 'G1 / G2 · 12 + 12' : '24'}</td>
                    </tr>`,
                )
                .join('')}
            </tbody>
          </table>
          <details>
            <summary>Толық JSON</summary>
            <pre>${h(JSON.stringify(instance, null, 2))}</pre>
          </details>
        </section>
        <aside class="inspector">
          <div class="inspector-head">
            <span class="small-label">ДАНА</span>
            <h2>${h(state.input)}</h2>
          </div>
          ${metricLine({
            Сынып: Object.keys(instance.classes).length,
            Мұғалім: Object.keys(instance.teachers).length,
            Кабинет: Object.keys(instance.rooms).length,
            same_teacher: h(instance.policies.same_teacher),
            contiguous: h(instance.policies.contiguous),
            'P1 policy': instance.policies.start_at_first_period
              ? 'enabled'
              : 'disabled',
          })}
          <p class="file-path">
            ${dataset === 'revised' ? 'data/start_p1_study' : 'data/groups_study_v2'}/instances/${h(state.input)}.json
          </p>
        </aside>
      </div>
      ${miniConsole()}`;
  $('#input-instance').onchange = () => {
    state.input = $<HTMLSelectElement>('#input-instance').value;
    render();
  };
  $('#download-input').onclick = () =>
    download(`${state.input}.json`, instance);
}
function pipeline() {
  const current = live?.stage || 'data';
  const index = stages.indexOf(current);
  return `<ol class="pipeline" aria-label="Есептеу кезеңдері">
      ${stages
        .map(
          (stage, i) =>
            `<li class="${i === index ? 'current' : i < index ? 'done' : ''}" ${i === index ? 'aria-current="step"' : ''}><span>${String(i + 1).padStart(2, '0')}</span>${stageLabels[stage]}</li>`,
        )
        .join('')}
    </ol>
    ${
      ['error', 'cancelled', 'cancelling'].includes(current)
        ? `<div class="pipeline-message">${stageLabels[current]}</div>`
        : ''
    }`;
}
function liveInspector() {
  const latest = live?.latest;
  return `<div class="inspector-head">
      <span class="small-label"
        >Live run · ${live ? live.time_limit : state.limit} s</span
      >
      <h2>
        ${h(live?.instance || (state.preset === 'A' ? 'S6_202' : 'S6_101'))}
      </h2>
      <span
        >${h(live?.backend || (state.preset === 'A' ? 'CP-SAT' : 'SCIP'))} ·
        optimization</span
      >
    </div>
    ${
      !live
        ? '<p class="inspector-hint">Іске қосу үшін дайын баптауды таңдаңыз.</p>'
        : `<div class="objective">
              <span>Ең жақсы F · іздеу</span
              ><strong>${f(latest?.incumbent_F, 6)}</strong
              >${badge(stateLabels[live.state] || live.state)}
            </div>
            ${metricLine({
              Уақыт: `<span id="live-elapsed">${f(live.elapsed, 1)}</span> s`,
              gap: latest?.gap == null ? '—' : `${f(latest.gap * 100, 3)}%`,
            })}
            <details id="live-technical">
              <summary>Техникалық деректер</summary>
              ${metricLine({
                Кезең: h(stageLabels[live.stage]),
                'best bound · F': f(latest?.bound_F, 6),
                'solver күйі': h(latest?.native_status || '—'),
                Тексеру: badge(latest?.validation_status || 'PENDING'),
                seed: '17',
                worker: h(live.workers),
                Айнымалылар: f(latest?.variables, 0),
                Шектеулер: f(latest?.constraints, 0),
              })}
              <p class="note">
                Іздеу кезіндегі шешім тексерілмеген. Дәл F/D/B/Z тәуелсіз
                тексеруден соң беріледі.
              </p>
            </details>
            <details>
              <summary>Сақталған файлдар</summary>
              <div class="artifact-list">
                ${live.artifacts
                  .map(
                    (name) =>
                      `<a href="/api/runs/${live!.id}/artifacts/${h(name)}">${h(name)} ↓</a>`,
                  )
                  .join('')}
              </div>
            </details>`
    }`;
}
function livePage() {
  const published = revisedData?.runs.find(
    (r) =>
      r.run_id ===
      (state.preset === 'A'
        ? 'S6_202_CP-SAT_optimization'
        : 'S6_101_SCIP_optimization'),
  );
  const active = live && !terminal.has(live.state);
  main.innerHTML =
    title(
      'ЖАҢА ЖЕРГІЛІКТІ ЕСЕПТЕУ',
      'Live run',
      `<span id="connection-state" class="muted"
        >${active ? 'SSE · қосылған' : 'Жергілікті solver'}</span
      >`,
    ) +
    `<div class="analytical-layout live-console-layout">
      <section class="primary-region live-console-region">
        <div class="run-controls">
          <label class="field"
            ><span>Дайын баптау</span
            ><select id="live-preset" ${active ? 'disabled' : ''}>
              <option value="A" ${state.preset === 'A' ? 'selected' : ''}>
                A · S6_202 / CP-SAT / optimization
              </option>
              <option value="B" ${state.preset === 'B' ? 'selected' : ''}>
                B · S6_101 / SCIP / optimization
              </option>
            </select></label
          >
          <fieldset class="time-options">
            <legend>time limit</legend>
            ${[60, 600]
              .map(
                (n) =>
                  `<label><input type="radio" name="limit" value="${n}" ${state.limit === n ? 'checked' : ''} ${active ? 'disabled' : ''} />${n} s</label>`,
              )
              .join('')}
          </fieldset>
          <button
            id="start-run"
            class="primary"
            ${active || runStarting ? 'disabled' : ''}
          >
            ${runStarting ? 'Басталуда…' : 'Іске қосу'}</button
          ><button id="cancel-run" ${active ? '' : 'disabled'}>Тоқтату</button>
        </div>
        <p class="policy-config">
          P1 policy:
          ${
            live
              ? live.start_at_first_period
                ? 'enabled · Revised P1'
                : 'disabled · historical live run'
              : 'enabled · Revised P1'
          }
        </p>
        <div id="run-error" role="alert"></div>
        <div id="pipeline-region">${pipeline()}</div>
        ${
          published && (!live || live.start_at_first_period)
            ? `<details class="published-reference">
                <summary>Revised P1 нәтижесі · 600 s</summary>
                <div class="live-reference">
                  <span
                    >${h(published.instance_id)} · ${h(published.backend)}</span
                  >
                  <div class="inline-metrics">
                    ${metricRow(published.values)}
                  </div>
                </div>
                <p class="note">
                  Бір саясаттағы сақталған нәтиже. 60 s және 600 s бюджеттері
                  бөлек.
                </p>
              </details>`
            : ''
        }
        <div id="validated-result">
          ${
            liveResult?.timetable && live?.state === 'COMPLETED'
              ? validatedSummary()
              : ''
          }
        </div>
        ${ledgerMarkup()}
        <section class="run-history">
          <div class="section-head">
            <h2>Сақталған live run</h2>
            <button id="refresh-history" class="text-button">Жаңарту</button>
          </div>
          <div id="history-table">${historyMarkup()}</div>
        </section>
      </section>
      <aside id="inspector" class="inspector">${liveInspector()}</aside>
    </div>`;
  $('#live-preset').onchange = () => {
    state.preset = $<HTMLSelectElement>('#live-preset').value;
    if (!live || terminal.has(live.state)) {
      eventSource?.close();
      eventSource = null;
      live = null;
      liveResult = null;
      events = [];
    }
    render();
  };
  document.querySelectorAll<HTMLInputElement>('input[name="limit"]').forEach(
    (el) =>
      (el.onchange = () => {
        state.limit = Number(el.value);
        render();
      }),
  );
  $('#start-run').onclick = () => void startRun();
  $('#cancel-run').onclick = () => void cancelRun();
  $('#refresh-history').onclick = () => void refreshHistory();
  bindLedger();
  bindHistory();
  bindLiveResult();
}
function validatedSummary() {
  if (!liveResult || !live) return '';
  return `<div class="validated-summary">
    <div>
      <span class="small-label">ТӘУЕЛСІЗ ТЕКСЕРІЛГЕН / live run</span
      >${badge('VALID')}
    </div>
    <div class="inline-metrics">${metricRow(liveResult.result.values)}</div>
    <button id="open-live-timetable" class="primary">Кестені ашу ↗</button>
  </div>`;
}
function bindLiveResult() {
  const button = $('#open-live-timetable');
  if (button)
    button.onclick = () => {
      state.source = 'live';
      state.lesson = null;
      location.hash = '#timetable';
    };
}
function historyMarkup() {
  return `<div class="table-scroll">
    <table class="results-table">
      <thead>
        <tr>
          <th>Дана / solver</th>
          <th>time limit</th>
          <th>Саясат</th>
          <th>Күй</th>
          <th>Тексеру</th>
        </tr>
      </thead>
      <tbody>
        ${
          history
            .map(
              (run) =>
                `<tr>
                  <th>
                    <button class="run-link" data-history="${run.id}">
                      ${h(run.instance)}<small
                        >${h(run.backend)} ·
                        ${new Date(run.created * 1000).toLocaleString('kk-KZ')}</small
                      >
                    </button>
                  </th>
                  <td>${run.time_limit} s</td>
                  <td>
                    ${run.start_at_first_period ? 'Revised P1' : 'Тарихи · P1 disabled'}
                  </td>
                  <td>${h(stateLabels[run.state] || run.state)}</td>
                  <td>
                    ${badge(String(run.latest.validation_status || 'PENDING'))}
                  </td>
                </tr>`,
            )
            .join('') ||
          '<tr><td colspan="5" class="muted">Сақталған іске қосу жоқ</td></tr>'
        }
      </tbody>
    </table>
  </div>`;
}
function bindHistory() {
  document
    .querySelectorAll<HTMLButtonElement>('[data-history]')
    .forEach((el) => (el.onclick = () => void openLive(el.dataset.history!)));
}
async function refreshHistory() {
  try {
    history = await api<LiveRun[]>('/api/runs');
    if (route === 'live') {
      $('#history-table').innerHTML = historyMarkup();
      bindHistory();
    }
  } catch (error) {
    announce(String(error));
  }
}
function ledgerMarkup() {
  return `<section class="ledger">
    <div class="section-head">
      <h2>Оқиғалар</h2>
      <div class="ledger-tools">
        <select id="event-filter" aria-label="Оқиға түрі">
          <option value="">Барлығы</option>
          ${[
            'RUN',
            'MODEL',
            'SOLVER',
            'INCUMBENT',
            'BOUND',
            'VALIDATION',
            'RESULT',
            'ERROR',
          ]
            .map(
              (value) =>
                `<option ${value === eventFilter ? 'selected' : ''}>${value}</option>`,
            )
            .join('')}</select
        ><label class="toggle"
          ><input
            id="raw-logs"
            type="checkbox"
            ${showRaw ? 'checked' : ''}
          />solver журналы</label
        ><button id="pause-scroll" aria-pressed="${pauseScroll}">
          ${pauseScroll ? 'Жылжуды жалғастыру' : 'Жылжуды кідірту'}</button
        ><button id="copy-log">Көшіру</button>
      </div>
    </div>
    <div
      id="event-ledger"
      class="event-ledger"
      tabindex="0"
      aria-label="Нақты solver оқиғалары"
    >
      ${eventRows()}
    </div>
    <div class="ledger-foot">
      <span id="event-count">${events.length} оқиға</span
      ><span id="scroll-state"
        >${pauseScroll ? 'Жылжу кідіртілген' : 'Соңғы оқиғаға өту'}</span
      >
    </div>
  </section>`;
}
function eventMessage(event: EventRecord) {
  if (event.state && event.message === event.state)
    return stateLabels[event.state] || event.state;
  if (event.type === 'INCUMBENT')
    return `F = ${f(event.incumbent_F, 6)} · best bound = ${f(event.bound_F, 6)} · gap ${event.gap == null ? '—' : f(event.gap * 100, 3) + '%'}`;
  if (event.type === 'BOUND') return `best bound · F = ${f(event.bound_F, 6)}`;
  if (event.type === 'MODEL')
    return `${f(event.variables, 0)} айнымалы · ${f(event.constraints, 0)} шектеу · ${f(event.build_time, 3)} s`;
  return event.message;
}
function eventRows() {
  const visible = events.filter(
    (e) => (showRaw || !e.raw) && (!eventFilter || e.type === eventFilter),
  );
  return (
    visible
      .slice(-650)
      .map(
        (e) =>
          `<div
            class="event-row ${e.type === 'ERROR' ? 'event-error' : ''} ${e.raw ? 'raw-event' : ''}"
            data-event-id="${e.id}"
          >
            <time>${clock(e.elapsed)}</time
            ><span class="event-type type-${e.type.toLowerCase()}"
              >${h(e.type)}</span
            ><span class="event-message">${h(eventMessage(e))}</span>
          </div>`,
      )
      .join('') ||
    '<div class="ledger-empty">Оқиғалар іске қосылған соң көрсетіледі.</div>'
  );
}
function clock(elapsed: number) {
  const seconds = Math.max(0, elapsed);
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${(seconds % 60).toFixed(3).padStart(6, '0')}`;
}
function bindLedger() {
  $('#pause-scroll').onclick = () => {
    pauseScroll = !pauseScroll;
    $('#pause-scroll').textContent = pauseScroll
      ? 'Жылжуды жалғастыру'
      : 'Жылжуды кідірту';
    $('#pause-scroll').setAttribute('aria-pressed', String(pauseScroll));
    $('#scroll-state').textContent = pauseScroll
      ? 'Жылжу кідіртілген'
      : 'Соңғы оқиғаға өту';
    if (!pauseScroll) updateLedger();
  };
  $('#raw-logs').onchange = () => {
    showRaw = $<HTMLInputElement>('#raw-logs').checked;
    updateLedger(true);
  };
  $('#event-filter').onchange = () => {
    eventFilter = $<HTMLSelectElement>('#event-filter').value;
    updateLedger(true);
  };
  $('#copy-log').onclick = () =>
    void navigator.clipboard
      .writeText(
        events
          .map(
            (e) =>
              `${clock(e.elapsed)}  ${e.type.padEnd(12)} ${eventMessage(e)}`,
          )
          .join('\n'),
      )
      .then(() => announce('Оқиғалар көшірілді'))
      .catch(() =>
        download(
          'events.txt',
          events
            .map((e) => `${clock(e.elapsed)} ${e.type} ${eventMessage(e)}`)
            .join('\n'),
          'text/plain',
        ),
      );
  $('#event-ledger').onscroll = () => {
    const el = $('#event-ledger');
    if (el.scrollHeight - el.scrollTop - el.clientHeight > 80 && !pauseScroll) {
      pauseScroll = true;
      $('#pause-scroll').textContent = 'Жылжуды жалғастыру';
      $('#pause-scroll').setAttribute('aria-pressed', 'true');
      $('#scroll-state').textContent = 'Жылжу кідіртілген';
    }
  };
  if (!pauseScroll)
    $('#event-ledger').scrollTop = $('#event-ledger').scrollHeight;
}
function updateLedger(force = false) {
  const ledger = $('#event-ledger');
  if (!ledger) return;
  $('#event-count').textContent = `${events.length} оқиға`;
  if (pauseScroll && !force) return;
  const pos = ledger.scrollTop;
  ledger.innerHTML = eventRows();
  ledger.scrollTop = pauseScroll ? pos : ledger.scrollHeight;
  $('#event-count').textContent = `${events.length} оқиға`;
}
function miniConsole() {
  if (!live || terminal.has(live.state)) return '';
  return `<section class="mini-console">
    <div class="mini-console-head">
      <span class="small-label">live run</span
      ><span id="mini-live-state"
        >${
          live
            ? `${h(live.instance)} · ${h(stateLabels[live.state] || live.state)} · ${f(live.elapsed, 1)} s`
            : 'Жергілікті есептеу · CP-SAT / SCIP'
        }</span
      ><a href="#live">${live ? 'Оқиғаларды ашу ↗' : 'Іске қосу ↗'}</a>
    </div>
    <div id="mini-ledger">${miniEvents()}</div>
  </section>`;
}
function miniEvents() {
  return events
    .filter((e) => !e.raw)
    .slice(-3)
    .map(
      (e) =>
        `<div class="event-row">
          <time>${clock(e.elapsed)}</time
          ><span class="event-type type-${e.type.toLowerCase()}"
            >${h(e.type)}</span
          ><span class="event-message">${h(eventMessage(e))}</span>
        </div>`,
    )
    .join('');
}
async function api<T>(url: string, body?: unknown): Promise<T> {
  const response = await fetch(
    url,
    body === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
  );
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error('Жергілікті Python API қосылмаған');
  }
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}
async function startRun() {
  if (runStarting || (live && !terminal.has(live.state))) return;
  runStarting = true;
  $<HTMLButtonElement>('#start-run').disabled = true;
  try {
    const run = await api<LiveRun>('/api/runs', {
      preset: state.preset,
      time_limit: state.limit,
    });
    liveResult = null;
    events = [];
    pauseScroll = false;
    live = run;
    lastClock = performance.now();
    connect(run.id);
    runStarting = false;
    if (route === 'live') livePage();
    else if (route === 'assistant') render();
    else updateLiveView();
    await refreshHistory();
    announce('Нақты solver іске қосылды');
  } catch (error) {
    runStarting = false;
    if (route === 'live') {
      $<HTMLButtonElement>('#start-run').disabled = false;
      $('#run-error').textContent = String(error);
    }
    announce(String(error));
  }
}
async function cancelRun() {
  if (!live || terminal.has(live.state)) return;
  try {
    await api(`/api/runs/${live.id}/cancel`, {});
    announce('Тоқтату сұрауы жіберілді');
  } catch (error) {
    $('#run-error').textContent = String(error);
  }
}
async function openLive(id: string) {
  if (live && !terminal.has(live.state) && live.id !== id) {
    announce('Ағымдағы іске қосуды аяқтаңыз немесе тоқтатыңыз');
    return;
  }
  try {
    live = await api<LiveRun>(`/api/runs/${id}`);
    state.preset = live.preset;
    state.limit = live.time_limit;
    lastClock = performance.now();
    liveResult = null;
    events = [];
    pauseScroll = false;
    if (live.state === 'COMPLETED')
      liveResult = await api<LiveResult>(`/api/runs/${id}/result`);
    connect(id);
    render();
  } catch (error) {
    announce(String(error));
  }
}
function connect(id: string) {
  eventSource?.close();
  eventSource = new EventSource(`/api/runs/${id}/events`);
  eventSource.onopen = () => {
    const el = $('#connection-state');
    if (el) el.textContent = 'SSE · қосылған';
  };
  eventSource.onmessage = (message) => {
    const event = JSON.parse(message.data) as EventRecord;
    if (events.some((e) => e.id === event.id)) return;
    events.push(event);
    if (live) {
      if (event.stage) live.stage = event.stage;
      live.latest = { ...live.latest, ...event };
      live.elapsed = event.elapsed;
      lastClock = performance.now();
      if (event.state) live.state = event.state;
    }
    if (event.terminal) {
      eventSource?.close();
      eventSource = null;
      void finishRun(id);
    }
    queueLiveUpdate();
  };
  eventSource.onerror = () => {
    const el = $('#connection-state');
    if (el) el.textContent = 'SSE · қайта қосылуда';
  };
}
async function finishRun(id: string) {
  try {
    live = await api<LiveRun>(`/api/runs/${id}`);
    lastClock = performance.now();
    if (live.state === 'COMPLETED')
      liveResult = await api<LiveResult>(`/api/runs/${id}/result`);
    await refreshHistory();
    if (route === 'live') livePage();
    else updateLiveView();
    announce(stateLabels[live.state] || live.state);
  } catch (error) {
    announce(String(error));
  }
}
function queueLiveUpdate() {
  if (renderQueued) return;
  renderQueued = true;
  setTimeout(() => {
    renderQueued = false;
    updateLiveView();
  }, 200);
}
function updateLiveView() {
  if (route === 'live') {
    $('#pipeline-region').innerHTML = pipeline();
    const expanded = [
      ...document.querySelectorAll<HTMLDetailsElement>('#inspector details'),
    ].map((el) => el.open);
    $('#inspector').innerHTML = liveInspector();
    document
      .querySelectorAll<HTMLDetailsElement>('#inspector details')
      .forEach((el, i) => (el.open = expanded[i] || false));
    updateLedger();
    if (live && terminal.has(live.state)) {
      $<HTMLButtonElement>('#cancel-run').disabled = true;
    }
  } else {
    const mini = $('#mini-ledger');
    if (mini) mini.innerHTML = miniEvents();
    const el = $('#mini-live-state');
    if (el && live)
      el.textContent = `${live.instance} · ${stateLabels[live.state] || live.state} · ${f(live.elapsed, 1)} s`;
  }
  $('#live-dot').classList.toggle(
    'running',
    !!live && !terminal.has(live.state),
  );
}
function download(filename: string, value: unknown, type = 'application/json') {
  const blob = new Blob(
    [typeof value === 'string' ? value : JSON.stringify(value, null, 2)],
    { type },
  );
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function workspaceNavigation() {
  const navigation = $('#section-navigation');
  navigation.hidden = ['school', 'overview', 'assistant'].includes(route);
  if (navigation.hidden) {
    navigation.replaceChildren();
    return;
  }
  const groups: Record<string, [string, string][]> = {
    research: [['overview', 'Зерттеу досьесі'], ['experiments', 'Нәтижелер тізілімі']],
    schedule: [['timetable', 'Кестені зерттеу'], ['comparison', 'Алдында / кейін']],
    model: [['model', 'Математикалық модель'], ['inputs', 'Кіріс деректері']],
    live: [['live', 'Есептеу кеңістігі'], ['experiments', 'Сақталған benchmark']],
  };
  const group = ['overview', 'experiments'].includes(route) ? 'research' : ['timetable', 'comparison'].includes(route) ? 'schedule' : ['model', 'inputs'].includes(route) ? 'model' : 'live';
  navigation.innerHTML = `<div class="workspace-sections">${groups[group].map(([id, label]) => `<a href="#${id}" ${id === route ? 'aria-current="page"' : ''}>${label}</a>`).join('')}</div><span class="workspace-source">${data.stats.total_runs} нәтиже <span>·</span> ${dataset === 'revised' ? 'P1 policy enabled' : 'Тарихи benchmark'}</span>`;
}

const assistantLink = '<a class="button ask-assistant" href="#assistant"><span aria-hidden="true">✦</span> AI-дан сұрау</a>';
function assistantEntry() {
  return `<span class="assistant-entry" data-assistant-entry>${assistant?.availability ? assistantLink : ''}</span>`;
}
function updateAssistantNavigation(available: boolean) {
  const link = $('#assistant-nav');
  if (available && !link) {
    $('#primary-nav [data-route="live"]').insertAdjacentHTML('beforebegin', '<a id="assistant-nav" href="#assistant" data-route="assistant"><span aria-hidden="true">✦</span> AI көмекші</a>');
  } else if (!available) {
    link?.remove();
    const result = $('[data-command-route="assistant"]');
    result?.remove();
  }
  document.querySelectorAll('[data-assistant-entry]').forEach((entry) => {
    entry.innerHTML = available ? assistantLink : '';
  });
  if (location.hash === '#assistant') {
    render();
    main.focus();
    if (!available) announce('AI байланысы үзілді.');
  }
}

function mountCommandPalette() {
  const dialog = $<HTMLDialogElement>('#command-dialog');
  const input = $<HTMLInputElement>('#command-search');
  const results = $('#command-results');
  const descriptions: Record<string, string> = {
    school: '28.09.2026 күнгі мектеп кестесі және пилот нәтижелері',
    overview: 'Синтетикалық сыныптардың апта жүктемесі және зерттеу нәтижелері',
    timetable: 'Сынып, сабақ, мұғалім және кабинет',
    comparison: 'baseline → optimization',
    experiments: 'Сақталған нәтижелер мен сүзгілер',
    live: 'CP-SAT / SCIP іске қосу',
    model: 'min F, шектеулер және формулалар',
    inputs: 'Оқу жоспары мен ресурстар',
    assistant: 'Таңдалған деректерді қазақша түсіндіру',
  };
  const close = () => dialog.close();
  function populate() {
    const query = input.value.trim().toLocaleLowerCase();
    const pages = Object.entries(routeLabels).filter(([id, label]) =>
      (id !== 'assistant' || assistant?.availability) &&
      `${id} ${label} ${descriptions[id]}`.toLocaleLowerCase().includes(query),
    );
    const runs = query ? data.runs.filter((run) => `${run.run_id} ${run.validation_status}`.toLocaleLowerCase().includes(query)).slice(0, 8) : [];
    results.innerHTML = `${pages.length ? '<div class="command-group-label">БӨЛІМДЕР</div>' : ''}${pages.map(([id, label]) => `<button class="command-result" data-command-route="${id}"><span class="command-icon" aria-hidden="true">↗</span><span><strong>${h(label)}</strong><small>${h(descriptions[id])}</small></span><span class="command-enter" aria-hidden="true">↵</span></button>`).join('')}${runs.length ? '<div class="command-group-label">САҚТАЛҒАН НӘТИЖЕЛЕР</div>' : ''}${runs.map((run) => `<button class="command-result" data-command-run="${h(run.run_id)}"><span class="command-icon" aria-hidden="true">▦</span><span><strong>${h(run.instance_id)} · ${h(run.backend)}</strong><small>${h(run.mode)} · ${h(run.validation_status)} · F ${f(run.values.F, 6)}</small></span><span class="command-enter" aria-hidden="true">↵</span></button>`).join('')}${!pages.length && !runs.length ? '<p class="command-empty">Нәтиже табылмады. Басқа бөлім не дана атауын енгізіңіз.</p>' : ''}`;
    results.querySelectorAll<HTMLButtonElement>('.command-result').forEach((button) => {
      button.onclick = () => {
        let destination = button.dataset.commandRoute;
        if (button.dataset.commandRun) {
          const run = data.runs.find((item) => item.run_id === button.dataset.commandRun)!;
          state.run = run.run_id;
          state.source = 'published';
          state.lesson = null;
          state.inspectedRun = run.run_id;
          state.filters = {};
          destination = 'experiments';
        }
        close();
        if (location.hash === `#${destination}`) render();
        else location.hash = destination!;
        main.focus({ preventScroll: true });
      };
    });
  }
  const open = () => {
    if (!data) return;
    input.value = '';
    populate();
    if (!dialog.open) dialog.showModal();
    input.focus();
  };
  $('#open-command').onclick = open;
  $('#close-command').onclick = close;
  input.oninput = populate;
  dialog.addEventListener('click', (event) => { if (event.target === dialog) close(); });
  dialog.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      close();
      return;
    }
    const buttons = [...results.querySelectorAll<HTMLButtonElement>('.command-result')];
    const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
    if (event.key === 'ArrowDown') { event.preventDefault(); buttons[(index + 1) % buttons.length]?.focus(); }
    else if (event.key === 'ArrowUp') { event.preventDefault(); if (index <= 0) input.focus(); else buttons[index - 1].focus(); }
    else if (event.key === 'Enter' && document.activeElement === input) { event.preventDefault(); buttons[0]?.click(); }
  });
  document.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (dialog.open) close(); else open();
    }
  });
}

function render() {
  const requested = location.hash.slice(1) || 'school';
  route = Object.hasOwn(routeLabels, requested) ? requested : 'school';
  if (route === 'assistant' && !assistant?.availability) {
    route = assistantSourceRoute;
    if (assistant?.availability === false) window.history.replaceState(null, '', `#${route}`);
  }
  if (route !== 'assistant') assistantSourceRoute = route;
  const calendarRoute = route === 'overview' || route === 'timetable';
  const contextBar = $('#context-bar');
  const contextTools = $('#context-tools');
  contextBar.append(contextTools);
  contextBar.hidden = calendarRoute || route === 'school';
  datasetControl();
  if (route === 'school') $('#dataset-provenance').textContent = 'Мектеп пилоты · 28.09.2026';
  main.dataset.view = route;
  workspaceNavigation();
  document.querySelectorAll<HTMLAnchorElement>('#primary-nav a').forEach((el) => {
    const active = el.dataset.route === route;
    el.classList.toggle('active', active);
    if (active) el.setAttribute('aria-current', 'page');
    else el.removeAttribute('aria-current');
  });
  $('#breadcrumb').textContent = routeLabels[route];
  document.title = route === 'overview' ? 'Мектеп кестесі' : `${routeLabels[route]} · Мектеп кестесі`;
  (
    ({
      school: () => mountSchoolPilot(main, publishedData),
      overview: overviewPage,
      timetable: timetablePage,
      experiments: experimentsPage,
      comparison: comparisonPage,
      live: livePage,
      model: modelPage,
      inputs: inputsPage,
      assistant: () => assistant!.show(main, assistantSourceRoute, routeLabels[assistantSourceRoute]),
    }) as Record<string, () => void>
  )[route]();
  if (calendarRoute) $('#calendar-title-tools').prepend(contextTools);
  researchStrip();
  void applyPaperLinks(main);
}
function researchStrip() {
  const stats = publishedData.stats;
  const valid = publishedData.runs.filter((run) => run.backend === 'CP-SAT' && run.validation_status === 'VALID').length;
  const total = publishedData.runs.filter((run) => run.backend === 'CP-SAT').length;
  const median = f(stats.median_improvement_percent, 2);
  $('#research-median').textContent = `−${median}%`;
  $('#research-runs').textContent = String(stats.total_runs);
  $('#research-cp-sat').textContent = `${valid}/${total}`;
  $('#research-median-cell').textContent = `${median}%`;
  $('#research-minimum').textContent = f(stats.minimum_F_float, 6);
}
window.addEventListener('hashchange', () => {
  if (!data) return;
  render();
  window.scrollTo({ top: 0 });
  main.focus({ preventScroll: true });
});
window.addEventListener('pagehide', () => {
  if (live && !terminal.has(live.state)) {
    navigator.sendBeacon(
      `/api/runs/${live.id}/cancel`,
      new Blob(['{}'], { type: 'application/json' }),
    );
  }
  eventSource?.close();
});
setInterval(() => {
  if (!live || terminal.has(live.state)) return;
  const now = performance.now();
  live.elapsed += (now - lastClock) / 1000;
  lastClock = now;
  const el = $('#live-elapsed');
  if (el) el.textContent = f(live.elapsed, 1);
  const mini = $('#mini-live-state');
  if (mini)
    mini.textContent = `${live.instance} · ${stateLabels[live.state] || live.state} · ${f(live.elapsed, 1)} s`;
}, 250);
async function init() {
  try {
    const response = await fetch('/data.json');
    if (!response.ok) throw new Error('Деректер жүктелмеді');
    publishedData = await response.json();
    try {
      const revised = await fetch('/revised.json');
      if (revised.ok) revisedData = await revised.json();
    } catch {}
    chooseDataset('published');
    main.setAttribute('aria-busy', 'false');
    mountCommandPalette();
    assistant = mountAssistant({
      onAvailability: updateAssistantNavigation,
      context: () => {
        const sourceRoute = route === 'assistant' ? assistantSourceRoute : route;
        const currentLive =
          (sourceRoute === 'live' ||
            (sourceRoute === 'timetable' && state.source === 'live')) &&
          live;
        const currentData = currentLive
          ? currentLive.start_at_first_period
            ? revisedData!
            : publishedData
          : data;
        const pair: (Run | undefined)[] = sourceRoute === 'comparison'
          ? comparePair(data.runs, state.pairInstance, state.pairBackend)
          : [];
        const compared = pair.find((r) => r && r.run_id === state.lesson?.runId) ?? pair[1];
        const identity = currentLive
          ? currentLive.published
          : compared?.run_id ||
            (sourceRoute === 'experiments' ? state.inspectedRun : null) ||
            state.run;
        const selectedRun =
          currentData.runs.find((r) => r.run_id === identity) ||
          currentData.runs[0];
        const classes = currentData.instances[selectedRun.instance_id].classes;
        return {
          dataset: currentLive
            ? currentLive.start_at_first_period
              ? 'revised'
              : 'published'
            : dataset,
          run_id: selectedRun.run_id,
          class_id:
            state.classId in classes ? state.classId : Object.keys(classes)[0],
          ...(currentLive ? { live_id: currentLive.id } : {}),
          ...(sourceRoute === 'school' ? { focus: 'school' as const, ...(schoolClass() ? { school_class: schoolClass() } : {}) } : {}),
        };
      },
      onRun: async (preset, limit) => {
        if (runStarting || (live && !terminal.has(live.state)))
          throw new Error('Busy');
        if (!['A', 'B'].includes(preset) || ![60, 600].includes(limit))
          throw new Error('Invalid preset');
        state.preset = preset;
        state.limit = limit;
        live = null;
        liveResult = null;
        events = [];
        location.hash = 'live';
        render();
        await startRun();
      },
    });
    void assistant.check();
    try {
      history = await api<LiveRun[]>('/api/runs');
      const active = history.find((r) => !terminal.has(r.state));
      if (active) {
        await openLive(active.id);
      } else if (route === 'live') livePage();
    } catch {}
  } catch (error) {
    main.setAttribute('aria-busy', 'false');
    main.innerHTML = `<div role="alert" class="empty"><strong>Деректер жүктелмеді</strong><p>${h(error)}</p></div>`;
  }
}
void init();
