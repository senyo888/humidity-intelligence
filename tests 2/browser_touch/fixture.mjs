window.customCards=[];window.litHtmlVersions=[];
// Match HA's shadow-host layout contract; document CSS cannot cross a card's
// shadow root. An inline substitute lets fixed baseline rows expand the mobile
// layout viewport and invalidates trusted touch coordinates at narrow widths.
customElements.define('ha-card',class extends HTMLElement{
 constructor(){super();this.attachShadow({mode:'open'}).innerHTML='<style>:host{display:block;box-sizing:border-box;position:relative}</style><slot></slot>';}
});
customElements.define('ha-icon',class extends HTMLElement{set icon(v){this.setAttribute('icon',v);this.textContent='◇';}});
let hass,freshSequence=0;const all=[];const events={services:[],history:[],preferences:[],moreInfo:[],touch:[],actions:[],errors:[]};
window.addEventListener('error',e=>events.errors.push(e.message));
window.addEventListener('unhandledrejection',e=>events.errors.push(String(e.reason)));
for(const type of ['touchstart','touchend','touchcancel','click'])window.addEventListener(type,e=>events.touch.push({type,trusted:e.isTrusted,touches:e.touches?.length||0}),true);
class Container extends HTMLElement {
 setConfig(config){this.config=config;const root=this.attachShadow({mode:'open'});const style=document.createElement('style');
 style.textContent=':host{display:block;min-width:0}:host([hidden]){display:none}#children{display:flex;flex-direction:column;gap:8px;min-width:0}#children>*{min-width:0}';root.append(style);
 const shell=document.createElement('ha-card'),children=document.createElement('div');children.id='children';shell.append(children);root.append(shell);
 if(config.type==='horizontal-stack'){children.style.flexDirection='row';}
 if(config.type==='grid'){children.style.display='grid';children.style.gridTemplateColumns=`repeat(${config.columns||3},minmax(0,1fr))`;}
 if(config.card_mod?.style){const mod=document.createElement('style');mod.textContent=config.card_mod.style;root.append(mod);}
 for(const child of config.cards||[config.card].filter(Boolean)){const el=create(child);if(config.type==='horizontal-stack')el.style.flex='1 1 0';children.append(el);}
 }
 set hass(value){this._hass=value;if(this.config.type==='conditional')this.hidden=!(this.config.conditions||[]).every(c=>c.state===undefined||value.states[c.entity]?.state===c.state);}
}
customElements.define('fixture-container',Container);
class Entities extends HTMLElement {
 setConfig(config){this.config=config;const root=this.attachShadow({mode:'open'});root.innerHTML='<style>:host{display:block}button{display:block;min-height:44px;background:#18253a;color:white;border:1px solid #475569;width:100%;text-align:left;padding:8px}</style>';
 for(const row of config.entities||[]){const id=typeof row==='string'?row:row.entity;if(!id)continue;const b=document.createElement('button');b.textContent=row.name||id;b.onclick=()=>this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:id},bubbles:true,composed:true}));root.append(b);}}
 set hass(value){this._hass=value;}
}
customElements.define('fixture-entities',Entities);
function create(config){let el;if(config.type==='custom:button-card'){el=document.createElement('button-card');el.dataset.hiName=config.custom_fields?.gauge?'Stability Score':config.name||'UI revision';}
 else if(config.type==='custom:hi-adaptive-output-card'){el=document.createElement('hi-adaptive-output-card');el.dataset.hiName='Adaptive Outputs';}
 else if(config.type==='entities')el=document.createElement('fixture-entities');
 else if(['custom:mod-card','vertical-stack','horizontal-stack','grid','conditional'].includes(config.type))el=document.createElement('fixture-container');
 else throw Error('Unsupported full-layout card '+config.type);
 el.setConfig(config);all.push(el);if(hass)el.hass=hass;return el;}
