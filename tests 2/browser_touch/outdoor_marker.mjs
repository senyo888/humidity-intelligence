import assert from 'node:assert/strict';

export async function checkOutdoorMarker(page, surface) {
  const id = 'sensor.hi_ventilation_guidance';
  const original = await page.evaluate(id => fixture.hass.states[id], id);
  const dot = surface.locator('.hi-out');
  const key = surface.locator('[data-field="outdoor"]');
  const label = surface.getByText('Last reported', {exact:true});
  const plot = surface.locator('.hi-lens[role="img"]');
  const position = () => dot.evaluate(el => [el.style.left, el.style.top]);
  async function setPair(qualified, observed, basis) {
    await page.evaluate(({id, original, qualified, observed, basis}) => {
      const status = qualified ? 'conditional' : 'incomplete';
      fixture.setState(id, status, {...original.attributes, status, outdoor:qualified, observed_outdoor:observed,
        logo_tone:qualified ? 'gold' : 'grey', qualified_rooms:qualified ? 1 : 0,
        timing_basis:basis || (qualified ? 'physical_sample' : 'ha_report')});
    }, {id, original, qualified, observed, basis});
  }
  try {
    const picker = surface.getByRole('combobox', {name:'Location'});
    if (await picker.count()) {
      const member = original.attributes.rooms?.[0] || {key:'shared', room:'Open plan', indoor:[21,55]};
      const previous = await picker.inputValue();
      await page.evaluate(({id, original, member}) => {
        const attrs = original.attributes;
        const rows = attrs.rooms?.length ? attrs.rooms : [member];
        const rooms = rows.map((row, i) => i ? row : {...row, reading_source:'East side', timing_basis:'physical_sample'});
        fixture.setState(id, original.state, {...attrs, rooms});
      }, {id, original, member});
      await picker.selectOption(member.key);
      await surface.locator('[data-field="where"]').getByText('East side', {exact:true}).waitFor();
      const note = await surface.locator('[data-field="timingBasis"]').textContent();
      assert.match(note, /physical samples/);
      assert.doesNotMatch(note, /\bfour\b/i);
      await picker.selectOption(previous);
      await page.evaluate(({id, original}) => fixture.setState(id, original.state, original.attributes), {id, original});
    }
    // Move only the indoor bubble. Outdoors stays at the centre, including when indoor is missing.
    for (const [indoor,lit] of [[[21,50],true], [[21,61],false], [[20,49],true], [[23,50],false], [[22,60],true], [null,false]]) {
      await page.evaluate(({id,original,indoor}) => {
        const attrs = original.attributes;
        fixture.setState(id, original.state, {...attrs, indoor, outdoor:[21,54.5], target_band:[49,60], temperature_band:[20,22],
          rooms:attrs.rooms.map(room => ({...room, indoor, observed_indoor:indoor || [21,50]}))});
      },{id,original,indoor});
      await surface.locator(lit ? '.hi-lens[data-indoor-in-target]' : '.hi-lens:not([data-indoor-in-target])').waitFor();
      assert.ok(await dot.isVisible());
      assert.deepEqual(await position(), ['50%', '50%'], 'fixed outdoor reading stays centred');
      const band = surface.locator('.hi-band');
      assert.equal(await band.locator('i').count(), 0);
      assert.doesNotMatch(await band.innerText(), /Indoor target/i);
      assert.match(await band.innerText(), /49–60% ·/);
      assert.equal(await plot.locator('.hi-target').evaluate(el => getComputedStyle(el).borderTopWidth), lit ? '2px' : '1px');
      assert.equal((await plot.getAttribute('aria-label')).includes('Within indoor target'), lit);
    }
    await setPair([18,51], null);
    await key.getByText('18 °C · 51% RH', {exact:true}).waitFor();
    const initial = await position();
    await setPair(null, [0,68]);
    await key.getByText('0 °C · 68% RH', {exact:true}).waitFor();
    assert.ok(await label.isVisible());
    assert.ok(await dot.isVisible());
    const ring = surface.locator('.hi-ring');
    const style = el => {
      const s = getComputedStyle(el);
      return [s.borderTopStyle,s.borderTopColor,s.filter];
    };
    for (const marker of [dot,ring]) {
      assert.deepEqual(await marker.evaluate(style), ['solid','rgb(192, 192, 192)','grayscale(1)']);
    }
    const dimmed = await dot.evaluate(el => getComputedStyle(el).opacity);
    assert.ok(Number(dimmed) > 0 && Number(dimmed) < 1);
    assert.equal(await surface.locator('.hi-ring').evaluate(el => getComputedStyle(el).opacity), dimmed);
    assert.match(await plot.getAttribute('aria-label'), /Outdoors · Last reported · 0 °C · 68% RH/);
    const timing = surface.locator('[data-field="timingBasis"]');
    if (await timing.count()) assert.match(await timing.textContent(), /bridge and Home Assistant/);
    assert.equal(await dot.evaluate(el => el.getRootNode().host.getAttribute('tone')), 'grey');
    const reported = await position();
    assert.notDeepEqual(reported, initial);

    for (const [pair, values] of [
      [[null,68], 'Temperature unavailable · 68% RH'],
      [[0,null], '0 °C · Humidity unavailable'],
      [[null,null], 'Temperature unavailable · Humidity unavailable'],
    ]) {
      await setPair(null, pair);
      await key.getByText(values, {exact:true}).waitFor();
      assert.equal(await label.isVisible(), pair.some(Number.isFinite));
      assert.equal(await dot.isVisible(), false);
    }
    await setPair([0,68], null);
    await key.getByText('0 °C · 68% RH', {exact:true}).waitFor();
    assert.equal(await label.isVisible(), false);
    assert.ok(await dot.isVisible());
    for (const marker of [dot,ring]) {
      const [border,colour,filter] = await marker.evaluate(style);
      assert.equal(border, 'solid');
      assert.notEqual(colour, 'rgb(192, 192, 192)');
      assert.equal(filter, 'none');
    }
    assert.equal(await dot.evaluate(el => getComputedStyle(el).opacity), '1');
    if (await timing.count()) assert.match(await timing.textContent(), /physical samples/);
    assert.deepEqual(await position(), reported);
    if (await timing.count()) {
      await setPair([1,68], null, 'value_change');
      await key.getByText('1 °C · 68% RH', {exact:true}).waitFor();
      assert.match(await timing.textContent(), /^Based on value changes/);
    }
  } finally {
    await page.evaluate(({id, original}) => fixture.setState(id, original.state, original.attributes), {id, original});
  }
}
