#!/usr/bin/env node
// Actual browser input + production HI/card code; no live Home Assistant access.
import fs from 'node:fs';import path from 'node:path';import http from 'node:http';import crypto from 'node:crypto';
import assert from 'node:assert/strict';import {fileURLToPath} from 'node:url';import {createRequire} from 'node:module';
import {checkVentilationSafeArea} from './ventilation_safe_area.mjs';
import {checkVentilationMini} from './ventilation_mini.mjs';
import {checkStabilityDialog} from './stability_dialog.mjs';
import {checkOutdoorMarker} from './outdoor_marker.mjs';
const require=createRequire(import.meta.url);const pw=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const here=path.dirname(fileURLToPath(import.meta.url)),root=path.resolve(here,'../..');
const output=path.resolve(process.env.FIXTURE_DIR||'.codex/reports/browser-touch');
const card=process.env.BUTTON_CARD_PATH;
if(!card)throw Error('Set BUTTON_CARD_PATH to the unmodified button-card7.0.1 JavaScript file');
const expected='5d6e9c6afca01e8014653fa56bb5d6aa9248d832c34fb944a7f2c36329bc22d1';
assert.equal(crypto.createHash('sha256').update(fs.readFileSync(card)).digest('hex'),expected,'button-card dependency hash');
const files={'/':path.join(here,'index.html'),'/fixture.mjs':path.join(here,'fixture.mjs'),'/config.json':path.join(output,'config.json'),'/button-card.js':card,'/adaptive.js':path.join(root,'custom_components/humidity_intelligence/adaptive_output/hi-adaptive-output-card.js')};
const preferenceStore=new Map();
const server=http.createServer(async(req,res)=>{const name=new URL(req.url,'http://localhost').pathname;
 if(name==='/fixture-preference'&&req.method==='POST'){
  try{let body='';for await(const chunk of req)body+=chunk;const data=JSON.parse(body);
   if(data.reset===true)preferenceStore.clear();
   else{
    assert.match(data.key,/^humidity_intelligence\.stability_badge\.disabled\.v1\.[a-f0-9]{64}$/);
    assert.ok(['frontend/get_user_data','frontend/subscribe_user_data','frontend/set_user_data'].includes(data.type));
    if(data.type==='frontend/set_user_data'){assert.equal(typeof data.value,'boolean');preferenceStore.set(data.key,data.value);}
   }
   res.setHeader('Content-Type','application/json');res.end(JSON.stringify({value:preferenceStore.get(data.key)??null}));
  }catch(error){res.writeHead(400);res.end(JSON.stringify({error:String(error)}));}return;
 }
 const file=files[name];if(!file){res.writeHead(404);res.end();return;}res.setHeader('Content-Type',name==='/'?'text/html':name.endsWith('.json')?'application/json':'text/javascript');res.end(fs.readFileSync(file));});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const origin=`http://127.0.0.1:${server.address().port}`;
const results=[],environments=[];let browser;
const only=process.env.TOUCH_CASE;
async function check(label,fn,page){if(only&&!label.includes(only))return;try{await fn();results.push({label,status:'pass'});console.log('PASS '+label);}catch(error){results.push({label,status:'fail',error:error.message});console.error('FAIL '+label+' '+error.message);results.at(-1).events=await page.evaluate(()=>window.fixture?.events).catch(()=>null);results.at(-1).debug=await page.evaluate(()=>window.fixture?.all.filter(e=>e.tagName==='BUTTON-CARD').map(e=>({name:e.dataset.hiName,state:e._hass?.states?.[e._config?.entity]?.state,revision:e[Symbol.for('humidity_intelligence.ui_revision.lifecycle.v1')]?.result?.(),life:(()=>{const s=e[Symbol.for('humidity_intelligence.ui_revision.lifecycle.v1')];return s?{ready:s.ready,blocked:s.blocked,connected:s.connection?.connected,sameStates:s.hass?.states===s.blockedStates,sameEntity:s.entity===s.blockedEntity,stamp:s.entity?.last_updated,ownerstamp:e._hass?.states?.[e._config?.entity]?.last_updated}:null})()}))).catch(()=>null);await page.screenshot({path:path.join(output,'failure-'+results.length+'.png'),fullPage:true}).catch(()=>{});}}
async function open(page,layout){await page.goto(`${origin}/?layout=${layout}`);await page.waitForSelector('html[data-ready=true]');await page.locator('button-card').first().locator('#card').waitFor();await page.waitForTimeout(120);}
async function opened(page){await page.locator('dialog[open]').last().waitFor({state:'visible',timeout:3000});}
async function close(page){const modal=page.locator('dialog[open]');if(await modal.count()){await modal.last().getByRole('button',{name:'Close',exact:true}).tap();await page.waitForTimeout(40);}}
async function footerMeasure(footer){return footer.evaluate(element=>{
 const rect=node=>{const box=node.getBoundingClientRect();return {x:box.x,y:box.y,right:box.right,bottom:box.bottom,width:box.width,height:box.height};};
 const cue=element.querySelector('.hi-update-label'),style=getComputedStyle(element),cueStyle=getComputedStyle(cue);
 return {box:rect(element),owner:rect(element.getRootNode().host),summary:rect(element.querySelector('.hi-ui-revision-summary')),cue:rect(cue),cueDisplay:cueStyle.display,separator:getComputedStyle(cue,'::before').content,overflow:element.scrollWidth>element.clientWidth,paddingLeft:parseFloat(style.paddingLeft),paddingRight:parseFloat(style.paddingRight),borderLeft:parseFloat(style.borderLeftWidth),borderRight:parseFloat(style.borderRightWidth),fontSize:parseFloat(style.fontSize),viewport:innerWidth};
});}
function assertFooterGeometry(measure,visible){
 assert.ok(measure.box.height>=44,'real button retains 44px minimum');
 assert.ok(measure.box.x>=0&&measure.box.right<=measure.viewport+1,'footer fits viewport');assert.equal(measure.overflow,false,'footer has no horizontal overflow');
 assert.ok(measure.box.y>=measure.owner.y-1&&measure.box.bottom<=measure.owner.bottom+1,'owner grows with wrapped footer content');
 assert.ok(Math.abs(measure.summary.x-(measure.box.x+measure.paddingLeft+measure.borderLeft))<=1,'revision status stays at the left edge');
 assert.ok(['none','normal','""',"''"].includes(measure.separator),'software cue has no separator');
 const parts=visible?[measure.summary,measure.cue]:[measure.summary];
 for(const part of parts)assert.ok(part.x>=measure.box.x-1&&part.right<=measure.box.right+1&&part.y>=measure.box.y-1&&part.bottom<=measure.box.bottom+1,'visible labels stay inside touch target');
 if(visible){
  assert.notEqual(measure.cueDisplay,'none');assert.ok(measure.cue.width>0&&measure.cue.height>0);
  assert.ok(Math.abs(measure.cue.right-(measure.box.right-measure.paddingRight-measure.borderRight))<=1,'software cue aligns to the right content edge');
  const left=measure.summary,right=measure.cue;assert.ok(left.right<=right.x+1||right.right<=left.x+1||left.bottom<=right.y+1||right.bottom<=left.y+1,'footer labels do not overlap');
 }else{assert.equal(measure.cueDisplay,'none');assert.equal(measure.cue.width,0);assert.equal(measure.cue.height,0);}
}
// Sample the painted surface behind the label, including gradients and translucent layers.
async function checkLabelContrast(label) {
  const foreground = await label.evaluate(el => getComputedStyle(el).color.match(/\d+/g).slice(0,3).map(Number));
  const image = await label.screenshot({scale:'css',style:':where(#caption,#source,#target,#name), :where(#caption,#source,#target,#name) * {color:transparent !important;text-shadow:none !important;}'});
  const ratios = await label.evaluate(async (_, {image,foreground}) => {
    const bitmap = new Image();
    bitmap.src = 'data:image/png;base64,' + image;
    await bitmap.decode();
    const canvas = document.createElement('canvas');
    canvas.width = bitmap.width; canvas.height = bitmap.height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(bitmap, 0, 0);
    const linear = n => n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4;
    const luminance = rgb => [0.2126,0.7152,0.0722].reduce((sum,weight,i) => sum + weight * linear(rgb[i]/255), 0);
    const fg = luminance(foreground);
    return [0.25,0.5,0.75].map(at => {
      const bg = luminance(ctx.getImageData(Math.floor(canvas.width*at), Math.floor(canvas.height/2), 1, 1).data);
      return (Math.max(bg,fg)+0.05)/(Math.min(bg,fg)+0.05);
    });
  }, {image:image.toString('base64'),foreground});
  assert.ok(Math.min(...ratios) >= 4.5, 'text/background contrast: ' + ratios.join(', '));
}
async function touchGesture(page,locator,kind){await locator.scrollIntoViewIfNeeded();const box=await locator.boundingBox();const x=box.x+box.width/2,y=box.y+box.height/2;const cdp=await page.context().newCDPSession(page);
 await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y,id:0}]});
 if(kind==='hold')await page.waitForTimeout(800);
 if(kind==='drag'){await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:x+70,y:y-70,id:0}]});}
 if(kind==='multi'){await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x,y,id:0},{x:x+30,y:y-30,id:1}]});}
 await cdp.send('Input.dispatchTouchEvent',{type:['cancel','multi'].includes(kind)?'touchCancel':'touchEnd',touchPoints:[]});await cdp.detach();await page.waitForTimeout(150);}
