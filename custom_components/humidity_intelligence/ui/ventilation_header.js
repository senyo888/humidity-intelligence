/* Embedded in the enabled V2 layout. The sensor owns every advisory decision. */
const tag = 'hi-ventilation-header-v39';
if (!customElements.get(tag)) {
  __HI_IDLE__
  __HI_HISTORY__
  customElements.define(tag, class extends HTMLElement {
    // button-card recompiles the outer expression on each update. Keep the Lit
    // template site stable so a live observation preserves the open room dialog.
    static view(hass, feed, mode, context) {
      return html`<hi-ventilation-header-v39 data-hi-dashboard .connection=${hass.connection} .frame=${{hass,feed,mode,context}}></hi-ventilation-header-v39>`;
    }
    get effortView() { return "full"; }
    get targetRangeLabel() {
      const target = this.data?.target;
      return typeof target === 'string' ? target.replace(/% RH$/, '%') : '';
    }
    outdoorReading(room) {
      const qualified = typeof room?.outdoor_qualified === 'boolean'
        ? (room.outdoor_qualified ? this.data.observed_outdoor : null) : this.data?.outdoor;
      if (Array.isArray(qualified) && qualified.length === 2 && qualified.every(Number.isFinite)) {
        return {pair:qualified, lastReported:false};
      }
      const observed = this.data?.observed_outdoor;
      const pair = Array.isArray(observed) && observed.length === 2 ? observed : null;
      return {pair, lastReported:pair?.some(Number.isFinite) === true};
    }
    get logoActionLabel() { return 'Open indoor and outdoor air'; }
    constructor() {
      super();
      const root = this.attachShadow({mode:'open'});
      root.innerHTML = __HI_MARKUP__;
      // Keep button-card's outer gesture handler away from native button and
      // select interactions. The browser still owns vertical touch scrolling.
      for (const name of ['touchstart','touchend','touchcancel','pointerdown','pointerup','mousedown','mouseup','click','keydown','keyup']) {
        root.addEventListener(name, event => event.stopPropagation());
      }
      this.onDisconnect = () => {
        this.closeDialogs();
        this.offlineStamp = this.feedStamp;
        this.pauseFeed = null;
        this.endPress();
        if (this.pendingPause) this.finishPause('Connection lost. Check the ventilation advice status.');
        this.blockedFeed = this.feedStamp;
        this.blockedMode = this.modeStamp;
        this.alertMode = null;
        this.observation = null;
      };
      this.logo = root.querySelector('#logo');
      this.adviceLines = [...root.querySelectorAll('.advice-line')];
      this.captionLine = root.querySelector('#caption');
      this.sourceLine = root.querySelector('#source');
      this.thermalLine = root.querySelector('#thermal');
      this.adviceResize = new ResizeObserver(() => {
        for (const line of this.adviceLines) {
          if (line.clientWidth && line.scrollWidth > line.clientWidth) line.tabIndex = 0;
          else line.removeAttribute('tabindex');
        }
      });
      for (const line of this.adviceLines) {
        line.addEventListener('keydown', event => {
          if (!['ArrowLeft','ArrowRight'].includes(event.key) || event.altKey || event.metaKey || event.ctrlKey) return;
          event.preventDefault();
          line.scrollBy({left:event.key === 'ArrowRight' ? 64 : -64});
        });
      }
      // WebKit may retain :focus-visible after a touch-opened modal restores focus.
      this.clearPointerFocus = () => {
        this.logo.removeAttribute('data-pointer-focus');
        this.owner?.host?.removeAttribute('data-hi-chip-pointer');
      };
      root.addEventListener('pointerdown', () => this.logo.setAttribute('data-pointer-focus', ''));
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
      this.pauseButton = root.querySelector('.hi-pause-button');
      this.pauseButton.addEventListener('click', () => this.requestPause(!this.paused));
      this.logo.addEventListener('contextmenu', e => e.preventDefault());
      this.logo.addEventListener('click', e => {
        if (e.detail && this.skipLogoClick) { this.skipLogoClick = false; return; }
        this.openLogo();
      });
      this.zoom.addEventListener('click', () => this.openCompact(this.zoom));
      root.querySelector('#close').addEventListener('click', () => this.dialog.close());
      root.querySelector('.hi-close-quick').addEventListener('click', () => this.quick.close());
      this.quick.addEventListener('close', () => {
        if (this.quick.open) return;
        this.readingsPanel.prepend(this.targetView);
        if (this.dialog.open) this.armIdle(this.dialog);
        if (this.isConnected) this.quickOpener?.focus({preventScroll:true});
      });
      this.dialog.addEventListener('close', () => {
        if (this.dialog.open) return;
        this.pauseNotice = '';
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
      this.evidencePanel = root.querySelector('#hi-evidence');
      this.fields.roomRows.addEventListener('click', event => {
        const button = event.target.closest('button[data-room-key]');
        if (!button) return;
        this.location.value = button.dataset.roomKey;
        this.renderDialog();
        this.evidencePanel.open = true;
        const summary = this.evidencePanel.querySelector('summary');
        summary.style.scrollMarginTop = (this.dialog.querySelector('header').offsetHeight + 12) + 'px';
        summary.focus({preventScroll:true});
        summary.scrollIntoView({block:'start'});
      });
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
        this.skipLogoClick = false;
        if (target !== this.logo) this.owner.host?.setAttribute('data-hi-chip-pointer','');
        this.press = {target, id:e.pointerId, x:e.clientX, y:e.clientY, start:performance.now(), paused:this.paused};
        target.setAttribute('data-hi-pressed','');
      };
      this.movePress = e => {
        if (this.press?.id === e.pointerId && Math.hypot(e.clientX-this.press.x,e.clientY-this.press.y) > 8) this.cancelPress();
      };
      this.cancelPress = () => {
        if (this.press?.target === this.logo) this.skipLogoClick = true;
        this.endPress();
      };
      this.secondPointer = e => { if (!e.isPrimary) this.cancelPress(); };
      this.releasePress = e => {
        const press = this.press;
        if (press?.id !== e.pointerId) return;
        if (e.type !== 'pointerup' || Math.hypot(e.clientX-press.x,e.clientY-press.y) > 8) { this.cancelPress(); return; }
        this.endPress();
        if (press.target === this.logo && performance.now() - press.start >= 550) {
          this.skipLogoClick = true;
          if (press.paused === this.paused) this.requestPause(!press.paused);
        }
      };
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
    get paused() { return this.pauseFeed?.attributes.airing_advice_paused; }
    get pausedAlertMessage() {
      return 'Ventilation advice is paused. The logo stays red until the alert clears.';
    }
    notifyPause(message) {
      if (!this.isConnected) return;
      const notice = this.shadowRoot.querySelector('.hi-pause-notice');
      clearTimeout(this.noticeTimer);
      if (this.dialog.open) {
        notice.hidePopover?.();
        notice.textContent = '';
        this.pauseNotice = message;
        this.fields.pauseNote.textContent = message;
        this.noticeTimer = setTimeout(() => { this.pauseNotice = ''; this.renderDialog(); }, 8500);
        return;
      }
      notice.textContent = message;
      notice.showPopover?.();
      this.noticeTimer = setTimeout(() => { notice.hidePopover?.(); notice.textContent = ''; }, 8500);
    }
    finishPause(message) {
      clearTimeout(this.pendingPause?.timer);
      this.pendingPause = null;
      this.syncPauseButton();
      this.notifyPause(message);
    }
    syncPauseButton() {
      this.pauseButton.disabled = typeof this.paused !== 'boolean' || !!this.pendingPause;
      this.pauseButton.textContent = this.paused ? 'Resume ventilation advice' : 'Pause ventilation advice';
    }
    async requestPause(desired) {
      if (this.pendingPause) return;
      if (!this.pauseFeed || this.link?.connected === false) {
        this.notifyPause('The ventilation advice control is unavailable.'); return;
      }
      if (desired === this.paused) return;
      const request = {desired, timer:setTimeout(() => this.finishPause('Change unconfirmed. Check the ventilation advice status.'), 10000)};
      this.pendingPause = request;
      this.syncPauseButton();
      try {
        await this.hass.callService('humidity_intelligence', 'set_airing_advice_paused', {
          entity_id:this.pauseFeed.entity_id, binding:this.pauseFeed.attributes.entry, paused:desired
        });
      } catch {
        if (this.pendingPause === request) this.finishPause('Could not change ventilation advice. Check your connection and permissions.');
      }
    }
    openFull(opener) {
      if (this.dialog.open || this.quick.open) return;
      this.pauseNotice = '';
      this.fullOpener = opener;
      this.location.value = '';
      for (const disclosure of this.dialog.querySelectorAll('details')) disclosure.open = false;
      for (const toggle of this.folds) toggle.setAttribute('aria-expanded','false');
      this.history.reset(true);
      this.renderDialog();
      this.dialog.showModal();
      this.armIdle(this.dialog);
      this.dialog.scrollTop = 0;
    }
    openCompact(opener) {
      if (this.quick.open) return;
      if (!this.dialog.open) this.location.value = '';
      this.quickOpener = opener;
      this.renderDialog();
      this.quick.querySelector('.hi-quick-content').append(this.targetView);
      this.quick.showModal();
      this.armIdle(this.quick);
    }
    armIdle(modal) {
      this.stopIdle?.();
      this.stopIdle = hiDialogInactivity(modal, this, () => this.closeDialogs(), this.link);
    }
    closeDialogs() {
      this.stopIdle?.();
      if (this.quick.open) this.quick.close();
      if (this.dialog.open) this.dialog.close();
    }
    connectedCallback() {
      this.history.resize.observe(this.history.chart);
      for (const line of this.adviceLines) {
        this.adviceResize.observe(line);
        this.adviceResize.observe(line.firstElementChild);
      }
      window.addEventListener('keydown', this.clearPointerFocus, true);
      this.owner = this.getRootNode();
      this.owner.addEventListener('pointerdown', this.beginPress, true);
      window.addEventListener('pointermove', this.movePress, {capture:true, passive:true});
      window.addEventListener('pointerdown', this.secondPointer, true);
      for (const name of ['pointerup','pointercancel','lostpointercapture']) window.addEventListener(name, this.releasePress, true);
      window.addEventListener('blur', this.cancelPress);
      this.owner.addEventListener('action', this.action, true);
      this.owner.addEventListener('keydown', this.keydown, true);
      this.observer = new MutationObserver(this.decorate);
      this.observer.observe(this.owner,{childList:true,subtree:true});
      this.decorate();
    }
    disconnectedCallback() {
      window.removeEventListener('keydown', this.clearPointerFocus, true);
      this.history.resize.disconnect();
      this.adviceResize.disconnect();
      this.connection = null;
      this.endPress();
      clearTimeout(this.noticeTimer);
      clearTimeout(this.pendingPause?.timer);
      this.pendingPause = null;
      this.owner.host?.removeAttribute('data-hi-chip-pointer');
      this.owner.removeEventListener('pointerdown', this.beginPress, true);
      window.removeEventListener('pointermove', this.movePress, true);
      window.removeEventListener('pointerdown', this.secondPointer, true);
      for (const name of ['pointerup','pointercancel','lostpointercapture']) window.removeEventListener(name, this.releasePress, true);
      window.removeEventListener('blur', this.cancelPress);
      this.owner.removeEventListener('action', this.action, true);
      this.owner.removeEventListener('keydown', this.keydown, true);
      this.observer.disconnect();
      this.closeDialogs();
    }
    setAdviceLine(line, text, key = text) {
      const sameAdvice = line.dataset.scrollKey === key;
      if (sameAdvice && line.firstElementChild.textContent === text) return;
      const position = sameAdvice ? line.scrollLeft : 0;
      line.firstElementChild.textContent = text;
      line.hidden = !text;
      line.dataset.scrollKey = key;
      line.scrollLeft = position;
    }
    chipFrom(event) {
      return event.composedPath().find(el => el.matches?.(this.chipSelector) && el.getRootNode() === this.owner);
    }
    set connection(value) {
      if (this.link === value) return;
      if (this.link) this.onDisconnect();
      this.link?.removeEventListener?.('disconnected', this.onDisconnect);
      this.history.reset();
      this.link = value;
      this.link?.addEventListener?.('disconnected', this.onDisconnect);
    }
    set frame({hass, feed, mode, context}) {
      if (this.link?.connected === false) return;
      this.hass = hass;
      this.feedStamp = feed?.last_updated || feed;
      const previousPaused = this.paused;
      this.pauseFeed = this.feedStamp !== this.offlineStamp && typeof feed?.attributes.airing_advice_paused === 'boolean' ? feed : null;
      this.modeStamp = mode?.last_updated || mode;
      let observation = this.blockedFeed && this.blockedFeed === this.feedStamp ? null : feed?.attributes || null;
      const previousAlert = this.alertMode;
      this.alertMode = !(this.blockedMode && this.blockedMode === this.modeStamp) && !mode?.attributes?.restored &&
        ['alert','co_emergency'].includes(mode?.state) ? mode.state : null;
      // The control lane can stay in alert while the affected rooms change.
      const rows = context?.attributes?.alert_telemetry;
      const identity = Array.isArray(rows) ? rows.map(row => [row?.trigger_type, row?.sensor, row?.room]) : context?.state;
      const contextKey = JSON.stringify(identity);
      const nativeKey = this.alertMode && JSON.stringify([this.alertMode, mode?.attributes?.display]);
      const accepted = this.acceptedAlert;
      if (accepted && accepted.feed === this.feedStamp &&
          (accepted.context !== contextKey || (accepted.native && accepted.native !== nativeKey))) {
        this.blockedFeed = this.feedStamp;
        observation = null;
      }
      // A native alert can arrive ahead of the observer. Withdraw the older window advice.
      if (this.alertMode && observation?.status !== 'co' &&
          !(this.alertMode === 'alert' && observation?.status === 'priority' && observation?.cause === 'alert')) {
        this.blockedFeed = this.feedStamp;
        observation = null;
      }
      const alertFeed = observation?.cause === 'alert' || observation?.status === 'co';
      this.acceptedAlert = alertFeed ? {context:contextKey, native:nativeKey, feed:this.feedStamp} : null;
      if (previousAlert !== this.alertMode || previousPaused !== this.paused || observation !== this.data) this.observation = observation;
      if (this.pendingPause && this.pendingPause.desired === this.paused) {
        const red = this.getAttribute('tone') === 'red';
        this.finishPause(this.paused ? (red ? this.pausedAlertMessage : 'Ventilation advice is paused. Hold the logo again to resume.') :
          (red ? 'Ventilation advice resumed. The active alert keeps the logo red.' : 'Ventilation advice resumed.'));
      }
    }
    set observation(value) {
      if (this.link?.connected === false) value = null;
      const previous = this.getAttribute('tone');
      this.data = value;
      const state = value?.status;
      const alert = this.link?.connected === false ? null : this.alertMode;
      const coEmergency = state === 'co' || alert === 'co_emergency';
      const tone = coEmergency || value?.cause === 'alert' || alert ? 'red' : this.paused ? 'purple' : value?.logo_tone ||
        ({conditional:'gold',steady:'blue',adverse:'rust'}[state] || 'grey');
      this.setAttribute('tone', tone);
      if (previous && previous !== 'gold' && tone === 'gold' && !matchMedia('(prefers-reduced-motion:reduce)').matches) {
        this.logo.animate([{transform:'none'}, {transform:'translateY(-2px) scale(1.035)'}, {transform:'none'}],
          {duration:260, easing:'ease-out'});
      }
      let headline = value?.logo_headline || value?.face_headline, detail = value?.logo_detail ?? value?.face_detail;
      if (coEmergency) [headline,detail] = ['CO emergency active','Follow the CO alert'];
      else if (alert || value?.cause === 'alert') [headline,detail] = ['HI alert active',
        this.paused ? 'Ventilation advice paused' : value?.alert_airing?.detail || (value?.alert_airing ? this.alertWindowDetail(value) : '')];
      else if (this.paused) [headline,detail] = ['Ventilation advice paused','Hold logo to resume'];
      if (!headline || detail == null) {
        // Saved exports can outlive a backend downgrade or a disconnected feed.
        if (state === 'manual') [headline,detail] = ['Manual control is on','Ventilation advice paused'];
        else if (value) [headline,detail] = ['See ventilation guidance','Tap the logo'];
        else [headline,detail] = ['Window advice unavailable','Check HI connection'];
      }
      // The native reason already appears on the panel. Older feeds also supply this generic prompt.
      if (detail === 'Check Current Air Control') detail = '';
      const thermalDetail = tone === 'rust' ? value?.logo_thermal_detail || '' : '';
      this.logo.setAttribute('aria-label',[this.logoActionLabel, headline, detail, thermalDetail].filter(Boolean).join('. '));
      this.logo.title = this.logoActionLabel + (this.pauseFeed ? '. Hold to ' + (this.paused ? 'resume' : 'pause') + ' ventilation advice.' : '');
      this.syncPauseButton();
      this.setAdviceLine(this.captionLine, headline);
      const action = value?.alert_airing;
      const sourceKey = detail === action?.detail ? JSON.stringify(action.rooms?.map(row => [row.key, row.action]) || detail) : detail;
      this.setAdviceLine(this.sourceLine, detail, sourceKey);
      this.sourceLine.title = detail;
      this.setAdviceLine(this.thermalLine, thermalDetail);
      this.shadowRoot.querySelector('#target-value').textContent = this.targetRangeLabel || 'Unavailable';
      const rows = value?.rooms || [];
      const selected = this.location.value;
      const options = [['','Whole house'], ...rows.map(row => [row.key,row.display_name || row.room])];
      if (this.inventory !== JSON.stringify(options)) {
        this.inventory = JSON.stringify(options);
        this.location.replaceChildren(...options.map(([key,label]) => new Option(label,key)));
        this.location.value = rows.some(row => row.key === selected) ? selected : '';
      }
      if (this.dialog.open || this.quick.open) this.renderDialog();
      this.history.update();
    }
    alertWindowDetail(value) {
      const rooms = value.alert_airing.rooms || [];
      if (rooms.length === 1) {
        const row = value.rooms?.find(room => room.key === rooms[0].key);
        const name = row?.display_name || row?.room || rooms[0].room;
        if (name) return 'Advice · ' + name;
      }
      return rooms.length > 1 ? 'Advice · Check ' + rooms.length + ' rooms' : 'Check ventilation guidance';
    }
    renderDialog() {
      const data = this.data;
      const room = data?.rooms.find(row => row.key === this.location.value);
      const scope = room || data;
      const f = this.fields;
      this.shadowRoot.querySelector('.hi-airing-callout').toggleAttribute('data-house', !room);
      const name = room?.display_name || room?.room || 'Whole house';
      const nativeCaption = this.alertMode === 'co_emergency' ? 'CO emergency active' : 'HI alert active';
      const nativeReason = this.alertMode === 'co_emergency' ? 'Follow the CO alert in Current Air Control.' :
        'See Current Air Control for HI’s response to this alert.';
      const co = this.alertMode === 'co_emergency' || data?.status === 'co';
      const moistureAdvice = !co && this.paused === false && data?.status === 'priority' && data.cause === 'alert';
      const affectedRoom = moistureAdvice && room?.alert_scope === 'affected_room';
      const houseCaption = data?.house_caption || data?.caption;
      const caption = room?.window_headline || room?.caption || houseCaption || (this.alertMode ? nativeCaption : 'Ventilation guidance unavailable');
      f.scope.textContent = name + ' · ' + (affectedRoom ? 'Moisture alert' : caption);
      f.reason.textContent = (!room && data?.house_note) || scope?.reason || (this.alertMode ? nativeReason :
        'The ventilation guidance sensor is unavailable. Check its connection to Home Assistant.');
      f.thermalAdvice.textContent = room ? '' : this.thermalLine.textContent;
      f.thermalAdvice.hidden = !f.thermalAdvice.textContent;
      const otherRoom = moistureAdvice && room?.alert_scope === 'other_room';
      const corrective = moistureAdvice ? data.alert_airing : null;
      const advice = room ? corrective?.rooms?.find(row => row.key === room.key)?.text : corrective?.text;
      let correction = advice || '';
      const needsOpening = row => row.status === 'conditional' &&
        !['watching','improving','check_positions'].includes(row.window_action);
      const routine = otherRoom || (data && !this.alertMode && !this.paused && !['priority','unknown','manual','co'].includes(data.status));
      if (routine && room?.window_message) {
        correction = room.window_message;
        if (needsOpening(room)) correction += ' Check outdoor air quality and rain first.';
      } else if (routine) {
        if (scope?.status === 'conditional' && (room ? needsOpening(room) : data.whole_house_qualified === true && data.rooms.every(needsOpening))) {
          correction = 'Before opening windows, check the room temperature, outdoor air quality and rain.';
        } else if (!room && data?.rooms.some(needsOpening)) {
          correction = 'Choose a room to see its window advice.';
        }
      }
      f.correction.textContent = correction;
      f.correction.hidden = !f.correction.textContent;
      f.pauseNote.textContent = this.pauseNotice || (this.paused && this.getAttribute('tone') === 'red' ? this.pausedAlertMessage :
        (this.pauseFeed ? 'This setting applies to window advice on all HI cards. Equipment follows its own control settings.' : 'The ventilation advice control is unavailable.'));
      f.houseTone.hidden = !room;
      f.houseTone.textContent = 'Whole house · ' + (houseCaption || 'Unavailable');

      const indoor = room ? room.observed_indoor || room.indoor : data?.indoor;
      const {pair:outdoor, lastReported} = this.outdoorReading(room);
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
      f.band.textContent = (this.targetRangeLabel || 'Target humidity unavailable') + ' · ' + bandLabel;
      f.where.textContent = room?.reading_source || room?.room || 'HI house average';
      f.indoor.textContent = (room && !room.indoor && indoor?.some(numerical) ? 'Last reported · ' : '') + pairLabel(indoor);
      f.outdoor.textContent = pairLabel(outdoor);
      this.targetView.toggleAttribute('data-last-reported', lastReported);

      const plot = this.shadowRoot.querySelector('.hi-lens');
      plot.hidden = !completeBand(humidity) || !completeBand(temperature);
      this.zoom.hidden = plot.hidden;
      let indoorInTarget = false;
      for (const [selector,pair] of [['.hi-in',room ? room.indoor : data?.indoor],['.hi-out',outdoor]]) {
        const dot = plot.querySelector(selector);
        dot.hidden = plot.hidden || !numerical(pair?.[0]) || !numerical(pair?.[1]);
        if (dot.hidden) continue;
        // Map either comfort-band edge onto the inner circle. Compress outlying readings into the outer ring.
        const x = 2 * (pair[1] - humidity[0]) / (humidity[1] - humidity[0]) - 1;
        const y = 1 - 2 * (pair[0] - temperature[0]) / (temperature[1] - temperature[0]);
        const magnitude = Math.max(Math.abs(x), Math.abs(y));
        if (selector === '.hi-in') indoorInTarget = magnitude <= 1;
        const length = Math.hypot(x,y) || 1;
        // The outer centre limit (41% of the plate) leaves room for the 25px marker and the rim.
        const radius = magnitude <= 1 ? 23 * magnitude : 23 + 18 * (1 - 1 / magnitude);
        dot.style.left = (50 + radius*x/length) + '%';
        dot.style.top = (50 + radius*y/length) + '%';
      }
      plot.toggleAttribute('data-indoor-in-target', indoorInTarget);
      plot.setAttribute('aria-label', name + ' · ' + f.indoor.textContent + (indoorInTarget ? ' · Within indoor target' : '') +
        '. Outdoors · ' + (lastReported ? 'Last reported · ' : '') + f.outdoor.textContent + '. Indoor target · ' + f.band.textContent);
      // The observer owns the room verdict. Reported numbers can remain visible while advice waits.
      const rows = room ? [] : data?.rooms || [];
      const tableRow = (name, values) => {
        const tr = document.createElement('tr'), label = document.createElement('th');
        label.scope = 'row'; label.textContent = name; tr.append(label);
        for (const value of values) {
          const cell = tr.insertCell(); cell.textContent = value;
        }
        return tr;
      };
      const measurement = (v, unit) => numerical(v) ? format.format(v) + unit : '—';
      const roomRows = [], estimates = [];
      for (const row of rows) {
        const pair = row.indoor || row.observed_indoor, label = row.display_name || row.room;
        const note = row.window_message || row.airing_note || row.caption || 'Advice unavailable';
        const tr = tableRow(label,[measurement(pair?.[0], ' °C'),measurement(pair?.[1], '%'),note]);
        const roomButton = document.createElement('button');
        roomButton.type = 'button';
        roomButton.className = 'hi-room-link';
        roomButton.dataset.roomKey = row.key;
        roomButton.textContent = label;
        roomButton.setAttribute('aria-label', label + ' · View room evidence');
        tr.cells[0].replaceChildren(roomButton);
        for (const cell of [tr.cells[1],tr.cells[2]]) {
          cell.dataset.reading = '';
          if (cell.textContent === '—') cell.setAttribute('aria-label','Unavailable');
        }
        if (moistureAdvice && row.alert_scope === 'affected_room') {
          const tag = document.createElement('small'); tag.textContent = 'Moisture alert'; tr.cells[0].append(tag);
        }
        if (!row.indoor && pair?.some(numerical)) {
          const tag = document.createElement('small'); tag.textContent = 'Last reported'; tr.cells[0].append(tag);
        }
        tr.cells[3].dataset.verdict = row.status;
        roomRows.push(tr);
        const range = row.equivalent;
        if (row.indoor && Array.isArray(range) && range.length === 2 && range.every(numerical) && range[0] <= range[1]) {
          const estimate = range[0] === range[1] ? measurement(range[0],'%') :
            format.format(range[0]) + '–' + measurement(range[1],'%');
          estimates.push(tableRow(label,[measurement(row.indoor[0],' °C'),row.saturation_note || estimate]));
        }
      }
      const focusedKey = this.shadowRoot.activeElement?.dataset.roomKey;
      f.roomRows.replaceChildren(...roomRows);
      if (focusedKey) {
        const button = [...f.roomRows.querySelectorAll('button')].find(el => el.dataset.roomKey === focusedKey);
        button?.focus({preventScroll:true});
      }
      f.roomOverview.hidden = !roomRows.length;
      f.outsideSummary.textContent = 'Outdoors' + (lastReported ? ' (last reported)' : '') + ' · ' + pairLabel(outdoor);
      f.estimateRows.replaceChildren(...estimates);
      f.estimates.hidden = !estimates.length;
      const equivalent = room?.equivalent;
      f.incoming.textContent = Array.isArray(equivalent) && equivalent.length === 2 && equivalent.every(numerical)
        ? room.comparison
        : room ? 'For this estimate, HI needs indoor and outdoor temperature and humidity readings it can compare.'
               : estimates.length ? 'Estimated humidity of outdoor air once it reaches each room’s temperature. The room itself changes as the air mixes.'
               : data?.comparison || 'Select a room to compare indoor and outdoor moisture.';
      f.sample.textContent = room?.evidence || (!room && !data?.whole_house_qualified && data?.reason) || data?.outdoor_evidence ||
        (room?.direction ? 'This room’s samples qualified for the moisture comparison.' : scope?.reason || 'Sample evidence unavailable.');
      const basis = room?.timing_basis || data?.timing_basis;
      const timingNotes = {
        mixed: 'Timing varies by room. Select a room to see whether HI uses sample times, verified reports or value changes for its readings.',
        value_change: 'Based on value changes. HI uses the time Home Assistant saw each temperature or humidity value change. Every change must be at most 15 minutes old, with no more than ten minutes between the first and last.',
        ha_report: 'HI checks each report time at both the bridge and Home Assistant. Each report must be at most 15 minutes old, with no more than ten minutes between the first and last.',
        physical_sample: 'HI uses the times of the physical samples. They must be no more than 15 minutes old and taken within ten minutes of each other.',
      };
      f.timingBasis.textContent = timingNotes[basis] || 'The timing source for these readings is unavailable.';
      this.evidencePanel.querySelector('summary').textContent = (room ? name + ' · ' : '') + 'Calculation and sample evidence';
      const notes = new Set((room ? [room] : rows).flatMap(row => Array.isArray(row.timing_details) ? row.timing_details : []));
      f.clockNotes.replaceChildren(...Array.from(notes, note => {
        const item = document.createElement('li'); item.textContent = note; return item;
      }));
      f.clockEvidence.hidden = !notes.size;
      const directionText = {lower:'Outdoor air contains less moisture', higher:'Outdoor air contains more moisture', overlap:'Moisture levels are similar'};
      f.comparison.textContent = room?.direction ? directionText[room.direction] : room ? room.comparison || '' : '';
      f.thermal.textContent = room?.thermal || '';
      const pm = scope?.pm25;
      const particle = numerical(pm?.value) ? ' · ' + format.format(pm.value) + ' µg/m³ reported'
        : pm?.configured ? ' · reading unavailable' : ' · unmonitored';
      f.airQuality.textContent = 'Indoor particles (PM2.5)' + particle + '. Outdoor particles and rain at openings are unmonitored.';
      const gated = !otherRoom && (this.paused || this.alertMode || moistureAdvice || ['manual','co','priority','unknown'].includes(scope?.status));
      f.optionsVerdict.textContent = !gated && room?.option_summary || '';
      f.optionsVerdict.hidden = !f.optionsVerdict.textContent;
      let optionsNote;
      if (co) optionsNote = 'Follow the CO emergency alert in Current Air Control.';
      else if (this.paused) optionsNote = 'Ventilation advice is paused. Hold the logo to resume.';
      else if (moistureAdvice && !otherRoom) {
        if (!room) optionsNote = 'Choose a room to see its window advice during the alert.';
        else if (advice) optionsNote = room.airing_note || 'Brief venting may help lower humidity here.';
        else if (room.airing_note && room.airing_note !== room.caption) optionsNote = room.airing_note;
        else optionsNote = (!room.direction && room.evidence) || 'HI hasn’t confirmed that venting would help this room during the alert.';
      } else if (gated) optionsNote = scope?.reason || 'Room advice is waiting for current HI control information.';
      else optionsNote = room ? name + ' · ' + f.band.textContent : 'Select a room to compare venting, warming, cooling and waiting.';
      f.optionsNote.textContent = optionsNote;
      f.options.hidden = !room || gated;
      f.positions.hidden = !room;
      if (room) {
        for (const key of ['airing','warming','cooling','waiting']) f[key].textContent = key === 'airing' && room.window_message ?
          [room.window_message, room.options?.airing].filter(Boolean).join(' ') : room.options?.[key] || room.reason;
        const positions = {closed:'Closed', open_confirmed:'Open', open_unconfirmed:'Open · unconfirmed',
          unavailable:'Contact unavailable', no_sensor:'No sensor', check_mapping:'Check opening settings'};
        const openings = Array.isArray(room.openings) ? room.openings : [];
        f.opening.replaceChildren(...openings.map(opening => {
          const line = document.createElement('div');
          line.textContent = opening.name + ' · ' + (positions[opening.position] || 'Position unavailable');
          if (opening.suggest_close === true) line.textContent += ' · Consider closing';
          return line;
        }));
        if (!openings.length) f.opening.textContent = 'No opening contacts configured for this room.';
      }
      f.coverage.textContent = Number.isInteger(data?.qualified_rooms) ?
        data.qualified_rooms + ' of ' + data.included_rooms + ' included rooms qualified' +
        (data.included_rooms < data.configured_rooms ? ' · ' + data.configured_rooms + ' configured' : '') : '';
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
const context = states[__HI_CONTEXT__];
const feed = states[__HI_FEED__];
const observation = feed?.attributes;
const verified = observation?.schema === 1 && observation.entry === __HI_BINDING__ &&
  !observation.restored && feed.state === observation.status && Array.isArray(observation.rooms);
__HI_VIEW__
