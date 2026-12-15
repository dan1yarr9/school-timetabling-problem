import {test,expect} from '@playwright/test';
import fs from 'node:fs';
const bundle=JSON.parse(fs.readFileSync(new URL('../../public/revised.json',import.meta.url)));
const errors=[];
test.beforeEach(async({page})=>{
 page.on('pageerror',e=>errors.push(e.message));
 page.on('console',m=>{if(m.type()==='error'&&!m.text().includes('404'))errors.push(m.text());});
 await page.goto('/#timetable');await page.selectOption('#dataset-select','published');await expect(page.locator('.timetable')).toBeVisible();
});
test.afterEach(()=>{expect(errors.splice(0)).toEqual([]);});

test('published C05 slots, split inspector, measurements and paper',async({page,request})=>{
 await expect(page.locator('#research-strip')).toBeHidden();
 await expect(page.locator('#inspector .facts:visible')).toHaveCount(0);
 await expect(page.locator('.timetable .lesson')).toHaveCount(30);
 await expect(page.locator('.timetable tbody tr').first().locator('td').first()).toHaveClass('free');
 await expect(page.locator('.timetable tbody tr').last().locator('td').first()).toContainText('Физика');
 await page.locator('.lesson[data-day="D1"][data-period="P2"]').click();
 await expect(page.locator('#inspector')).toContainText('Шет тілі');
 await expect(page.locator('#inspector')).toContainText('G1');
 await expect(page.locator('#inspector')).toContainText('G2');
 await expect(page.locator('#inspector')).toContainText('Мұғалім');
 const paper=await request.get('/paper.pdf');expect(paper.ok()).toBeTruthy();expect((await paper.body()).equals(fs.readFileSync(new URL('../../../docs/final paper.pdf',import.meta.url)))).toBe(true);
 await page.screenshot({path:'test-results/timetable-desktop.png',fullPage:true});
});

test('navigation, benchmark filters, missing outcomes and aligned comparison',async({page})=>{
 await page.locator('nav a[data-route="overview"]').click();await page.getByRole('tab',{name:'Нәтиже мен дәлел'}).click();
 await page.getByRole('link',{name:'36 нәтижені қарау →'}).click();
 await expect(page.locator('#run-count')).toHaveText('36 / 36');
 await page.selectOption('#filter-template','S24');await page.selectOption('#filter-backend','SCIP');
 await expect(page.locator('#run-count')).toHaveText('6 / 36');
 await expect(page.locator('#runs-table tbody')).toContainText('NO_SOLUTION');
 await page.locator('#reset-filters').click();await page.locator('[data-sort="F"]').click();
 await expect(page.locator('#runs-table tbody tr').first()).toContainText('0.192574');
 await page.locator('nav a[data-route="comparison"]').click();
 await expect(page.locator('.pair-heading')).toContainText('29.10%');
 await expect(page.locator('.objective-comparison')).toContainText('0.271608');
 await page.locator('#compare-grids').check();await expect(page.locator('.synchronized-grids .timetable')).toHaveCount(2);
 await page.selectOption('#pair-instance','S24_303');await expect(page.locator('.empty')).toContainText('Кесте алынбады');
 for(const route of ['model','timetable','live']){
  await page.locator(`nav a[data-route="${route}"]`).click();await expect(page.locator('h1')).toBeVisible();
 }
 await expect(page.locator('input[name="limit"][value="60"]')).toBeChecked();
 await page.locator('input[name="limit"][value="600"]').check();await expect(page.locator('input[name="limit"][value="600"]')).toBeChecked();
});

test('tablet and mobile preserve timetable scrolling and usable inspector',async({page})=>{
 for(const viewport of [{width:820,height:1100},{width:390,height:844}]){
  await page.setViewportSize(viewport);
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);expect(overflow).toBe(false);
  const grid=page.locator('.grid-scroll');expect(await grid.evaluate(el=>el.scrollWidth>=el.clientWidth)).toBe(true);
  await page.locator('.lesson[data-day="D1"][data-period="P2"]').click();await expect(page.locator('#inspector')).toContainText('G2');
 }
 await page.screenshot({path:'test-results/timetable-mobile.png',fullPage:true});
});

