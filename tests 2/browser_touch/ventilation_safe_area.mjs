import assert from 'node:assert/strict';

export async function checkVentilationSafeArea(page) {
  await page.evaluate(() => fixture.duplicate('v2_mobile_guidance'));
  const header = page.locator('hi-ventilation-header-v25');
  const mini = page.locator('hi-ventilation-mini-v25');
  // Desktop WebKit has no camera cutout. Inject the corresponding HA host
  // insets, including an asymmetric landscape where only one edge is obscured.
  const profiles = [
    [320,568,0,0,0,0], [375,667,20,0,0,0], [375,812,44,0,34,0],
    [393,852,59,0,34,0], [430,932,59,0,34,0],
    [812,375,0,44,21,44], [852,393,0,0,21,59],
  ];
  for (const [width,height,top,right,bottom,left] of profiles) {
    await page.setViewportSize({width,height});
    await page.evaluate(insets => {
      for (const [side,amount] of Object.entries(insets)) {
        document.documentElement.style.setProperty('--safe-area-inset-' + side, amount + 'px');
      }
    }, {top,right,bottom,left});

    for (const [host,trigger,dialogId,buttonId] of [
      [header,'#logo','#hi-full','#close'], [mini,'#logo','.hi-quick','.hi-close-quick'], [mini,'.hi-mini-full','#hi-full','#close'],
    ]) {
      await host.locator(trigger).tap();
      const dialog = host.locator(dialogId + '[open]');
      await dialog.waitFor();
      for (const scroll of [false,true]) {
        const boxes = await dialog.evaluate((el,{buttonId,scroll}) => {
          if (scroll) el.scrollTop = el.scrollHeight;
          const bounds = node => node.getBoundingClientRect().toJSON();
          const header = el.querySelector('header');
          if (header) {
            const paint = getComputedStyle(header,'::before'), box = bounds(header), panel = bounds(el.querySelector('.hi-window'));
            if (paint.content === 'none' || Math.abs(box.left+parseFloat(paint.left)-panel.left-1)>1 ||
                Math.abs(box.right-parseFloat(paint.right)-panel.right+1)>1) throw Error('Title bar fails to meet its panel edges');
          }
          return {dialog:bounds(el),close:bounds(el.querySelector(buttonId)),overflow:el.scrollWidth - el.clientWidth};
        }, {buttonId,scroll});
        for (const rect of [boxes.dialog, boxes.close]) {
          assert.ok(rect.x >= left && rect.y >= top && rect.right <= width-right+1 && rect.bottom <= height-bottom+1,
            JSON.stringify({width,height,scroll,buttonId,rect}));
        }
        assert.ok(boxes.overflow <= 1, 'No horizontal scroll needed to reach the close control');
        assert.ok(boxes.close.width >= 44 && boxes.close.height >= 44);
        if (scroll) await page.touchscreen.tap(boxes.close.x + boxes.close.width/2, boxes.close.y + boxes.close.height/2);
      }
      await dialog.waitFor({state:'hidden'});
    }
  }
}
