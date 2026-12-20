// Runs in the badge action. Keep all references local to this opening.
const owner = this;
const opener = owner.shadowRoot?.querySelector('#card');
const source = owner.shadowRoot?.querySelector('template.hi-stability-details-template');
const connection = hass?.connection;
const originalUser = hass?.user?.id;
const id = entity?.entity_id;
const entry = entity?.attributes?.ui_revision?.entry;
const route = window.location?.href;
let dashboard, app;
for (let root = owner.getRootNode(); root; root = root.host?.getRootNode()) {
  if (root.host?.localName === 'hui-root') dashboard = root;
  if (root.host?.localName === 'home-assistant') app = root.host;
}
const pendingTab = Symbol.for('humidity_intelligence.stability.pending_tab');
const active = () => !document.hidden && document.hasFocus();
const visible = node => node?.isConnected && node.getClientRects().length > 0
  && getComputedStyle(node).visibility === 'visible' && !node.closest('[hidden],[inert]');
const sameSession = () => {
  const current = app ? app.hass : hass;
  return !!connection && !!originalUser && current?.connection === connection && connection.connected !== false
    && current?.connected !== false && current?.user?.id === originalUser;
};
const sameEntry = () => {
  const states = (app ? app.hass : hass)?.states;
  return !!id && !!states && Object.hasOwn(states, id) && !!states[id]
    && states[id].attributes?.ui_revision?.entry === entry;
};
const currentOwner = () => owner.isConnected && sameSession() && sameEntry() && window.location?.href === route;
// HA can move the same card into a slotted, inert edit wrapper.
const openerPath = () => {
  const path = [];
  for (let node = opener; node; node = node.assignedSlot || node.parentElement || node.getRootNode()?.host) {
    path.push(node);
  }
  return path;
};
const validOpener = (path = openerPath()) => currentOwner() && opener === owner.shadowRoot?.querySelector('#card')
  && visible(opener) && opener.tabIndex >= 0 && !opener.matches(':disabled,[disabled]')
  && !path.some(node => node.matches?.('[hidden],[inert],[aria-hidden="true"],[aria-disabled="true"]'));
