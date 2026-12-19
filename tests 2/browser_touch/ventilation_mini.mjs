import assert from 'node:assert/strict';
import {swipeAdvice} from './advice_scroll.mjs';
import {checkOutdoorMarker} from './outdoor_marker.mjs';

async function checkRoomAdviceScope(page, cards) {
  const feedId = 'sensor.hi_ventilation_guidance';
  const original = await page.evaluate(id => fixture.hass.states[id], feedId);
  const viewport = page.viewportSize();
  const roomName = 'Ground floor multipurpose family room with a separate seating area';
  const rooms = [
    {key:'one',room:roomName,status:'conditional'},
    {key:'two',room:'Second room',status:'adverse',openings:[
      {name:'Side <window>',position:'open_confirmed',suggest_close:true},
      {name:'Exterior door',position:'closed',suggest_close:false},
      {name:'High window',position:'no_sensor',suggest_close:false},
    ]},
  ];
  const prompt = 'Before opening windows, check the room temperature, outdoor air quality and rain.';
  async function publish(status, attrs) {
    await page.evaluate(({id, base, status, attrs}) => {
      fixture.setState(id, status, {...base, status, ...attrs});
    }, {id:feedId, base:original.attributes, status, attrs});
  }
  try {
    for (const [card, open] of cards) {
      const compact = await card.evaluate(el => el.localName.includes('mini'));
      async function openFull() {
        if (compact) {
          const box = await open.boundingBox();
          await open.tap({position:{x:box.width / 2, y:8}});
        } else {
          await open.tap();
        }
      }
      await page.setViewportSize(viewport);
      await publish('conditional', {rooms:[rooms[0]], whole_house_qualified:true, logo_tone:'gold'});
      await openFull();
      const full = card.getByRole('dialog',{name:'Indoor and outdoor air'});
      const location = full.getByRole('combobox',{name:'Location'});
      const correction = full.locator('[data-field=correction]');
      await correction.getByText(prompt,{exact:true}).waitFor();
      for (const status of ['mixed','incomplete']) {
        await publish(status, {rooms, whole_house_qualified:status === 'mixed', logo_tone:'gold'});
        await correction.getByText('Choose a room to see its window advice.',{exact:true}).waitFor();
        await location.selectOption('one');
        await correction.getByText(prompt,{exact:true}).waitFor();
        const openings = full.locator('[data-field=opening]');
        assert.match(await openings.textContent(), /No opening contacts configured/);
        await location.selectOption('two');
        const lines = await openings.locator('div').allTextContents();
        assert.deepEqual(lines, ['Side <window> · Open · Consider closing','Exterior door · Closed','High window · No sensor']);
        assert.equal(await openings.locator('window').count(), 0);
        await correction.waitFor({state:'hidden'});
        await location.selectOption('');
      }
      await full.getByRole('button',{name:'Close',exact:true}).tap();
      await page.setViewportSize({width:320,height:viewport.height});
      const named = 'Consider closing the exterior door to the enclosed garden';
      const reason = 'Outdoor air is too cold';
      await publish('adverse', {rooms,logo_tone:'rust',logo_headline:named,logo_detail:reason});
      const headline = card.locator('#caption[tabindex="0"]').filter({hasText:named});
      await headline.waitFor();
      assert.equal(await card.locator('#source').textContent(), reason);
      await headline.press('ArrowRight');
      assert.ok(await headline.evaluate(el => el.scrollLeft > 0), 'long opening names can be read');
      assert.equal(await card.locator('dialog[open]').count(), 0);
      const estimate = 'Warming could bring humidity into range in 7 rooms and closer in 1 more';
      await publish('incomplete', {rooms, whole_house_qualified:false, logo_tone:'rust',
        logo_headline:'Cold limits venting',logo_detail:'8 of 9 rooms above target',logo_thermal_detail:estimate});
      const faceDetail = card.locator('#source');
      await faceDetail.getByText('8 of 9 rooms above target',{exact:true}).waitFor();
      assert.ok(await faceDetail.evaluate(el => el.scrollWidth <= el.clientWidth + 1), 'majority count fits at 320px');
      const thermal = card.locator('#thermal');
      await thermal.getByText(estimate,{exact:true}).waitFor();
      const track = thermal.locator('span');
      await card.locator('#thermal[tabindex="0"]').waitFor();
      const chromium = page.context().browser().browserType().name() === 'chromium';
      const offset = () => thermal.evaluate(el => el.scrollLeft);
      const end = await thermal.evaluate(el => el.scrollWidth - el.clientWidth);
      assert.ok(end > 1);
      assert.equal(await offset(), 0);
      assert.equal(await track.evaluate(el => el.getAnimations().length), 0);
      assert.equal(await track.evaluate(el => {
        const range = document.createRange();
        range.selectNodeContents(el);
        return range.getClientRects().length;
      }), 1);
      async function scrollToEdge(forward) {
        for (let i = 0; i < 12 && Math.abs(await offset() - (forward ? end : 0)) > 1; i++) {
          if (chromium) await swipeAdvice(page, thermal, forward ? 'forward' : 'back');
          else await thermal.press(forward ? 'ArrowRight' : 'ArrowLeft');
          await page.waitForTimeout(200);
        }
        assert.ok(Math.abs(await offset() - (forward ? end : 0)) <= 1, 'manual scroll reaches the edge');
        assert.equal(await card.locator('dialog[open]').count(), 0);
      }
      await scrollToEdge(true);
      await publish('incomplete', {rooms, logo_tone:'rust', logo_headline:'Cold limits venting',
        logo_detail:'Room readings updated', logo_thermal_detail:estimate});
      await faceDetail.getByText('Room readings updated',{exact:true}).waitFor();
      assert.ok(Math.abs(await offset() - end) <= 1, 'an unchanged estimate keeps its position');
      await scrollToEdge(false);
      if (chromium) {
        // Give the fixture the vertical scroll range of a dashboard with cards below it.
        const spacer = await page.evaluateHandle(() => {
          const el = document.createElement('div');
          el.style.height = '100vh';
          document.body.append(el);
          return el;
        });
        try {
          await thermal.evaluate(el => el.scrollIntoView({block:'center'}));
          const before = await page.evaluate(() => scrollY);
          await swipeAdvice(page, thermal, 'vertical');
          await page.waitForFunction(y => scrollY > y, before);
          assert.equal(await card.locator('dialog[open]').count(), 0);
        } finally {
          await spacer.evaluate(el => el.remove());
          await spacer.dispose();
        }
      }
      assert.ok((await card.locator('#logo').getAttribute('aria-label')).includes(estimate));
      await page.emulateMedia({reducedMotion:'reduce'});
      assert.equal(await track.evaluate(el => el.getAnimations().length), 0);
      if (compact) await thermal.tap();
      else await openFull();
      const why = full.locator('[aria-controls="hi-guidance-reason"]');
      if (await why.getAttribute('aria-expanded') === 'false') await why.tap();
      await full.locator('[data-field=thermalAdvice]').getByText(estimate,{exact:true}).waitFor();
      await location.selectOption('one');
      await full.locator('[data-field=thermalAdvice]').waitFor({state:'hidden'});
      await location.selectOption('');
      await full.getByRole('button',{name:'Close',exact:true}).tap();
      await page.emulateMedia({reducedMotion:'no-preference'});
      await scrollToEdge(true);
      const changed = estimate.replace('Warming', 'Cooling');
      await publish('incomplete', {rooms,logo_tone:'rust',logo_thermal_detail:changed});
      await thermal.getByText(changed,{exact:true}).waitFor();
      assert.equal(await offset(), 0, 'new advice starts at the beginning');
      await publish('incomplete', {rooms,logo_tone:'rust',logo_thermal_detail:'Warming may help'});
      await thermal.getByText('Warming may help',{exact:true}).waitFor();
      assert.equal(await track.evaluate(el => el.getAnimations().length), 0, 'a short estimate stays still');
      await thermal.evaluate(el => { el.style.maxWidth = '65px'; });
      await card.locator('#thermal[tabindex="0"]').waitFor();
      await thermal.evaluate(el => el.style.removeProperty('max-width'));
      await card.locator('#thermal:not([tabindex])').waitFor();
      await publish('mixed', {rooms, whole_house_qualified:true, logo_tone:'rust',
        logo_headline:'Cold limits venting',logo_detail:'Venting may help ' + roomName});
      await faceDetail.getByText('Venting may help ' + roomName,{exact:true}).waitFor();
      await thermal.waitFor({state:'hidden'});
      assert.ok(await faceDetail.evaluate(el => el.scrollWidth > el.clientWidth), 'room detail is swipeable');
      assert.ok((await card.locator('#logo').getAttribute('aria-label')).includes(roomName));
      await openFull();
      await correction.getByText('Choose a room to see its window advice.',{exact:true}).waitFor();
      await location.selectOption('one');
      await correction.getByText(prompt,{exact:true}).waitFor();
      await full.getByRole('button',{name:'Close',exact:true}).tap();
      const text = 'Briefly opening a window may help lower humidity in ' + roomName + '.';
      const action = 'Advice · Open upper window briefly · ' + roomName;
      const alertRows = [{key:'one',room:roomName,text,action}];
      async function alertReading(humidity) {
        await publish('priority', {cause:'alert',logo_tone:'red',rooms,logo_thermal_detail:estimate,
          alert_airing:{text,rooms:alertRows,detail:action+' · Humidity '+humidity+'%'}});
      }
      await alertReading(70);
      const source = card.locator('#source[tabindex="0"]').filter({hasText:action});
      await source.waitFor();
      assert.equal(await source.locator('span').evaluate(el => {
        const range = document.createRange(); range.selectNodeContents(el);
        return range.getClientRects().length;
      }), 1);
      if (chromium) {
        // A tap during inertial scrolling stops the scroll. Exercise the subsequent deliberate tap.
        const gesture = await source.evaluateHandle(el => {
          const state = {ended:false};
          el.addEventListener('scrollend', () => { state.ended = true; }, {once:true});
          return state;
        });
        try {
          await swipeAdvice(page, source, 'forward');
          await page.waitForFunction(state => state.ended, gesture);
        } finally {
          await gesture.dispose();
        }
      } else {
        await source.press('ArrowRight');
        await page.waitForTimeout(200);
      }
      const moved = await source.evaluate(el => el.scrollLeft);
      assert.ok(moved > 0 && await card.locator('dialog[open]').count() === 0);
      await alertReading(69);
      await source.getByText(/Humidity 69%/).waitFor();
      assert.ok(await source.evaluate(el => el.scrollLeft) >= moved, 'reading refresh preserves position');
      await thermal.waitFor({state:'hidden'});
      assert.ok(!(await card.locator('#logo').getAttribute('aria-label')).includes(estimate));
      assert.ok((await card.locator('#logo').getAttribute('aria-label')).includes(roomName));
      if (compact) await source.tap();
      else await openFull();
      await full.waitFor({state:'visible'});
      await correction.getByText(text,{exact:true}).waitFor();
      const affected = {...rooms[0], alert_scope:'affected_room',status:'priority',caption:'HI alert active'};
      const other = {...rooms[1], alert_scope:'other_room',status:'conditional', window_action:'open_first',
        window_message:'Consider opening the upper window.'};
      await publish('priority', {cause:'alert',logo_tone:'red',rooms:[affected,other],
        alert_airing:{text,rooms:[{key:'one',room:roomName,text}]}});
      const explanation = full.locator('[aria-controls="hi-guidance-reason"]');
      if (await explanation.getAttribute('aria-expanded') === 'false') await explanation.tap();
      const table = full.getByRole('table',{name:'Room readings and ventilation advice'});
      await table.getByText('Moisture alert',{exact:true}).waitFor();
      assert.equal(await faceDetail.evaluate(el => el.scrollLeft), 0, 'changed advice starts at the beginning');
      await location.selectOption('two');
      await correction.getByText(/Consider opening the upper window/).waitFor();
      assert.equal(await card.getAttribute('tone'), 'red');
      assert.equal(await full.locator('[data-field=options]').getAttribute('hidden'), null);
      await location.selectOption('one');
      await correction.getByText(text,{exact:true}).waitFor();
      assert.ok((await full.locator('[data-field=scope]').textContent()).includes('Moisture alert'));
      assert.notEqual(await full.locator('[data-field=options]').getAttribute('hidden'), null);

      await full.getByRole('button',{name:'Close',exact:true}).tap();
    }
  } finally {
    await page.setViewportSize(viewport);
    await publish(original.state, original.attributes);
  }
}

