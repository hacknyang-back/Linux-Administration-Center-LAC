const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const out = process.argv[2];
if (out) fs.mkdirSync(out, {recursive:true});
const url = id => pathToFileURL(path.resolve(__dirname,'..', id + '.html')).href;
const lessons = [
  ['routes','R', ['장치 나','장치 가','장치 다','후보 없음']],
  ['names','H', ['주소 가','주소 나','주소 가','응답 미확인']],
  ['logs','J', ['경고 1건','조건에서 제외','판단 보류','출처 다름']],
  ['incident','C',['B 지지','A 지지','B 반박','비교 중단']]
];

async function run(browser) {
  const ctx = await browser.newContext({offline:true, viewport:{width:1366,height:768}});
  const errors = [];
  ctx.on('page', p => {
    p.on('pageerror', e => errors.push(e.message));
    p.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  });
  await ctx.route('**/*', r => {
    if (r.request().url().startsWith('file:')) return r.continue();
    errors.push(r.request().url());
    return r.abort();
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(4500);
  const get = id => page.locator('#' + id);
  const see = async (id,re) => assert.match(await get(id).innerText(), re);
  const shot = async name => {
    const ids = await page.locator('[id]').evaluateAll(els => els.map(el=>el.id));
    assert.equal(ids.length,new Set(ids).size);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),name);
    if (out) await page.screenshot({path:path.join(out,name+'.png'),fullPage:true});
  };
  const go = id => page.click('nav [data-open=' + id + ']');
  const stored = () => page.evaluate(()=>Object.fromEntries(Object.entries(localStorage)));
  const records = {};
  for (const name of ['rules','storage-rules','permission-rules','process-rules','network-rules']) {
    const r = require('../'+name+'.js');
    const seen = r.bank.slice(0,3).map(q=>q.id);
    records[r.lesson+'.v1'] = JSON.stringify({...r.initial(),seen,passed:seen[1]});
  }
  await page.goto(url('index'));
  await page.evaluate(data=>{for(const [k,v] of Object.entries(data))localStorage.setItem(k,v);},records);
  for (const [name,prefix,expected] of lessons) {
    const r = require('../'+name+'.js');
    const key = r.lesson + '.v1';
    await page.goto(url('index'));
    await Promise.all([page.waitForURL(url(name)), page.click('footer a[href="'+name+'.html"]')]);
    await page.waitForLoadState();
    await see('progress',/미완료/);
    await shot(name+'-start');
    const opened = ctx.waitForEvent('page');
    await page.click('a[href="teacher.html#'+name+'"]');
    const teacher = await opened;
    await teacher.waitForLoadState();
    assert(await teacher.locator('#'+name).isVisible());
    await teacher.close();
    await page.click('#start [data-open=mine]');
    await see('required',/예상/);
    for(const k of ['Space','Tab','Enter']) await page.keyboard.press(k);
    assert(await get('mine').isVisible());
    const row = r.rows[0], [a,b] = Object.keys(row.values);
    await get('observationScope').selectOption('same');
    await get(row.id+'Cli').selectOption(a);
    await get(row.id+'Gui').selectOption(b);
    await see('pairs',/입력 차이/);
    await get(row.id+'Gui').selectOption(a);
    await see('pairs',/일치함/);
    await get('observationScope').selectOption('different');
    await see('pairs',/비교 중단/);
    await go('read');
    await see('read',/실측 기록/);
    await go('lab');
    for (const [i, text] of expected.entries()) {
      await get('scenes').locator('button').nth(i).click();
      await see('flow',new RegExp(text));
    }
    await get('controls').locator('select').first().selectOption('');
    await see('reason',/보류/);
    await get('scenes').locator('button').first().click();
    const [id,,options,right] = r.practice[0];
    await get(id).selectOption(Object.keys(options).find(x=>x!==right));
    assert(await get('practice').locator('p.attention').count());
    await get(id).selectOption(right);
    await see('practice', /맞아요/);
    await shot(name+'-lab');
    await go('test');
    const grade = async (i, wrong=false) => {
      const answers = r.bank[i].answers.slice();
      if(wrong) answers[0] = answers[0] === 'yes' ? 'no' : 'yes';
      for(const [k, val] of answers.entries()) await get('answers').locator('select').nth(k).selectOption(val);
      await get('grade').click();
    };
    await get('grade').click();
    assert.equal(await get('feedback').innerText(),'');
    await get('hint').click();
    await grade(0);
    await see('feedback',/연습 정답/);
    await get('another').click();
    await grade(1,true);
    await see('feedback',/다시 볼/);
    await grade(1);
    await see('progress',/미완료/);
    await get('another').click();
    await grade(2);
    await see('progress',new RegExp(prefix+'03'));
    await get('another').click();
    await grade(3,true);
    await see('progress',new RegExp(prefix+'03'));
    await go('talk');
    await see('prediction',/내 예상/);
    await get('talk').locator('textarea').first().fill('비공개면접메모');
    if (name === 'incident') {
      await get('timerToggle').click();
      await page.waitForFunction(() => document.getElementById('clock').textContent !== '03:00');
      await get('timerToggle').click();
      await see('timerToggle',/계속하기/);
      await get('timerReset').click();
      await see('clock',/03:00/);
      await get('criterion0').selectOption('yes');
      await get('criterion1').selectOption('retry');
      await see('assessment',/관찰표 충족.*반증 다시 설명.*다음 확인 미평가.*3분 설명 미평가/);
      await get('briefing').locator('textarea').first().fill('반증비공개메모');
      await see('progress',/완료 · C03/);
    }
    if (out) await page.pdf({path:path.join(out,name+'.pdf'),preferCSSPageSize:true});
    records[key] = JSON.stringify({...r.initial(),seen:r.bank.slice(0,4).map(q=>q.id),passed:prefix+'03'});
    assert.deepEqual(await stored(),records);
    await page.reload();
    await see('progress',new RegExp(prefix+'03'));
    assert.equal(await get('talk').locator('textarea').first().inputValue(),'');
    if (name === 'incident') {
      assert.equal(await get('criterion0').inputValue(),'');
      assert.equal(await get('briefing').locator('textarea').first().inputValue(),'');
    }
    for(const width of [320,390,1024,1366]) {
      await page.setViewportSize({width,height:800});
      await page.locator('[name=guess]').last().check();
      await page.click('#start [data-open=read]');
      for(const step of ['mine','lab','test','talk','read','start']) {
        await go(step);
        if(step==='test') await see('question',new RegExp(prefix+'05'));
        await shot(name+'-'+step+'-'+width);
      }
    }
    await page.evaluate(k=>localStorage.setItem(k,'{"version":99}'),key);
    await page.reload();
    await see('warning',/이 창에서만/);
    await page.locator('[name=guess]').first().check();
    await page.click('#start [data-open=read]');
    await go('test');
    await grade(0);
    await see('progress',new RegExp(prefix+'01'));
    assert.deepEqual(await stored(), {...records,[key]:'{"version":99}'});
    await page.evaluate(([k,v])=>localStorage.setItem(k,v),[key,records[key]]);
    console.log('PASS',name,'· 관찰·조건·독립 확인·복습·4개 화면 폭·이전 진도 보존');
  }
  await page.goto(url('index'));
  await see('progress', /S02/);
  assert.deepEqual(await stored(),records);
  assert.deepEqual(errors,[]);
  await ctx.close();
}
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM || undefined});
  try {await run(browser);} finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
