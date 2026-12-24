// What a person with a saved look sees after the update, and what stays when they change it. One scenario per process: node scenarios.mjs NAME STATICS ANSWERS
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { open, until, wait } from './page.mjs';

const [,, name, statics, file] = process.argv, answers = JSON.parse(readFileSync(file, 'utf8')), arg = JSON.parse(process.argv[5] || '{}');
const PAGES = 'fleet dashboard servers topology users groups permissions network firewall processes services infra logs packages scheduler sysconf storage encryption compression backup integrity guide audit security terminal settings'.split(' ');
const LAYOUT = { ember: ['ember', undefined], classic: ['classic', undefined], arena: ['ember', 'arena'], dense: ['classic', 'dense'], orbit: ['orbit', undefined] };
const VIEW = { ember: '.bento', arena: '.bento', classic: '.dash-hero', dense: '.dash-hero', orbit: '.ob' };
const remote = { items: [{ id: 7, name: 'web1', user: 'ops', host: '192.0.2.7', port: 22, role: 'web', status: 'ok' }] };
const start = ({ answers: more, ...o } = {}) => open({ statics, answers: { ...answers, ...more }, hash: '#/dashboard', ...o });
const settled = (p, d) => until(() => p.$(`.main ${VIEW[d]}`) && p.$('.main .chart-box'), 'the dashboard of ' + d).catch(e => { throw new Error([e.message, ...p.errors].join('\n')); });

/** the whole frame, with the words a person reads: true for every design */
function whole(p, d, { target = null, page = 'dashboard' } = {}) {
  const ds = p.html.dataset, orbit = d === 'orbit', one = q => { const n = p.$$(q); assert.equal(n.length, 1, `${d}: ${q} is there ${n.length} times`); return n[0]; };
  assert.deepEqual([ds.design, ds.skin], LAYOUT[d], 'the attributes the stylesheets go by');
  assert.equal(p.$$('.hn-shell').length, orbit ? 0 : 1); assert.equal(p.$$('.app.shell-orbit').length, orbit ? 1 : 0);
  const menu = one(orbit ? 'nav.nav' : 'nav.hn-nav');
  assert.deepEqual([...menu.querySelectorAll('a[data-id]')].map(a => a.dataset.id), PAGES);
  for (const a of menu.querySelectorAll('a[data-id]')) assert.equal(a.getAttribute('href'), '#/' + a.dataset.id);
  assert.deepEqual([...menu.querySelectorAll('a[aria-current="page"]')].map(a => a.dataset.id), [page], 'the open page is marked');
  const host = target ? target.name : answers['/api/meta'].host;
  assert.match(one(orbit ? '.host-card' : '.hn-server-card').textContent, new RegExp(host)); one(orbit ? '.hc-icon .dot' : '.hn-server-card .dot');
  const chip = one(orbit ? '.tgt-chip' : '.hn-target'); assert.equal(chip.querySelector('b').textContent, host); assert.equal(chip.classList.contains('remote'), !!target);
  assert.match(chip.textContent, target ? /원격/ : /로컬/); assert.equal(chip.localName, 'button');
  assert.ok(p.$$(orbit ? '.search-trigger' : '.hn-search').length); one('.theme-btn'); one('.act-btn'); one('.lang-sw'); one('.sb-last'); one('main.main');
  assert.match(one('.design-btn').title, /디자인 바꾸기 \(현재: .+\)/);
  assert.ok(p.$('.badge.perm-req, .badge.ok, .badge.warn'), 'the helper badge'); assert.equal(p.$$('.sb-item').length, 2);
  one(orbit ? '.side-foot button' : '.hn-side-foot button'); assert.match(p.$(orbit ? '.side-foot' : '.hn-side-foot').textContent, /admin/);
  assert.deepEqual(p.errors, []);
}