export async function checkVentilationMini(page, engine, layout, touchGesture) {
  const mini = page.locator('hi-ventilation-mini-v39');
  const logo = mini.getByRole('button', {name:/^Open whole-house indoor target graph/});
  await mini.getByText('HI Ventilation Guidance',{exact:true}).waitFor();
  assert.match(await logo.getAttribute('title'), /whole-house indoor target graph/i);
  const body = mini.getByRole('button', {name:'Open full ventilation guidance'});
  async function holdLogo() {
    if (engine === 'chromium') {
      await touchGesture(page, logo, 'hold');
    } else {
      // WebKit's emulation exposes a trusted mouse hold and a trusted touchscreen tap.
      await logo.scrollIntoViewIfNeeded();
      const box = await logo.boundingBox();
      await page.mouse.move(box.x + box.width/2, box.y + box.height/2);
      await page.mouse.down();
      await page.waitForTimeout(800);
      await page.mouse.up();
    }
  }
  await page.evaluate(() => {
    fixture.setState('sensor.hi_ventilation_guidance','conditional',{
      schema:1,entry:fixture.entry,status:'conditional',caption:'Window ventilation advised',
      face_headline:'Window ventilation advised', face_detail:'Check outdoor conditions',reason:'Check outdoor conditions.',
      airing_advice_paused:false,target:'Winter · 49–60% RH',target_band:[49,60],temperature_band:[20,22],
      indoor:[21,50],observed_outdoor:[12,60],outdoor:[12,60],rooms:[],
    });
  });
  await mini.locator('#caption').filter({hasText:'Window ventilation advised'}).waitFor();
  await mini.locator('.hi-mini-readings').getByText('21 °C · 50% RH').waitFor();
  await mini.locator('.hi-mini-readings').getByText('12 °C · 60% RH').waitFor();
  await logo.tap();
  const compact = mini.getByRole('dialog', {name:'Indoor target graph'});
  assert.ok(await compact.isVisible());
  assert.ok(await compact.locator('.hi-band').isVisible());
  await checkOutdoorMarker(page, compact);
  assert.equal(await mini.locator('#hi-full').isVisible(), false);
  await compact.getByRole('button',{name:'Close graph'}).tap();

  // The text and telemetry surface is independently tappable on narrow screens.
  const reading = await mini.locator('.hi-mini-readings').boundingBox();
  await page.touchscreen.tap(reading.x + 8, reading.y + 8);
  const full = mini.getByRole('dialog', {name:'Indoor and outdoor air'});
  assert.ok(await full.isVisible());
  await checkOutdoorMarker(page, full);
  assert.equal(await full.locator('.hi-effort').isVisible(), false);
  await page.evaluate(() => {
    const id = 'sensor.hi_ventilation_guidance';
    const feed = fixture.hass.states[id];
    fixture.setState(id, feed.state, {...feed.attributes, system_effort_views:['mini']});
  });
  await full.locator('.hi-effort').waitFor();
  const graphs = full.locator('.hi-trends summary');
  await graphs.tap();
  assert.ok(await full.getByRole('button',{name:'Temperature',exact:true}).isVisible());
  assert.ok(await full.getByRole('button',{name:'Humidity',exact:true}).isVisible());
  await full.getByRole('button',{name:'Close',exact:true}).tap();
  assert.deepEqual(await page.evaluate(() => fixture.events.services), []);

  await page.evaluate(layout => fixture.duplicate(layout + '_guidance'), layout);
  const main = page.locator('hi-ventilation-header-v39');
  const mainDialog = main.getByRole('dialog',{name:'Indoor and outdoor air'});
  await checkRoomAdviceScope(page, [[mini, body], [main, main.locator('#logo')]]);
  // A red guidance logo may coexist with Manual while an old switch is still on.
  const beforeAlert = await page.evaluate(() => {
    const id = 'sensor.hi_ventilation_guidance';
    const feed = fixture.hass.states[id];
    const alert = 'switch.example_alert_1_active';
    const diag = fixture.hass.states[fixture.mapping['sensor.hi_diagnostics']];
    const entry = fixture.entry;
    fixture.setState('sensor.hi_diagnostics', diag.state, {...diag.attributes,
      current_air_sources:{entry, alerts:[alert], deltas:[], context:null}});
    fixture.setState(alert,'on',{alert_index:1,trigger_type:'humidity_danger',hi_air_source:{entry,kind:'alert'}});
    fixture.setState(id,'priority',{...feed.attributes,status:'priority',cause:'alert'});
    return feed;
  });
  for (const [mode, headline] of [['manual_override','HI alert active'], ['co_emergency','CO emergency active'], ['alert','HI alert active']]) {
    await page.evaluate(mode => fixture.setState('sensor.air_control_mode', mode), mode);
    const chips = page.locator('#status .cv-chip');
    const manual = mode === 'manual_override';
    await chips.first().filter({hasText:manual ? 'MANUAL OVERRIDE' : /^\s*ALERT\s*$/}).waitFor();
    const colour = chip => chip.evaluate(el => getComputedStyle(el).getPropertyValue('--cv').trim());
    assert.equal(await colour(chips.first()), manual ? '#f9a8d4' : '#ef4444');
    if (manual || mode === 'co_emergency') {
      assert.equal(await chips.filter({hasText:/Warning/i}).count(), 0);
    }
    for (const card of [main, mini]) {
      await card.locator('#caption').filter({hasText:headline}).waitFor();
      const logoReds = await card.locator('.hi-logo-art').evaluateAll(marks => {
        const canvas = document.createElement('canvas').getContext('2d');
        return marks.map(mark => {
          canvas.fillStyle = getComputedStyle(mark).backgroundColor;
          return canvas.fillStyle;
        });
      });
      assert.deepEqual(logoReds, ['#ef4444', '#ef4444'], mode + ' retains priority on both logo surfaces');
    }
  }
  // Keep the equipment alert active while changing only each badge's own evidence.
  await page.evaluate(() => {
    fixture.setState('sensor.house_humidity_state','normal');
    fixture.setState('sensor.house_average_humidity','53');
    for (const risk of ['condensation','mould']) fixture.setState('sensor.worst_room_' + risk, 'Example room', {risk:'OK'});
    fixture.setState('sensor.house_humidity_drift_7d','0',{});
  });
  assert.equal(await main.getAttribute('tone'), 'red');
  for (const name of ['Humidity','Condensation','Mould','7 Day Drift']) {
    const icon = page.locator('button-card[data-hi-name="' + name + '"] #icon');
    assert.notEqual(await icon.evaluate(el => getComputedStyle(el).color), 'rgb(239, 68, 68)', name + ' is healthy');
  }
  await page.evaluate(() => {
    fixture.setState('sensor.house_humidity_state','high_risk');
    fixture.setState('sensor.house_average_humidity','70');
    for (const risk of ['condensation','mould']) {
      fixture.setState('sensor.worst_room_' + risk, 'Example room', {risk:'Danger'});
    }
    fixture.setState('sensor.house_humidity_drift_7d','7',{});
  });
  const panelBorder = await page.locator('button-card[data-hi-name="Current Air Control"] #card')
    .evaluate(el => getComputedStyle(el).borderTop);
  for (const name of ['Humidity','Condensation','Mould','7 Day Drift']) {
    const badge = page.locator('button-card[data-hi-name="' + name + '"]');
    const colour = await badge.locator('#icon').evaluate(el => getComputedStyle(el).color);
    assert.equal(colour, 'rgb(239, 68, 68)', name + ' alert colour');
    assert.equal(await badge.locator('#card').evaluate(el => getComputedStyle(el).borderTop), panelBorder, name + ' alert rim');
  }
  await page.evaluate(feed => {
    fixture.setState('switch.example_alert_1_active','off');
    fixture.setState('sensor.hi_ventilation_guidance',feed.state,feed.attributes);
  }, beforeAlert);
  assert.equal(await mini.getAttribute('tone'), 'red');
  assert.equal(await mini.locator('#source').boundingBox(), null);
  assert.ok(await mini.locator('.hi-mini-readings').isVisible());
  await holdLogo();
  await mini.locator('.hi-pause-notice').filter({hasText:'The logo stays red until the alert clears'}).waitFor();
  assert.equal(await mini.getAttribute('tone'), 'red');
  assert.equal(await mini.locator('dialog[open]').count(), 0);
  const writes = await page.evaluate(() => fixture.events.services);
  assert.equal(writes.length, 1);
  assert.equal(writes[0].service, 'set_airing_advice_paused');
  assert.equal(writes[0].data.paused, true);
  await main.locator('#source').filter({hasText:'Ventilation advice paused'}).waitFor();
  await mini.locator('#source').filter({hasText:'Ventilation advice paused'}).waitFor();
  assert.equal(await main.getAttribute('tone'), 'red');
  await main.locator('#logo').tap();
  await mainDialog.getByText('The logo stays red until the alert clears', {exact:false}).waitFor();
  await mainDialog.getByRole('button',{name:'Close',exact:true}).tap();
  await body.focus();
  await page.keyboard.press('Enter');
  const note = full.locator('[data-field="pauseNote"]');
  assert.ok(await note.isVisible());
  assert.equal(await note.textContent(), 'Ventilation advice is paused. The logo stays red until the alert clears.');
  await full.getByRole('button',{name:'Close',exact:true}).tap();
  await page.evaluate(() => fixture.setState('sensor.air_control_mode','normal'));
  await mini.locator('#caption').filter({hasText:'Ventilation advice paused'}).waitFor();
  await main.locator('#caption').filter({hasText:'Ventilation advice paused'}).waitFor();
  assert.equal(await mini.getAttribute('tone'), 'purple');
  assert.equal(await main.getAttribute('tone'), 'purple');
  await main.locator('#logo').tap();
  await mainDialog.getByRole('button',{name:'Resume ventilation advice'}).tap();
  await mainDialog.getByRole('button',{name:'Pause ventilation advice'}).waitFor();
  await mainDialog.getByRole('button',{name:'Close',exact:true}).tap();
  await mini.locator('#logo[title*="Hold to pause"]').waitFor();
  assert.equal(await mini.getAttribute('tone'), 'gold');
  // Both long-press directions on the mini also propagate to the full layout.
  await holdLogo();
  await main.locator('#caption').filter({hasText:'Ventilation advice paused'}).waitFor();
  await holdLogo();
  await mini.locator('.hi-pause-notice').filter({hasText:'Ventilation advice resumed'}).waitFor();
  assert.equal(await mini.locator('dialog[open]').count(), 0);
  assert.equal(await main.getAttribute('tone'), 'gold');
  assert.deepEqual(await page.evaluate(() => fixture.events.services.map(e => e.data.paused)), [true,false,true,false]);
}