for(const preset of ['A','B'])test(`real 60-second ${preset==='A'?'CP-SAT':'SCIP'} run streams and validates`,async({page,request})=>{
 await page.locator('nav a[data-route="live"]').click();await page.selectOption('#live-preset',preset);
 const stream=page.waitForResponse(r=>r.url().endsWith('/events')&&r.headers()['content-type']?.includes('text/event-stream'));
 const started=page.waitForResponse(r=>r.url().endsWith('/api/runs')&&r.request().method()==='POST');
 await page.locator('#start-run').click();
 const record=await (await started).json();expect(record.time_limit).toBe(60);expect(record.instance).toBe(preset==='A'?'S6_202':'S6_101');
 await stream;
 await expect(page.locator('#event-ledger')).toContainText('MODEL',{timeout:15000});
 await expect(page.locator('.pipeline .current')).toContainText('solver',{timeout:15000});
 // The server remains responsive while the real solver is searching.
 expect((await request.get('/api/presets')).ok()).toBeTruthy();
 await page.locator('#pause-scroll').click();await expect(page.locator('#pause-scroll')).toHaveAttribute('aria-pressed','true');
 await page.locator('#pause-scroll').click();
 await expect(page.locator('#event-ledger')).toContainText('RESULT',{timeout:90000});
 const metadata=await (await request.get(`/api/runs/${record.id}`)).json();
 const result=await (await request.get(`/api/runs/${record.id}/result`)).json();
 expect(['COMPLETED','NO_SOLUTION']).toContain(metadata.state);
 if(preset==='A')expect(metadata.state).toBe('COMPLETED');
 expect(result.result.validation_status).toBe(metadata.state==='COMPLETED'?'VALID':'NO_SOLUTION');
 if(result.timetable)expect(result.timetable.lessons.length).toBe(210);
 const eventResponse=await request.get(`/api/runs/${record.id}/artifacts/events.jsonl`);
 const retained=(await eventResponse.text()).trim().split('\n').map(line=>JSON.parse(line));
 if(result.timetable)expect(retained.some(e=>e.type==='INCUMBENT')).toBeTruthy();
 expect(retained.some(e=>e.type==='BOUND')).toBeTruthy();
 expect(retained.some(e=>e.type==='VALIDATION'&&e.validation_status===result.result.validation_status)).toBeTruthy();
 const benchmark=bundle.runs.find(r=>r.run_id===record.published);
 expect(record.start_at_first_period).toBe(true);
 expect(result.result.input_hash).toBe(benchmark.input_hash);
 if(result.timetable){for(const c of ['C01','C02','C03','C04','C05','C06'])for(const d of ['D1','D2','D3','D4','D5'])expect(result.timetable.lessons.some(r=>r.class===c&&r.day===d&&r.period==='P1')).toBe(true);}
 fs.writeFileSync(`test-results/live-${preset}-result.json`,JSON.stringify({metadata,result:result.result,event_count:retained.length},null,2));
 if(!result.timetable){await expect(page.locator('#validated-result')).toBeEmpty();await expect(page.locator('#inspector')).toContainText('NO_SOLUTION');return;}
 await expect(page.locator('#validated-result')).toContainText('VALID');
 await page.screenshot({path:`test-results/live-${preset}-desktop.png`,fullPage:true});
 await page.locator('#open-live-timetable').click();await expect(page.locator('.controls .source-label')).toContainText('live run · 60 s');
 await expect(page.locator('.timetable .lesson')).toHaveCount(30);
});

test('duplicate prevention, navigation during run, cancellation and artifacts',async({page,request})=>{
 await page.locator('nav a[data-route="live"]').click();
 const started=page.waitForResponse(r=>r.url().endsWith('/api/runs')&&r.request().method()==='POST');
 await page.locator('#start-run').click();const run=await (await started).json();
 await expect(page.locator('#start-run')).toBeDisabled();
 const duplicate=await request.post('/api/runs',{data:{preset:'B',time_limit:60}});expect(duplicate.status()).toBe(409);
 await page.locator('nav a[data-route="timetable"]').click();await expect(page.locator('.timetable')).toBeVisible();
 await page.locator('nav a[data-route="live"]').click();await page.locator('#cancel-run').click();
 await expect.poll(async()=> (await (await request.get(`/api/runs/${run.id}`)).json()).state,{timeout:10000}).toBe('CANCELLED');
 await expect(page.locator('#inspector')).toContainText('Тоқтатылды');
 await page.locator('#inspector summary').filter({hasText:'Сақталған файлдар'}).click();await expect(page.locator('.artifact-list')).toContainText('events.jsonl');
 expect((await request.get(`/api/runs/${run.id}/result`)).status()).toBe(404);
});

