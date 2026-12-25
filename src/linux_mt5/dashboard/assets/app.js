'use strict';
// V39 presentation only. All dynamic service fields are inserted as text.
const $=id=>document.getElementById(id);
function el(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;}
const show=v=>v===null||v===undefined?'Unknown':v===true?'Yes':v===false?'No':String(v);
const money=(v,c)=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+(c?' '+c:''):'Unknown';
let token=location.hash.slice(1);
try{
 if(token)sessionStorage.setItem('mt5-preview-token',token);
 else token=sessionStorage.getItem('mt5-preview-token')||'';
}catch(e){/* A fragment can still authenticate when browser storage is disabled. */}
if(location.hash)history.replaceState(null,'',location.pathname);
let currentProfile='yellow',currentPage='Overview',currentSub='',statusData=null,catalogueData=null,riskData=null;
const phases={yellow:1,blue:1}; // View selection only; not active server phase.
function profileLabel(){return 'profile '+(currentProfile==='yellow'?'Yellow':'Blue');}
function updateView(){
 document.body.classList.toggle('profile-blue',currentProfile==='blue');
 document.body.classList.toggle('phase-two',phases[currentProfile]===2);document.body.classList.toggle('phase-three',phases[currentProfile]===3);
 document.querySelectorAll('[data-profile]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.profile===currentProfile)));
 document.querySelectorAll('[data-phase]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.phase)===phases[currentProfile])));
 $('view-label').textContent=profileLabel()+' · Phase 0'+phases[currentProfile];
}
document.querySelectorAll('[data-profile]').forEach(b=>b.addEventListener('click',()=>{currentProfile=b.dataset.profile;updateView();}));
document.querySelectorAll('[data-phase]').forEach(b=>b.addEventListener('click',()=>{phases[currentProfile]=Number(b.dataset.phase);updateView();}));

function details(role,data){
 const container=$(`${role}-runtime`);
 // Preserve native expand state and height while snapshots refresh.
 let panel=container.querySelector('details');
 if(!panel){panel=el('details',undefined,'host-panel standard-resize');panel.open=true;panel.append(el('summary','Host runtime · '+role.toUpperCase()),el('div'));container.append(panel);}
 const body=panel.lastElementChild;
 if(!data){body.replaceChildren(el('p','Host snapshot unavailable','page-note'));return;}
 const a=data.account||{}, terminal=data.terminal||{};
 const verified=a.verified===true&&a.stale===false;
 const summary=panel.firstElementChild;
 summary.textContent='Host runtime · '+role.toUpperCase()+' · '+(verified?'Verified':'Unverified');
 const balance=el('div',money(a.balance,a.currency),'balance');
 const dl=el('dl');
 for(const [k,v] of [['Equity',money(a.equity,a.currency)],['Connected',show(a.connected)],['Snapshot',verified?'Verified':a.stale?'Stale or unavailable':'Unverified'],['Dry run',show(a.dry_run)],['Terminal',show(terminal.state)],['Ownership',show(terminal.ownership_verified)],['Observer',show(data.observer?.state)],['Watchdog',show(data.watchdog?.state)]])dl.append(el('dt',k),el('dd',v));
 body.replaceChildren(el('small','Global installed binding · not a profile allocation'),balance,dl);
}
function row(k,v){const r=el('div',undefined,'page-row');r.append(el('span',k,'muted'),el('b',show(v)));return r;}
function card(title,items){const c=el('section',undefined,'page-card');c.append(el('h3',title),...items);return c;}
function note(s){return el('p',s,'page-note');}
function table(section,keys){
 if(!section?.available)return note('Unavailable or permission required. Use the existing authorized account helper; permissions have not changed.');
 if(!section.items?.length)return note('No records.');
 const wrap=el('div',undefined,'catalogue-table'),t=el('table'),head=el('thead'),hr=el('tr');
 for(const [label] of keys)hr.append(el('th',label));
 head.append(hr);t.append(head);
 const body=el('tbody');
 for(const item of section.items){const tr=el('tr');for(const [,key] of keys)tr.append(el('td',show(item[key])));body.append(tr);}
 t.append(body);wrap.append(t);return wrap;
}
const groups={Accounts:['Account Catalogue','Positions & Orders'],Strategies:['Strategy Catalogue','Models','Risk Manager'],History:['History','Reports']};
function renderPage(){
 if(currentPage==='Overview')return;
 const target=$('tab-content'),c=catalogueData,s=statusData;
 let results=[];
 switch(currentSub||currentPage){
 case 'Account Catalogue':
  const controls=el('div',undefined,'subtabs');for(const title of ['Add Account','Create Account','Edit Account','Remove Account']){const b=el('button',title,'secondary');b.disabled=true;controls.append(b);}
  results=[controls,note('Independent account display. Existing host binding is not a profile assignment. Account changes are not enabled in this delivery.'),table(c?.accounts,[['ID','number'],['Name','Name'],['Type','Type'],['Currency','currency'],['Verified','verified']])];break;
 case 'Strategy Catalogue':results=[table(c?.strategies,[['Strategy','name'],['Capability','capability'],['Symbol','symbol'],['Timeframe','timeframe']])];break;
 case 'Models':results=[table(c?.models,[['ID','id'],['Name','name'],['Type','type'],['Strategy','strategy'],['Symbol','symbol'],['State','state']])];break;
 case 'Positions & Orders':results=[note('Account-scoped positions and orders require the later account/slot integration. No exposure query is issued by this view.')];break;
 case 'Risk Manager':results=[card('Configured host policy',[row('Risk percent',riskData?.risk_percent),row('Evaluation performed',riskData?.evaluation_performed),row('Order submission','Unavailable')]),note(riskData?'Configuration only; not an entry permission.':'Load configured risk policy using Refresh.')];break;
 case 'History':case 'Reports':results=[note('Authenticated profile/phase history and reports are not connected. No records are invented.')];break;
 case 'Time Manager':results=[card('Clock evidence',[row('Clock health',s?.clock?.clock_health),row('Blocking reason',s?.clock?.blocking_reason||s?.clock?.error)]),note('Independent clock evidence is required; no inferred clock or history validation.')];break;
 case 'Performance':results=[card('Dashboard HTTP',[row('Last refresh', $('latency').textContent),row('CPU','Not connected'),row('RAM','Not connected')]),note('HTTP round-trip is not broker execution latency.')];break;
 case 'Services':results=[...['personal','prop'].map(r=>card(r.toUpperCase(),['terminal','observer','watchdog'].map(k=>row(k,s?.roles?.[r]?.[k]?.state))))];break;
 case 'General Settings':results=[card('Dashboard',[row('Access','Loopback / SSH tunnel'),row('Profile scope','Local view'),row('Configuration','Read-only'),row('Order submission','Unavailable')])];break;
 default:results=[note('Not connected.')];
 }
 target.replaceChildren(...results);
}
function settings(open){$('settings-menu').hidden=!open;$('settings-toggle').setAttribute('aria-expanded',String(open));$('settings-toggle').querySelector('.menu-arrow').textContent=open?'▾':'▸';}
function navigate(page){
 currentPage=page;currentSub=groups[page]?.[0]||'';
 const overview=page==='Overview';
 $('overview').hidden=!overview;document.querySelector('.mode-heading').hidden=!overview;$('scope').hidden=!overview;$('tab-placeholder').hidden=overview;
 document.querySelectorAll('[data-tab]').forEach(b=>{if(b.dataset.tab===page)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
 settings(['Time Manager','Performance','Services','General Settings'].includes(page));
 $('tab-title').textContent=page==='History'?'History & Reports':page;
 $('catalogue-refresh').hidden=!['Accounts','Strategies'].includes(page);
 $('subtabs').replaceChildren();
 for(const key of groups[page]||[]){
  const b=el('button',key,'secondary');b.setAttribute('aria-pressed',String(key===currentSub));
  b.addEventListener('click',()=>{currentSub=key;$('subtabs').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));renderPage();if(key==='Risk Manager')loadRisk();});$('subtabs').append(b);
 }
 renderPage();
}
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>navigate(b.dataset.tab)));
$('settings-toggle').addEventListener('click',()=>settings($('settings-menu').hidden));
$('time-page').addEventListener('click',()=>navigate('Time Manager'));
$('sidebar-toggle').addEventListener('click',()=>{const collapsed=document.body.classList.toggle('sidebar-collapsed');$('sidebar-toggle').setAttribute('aria-expanded',String(!collapsed));});
let locked=false;
$('layout-lock').addEventListener('click',()=>{locked=!locked;document.body.classList.toggle('layout-locked',locked);$('layout-lock').setAttribute('aria-pressed',String(locked));$('layout-lock').textContent=locked?'🔒 Unlock Layout':'🔓 Lock Layout';document.querySelectorAll('.splitter').forEach(x=>{x.tabIndex=locked?-1:0;x.setAttribute('aria-disabled',String(locked));});});
const overview=$('overview');
function resize(side,w){
 if(locked)return;
 const other=overview.querySelector(side==='left'?'.role-column.prop':'.role-column.personal').getBoundingClientRect().width;
 const max=Math.max(200,overview.clientWidth-other-500);
 overview.style.setProperty('--'+side+'-width',Math.round(Math.max(200,Math.min(w,max)))+'px');
}
for(const splitter of document.querySelectorAll('.splitter')){
 const side=splitter.classList.contains('left')?'left':'right';
 const col=overview.querySelector(side==='left'?'.role-column.personal':'.role-column.prop');
 splitter.addEventListener('pointerdown',e=>{if(locked||e.button!==0)return;splitter.setPointerCapture(e.pointerId);e.preventDefault();});
 splitter.addEventListener('pointermove',e=>{if(!splitter.hasPointerCapture(e.pointerId))return;const rect=overview.getBoundingClientRect();resize(side,side==='left'?e.clientX-rect.left:rect.right-e.clientX);});
 splitter.addEventListener('keydown',e=>{if(!locked&&['ArrowLeft','ArrowRight'].includes(e.key)){resize(side,col.getBoundingClientRect().width+(e.key==='ArrowRight'?10:-10)*(side==='left'?1:-1));e.preventDefault();}});
}
for(const [id,body,label] of [['chart-toggle','chart-body','Market Chart'],['ts-toggle','ts-body','Trading Sessions'],['planned-toggle','chain-content','Planned Trades']]){
 $(id).addEventListener('click',()=>{const section=$(body);section.hidden=!section.hidden;$(id).setAttribute('aria-expanded',String(!section.hidden));$(id).textContent=(section.hidden?'▸':'▾')+' '+label;});
}
async function read(path){
 const response=await fetch(path,{cache:'no-store',headers:{Authorization:'Bearer '+token}});
 const body=await response.json();if(!response.ok||!body.ok)throw Error('Unavailable');return body.data;
}
let pending=false,loadingCatalogue=false,loadingRisk=false;
async function refresh(){
 if(pending)return;pending=true;$('refresh').disabled=true;const start=performance.now();
 try{
  statusData=await read('/api/status');
  $('latency').textContent='HTTP '+Math.round(performance.now()-start)+' ms';
  $('health').textContent='Updated '+new Date(statusData.observed_unix*1000).toLocaleTimeString();
 }catch(e){statusData=null;$('health').textContent='Status unavailable · retrying';$('latency').textContent='HTTP —';}
 for(const role of ['personal','prop'])details(role,statusData?.roles?.[role]);
 const clock='Clock '+show(statusData?.clock?.clock_health);
 $('clock').textContent=clock+' · '+show(statusData?.clock?.blocking_reason||statusData?.clock?.error);
 $('ts-status').textContent=clock;$('footer-clock').textContent=clock;
 renderPage();pending=false;$('refresh').disabled=false;
}
async function loadCatalogue(){
 if(loadingCatalogue)return;loadingCatalogue=true;$('catalogue-refresh').disabled=true;
 try{catalogueData=await read('/api/catalogue');}catch(e){catalogueData=null;}
 loadingCatalogue=false;$('catalogue-refresh').disabled=false;renderPage();
}
async function loadRisk(){if(loadingRisk)return;loadingRisk=true;try{riskData=await read('/api/risk');}catch(e){riskData=null;}loadingRisk=false;renderPage();}
$('refresh').addEventListener('click',()=>{refresh();if(currentSub==='Risk Manager')loadRisk();});
$('catalogue-refresh').addEventListener('click',loadCatalogue);
async function poll(){if(!document.hidden){await refresh();}setTimeout(poll,5000);}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){statusData=null;for(const role of ['personal','prop'])details(role,null);refresh();}});
updateView();poll();
