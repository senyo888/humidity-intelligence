// Exercise real generated actions and native modal behaviour on both layouts.
import assert from 'node:assert/strict';

export async function checkStabilityDialog(page, layout, open) {
  await open(page, layout);
  const badge = page.locator('button-card[data-hi-name="Stability Score"]');
  const opener = badge.locator('#card');
  const modal = page.locator('dialog[data-hi-stability-dialog][open]');
  const close = modal.getByRole('button', {name:'Close', exact:true});
  const scroll = modal.locator('.hi-stability-scroll');
  const overflow = () => page.evaluate(() => getComputedStyle(document.documentElement).overflowY);
  const before = await overflow();
  const returned = () => opener.evaluate(el => el.getRootNode().activeElement === el);
  const tap = async () => {
    await badge.locator('.hi-stability-gauge').tap();
    await close.waitFor();
    assert.equal(await close.evaluate(el => el === document.activeElement), true);
    assert.equal(await overflow(), 'hidden');
  };
  const gone = async () => {
    await modal.waitFor({state:'detached'});
    assert.equal(await overflow(), before);
  };

  await page.evaluate(() => fixture.scoreCase('available'));
  assert.equal(await modal.count(), 0);
  await tap();
  assert.deepEqual(await modal.getByRole('columnheader').allTextContents(), ['Contribution', 'Points']);
  assert.ok(await modal.getByRole('rowheader').count());
  const initial = await close.boundingBox();
  assert.equal(initial.width, 44);
  assert.equal(initial.height, 44);
  const y = await page.evaluate(() => scrollY);
  await page.keyboard.press('End');
  const position = await scroll.evaluate(el => [el.scrollTop, el.scrollHeight - el.clientHeight]);
  assert.ok(position[1] > 0);
  assert.ok(Math.abs(position[0] - position[1]) <= 1);
  assert.deepEqual(await close.boundingBox(), initial);
  assert.equal(await page.evaluate(() => scrollY), y);
  assert.equal(await modal.evaluate(el => el.scrollTop), 0);
  await page.keyboard.press('Home');
  assert.equal(await scroll.evaluate(el => el.scrollTop), 0);
  await close.tap();
  await gone();
  assert.ok(await returned());

  await page.evaluate(() => fixture.scoreCase('collecting'));
  await opener.focus();
  await page.keyboard.press('Enter');
  await close.waitFor();
  assert.equal(await modal.getByRole('table').count(), 0);
  await modal.locator('.hi-stability-history summary').focus();
  await page.keyboard.press('Shift+Tab');
  assert.equal(await close.evaluate(el => document.activeElement === el), true);
  await page.keyboard.press('Space');
  await gone();
  assert.ok(await returned());

  await tap();
  await page.evaluate(() => {
    const current = document.querySelector('dialog[data-hi-stability-dialog]');
    window.oldStabilityDispose = current.__hiStabilityDispose;
    fixture.disconnect();
  });
  await gone();
  assert.equal(await returned(), false);
  await page.evaluate(() => fixture.ready());
  await tap();
  await page.evaluate(() => { window.oldStabilityDispose(); delete window.oldStabilityDispose; });
  assert.equal(await close.evaluate(el => document.activeElement === el), true);
  await page.keyboard.press('Escape');
  await gone();
  assert.ok(await returned());

  // Only replace the control in the shadow tree. No document mutation
  // should be needed to release an obsolete modal and its timer.
  await tap();
  await opener.evaluate(el => el.replaceWith(el.cloneNode(true)));
  await gone();
  assert.equal(await returned(), false);
  assert.equal(await page.evaluate(() => typeof window.__hiBadgeDetailsDispose), 'undefined');
}
