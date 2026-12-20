import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

// A dependency-free DOM lifecycle harness. Native EventTarget handles listeners and
// cancellation; the tree only models the APIs this action uses. This does not prove
// browser touch synthesis, native dialog focus trapping, or physical-device support.
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SURFACES = [
  'custom_components/humidity_intelligence/ui/cards/v2_mobile.yaml',
  'custom_components/humidity_intelligence/ui/cards/v2_tablet.yaml',
  'ui-gallery/default-v2-mobile-aq/card.yaml',
  'ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml',
];
function actionBody(relativePath) {
  const source = fs.readFileSync(path.join(ROOT, relativePath), 'utf8');
  const card = source.indexOf('          entity: sensor.hi_diagnostics\n');
  const tap = source.indexOf('          tap_action:\n', card);
  const hold = source.indexOf('          hold_action:\n', tap);
  const block = source.slice(tap, hold);
  assert.match(block, /action: javascript/);
  return block.slice(block.indexOf('[[[') + 3, block.lastIndexOf(']]]'));
}
class DetailEvent extends Event {
  constructor(type, options = {}) { super(type, options); this.detail = options.detail; }
}
function harness({ supported = true, deferredClose = false, showThrows = false, onShow } = {}) {
  const observers = new Set();
  const focusPath = [];
  const queuedCloseEvents = [];
  const window = new EventTarget();
  const connection = new EventTarget(); connection.connected = true;
  const hass = {connection, user:{id:'fixture'}, states:{'sensor.hi_diagnostics':{attributes:{}}}};
  const timers = new Map(); let timerSequence = 0;
  const schedule = (callback, delay) => { const id = ++timerSequence; timers.set(id, {callback, delay}); return id; };
  class Node extends EventTarget {
    constructor(tagName = 'div') {
      super(); this.tagName = tagName.toUpperCase(); this.children = [];
      this.parentNode = null; this.attributes = {}; this.dataset = {}; this.style = {};
      this.className = ''; this.textContent = ''; this.open = false;
    }
    get innerHTML() { return this._html || ''; }
    set innerHTML(html) {
      this._html = html; this.replaceChildren();
      if (html.includes('hi-stability-close')) { const button = new Node('button'); button.className = 'hi-stability-close'; this.appendChild(button);
        for (const name of ['header', 'scroll']) {
          const region = new Node(); region.className = 'hi-stability-' + name; this.appendChild(region);
        }
      }
    }
    get isConnected() { return this === document.body || Boolean(this.parentNode?.isConnected || this.host?.isConnected); }
    get parentElement() { return this.parentNode?.host ? null : this.parentNode; }
    getRootNode() { return this.parentNode ? this.parentNode.getRootNode() : this; }
    get firstElementChild() { return this.children[0] || null; }
    get childNodes() { return this.children; }
    appendChild(child) { child.parentNode = this; this.children.push(child); return child; }
    append(...children) { children.forEach(child => this.appendChild(child)); }
    replaceChildren(...children) { this.children.forEach(child => { child.parentNode = null; }); this.children = []; this.append(...children); }
    remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(child => child !== this); this.parentNode = null; }
    setAttribute(key, value) { this.attributes[key] = String(value); if (key === 'class') this.className = String(value); }
    getAttribute(key) { return this.attributes[key] ?? null; }
    hasAttribute(key) { return key in this.attributes; }
    matches(selector) {
      if (selector.startsWith('[hidden]')) return this.hasAttribute('hidden') || this.hasAttribute('inert')
        || ['aria-hidden', 'aria-disabled'].some(key => selector.includes(key) && this.getAttribute(key) === 'true');
      if (selector === 'dialog:modal' || selector === 'dialog[open]') return this.tagName === 'DIALOG' && this.open;
      if (selector === '.hi-stability-header' || selector === '.hi-stability-scroll') return this.className === selector.slice(1);
      if (selector.includes('hi-stability-close')) return this.className.includes('hi-stability-close');
      if (selector.includes('hi-stability-details-template')) return this.tagName === 'TEMPLATE';
      if (selector.includes('hi-stability-dialog')) return this.tagName === 'DIALOG' && (this.hasAttribute('data-hi-stability-dialog') || 'hiStabilityDialog' in this.dataset);
      if (selector.includes('hi-stability-details')) return this.className.includes('hi-stability-details');
      if (selector === '#card') return this.getAttribute('id') === 'card';
      return this.tagName.toLowerCase() === selector;
    }
    querySelectorAll(selector) { return this.children.flatMap(child => [...(child.matches(selector) ? [child] : []), ...child.querySelectorAll(selector)]); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    contains(node) { return node === this || this.children.some(child => child.contains(node)); }
    closest(selector) { return this.matches(selector) ? this : this.parentNode?.closest(selector) || null; }
    cloneNode(deep) { const copy = new Node(this.tagName); copy.className = this.className; copy.textContent = this.textContent; copy.attributes = {...this.attributes}; if (deep) this.children.forEach(child => copy.appendChild(child.cloneNode(true))); return copy; }
    focus() {
      const root = this.getRootNode();
      if (root.host) root.activeElement = this;
      document.activeElement = root.host || this; this.focused = true;
      focusPath.push(this);
    }
    getClientRects() { return this.hidden ? [] : [this.getBoundingClientRect()]; }
    getBoundingClientRect() { return { left: 10, top: 10, right: 300, bottom: 300 }; }
    showModal() { onShow?.(this); if (showThrows) throw new Error('Native dialog rejected'); this.saved = document.activeElement?.shadowRoot?.activeElement || document.activeElement; this.open = true; this.querySelector('.hi-stability-close')?.focus(); }
    close() { if (this.isConnected && this.saved?.isConnected) this.saved.focus(); this.open = false; const fire = () => this.dispatchEvent(new Event('close')); if (deferredClose) queuedCloseEvents.push(fire); else fire(); }
  }
  const document = new EventTarget();
  document.body = new Node('body'); document.documentElement = document.body;
  document.activeElement = document.body; document.hasFocus = () => true;
  document.createElement = tag => { const node = new Node(tag); if (tag === 'dialog' && !supported) node.showModal = undefined; return node; };
  document.querySelectorAll = selector => document.body.querySelectorAll(selector);
  document.querySelector = selector => document.body.querySelector(selector);
  class Observer {
    constructor(callback) { this.callback = callback; }
    observe(target) { this.targets ||= new Set(); this.targets.add(target); observers.add(this); }
    disconnect() { this.targets?.clear(); observers.delete(this); }
  }
  function owner() {
    const card = new Node('button-card'); card.shadowRoot = new Node('shadow-root'); card.shadowRoot.host = card;
    const button = new Node('ha-card'); button.setAttribute('id', 'card'); button.tabIndex = 0; card.shadowRoot.appendChild(button);
    const template = new Node('template'); template.className = 'hi-stability-details-template';
    template.innerHTML = '<button class="hi-stability-close">Close</button>';
    template.content = new Node('fragment');
    const close = new Node('button'); close.className = 'hi-stability-close';
    template.content.appendChild(close); card.shadowRoot.appendChild(template);
    document.body.appendChild(card); card.focus();
    return card;
  }
  function invoke(card, source = SURFACES[0]) {
    const body = actionBody(source);
    new Function('document', 'window', 'MutationObserver', 'CustomEvent', 'entity', 'requestAnimationFrame', 'hass', 'setTimeout', 'clearTimeout', 'getComputedStyle', 'user', body)
      .call(card, document, window, Observer, DetailEvent, { entity_id: 'sensor.hi_diagnostics' }, callback => callback(), hass, schedule, id => timers.delete(id), () => ({visibility:'visible', lineHeight:'20px'}), {});
  }
  return { document, window, owner, invoke, observers, timers, connection, hass, focusPath,
    dialogs: () => document.querySelectorAll('[data-hi-stability-dialog]'),
    flushClose: () => queuedCloseEvents.splice(0).forEach(fire => fire()),
    flushObservers: target => {
      for (const observer of [...observers]) {
        if (!target || observer.targets.has(target)) observer.callback();
      }
    },
  };
}

