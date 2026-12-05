// Dispatch a native Chromium touch gesture over the rendered text, including hit testing.
export async function swipeAdvice(page, line, direction) {
  await line.scrollIntoViewIfNeeded();
  const box = await line.boundingBox();
  const dx = direction === 'forward' ? -1 : direction === 'back' ? 1 : 0;
  const x = box.x + box.width * (0.5 - dx * 0.35);
  const y = box.y + box.height / 2;
  const distance = Math.min(box.width * 0.7, 200);
  const session = await page.context().newCDPSession(page);
  try {
    const touch = (type, points) => session.send('Input.dispatchTouchEvent', {type, touchPoints:points});
    await touch('touchStart', [{x,y}]);
    for (let step = 1; step <= 6; step++) {
      await touch('touchMove', [{x:x + dx * distance * step / 6, y:dx ? y : y - 12 * step}]);
      await page.waitForTimeout(25);
    }
    await touch('touchEnd', []);
  } finally {
    await session.detach();
  }
}