// HA normally consumes hass-action. This explicit native-shell substitute routes
// only the configured actions used here; it never calls a network or HA service.
window.addEventListener('hass-action',event=>{
 const {config,action}=event.detail;const choice=config[action+'_action']||{};
 events.actions.push({action,entity:config.entity,kind:choice.action});
 if(choice.action==='fire-dom-event')event.target.dispatchEvent(new CustomEvent('ll-custom',{detail:choice,bubbles:true,composed:true}));
 else if(choice.action==='more-info')event.target.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:choice.entity||config.entity},bubbles:true,composed:true}));
 else if(choice.action==='toggle')hass.callService('homeassistant','toggle',{entity_id:config.entity});
 else if(choice.action==='call-service'||choice.action==='perform-action'){const [domain,service]=(choice.service||choice.perform_action).split('.');hass.callService(domain,service,choice.service_data||choice.data||{});}
 else if(choice.action&&choice.action!=='none')throw Error('Unsupported HA-shell action '+choice.action);
});
window.loadCardHelpers=async()=>({createCardElement:create});
await import('/button-card.js');await import('/adaptive.js');
const input=await (await fetch('/config.json')).json();const connection=new EventTarget();connection.connected=true;
// Loopback-only fixture server stands in for HA's authenticated persistent store.
// Production cards still call the real frontend user-data message contracts.
const preferenceSubscribers=new Set();let preferenceFailure='';
async function preferenceRequest(request){
 events.preferences.push(request);
 if(preferenceFailure==='read'&&request.type!=='frontend/set_user_data')throw Error('Synthetic preference read failure');
 if(preferenceFailure==='write'&&request.type==='frontend/set_user_data')throw Error('Synthetic preference save failure');
 const response=await fetch('/fixture-preference',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
 if(!response.ok)throw Error('Fixture preference request failed');const result=await response.json();
 if(request.type==='frontend/set_user_data')for(const sub of preferenceSubscribers)if(sub.key===request.key)sub.callback({value:request.value});
 return result;
}
connection.subscribeMessage=async(callback,request)=>{
 if(request.type!=='frontend/subscribe_user_data')throw Error('Unexpected fixture subscription');
 const result=await preferenceRequest(request);const sub={key:request.key,callback};preferenceSubscribers.add(sub);callback(result);
 return ()=>preferenceSubscribers.delete(sub);
};
const states={};for(const id of Object.values(input.mapping)){if(id)states[id]={entity_id:id,state:id.startsWith('sensor.')?'46':'off',attributes:{friendly_name:'Example reading'},last_changed:new Date().toISOString(),last_updated:new Date(Date.now()+(++freshSequence)).toISOString()};}
function seed(key,state,attributes={}){const id=input.mapping[key]||key;states[id]={entity_id:id,state,attributes:{friendly_name:'Example '+key.split('.')[1],...attributes},last_changed:new Date().toISOString(),last_updated:new Date(Date.now()+(++freshSequence)).toISOString()};}
for(const key of ['input_boolean.air_control_enabled'])seed(key,'on');
seed('sensor.air_control_mode','normal',{display:'Normal'});seed('sensor.air_control_reason','Normal environmental control',{full_reason:'Synthetic normal control; no household connection.'});
seed('sensor.house_humidity_state','in_target');seed('sensor.house_humidity_target_low','40');seed('sensor.house_humidity_target_high','60');seed('sensor.house_humidity_target_season','summer');
for(const risk of ['condensation','mould']){seed('sensor.worst_room_'+risk,'Example room',{risk:'low'});seed('sensor.worst_room_'+risk+'_risk','low');}
seed('sensor.house_humidity_drift_7d','0.4',{available_samples:432,required_samples:303});
const diag=input.mapping['sensor.hi_diagnostics'];seed('sensor.hi_diagnostics','ok',{ui_revision:input.metadata,diagnostics_summary:{stability_score:{availability:'collecting',window:{valid_samples:12},message:'Synthetic baseline collection'}}});
const payload={schema_version:2,synthetic:false,summary:'Synthetic monitoring only',attention_label:'Attention required',counts:{configured:1,affected:1},coverage:{label:'Monitoring 1/1 mapped',detail:'Synthetic fixture'},chips:[{kind:'fleet',label:'1/1 on',icon:'devices'}],attention:[{label:'Example output',title:'Filter condition',action:'Follow the device instructions. Your guidance: Inspect the intake.',evidence:'Synthetic diagnostic active',source:'binary_sensor.fixture_source',tone:'warning'}],records:[{entity_id:'fan.fixture_output',label:'Example output',roles:['ventilation_zone_1'],operation:{label:'On'},context:'Synthetic observed state',device_icon:'fan'}],discovery:{summary:'Sources',detail:'Synthetic source details',sources:[{source:'binary_sensor.fixture_source',label:'Example diagnostic',title:'Filter notice',tone:'warning',state:'on',association_label:'Configured meaning',reason:'Confirmed custom meaning',scope_label:'Example output',associations:[{label:'Example output',title:'Filter notice',scope_label:'Example output',meaning_label:'Custom meaning: Intake check · Classification: Filter replacement',rule_summary:'Binary state interpretation',rule_lines:['Attention when: on','Clear when: off'],reason:'Configured guidance: Inspect the intake.'}]}],gaps:[],notices:[]},compact:{schema_version:1,title:'1 condition · 1 output affected',tone:'warning',condition_count:1,affected_output_count:1,shown_condition_count:1,remaining_condition_count:0,remainder_label:'',monitoring_lines:['1/1 output mapped'],context_lines:[]}};
states['sensor.fixture_output_status']={entity_id:'sensor.fixture_output_status',state:'ready',attributes:{payload}};
hass={connection,connected:true,states,config:{unit_system:{temperature:'°C'}},themes:{darkMode:true,themes:{}},locale:{language:'en',number_format:'language'},language:'en',localize:key=>key,user:{id:'synthetic-fixture-user',name:'Synthetic fixture'},formatEntityState:e=>e.state,formatEntityAttributeValue:()=>'',
 callService:async(domain,service,data)=>{
  events.services.push({domain,service,data});
  if(domain==='humidity_intelligence' && service==='set_airing_advice_paused'){
   const feed=hass.states[data.entity_id];
   if(!feed || feed.attributes.entry!==data.binding || fixture.denyPause) throw Error('Pause unavailable');
   fixture.setState(data.entity_id,feed.state,{...feed.attributes,airing_advice_paused:data.paused});
  }
  if(service==='toggle'&&hass.states[data.entity_id]){const id=data.entity_id;hass={...hass,states:{...hass.states,[id]:{...hass.states[id],state:hass.states[id].state==='on'?'off':'on'}}};publish();}
 },
 callWS:async request=>{if(['frontend/get_user_data','frontend/set_user_data'].includes(request.type))return preferenceRequest(request);events.history.push(request);if(request.type!=='history/history_during_period')throw Error('Unexpected fixture WS request');return Object.fromEntries(request.entity_ids.map(id=>[id,[{entity_id:id,state:states[id]?.state||'unknown',attributes:{},last_changed:new Date(Date.now()-3600000).toISOString(),last_updated:new Date(Date.now()-3600000).toISOString()}]]));}};
function publish(fresh=true){if(fresh)hass={...hass,connected:connection.connected,states:{...hass.states,[diag]:{...structuredClone(hass.states[diag]),last_updated:new Date(Date.now()+(++freshSequence)).toISOString()}}};for(const el of all)el.hass=hass;}
window.addEventListener('hass-more-info',event=>{events.moreInfo.push(event.detail);const d=document.createElement('dialog');d.dataset.nativeStub='true';d.innerHTML='<p>Native HA more-info stub</p><button>Close</button>';d.querySelector('button').onclick=()=>{d.close();d.remove();};document.body.append(d);d.showModal();});
const layout=new URLSearchParams(location.search).get('layout')||'v2_mobile';document.querySelector('#fixture').append(create(input.layouts[layout]));publish();
window.fixture={events,layout,publish,all,mapping:input.mapping,entry:input.metadata.entry,
 updateCase(name){const test=structuredClone(input.update_cases[name]);const old=hass.states[diag];const next={...hass.states};for(const id of Object.keys(next))if(id.startsWith('update.fixture_hi'))delete next[id];if(test.provider)next[test.provider.entity_id]=test.provider;next[diag]={...old,attributes:{...old.attributes,update_observation:test.observation}};hass={...hass,states:next};publish();},
 providerChange(change){const id=hass.states[diag].attributes.update_observation.entity_id;const old=hass.states[id];hass={...hass,states:{...hass.states,[id]:{...old,...change,attributes:{...old.attributes,...change.attributes}}}};publish();},
 renameUpdateSource(){const old=hass.states[diag],observation={...old.attributes.update_observation,entity_id:'update.fixture_hi_replaced'},next={...hass.states};next[observation.entity_id]={...next[old.attributes.update_observation.entity_id],entity_id:observation.entity_id};delete next[old.attributes.update_observation.entity_id];next[diag]={...old,attributes:{...old.attributes,update_observation:observation}};hass={...hass,states:next};publish();},
 uiCase(kind){const old=hass.states[diag],metadata=structuredClone(input.metadata);if(!['current','update','different','unknown'].includes(kind))throw Error('Unknown synthetic UI case');if(kind==='unknown')metadata.schema=2;else if(kind!=='current')for(const target of Object.values(metadata.layouts)){if(kind==='update')target.supersedes.push(target.revision);target.revision++;}hass={...hass,states:{...hass.states,[diag]:{...old,attributes:{...old.attributes,ui_revision:metadata}}}};publish();},
 uiUpdate(){this.uiCase('update');},
 preferenceFailure(kind){preferenceFailure=kind;},
 scoreCase(name){this.score(structuredClone(input.stability_cases[name]));},
 preferenceSubscribers:()=>preferenceSubscribers.size,
 score(value){const old=hass.states[diag];hass={...hass,states:{...hass.states,[diag]:{...old,attributes:{...old.attributes,stability_score:value}}}};publish();},
 setState(key,state,attributes){
  const id=input.mapping[key]||key,next={...hass.states};
  if(state===null)delete next[id];
  else next[id]={...next[id],entity_id:id,state,attributes:attributes??next[id]?.attributes??{},
    last_updated:new Date(Date.now()+(++freshSequence)).toISOString()};
  hass={...hass,states:next};publish();
 },
 disconnect(){connection.connected=false;connection.dispatchEvent(new Event('disconnected'));publish(false);},
 ready(){connection.connected=true;connection.dispatchEvent(new Event('ready'));publish(false);},
 fresh(){publish();},remove(){document.querySelector('#fixture').replaceChildren();},
 duplicate(name=layout){document.querySelector('#fixture').append(create(input.layouts[name]));publish();},
 repaintOutputs(){const id='sensor.fixture_output_status';const old=hass.states[id];hass={...hass,states:{...hass.states,[id]:{...old,attributes:{payload:{...old.attributes.payload,summary:old.attributes.payload.summary+'.'}}}}};publish();},
 reset(){for(const key of Object.keys(events))events[key].length=0;},get hass(){return hass;}};
document.documentElement.dataset.ready='true';