test('four surfaces share the same supported card action', () => {
  assert.equal(new Set(SURFACES.map(actionBody)).size, 1);
});

test('dialog is detached from gesture parent and Close cleans up and restores focus', () => {
  const h = harness(); const card = h.owner(); let parentTouches = 0;
  card.addEventListener('touchend', event => { parentTouches++; event.preventDefault(); });
  h.invoke(card); const [dialog] = h.dialogs();
  assert.ok(dialog.open); assert.equal(dialog.parentNode, h.document.body); assert.equal(card.contains(dialog), false);
  const close = dialog.querySelector('.hi-stability-close');
  close.dispatchEvent(new Event('touchend', { cancelable: true, bubbles: true }));
  assert.equal(parentTouches, 0);
  close.dispatchEvent(new Event('click', { bubbles: true }));
  assert.equal(h.dialogs().length, 0); assert.equal(h.observers.size, 0);
  assert.ok(card.focused || card.shadowRoot.querySelector('#card').focused);
});

test('two badges replace the active snapshot and do not leak observers', () => {
  const h = harness(); const one = h.owner(); const two = h.owner();
  h.invoke(one); const first = h.dialogs()[0]; h.invoke(two);
  assert.equal(h.dialogs().length, 1); assert.notEqual(h.dialogs()[0], first);
  assert.equal(first.isConnected, false); assert.equal(h.observers.size, 2);
  h.dialogs()[0].close(); assert.equal(h.observers.size, 0);
});

