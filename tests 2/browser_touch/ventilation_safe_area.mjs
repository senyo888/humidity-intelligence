import assert from 'node:assert/strict';

export async function checkVentilationSafeArea(page, open) {
  const header = page.locator('hi-ventilation-header-v25');
  const mini = page.locator('hi-ventilation-mini-v25');
  // Desktop WebKit has no camera cutout. Inject the corresponding HA host
  // insets, including an asymmetric landscape where only one edge is obscured.
  const profiles = [
    [320,568,0,0,0,0], [375,667,20,0,0,0],
    [375,812,44,0,34,0], [812,375,0,44,21,44],
    [393,852,59,0,34,0], [852,393,0,0,21,59], [430,932,59,0,34,0],
  ];
  for (const [layout,host,trigger,dialogId,buttonId] of [
    ['v2_mobile_guidance',header,'#logo','#hi-full','#close'],
    ['ventilation_mini',mini,'#logo','.hi-quick','.hi-close-quick'],
    ['ventilation_mini',mini,'.hi-mini-full','#hi-full','#close'],
  ]) {
    // Exercise each opener on its own dashboard, including rotation while it is mounted.
    await open(page,layout);
    for (const [width,height,top,right,bottom,left] of profiles) {
      await page.setViewportSize({width,height});
      await page.evaluate(insets => {
        for (const [side,amount] of Object.entries(insets)) {
          document.documentElement.style.setProperty('--safe-area-inset-' + side, amount + 'px');
        }
      }, {top,right,bottom,left});
      const opener = host.locator(trigger);
      await opener.evaluate(el => el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'}));
      try {
        await opener.tap();
      } catch (error) {
        throw new Error(`${width}×${height} ${layout} ${trigger}: ${error.message}`, {cause:error});
      }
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