// A fullscreen dashboard also matches :modal. Only a dialog owns this path.
// Some clients support showModal before they understand the selector.
const openModal = () => {
  try { return document.querySelector('dialog:modal'); }
  catch (_) { return document.querySelector('dialog[open]'); }
};
const fallback = () => {
  if (active() && validOpener() && !window.__hiBadgeDetailsDispose && !openModal()) {
    owner.dispatchEvent(new CustomEvent('hass-more-info', {
      detail: {entityId:id}, bubbles:true, composed:true,
    }));
  }
};
if (!active() || !currentOwner()) return;
dashboard?.[pendingTab]?.();
window.__hiBadgeDetailsDispose?.(false);
if (window.__hiBadgeDetailsDispose || openModal()) return;
const dialog = document.createElement('dialog');
if (!source || typeof dialog.showModal !== 'function') { fallback(); return; }
if (!validOpener()) return;
dialog.className = 'hi-stability-details';
dialog.setAttribute('data-hi-stability-dialog', '');
dialog.setAttribute('aria-label', 'Stability Score details');
dialog.innerHTML = source.innerHTML;
const button = dialog.querySelector('.hi-stability-close');
const header = dialog.querySelector('.hi-stability-header');
const details = dialog.querySelector('.hi-stability-scroll');
const selectedTab = () => dashboard?.querySelector('[role="tab"][aria-selected="true"]');
const oldTab = selectedTab();
const lifetime = new AbortController();
const {signal} = lifetime;
let idleDispose;
const owns = () => !signal.aborted && window.__hiBadgeDetailsDispose === dispose;
const handover = navigating => {
  // The new selected tab can arrive after the first paint. Only hand
  // over while HA has left focus empty on this same, active dashboard.
  if (!dashboard || !active() || !sameSession()) return;
  const destination = window.location.href;
  const pending = new AbortController();
  const cancel = () => {
    pending.abort();
    if (dashboard[pendingTab] === cancel) delete dashboard[pendingTab];
  };
  dashboard[pendingTab]?.();
  dashboard[pendingTab] = cancel;
  for (const name of ['focusin','pointerdown','keydown','pagehide','blur','popstate','location-changed']) {
    window.addEventListener(name, cancel, {capture:true, signal:pending.signal});
  }
  document.addEventListener('visibilitychange', cancel, {signal:pending.signal});
  let remaining = 6;
  const transfer = () => {
    if (pending.signal.aborted) return;
    if (!active() || !sameSession() || window.location.href !== destination
        || window.__hiBadgeDetailsDispose || openModal()
        || document.activeElement !== document.body) { cancel(); return; }
    const tab = selectedTab();
    if ((!navigating || tab !== oldTab) && visible(tab) && tab.tabIndex >= 0) {
      cancel();
      tab.focus({preventScroll:true});
    } else if (--remaining) requestAnimationFrame(transfer);
    else cancel();
  };
  requestAnimationFrame(transfer);
};
let returnPath;
const observer = new MutationObserver(() => {
  if (!owns()) return;
  if (!sameSession() || !sameEntry()) interrupt();
  else if (window.location?.href !== route) navigate();
  else {
    const path = openerPath();
    if (!dialog.isConnected || !validOpener(path)) invalidate(true);
    else if (path.length !== returnPath.length || path.some((node, i) => node !== returnPath[i])) watchPath(path);
  }
});
function watchPath(path) {
  observer.disconnect();
  returnPath = path;
  for (const root of new Set(path.map(node => node.getRootNode()))) {
    observer.observe(root, {childList:true, subtree:true});
  }
  for (const node of path) observer.observe(node, {
    attributes:true, attributeFilter:['hidden','inert','aria-hidden','aria-disabled','disabled','tabindex','class','style'],
  });
}
function finish(ordinary, transfer = false, navigating = false) {
  if (signal.aborted) return;
  const returnFocus = ordinary && owns() && active() && validOpener() && dialog.isConnected;
  lifetime.abort();
  idleDispose?.();
  observer.disconnect();
  connection?.removeEventListener?.('disconnected', interrupt);
  if (window.__hiBadgeDetailsDispose === dispose) delete window.__hiBadgeDetailsDispose;
  // Native close can focus the saved target synchronously, even before
  // the close event. Detach first if that target is no longer appropriate.
  if (!returnFocus) dialog.remove();
  if (dialog.open) dialog.close();
  dialog.remove();
  if (returnFocus && active() && validOpener() && !window.__hiBadgeDetailsDispose
      && document.activeElement === document.body && !openModal()) {
    opener.focus({preventScroll:true});
  } else if (!returnFocus && transfer) handover(navigating);
}
function dispose(restore = true) { finish(restore); }
function invalidate(transfer = false) { finish(false, transfer); }
function interrupt() { invalidate(); }
function navigate() { finish(false, true, true); }
const dismiss = () => finish(true, true);
dialog.__hiStabilityDispose = dispose;
window.__hiBadgeDetailsDispose = dispose;
for (const name of ['location-changed','popstate']) {
  window.addEventListener(name, navigate, {capture:true, signal});
}
window.addEventListener('pagehide', interrupt, {capture:true, signal});
owner.addEventListener('hi-stability-owner-changed', interrupt, {signal});
connection?.addEventListener?.('disconnected', interrupt);
watchPath(openerPath());
dialog.addEventListener('close', dismiss, {signal});
dialog.addEventListener('cancel', event => {
  if (!event.defaultPrevented && event.cancelable) { event.preventDefault(); dismiss(); }
}, {signal});
button.addEventListener('click', dismiss, {signal});
dialog.addEventListener('click', event => {
  if (event.target !== dialog) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right
      || event.clientY < rect.top || event.clientY > rect.bottom) dismiss();
}, {signal});
const modified = event => event.defaultPrevented || !event.cancelable
  || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;
dialog.addEventListener('keydown', event => {
  if (modified(event) || event.isComposing || (event.target !== button && event.target !== dialog)) return;
  const page = Math.max(1, details.clientHeight - 44);
  const delta = {ArrowDown:40, ArrowUp:-40, PageDown:page, PageUp:-page,
    Home:-details.scrollHeight, End:details.scrollHeight}[event.key];
  if (typeof delta !== 'number') return;
  event.preventDefault();
  details.scrollTop += delta;
}, {signal});
header.addEventListener('wheel', event => {
  if (modified(event) || !event.deltaY || Math.abs(event.deltaX) > Math.abs(event.deltaY)) return;
  const unit = event.deltaMode === 1 ? parseFloat(getComputedStyle(details).lineHeight)
    : event.deltaMode === 2 ? details.clientHeight : 1;
  event.preventDefault();
  details.scrollTop += event.deltaY * unit;
}, {passive:false, signal});
document.body.appendChild(dialog);
try {
  if (owner.shadowRoot.activeElement !== opener) opener.focus({preventScroll:true});
  if (!owns() || !active() || !validOpener() || owner.shadowRoot.activeElement !== opener) {
    invalidate(); return;
  }
  dialog.showModal();
  if (!owns() || !validOpener() || !dialog.isConnected) { invalidate(); return; }
  idleDispose = hiDialogInactivity(dialog, owner, dismiss, connection);
} catch (_) {
  const failed = owns() && !dialog.open;
  invalidate();
  if (failed) fallback();
}