test('telemetry rerender leaves detached snapshot open while owner removal closes it', () => {
  const h = harness(); const card = h.owner(); h.invoke(card); const dialog = h.dialogs()[0];
  card.shadowRoot.querySelector('template.hi-stability-details-template').innerHTML = 'Updated content'; h.flushObservers(card.shadowRoot); assert.equal(h.dialogs()[0], dialog);
  assert.ok(dialog.open); card.remove(); h.flushObservers();
  assert.equal(h.dialogs().length, 0); assert.equal(h.observers.size, 0);
});

test('navigation lifecycle closes dialogs and releases active observers', () => {
  for (const type of ['pagehide', 'popstate', 'location-changed']) {
    const h = harness(); const card = h.owner(); h.invoke(card);
    h.window.dispatchEvent(new Event(type));
    assert.equal(h.dialogs().length, 0, type); assert.equal(h.observers.size, 0, type);
  }
});

test('a moved card follows its current ancestors on mutation and on synchronous dismissal', () => {
  for (const reason of ['already-disabled', 'disabled-later', 'dismiss-before-observer', 'valid']) {
    const h = harness(), card = h.owner();
    h.invoke(card);
    const dialog = h.dialogs()[0], wrapper = h.document.createElement('div');
    const opener = card.shadowRoot.querySelector('#card');
    h.focusPath.length = 0;
    card.remove(); wrapper.append(card); h.document.body.append(wrapper);
    if (reason === 'disabled-later' || reason === 'valid') {
      h.flushObservers(h.document.body);
      assert.equal(h.dialogs()[0], dialog);
      assert.ok(dialog.open);
    }
    if (reason !== 'valid') wrapper.setAttribute('aria-disabled', 'true');
    if (reason === 'disabled-later') h.flushObservers(wrapper);
    else if (reason === 'already-disabled') h.flushObservers(h.document.body);
    else dialog.querySelector('.hi-stability-close').dispatchEvent(new Event('click'));
    assert.equal(h.dialogs().length + h.observers.size + h.timers.size, 0, reason);
    assert.deepEqual(h.focusPath, reason === 'valid' ? [opener] : [], reason);
  }
});

test('unsupported native dialog falls back to Diagnostics without retaining nodes', () => {
  const h = harness({ supported: false }); const card = h.owner(); let fallback;
  card.addEventListener('hass-more-info', event => { fallback = event.detail; });
  h.invoke(card);
  assert.equal(fallback?.entityId, 'sensor.hi_diagnostics');
  assert.equal(h.dialogs().length, 0); assert.equal(h.observers.size, 0);
});

