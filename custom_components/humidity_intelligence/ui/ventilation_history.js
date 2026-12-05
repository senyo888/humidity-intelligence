// Embedded with the guidance element in each export. Use the signed-in user's
// Recorder connection and only the two configured sensors for the chosen graph.
class GuidanceHistory {
  constructor(host) {
    this.host = host;
    const root = host.shadowRoot;
    this.fold = root.querySelector('.hi-trends');
    this.chart = this.fold.querySelector('svg');
    this.status = this.fold.querySelector('[role="status"]');
    this.key = this.fold.querySelector('.hi-trend-key');
    this.retry = this.fold.querySelector('.hi-retry');
    this.metric = 'temperature';
    this.generation = 0;
    this.buttons = this.fold.querySelectorAll('[data-metric]');
    this.fold.addEventListener('toggle', () => this.update());
    for (const button of this.buttons) {
      button.addEventListener('click', () => {
        this.metric = button.dataset.metric;
        this.update();
      });
    }
    this.retry.addEventListener('click', () => { this.reset(); this.update(); });
    this.resize = new ResizeObserver(() => {
      if (this.series && this.chart.clientWidth !== this.width) this.draw();
    });
  }
  reset(defaultMetric = false) {
    this.generation++;
    clearTimeout(this.timer);
    this.request = null;
    this.series = null;
    this.chart.setAttribute('hidden','');
    this.key.hidden = this.retry.hidden = true;
    this.chart.replaceChildren();
    this.status.textContent = '';
    if (defaultMetric) this.metric = 'temperature';
  }
  async update() {
    if (!this.fold.open || !this.host.dialog.open || !this.host.isConnected) {
      if (this.request) this.reset();
      return;
    }
    for (const button of this.buttons) button.setAttribute('aria-pressed', String(button.dataset.metric === this.metric));
    const sources = this.host.data?.history_sources?.[this.metric];
    const bindings = ['house','outdoor'].map(role => {
      const ref = sources?.[role];
      return /^sensor\.[a-z0-9_]+$/.test(ref?.entity_id) && Number.isFinite(ref.since) && ref.since > 0 ? ref : null;
    });
    const signature = JSON.stringify([this.metric,bindings]);
    if (this.request === signature) return;
    this.reset();
    this.request = signature;
    const connection = this.host.link;
    const entityIds = bindings.filter(Boolean).map(ref => ref.entity_id);
    if (!entityIds.length || !connection?.sendMessagePromise) {
      this.status.textContent = 'History sources unavailable for this graph.';
      return;
    }
    const end = Date.now(), start = end - 86400000;
    const generation = this.generation;
    this.status.textContent = 'Loading recorded readings…';
    try {
      // HA retimes a carried-in state to the window boundary. After a slug is
      // reused that can disguise an observation from its former owner.
      const payload = {type:'history/history_during_period', entity_ids:entityIds,
        start_time:new Date(start).toISOString(), end_time:new Date(end).toISOString(),
        include_start_time_state:false, significant_changes_only:false, minimal_response:false, no_attributes:false};
      const response = await Promise.race([connection.sendMessagePromise(payload),
        new Promise((_,reject) => { this.timer = setTimeout(() => reject(new Error('Timeout')),18000); })]);
      if (this.generation !== generation) return;
      if (!response || typeof response !== 'object' || Array.isArray(response)) throw new Error('Invalid history');
      this.start = start; this.end = end;
      this.bindings = bindings;
      this.series = bindings.map(ref => this.read(ref && response[ref.entity_id], ref, start, end));
      this.draw();
    } catch {
      if (this.generation !== generation) return;
      this.status.textContent = 'Recorder history is unavailable.';
      this.retry.hidden = false;
    } finally {
      if (this.generation === generation) clearTimeout(this.timer);
    }
  }
  read(raw, ref, start, end) {
    if (!ref || !Array.isArray(raw)) return [];
    const lower = Math.max(start, ref.since * 1000);
    const rows = [];
    for (const item of raw) {
      const time = (item?.lu ?? item?.lc) * 1000;
      if (!Number.isFinite(time) || time < lower || time > end) continue;
      const attrs = item.a, state = item.s;
      let value = typeof state === 'string' && state.trim() !== '' ? Number(state) : NaN;
      const unit = attrs?.unit_of_measurement;
      if (attrs?.restored || attrs?.assumed_state) value = NaN;
      if (this.metric === 'temperature') {
        if (unit === '°F') value = (value - 32) * 5 / 9;
        else if (unit !== '°C') value = NaN;
      } else if (unit !== '%' || value < 0 || value > 100) value = NaN;
      rows.push({time,value:Number.isFinite(value) ? value : null});
    }
    rows.sort((a,b) => a.time - b.time);
    const result = [];
    for (const row of rows) {
      const prev = result.at(-1);
      if (prev?.time === row.time) {
        if (prev.value !== row.value) prev.value = null;
      } else result.push(row);
    }
    return result;
  }
  draw() {
    const svg = this.chart;
    const unit = this.metric === 'humidity' ? '%' : '°C';
    const fmt = new Intl.NumberFormat(undefined,{maximumFractionDigits:1});
    const clock = new Intl.DateTimeFormat(undefined,{hour:'2-digit',minute:'2-digit'});
    const ranges = this.series.map(rows => {
      let low = Infinity, high = -Infinity;
      for (const {value} of rows) if (value !== null) { low = Math.min(low,value); high = Math.max(high,value); }
      return low <= high ? [low,high] : null;
    });
    this.key.hidden = false;
    ranges.forEach((range,i) => {
      const label = this.key.querySelectorAll('b')[i];
      if (range) label.textContent = [...new Set(range.map(v => fmt.format(v)))].join(' – ') + ' ' + unit;
      else label.textContent = this.bindings[i] ? 'No readings available' : 'Source unavailable';
    });
    if (!ranges.some(Boolean)) {
      this.status.textContent = 'No readings available for this period.';
      svg.setAttribute('hidden','');
      return;
    }
    svg.removeAttribute('hidden');
    // Draw at the actual element width to keep text and stroke widths readable on phones.
    this.width = svg.clientWidth;
    const width = Math.max(180,this.width), left = 42, right = width - 7, top = 13, bottom = 147;
    const min = Math.min(...ranges.flat().filter(Number.isFinite)), max = Math.max(...ranges.flat().filter(Number.isFinite));
    const padding = Math.max(0.5, (max-min)*0.08);
    let low = min - padding, high = max + padding;
    if (this.metric === 'humidity') { low = Math.max(0,low); high = Math.min(100,high); }
    const x = time => left + (time-this.start)/86400000*(right-left);
    const y = value => bottom - (value-low)/(high-low)*(bottom-top);
    const fragment = document.createDocumentFragment();
    const add = (name, attrs, label) => {
      const node = document.createElementNS('http://www.w3.org/2000/svg',name);
      for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,String(v));
      if (label !== undefined) node.textContent = label;
      fragment.append(node);
    };
    svg.setAttribute('viewBox','0 0 '+width+' 175');
    svg.setAttribute('aria-label',(this.metric === 'humidity' ? 'Humidity' : 'Temperature')+' history. '+
      ['House average','Outdoors'].map((s,i) => s+' '+this.key.querySelectorAll('b')[i].textContent).join('. '));
    for (const part of [0,.5,1]) {
      const value = low + part*(high-low), yy = y(value);
      add('line',{x1:left,x2:right,y1:yy,y2:yy,class:'grid'});
      add('text',{x:left-5,y:yy+4,'text-anchor':'end'},fmt.format(value)+unit);
      const t = this.start + part*86400000;
      add('text',{x:x(t),y:168,'text-anchor':part===0?'start':part===1?'end':'middle'},clock.format(t));
    }
    // Recorder states persist until a change. Each unavailable row ends its
    // run. Bucket dense updates by display pixel, keeping both extrema.
    this.series.forEach((rows,i) => {
      const color = i ? 'var(--honey)' : 'var(--aqua)';
      let path = '', previous = null, bucket = [];
      const flush = () => {
        if (!bucket.length) return;
        let minRow = bucket[0], maxRow = bucket[0];
        for (const r of bucket) {
          if (r.value < minRow.value) minRow = r;
          if (r.value > maxRow.value) maxRow = r;
        }
        for (const row of [...new Set([bucket[0],minRow,maxRow,bucket.at(-1)])].sort((a,b)=>a.time-b.time)) {
          const xx = x(row.time).toFixed(2), yy = y(row.value).toFixed(2);
          path += previous === null ? 'M'+xx+' '+yy : 'H'+xx+'V'+yy;
          previous = row;
        }
        bucket = [];
      };
      for (const row of rows) {
        if (row.value === null) {
          flush();
          if (previous) path += 'H'+x(row.time).toFixed(2);
          previous = null;
        } else {
          if (bucket.length && Math.floor(x(bucket[0].time)) !== Math.floor(x(row.time))) flush();
          bucket.push(row);
        }
      }
      flush();
      if (previous) path += 'H'+right;
      if (path) add('path',{d:path,fill:'none',stroke:color,'stroke-width':i?1.8:2.3,'stroke-linejoin':'round',
        'stroke-dasharray':i?'6 3':'none',class:i?'outdoor-series':'house-series'});
    });
    svg.replaceChildren(fragment);
    this.status.textContent = 'Recorded states · '+new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric'}).format(this.start)+
      ' – '+new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric'}).format(this.end);
  }
}
