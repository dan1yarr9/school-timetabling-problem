import {test,expect} from '@playwright/test';

async function noOverflow(page){expect(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth)).toBe(false);}

test('the weekly calendar leads and evidence stays one tab away',async({page})=>{
 await page.route('**/api/assistant/status',route=>route.fulfill({json:{available:false}}));
 await page.goto('/#overview');
 await page.selectOption('#dataset-select','revised');
 await expect(page.locator('h1')).toHaveText('Апталық сабақ кестесі');
 await expect(page.locator('nav a')).toHaveCount(8);
 await expect(page.locator('nav [aria-current="page"]')).toHaveText('Тәжірибелер');
 await expect(page.locator('#research-strip .small-label').first()).toContainText('Қосымша тәжірибелер');
 await expect(page.locator('.timetable .lesson')).toHaveCount(30);
 await expect(page.locator('.timetable')).toBeVisible();
 await expect(page.locator('#inspector')).toBeHidden();
 await expect(page.locator('.overview-evidence')).toBeHidden();
 await page.getByRole('tab',{name:'Нәтиже мен дәлел'}).click();
 await expect(page.locator('.overview-evidence')).toBeVisible();
 await expect(page.locator('.overview-evidence .measurement')).toHaveCount(4);
 for(const value of ['6','4 / 4','0.192986'])await expect(page.locator('.overview-evidence')).toContainText(value);
 await expect(page.locator('.research-finding')).toContainText('27.07%');
 await expect(page.locator('.objective-comparison')).toContainText('0.266547');
 await expect(page.locator('.representative')).toContainText('S6_303 / C05');
 await page.getByRole('link',{name:'6 нәтижені қарау →'}).click();
 await expect(page.locator('#runs-table thead th')).toHaveText(['Дана','Backend','Режим','F','Δ%','Күй','Уақыт, s','Деректер']);
 await expect(page.locator('#inspector')).not.toContainText('Айнымалылар');
 await page.locator('[data-inspect="S6_202_CP-SAT_optimization"]').first().click();
 await expect(page.locator('.selected-row')).toHaveCount(1);
 await expect(page.locator('#inspector .objective')).toContainText('0.194393');
 const technical=page.locator('#inspector details').filter({has:page.locator('summary', {hasText:'Техникалық деректер'})});
 await expect(technical.locator('.facts')).toBeHidden();
 await technical.locator('summary').click();
 await expect(technical).toContainText('27,720');
 await expect(technical).toContainText('Алғашқы шешім');
 await page.locator('[data-inspect="S6_101_CP-SAT_optimization"]').first().click();
 await page.locator('nav a[data-route="overview"]').click();
 await page.getByRole('link',{name:'6 нәтижені қарау →'}).click();
 await expect(page.locator('[data-view="experiments"] #inspector h2')).toHaveText('S6_101');
 await expect(page.locator('.selected-row')).toContainText('S6_101');
});

test('timetable selection and disclosure keep resources available by keyboard',async({page})=>{
 await page.goto('/#overview');await page.selectOption('#dataset-select','revised');
 await page.goto('/#timetable');
 await expect(page.locator('#inspector .facts:visible')).toHaveCount(0);
 await expect(page.locator('.timetable thead')).not.toContainText('K ');
 await expect(page.locator('.lesson').first()).toContainText('L 9');
 await expect(page.locator('.timetable tbody th').first()).toContainText('08:00');
 const lesson=page.locator('.lesson.split').first();await lesson.focus();await page.keyboard.press('Enter');
 await expect(lesson).toHaveAttribute('aria-pressed','true');
 await expect(page.locator('#inspector')).toContainText('Мұғалім');
 await expect(page.locator('#inspector')).toContainText('Кабинет');
 await expect(page.locator('#inspector')).toContainText('G2');
 await page.locator('#inspect-run').click();
 await expect(page.locator('#inspector .objective')).toBeVisible();
 await page.locator('.grid-details summary').click();
 await expect(page.locator('.grid-footer')).toContainText('0.195192');
 await page.keyboard.press('Tab');await page.locator('#download-timetable').focus();
 expect(await page.locator('#download-timetable').evaluate(el=>getComputedStyle(el).outlineStyle)).toBe('solid');
});

// Match browser zoom through its CSS viewport and physical pixel scale.
test('main screens retain hierarchy at desktop zoom and mobile widths',async({browser})=>{
 for(const zoom of [1,1.25,.5]){
  const page=await browser.newPage({viewport:{width:Math.round(1440/zoom),height:Math.round(1050/zoom)},deviceScaleFactor:zoom});
  for(const route of ['school','overview','timetable','experiments','comparison','live','model','inputs']){
   await page.goto('/#'+route);await expect(page.locator('h1')).toBeVisible();
   await test.step(`${route} at ${zoom*100}%`,async()=>await noOverflow(page));
   await page.screenshot({path:`test-results/ux-${route}-${zoom*100}.png`,fullPage:true});
  }
  await page.close();
 }
 const page=await browser.newPage();
 for(const width of [820,390]){
  await page.setViewportSize({width,height:1000});
  for(const route of ['school','overview','timetable','experiments','comparison','live','model','inputs']){
   await page.goto('/#'+route);await expect(page.locator('h1')).toBeVisible();await test.step(`${route} at width ${width}`,async()=>await noOverflow(page));
  }
 }
 await page.close();
});

function contrast(foreground,background){
 const luminance=value=>{
  const rgb=value.match(/[\d.]+/g).slice(0,3).map(Number).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;});
  return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2];
 };
 const a=luminance(foreground),b=luminance(background);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
}
test('primary, secondary, selected and semantic text meets AA contrast',async({page})=>{
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.goto('/#overview');
 const pairs=await page.evaluate(()=>{
  const selectors=['.calendar-heading h1','.calendar-source','nav a.active','.export-button','.status.valid','.day-load small','.grid-details summary','.lesson','.lesson small','.free'];
  return selectors.map(selector=>{
   const el=document.querySelector(selector),style=getComputedStyle(el);let node=el;
   while(node&&getComputedStyle(node).backgroundColor==='rgba(0, 0, 0, 0)')node=node.parentElement;
   return {selector,color:style.color,background:getComputedStyle(node).backgroundColor};
  });
 });
 for(const pair of pairs)expect(contrast(pair.color,pair.background),JSON.stringify(pair)).toBeGreaterThanOrEqual(4.5);
 await page.getByRole('tab',{name:'Апта кестесі'}).click();
 await page.locator('.lesson.split').first().click();
 const selected=await page.locator('.lesson.selected').evaluate(el=>({color:getComputedStyle(el).color,background:getComputedStyle(el).backgroundColor}));
 expect(contrast(selected.color,selected.background)).toBeGreaterThanOrEqual(4.5);
 await page.goto('/#timetable');await expect(page.locator('h1')).toHaveText('Апталық кесте');
 const warning=await page.locator('.status.feasible').first().evaluate(el=>{
  let surface=el;
  while(surface.parentElement&&getComputedStyle(surface).backgroundColor==='rgba(0, 0, 0, 0)')surface=surface.parentElement;
  return {color:getComputedStyle(el).color,background:getComputedStyle(surface).backgroundColor};
 });
 expect(contrast(warning.color,warning.background)).toBeGreaterThanOrEqual(4.5);
});