test('backdrop click closes but dialog content-area click does not', () => {
  const h = harness(); const card = h.owner(); h.invoke(card); const dialog = h.dialogs()[0];
  const click = (x,y) => { const event = new Event('click'); Object.assign(event, {clientX:x,clientY:y}); dialog.dispatchEvent(event); };
  click(20,20); assert.equal(h.dialogs().length, 1);
  click(0,0); assert.equal(h.dialogs().length, 0); assert.equal(h.observers.size, 0);
});

test('native show failure falls back after disposing all dialog resources', () => {
  const h = harness({ showThrows: true }); const card = h.owner(); let fallback;
  card.addEventListener('hass-more-info', event => { fallback = event.detail; });
  h.invoke(card); assert.equal(fallback?.entityId, 'sensor.hi_diagnostics');
  assert.equal(h.dialogs().length, 0); assert.equal(h.observers.size, 0);
});

test('asynchronous replaced-dialog close cannot steal focus from its successor', () => {
  const h = harness({ deferredClose: true }); const one = h.owner(); const two = h.owner();
  h.invoke(one); h.invoke(two); const active = h.dialogs()[0];
  assert.equal(h.dialogs().length, 1); assert.equal(h.observers.size, 2);
  assert.equal(h.document.activeElement, active.querySelector('.hi-stability-close'));
  h.flushClose();
  assert.equal(h.document.activeElement, active.querySelector('.hi-stability-close'));
  assert.equal(h.dialogs().length, 1); assert.equal(h.observers.size, 2);
});

test('owner removal observation includes enclosing shadow roots and outer document', () => {
  const h = harness(); const card = h.owner(); const outer = h.document.body;
  const root = {host: {getRootNode: () => outer}};
  card.getRootNode = () => root;
  h.invoke(card); const [observer] = h.observers;
  assert.ok(observer.targets.has(card.shadowRoot));
  assert.ok(observer.targets.has(root)); assert.ok(observer.targets.has(outer));
  card.remove(); h.flushObservers(); assert.equal(h.dialogs().length, 0);
});

test('Stability inactivity cleanup restores focus and cannot close a reopened snapshot',()=>{
 for(const source of SURFACES){
  const h=harness();const card=h.owner();h.invoke(card,source);
  const first=[...h.timers.values()][0];assert.equal(first.delay,120000);
  h.dialogs()[0].close();assert.equal(h.timers.size,0);
  h.invoke(card,source);first.callback();assert.equal(h.dialogs().length,1);
  const current=[...h.timers.values()][0];current.callback();
  assert.equal(h.dialogs().length,0);assert.equal(h.observers.size,0);assert.equal(h.timers.size,0);assert.equal(h.document.activeElement,card);
 }
});
test('Stability connection loss closes its snapshot and cancels its idle timer',()=>{
 const h=harness();const card=h.owner();h.invoke(card);
 h.connection.dispatchEvent(new Event('disconnected'));
 assert.equal(h.dialogs().length,0);assert.equal(h.timers.size,0);assert.equal(h.observers.size,0);
});


test('a touch opening captures the actual control before native return, even from another card', () => {
  for (const source of SURFACES) {
    const h = harness(), card = h.owner(), other = h.owner();
    const opener = card.shadowRoot.querySelector('#card');
    other.focus();
    h.focusPath.length = 0;
    h.invoke(card, source);
    const close = h.dialogs()[0].querySelector('.hi-stability-close');
    close.dispatchEvent(new Event('click'));
    assert.deepEqual(h.focusPath, [opener, close, opener]);
  }
});

test('loss, replacement, inactive timeout and removal never close onto a stale opener', () => {
  for (const reason of ['location-changed', 'pagehide', 'popstate', 'disconnect', 'rebind', 'hidden', 'removed', 'replace']) {
    const h = harness(), card = h.owner();
    h.invoke(card);
    const dialog = h.dialogs()[0], expire = [...h.timers.values()][0].callback;
    h.focusPath.length = 0;
    if (reason === 'disconnect') h.connection.dispatchEvent(new Event('disconnected'));
    else if (reason === 'rebind') card.dispatchEvent(new Event('hi-stability-owner-changed'));
    else if (reason === 'hidden') { h.document.hidden = true; expire(); h.document.hidden = false; }
    else if (reason === 'removed') { card.shadowRoot.replaceChildren(); h.flushObservers(card.shadowRoot); }
    else if (reason === 'replace') dialog.__hiStabilityDispose(false);
    else h.window.dispatchEvent(new Event(reason));
    assert.equal(h.dialogs().length, 0, reason);
    assert.equal(h.observers.size + h.timers.size, 0, reason);
    assert.deepEqual(h.focusPath, [], reason);
    const next = h.owner(); h.invoke(next);
    const successor = h.dialogs()[0];
    dialog.__hiStabilityDispose(); expire(); dialog.dispatchEvent(new Event('close'));
    assert.equal(h.dialogs()[0], successor);
    assert.equal(h.document.activeElement, successor.querySelector('.hi-stability-close'));
  }
});