// Explicit full-budget verification; excluded from routine browser QA.
test('full 600-second SCIP reproduction validates through browser SSE',async({page,request})=>{
 const fullRepro = process.env.TIMETABLE_FULL_REPRO ?? process.env.SCTP_FULL_REPRO;
 test.skip(fullRepro!=='1','Set TIMETABLE_FULL_REPRO=1 for the full solver budget');
 test.setTimeout(710000);
 await page.locator('nav a[data-route="live"]').click();
 await page.selectOption('#live-preset','B');
 await page.locator('input[name="limit"][value="600"]').check();
 const started=page.waitForResponse(r=>r.url().endsWith('/api/runs')&&r.request().method()==='POST');
 await page.locator('#start-run').click();const record=await (await started).json();
 expect(record.time_limit).toBe(600);
 await expect(page.locator('#event-ledger')).toContainText('MODEL',{timeout:15000});
 await expect(page.locator('.pipeline .current')).toContainText('solver',{timeout:15000});
 await expect(page.locator('#event-ledger')).toContainText('RESULT',{timeout:680000});
 const metadata=await (await request.get(`/api/runs/${record.id}`)).json();
 const result=await (await request.get(`/api/runs/${record.id}/result`)).json();
 expect(metadata.state).toBe('COMPLETED');expect(result.result.validation_status).toBe('VALID');
 const eventResponse=await request.get(`/api/runs/${record.id}/artifacts/events.jsonl`);
 const retained=(await eventResponse.text()).trim().split('\n').map(line=>JSON.parse(line));
 expect(retained.some(e=>e.type==='INCUMBENT')).toBeTruthy();
 expect(retained.some(e=>e.type==='BOUND')).toBeTruthy();
 expect(retained.some(e=>e.type==='VALIDATION'&&e.validation_status==='VALID')).toBeTruthy();
 expect(result.result.first_solution_time).toBeNull();
 expect(result.timetable.lessons.length).toBe(210);
 fs.writeFileSync('test-results/live-B-full-result.json',JSON.stringify({metadata,result:result.result,event_count:retained.length},null,2));
 await page.screenshot({path:'test-results/live-B-full-desktop.png',fullPage:true});
 await page.locator('#open-live-timetable').click();await expect(page.locator('.controls .source-label')).toContainText('live run · 600 s');
 await expect(page.locator('.timetable .lesson')).toHaveCount(30);
});

test('saved live history replays events, copies logs and supports keyboard controls',async({page,context,request})=>{
 const history=await (await request.get('/api/runs')).json();
 const completed=history.find(run=>run.state==='COMPLETED');
 test.skip(!completed,'A saved VALID live result is required');
 await page.locator('nav a[data-route="live"]').click();
 await page.locator(`[data-history="${completed.id}"]`).click();
 await expect(page.locator('#validated-result')).toContainText('VALID');
 await expect(page.locator('#event-ledger')).toContainText('RESULT');
 await page.selectOption('#event-filter','MODEL');
 await expect(page.locator('#event-ledger .event-row')).toHaveCount(1);
 await expect(page.locator('#event-ledger')).toContainText('27,720');
 await page.selectOption('#event-filter','');
 await context.grantPermissions(['clipboard-read','clipboard-write']);
 await page.locator('#copy-log').click();
 expect(await page.evaluate(()=>navigator.clipboard.readText())).toContain('VALIDATION');
 await page.locator('#pause-scroll').focus();await page.keyboard.press('Enter');
 await expect(page.locator('#pause-scroll')).toHaveAttribute('aria-pressed','true');
 await page.keyboard.press('Enter');await expect(page.locator('#pause-scroll')).toHaveAttribute('aria-pressed','false');
 await page.locator('#open-live-timetable').click();
 const lesson=page.locator('.lesson').first();await lesson.focus();await page.keyboard.press('Enter');
 await expect(page.locator('#inspector')).toContainText('ТАҢДАЛҒАН САБАҚ');
 await expect(lesson).toHaveAttribute('aria-pressed','true');
});

test('closing the run page terminates its solver process',async({page,request})=>{
 await page.locator('nav a[data-route="live"]').click();
 const started=page.waitForResponse(r=>r.url().endsWith('/api/runs')&&r.request().method()==='POST');
 await page.locator('#start-run').click();const run=await (await started).json();
 await page.close();
 await expect.poll(async()=> (await (await request.get(`/api/runs/${run.id}`)).json()).state,{timeout:20000}).toBe('CANCELLED');
 expect((await request.get(`/api/runs/${run.id}/result`)).status()).toBe(404);
});
