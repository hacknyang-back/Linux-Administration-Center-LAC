// The few DOM parts lac/static/js needs, for tests under Node. Records every write to innerHTML outside <svg>.
export const sinks = [];
class Node {
  constructor() { this.childNodes = []; this.parentNode = null; }
  get isConnected() { return true; }
  append(...c) { for (const x of c) { const n = x instanceof Node ? x : new Text(String(x)); n.parentNode = this; this.childNodes.push(n); } }
  replaceChildren(...c) { this.childNodes = []; this.append(...c); }
  remove() { if (this.parentNode) this.parentNode.childNodes = this.parentNode.childNodes.filter(x => x !== this); }
  get children() { return this.childNodes.filter(x => x instanceof El); }
  get textContent() { return this.childNodes.map(x => x.textContent).join(''); }
  set textContent(v) { this.childNodes = [new Text(String(v))]; }
  *walk() { yield this; for (const c of this.childNodes) yield* c.walk(); }
}
class Text extends Node { constructor(t) { super(); this.data = t; } get textContent() { return this.data; } *walk() { yield this; } }
export class El extends Node {
  constructor(tag) {
    super();
    Object.assign(this, { tagName: tag, className: '', style: { setProperty() {} }, dataset: {}, attrs: {}, ev: {}, id: '', title: '', disabled: false, checked: false, value: '', placeholder: '', onclick: null, selected: false, tabIndex: 0, htmlFor: '', oninput: null, onchange: null });
    this.classList = { add: (...c) => { this.className += ' ' + c.join(' '); }, remove() {}, toggle() {}, contains: c => this.className.split(' ').includes(c) };
  }
  get innerHTML() { return this._h || ''; }
  set innerHTML(v) { this._h = v; if (this.tagName !== 'svg') sinks.push([this.tagName, v]); }
  setAttribute(k, v) { this.attrs[k] = v; } removeAttribute() {} getAttribute(k) { return this.attrs[k]; }
  addEventListener(e, f) { (this.ev[e] ??= []).push(f); } removeEventListener() {}
  querySelector() { return null; } querySelectorAll() { return []; } focus() {} contains() { return true; } closest() { return null; } prepend(...c) { this.append(...c); }
  fire(e) { const o = { target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} }; return Promise.all([...(this.ev[e] || []), this['on' + e]].filter(Boolean).map(f => f(o))); }
  click() { return this.fire('click'); }
}
const store = () => { const m = {}; return { getItem: k => m[k] ?? null, setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; } }; };
globalThis.Node = Node; globalThis.localStorage = store(); globalThis.sessionStorage = store();
Object.defineProperty(globalThis, 'navigator', { value: { language: 'en' }, configurable: true });
export const body = new El('body');
globalThis.document = { createElement: t => new El(t), createElementNS: (n, t) => new El(t), createTextNode: t => new Text(t), body, documentElement: new El('html'), addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], getElementById: () => new El('div'), hidden: false };
globalThis.window = { dispatchEvent() {}, addEventListener() {}, removeEventListener() {} };
globalThis.CustomEvent = class {}; globalThis.Event = class {}; globalThis.location = { hash: '', reload() {} };
export const all = pred => [...body.walk()].filter(x => x instanceof El && pred(x));