test('an invalidated failed opening cannot fall through to Diagnostics', () => {
  const h = harness({showThrows:true, onShow:() => h.window.dispatchEvent(new Event('pagehide'))});
  const card = h.owner();
  let opened = false;
  card.addEventListener('hass-more-info', () => { opened = true; });
  h.invoke(card);
  assert.equal(opened, false);
  assert.equal(h.dialogs().length + h.observers.size + h.timers.size, 0);
});

test('only unmodified scroll input is forwarded from the header', () => {
  const h = harness(), card = h.owner(); h.invoke(card);
  const d = h.dialogs()[0], scroll = d.querySelector('.hi-stability-scroll');
  Object.assign(scroll, {clientHeight:200, scrollHeight:1000, scrollTop:0});
  const send = (target, type, args) => {
    const event = Object.assign(new Event(type, {cancelable:true}), args);
    target.dispatchEvent(event);
    return event.defaultPrevented;
  };
  for (const key of ['Tab','Escape','Enter',' ']) assert.equal(send(d, 'keydown', {key}), false);
  assert.equal(send(d, 'keydown', {key:'End', ctrlKey:true}), false);
  assert.equal(send(d, 'keydown', {key:'PageDown'}), true);
  assert.equal(scroll.scrollTop, 156);
  const header = d.querySelector('.hi-stability-header');
  for (const [deltaMode, distance] of [[0,2],[1,40],[2,400]]) {
    const before = scroll.scrollTop;
    assert.equal(send(header, 'wheel', {deltaX:0, deltaY:2, deltaMode}), true);
    assert.equal(scroll.scrollTop - before, distance);
  }
  assert.equal(send(header, 'wheel', {deltaX:10, deltaY:2}), false);
  assert.equal(send(header, 'wheel', {deltaY:2, ctrlKey:true}), false);
});

test('older selectors and fullscreen do not block the modal or its Diagnostics fallback', () => {
  for (const supported of [false, true]) {
    for (const fullscreen of [false, true]) {
      const h = harness({supported}), card = h.owner(), select = h.document.querySelector;
      h.document.querySelector = selector => {
        if (selector.includes(':modal') && !fullscreen) throw new SyntaxError('Unsupported selector');
        if (fullscreen && selector === ':modal') return h.document.documentElement;
        return select(selector);
      };
      let fallback = 0;
      card.addEventListener('hass-more-info', () => fallback++);
      h.invoke(card);
      assert.equal(h.dialogs().length, supported ? 1 : 0);
      assert.equal(fallback, supported ? 0 : 1);
      h.dialogs()[0]?.close();
      assert.equal(h.observers.size + h.timers.size, 0);
    }
  }
});

test('a failed native opening cannot launch Diagnostics after synchronous loss of context', () => {
  for (const reason of ['opener', 'hidden', 'user', 'permission', 'connection']) {
    const h = harness({showThrows:true, onShow:() => {
      if (reason === 'opener') card.shadowRoot.replaceChildren();
      if (reason === 'hidden') card.shadowRoot.querySelector('#card').hidden = true;
      if (reason === 'user') delete h.hass.user;
      if (reason === 'permission') delete h.hass.states;
      if (reason === 'connection') delete h.hass.connection;
    }});
    const card = h.owner();
    let fallback = false;
    card.addEventListener('hass-more-info', () => { fallback = true; });
    h.invoke(card);
    assert.equal(fallback, false, reason);
    assert.equal(h.dialogs().length + h.observers.size + h.timers.size, 0);
  }
});
