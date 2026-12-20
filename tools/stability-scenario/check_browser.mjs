// Check the generated file, including its synthetic session and the shipped action.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

const require = createRequire(import.meta.url);
const pw = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const url = pathToFileURL(process.argv[2]).href;
for (const engine of ['chromium', 'webkit']) {
  const browser = await pw[engine].launch();
  try {
    for (const [width, height] of [[390, 844], [1024, 768]]) {
      const page = await browser.newPage({viewport: {width, height}, reducedMotion: 'reduce'});
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.route(/^https?:/, route => {
        errors.push('External request during offline playback');
        return route.abort();
      });
      page.setDefaultTimeout(5000);
      await page.goto(url);
      assert.deepEqual(errors, []);
      const stages = page.locator('#stage-list button');
      const timeline = page.locator('#scrub');
      const card = page.locator('#card');
      const dialog = page.getByRole('dialog', {name: 'Stability Score details'});
      assert.equal(await stages.count(), 12);
      const seen = new Set();
      for (let i = 0; i < 12; i++) {
        await stages.nth(i).click();
        seen.add(await timeline.inputValue());
        assert.equal(await page.locator('#stage').textContent(), await stages.nth(i).textContent());
        assert.ok(await card.locator('#gauge').innerHTML());
      }
      assert.equal(seen.size, 12);
      for (const control of await page.locator('#colour-moments button').all()) {
        await control.click();
        const frame = JSON.parse(await page.locator('#payload').textContent()).frame;
        assert.equal(frame.payload.movement.status, 'available');
      }
      await timeline.press('Home');
      await page.locator('#next').click();
      assert.equal(await timeline.inputValue(), '1');
      await page.locator('#back').click();
      assert.equal(await timeline.inputValue(), '0');
      await page.locator('#speed').selectOption('144');
      await page.locator('#play').click();
      await page.waitForFunction(() => Number(document.querySelector('#scrub').value) > 0);
      await card.click();
      await dialog.waitFor();
      assert.equal(await page.locator('#play').textContent(), 'Play');
      await page.keyboard.press('Escape');
      await dialog.waitFor({state: 'hidden'});
      await page.waitForFunction(() => document.activeElement.id === 'card');
      for (const [stage, key, scored] of [['Recovery', 'Enter', true], ['Live unavailable', 'Space', false]]) {
        await page.getByRole('button', {name: stage, exact: true}).click();
        await card.press(key);
        await dialog.waitFor();
        assert.equal((await dialog.innerText()).includes('Total deductions'), scored);
        await dialog.getByRole('button', {name: 'Close', exact: true}).click();
        await dialog.waitFor({state: 'hidden'});
        await page.waitForFunction(() => document.activeElement.id === 'card');
      }
      assert.deepEqual(errors, []);
      console.log(engine, width, height, 'PASS playback, stages, available/unavailable details, dismissal and focus');
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
