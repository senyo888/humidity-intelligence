import assert from 'node:assert/strict';
import {checkOutdoorMarker} from './outdoor_marker.mjs';

export async function checkVentilationMini(page, engine, layout, touchGesture) {
  const mini = page.locator('hi-ventilation-mini-v25');
  const logo = mini.getByRole('button', {name:/^Open whole-house indoor target graph/});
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
      schema:1,entry:fixture.entry,status:'conditional',caption:'Open windows may help',reason:'Check outdoor conditions.',
      airing_advice_paused:false,target:'Winter · 49–60% RH',target_band:[49,60],temperature_band:[20,22],
      indoor:[21,50],observed_outdoor:[12,60],outdoor:[12,60],rooms:[],
    });
  });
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
  const main = page.locator('hi-ventilation-header-v25');
  const mainDialog = main.getByRole('dialog',{name:'Indoor and outdoor air'});
  // A verified alert can coexist with Manual before the native mode becomes alert.
  const beforeAlert = await page.evaluate(() => {
    const id = 'sensor.hi_ventilation_guidance';
    const feed = fixture.hass.states[id];
    fixture.setState('switch.example_alert_1_active','on',{alert_index:1,trigger_type:'humidity_danger'});
    fixture.setState(id,'priority',{...feed.attributes,status:'priority',cause:'alert'});
    return feed;
  });
  for (const [mode, headline] of [['manual_override','HI alert active'], ['co_emergency','CO emergency active'], ['alert','HI alert active']]) {
    await page.evaluate(mode => fixture.setState('sensor.air_control_mode', mode), mode);
    const chip = page.locator('#status .cv-chip').filter({hasText:/^\s*ALERT\s*$/}).first();
    for (const card of [main, mini]) {
      await card.locator('#caption').filter({hasText:headline}).waitFor();
      const chipRed = await chip.evaluate(el => getComputedStyle(el).getPropertyValue('--cv').trim());
      const logoReds = await card.locator('.hi-logo-art').evaluateAll(marks => {
        const canvas = document.createElement('canvas').getContext('2d');
        return marks.map(mark => {
          canvas.fillStyle = getComputedStyle(mark).backgroundColor;
          return canvas.fillStyle;
        });
      });
      assert.deepEqual(logoReds, [chipRed, chipRed], mode + ' face and dialog must match the ALERT chip');
    }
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
