// LAC lives at http://127.0.0.1:PORT only. A browser keeps what a person chose (design, brightness, language …) per address, so whoever still
// opens http://localhost:PORT is sent on together with those choices: this script reads them there, puts them after the # and leaves; at
// /moved on 127.0.0.1 it stores them. Nothing else goes along, never the session's token, and a choice that already exists here wins.
(function () {
  'use strict';
  // Any web page can open /moved with a text of its own after the #, so only values that LAC itself writes are taken.
  var RULES = [[/^lac\.(design|preset)$/, /^(ember|classic|orbit|arena|dense)$/], [/^lac\.theme$/, /^(light|dark)$/], [/^lac\.lang$/, /^(ko|en)$/],
    [/^lac\.(hidden|ed\.wrap)$/, /^[01]$/], [/^lac\.nav$/, /^(rail|full)$/], [/^lac\.nav\.folded$/, /^\[("nav\.s\.[a-z]{1,20}"(,"nav\.s\.[a-z]{1,20}"){0,20})?\]$/],
    [/^lac\.ed\.indent$/, /^(2|4|8|tab)$/], [/^lac\.ws\.[a-z]{1,20}$/, /^\d{2,4}(\.\d{1,20})?$/], [/^lac\.ws\.[a-z]{1,20}\.mode$/, /^(left|split|right)$/]];
  var ok = function (k, v) { return RULES.some(function (r) { return r[0].test(k) && r[1].test(v); }); };
  var store = null, k, v;
  try { store = window.localStorage; } catch (e) { /* switched off: nothing to take along */ }
  if (location.hostname === 'localhost') {
    var all = {};
    for (var i = 0; store && i < store.length; i++) { k = store.key(i); v = store.getItem(k); if (ok(k, v)) all[k] = v; }
    location.replace('http://127.0.0.1' + (location.port ? ':' + location.port : '') + '/moved#' + encodeURIComponent(JSON.stringify({ look: all, page: location.hash })));
    return;
  }
  var sent = {};
  try { sent = JSON.parse(decodeURIComponent(location.hash.slice(1))) || {}; } catch (e) { /* opened by hand */ }
  try {
    for (k in sent.look || {}) { v = String(sent.look[k]); if (ok(k, v) && store.getItem(k) === null) store.setItem(k, v); }
  } catch (e) { /* storage full or switched off: the page opens with its defaults */ }
  location.replace('/' + (/^#\/[\w./?=&%:\-]*$/.test(sent.page || '') ? sent.page : ''));
})();
