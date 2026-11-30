/* Embedded in the enabled V2 layout. The sensor owns every advisory decision. */
const tag = 'hi-ventilation-header-v6';
if (!customElements.get(tag)) {
  __HI_HISTORY__
  customElements.define(tag, class extends HTMLElement {
    // button-card recompiles the outer expression on each update. Keep the Lit
    // template site stable so a live observation preserves the open room dialog.
    static view(connection, observation) {
      return html`<hi-ventilation-header-v6 .connection=${connection} .observation=${observation}></hi-ventilation-header-v6>`;
    }
    get effortView() { return "full"; }
    constructor() {
      super();
      const root = this.attachShadow({mode:'open'});
      root.innerHTML = __HI_MARKUP__;
      // Keep button-card's outer gesture handler away from native button and
      // select interactions. The browser still owns vertical touch scrolling.
      for (const name of ['touchstart','touchend','touchcancel','pointerdown','pointerup','mousedown','mouseup','click','keydown','keyup']) {
        root.addEventListener(name, event => event.stopPropagation());
      }
      this.onDisconnect = () => { this.observation = null; };
      this.logo = root.querySelector('#logo');
      // WebKit may retain :focus-visible after a touch-opened modal restores focus.
      this.clearPointerFocus = () => this.logo.removeAttribute('data-pointer-focus');
      root.addEventListener('pointerdown', () => this.logo.setAttribute('data-pointer-focus', ''));
      this.logo.querySelector('img').src = 'data:image/png;base64,__HI_LOGO__';
      root.querySelector('.hi-window-mark').src = this.logo.querySelector('img').src;
      this.dialog = root.querySelector('dialog');
      this.fields = Object.fromEntries([...root.querySelectorAll('[data-field]')].map(el => [el.dataset.field, el]));
      const measures = root.querySelector('.hi-eff-measures');
      for (const [key,label] of [['demand','Extraction requested for humidity'], ['fan','Mapped extract fan reported on']]) {
        const row = root.querySelector('template').content.firstElementChild.cloneNode(true);
        row.dataset.measure = key;
        row.querySelector('.hi-eff-row span').textContent = label;
        measures.append(row);
      }
      this.folds = root.querySelectorAll('.hi-fold-toggle');
      for (const toggle of this.folds) {
        toggle.addEventListener('click', () => {
          toggle.setAttribute('aria-expanded', String(toggle.getAttribute('aria-expanded') !== 'true'));
        });
      }
      this.gaugeButton = root.querySelector('#hi-gauges');
      this.gaugeButton.addEventListener('click', () => {
        const gauge = this.gaugeButton.getAttribute('aria-pressed') !== 'true';
        this.gaugeButton.setAttribute('aria-pressed', String(gauge));
        this.gaugeButton.textContent = gauge ? 'Numbers view' : 'Gauge view';
        root.querySelector('.hi-effort').dataset.view = gauge ? 'gauges' : 'numbers';
      });
      this.location = root.querySelector('select');
      this.quick = root.querySelector('.hi-quick');
      this.targetView = root.querySelector('.hi-target-view');
      this.readingsPanel = root.querySelector('.hi-readings');
      this.zoom = root.querySelector('.hi-zoom');
      this.history = new GuidanceHistory(this);
      this.logo.addEventListener('click', () => this.openLogo());
      this.zoom.addEventListener('click', () => this.openCompact(this.zoom));
      root.querySelector('#close').addEventListener('click', () => this.dialog.close());
      root.querySelector('.hi-close-quick').addEventListener('click', () => this.quick.close());
      this.quick.addEventListener('close', () => {
        this.readingsPanel.prepend(this.targetView);
        if (this.isConnected) this.quickOpener?.focus({preventScroll:true});
      });
      this.dialog.addEventListener('close', () => {
        this.history.reset();
        if (this.isConnected) this.fullOpener?.focus({preventScroll:true});
      });
      for (const modal of [this.dialog,this.quick]) {
        modal.addEventListener('click', e => {
          if (e.target !== modal) return;
          const b = modal.getBoundingClientRect();
          if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) modal.close();
        });
      }
      this.location.addEventListener('change', () => { this.renderDialog(); this.dialog.scrollTop = 0; });
      this.chipSelector = ['status','aq','humidity','temperature'].map(id => '#' + id + ' .cv-chip').join(',');
      // Touch browsers can delay :active until release. Track only the touched
      // control and yield immediately when the finger starts scrolling.
      this.endPress = () => {
        this.press?.target.removeAttribute('data-hi-pressed');
        this.press = null;
      };
      this.beginPress = e => {
        this.endPress();
        if (!e.isPrimary || e.button !== 0) return;
        const target = e.composedPath().includes(this.logo) ? this.logo : this.chipFrom(e);
        if (!target) return;
        this.press = {target, id:e.pointerId, x:e.clientX, y:e.clientY};
        target.setAttribute('data-hi-pressed','');
      };
      this.movePress = e => {
        if (this.press?.id === e.pointerId && Math.hypot(e.clientX-this.press.x,e.clientY-this.press.y) > 8) this.endPress();
      };
      this.releasePress = e => { if (this.press?.id === e.pointerId) this.endPress(); };
      this.action = e => {
        const chip = this.chipFrom(e);
        if (!chip) { e.stopImmediatePropagation(); return; }
        if (e.detail?.action === 'tap') chip.focus({preventScroll:true});
      };
      this.keydown = e => {
        const chip = this.chipFrom(e);
        if (!chip) return;
        const hold = e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10');
        if (!hold && !['Enter',' '].includes(e.key)) return;
        e.preventDefault(); e.stopPropagation();
        if (!e.repeat) chip.dispatchEvent(new CustomEvent('action',{detail:{action:hold?'hold':'tap'},bubbles:true,composed:true}));
      };
      this.decorate = () => {
        const surface = this.owner.querySelector('#card');
        if (surface) {surface.tabIndex = -1; surface.setAttribute('role','group');}
        for (const chip of this.owner.querySelectorAll(this.chipSelector)) {
          chip.tabIndex = 0; chip.setAttribute('role','button'); chip.setAttribute('aria-haspopup','dialog');
          chip.setAttribute('aria-keyshortcuts','Shift+F10');
        }
      };
    }
    openLogo() { this.openFull(this.logo); }
    openFull(opener) {
      if (this.dialog.open || this.quick.open) return;
      this.fullOpener = opener;
      this.location.value = '';
      for (const disclosure of this.dialog.querySelectorAll('details')) disclosure.open = false;
      for (const toggle of this.folds) toggle.setAttribute('aria-expanded','false');
      this.history.reset(true);
      this.renderDialog();
      this.dialog.showModal();
      this.dialog.scrollTop = 0;
    }
    openCompact(opener) {
      if (this.quick.open) return;
      if (!this.dialog.open) this.location.value = '';
      this.quickOpener = opener;
      this.renderDialog();
      this.quick.querySelector('.hi-quick-content').append(this.targetView);
      this.quick.showModal();
    }
    connectedCallback() {
      this.history.resize.observe(this.history.chart);
      window.addEventListener('keydown', this.clearPointerFocus, true);
      this.owner = this.getRootNode();
      this.owner.addEventListener('pointerdown', this.beginPress, true);
      window.addEventListener('pointermove', this.movePress, {capture:true, passive:true});
      for (const name of ['pointerup','pointercancel','lostpointercapture']) window.addEventListener(name, this.releasePress, true);
      window.addEventListener('blur', this.endPress);
      this.owner.addEventListener('action', this.action, true);
      this.owner.addEventListener('keydown', this.keydown, true);
      this.observer = new MutationObserver(this.decorate);
      this.observer.observe(this.owner,{childList:true,subtree:true});
      this.decorate();
    }
    disconnectedCallback() {
      window.removeEventListener('keydown', this.clearPointerFocus, true);
      this.history.resize.disconnect();
      this.connection = null;
      this.endPress();
      this.owner.removeEventListener('pointerdown', this.beginPress, true);
      window.removeEventListener('pointermove', this.movePress, true);
      for (const name of ['pointerup','pointercancel','lostpointercapture']) window.removeEventListener(name, this.releasePress, true);
      window.removeEventListener('blur', this.endPress);
      this.owner.removeEventListener('action', this.action, true);
      this.owner.removeEventListener('keydown', this.keydown, true);
      this.observer.disconnect();
      if (this.quick.open) this.quick.close();
      if (this.dialog.open) this.dialog.close();
    }
    chipFrom(event) {
      return event.composedPath().find(el => el.matches?.(this.chipSelector) && el.getRootNode() === this.owner);
    }
    set connection(value) {
      if (this.link === value) return;
      this.link?.removeEventListener?.('disconnected', this.onDisconnect);
      this.history.reset();
      this.link = value;
      this.link?.addEventListener?.('disconnected', this.onDisconnect);
    }
    set observation(value) {
      if (this.link?.connected === false) value = null;
      const previous = this.data?.status;
      this.data = value;
      const state = value?.status;
      this.setAttribute('tone', state === 'adverse' ? 'adverse' :
        ['incomplete','mixed','conditional','uncertain','unknown'].includes(state) || !state ? 'uncertain' : 'original');
      if (previous && previous !== 'adverse' && state === 'adverse' && !matchMedia('(prefers-reduced-motion:reduce)').matches) {
        this.logo.animate([{transform:'none'}, {transform:'translateY(-2px) scale(1.035)'}, {transform:'none'}],
          {duration:260, easing:'ease-out'});
      }
      let headline = value?.face_headline, detail = value?.face_detail;
      if (!headline || !detail) {
        // Saved exports can outlive a backend downgrade or a disconnected feed.
        if (state === 'co') [headline,detail] = ['CO emergency active','Follow the CO alert'];
        else if (state === 'manual') [headline,detail] = ['Manual control is on','Airing advice paused'];
        else if (value) [headline,detail] = ['See airing details','Tap the logo'];
        else [headline,detail] = ['Airing advice unavailable','Check HI connection'];
      }
      this.logo.setAttribute('aria-label','Open indoor and outdoor air. ' + headline + '. ' + detail);
      const caption = this.shadowRoot.querySelector('#caption');
      caption.textContent = headline;
      this.shadowRoot.querySelector('#source').textContent = detail;
      this.shadowRoot.querySelector('#target').textContent = 'Humidity target · ' + (value?.target || 'Unavailable');
      const rows = value?.rooms || [];
      const selected = this.location.value;
      const options = [['','Whole house'], ...rows.map(row => [row.key,row.room])];
      if (this.inventory !== JSON.stringify(options)) {
        this.inventory = JSON.stringify(options);
        this.location.replaceChildren(...options.map(([key,label]) => new Option(label,key)));
        this.location.value = rows.some(row => row.key === selected) ? selected : '';
      }
      if (this.dialog.open || this.quick.open) this.renderDialog();
      this.history.update();
    }
    renderDialog() {
      const data = this.data;
      const room = data?.rooms.find(row => row.key === this.location.value);
      const scope = room || data;
      const f = this.fields;
      const name = room?.room || 'Whole house';
      const caption = scope?.caption || data?.caption || 'Ventilation guidance unavailable';
      f.scope.textContent = name + ' · ' + caption;
      f.reason.textContent = scope?.reason || 'The ventilation guidance sensor is unavailable. Check its connection to Home Assistant.';
      f.houseTone.hidden = !room;
      f.houseTone.textContent = 'Whole house · ' + (data?.caption || 'Unavailable');

      const indoor = room ? room.observed_indoor || room.indoor : data?.indoor;
      const outdoor = data?.observed_outdoor || data?.outdoor;
      const humidity = data?.target_band;
      const temperature = data?.temperature_band;
      const format = new Intl.NumberFormat(undefined,{maximumFractionDigits:1});
      const numerical = v => Number.isFinite(v);
      const completeBand = band => Array.isArray(band) && band.length === 2 && band.every(numerical) && band[1] > band[0];
      const pairLabel = pair => [
        numerical(pair?.[0]) ? format.format(pair[0]) + ' °C' : 'Temperature unavailable',
        numerical(pair?.[1]) ? format.format(pair[1]) + '% RH' : 'Humidity unavailable',
      ].join(' · ');
      const bandLabel = completeBand(temperature) ? temperature.map(v => format.format(v)).join('–') + ' °C' : 'Temperature target unavailable';
      f.band.textContent = (data?.target || 'Humidity target unavailable') + ' · ' + bandLabel;
      f.where.textContent = room?.room || 'HI house average';
      f.indoor.textContent = (room && !room.indoor && indoor?.some(numerical) ? 'Last reported · ' : '') + pairLabel(indoor);
      f.outdoor.textContent = (!data?.outdoor && outdoor?.some(numerical) ? 'Last reported · ' : '') + pairLabel(outdoor);

      const plot = this.shadowRoot.querySelector('.hi-lens');
      plot.hidden = !completeBand(humidity) || !completeBand(temperature);
      this.zoom.hidden = plot.hidden;
      plot.setAttribute('aria-label', name + ' · ' + f.indoor.textContent + '. Outdoors · ' + f.outdoor.textContent);
      for (const [selector,pair] of [['.hi-in',room ? room.indoor : data?.indoor],['.hi-out',data?.outdoor]]) {
        const dot = plot.querySelector(selector);
        dot.hidden = plot.hidden || !numerical(pair?.[0]) || !numerical(pair?.[1]);
        if (dot.hidden) continue;
        // Map either comfort-band edge onto the green circle. Compress outlying readings into the outer ring.
        const x = 2 * (pair[1] - humidity[0]) / (humidity[1] - humidity[0]) - 1;
        const y = 1 - 2 * (pair[0] - temperature[0]) / (temperature[1] - temperature[0]);
        const magnitude = Math.max(Math.abs(x), Math.abs(y));
        const length = Math.hypot(x,y) || 1;
        const radius = magnitude <= 1 ? 23 * magnitude : 23 + 21 * (1 - 1 / magnitude);
        dot.style.left = (50 + radius*x/length) + '%';
        dot.style.top = (50 + radius*y/length) + '%';
      }
      const equivalent = room?.equivalent;
      f.incoming.textContent = Array.isArray(equivalent) && equivalent.length === 2 && equivalent.every(numerical)
        ? room.comparison
        : room ? 'An indoor and an outdoor pair with aligned, qualified samples are needed for this estimate.'
               : data?.comparison || 'Select a room to see how outdoor moisture compares at that room’s temperature.';
      f.sample.textContent = room?.evidence || (!room && !data?.whole_house_qualified && data?.reason) || data?.outdoor_evidence ||
        (room?.direction ? 'This room’s four samples qualified for the moisture comparison.' : scope?.reason || 'Sample evidence unavailable.');
      const directionText = {lower:'Outdoor air contains less moisture', higher:'Outdoor air contains more moisture', overlap:'Moisture ranges overlap'};
      f.comparison.textContent = room?.direction ? directionText[room.direction] : room ? room.comparison || '' : '';
      f.thermal.textContent = room?.thermal || '';
      const pm = scope?.pm25;
      const particle = numerical(pm?.value) ? ' · ' + format.format(pm.value) + ' µg/m³ reported'
        : pm?.configured ? ' · reading unavailable' : ' · unmonitored';
      f.airQuality.textContent = 'Indoor particles (PM2.5)' + particle + '. Outdoor particles and rain at openings are unmonitored.';
      const gated = ['manual','co','priority','unknown'].includes(scope?.status);
      f.optionsNote.textContent = gated ? 'Room options are paused while this HI control state is active.' : room ? ('Room targets · ' + f.band.textContent)
        : 'Select a room to compare airing, warming, cooling and waiting.';
      f.options.hidden = !room || gated;
      if (room) {
        for (const key of ['airing','warming','cooling','waiting']) f[key].textContent = room.options?.[key] || room.reason;
        f.opening.textContent = 'Opening position and rain exposure are unmonitored.';
      }
      f.coverage.textContent = Number.isInteger(data?.qualified_rooms) ?
        data.qualified_rooms + ' of ' + data.included_rooms + ' included rooms qualified' +
        (data.included_rooms < data.configured_rooms ? ' · ' + data.configured_rooms + ' configured' : '') : '';
      const items = !room && data?.rooms?.length ? data.rooms.map(row => {
        const li = document.createElement('li');
        li.textContent = row.room + ' · ' + (!gated && !row.cause && row.option_summary || row.caption || row.reason);
        return li;
      }) : [];
      f.roomSummary.replaceChildren(...items);
      f.roomSummary.hidden = !items.length;
      const views = data?.system_effort_views;
      // An older feed only supported System effort in the full card.
      const showEffort = !!data && (views === undefined ? this.effortView === 'full'
        : Array.isArray(views) && views.includes(this.effortView));
      this.shadowRoot.querySelector('.hi-effort').hidden = !showEffort;
      if (showEffort) this.renderEffort(data.effort);
    }
    renderEffort(effort) {
      const minutes = seconds => seconds === 0 ? '0' : seconds < 6 ? '<0.1' :
        seconds > 3597 && seconds < 3600 ? '>59.9' : String(Math.round(seconds / 6) / 10);
      for (const row of this.shadowRoot.querySelectorAll('[data-measure]')) {
        const measure = effort?.[row.dataset.measure];
        const known = measure?.observed_seconds, active = measure?.active_seconds;
        const valid = Number.isFinite(known) && Number.isFinite(active) && active >= 0 && active <= known && known <= 3600;
        const amount = valid && known > 0 ? minutes(active) : '—';
        row.querySelector('b').textContent = amount === '—' ? 'Unavailable' : amount + ' min';
        row.querySelector('.number').textContent = amount;
        row.querySelector('.hi-history').textContent = valid ?
          minutes(known) + ' min observed · ' + minutes(3600-known) + ' min missing' : 'No observation available for this measure.';
        for (const [selector,seconds] of [['.hi-known-arc',known],['.hi-active-arc',active]]) {
          const arc = row.querySelector(selector);
          arc.style.visibility = valid && seconds > 0 ? 'visible' : 'hidden';
          arc.style.strokeDasharray = (valid ? seconds/60 : 0) + ' 60';
        }
      }
      const context = [];
      for (const [key,label] of [['manual','Manual'],['co','CO'],['aq','AQ']]) {
        const seconds = effort?.context_seconds?.[key];
        if (Number.isFinite(seconds) && seconds > 0) context.push(label + ' ' + minutes(seconds) + ' min');
      }
      this.fields.effortNote.textContent = (context.length ? 'HI context · ' + context.join(' · ') + '. ' : '') +
        'Coverage builds while guidance is loaded. Earlier time and gaps are marked missing.';
    }
  });
}
const feed = states[__HI_FEED__];
const observation = feed?.attributes;
const verified = observation?.schema === 1 && observation.entry === __HI_BINDING__ &&
  !observation.restored && feed.state === observation.status && Array.isArray(observation.rooms);
return customElements.get(tag).view(hass.connection, verified ? observation : null);
