// The compact card shares the guidance observer, gestures and dialogs with both V2 layouts.
const miniTag = 'hi-ventilation-mini-v39';
if (!customElements.get(miniTag)) {
  customElements.define(miniTag, class extends customElements.get(tag) {
    static view(hass, feed, mode, context) {
      return html`<hi-ventilation-mini-v39 .connection=${hass.connection} .frame=${{hass,feed,mode,context}}></hi-ventilation-mini-v39>`;
    }
    get effortView() { return 'mini'; }
    get logoActionLabel() { return 'Open whole-house indoor target graph'; }
    openLogo() { this.openCompact(this.logo); }
    constructor() {
      super();
      const root = this.shadowRoot;
      const style = document.createElement('style');
      style.textContent = `
        :host { --ink:#eef7ff; --sub:#b0cbd4; --seam:#36535e;
          position:relative; display:grid; box-sizing:border-box; width:100%; min-width:0; align-items:center;
          grid-template-columns:clamp(48px,12vw,62px) minmax(0,1fr); gap:3px clamp(11px,2vw,18px);
          padding:15px clamp(12px,3vw,20px); border:1px solid #3e5966; border-radius:22px;
          color:var(--ink); color-scheme:dark; text-align:start;
          font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
          background:radial-gradient(ellipse at 14% -20%,#2e5360 0%,transparent 57%),linear-gradient(154deg,#192e3a,#101d27 86%); }
        #logo, dialog { pointer-events:auto; }
        .hi-mini-full { position:absolute; inset:0; pointer-events:auto; border:0; border-radius:inherit; padding:0; background:transparent;
          cursor:pointer; touch-action:pan-y; -webkit-tap-highlight-color:transparent; }
        .hi-mini-full:focus-visible { outline:2px solid #b0cbd4; outline-offset:-3px; }
        #logo { position:relative; z-index:1; grid-column:1; grid-row:1 / span 2; width:100%; height:auto; aspect-ratio:1; }
        .face-lines { grid-column:2; min-width:0; z-index:1; pointer-events:none; }
        .face { margin:0; }
        .hi-mini-title { margin:0 0 3px; font-size:12px; font-weight:600; color:var(--sub); }
        #caption { color:var(--ink); font-size:clamp(15px,2.5vw,18px); font-weight:600; letter-spacing:-.025em; line-height:1.25; }
        #source { color:var(--sub); font-size:13px; line-height:1.35; }
        .advice-line { cursor:pointer; }
        .face-lines .advice-line:not([tabindex]) { pointer-events:none; }
        #thermal { margin:.28em 0 0; padding:0; font-size:13px; }
        .face-lines #target { display:none; }
        .hi-mini-readings { grid-column:2; display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,130px),1fr));
          gap:5px 14px; margin-top:5px; padding-top:7px; border-top:1px solid var(--seam); }
        .hi-mini-readings div { min-width:0; }
        .hi-mini-readings small,.hi-mini-readings span { display:block; white-space:normal; overflow-wrap:anywhere; }
        .hi-mini-readings small { color:var(--sub); font-size:11px; }
        .hi-mini-readings span { color:var(--ink); font-size:13px; font-variant-numeric:tabular-nums; }
      `;
      root.append(style);
      const title = document.createElement('div');
      title.className = 'hi-mini-title';
      title.textContent = 'HI Ventilation Guidance';
      root.querySelector('.face-lines').prepend(title);
      const openFull = document.createElement('button');
      openFull.type = 'button';
      openFull.className = 'hi-mini-full';
      openFull.setAttribute('aria-label','Open full ventilation guidance');
      openFull.setAttribute('aria-haspopup','dialog');
      openFull.addEventListener('click', () => this.openFull(openFull));
      for (const line of this.adviceLines) line.addEventListener('click', () => this.openFull(openFull));
      root.append(openFull);
      this.miniReadings = document.createElement('div');
      this.miniReadings.className = 'hi-mini-readings';
      this.miniReadings.innerHTML = '<div><small>House average</small><span></span></div><div><small>Outdoors</small><span></span></div>';
      root.insertBefore(this.miniReadings, this.dialog);
    }
    set observation(value) {
      super.observation = value;
      const [house, outside] = this.miniReadings.children;
      const data = this.data;
      const {pair:outdoor, lastReported} = this.outdoorReading();
      outside.firstChild.textContent = lastReported ? 'Outdoors (last reported)' : 'Outdoors';
      for (const [row,pair] of [[house,data?.indoor], [outside,outdoor]]) {
        const [t,h] = Array.isArray(pair) ? pair : [];
        row.lastChild.textContent = Number.isFinite(t) || Number.isFinite(h) ?
          (Number.isFinite(t) ? t.toLocaleString() + ' °C' : 'Temperature unavailable') + ' · ' +
          (Number.isFinite(h) ? h.toLocaleString() + '% RH' : 'Humidity unavailable') : 'Unavailable';
      }
    }
  });
}
return customElements.get(miniTag).view(hass, verified ? feed : null, entity, context);
