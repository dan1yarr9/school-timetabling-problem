import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';

const summary = JSON.parse(await readFile(new URL('../../public/school-pilot/summary.json', import.meta.url), 'utf-8'));
const paper = JSON.parse(await readFile(new URL('../../public/paper-index.json', import.meta.url), 'utf-8'));
const pageOf = (id) => [...paper.sections, ...paper.anchors].find((entry) => entry.id === id).page;

test('the school pilot leads with the main result and its optimality certificate', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: 'Мектеп кестесін оңтайландыру' })).toBeVisible();
  await expect(page.locator('[data-route=school]')).toHaveAttribute('aria-current', 'page');
  const key = page.locator('.school-key-results');
  for (const [value, label] of [
    ['197', 'Сақталған сабақ орны'], ['18,72%', 'F көрсеткішінің төмендеуі'],
    ['47 → 23', 'Күрделі сабақтар жұбы'], ['OPTIMAL', 'CP-SAT мәртебесі'],
  ]) {
    await expect(key.locator('div', { hasText: label }).locator('dd')).toHaveText(value);
  }
  const certificate = page.locator('.school-certificate');
  await expect(certificate).toContainText(/Objective\s*=\s*Best bound\s*=\s*166\s937\s860/);
  await expect(certificate).toContainText('толық мектеп кестесінің оңтайлылығын');
  await expect(page.locator('.school-metrics')).toContainText('0,205616');
  await expect(page.locator('.school-metrics')).toContainText('93,21%');
  await expect(certificate.locator('a[data-paper-ref]')).toHaveAttribute('href', `/paper.pdf#page=${pageOf('optimality-certificate')}`);
  expect(errors).toEqual([]);
});

test('11 «Б» is shown first with both timetables, the changes and the trade-off', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#school-class')).toHaveValue('11б');
  await expect(page.locator('.school-class-heading')).toContainText('Ең үлкен салыстырмалы төмендеу');
  const before = page.locator('.school-grid[data-stage=before]');
  const after = page.locator('.school-grid[data-stage=after]');
  await expect(before.locator('h3')).toHaveText('Бастапқы кесте');
  await expect(after.locator('h3')).toHaveText('Оңтайландырылған кесте');
  for (const grid of [before, after]) {
    await expect(grid.locator('tbody tr')).toHaveCount(7);
    await expect(grid.locator('thead th')).toHaveCount(6);
    await expect(grid.locator('[data-changed]')).toHaveCount(16);
    await expect(grid.locator('[data-empty]')).toHaveCount(4);
  }
  await expect(before.locator('tbody tr').first().locator('td').first()).toContainText('Тарих');
  await expect(after.locator('tbody tr').first().locator('td').first()).toContainText('Биология');
  await expect(after.locator('tbody tr').nth(6).locator('td').nth(1)).toContainText('Химия');
  const values = page.locator('.school-class-values');
  await expect(values.locator('[data-metric=F]')).toContainText('0,261525 → 0,184700');
  await expect(values.locator('[data-metric=F]')).toContainText('−29,38%');
  await expect(values.locator('[data-metric=Z]')).toContainText('10 → 3');
  await expect(values.locator('[data-metric=Z]')).toContainText('−70%');
  await expect(values.locator('[data-metric=D_K]')).toContainText('26,48 → 13,44');
  await expect(values.locator('[data-metric=B]')).toContainText('214 → 228');
  await expect(values.locator('[data-metric=B]')).toContainText('+6,54%');
  await expect(page.locator('.school-tradeoff')).toContainText('B өсті');
  await expect(page.locator('.school-legend')).toContainText('Пәні өзгерген орын');
  await expect(page.locator('.school-controls a[data-paper-ref]')).toHaveAttribute('href', `/paper.pdf#page=${pageOf('2.3')}`);
});

test('the class switcher updates timetables, metrics and explanations for all six classes', async ({ page }) => {
  await page.goto('/');
  const after = page.locator('.school-grid[data-stage=after]');
  let changed = 0;
  for (const classId of summary.classes) {
    await page.selectOption('#school-class', classId);
    const expected = summary.classDerived[classId];
    await expect(after.locator('[data-changed]')).toHaveCount(expected.changed_slots.length);
    await expect(page.locator('.school-class-values [data-metric=F]')).toContainText(expected.display.after.F.replace('.', ','));
    changed += expected.changed_slots.length;
  }
  expect(changed).toBe(summary.changedSlots);
  await page.selectOption('#school-class', '11в');
  await expect(after.locator('[data-pinned]')).toHaveCount(summary.featuredSlots.length);
  await page.locator('[data-select-class="10а"]').click();
  await expect(page.locator('#school-class')).toHaveValue('10а');
  await expect(page.locator('.school-class-metrics tr[aria-current]')).toContainText('10 «А»');
  await expect(page.locator('.school-class-metrics tbody tr')).toHaveCount(6);
  await expect(page.locator('.school-best-row')).toContainText('11 «Б»');
});

test('supplementary experiments stay separate and evidence files download', async ({ page }) => {
  await page.goto('/');
  const supplementary = page.locator('.school-supplementary');
  await expect(supplementary).toContainText('Қосымша тәжірибелер');
  for (const value of ['36', '22 VALID', '17/18', 'SCIP VALID: 5/18', '30,41%', '0,192574']) {
    await expect(supplementary).toContainText(value);
  }
  await expect(page.locator('.school-key-results')).not.toContainText('30,41');
  await expect(page.locator('.school-verification')).toContainText('verify_research_claims.py');
  await page.locator('.school-details summary').first().click();
  await expect(page.locator('.school-details').first().locator('tbody tr')).toHaveCount(32);
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Бастапқы кесте', exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe('original_grid.csv');
  const original = await readFile(await download.path(), 'utf-8');
  expect(original.trim().split(/\r?\n/)).toHaveLength(36);
  const pdf = await page.request.get('/paper.pdf');
  expect(pdf.ok()).toBeTruthy();
  await supplementary.getByRole('link', { name: /Қосымша тәжірибелерді ашу/ }).click();
  await expect(page.locator('#overview-class')).toHaveValue('C05');
  await expect(page.locator('#dataset-select')).toHaveValue('published');
  await page.locator('[data-route=school]').click();
  await expect(page.locator('#school-class')).toHaveValue('11б');
});

for (const [width, height] of [[1366, 768], [1440, 900], [1920, 1080]]) {
  test(`laptop and desktop layout at ${width}×${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto('/');
    await expect(page.locator('.school-grid')).toHaveCount(2);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
    const [left, right] = await page.locator('.school-grid').evaluateAll((grids) => grids.map((grid) => grid.getBoundingClientRect()));
    expect(Math.abs(left.top - right.top)).toBeLessThan(2);
    expect(left.right).toBeLessThanOrEqual(right.left);
    const clipped = await page.locator('.school-page table').evaluateAll((tables) =>
      tables.filter((table) => table.closest('details:not([open])') === null)
        .some((table) => table.scrollWidth > table.parentElement.clientWidth + 1));
    expect(clipped).toBe(false);
  });
}

test('school evidence errors allow the supplementary experiments to open', async ({ page }) => {
  await page.route('**/school-pilot/summary.json', (route) => route.fulfill({ status: 404 }));
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('Мектеп кестесі жүктелмеді');
  await page.getByRole('alert').getByRole('link', { name: 'Қосымша тәжірибелер', exact: true }).click();
  await expect(page.locator('.timetable')).toBeVisible();
});
