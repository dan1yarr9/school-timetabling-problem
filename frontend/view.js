export const labels = {
  overview: 'Нәтиже',
  experiments: 'Benchmark',
  comparison: 'Салыстыру',
  timetable: 'Кесте',
  live: 'Live run',
  model: 'Үлгі',
  inputs: 'Деректер',
};
export const days = { D1: 'Дс', D2: 'Сс', D3: 'Ср', D4: 'Бс', D5: 'Жм' };
export const subjects = {
  math: 'Математика',
  russian_language: 'Орыс тілі',
  foreign_language: 'Шет тілі',
  physics: 'Физика',
  chemistry: 'Химия',
  biology: 'Биология',
  history: 'Тарих',
  kazakh_language: 'Қазақ тілі',
  kazakh_literature: 'Қазақ әдебиеті',
  geography: 'География',
  physical_education: 'Дене шынықтыру',
  informatics: 'Информатика',
};
export const escapeHtml = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (char) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[
        char
      ],
  );
export function format(value, digits = 3) {
  return value === null || value === undefined
    ? '—'
    : Number(value).toLocaleString('en-US', {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
}
export function filterRuns(runs, filters) {
  return runs.filter((run) =>
    Object.entries(filters).every(
      ([key, value]) => !value || String(run[key]) === String(value),
    ),
  );
}
export function lessonCells(lessons, classId, day, period) {
  return lessons.filter(
    (row) => row.class === classId && row.day === day && row.period === period,
  );
}
export function comparePair(runs, instance, backend) {
  return ['baseline', 'optimization'].map((mode) =>
    runs.find(
      (run) =>
        run.instance_id === instance &&
        run.backend === backend &&
        run.mode === mode,
    ),
  );
}
