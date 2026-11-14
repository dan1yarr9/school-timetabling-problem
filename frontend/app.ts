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
const subjectLabels: Record<string, string> = subjects;
const routeLabels: Record<string, string> = labels;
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
  strip();
  render();
}
function datasetControl() {
  $('#dataset-control').innerHTML = `<select
    id="dataset-select"
    aria-label="Нәтиже көзі"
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
  $('#dataset-select').onchange = () =>
    chooseDataset($<HTMLSelectElement>('#dataset-select').value);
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
let route = 'overview';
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
  `<div class="view-title">
    <div>
      <span class="small-label">${eyebrow}</span>
      <h1>${name}</h1>
    </div>
    <div class="title-tools">${tools}</div>
  </div>`;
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
function strip() {
  const stats = data.stats;
  $('#research-strip').innerHTML = [
    [stats.total_runs, 'Benchmark іске қосу'],
    [`${stats.cp_sat_valid} / ${stats.cp_sat_total}`, 'CP-SAT VALID'],
    [`${f(stats.median_improvement_percent, 2)}%`, 'Жақсару медианасы'],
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
  return `<p class="inspector-hint">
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
  return `<div class="inspector-head">
      <span class="small-label">ТАҢДАЛҒАН САБАҚ</span>
      <h2>${h(subjectName(instance, lesson.subject))}</h2>
      <span>${h(state.classId)} · ${dayLabels[day]} · ${period}</span>
    </div>
    ${metricLine({
      Қиындық: `L = ${cur.L}`,
      'Апталық сабақ': h(cur.h),
      Тексеру: badge(run.validation_status),
    })}${rows
      .map(
        (row) =>
          `<section class="group-detail">
            <h3>
              ${row.group ? h(row.group) : 'Толық сынып'}
              <small>${row.group ? 'split group' : ''}</small>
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
              'teacher caps': `${instance.teachers[row.teacher].daily_cap[day]} / күн · ${instance.teachers[row.teacher].weekly_cap} / апта`,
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
  const periods = [...new Set(Object.values(instance.days).flat())];
  return `<div class="table-scroll grid-scroll">
      <table class="timetable ${compact ? 'compact-grid' : ''}">
        <caption class="sr-only">
          ${h(classId)} · ${h(run.instance_id)} · ${h(run.mode)}
        </caption>
        <thead>
          <tr>
            <th scope="col">Сабақ</th>
            ${Object.keys(instance.days)
              .map((day) => `<th scope="col">${dayLabels[day]}</th>`)
              .join('')}
          </tr>
        </thead>
        <tbody>
          ${periods
            .map(
              (period) =>
                `<tr>
                  <th scope="row">${period}</th>
                  ${Object.keys(instance.days)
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
                          class="lesson ${difficulty >= 9 ? 'difficult' : ''} ${active ? 'selected' : ''} ${rows.length > 1 ? 'split' : ''}"
                          data-day="${day}"
                          data-period="${period}"
                          data-run="${h(run.run_id)}"
                          aria-pressed="${!!active}"
                          aria-label="${dayLabels[day]}, ${period}, ${h(subjectName(instance, row.subject))}, L ${difficulty}${rows.length > 1 ? ', split group' : ''}"
                        >
                          <span>${h(subjectName(instance, row.subject))}</span
                          >${rows.length > 1 ? '<small><b>G1 / G2</b></small>' : ''}
                        </button>
                      </td>`;
                    })
                    .join('')}
                </tr>`,
            )
            .join('')}
        </tbody>
      </table>
    </div>
    <details class="grid-details">
      <summary>Жүктеме және сынып көрсеткіштері</summary>
      <div class="table-scroll">
        <table class="load-table">
          <tfoot>
            <tr>
              <th scope="row">Жүктеме<small>Нақты / мақсат</small></th>
              ${Object.keys(instance.days)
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
      <span>${h(instance)} · ${h(backend)}</span
      ><strong>${pair ? `↓ ${f(pair.improvement_percent, 2)}%` : '—'}</strong>
    </div>
    <p class="note">
      F — оңтайландыру мақсаты. Мәні төмен болған сайын кесте жақсырақ.
    </p>
    <div class="objective-comparison">
      <div>
        <span>baseline · алғашқы шешім</span
        ><strong>${f(base.values.F, 6)}</strong>${bar(base)}
      </div>
      <div>
        <span>optimization · оңтайландыру</span
        ><strong>${f(opt.values.F, 6)}</strong>${bar(opt)}
      </div>
    </div>
    <details>
      <summary>D, B, Z салыстыруы</summary>
      <table class="pair-values">
        <thead>
          <tr>
            <th></th>
            <th>baseline</th>
            <th></th>
            <th>optimization</th>
          </tr>
        </thead>
        <tbody>
          ${['D', 'B', 'Z']
            .map(
              (k) =>
                `<tr>
                  <th scope="row">${k}</th>
                  <td>${f(base.values[k], k === 'D' ? 2 : 0)}</td>
                  <td class="arrow">→</td>
                  <td>${f(opt.values[k], k === 'D' ? 2 : 0)}</td>
                </tr>`,
            )
            .join('')}
        </tbody>
      </table>
    </details>
    ${pair ? '' : `<p class="note">Салыстыру үшін екі VALID нәтиже қажет.</p>`}
  </div>`;
}
function overviewPage() {
  const run = data.runs.find((r) => r.run_id === data.stats.minimum_run)!;
  state.run = run.run_id;
  state.source = 'published';
  state.classId = 'C05';
  state.lesson = null;
  main.innerHTML =
    title(
      'МЕКТЕП КЕСТЕСІН ОҢТАЙЛАНДЫРУ',
      'Зерттеу нәтижелері',
      `<a class="button" href="#experiments"
        >${data.stats.total_runs} нәтижені қарау →</a
      >`,
    ) +
    `<p class="overview-intro">
        CP-SAT және SCIP арқылы сабақ жүктемесін теңгеру.
        ${data.stats.total_runs} іске қосу · ${datasetLabel()}.
      </p>
      <section
        class="overview-evidence"
        aria-label="Негізгі зерттеу нәтижелері"
      >
        ${$('#research-strip').innerHTML}
      </section>
      <section class="overview-comparison">
        ${pairedSummary(state.pairInstance, state.pairBackend)}
      </section>
      <section class="representative">
        <div class="section-head">
          <h2>
            Ең төмен F көрсеткіші бар кесте
            <span>· ${h(run.instance_id)} / C05</span>
          </h2>
          <a class="button primary" href="#timetable">Кестені зерттеу →</a>
        </div>
        <p class="note">
          CP-SAT · optimization · ${badge(run.validation_status)} ·
          ${policyBadge()}
        </p>
        ${grid(
          run,
          data.timetables[run.run_id],
          data.instances[run.instance_id],
          'C05',
        )}
        <div id="inspector" class="inspector" aria-label="Таңдау деректері">
          ${emptyInspector()}
        </div>
      </section>
      <p class="note">
        <a href="/paper.pdf" target="_blank" rel="noopener"
          >Толық зерттеу жұмысы ↗</a
        >
        · Синтетикалық мектептер · benchmark / 600 s
      </p>`;
  bindLessons();
}
function timetablePage() {
  const { run, timetable, instance, published } = selected();
  if (!instance.classes[state.classId])
    state.classId = Object.keys(instance.classes)[0];
  const validRuns = data.runs.filter((r) => r.hasOwnProperty('run_id'));
  main.innerHTML =
    title(
      published ? datasetLabel() + ' / 600 s' : 'ТЕКСЕРІЛГЕН НӘТИЖЕ / live run',
      'Апталық кесте',
      `<button id="download-timetable">Кестені жүктеу ↓</button>`,
    ) +
    `<div class="controls">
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
            ? datasetLabel() + ' · 600 s'
            : `live run · ${live?.time_limit} s`
        }</span
      >
    </div>` +
    `<div class="analytical-layout">
        <section class="primary-region">
          <div class="section-head">
            <h2>${h(run.instance_id)} <span>/ ${h(state.classId)}</span></h2>
            <span
              >${h(run.backend)} · ${h(run.mode)} ·
              ${badge(run.native_status)}</span
            >
          </div>
          ${
            published
              ? policyBadge()
              : `<span class="source-label">P1 policy: ${live?.start_at_first_period ? 'enabled' : 'disabled · historical'}</span>`
          }${grid(run, timetable, instance, state.classId)}
          <div class="below-grid">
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
              <a href="/paper.pdf#page=16" target="_blank" rel="noopener"
                >Кесте мысалы · 16-бет ↗</a
              >
            </details>
          </div>
        </section>
        <aside id="inspector" class="inspector" aria-label="Таңдау деректері">
          ${inspector()}
        </aside>
      </div>
      ${miniConsole()}`;
  $('#timetable-run').onchange = () => {
    state.run = $<HTMLSelectElement>('#timetable-run').value;
    state.source = 'published';
    state.lesson = null;
    render();
  };
  $('#timetable-class').onchange = () => {
    state.classId = $<HTMLSelectElement>('#timetable-class').value;
    state.lesson = null;
    render();
  };
  $('#open-pair').onclick = () => {
    state.pairInstance = run.instance_id;
    state.pairBackend = run.backend;
  };
  $('#download-timetable').onclick = () => {
    if (timetable)
      download(
        `${run.instance_id}-${state.classId}-timetable.json`,
        timetable.lessons.filter((r) => r.class === state.classId),
      );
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
function bindLessons() {
  document.querySelectorAll<HTMLButtonElement>('.lesson').forEach(
    (button) =>
      (button.onclick = () => {
        state.lesson = {
          day: button.dataset.day!,
          period: button.dataset.period!,
          runId: button.dataset.run!,
        };
        if (state.source !== 'live') state.run = button.dataset.run!;
        document.querySelectorAll('.lesson').forEach((el) => {
          const active = el === button;
          el.classList.toggle('selected', active);
          el.setAttribute('aria-pressed', String(active));
        });
        $('#inspector').innerHTML = inspector();
        bindInspector();
        announce('Сабақ деректері жаңарды');
      }),
  );
  bindInspector();
}
function bindInspector() {
  const button = $('#inspect-run');
  if (button)
    button.onclick = () => {
      state.lesson = null;
      $('#inspector').innerHTML = runInspector(
        selected().run,
        selected().published,
      );
      document.querySelectorAll('.lesson').forEach((el) => {
        el.classList.remove('selected');
        el.setAttribute('aria-pressed', 'false');
      });
    };
}
function experimentsPage() {
  main.innerHTML =
    title(
      datasetLabel() + ' / 600 s',
      'Есептеу нәтижелері',
      '<button id="export-runs">JSON жүктеу ↓</button>',
    ) +
    `<div class="controls filters">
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
  state.run = opt.run_id;
  main.innerHTML =
    title('baseline → optimization / ' + datasetLabel(), 'Салыстыру') +
    `<div class="controls">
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
              ? `<div class="synchronized-grids">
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
  main.innerHTML =
    title(
      'МАТЕМАТИКАЛЫҚ ҮЛГІ',
      'Мақсат және шектеулер',
      '<a class="button" href="#inputs">Кіріс деректері →</a><a class="button" href="/paper.pdf#page=7" target="_blank" rel="noopener">Толық зерттеу ↗</a>',
    ) +
    `<div class="analytical-layout">
        <section class="primary-region">
          <div class="formula-main">
            min F = w<sub>D</sub>·E + w<sub>B</sub>·Bn + w<sub>Z</sub>·Zn
          </div>
          <div class="formula-weights">
            w<sub>D</sub> = 819/2425
            <span>w<sub>B</sub> = w<sub>Z</sub> = 803/2425</span>
          </div>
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
                <th>D</th>
                <td>
                  Σ<sub>c,d</sub> |W<sub>cd</sub> −
                  W<sub>c</sub>K<sub>d</sub>|<small
                    >Күндік жүктеменің мақсаттан ауытқуы</small
                  >
                </td>
                <td>E = D / 2W</td>
              </tr>
              <tr>
                <th>B</th>
                <td>
                  Σ<sub>c,s,d,p</sub> L<sub>cs</sub>M<sub>dp</sub>x<sub
                    >csdp</sub
                  ><small>Пән қиындығы × сабақ орнының айыбы</small>
                </td>
                <td>Bn = B / (W·max M)</td>
              </tr>
              <tr>
                <th>Z</th>
                <td>
                  Σ<sub>c,d,p</sub> z<sub>cdp</sub>z<sub>cd,p+1</sub
                  ><small>Қатар келген күрделі пән жұптары · L ≥ 9</small>
                </td>
                <td>Zn = Z / J</td>
              </tr>
            </tbody>
          </table>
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
            <a href="/paper.pdf#page=11" target="_blank" rel="noopener"
              >11–12-бет ↗</a
            >
          </div>
          <div class="equation-row">
            D ≥ D<sub>LB</sub
            ><span>Δ &gt; ρ ⇒ E<sub>K′</sub>(u) &gt; E<sub>K′</sub>(v)</span>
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
    `<div class="controls">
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
    `<div class="analytical-layout">
      <section class="primary-region">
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
    livePage();
    await refreshHistory();
    announce('Нақты solver іске қосылды');
  } catch (error) {
    runStarting = false;
    $<HTMLButtonElement>('#start-run').disabled = false;
    $('#run-error').textContent = String(error);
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
function render() {
  route = location.hash.slice(1) || 'overview';
  if (!(route in routeLabels)) route = 'overview';
  datasetControl();
  $('#research-strip').hidden = true;
  main.dataset.view = route;
  document.querySelectorAll<HTMLAnchorElement>('nav a').forEach((el) => {
    const active =
      el.dataset.route === route ||
      (route === 'experiments' && el.dataset.route === 'overview') ||
      (route === 'inputs' && el.dataset.route === 'model');
    el.classList.toggle('active', active);
    if (active) el.setAttribute('aria-current', 'page');
    else el.removeAttribute('aria-current');
  });
  $('#breadcrumb').textContent = routeLabels[route];
  document.title = `${routeLabels[route]} · SCTP`;
  (
    ({
      overview: overviewPage,
      timetable: timetablePage,
      experiments: experimentsPage,
      comparison: comparisonPage,
      live: livePage,
      model: modelPage,
      inputs: inputsPage,
    }) as Record<string, () => void>
  )[route]();
  assistant?.contextChanged();
}
window.addEventListener('hashchange', () => {
  render();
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
    chooseDataset(revisedData?.ready ? 'revised' : 'published');
    assistant = mountAssistant({
      context: () => {
        const currentLive =
          (route === 'live' ||
            (route === 'timetable' && state.source === 'live')) &&
          live;
        const currentData = currentLive
          ? currentLive.start_at_first_period
            ? revisedData!
            : publishedData
          : data;
        const pair =
          route === 'comparison'
            ? data.runs.find(
                (r) =>
                  r.instance_id === state.pairInstance &&
                  r.backend === state.pairBackend &&
                  r.mode === 'optimization',
              )
            : null;
        const identity = currentLive
          ? currentLive.published
          : pair?.run_id ||
            (route === 'experiments' ? state.inspectedRun : null) ||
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
    try {
      history = await api<LiveRun[]>('/api/runs');
      const active = history.find((r) => !terminal.has(r.state));
      if (active) {
        await openLive(active.id);
      } else if (route === 'live') livePage();
    } catch {}
  } catch (error) {
    main.innerHTML = `<div role="alert" class="empty">${h(error)}</div>`;
  }
}
void init();
