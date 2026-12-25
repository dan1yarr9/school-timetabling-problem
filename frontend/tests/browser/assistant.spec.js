import { test, expect } from '@playwright/test';
import fs from 'node:fs';

async function status(page, available = true) {
  await page.route('**/api/assistant/status', (route) =>
    route.fulfill({ json: {
      available: typeof available === 'function' ? available() : available,
      model: 'gemini-4-hydrogen',
    } }),
  );
}
function reply(body, extra = {}) {
  return {
    answer:
      'Бұл нәтиже жүктемені теңестіруді түсіндіреді. F = 0.192986. Жаһандық оптимум дәлелденбеген.',
    source: {
      dataset: body.dataset,
      run_id: body.run_id,
      class_id: body.class_id,
      live_id: body.live_id,
    },
    proposal: null,
    ...extra,
  };
}

test('unavailable AI leaves datasets and normal solver controls usable', async ({
  page,
}) => {
  await status(page, false);
  await page.goto('/#assistant');
  await expect(page).toHaveURL(/#school$/);
  await expect(page.locator('a[href="#assistant"], #ai-panel')).toHaveCount(0);
  await page.keyboard.press('Control+k');
  await page.locator('#command-search').fill('assistant');
  await expect(page.locator('.command-empty')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.locator('[data-route=overview]').click();
  await page.selectOption('#dataset-select', 'published');
  await expect(page.locator('.research-finding')).toContainText('30.41%');
  await page.locator('nav a[data-route="live"]').click();
  await expect(page.locator('#start-run')).toBeEnabled();
});

test('pending probe keeps the schedule usable and adds AI after confirmation', async ({ page }) => {
  let confirm;
  const pending = new Promise(resolve => { confirm = resolve; });
  await page.route('**/api/assistant/status', async route => {
    await pending;
    await route.fulfill({ json: { available: true } });
  });
  await page.goto('/#overview');
  await expect(page.locator('.timetable')).toBeVisible();
  await expect(page.locator('a[href="#assistant"], #ai-panel')).toHaveCount(0);
  await page.selectOption('#overview-class', 'C02');
  confirm();
  await page.locator('.ask-assistant').click();
  await expect(page.locator('#assistant-nav')).toHaveAttribute('aria-current', 'page');
  await expect(page.locator('main #ai-context')).toContainText('C02');
  await page.locator('#ai-back').click();
  await expect(page.locator('#overview-class')).toHaveValue('C02');
});

test('Kazakh explanations use selected context and escape generated HTML', async ({
  page,
}) => {
  const requests = [];
  await status(page);
  await page.route('**/api/assistant/chat', async (route) => {
    const body = route.request().postDataJSON();
    requests.push(body);
    await route.fulfill({
      json: reply(body, {
        answer:
          'Нәтиже VALID. <img src=x onerror="window.aiInjected=true"> F = 0.192986.',
      }),
    });
  });
  await page.goto('/#overview');
  await page.selectOption('#dataset-select', 'revised');
  await page.locator('#assistant-nav').click();
  await expect(page.locator('#ai-context')).toContainText('Revised P1');
  await page.locator('[data-question]').first().click();
  await expect(page.locator('.from-ai')).toContainText('Нәтиже VALID.');
  expect(requests[0].dataset).toBe('revised');
  expect(requests[0].run_id).toBe('S6_303_CP-SAT_optimization');
  expect(requests[0].history).toEqual([]);
  expect(requests[0]).not.toHaveProperty('F');
  await expect(page.locator('#ai-messages img')).toHaveCount(0);
  expect(await page.evaluate(() => window.aiInjected)).toBeUndefined();
  await page.locator('#ai-input').fill('D нені білдіреді?');
  await page.locator('#ai-send').click();
  await expect(page.locator('.from-ai')).toHaveCount(2);
  expect(requests[1].history.map((m) => m.role)).toEqual(['user', 'model']);
  await page.selectOption('#dataset-select', 'published');
  await expect(page.locator('#ai-messages')).toBeEmpty();
  await expect(page.locator('#ai-context')).toContainText(
    'Жарияланған benchmark',
  );
  await page.locator('[data-question]').first().click();
  await expect(page.locator('.from-ai')).toHaveCount(1);
  expect(requests[2].dataset).toBe('published');
  expect(requests[2].history).toEqual([]);
  await page.screenshot({
    path: 'test-results/assistant-desktop.png',
    fullPage: true,
  });
});

for (const failure of ['503', 'network']) {
  test(`AI ${failure} removes the section and supports automatic recovery`, async ({
    page,
  }) => {
    let available = true;
    await page.clock.install();
    await status(page, () => available);
    await page.route('**/api/assistant/chat', (route) =>
      failure === '503'
        ? route.fulfill({ status: 503, json: { available: false } })
        : route.abort('internetdisconnected'),
    );
    await page.goto('/#timetable');
    await page.locator('#assistant-nav').click();
    await page.locator('#ai-input').fill('Benchmark нәтижесін түсіндір');
    available = false;
    await page.locator('#ai-send').click();
    await expect(page).toHaveURL(/#timetable$/);
    await expect(page.locator('.timetable')).toBeVisible();
    await expect(page.locator('a[href="#assistant"], #ai-panel')).toHaveCount(0);
    available = true;
    await page.clock.fastForward(30000);
    await page.locator('#assistant-nav').click();
    await expect(page.locator('#ai-input')).toHaveValue('Benchmark нәтижесін түсіндір');
  });
}

test('offline removes the open chat immediately and reconnect restores navigation', async ({
  page,
  context,
}) => {
  await status(page);
  await page.goto('/#overview');
  await page.locator('#assistant-nav').click();
  await page.locator('#ai-input').fill('Менің сұрағым');
  await context.setOffline(true);
  await expect(page).toHaveURL(/#overview$/);
  await expect(page.locator('a[href="#assistant"], #ai-panel')).toHaveCount(0);
  await context.setOffline(false);
  await page.locator('#assistant-nav').click();
  await expect(page.locator('#ai-input')).toHaveValue('Менің сұрағым');
});

test('AI proposes parameters and only a user click invokes the solver API', async ({
  page,
}) => {
  const starts = [];
  const chats = [];
  const evidence = JSON.parse(
    fs.readFileSync(new URL('../../public/revised.json', import.meta.url)),
  );
  const id = 'assistant-browser-qa';
  const run = {
    id,
    preset: 'A',
    instance: 'S6_202',
    backend: 'CP-SAT',
    mode: 'optimization',
    seed: 17,
    workers: 4,
    published: 'S6_202_CP-SAT_optimization',
    time_limit: 60,
    state: 'COMPLETED',
    stage: 'result',
    elapsed: 0,
    created: Date.now() / 1000,
    latest: { validation_status: 'VALID' },
    artifacts: [],
    dataset: 'revised',
    start_at_first_period: true,
  };
  await status(page);
  await page.route('**/api/assistant/chat', (route) => {
    chats.push(route.request().postDataJSON());
    return route.fulfill({
      json: reply(route.request().postDataJSON(), {
        proposal: {
          preset: 'A',
          time_limit: 60,
          instance: 'S6_202',
          backend: 'CP-SAT',
        },
      }),
    });
  });
  await page.route('**/api/runs', (route) => {
    if (route.request().method() === 'POST') {
      starts.push(route.request().postDataJSON());
      return route.fulfill({ status: 201, json: run });
    }
    return route.fulfill({ json: [] });
  });
  await page.route(`**/api/runs/${id}`, (route) =>
    route.fulfill({ json: run }),
  );
  await page.route(`**/api/runs/${id}/result`, (route) =>
    route.fulfill({
      json: {
        result: evidence.runs.find((r) => r.run_id === run.published),
        timetable: evidence.timetables[run.published],
      },
    }),
  );
  await page.route(`**/api/runs/${id}/events`, (route) =>
    route.fulfill({
      contentType: 'text/event-stream',
      body: 'id: 1\ndata: {"id":1,"type":"RESULT","elapsed":0,"stage":"result","state":"COMPLETED","terminal":true,"message":"QA"}\n\n',
    }),
  );
  await page.goto('/#overview');
  await page.locator('#assistant-nav').click();
  await page.locator('[data-question]').last().click();
  await expect(page.locator('.ai-run')).toBeVisible();
  expect(starts).toEqual([]);
  await page.locator('.ai-run').click();
  await expect(page).toHaveURL(/#live$/);
  await expect(page.locator('.policy-config')).toContainText(
    'P1 policy: enabled',
  );
  expect(starts).toEqual([{ preset: 'A', time_limit: 60 }]);
  await page.locator('#open-live-timetable').click();
  await expect(page).toHaveURL(/#timetable$/);
  await page.locator('#assistant-nav').click();
  await expect(page.locator('#ai-context')).toContainText('Live run · P1');
  await page.locator('#ai-back').click();
  await page.locator('nav a[data-route="comparison"]').click();
  await page.locator('#compare-grids').check();
  await page.locator('.synchronized-grids section').first().locator('.lesson').first().click();
  await page.locator('#assistant-nav').click();
  await expect(page.locator('#ai-context')).not.toContainText('Live run');
  await page.locator('[data-question]').first().click();
  await expect.poll(() => chats.length).toBe(2);
  expect(chats[1]).not.toHaveProperty('live_id');
  expect(chats[1].run_id).toBe('S6_202_CP-SAT_baseline');
});

test('mobile assistant fits the viewport width and returns to the schedule', async ({
  page,
}) => {
  await status(page);
  await page.setViewportSize({ width: 375, height: 667 });
  await page.goto('/#overview');
  await page.locator('#assistant-nav').click();
  await expect(page.locator('#ai-input')).toBeVisible();
  const box = await page.locator('#ai-panel').boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(375);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(375);
  await page.screenshot({
    path: 'test-results/assistant-mobile.png',
    fullPage: true,
  });
  await page.locator('#ai-back').click();
  await expect(page.locator('#ai-panel')).toHaveCount(0);
  await expect(page.locator('.timetable')).toBeVisible();
});