const S = {
  async saved() {                       // arg: store (what the browser holds), want (design), theme
    const before = { ...arg.store }, p = await start({ store: arg.store, dark: arg.dark });
    await settled(p, arg.want); whole(p, arg.want);
    assert.equal(p.html.dataset.theme, arg.theme || 'light');
    for (const k of ['lac.design', 'lac.preset', 'lac.theme', 'lac.nav', 'lac.nav.folded']) assert.equal(p.w.localStorage.getItem(k), before[k] ?? null, `${k} is as the person left it`);
    // only the chosen look is fetched
    const files = { arena: ['/static/hsf/dist/skins/arena.css', '/static/css/skin-arena.css'], dense: ['/static/hsf/dist/skins/dense.css', '/static/css/skin-dense.css'], orbit: ['/static/css/orbit.css'] }[arg.want] || [];
    assert.deepEqual([...new Set(p.sheets)], files);
  },
  async switching() {                   // through all five and back; a half-filled form, its focus and its scroll position stay
    const p = await start({ store: { 'lac.design': arg.from }, hash: '#/settings' });
    const field = await until(() => p.$('.main input[type=password]')), main = p.$('main'), content = main.firstElementChild;
    field.value = 'half typed'; field.focus(); main.scrollTop = 120;
    await wait(30); const asked = p.asked.length, T = await import(new URL('file://' + statics + '/js/theme.js'));
    for (const d of arg.way) {
      const frame = p.$('.hn-shell') || p.$('.app'), same = (d === 'orbit') === (T.getDesign() === 'orbit');
      assert.equal(await T.setDesign(d), true); await wait(10);
      whole(p, d, { page: 'settings' });
      assert.equal(p.w.localStorage.getItem('lac.design'), d);
      assert.ok(p.$('main') === main && main.firstElementChild === content && field.isConnected, d + ': the page is the same page');
      assert.equal(field.value, 'half typed'); assert.equal(p.d.activeElement, field, d + ': the keyboard stays in the field'); assert.equal(main.scrollTop, 120);
      if (same) assert.ok((p.$('.hn-shell') || p.$('.app')) === frame, d + ': the frame is not built again');
      assert.equal(p.$('.main .seg button.on[data-v="' + d + '"]')?.dataset.v, d, 'the settings follow');
    }
    assert.equal(p.asked.length, asked, 'nothing is asked again');
    assert.equal(p.$$('link[data-hn-skin]').length, ['arena', 'dense'].includes(arg.way.at(-1)) ? 2 : 0, 'the look that was left is put away');
  },
  async dashboard() {                   // the live dashboard changes its composition only where there is another one
    const p = await start({ store: { 'lac.design': 'ember' } }); await settled(p, 'ember');
    const T = await import(new URL('file://' + statics + '/js/theme.js')), asked = p.asked.length, bento = p.$('.bento');
    await T.setDesign('arena'); assert.ok(p.$('.bento') === bento, 'Arena is drawn on the same parts');
    await T.setDesign('classic'); assert.ok(p.$('.dash-hero')); const hero = p.$('.dash-hero');
    await T.setDesign('dense'); assert.ok(p.$('.dash-hero') === hero);
    await T.setDesign('orbit'); assert.ok(p.$('.ob')); whole(p, 'orbit');
    assert.equal(p.asked.length, asked);
  },
  async picker() {                      // by hand: open, choose, compare, close with Escape; the keyboard ends on the button that opened it
    const p = await start({ store: { 'lac.design': arg.from } }); await settled(p, arg.from);
    p.$('.design-btn').focus(); p.$('.design-btn').click();
    const opts = p.$$('.ds-opt'); assert.deepEqual(opts.map(o => o.dataset.k), ['ember', 'classic', 'arena', 'dense', 'orbit']);
    for (const o of opts) assert.ok(o.querySelector('b').textContent && o.querySelector('small').textContent.length > 4, 'every design says what it is for');
    assert.equal(p.d.activeElement.dataset.k, arg.from); assert.equal(p.$('.ds-opt.on').dataset.k, arg.from);
    for (const to of arg.to) {
      const o = p.$(`.ds-opt[data-k="${to}"]`); o.focus(); o.click();
      await until(() => p.$('.ds-opt.on')?.dataset.k === to, to); await settled(p, to);
      assert.equal(p.d.activeElement?.dataset.k, to, 'the keyboard stays in the picker'); whole(p, to);
    }
    p.key('Escape'); assert.equal(p.$('.ds-pop'), null); assert.ok(p.d.activeElement === p.$('.design-btn'), 'back on the button of the frame that is there now');
  },
  async tools() {                       // every tool of the top bar works in this design
    const p = await start({ store: { 'lac.design': arg.design } }), orbit = arg.design === 'orbit', layout = LAYOUT[arg.design][0]; await settled(p, arg.design);
    p.key('k', { ctrlKey: true }); p.key('k', { ctrlKey: true }); await until(() => p.$('.palette'), 'Ctrl+K'); await wait(30); assert.equal(p.$$('.palette').length, 1);   // its code comes with the first use
    const labels = p.$$('.palette .p-item').map(x => x.textContent); assert.ok(labels.some(x => x.includes('다음 디자인')));
    assert.equal(labels.some(x => x.includes('사이드바')), layout !== 'ember', 'folding is offered where the menu can fold');
    p.key('Escape'); assert.equal(p.$('.palette'), null);
    p.$(orbit ? '.search-trigger' : '.hn-search').click(); await until(() => p.$('.palette')); p.key('Escape');
    // Browse next to a path: the file browser comes with the first use too, and what is chosen lands in the field
    const { buildForm } = await import(new URL('file://' + statics + '/js/actions.js')), form = buildForm([{ name: 'path', type: 'path', label: 'x', mode: 'dir', start: '/srv/' }]); p.d.body.append(form.el);
    form.el.querySelector('button').click(); form.el.querySelector('button').click(); const pick = await until(() => p.$$('.modal button').find(b => /현재 폴더 사용/.test(b.textContent)), 'the file browser'); assert.equal(p.$$('.modal').length, 1, 'two quick clicks open one');
    pick.click(); await until(() => form.values().path); assert.equal(form.values().path, '/srv/'); form.el.remove(); p.errors.length = 0;   // the listing itself is not prepared here
    p.$('.act-btn').click(); assert.match((await until(() => p.$('.drawer'))).textContent, /활동/);
    for (const b of [orbit ? '.tgt-chip' : '.hn-target', orbit ? '.host-card' : '.hn-server-card']) { p.$(b).click(); await until(() => /관리 대상 서버/.test(p.$('.drawer')?.textContent), b); }
    const was = p.html.dataset.theme; p.$('.theme-btn').click(); assert.notEqual(p.html.dataset.theme, was); assert.match(p.$('.theme-btn').title, /라이트/); assert.ok(p.w.localStorage.getItem('lac.theme'));
    // the rollback bar stands above the page
    p.w.dispatchEvent(new p.w.CustomEvent('lac:rollback', { detail: { id: 'x', deadline: Date.now() / 1000 + 60 } })); assert.ok(p.$('.main > .rollback-bar') === p.$('main').firstElementChild);
    p.w.dispatchEvent(new p.w.Event('lac:rollback-cleared')); assert.equal(p.$('.rollback-bar'), null);
    // a console is marked under its menu entry, and the way back is there where the path is shown
    p.w.location.hash = '#/svc/dns'; await until(() => p.$('a[data-id="infra"][aria-current]')); assert.match(p.$(orbit ? '.crumb' : '.hn-crumb').textContent, /시스템.*인프라.*DNS/s);
    p.errors.length = 0;                // that page asks for things this test does not hold
    p.w.location.hash = '#/settings'; await until(() => p.$('.main .settings')); whole(p, arg.design, { page: 'settings' });
    p.$(orbit ? '.side-foot button' : '.hn-side-foot button').click(); assert.equal(p.asked.at(-1), 'POST /api/logout');
  },
  async waiting() {                     // two changes wait for an answer: keeping one brings the other one back, so that it is not undone unseen
    const pending = [{ id: 'aaaaaaaaaaaa', title: 'first', deadline: Date.now() / 1000 + 90, remaining: 90, remote: null }];
    const p = await start({ store: { 'lac.design': arg.design }, answers: { '/api/rollbacks': { pending }, '/api/rollbacks/bbbbbbbbbbbb/confirm': { ok: true, late: false } } }); await settled(p, arg.design);
    p.w.dispatchEvent(new p.w.CustomEvent('lac:rollback', { detail: { id: 'bbbbbbbbbbbb', deadline: Date.now() / 1000 + 60 } }));
    assert.ok(!/first/.test(p.$('.rollback-bar').textContent)); p.$('.rollback-bar .btn.ok').click();
    await until(() => /first/.test(p.$('.rollback-bar')?.textContent), 'the one that still waits'); assert.equal(p.$$('.rollback-bar').length, 1);
  },
  async folding() {                     // the folded menu is one choice for Classic, One screen and Orbit, in the word LAC has always stored
    const p = await start({ store: { 'lac.design': 'classic', 'lac.nav': 'rail' } }); await settled(p, 'classic');
    const T = await import(new URL('file://' + statics + '/js/theme.js')), folded = () => !!p.$('.hn-shell.folded, .app.nav-collapsed'), kept = () => p.w.localStorage.getItem('lac.nav');
    assert.ok(folded()); await T.setDesign('orbit'); assert.ok(folded());
    p.$('.menu-btn').click(); assert.ok(!folded()); assert.equal(kept(), 'full');
    await T.setDesign('dense'); assert.ok(!folded()); p.$('.hn-menu-btn').click(); assert.ok(folded()); assert.equal(kept(), 'rail');
    await T.setDesign('orbit'); assert.ok(folded());
  },
  async phone() {                       // a narrow window: the menu is a drawer
    const p = await start({ store: { 'lac.design': arg.design }, phone: true }), orbit = arg.design === 'orbit'; await settled(p, arg.design);
    const shut = () => !p.$('.nav-open'); assert.ok(shut()); p.$(orbit ? '.menu-btn' : '.hn-menu-btn').click(); assert.ok(!shut());
    p.key('Escape'); assert.ok(shut()); p.$(orbit ? '.menu-btn' : '.hn-menu-btn').click(); p.$('nav a[data-id="settings"]').click(); assert.ok(shut(), 'choosing a page closes it');
    assert.equal(p.w.localStorage.getItem('lac.nav'), null, 'the drawer is not the folded menu');
  },
  async target() {                      // a remote server: named in the chip and on the card, in every design
    const p = await start({ store: { 'lac.design': arg.design, 'lac.target': '7' }, answers: { '/api/servers': remote } }); await settled(p, arg.design);
    whole(p, arg.design, { target: remote.items[0] }); assert.match(p.$('.sb-item').textContent, /ops@web1 \(ssh\)/);
    p.w.location.hash = '#/fleet'; await until(() => p.$('a[data-id="fleet"][aria-current]')); assert.match(p.$('.tgt-chip, .hn-target').textContent, /전체 서버/);
  },
  async signin() {                      // the sign-in page and the first-time setup in every design, with the picker
    const p = await start({ store: { 'lac.design': arg.design }, answers: { '/api/session': { authenticated: false, setup_required: !!arg.setup } } });
    await until(() => p.$('.login-card form')); assert.deepEqual([p.html.dataset.design, p.html.dataset.skin], LAYOUT[arg.design]); assert.equal(p.$$('.login-card input').length, arg.setup ? 4 : 2);
    p.$('.design-btn').click(); const to = arg.design === 'orbit' ? 'arena' : 'orbit'; p.$(`.ds-opt[data-k="${to}"]`).click(); await until(() => p.html.dataset.design === LAYOUT[to][0] && p.html.dataset.skin === LAYOUT[to][1]);
    assert.ok(p.$('.login-card form')); assert.deepEqual(p.errors, []);
  },
  async unreadable() {                  // a stylesheet that does not come: a whole screen in the nearest design, the choice is kept, and the picker says so
    const p = await start({ store: { 'lac.design': arg.saved }, missing: [arg.missing] }); await settled(p, arg.want); whole(p, arg.want);
    assert.equal(p.w.localStorage.getItem('lac.design'), arg.saved);
    p.$('.design-btn').click(); p.$(`.ds-opt[data-k="${arg.saved}"]`).click(); await until(() => /불러오지 못했습니다/.test(p.$('.ds-err').textContent)); whole(p, arg.want);
  },
  async quick() {                       // several choices before the stylesheets are there: the last one counts
    const p = await start({ store: { 'lac.design': 'ember' }, hold: 40 }); await settled(p, 'ember');
    const T = await import(new URL('file://' + statics + '/js/theme.js'));
    const all = ['arena', 'orbit', 'dense', 'orbit', 'classic', 'arena', 'orbit'].map(d => T.setDesign(d)); await Promise.all(all); await wait(60); whole(p, 'orbit'); assert.equal(p.w.localStorage.getItem('lac.design'), 'orbit');
    await Promise.all(['arena', 'orbit', 'dense'].map(d => T.setDesign(d))); await wait(60); whole(p, 'dense'); assert.equal(p.w.localStorage.getItem('lac.design'), 'dense');
  },
  async tab() {                         // the choice made in another tab, and the brightness of the OS while none was chosen
    const p = await start({ store: { 'lac.design': 'ember' } }); await settled(p, 'ember');
    const other = v => { p.w.localStorage.setItem('lac.design', v); p.w.dispatchEvent(new p.w.StorageEvent('storage', { key: 'lac.design', newValue: v })); };
    other('orbit'); await until(() => p.$('.shell-orbit')); whole(p, 'orbit'); other('arena'); await until(() => p.html.dataset.skin === 'arena' && p.$('.hn-shell')); whole(p, 'arena');
    p.media('dark', true); assert.equal(p.html.dataset.theme, 'dark'); whole(p, 'arena');
  },
};
await S[name](); process.exit(0);
