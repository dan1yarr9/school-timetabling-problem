import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';

test('dossier tabs expose evidence, keyboard lesson inspection and model context', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/#overview');
  const evidence = page.getByRole('tab', { name: 'Нәтиже мен дәлел' });
  const schedule = page.getByRole('tab', { name: 'Апта кестесі' });
  const method = page.getByRole('tab', { name: 'Модель логикасы' });
  await expect(schedule).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('.timetable')).toBeVisible();
  await evidence.click();
  await expect(page.getByRole('tabpanel')).toHaveCount(1);
  await expect(page.locator('.daily-load-row')).toHaveCount(5);
  await page.getByRole('button', { name: 'Кестені қарау →' }).click();
  await expect(schedule).toBeFocused();
  await expect(schedule).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('.overview-comparison')).toBeHidden();
  const lesson = page.locator('.lesson.split').first();
  await lesson.focus();
  await page.keyboard.press('Enter');
  await expect(lesson).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('#inspector')).toContainText('G2');
  await page.locator('#close-lesson').focus();
  await page.keyboard.press('Escape');
  await expect(page.locator('#inspector')).toBeHidden();
  await expect(lesson).toBeFocused();
  await expect(lesson).toHaveAttribute('aria-pressed', 'false');
  await schedule.focus();
  await page.keyboard.press('ArrowLeft');
  await expect(method).toBeFocused();
  await expect(page.getByRole('tabpanel')).toContainText('Тәуелсіз тексеру');
  await page.keyboard.press('Home');
  await expect(schedule).toBeFocused();
  await page.keyboard.press('End');
  await expect(method).toBeFocused();
  await page.getByRole('link', { name: 'Математикалық модель ↗' }).click();
  await expect(page).toHaveURL(/#model$/);
  await expect(page.locator('#section-navigation [aria-current]')).toHaveText('Математикалық модель');
  expect(errors).toEqual([]);
});

test('weekly timetable encodes difficulty and sums load without double-counting split groups', async ({ page }) => {
  await page.goto('/#overview');
  await page.selectOption('#dataset-select', 'revised');
  const days = page.locator('.timetable .day-load');
  await expect(days).toHaveCount(5);
  await expect(page.locator('.day-load.heat-0')).toHaveText(/Жұма\s*48 балл/);
  await expect(page.locator('.day-load.heat-0')).toHaveCSS('background-color', 'rgb(220, 231, 220)');
  await expect(page.locator('.day-load.heat-4')).toHaveCount(2);
  const difficulty = page.locator('.lesson.heat-4').first();
  await expect(difficulty).toContainText('L 11');
  await expect(difficulty).toHaveCSS('background-color', 'rgb(235, 205, 191)');
  await expect(difficulty).toHaveCSS('border-left-color', 'rgb(168, 79, 56)');
  await difficulty.click();
  await expect(difficulty).toHaveAttribute('aria-pressed', 'true');
  await expect(difficulty).toHaveCSS('background-color', 'rgb(43, 47, 47)');
  await expect(difficulty).toHaveCSS('color', 'rgb(242, 239, 228)');
  for (const classId of ['C05', 'C02']) {
    await page.selectOption('#overview-class', classId);
    const loads = await days.evaluateAll(headers => headers.map(header => {
      const day = header.dataset.day;
      const lessons = Array.from(document.querySelectorAll('.lesson[data-day="' + day + '"]'));
      const sum = lessons.reduce((total, lesson) => total + Number(lesson.querySelector('small b').textContent.slice(2)), 0);
      return [Number.parseInt(header.querySelector('small').textContent, 10), sum];
    }));
    for (const [displayed, sum] of loads) expect(displayed).toBe(sum);
  }
  await expect(page.locator('.timetable caption')).toContainText('C02');
  const onDownload = page.waitForEvent('download');
  await page.locator('#download-overview').click();
  const download = await onDownload;
  expect(download.suggestedFilename()).toBe('S6_303-C02-timetable.json');
  const exported = JSON.parse(await readFile(await download.path(), 'utf8'));
  expect(exported.length).toBeGreaterThan(0);
  expect(new Set(exported.map(lesson => lesson.class))).toEqual(new Set(['C02']));
});

test('printed timetable identifies the selected class and uses black ink on white', async ({ page }) => {
  await page.goto('/#overview');
  await page.selectOption('#overview-class', 'C02');
  const lesson = page.locator('.lesson').first();
  await lesson.click();
  await page.emulateMedia({ media: 'print' });

  const caption = page.locator('.timetable caption');
  await expect(caption).toContainText('C02');
  await expect(caption).toHaveCSS('position', 'static');
  await expect(lesson).toHaveCSS('color', 'rgb(0, 0, 0)');
  await expect(lesson).toHaveCSS('background-color', 'rgb(255, 255, 255)');
  await expect(page.locator('.heat-legend')).toBeHidden();
  await expect(page.locator('#inspector')).toBeHidden();
});

