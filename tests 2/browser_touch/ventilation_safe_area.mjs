import assert from 'node:assert/strict';

async function tapVisibleControl(page, opener) {
  const button = await opener.elementHandle();
  try {
    await button.evaluate(el => el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'}));
    // WebKit's frame-based locator stability check can stall after a mobile viewport resize.
    // Check the actual hit target through every shadow host before sending a native touch.
    const point = await page.waitForFunction(el => {
      const box = el.getBoundingClientRect();
      if (!el.isConnected || el.disabled || !box.width || !box.height) return false;
      const x = box.left + box.width / 2;
      // The centre of the mini card can contain an independently swipeable advice line.
      const y = box.top + (el.classList.contains('hi-mini-full') ? 8 : box.height / 2);
      let hit = document.elementFromPoint(x, y);
      while (hit && hit !== el && !el.contains(hit) && hit.shadowRoot) {
        const child = hit.shadowRoot.elementFromPoint(x, y);
        if (child === hit) break;
        hit = child;
      }
      return hit && (hit === el || el.contains(hit)) && {x, y};
    }, button, {polling:50});
    const {x,y} = await point.jsonValue();
    await point.dispose();
    await page.touchscreen.tap(x,y);
  } finally {
    await button.dispose();
  }
}

export async function checkVentilationSafeArea(page, open) {
  const header = page.locator('hi-ventilation-header-v39');
  const mini = page.locator('hi-ventilation-mini-v39');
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
    await page.setViewportSize({width:profiles[0][0],height:profiles[0][1]});
    await open(page,layout);
    for (const [width,height,top,right,bottom,left] of profiles) {
      await page.setViewportSize({width,height});
      await page.evaluate(insets => {
        for (const [side,amount] of Object.entries(insets)) {
          document.documentElement.style.setProperty('--safe-area-inset-' + side, amount + 'px');
        }
      }, {top,right,bottom,left});
      const opener = host.locator(trigger);
      try {
        await tapVisibleControl(page, opener);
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
            const left = parseFloat(paint.left), right = parseFloat(paint.right);
            if (paint.content === 'none' || !Number.isFinite(left) || !Number.isFinite(right) ||
                Math.abs(box.left+left-panel.left-1)>1 || Math.abs(box.right-right-panel.right+1)>1) throw Error('Title bar fails to meet its panel edges');
          }
          const button = el.querySelector(buttonId);
          const box = bounds(button), mark = bounds(button.querySelector('svg'));
          const delta = Math.max(Math.abs(box.x + box.width/2 - mark.x - mark.width/2),
                                 Math.abs(box.y + box.height/2 - mark.y - mark.height/2));
          return {dialog:bounds(el),close:box,delta,overflow:el.scrollWidth - el.clientWidth};
        }, {buttonId,scroll});
        for (const rect of [boxes.dialog, boxes.close]) {
          assert.ok(rect.x >= left && rect.y >= top && rect.right <= width-right+1 && rect.bottom <= height-bottom+1,
            JSON.stringify({width,height,scroll,buttonId,rect}));
        }
        assert.ok(boxes.delta <= .5, 'Close mark is centred in its circular button');
        assert.ok(boxes.overflow <= 1, 'No horizontal scroll needed to reach the close control');
        assert.ok(boxes.close.width >= 44 && boxes.close.height >= 44);
        if (scroll) await page.touchscreen.tap(boxes.close.x + boxes.close.width/2, boxes.close.y + boxes.close.height/2);
      }
      await dialog.waitFor({state:'hidden'});
    }
  }
}