try{
for(const engine of (process.env.BROWSERS||'chromium,webkit').split(',')){
 browser=await pw[engine].launch(engine==='chromium'&&process.env.CHROME_CHANNEL?{channel:process.env.CHROME_CHANNEL}:{});
 for(const [layout,width,height] of [['v2_mobile',390,844],['v2_tablet',1024,1366]]){
  const context=await browser.newContext({viewport:{width,height},isMobile:true,hasTouch:true,userAgent:engine==='webkit'?`Mozilla/5.0 (${layout==='v2_tablet'?'iPad':'iPhone'}; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1`:'Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36'});
  await context.route('**/*',route=>route.request().url().startsWith(origin)?route.continue():route.abort());
  const page=await context.newPage();page.setDefaultTimeout(7000);page.on('pageerror',error=>console.error('BROWSER '+error.message));const prefix=engine+'/'+layout;
  if (layout==='v2_mobile') await check(prefix+'/ventilation-safe-area', async () => {
    try { await checkVentilationSafeArea(page, open); }
    finally { await page.setViewportSize({width,height}); }
  },page);
  // Safe-area taps use the browser's real rendering clock. Later cases advance HI's timers.
  await page.clock.install();
  await check(prefix+'/ventilation-mini', async () => {
    // Earlier saved cards can register their elements before the refreshed export in the same tab.
    await page.addInitScript(() => {
      if (new URL(location.href).searchParams.get('layout') === 'ventilation_mini') {
        for (const name of ['hi-ventilation-header-v38', 'hi-ventilation-mini-v38']) {
          customElements.define(name, class extends HTMLElement {});
        }
      }
    });
    await open(page, 'ventilation_mini');
    await checkVentilationMini(page, engine, layout, touchGesture);
  },page);
  const guidanceCase = async () => {
    await open(page, layout + '_guidance');
    async function update(status, headline, views, overrides = {}) {
      await page.evaluate(({status,headline,views,overrides}) => {
        const reason = status === 'manual' ? 'Manual control is active. Window advice is paused.' : 'Check outdoor conditions.';
        fixture.setState('sensor.hi_ventilation_guidance', status, {
          schema:1, entry:fixture.entry, status, reason, airing_advice_paused:false, system_effort_views:views, caption:reason, target:'Winter · 49–60% RH',
          face_headline: headline ?? (status === 'manual' ? 'Manual control is on' : 'Window ventilation advised'),
          face_detail: status === 'manual' ? 'Ventilation advice paused' : 'Check outdoor conditions',
          history_sources:Object.fromEntries(['temperature','humidity'].map(metric => [metric,
            Object.fromEntries(['house','outdoor'].map(role => [role,{entity_id:'sensor.example_'+role+'_'+metric,since:1}]))])),
          target_band:[49,60], temperature_band:[20,22], indoor:[21,50], outdoor:[12,60],
          qualified_rooms:1, included_rooms:1, configured_rooms:1, rooms:[{key:'room',room:'Example room',status,reason,indoor:[21,50]}],
          ...overrides
        });
      }, {status,headline,views,overrides});
    }
    await update('conditional');
    const header = page.locator('hi-ventilation-header-v39');
    if (layout === 'v2_mobile') {
      await page.setViewportSize({width:320,height:568});
      for (const headline of ['Window ventilation advised','Humidity on target','Window advice on hold','Sample details needed','Waiting for fresh readings','Sensor reading unavailable',
                              'Hold off on venting','No clear venting benefit','Ventilation advice paused',
                              'Set up window advice','Window advice unavailable','Check temperature target']) {
        await update('incomplete', headline);
        const line = header.locator('#caption').filter({hasText:headline});
        await line.waitFor();
        for (const font of ['', 'Verdana, "DejaVu Sans", sans-serif']) {
          const size = await line.evaluate((el, family) => {
            document.body.style.fontFamily = family;
            const range = document.createRange();
            range.selectNodeContents(el.firstElementChild);
            const style = getComputedStyle(el);
            const text = range.getBoundingClientRect(), card = el.getRootNode().host.closest('ha-card').getBoundingClientRect();
            return {lines:range.getClientRects().length, text:text.width, insideCard:text.left >= card.left && text.right <= card.right,
              available:el.clientWidth, font:style.font, fontSize:parseFloat(style.fontSize)};
          }, font);
          assert.ok(size.lines === 1 && size.text <= size.available && size.insideCard,
            `phone headline must fit without wrapping or clipping: ${headline} · ${JSON.stringify(size)}`);
          assert.ok(size.fontSize >= 16, 'phone headline retains readable type at the default text size');
        }
      }
    }
    for (const testWidth of [320,width]) {
      await page.setViewportSize({width:testWidth,height});
      await page.evaluate(() => { document.body.style.fontFamily = 'Verdana, "DejaVu Sans", sans-serif'; });
      for (const target of ['Spring · 47–58% RH','Summer · 51–60% RH','Autumn · 50–60% RH',
        'Winter · 49–60% RH','Custom · 64.5–74.5% RH',null]) {
        await update('incomplete', undefined, undefined, {target,face_detail:'Outdoor temperature & humidity'});
        const expected = target?.replace(' RH', '') || 'Unavailable';
        const value = header.locator('#target-value').filter({hasText:expected});
        await value.waitFor();
        const targetLine = header.locator('#target');
        assert.equal(await targetLine.textContent(), 'Target humidity · ' + expected);
        assert.equal(await header.locator('#logo').getAttribute('aria-describedby'), 'target');
        const fit = await targetLine.evaluate(el => {
          const range = document.createRange();
          range.selectNodeContents(el.firstChild);
          const label = range.getBoundingClientRect(), box = el.getBoundingClientRect();
          const labelFits = range.getClientRects().length === 1 && label.left >= box.left - .5;
          range.selectNodeContents(el.querySelector('#target-value'));
          const value = range.getBoundingClientRect();
          const card = el.getRootNode().host.closest('ha-card').getBoundingClientRect();
          return {single:labelFits && range.getClientRects().length === 1 && Math.abs(label.top - value.top) < 1,
            fits:value.right <= box.right + .5 && label.left >= card.left && value.right <= card.right, available:el.clientWidth,
            fontSize:parseFloat(getComputedStyle(el).fontSize)};
        });
        assert.ok(fit.fontSize >= 14, 'the third line retains readable type at the default text size');
        assert.ok(fit.single && fit.fits, `full target must fit on the third line: ${target} · ${JSON.stringify(fit)}`);
        assert.ok(await header.locator('#source').evaluate(el => {
          const range = document.createRange(); range.selectNodeContents(el.firstElementChild);
          return range.getClientRects().length === 1 && getComputedStyle(el).overflowX === 'auto';
        }), 'measurement detail stays on one readable, swipeable line');
      }
    }
    await page.evaluate(() => document.body.style.removeProperty('font-family'));
    await update('conditional');
    const logo = header.getByRole('button', {name:/Open indoor and outdoor air/});
    assert.ok(await logo.evaluate(el => {
      const style = getComputedStyle(el);
      return style.webkitTapHighlightColor === 'rgba(0, 0, 0, 0)' && style.outlineStyle === 'none';
    }));
    await logo.evaluate(el => {
      el.dataset.goldBounces = '0';
      const animate = el.animate.bind(el);
      el.animate = (...args) => { el.dataset.goldBounces = String(Number(el.dataset.goldBounces) + 1); return animate(...args); };
    });
    await update('adverse');
    await page.locator('hi-ventilation-header-v39[tone="rust"]').waitFor();
    const roomFace = {logo_tone:'gold',logo_headline:'Window ventilation advised',logo_detail:'Kitchen, Utility',
      caption:'Advice varies by room'};
    await update('mixed', undefined, undefined, roomFace);
    await header.locator('#logo[data-gold-bounces="1"]').waitFor();
    assert.equal(await header.getAttribute('tone'), 'gold');
    assert.equal(await header.locator('#caption').textContent(), 'Window ventilation advised');
    assert.equal(await header.locator('#source').textContent(), 'Kitchen, Utility');
    await update('mixed', undefined, undefined, roomFace);
    assert.equal(await logo.getAttribute('data-gold-bounces'), '1');
    await page.emulateMedia({reducedMotion:'reduce'});
    await update('steady');
    await page.locator('hi-ventilation-header-v39[tone="blue"]').waitFor();
    await update('conditional');
    await page.locator('hi-ventilation-header-v39[tone="gold"]').waitFor();
    assert.equal(await logo.getAttribute('data-gold-bounces'), '1');
    await update('priority', undefined, undefined, {logo_tone:'red',logo_headline:'HI alert active'});
    await page.locator('hi-ventilation-header-v39[tone="red"]').waitFor();
    await update('priority');
    await page.locator('hi-ventilation-header-v39[tone="grey"]').waitFor();
    await update('conditional');
    await page.locator('hi-ventilation-header-v39[tone="gold"]').waitFor();
    await page.evaluate(() => fixture.disconnect());
    await page.locator('hi-ventilation-header-v39[tone="grey"]').waitFor();
    await page.evaluate(() => { fixture.ready(); fixture.setState('sensor.air_control_mode','normal'); });
    assert.equal(await header.getAttribute('tone'), 'grey', 'cached window advice stays withdrawn after reconnect');
    await update('conditional');
    await page.locator('hi-ventilation-header-v39[tone="gold"]').waitFor();
    await update('priority', 'Ventilation advice paused', undefined, {
      cause:'priority', caption:'Follow HI status', face_detail:'Check Current Air Control'
    });
    await header.locator('#caption').filter({hasText:'Ventilation advice paused'}).waitFor();
    assert.equal(await header.locator('#source').boundingBox(), null);
    assert.ok(await header.locator('#target').isVisible());
    await page.locator('hi-ventilation-header-v39[tone="grey"]').waitFor();
    for (const [mode, title] of [['alert','HI alert active'],['co_emergency','CO emergency active']]) {
      await page.evaluate(mode => fixture.setState('sensor.air_control_mode',mode), mode);
      await header.locator('#caption').filter({hasText:title}).waitFor();
      assert.equal(await header.getAttribute('tone'), 'red');
      if (mode === 'alert') {
        assert.equal(await header.locator('#source').boundingBox(), null);
        assert.equal(await logo.getAttribute('aria-label'), 'Open indoor and outdoor air. HI alert active');
      } else {
        await header.locator('#source').filter({hasText:'Follow the CO alert'}).waitFor();
      }
      await logo.tap();
      const nativeAlert = header.getByRole('dialog');
      assert.ok((await nativeAlert.locator('.scope').textContent()).includes(title));
      await nativeAlert.getByRole('button',{name:'Close', exact:true}).tap();
    }
    await page.evaluate(() => fixture.setState('sensor.air_control_mode','normal'));
    await header.locator('#caption').filter({hasText:'Window advice unavailable'}).waitFor();
    const correctiveText = 'Briefly opening a window may help lower humidity in Example room. Check outdoor conditions.';
    await update('priority', undefined, undefined, {cause:'alert',logo_tone:'red',alert_airing:{
      text:correctiveText,rooms:[{key:'room',text:correctiveText}]}});
    await header.locator('#source').filter({hasText:'Advice · Example room'}).waitFor();
    await logo.tap();
    await header.locator('[data-field=correction]').filter({hasText:correctiveText}).waitFor();
    const previousFeed = await page.evaluate(() => fixture.hass.states['sensor.hi_ventilation_guidance']);
    // Manual can still carry corrective advice before the native mode catches up.
    await page.evaluate(() => fixture.setState('sensor.air_control_mode','manual_override'));
    for (const room of ['Front room', null]) {
      await page.evaluate(room => fixture.setState('sensor.active_alert_context', room || 'None',
        {alert_telemetry:room ? [{trigger_type:'humidity_danger',room}] : []}), room);
      await header.locator('[data-field=correction]').waitFor({state:'hidden'});
      await page.evaluate(feed => fixture.setState(feed.entity_id, feed.state, feed.attributes), previousFeed);
      await header.locator('[data-field=correction]').filter({hasText:correctiveText}).waitFor();
    }
    // A different native source in the same alert lane withdraws the old room's advice.
    await page.evaluate(() => fixture.setState('sensor.air_control_mode','alert'));
    await page.evaluate(() => fixture.setState('sensor.active_alert_context','New source',
      {alert_telemetry:[{trigger_type:'humidity_danger',room:'Another room',sensor:'sensor.example_rh'}]}));
    await header.locator('[data-field=correction]').waitFor({state:'hidden'});
    assert.equal(await header.getAttribute('tone'), 'red');
    await page.evaluate(feed => fixture.setState(feed.entity_id, feed.state, feed.attributes), previousFeed);
    await header.locator('[data-field=correction]').filter({hasText:correctiveText}).waitFor();
    await page.evaluate(() => fixture.setState('sensor.air_control_mode','normal'));
    await header.locator('[data-field=correction]').waitFor({state:'hidden'});
    await page.evaluate(feed => fixture.setState(feed.entity_id, feed.state, feed.attributes), previousFeed);
    const alertLocation = header.getByRole('combobox',{name:'Location'});
    await alertLocation.selectOption('room');
    const optionsNote = header.locator('[data-field=optionsNote]');
    assert.match(await optionsNote.textContent(),/venting may help lower humidity/i);
    assert.equal(await header.locator('[data-field=options]').isVisible(),false);
    const missing = 'Waiting for fresh outdoor temperature and humidity readings';
    await update('priority', undefined, undefined, {cause:'alert', rooms:[
      {key:'room',room:'Example room',status:'priority',direction:null,airing_note:missing}
    ]});
    await optionsNote.filter({hasText:missing}).waitFor({state:'attached'});
    assert.equal(await header.locator('[data-field=correction]').isVisible(),false);
    await page.evaluate(() => fixture.setState('sensor.air_control_mode','co_emergency'));
    await header.locator('#caption').filter({hasText:'CO emergency active'}).waitFor();
    assert.match(await optionsNote.textContent(),/CO emergency/);
    await page.evaluate(() => fixture.setState('sensor.air_control_mode','normal'));
    await update('priority', undefined, undefined, {cause:'alert',logo_tone:'red',alert_airing:{
      text:correctiveText,rooms:[{key:'room',text:correctiveText}]}});
    await header.locator('[data-field=correction]').filter({hasText:correctiveText}).waitFor();
    await header.getByRole('button',{name:'Close',exact:true}).tap();
    async function holdLogo() {
      if (engine === 'chromium') { await touchGesture(page, logo, 'hold'); return; }
      await logo.scrollIntoViewIfNeeded();
      const box = await logo.boundingBox();
      await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
      await page.mouse.down(); await page.clock.fastForward(650); await page.mouse.up();
    }
    if (engine === 'chromium') {
      for (const gesture of ['drag','cancel','multi']) await touchGesture(page, logo, gesture);
      assert.equal(await page.evaluate(() => fixture.events.services.length),0);
    }
    await holdLogo();
    const pauseMessage = 'Ventilation advice is paused. The logo stays red until the alert clears.';
    await header.locator('.hi-pause-notice').filter({hasText:pauseMessage}).waitFor();
    assert.equal(await header.getAttribute('tone'),'red');
    assert.equal(await header.locator('dialog[open]').count(),0);
    await logo.tap();
    await header.locator('[data-field=pauseNote]').filter({hasText:pauseMessage}).waitFor();
    assert.match(await optionsNote.textContent(), /Hold the logo to resume/);
    assert.equal(await header.locator('[data-field=correction]').isVisible(),false);
    await header.getByRole('button',{name:'Close',exact:true}).tap();
    await update('priority',undefined,undefined,{cause:'user_paused',logo_tone:'purple',airing_advice_paused:true});
    await page.locator('hi-ventilation-header-v39[tone="purple"]').waitFor();
    await holdLogo();
    await header.locator('.hi-pause-notice').filter({hasText:'Ventilation advice resumed.'}).waitFor();
    assert.deepEqual(await page.evaluate(() => fixture.events.services.map(e=>[e.service,e.data.paused])),
      [['set_airing_advice_paused',true],['set_airing_advice_paused',false]]);
    await update('conditional');
    await page.evaluate(() => { fixture.denyPause=true; });
    await logo.tap();
    const pauseButton=header.getByRole('button',{name:'Pause ventilation advice',exact:true});
    const requestCount = await page.evaluate(() => fixture.events.services.length);
    await pauseButton.focus(); await page.keyboard.press('Enter');
    await header.locator('dialog[open] [role=status]').filter({hasText:'Could not change ventilation advice'}).waitFor();
    const rejected = await page.evaluate(() => ({
      requests:fixture.events.services, paused:fixture.hass.states['sensor.hi_ventilation_guidance'].attributes.airing_advice_paused
    }));
    assert.equal(rejected.requests.length, requestCount + 1);
    assert.deepEqual(rejected.requests.at(-1), {domain:'humidity_intelligence',service:'set_airing_advice_paused',
      data:{entity_id:'sensor.hi_ventilation_guidance',binding:await page.evaluate(() => fixture.entry),paused:true}});
    assert.equal(rejected.paused, false);
    assert.equal(await header.getAttribute('tone'),'gold');
    await header.getByRole('button',{name:'Close',exact:true}).tap();
    await page.evaluate(() => { fixture.denyPause=false; fixture.reset(); });
    await update('conditional');
    await page.locator('hi-ventilation-header-v39[tone="gold"]').waitFor();
    await page.emulateMedia({reducedMotion:'no-preference'});
    await logo.tap();
    const dialog = header.getByRole('dialog');
    const location = dialog.getByRole('combobox', {name:'Location'});
    const mobile = layout === 'v2_mobile';
    const statusToggle = dialog.locator('button[aria-controls="hi-guidance-reason"]');
    const optionsToggle = dialog.getByRole('button', {name:'Compare room options', exact:true});
    const effortToggle = dialog.getByRole('button', {name:'System effort', exact:true});
    const reason = dialog.locator('.reason');
    assert.ok(await dialog.locator('.scope').isVisible());
    assert.equal(await reason.isVisible(), false);
    assert.equal(await dialog.locator('[data-field=coverage]').isVisible(), !mobile);
    assert.equal(await dialog.locator('#hi-gauges').isVisible(), !mobile);
    if (mobile) {
      const headline = await dialog.locator('.scope').boundingBox();
      const graph = await dialog.locator('.hi-plate').boundingBox();
      assert.ok(headline.y + headline.height <= graph.y && graph.y + graph.height <= height);
      const evidence = await dialog.locator('summary').filter({hasText:'Calculation and sample evidence'}).boundingBox();
      const options = await optionsToggle.boundingBox(), effort = await effortToggle.boundingBox();
      assert.ok(options.y >= evidence.y + evidence.height && effort.y >= options.y + options.height);
      await optionsToggle.focus();
      await optionsToggle.press('Enter');
      assert.ok(await dialog.locator('[data-field=coverage]').isVisible());
      await effortToggle.tap();
    }
    await statusToggle.tap();
    assert.ok(await reason.isVisible());
    const table = dialog.getByRole('table', {name:'Room readings and ventilation advice'});
    assert.ok(await table.isVisible());
    assert.deepEqual(await table.locator('thead th').allTextContents(), ['Room','Temp.','RH','Venting']);
    assert.equal(await table.locator('tbody tr').count(), 1);
    const timedRoom = {key:'room',room:'Example room',status:'incomplete',reason:'Waiting for readings',
      airing_note:'Outdoor temperature out of date',indoor:[17,68],option_summary:'Warming could meet both targets.',
      timing_details:['Outdoor temperature last changed 19 minutes earlier (15-minute limit).']};
    await update('incomplete', undefined, undefined, {rooms:[timedRoom]});
    const roomLink = table.getByRole('button', {name:'Example room · View room evidence'});
    await roomLink.focus();
    await roomLink.press('Enter');
    const roomEvidence = dialog.locator('#hi-evidence');
    assert.equal(await location.inputValue(), 'room');
    assert.ok(await roomEvidence.evaluate(e => e.open && e.getRootNode().activeElement === e.querySelector('summary')));
    assert.equal(await roomEvidence.getByRole('listitem').innerText(), timedRoom.timing_details[0]);
    assert.equal(await dialog.locator('[data-field=optionsVerdict]').innerText(), timedRoom.option_summary);
    await update('conditional', undefined, undefined, {rooms:[{key:'room',room:'Example room',indoor:[21,50]}]});
    await dialog.locator('[data-field=clockEvidence]').waitFor({state:'hidden'});
    assert.equal(await dialog.locator('[data-field=optionsVerdict]').isVisible(), false);
    await location.selectOption('');
    await dialog.getByRole('button', {name:'Gauge view'}).tap();
    assert.equal(await dialog.locator('svg.hi-eff-gauge:visible').count(), 2);
    await dialog.getByRole('button', {name:'Numbers view'}).tap();
    await update('conditional', undefined, ['mini']);
    await dialog.locator('.hi-effort').waitFor({state:'hidden'});
    await update('conditional', undefined, ['full']);
    await dialog.locator('.hi-effort').waitFor({state:'visible'});
    await location.selectOption('room');
    await update('conditional', undefined, ['full'], {
      temperature_band:[20,20.5], outdoor:[50,50],
      rooms:[{key:'room',room:'Example room',indoor:[20.5,54.5]}],
    });
    async function assertGraphFits(surface) {
      for (const graphWidth of [320,width]) {
        await page.setViewportSize({width:graphWidth,height});
        const geometry = await surface.locator('.hi-plate').evaluate(plate => {
          const rim = plate.getBoundingClientRect();
          const centre = rect => [rect.x + rect.width / 2, rect.y + rect.height / 2];
          const [x,y] = centre(rim);
          const outdoor = plate.querySelector('.hi-out').getBoundingClientRect();
          const [ox,oy] = centre(outdoor);
          const [ix,iy] = centre(plate.querySelector('.hi-in').getBoundingClientRect());
          const target = plate.querySelector('.hi-target').getBoundingClientRect();
          return {
            outdoorMargin:rim.width/2 - Math.hypot(ox-x,oy-y) - outdoor.width/2,
            outdoorInOuterRing:oy < target.top,
            indoorAtUpperTarget:Math.abs(ix-x) <= 1 && Math.abs(iy-target.top) <= 1,
          };
        });
        assert.ok(geometry.outdoorMargin >= 2, `outdoor marker must clear the rim: ${geometry.outdoorMargin}px`);
        assert.ok(geometry.outdoorInOuterRing && geometry.indoorAtUpperTarget,
          'an extreme reading occupies the outer ring and a band-edge reading stays on the green circle');
      }
    }
    // The same station can qualify on a room's clock while a different quartet waits.
    const roomTiming = async (houseOutdoor, roomQualified) => update('incomplete', undefined, ['full'], {
      timing_basis:'mixed', observed_outdoor:[50,50], outdoor:houseOutdoor, temperature_band:[20,20.5],
      rooms:[{key:'room',room:'Example room',indoor:[20.5,54.5],timing_basis:'ha_report',outdoor_qualified:roomQualified}],
    });
    await roomTiming([50,50], false);
    await dialog.locator('.hi-last-reported').waitFor();
    assert.match(await dialog.locator('[data-field=timingBasis]').textContent(), /bridge and Home Assistant/);
    await location.selectOption('');
    await dialog.locator('.hi-last-reported').waitFor({state:'hidden'});
    assert.match(await dialog.locator('[data-field=timingBasis]').textContent(), /Timing varies by room/);
    await roomTiming(null, true);
    await dialog.locator('.hi-last-reported').waitFor();
    await location.selectOption('room');
    await dialog.locator('.hi-last-reported').waitFor({state:'hidden'});
    assert.ok(await dialog.locator('.hi-out').isVisible());
    await update('conditional', undefined, ['full'], {
      temperature_band:[20,20.5], outdoor:[50,50], rooms:[{key:'room',room:'Example room',indoor:[20.5,54.5]}],
    });
    await assertGraphFits(dialog);
    await checkOutdoorMarker(page, dialog);
    await dialog.locator('.hi-zoom').tap();
    const compact = header.getByRole('dialog',{name:'Indoor target graph'});
    await compact.waitFor();
    assert.match(await compact.innerText(),/Example room/);
    assert.match(await compact.locator('.hi-band').innerText(), /49–60% ·/);
    assert.equal(await compact.locator('select,details').count(),0);
    await assertGraphFits(compact);
    await checkOutdoorMarker(page, compact);
    const closeGraph = compact.getByRole('button',{name:'Close graph'});
    await page.keyboard.press('Tab');
    await closeGraph.focus();
    assert.ok(await closeGraph.evaluate(el => {
      const box = el.getBoundingClientRect(), modal = el.closest('dialog').getBoundingClientRect();
      const style = getComputedStyle(el), outline = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
      return el.matches(':focus-visible') && outline > 0 && box.top - outline >= modal.top && box.right + outline <= modal.right;
    }), 'close graph keeps its keyboard focus outline inside the compact dialog');
    await closeGraph.tap();
    assert.equal(await location.inputValue(),'room');
    assert.ok(await dialog.locator('.hi-zoom').evaluate(el=>el.matches(':focus')));
    await header.evaluate(el => {
      el.requests = [];
      el.link.sendMessagePromise = async req => {
        if (req.include_start_time_state !== false) throw new Error('Unverifiable boundary baseline');
        el.requests.push(req.entity_ids);
        const t = Date.parse(req.start_time)/1000;
        const make = (offset,state,unit) => ({lu:t+offset,s:state,a:{unit_of_measurement:unit}});
        if (req.entity_ids[0].endsWith('humidity')) return {};
        return Object.fromEntries(req.entity_ids.map(id=>[id,[make(1,'68','°F'),make(30,'unavailable','°C'),make(70,'22','°C')]]));
      };
    });
    await dialog.locator('.hi-trends summary').tap();
    await dialog.locator('.house-series').waitFor({state:'attached'});
    const chart = dialog.locator('.hi-trend-chart');
    assert.ok(await chart.isVisible());
    assert.ok(await chart.evaluate(el => el.clientWidth > 150 && el.clientHeight > 100));
    assert.match(await dialog.locator('.hi-house-line b').innerText(),/20 – 22 °C/);
    assert.equal((await dialog.locator('.house-series').getAttribute('d')).split('M').length,3);
    await dialog.getByRole('button',{name:'Humidity',exact:true}).tap();
    await dialog.getByText('No readings available for this period.').waitFor();
    assert.equal(await chart.isVisible(),false);
    assert.deepEqual(await header.evaluate(el=>el.requests),[
      ['sensor.example_house_temperature','sensor.example_outdoor_temperature'],
      ['sensor.example_house_humidity','sensor.example_outdoor_humidity']]);
    await header.evaluate(el => {
      const history = structuredClone(el.data.history_sources);
      history.humidity.outdoor = null;
      el.observation = {...el.data,history_sources:history};
    });
    await dialog.locator('.hi-out-line b').filter({hasText:'Source unavailable'}).waitFor();
    assert.equal(await dialog.locator('.hi-house-line b').innerText(),'No readings available');
    await dialog.locator('.hi-trends summary').tap();
    await update('manual');
    await dialog.locator('.reason').filter({hasText:/Manual control is active/}).waitFor();
    assert.equal(await header.locator('#caption').textContent(), 'Manual control is on');
    assert.equal(await header.locator('#source').textContent(), 'Ventilation advice paused');
    assert.equal(await dialog.locator('[data-field=options]').isVisible(), false);
    assert.equal(await location.inputValue(), 'room');
    await page.keyboard.press('Escape');
    await dialog.waitFor({state:'hidden'});
    assert.ok(await logo.evaluate(el => el.matches(':focus')));
    await page.keyboard.press('Enter');
    assert.equal(await location.inputValue(), '');
    assert.equal(await reason.isVisible(), false);
    assert.equal(await dialog.locator('#hi-gauges').isVisible(), !mobile);
    await dialog.getByRole('button', {name:'Close'}).tap();
    const chip = page.locator('#status .cv-chip').first();
    await chip.tap();
    const native = page.locator('dialog[data-hi-summary-dialog][open]');
    await native.getByRole('button', {name:'View history'}).tap();
    await native.getByRole('heading', {name:'Recorded reason'}).waitFor();
    await page.keyboard.press('Escape');
    assert.ok(await chip.evaluate(el => el.matches(':focus')));
  };
  await check(prefix+'/ventilation-guidance', async () => {
    const originalViewport = page.viewportSize();
    const reducedMotion = await page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
    try { await guidanceCase(); }
    finally {
      await page.setViewportSize(originalViewport);
      await page.emulateMedia({reducedMotion:reducedMotion ? 'reduce' : 'no-preference'});
    }
  }, page);
  await check(prefix+'/guidance-dialog-lifecycle', async () => {
    await open(page, layout + '_guidance');
    const header = page.locator('hi-ventilation-header-v39'), logo = header.locator('#logo');
    const full = header.locator('#hi-full'), quick = header.locator('.hi-quick');
    await page.evaluate(() => fixture.setState('sensor.hi_ventilation_guidance', 'steady', {
      schema:1,entry:fixture.entry,status:'steady',rooms:[],target_band:[49,60],temperature_band:[20,22],
      indoor:[21,55],outdoor:[20,50],airing_advice_paused:false
    }));
    await logo.tap();
    await page.clock.fastForward(100000);
    await full.getByRole('combobox').focus();
    await page.keyboard.press('Tab');
    await page.clock.fastForward(25000);
    assert.ok(await full.isVisible(), 'keyboard activity renews the deadline');
    await full.locator('.hi-zoom').tap();
    await page.clock.fastForward(110000);
    assert.ok(await quick.isVisible(), 'opening the graph starts its own deadline');
    await page.clock.fastForward(11000);
    assert.equal(await header.locator('dialog[open]').count(), 0);
    await logo.tap();
    await full.locator('.hi-zoom').tap();
    await page.evaluate(() => fixture.disconnect());
    await quick.waitFor({state:'hidden'});
    await full.waitFor({state:'hidden'});
  }, page);
  await check(prefix+'/dashboard-theme-contrast', async () => {
    await open(page, layout + '_guidance');
    const header = page.locator('hi-ventilation-header-v39');
    for (const theme of [['#141414','#5e5e5e'], ['#e1e1e1','#9b9b9b']]) {
      await page.evaluate(([primary, secondary]) => {
        const style = document.documentElement.style;
        style.setProperty('--primary-text-color', primary);
        style.setProperty('--secondary-text-color', secondary);
      }, theme);
      const colors = await header.evaluate(el => ['#caption','#source','#target'].map(
        selector => getComputedStyle(el.shadowRoot.querySelector(selector)).color));
      assert.deepEqual(colors, ['rgb(241, 245, 249)','rgb(203, 213, 225)','rgb(203, 213, 225)']);
      for (const selector of ['#caption','#source','#target']) {
        const line = header.locator(selector);
        if (await line.isVisible()) await checkLabelContrast(line);
      }
      for (const name of ['Humidity','Condensation','Mould','7 Day Drift','System','Manual']) {
        const label = page.locator('button-card[data-hi-name="'+name+'"] #name').first();
        assert.equal(await label.evaluate(el => getComputedStyle(el).color), 'rgb(241, 245, 249)', name);
        await checkLabelContrast(label);
      }
      assert.equal(await page.evaluate(() => document.documentElement.style.getPropertyValue('--primary-text-color')), theme[0]);
    }
  }, page);
  await check(prefix+'/chip-touch-and-keyboard-focus', async () => {
    await open(page, layout + '_guidance');
    await page.evaluate(() => {
      const state = fixture.hass.states[fixture.mapping['sensor.hi_diagnostics']];
      const config = state.attributes.config || {};
      fixture.setState('sensor.hi_diagnostics', state.state, {...state.attributes,
        config:{...config, slope:{...config.slope, show_temperature_chips:true}}});
    });
    const panel = page.locator('button-card[data-hi-name="Current Air Control"]').first();
    for (const group of ['status', 'aq', 'humidity', 'temperature']) {
      const chip = panel.locator('#' + group + ' .cv-chip').first();
      await chip.tap();
      await opened(page);
      await close(page);
      assert.ok(await chip.evaluate(el => el.matches(':focus')));
      const ring = await chip.evaluate(el => getComputedStyle(el).outlineStyle);
      assert.equal(ring, group === 'status' ? 'solid' : 'none');
      // Return via the adjacent tab stop inside this panel's shadow root.
      const last = group === 'temperature';
      await page.keyboard.press(last ? 'Shift+Tab' : 'Tab');
      await page.keyboard.press(last ? 'Tab' : 'Shift+Tab');
      assert.ok(await chip.evaluate(el => el.matches(':focus-visible') && getComputedStyle(el).outlineStyle === 'solid'),
        'Keyboard navigation restores visible focus for '+group);
    }
    assert.equal(await page.evaluate(() => fixture.events.services.length), 0);
  }, page);
  await check(prefix+'/complete-mount',async()=>{await open(page,layout);environments.push({engine,layout,viewport:{width,height},browser:browser.version(),playwright:require(path.join(path.dirname(require.resolve(process.env.PLAYWRIGHT_MODULE||'playwright')),'package.json')).version,...await page.evaluate(()=>({userAgent:navigator.userAgent,maxTouchPoints:navigator.maxTouchPoints,coarse:matchMedia('(pointer:coarse)').matches}))});assert.ok(await page.locator('button-card').count()>10);assert.equal(await page.evaluate(()=>matchMedia('(pointer:coarse)').matches),true);if(engine==='chromium')assert.ok(await page.evaluate(()=>navigator.maxTouchPoints)>0);assert.deepEqual(await page.evaluate(()=>fixture.events.errors),[]);},page);
  await check(prefix+'/LED-touch-label-dot-hit-area',async()=>{await open(page,layout);for(const part of ['.hi-ui-revision-label','.hi-ui-revision-led','.hi-update-label']){await page.locator(part).tap();assert.equal(await page.locator('dialog.hi-ui-revision-details[open]').count(),1);await close(page);}const button=page.locator('.hi-ui-revision');await button.scrollIntoViewIfNeeded();const b=await button.boundingBox();assert.ok(b.height>=44,'real footer button has a 44px minimum touch target');await page.touchscreen.tap(b.x+4,b.y+4);assert.equal(await page.locator('dialog.hi-ui-revision-details[open]').count(),1);await close(page);assert.ok((await page.evaluate(()=>fixture.events.touch)).every(e=>e.trusted));assert.equal(await page.evaluate(()=>fixture.events.actions.length),0);assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  for(const variant of ['', '_adaptive']){
   const targetLayout=layout+variant, footerPrefix=prefix+'/beta4-footer'+(variant||'-native');
   await check(footerPrefix+'/reported-statuses-and-independent-UI',async()=>{
    await open(page,targetLayout);const footer=page.locator('.hi-ui-revision');
    for(const [name,status,label] of [['missing','unverified','Updates unverified'],['unavailable','unverified','Updates unverified'],['unknown','unverified','Updates unverified'],['reported_update','reported_update','↑ Update available'],['no_update_reported','no_update_reported','No update reported'],['skipped','skipped','Update skipped'],['in_progress','in_progress','HI update in progress']]){
     await page.evaluate(name=>fixture.updateCase(name),name);await footer.locator('.hi-update-label').filter({hasText:label}).waitFor({state:name==='no_update_reported'?'hidden':'visible'});
     assert.equal(await footer.getAttribute('data-update-status'),status);assert.equal(await footer.getAttribute('data-status'),'current');
     assert.equal(await footer.locator('.hi-ui-revision-label').textContent(),'UI current');
     assert.match(await footer.getAttribute('aria-label'),/Open UI and software versions/);
     await footer.tap();const details=page.locator('dialog.hi-ui-revision-details[open]');await details.waitFor();
     assert.equal(await details.getAttribute('aria-label'),'UI and software versions');
     assert.equal(await details.locator('[data-view-update]').count(),status==='unverified'?0:1);
     assert.match(await details.textContent(),/fresh Internet check and the running version are not verified/);
     if(name==='no_update_reported')assert.match(await details.textContent(),/downloaded version is ahead/);
     await close(page);
    }
    await page.evaluate(()=>{fixture.updateCase('reported_update');fixture.uiUpdate();});
    await footer.locator('.hi-ui-revision-label').filter({hasText:'UI update'}).waitFor();
    assert.equal(await footer.getAttribute('data-status'),'update');assert.equal(await footer.getAttribute('data-update-status'),'reported_update');
    await footer.tap();assert.match(await page.locator('dialog[open]').textContent(),/UI update[\s\S]*Update available/);await close(page);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);assert.equal(await page.evaluate(()=>fixture.events.actions.length),0);
   },page);
   await check(footerPrefix+'/quiet-state-matrix-and-transitions',async()=>{
    await open(page,targetLayout);const footer=page.locator('.hi-ui-revision'),observations=[];
    const providerCases=[['no_update_reported','no_update_reported','No update reported'],['reported_update','reported_update','Update available'],['skipped','skipped','Update skipped'],['in_progress','in_progress','HI update in progress'],['missing','unverified','Updates unverified'],['no_update_reported','no_update_reported','No update reported']];
    for(const [ui,label] of [['current','UI current'],['update','UI update'],['different','UI differs'],['unknown','UI unverified']]){
     let leftPosition,ledColor;
     for(const [fixture,status,softwareLabel] of providerCases){
      await page.evaluate(({fixture:provider,ui})=>{window.fixture.updateCase(provider);window.fixture.uiCase(ui);},{fixture,ui});
      await page.locator(`.hi-ui-revision[data-status="${ui}"][data-update-status="${status}"]`).waitFor();
      assert.equal(await footer.locator('.hi-ui-revision-label').textContent(),label);
      assert.equal(await footer.getAttribute('aria-label'),`${label}. ${softwareLabel}. Open UI and software versions`);
      assert.equal(await footer.locator('.hi-update-label').textContent(),(status==='reported_update'?'↑ ':'')+softwareLabel);
      assert.equal(await footer.locator('.hi-update-label').isVisible(),status!=='no_update_reported');
      const measure=await footerMeasure(footer);assertFooterGeometry(measure,status!=='no_update_reported');
      const currentColor=await footer.locator('.hi-ui-revision-led').evaluate(element=>getComputedStyle(element).backgroundColor);
      const relativeLeft=measure.summary.x-measure.box.x;
      if(leftPosition===undefined){leftPosition=relativeLeft;ledColor=currentColor;}else{assert.equal(relativeLeft,leftPosition,'provider transitions do not move revision summary');assert.equal(currentColor,ledColor,'provider transitions do not alter revision LED');}
      await footer.focus();await page.keyboard.press('Enter');const detail=page.locator('dialog.hi-ui-revision-details[open]');await detail.waitFor();
      assert.equal(await detail.getByRole('heading',{name:softwareLabel,exact:true}).count(),1);
      if(status==='no_update_reported')assert.match(await detail.textContent(),/HACS reports no update/);
      if(status==='reported_update')assert.match(await detail.textContent(),/HACS reports an update/);
      await close(page);observations.push({ui,providerStatus:status,visible:status!=='no_update_reported',measure});
     }
    }
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);assert.equal(await page.evaluate(()=>fixture.events.actions.length),0);
    fs.writeFileSync(path.join(output,`${engine}-${targetLayout}-beta4-status-matrix.json`),JSON.stringify({provenance:'20 distinct backend-derived UI/provider combinations, plus quiet-state return transitions; synthetic loopback fixture',observations},null,2));
   },page);
   await check(footerPrefix+'/keyboard-and-exact-native-handoff',async()=>{
    await open(page,targetLayout);await page.evaluate(()=>fixture.updateCase('reported_update'));const footer=page.locator('.hi-ui-revision');
    for(const key of ['Enter','Space']){await footer.focus();await page.keyboard.press(key);await opened(page);assert.equal(await page.locator('dialog[open]').count(),1);await page.keyboard.press('Escape');}
    await footer.locator('.hi-update-label').tap();await page.getByRole('button',{name:'View update',exact:true}).tap();
    await page.locator('dialog[data-native-stub=true][open]').waitFor();assert.equal(await page.locator('dialog.hi-ui-revision-details').count(),0);
    assert.deepEqual(await page.evaluate(()=>fixture.events.moreInfo),[{entityId:'update.fixture_hi_renamed'}]);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);assert.equal(await page.evaluate(()=>fixture.events.actions.length),0);await close(page);
   },page);
   await check(footerPrefix+'/stale-provider-and-dialog-retarget-guard',async()=>{
    await open(page,targetLayout);const footer=page.locator('.hi-ui-revision');
    for(const change of [{state:'unavailable'},{attributes:{latest_version:'2.1.1-beta.5'}}]){
     await page.evaluate(()=>fixture.updateCase('reported_update'));await footer.tap();
     await page.evaluate(change=>fixture.providerChange(change),change);await page.getByRole('button',{name:'View update',exact:true}).tap();
     await page.locator('[data-update-action-status]').filter({hasText:'Close and reopen'}).waitFor();assert.equal(await page.evaluate(()=>fixture.events.moreInfo.length),0);await close(page);
     await footer.tap();assert.equal(await page.locator('[data-view-update]').count(),0);await close(page);
    }
    await page.evaluate(()=>fixture.updateCase('reported_update'));await footer.tap();await page.evaluate(()=>fixture.renameUpdateSource());
    await page.getByRole('button',{name:'View update',exact:true}).tap();await page.locator('[data-update-action-status]').filter({hasText:'Close and reopen'}).waitFor();
    assert.equal(await page.evaluate(()=>fixture.events.moreInfo.length),0);await close(page);await footer.tap();await page.getByRole('button',{name:'View update',exact:true}).tap();
    assert.deepEqual(await page.evaluate(()=>fixture.events.moreInfo),[{entityId:'update.fixture_hi_replaced'}]);await close(page);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
   },page);
   await check(footerPrefix+'/version-text-escaped',async()=>{
    await open(page,targetLayout);await page.evaluate(()=>fixture.updateCase('escaped_version'));await page.locator('.hi-ui-revision').tap();
    const details=page.locator('dialog[open]');assert.match(await details.textContent(),/<b data-fixture-untrusted="yes">beta<\/b>/);assert.equal(await details.locator('[data-fixture-untrusted]').count(),0);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);assert.deepEqual(await page.evaluate(()=>fixture.events.errors),[]);await close(page);
   },page);
   await check(footerPrefix+'/disconnect-freshness-duplicate-cleanup',async()=>{
    await open(page,targetLayout);await page.evaluate(()=>fixture.updateCase('reported_update'));const footer=page.locator('.hi-ui-revision');await footer.tap();
    await page.evaluate(()=>fixture.disconnect());assert.equal(await page.locator('dialog[open]').count(),0);assert.equal(await footer.getAttribute('data-update-status'),'unverified');
    await page.evaluate(()=>fixture.ready());assert.equal(await footer.getAttribute('data-update-status'),'unverified');
    await page.evaluate(()=>fixture.fresh());await page.locator('.hi-ui-revision[data-update-status="reported_update"]').waitFor();
    await page.evaluate(()=>fixture.duplicate());assert.equal(await footer.count(),2);
    await footer.nth(0).tap();await opened(page);await close(page);await footer.nth(1).tap();await opened(page);assert.equal(await page.locator('dialog[open]').count(),1);
    await page.evaluate(()=>fixture.remove());await page.locator('dialog[open]').waitFor({state:'hidden'});assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
   },page);
   await check(footerPrefix+'/responsive-footer-and-details',async()=>{
    const measurements=[];
    for(const viewportWidth of [...new Set([320,390,width])]){
     await page.setViewportSize({width:viewportWidth,height:1024});await open(page,targetLayout);
     for(const status of ['no_update_reported','reported_update','in_progress','missing'])for(const scale of [1,2]){
      await page.evaluate(status=>fixture.updateCase(status),status);
      const footer=page.locator('.hi-ui-revision');
      // Local font-size stress tests wrapping; this is not an OS accessibility setting.
      await footer.evaluate((element,scale)=>{element.style.fontSize=11*scale+'px';element.style.lineHeight=20*scale+'px';},scale);
      await footer.scrollIntoViewIfNeeded();const measure=await footerMeasure(footer);assertFooterGeometry(measure,status!=='no_update_reported');
      if(scale===2&&viewportWidth===320&&status==='in_progress')assert.ok(measure.cue.y>=measure.summary.bottom,'large text wraps below the revision summary');
      const capture=engine==='chromium'&&!variant&&((scale===1&&['no_update_reported','reported_update'].includes(status))||(scale===2&&viewportWidth===320&&status==='in_progress'));
      if(capture)await footer.screenshot({path:path.join(output,`${layout}-beta4-footer-${status}-${viewportWidth}-${scale}x-offline-fixture.png`)});
      if(status==='reported_update'&&scale===1){
       await footer.tap();const dialog=page.locator('dialog[open]');const details=await dialog.evaluate(element=>({overflow:element.scrollWidth>element.clientWidth,width:element.getBoundingClientRect().width}));
       assert.equal(details.overflow,false);assert.ok(details.width<=viewportWidth);if(engine==='chromium'&&!variant)await dialog.screenshot({path:path.join(output,`${layout}-beta4-details-${viewportWidth}-offline-fixture.png`)});
       measurements.push({viewportWidth,status,scale,...measure,details});await close(page);
      }else measurements.push({viewportWidth,status,scale,...measure});
     }
    }
    fs.writeFileSync(path.join(output,`${engine}-${targetLayout}-beta4-measurements.json`),JSON.stringify({provenance:'Synthetic normalized provider state; production-generated layouts; scale2 is local font-size/line-height stress only; no live Home Assistant or physical device',measurements},null,2));
    await page.setViewportSize({width,height});assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
   },page);
  }
  await check(prefix+'/all-custom-dialogs-touch-close',async()=>{await open(page,layout);for(const name of ['Humidity','Condensation','Mould','7 Day Drift','Current Air Control','Ready','Zone 1','Zone 2','AQ','Stability Score']){const card=page.locator(`button-card[data-hi-name="${name}"]`);await card.locator('#card').tap();await opened(page);assert.equal(await page.locator('dialog[open]').count(),1,name);await close(page);assert.equal(await page.locator('dialog[open]').count(),0,name);}assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  await check(prefix+'/stability-attribute-only-invalidation', async()=>{
   for(const [where,attribute] of [['owner','hidden'],['owner','inert'],['opener','disabled'],['opener','tabindex']]){
    await open(page,layout);
    const owner=page.locator('button-card[data-hi-name="Stability Score"]');
    const opener=owner.locator('#card');
    await opener.tap();
    const dialog=page.locator('dialog[data-hi-stability-dialog]');
    await page.locator('dialog[data-hi-stability-dialog][open]').waitFor();
    await (where==='owner'?owner:opener).evaluate((node,key)=>{
     node.setAttribute(key,key==='tabindex'?'-1':'');
    },attribute);
    await dialog.waitFor({state:'detached',timeout:2000});
    assert.equal(await opener.evaluate(node=>node.getRootNode().activeElement===node),false);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
   }
  },page);
  await check(prefix+'/stability-reparent-to-edit-wrapper', async()=>{
   await open(page,layout);
   const opener=page.locator('button-card[data-hi-name="Stability Score"] #card');
   await opener.tap();
   await page.locator('dialog[data-hi-stability-dialog][open]').waitFor();
   // HA's Sections editor moves the existing card into a slotted inert wrapper.
   await page.evaluate(()=>{
    const host=document.querySelector('#fixture');
    const card=host.firstElementChild;
    const editor=document.createElement('hui-card-edit-mode');
    editor.attachShadow({mode:'open'}).innerHTML='<div inert><slot></slot></div>';
    editor.append(card);
    host.append(editor);
   });
   await page.locator('dialog[data-hi-stability-dialog]').waitFor({state:'detached',timeout:2000});
   assert.equal(await opener.evaluate(node=>node.getRootNode().activeElement===node),false);
   assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
  },page);
  await check(prefix+'/stability-navigation-selected-tab', async()=>{
   await open(page,layout);
   // The HA tab hosts are in hui-root's shadow tree, slotted into the tab group.
   await page.evaluate(()=>{
    const dashboard=document.createElement('hui-root');
    const root=dashboard.attachShadow({mode:'open'});
    const group=document.createElement('ha-tab-group');
    group.attachShadow({mode:'open'}).innerHTML='<slot name="nav"></slot>';
    for(const label of ['Before','After']){
     const tab=document.createElement('ha-tab-group-tab');
     tab.slot='nav';tab.tabIndex=0;tab.textContent=label;
     tab.setAttribute('role','tab');tab.setAttribute('aria-selected',String(label==='Before'));
     group.append(tab);
    }
    root.append(group,document.querySelector('#fixture'));
    document.body.append(dashboard);
   });
   await page.locator('button-card[data-hi-name="Stability Score"] #card').tap();
   await page.locator('dialog[data-hi-stability-dialog][open]').waitFor();
   await page.evaluate(()=>{
    const root=document.querySelector('hui-root').shadowRoot;
    const [before,after]=root.querySelectorAll('ha-tab-group-tab');
    window.dispatchEvent(new Event('location-changed'));
    requestAnimationFrame(()=>{
     before.setAttribute('aria-selected','false');
     after.setAttribute('aria-selected','true');
    });
   });
   await page.locator('dialog[data-hi-stability-dialog]').waitFor({state:'detached',timeout:2000});
   await page.waitForFunction(()=>document.querySelector('hui-root').shadowRoot.activeElement?.textContent==='After');
   assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
  },page);
  await check(prefix+'/queued-summary-attribute-only-retarget', async()=>{
   await open(page,layout);
   const owner=page.locator('button-card[data-hi-name="Humidity"]');
   await owner.locator('#card').tap();
   const dialog=page.locator('dialog[data-hi-summary-dialog]');
   await dialog.waitFor();
   await owner.locator('template.hi-summary-template').evaluate(template=>{
    template.setAttribute('data-hi-binding','different-fixture-binding');
   });
   await dialog.waitFor({state:'detached',timeout:2000});
   assert.equal(await page.evaluate(()=>fixture.events.moreInfo.length),0);
  },page);
  await check(prefix+'/queued-summary-Escape-before-close-event', async()=>{
   await open(page,layout);
   const owner=page.locator('button-card[data-hi-name="Humidity"]');
   await owner.locator('#card').tap();
   const dialog=page.locator('dialog[data-hi-summary-dialog]');
   await dialog.waitFor();
   // Queue the click during the transient removal. Restore its source as soon as
   // native Escape clears the open attribute, before the queued close event.
   await owner.locator('template.hi-summary-template').evaluate(template=>{
    const dialog=document.querySelector('dialog[data-hi-summary-dialog]');
    const parent=template.parentNode;
    dialog.addEventListener('cancel',()=>{
     template.remove();
     dialog.querySelector('.hi-summary-history').click();
     const observer=new MutationObserver(()=>{
      observer.disconnect();
      parent.append(template);
      window.fixture.restoredBeforeClose=!dialog.open && dialog.isConnected;
     });
     observer.observe(dialog,{attributes:true,attributeFilter:['open']});
    },{once:true});
   });
   await page.keyboard.press('Escape');
   await dialog.waitFor({state:'detached'});
   assert.equal(await page.evaluate(()=>fixture.restoredBeforeClose),true);
   assert.equal(await page.evaluate(()=>fixture.events.moreInfo.length),0);
  },page);
  await check(prefix+'/summary-literal-reason',async()=>{
   await open(page,layout);
   const reason='Inspect <valve> & confirm';
   await page.evaluate(reason=>fixture.setState('sensor.air_control_reason','reported',{full_reason:reason}),reason);
   await page.locator('button-card[data-hi-name="Current Air Control"] #card').tap();
   const dialog=page.locator('dialog.hi-summary-details[open]');await dialog.waitFor();
   assert.equal((await dialog.innerText()).split(reason).length,2,'literal reason appears exactly once');
   assert.equal(await dialog.locator('valve').count(),0);
   await close(page);
  },page);
  for(const [title,key,embedded] of [
   ['Humidity','sensor.house_average_humidity',false],['AQ','sensor.air_control_house_iaq_average',true],
  ])await check(prefix+'/missing-native-destination/'+title,async()=>{
   await open(page,layout);
   const owner=page.locator('button-card[data-hi-name="'+title+'"]');
   await owner.locator('#card').tap();
   const dialog=page.locator('dialog.hi-summary-details[open]');
   if(embedded){
    await dialog.locator('.hi-summary-history').tap();
    await dialog.locator('[data-hours="168"]').tap();
    await dialog.locator('select').first().waitFor();
   }
   const selector=embedded?'[data-native]':'.hi-summary-history';
   const button=dialog.locator(selector);await button.scrollIntoViewIfNeeded();
   // Remove the target while this click is waiting for the original binding.
   await owner.locator('template.hi-summary-template').evaluate((template,{selector,key})=>{
    const d=document.querySelector('dialog.hi-summary-details'),control=d.querySelector(selector);
    const parent=template.parentNode;
    control.focus({preventScroll:true});
    const inspection=d.querySelector('select');
    window.fixture.nativeVisit={dialog:d,control,scroll:d.scrollTop,inspection,value:inspection?.value};
    template.remove();control.click();fixture.setState(key,null);parent.append(template);
   },{selector,key});
   await dialog.getByRole('status').filter({hasText:'This entity is no longer present in Home Assistant.'}).waitFor({timeout:2000});
   const stillOpen=await page.evaluate(()=>{
    const v=fixture.nativeVisit;
    return v.dialog.open && v.dialog.isConnected && document.activeElement===v.control &&
      v.dialog.scrollTop===v.scroll && (!v.inspection || (v.inspection.isConnected && v.inspection.value===v.value));
   });
   assert.equal(stillOpen,true,'same view, focus, scroll and inspection retained');
   if(embedded)assert.equal(await dialog.locator('[data-hours="168"]').getAttribute('aria-pressed'),'true');
   assert.equal(await page.evaluate(()=>fixture.events.moreInfo.length),0);
   // Restoring this exact entity, even with an unknown state, permits a retry.
   await page.evaluate(key=>fixture.setState(key,'unknown'),key);
   await button.tap();await page.locator('dialog[data-native-stub=true][open]').waitFor();
   assert.equal(await dialog.count(),0);
   assert.deepEqual(await page.evaluate(()=>fixture.events.moreInfo.map(item=>item.entityId)),[await page.evaluate(key=>fixture.mapping[key],key)]);
   assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
   await close(page);
  },page);
  await check(prefix+'/embedded-history-navigation',async()=>{await open(page,layout);await page.locator('button-card[data-hi-name="Condensation"] #card').tap();await page.getByRole('button',{name:'View history',exact:true}).tap();await page.locator('.hi-history').waitFor();assert.equal(await page.evaluate(()=>fixture.events.history.length),1);await page.locator('[data-hours="168"]').tap();assert.equal(await page.evaluate(()=>fixture.events.history.length),2);await page.locator('[data-back]').tap();await page.getByRole('button',{name:'View history',exact:true}).tap();await page.locator('[data-native]').tap();await page.locator('dialog[data-native-stub=true]').waitFor();await close(page);assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  await check(prefix+'/System-Manual-exact-spies-valid-invalid',async()=>{await open(page,layout);for(const name of ['System','Manual']){const card=page.locator(`button-card[data-hi-name="${name}"]`);await card.locator('#card').tap();}const calls=await page.evaluate(()=>fixture.events.services);assert.equal(calls.length,2);assert.ok(calls.every(c=>c.service==='toggle'));await page.evaluate(()=>{fixture.setState('input_boolean.air_control_enabled','unavailable');fixture.setState('input_boolean.air_control_manual_override','unknown');fixture.reset();});await page.locator('button-card[data-hi-name="System"]').getByText('UNAVAILABLE',{exact:true}).waitFor();await page.locator('button-card[data-hi-name="Manual"]').getByText('UNKNOWN',{exact:true}).waitFor();for(const name of ['System','Manual'])await page.locator(`button-card[data-hi-name="${name}"] #card`).tap();assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  await check(prefix+'/keyboard-rapid-reopen-Escape',async()=>{await open(page,layout);const b=page.locator('.hi-ui-revision');await b.focus();await page.keyboard.press('Enter');assert.equal(await page.locator('dialog[open]').count(),1);await page.keyboard.press('Escape');for(let i=0;i<3;i++){await b.tap();assert.equal(await page.locator('dialog[open]').count(),1);await close(page);}await b.focus();await page.keyboard.press('Space');assert.equal(await page.locator('dialog[open]').count(),1);await close(page);},page);
  await check(prefix+'/disconnect-reconnect-removal',async()=>{await open(page,layout);await page.locator('.hi-ui-revision').tap();await page.evaluate(()=>fixture.disconnect());assert.equal(await page.locator('dialog[open]').count(),0);assert.equal(await page.locator('.hi-ui-revision').getAttribute('data-status'),'unknown');await page.evaluate(()=>fixture.ready());assert.equal(await page.locator('.hi-ui-revision').getAttribute('data-status'),'unknown');await page.evaluate(()=>fixture.fresh());await page.locator('.hi-ui-revision[data-status="current"]').waitFor();await page.locator('.hi-ui-revision').tap();await page.evaluate(()=>fixture.remove());assert.equal(await page.locator('dialog[open]').count(),0);},page);
  await check(prefix+'/adaptive-parent-child-native-control',async()=>{await open(page,layout+'_adaptive');const adaptive=page.locator('hi-adaptive-output-card');await adaptive.locator('.header').tap();assert.equal(await adaptive.locator('.header').getAttribute('aria-expanded'),'true');await adaptive.locator('.footer').tap();assert.equal(await adaptive.locator('dialog[open]').count(),1);await adaptive.locator('fixture-entities').evaluate(el=>el.dataset.nodeCustody='original');await page.evaluate(()=>fixture.repaintOutputs());assert.equal(await adaptive.locator('fixture-entities').getAttribute('data-node-custody'),'original');await adaptive.locator('fixture-entities button').first().tap();assert.equal(await page.locator('dialog[data-native-stub=true][open]').count(),1);assert.equal(await adaptive.locator('dialog[open]').count(),0);await close(page);await adaptive.locator('.header').tap();assert.equal(await adaptive.locator('.header').getAttribute('aria-expanded'),'false');assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  await check(prefix+'/native-Outputs-single-action',async()=>{await open(page,layout);await page.locator('button-card[data-hi-name="Outputs"] #card').tap();await page.waitForTimeout(100);const calls=await page.evaluate(()=>fixture.events.services);assert.equal(calls.length,1);assert.equal(calls[0].domain,'switch');assert.equal(calls[0].service,'toggle');assert.equal(calls[0].data.entity_id,await page.evaluate(()=>fixture.mapping['input_boolean.air_control_output_expanded']));},page);
  await check(prefix+'/adaptive-backdrop-Escape-evidence-source',async()=>{await open(page,layout+'_adaptive');const a=page.locator('hi-adaptive-output-card');await a.locator('.header').tap();await a.locator('.reason').tap();await opened(page);assert.match(await a.locator('dialog').textContent(),/Inspect the intake/);const box=await a.locator('dialog').boundingBox();await page.touchscreen.tap(Math.max(1,box.x-5),box.y+box.height/2);assert.equal(await a.locator('dialog[open]').count(),0);await a.locator('.footer').tap();await opened(page);await page.keyboard.press('Escape');assert.equal(await a.locator('dialog[open]').count(),0);await a.locator('.reason').tap();await opened(page);await a.getByRole('button',{name:/Why Example output is shown/}).first().tap();await page.locator('dialog[data-native-stub=true]').waitFor();await close(page);await a.locator('.footer').tap();await opened(page);await a.getByRole('button',{name:'Open Example diagnostic details',exact:true}).tap();await page.locator('dialog[data-native-stub=true]').waitFor();assert.equal(await page.evaluate(()=>fixture.events.moreInfo.at(-1).entityId),'binary_sensor.fixture_source');await close(page);assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  await check(prefix+'/adaptive-child-idle-reset-reopen-stale',async()=>{await open(page,layout+'_adaptive');const a=page.locator('hi-adaptive-output-card');await a.locator('.header').tap();await a.locator('.footer').tap();await opened(page);await page.clock.fastForward(110000);await a.locator('dialog h3').first().tap();await page.clock.fastForward(110000);assert.equal(await a.locator('dialog[open]').count(),1);assert.equal(await a.locator('.header').getAttribute('aria-expanded'),'true');await page.evaluate(()=>fixture.publish());await page.clock.fastForward(10001);assert.equal(await a.locator('dialog[open]').count(),0);assert.equal(await a.locator('.header').getAttribute('aria-expanded'),'false');await a.locator('.header').tap();await a.locator('.footer').tap();await opened(page);await page.clock.fastForward(60000);await close(page);await a.locator('.footer').tap();await opened(page);await page.clock.fastForward(60001);assert.equal(await a.locator('dialog[open]').count(),1);await close(page);},page);
  await check(prefix+'/Stability-dialog-focus-and-scrolling', async () => {
   await page.request.post(origin+'/fixture-preference',{data:{reset:true}});
   await checkStabilityDialog(page,layout,open);
  },page);
  for(const failure of ['reject','timeout'])await check(prefix+'/Stability-preference-score-fallback-'+failure,async()=>{
   await page.request.post(origin+'/fixture-preference',{data:{reset:true}});
   const pending=[];
   const intercept=async route=>{
    if(route.request().postDataJSON().type!=='frontend/subscribe_user_data')return route.continue();
    if(failure==='reject')return route.fulfill({status:503,body:'Synthetic preference read failure'});
    pending.push(route);
   };
   await page.route('**/fixture-preference',intercept);
   try{
    await open(page,layout);await page.evaluate(()=>fixture.scoreCase('available'));
    const badge=page.locator('button-card[data-hi-name="Stability Score"]');
    const gauge=badge.locator('.hi-stability-gauge'),overlay=badge.locator('.hi-stability-presentation-overlay');
    const visibleScore=async()=>{
     assert.equal(await gauge.evaluate(el=>getComputedStyle(el).visibility),'visible');
     assert.equal(await overlay.evaluate(el=>getComputedStyle(el).display),'none');
     assert.match(await gauge.locator('.hi-stability-center').textContent(),/^\d+$/);
    };
    if(failure==='timeout'){
     await badge.locator('.hi-stability-display-label').filter({hasText:'Loading display preference'}).waitFor();
     await visibleScore();await page.clock.fastForward(12001);
    }
    await badge.locator('.hi-stability-display-label').filter({hasText:'Display preference unavailable'}).waitFor();
    await visibleScore();
    await badge.screenshot({path:path.join(output,`${engine}-${layout}-preference-${failure}-offline-fixture.png`)});
    await badge.locator('#card').tap();await opened(page);await close(page);
    await page.evaluate(()=>fixture.scoreCase('unavailable'));
    assert.equal(await gauge.locator('.hi-stability-center').textContent(),'—','backend unavailable remains authoritative');
    assert.equal(await gauge.evaluate(el=>getComputedStyle(el).visibility),'visible');
    assert.equal(await overlay.evaluate(el=>getComputedStyle(el).display),'none');
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
    assert.equal(await page.evaluate(()=>fixture.events.preferences.filter(x=>x.type==='frontend/set_user_data').length),0);
   }finally{
    await page.unroute('**/fixture-preference',intercept);
    // Navigation or teardown may have already cancelled a held request.
    for(const route of pending)await route.abort().catch(()=>{});
   }
  },page);
  if(engine==='chromium'){
   await check(prefix+'/Stability-preference-hold-refresh-unavailable',async()=>{
    await page.request.post(origin+'/fixture-preference',{data:{reset:true}});await open(page,layout);
    await page.evaluate(()=>fixture.scoreCase('available'));
    const badge=page.locator('button-card[data-hi-name="Stability Score"]');
    await page.waitForFunction(()=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')==='enabled');
    await badge.locator('#card').tap();await opened(page);await close(page);
    await page.evaluate(()=>fixture.reset());
    await touchGesture(page,badge.locator('#card'),'hold');
    await badge.locator('.hi-stability-presentation-center').filter({hasText:'Disabled'}).waitFor();
    assert.equal(await page.locator('dialog[open]').count(),0,'hold release must not open details');
    assert.equal(await page.evaluate(()=>fixture.events.preferences.filter(x=>x.type==='frontend/set_user_data').length),1);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
    const before=await page.evaluate(()=>JSON.stringify(fixture.hass.states[fixture.mapping['sensor.hi_diagnostics']].attributes.stability_score));
    await badge.locator('#card').tap();await opened(page);assert.match(await page.locator('dialog').textContent(),/Displayed score/);await close(page);
    assert.equal(await page.evaluate(()=>JSON.stringify(fixture.hass.states[fixture.mapping['sensor.hi_diagnostics']].attributes.stability_score)),before);
    await page.evaluate(()=>fixture.scoreCase('updated'));assert.equal(await badge.getAttribute('data-hi-stability-presentation'),'disabled');
    await page.reload();await page.waitForSelector('html[data-ready=true]');
    await badge.locator('.hi-stability-presentation-center').filter({hasText:'Disabled'}).waitFor();
    await page.evaluate(()=>fixture.scoreCase('unavailable'));
    assert.equal(await badge.getAttribute('data-hi-stability-presentation'),'disabled');
    await badge.screenshot({path:path.join(output,engine+'-'+layout+'-disabled-offline-fixture.png')});
    await touchGesture(page,badge.locator('#card'),'hold');
    await page.waitForFunction(()=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')==='enabled');
    assert.equal(await badge.locator('.hi-stability-gauge .hi-stability-center').textContent(),'—');
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
    await page.evaluate(()=>fixture.scoreCase('available'));
    await badge.screenshot({path:path.join(output,engine+'-'+layout+'-enabled-offline-fixture.png')});
   },page);
   await check(prefix+'/Stability-preference-failure-scroll-reduced-motion',async()=>{
    await page.request.post(origin+'/fixture-preference',{data:{reset:true}});await open(page,layout);
    const badge=page.locator('button-card[data-hi-name="Stability Score"]');
    await page.waitForFunction(()=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')==='enabled');
    await page.evaluate(()=>{fixture.scoreCase('available');fixture.preferenceFailure('write');fixture.reset();});
    await touchGesture(page,badge.locator('#card'),'hold');await badge.locator('.hi-stability-display-label').filter({hasText:'Save unconfirmed'}).waitFor();
    assert.equal(await badge.getAttribute('data-hi-stability-presentation'),'enabled');
    await page.evaluate(()=>{fixture.preferenceFailure('');fixture.reset();});
    await touchGesture(page,badge.locator('#card'),'drag');assert.equal(await page.locator('dialog[open]').count(),0);
    assert.equal(await page.evaluate(()=>fixture.events.preferences.filter(x=>x.type==='frontend/set_user_data').length),0);
    await page.emulateMedia({reducedMotion:'reduce'});await touchGesture(page,badge.locator('#card'),'hold');
    await badge.locator('.hi-stability-presentation-center').filter({hasText:'Disabled'}).waitFor();
    for(const selector of ['.hi-stability-presentation-overlay','.hi-stability-disabled-leds'])assert.equal(await badge.locator(selector).evaluate(el=>getComputedStyle(el).animationName),'none');
    await badge.locator('#card').focus();await page.keyboard.press('Enter');await opened(page);await close(page);
    await badge.locator('#card').focus();await page.keyboard.press('Space');await opened(page);await close(page);
    for(const mode of ['enabled','disabled']){
     await badge.locator('#card').focus();await page.keyboard.down('Space');await page.waitForTimeout(800);await page.keyboard.up('Space');
     await page.waitForFunction(expected=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')===expected,mode);
     assert.equal(await page.locator('dialog[open]').count(),0,'held Space release must not open details');
    }
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
    await page.emulateMedia({reducedMotion:'no-preference'});
    await page.request.post(origin+'/fixture-preference',{data:{reset:true}});
   },page);
  }
  if(engine==='webkit')await check(prefix+'/Stability-preference-keyboard-refresh-unavailable',async()=>{
   await page.request.post(origin+'/fixture-preference',{data:{reset:true}});await open(page,layout);
   const badge=page.locator('button-card[data-hi-name="Stability Score"]');
   await page.evaluate(()=>fixture.scoreCase('available'));
   await page.waitForFunction(()=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')==='enabled');
   await badge.locator('#card').focus();await page.keyboard.down('Space');await page.waitForTimeout(800);await page.keyboard.up('Space');
   await badge.locator('.hi-stability-presentation-center').filter({hasText:'Disabled'}).waitFor();
   assert.equal(await page.locator('dialog[open]').count(),0);
   await page.reload();await page.waitForSelector('html[data-ready=true]');
   await badge.locator('.hi-stability-presentation-center').filter({hasText:'Disabled'}).waitFor();
   await page.evaluate(()=>fixture.scoreCase('unavailable'));
   await badge.locator('#card').tap();await opened(page);await close(page);
   await badge.locator('#card').focus();await page.keyboard.down('Space');await page.waitForTimeout(800);await page.keyboard.up('Space');
   await page.waitForFunction(()=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')==='enabled');
   assert.equal(await badge.locator('.hi-stability-gauge .hi-stability-center').textContent(),'—');
   assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
   await page.request.post(origin+'/fixture-preference',{data:{reset:true}});
  },page);
  if(engine==='chromium'){
   await check(prefix+'/holds-native-actions-without-release-toggle',async()=>{await open(page,layout);for(const name of ['System','Manual','7 Day Drift']){await touchGesture(page,page.locator(`button-card[data-hi-name="${name}"] #card`),'hold');await page.locator('dialog[data-native-stub=true]').waitFor();await close(page);}assert.equal(await page.evaluate(()=>fixture.events.services.length),0);assert.equal(await page.evaluate(()=>fixture.events.moreInfo.length),3);},page);
   await check(prefix+'/badge-and-chip-scroll-cancels-tap',async()=>{await open(page,layout);for(const name of ['Humidity','Current Air Control','Ready','AQ']){await touchGesture(page,page.locator(`button-card[data-hi-name="${name}"] #card`),'drag');assert.equal(await page.locator('dialog[open]').count(),0,name);}assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  }
  if(engine==='chromium')for(const gesture of ['hold','drag','cancel','multi'])await check(prefix+'/native-touch-'+gesture,async()=>{await open(page,layout);await touchGesture(page,page.locator('.hi-ui-revision'),gesture);if(gesture==='hold')assert.ok(await page.locator('dialog[open]').count()<=1);else assert.equal(await page.locator('dialog[open]').count(),0);assert.equal(await page.evaluate(()=>fixture.events.actions.length),0);assert.equal(await page.evaluate(()=>fixture.events.services.length),0);await close(page);},page);
  else results.push({label:prefix+'/hold-drag-multitouch',status:'not-run',reason:'Playwright WebKit exposes trusted tap but no public arbitrary-touch-sequence API; no synthetic dispatch substituted.'});
  await check(prefix+'/duplicate-card-independent-touch-owners',async()=>{await open(page,layout);await page.evaluate(()=>fixture.duplicate());const buttons=page.locator('.hi-ui-revision');assert.equal(await buttons.count(),2);await buttons.nth(0).tap();await opened(page);await close(page);await buttons.nth(1).tap();await opened(page);assert.equal(await page.locator('dialog[open]').count(),1);await page.evaluate(()=>fixture.remove());await page.locator('dialog[open]').waitFor({state:'hidden'});assert.equal(await page.evaluate(()=>fixture.events.services.length),0);},page);
  await check(prefix+'/idle-touch-reset-passive-no-reset',async()=>{await open(page,layout);await page.locator('.hi-ui-revision').tap();await page.clock.fastForward(110000);await page.locator('dialog[open] h2').tap();await page.clock.fastForward(110000);assert.equal(await page.locator('dialog[open]').count(),1);await page.evaluate(()=>fixture.publish());await page.clock.fastForward(10001);assert.equal(await page.locator('dialog[open]').count(),0);},page);
  if(engine==='chromium'&&process.env.VISUAL_REVIEW==='1')await check(prefix+'/Stability-responsive-visual-review',async()=>{
   const measurements=[];
   for(const viewportWidth of [320,390,430,820,1024]){
    await page.setViewportSize({width:viewportWidth,height:1024});
    await page.request.post(origin+'/fixture-preference',{data:{reset:true}});await open(page,layout);
    const badge=page.locator('button-card[data-hi-name="Stability Score"]');
    await page.waitForFunction(()=>fixture.all.find(e=>e.dataset.hiName==='Stability Score')?.getAttribute('data-hi-stability-presentation')==='enabled');
    const controls=await badge.locator('button,input,select,ha-icon').count();
    for(const state of ['collecting','available','partial','unavailable','recent_poor','recent_expired']){
     await page.evaluate(name=>fixture.scoreCase(name),state);await badge.scrollIntoViewIfNeeded();
     await badge.screenshot({path:path.join(output,`${layout}-${state}-${viewportWidth}-offline-fixture.png`)});
     if(state.startsWith('recent_')){
      const gauge=badge.locator('.hi-stability-gauge');
      assert.equal(await gauge.evaluate(el=>getComputedStyle(el).getPropertyValue('--hi-stability-color').trim()),'#ef4444');
      assert.equal(await gauge.evaluate(el=>getComputedStyle(el).getPropertyValue('--hi-stability-led-sweep').trim()),state==='recent_poor'?'11deg':'0deg');
      await badge.locator('#card').tap();await opened(page);
      const detail=page.locator('dialog[open]');
      assert.match(await detail.textContent(),/Recent score movement/);
      assert.match(await detail.textContent(),state==='recent_poor'?/rose 3 points overall.*fell 2 points on the last update/:/starting point moved forward.*was unchanged overall/);
      assert.equal(await detail.evaluate(el=>el.scrollWidth>el.clientWidth),false);
      await detail.screenshot({path:path.join(output,`${layout}-${state}-details-${viewportWidth}-offline-fixture.png`)});
      await detail.locator('.hi-stability-help summary').click();
      await detail.getByRole('heading',{name:'Recent score movement',exact:true}).scrollIntoViewIfNeeded();
      await detail.screenshot({path:path.join(output,`${layout}-${state}-movement-${viewportWidth}-offline-fixture.png`)});
      await close(page);
     }
    }
    await page.evaluate(()=>fixture.scoreCase('available'));await touchGesture(page,badge.locator('#card'),'hold');
    await badge.locator('.hi-stability-presentation-center').filter({hasText:'Disabled'}).waitFor();
    assert.equal(await badge.locator('button,input,select,ha-icon').count(),controls,'no extra control or icon');
    await badge.screenshot({path:path.join(output,`${layout}-disabled-${viewportWidth}-offline-fixture.png`)});
    const gauge=await badge.locator('.hi-stability-presentation-overlay').evaluate(el=>({width:el.getBoundingClientRect().width,height:el.getBoundingClientRect().height,overflow:el.scrollWidth>el.clientWidth,background:getComputedStyle(el).backgroundImage,animation:getComputedStyle(el).animationName}));
    assert.equal(gauge.width,82);assert.equal(gauge.height,82);assert.equal(gauge.overflow,false);
    await badge.locator('#card').tap();await opened(page);
    const history=page.locator('dialog[open] .hi-stability-history');await history.locator('summary').tap();
    await history.scrollIntoViewIfNeeded();
    const dialog=page.locator('dialog[open]');
    const detail=await dialog.evaluate(el=>({width:el.getBoundingClientRect().width,overflow:el.scrollWidth>el.clientWidth,historyOpen:el.querySelector('.hi-stability-history').open,closeWidth:el.querySelector('.hi-stability-close').getBoundingClientRect().width}));
    assert.equal(detail.overflow,false);assert.equal(detail.historyOpen,true);assert.equal(detail.closeWidth,44);
    await dialog.screenshot({path:path.join(output,`${layout}-history-while-disabled-${viewportWidth}-offline-fixture.png`)});
    await page.keyboard.press('Escape');assert.equal(await page.locator('dialog[open]').count(),0);
    assert.equal(await page.evaluate(()=>fixture.events.services.length),0);
    measurements.push({layout,viewportWidth,gauge,detail});
   }
   fs.writeFileSync(path.join(output,`${layout}-visual-measurements.json`),JSON.stringify({provenance:'Synthetic backend replay in production-generated layout; no live Home Assistant',measurements},null,2));
  },page);
  await context.close();
 }
 await browser.close();browser=null;
}
}finally{await browser?.close();await new Promise(r=>server.close(r));const fixtureConfig=fs.readFileSync(files['/config.json']);fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({buttonCard:{version:'7.0.1',sha256:expected},fixture:{sha256:crypto.createHash('sha256').update(fixtureConfig).digest('hex'),source_sha256:JSON.parse(fixtureConfig).source_sha256,update_provenance:JSON.parse(fixtureConfig).update_provenance},environments,limitations:['Native HA stack/mod-card/entities substitutes, not HA frontend','No physical iOS/Android or household integration','Synthetic HACS registry/provider states; no installed HACS or live release-channel verification','WebKit arbitrary-touch-sequence limitation explicitly recorded'],results},null,2));}
const failures=results.filter(r=>r.status==='fail');console.log(`${results.length} cases; ${failures.length} failed`);if(failures.length)process.exitCode=1;
