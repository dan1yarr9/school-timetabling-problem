import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';

test('the school pilot leads with the six actual classes, archived comparisons and evidence', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Мектептің сабақ кестесі' })).toBeVisible();
  await expect(page.locator('[data-route=school]')).toHaveAttribute('aria-current', 'page');
  await expect(page.locator('.school-metrics')).toContainText(/0[.,]205616/);
  await expect(page.locator('.school-class-metrics tbody tr')).toHaveCount(6);
  await expect(page.locator('#school-class option')).toHaveCount(6);
  const grid = page.locator('.school-schedule-table');
  await expect(grid.locator('[data-pinned]')).toHaveCount(4);
  await expect(grid.locator('tr').nth(1).locator('td').nth(2)).toContainText('Информатика');
  let moved = 0;
  for (const classId of ['10а', '10б', '10в', '11а', '11б', '11в']) {
    await page.selectOption('#school-class', classId);
    moved += await grid.locator('.school-changed').count();
  }
  expect(moved).toBe(98);
  await page.getByText('Бастапқы', { exact: true }).click();
  await expect(grid.locator('.school-changed')).toHaveCount(0);
  await expect(grid.locator('tr').nth(1).locator('td').first()).toHaveText('БӘД');
  await page.getByText('Оңтайландырылған', { exact: true }).click();
  await expect(grid.locator('tr').nth(1).locator('td').first()).toHaveText('БӘД');

  await expect(page.locator('.school-verification')).toContainText('166937860');
  await page.locator('.school-details summary').first().click();
  await expect(page.locator('.school-details').first().locator('tbody tr')).toHaveCount(32);
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('link', { name: 'Бастапқы кесте', exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe('original_grid.csv');
  const original = await readFile(await download.path(), 'utf-8');
  expect(original.trim().split(/\r?\n/)).toHaveLength(36);

  await page.locator('[data-route=overview]').click();
  await expect(page.locator('#overview-class')).toHaveValue('C05');
  await expect(page.locator('.timetable .lesson')).toHaveCount(30);
  await page.locator('[data-route=school]').click();
  await expect(page.locator('#school-class')).toHaveValue('11в');
  expect(errors).toEqual([]);
});

test('school evidence errors allow the synthetic overview to open', async ({ page }) => {
  await page.route('**/school-pilot/summary.json', route => route.fulfill({ status: 404 }));
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('Мектеп кестесі жүктелмеді');
  await page.getByRole('link', { name: 'Синтетикалық тәжірибелер', exact: true }).click();
  await expect(page.locator('.timetable')).toBeVisible();
});