test('the available assistant fits in the header without covering search', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 900 });
  await page.route('**/api/assistant/status', route => route.fulfill({ json: { available: true } }));
  await page.goto('/#overview');

  const assistant = page.locator('#assistant-nav');
  await expect(assistant).toBeVisible();
  const search = page.locator('#open-command');
  const overlap = await search.evaluate(button => {
    const bounds = button.getBoundingClientRect();
    return [...document.querySelectorAll('#primary-nav a')].some(link => {
      const item = link.getBoundingClientRect();
      return item.left < bounds.right && item.right > bounds.left
        && item.top < bounds.bottom && item.bottom > bounds.top;
    });
  });
  expect(overlap).toBe(false);
  await search.click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await assistant.click();
  await expect(page.locator('#ai-panel')).toBeVisible();
});

test('command search finds current dataset runs and clears incompatible filters', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/#experiments');
  await page.selectOption('#dataset-select', 'revised');
  await page.selectOption('#filter-template', 'S24');
  await expect(page.locator('#run-count')).toHaveText('0 / 6');
  await page.keyboard.press('Control+k');
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.locator('#command-search')).toBeFocused();
  await page.locator('#command-search').fill('S6_202_CP-SAT_optimization');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(page.locator('#run-count')).toHaveText('6 / 6');
  await expect(page.locator('.selected-row')).toContainText('S6_202');
  await expect(page.locator('#inspector .objective')).toContainText('0.194393');
  await page.keyboard.press('Control+k');
  await page.locator('#command-search').fill('S24');
  await expect(page.locator('.command-result')).toHaveCount(0);
  await expect(page.locator('.command-empty')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  await page.selectOption('#dataset-select', 'published');
  await page.locator('#open-command').click();
  await page.locator('#command-search').fill('S24_303_SCIP_optimization');
  await expect(page.locator('.command-result')).toHaveCount(1);
  await expect(page.locator('.command-result')).toContainText('NO_SOLUTION');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(page.locator('.selected-row')).toContainText('S24_303');
  await expect(page.locator('#inspector')).toContainText('NO_SOLUTION');
  await page.keyboard.press('Control+k');
  await page.locator('#command-search').fill('timetable');
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/#timetable$/);
  await expect(page.locator('.workspace-sections [aria-current]')).toHaveText('Кестені зерттеу');
  await page.locator('#open-command').click();
  await page.keyboard.press('Escape');
  await expect(page.locator('#open-command')).toBeFocused();
  expect(errors).toEqual([]);
});

test('comparison bars display the measured ratio on a shared scale', async ({ page }) => {
  await page.goto('/#comparison');
  const metrics = await page.locator('.objective-comparison > div').evaluateAll(columns =>
    columns.map(column => ({
      value: Number(column.querySelector('strong').textContent),
      width: column.querySelector('.objective-bar').getBoundingClientRect().width,
      height: column.querySelector('.objective-bar').getBoundingClientRect().height,
      track: column.querySelector('.bar-track').getBoundingClientRect().width,
    })),
  );
  expect(metrics).toHaveLength(2);
  expect(metrics[0].height).toBeGreaterThanOrEqual(7);
  expect(metrics[1].height).toBeGreaterThanOrEqual(7);
  expect(metrics[0].width / metrics[0].track).toBeCloseTo(1, 2);
  expect(metrics[1].width / metrics[1].track).toBeCloseTo(metrics[1].value / metrics[0].value, 2);
});

test('the model renders the objective, constraints and analytical formulas as accessible math', async ({ page }) => {
  await page.goto('/#model');
  const objective = page.locator('.formula-main');
  await expect(objective.locator('.katex-html')).toBeVisible();
  await expect(objective.locator('math annotation')).toContainText('F(q)');
  await expect(page.locator('.model-table mfrac')).toHaveCount(3);
  await expect(page.locator('.model-equations math annotation').filter({ hasText: 'y^T_' })).toHaveCount(2);
  await expect(page.locator('.model-equations math annotation').filter({ hasText: 'mathrm{LB}' })).toHaveCount(1);
  await page.selectOption('#dataset-select', 'published');
  await expect(objective.locator('.katex-html')).toBeVisible();
  await expect(page.locator('.katex-error')).toHaveCount(0);
});
