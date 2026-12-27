
'use strict';
// V39 presentation only. All dynamic service fields are inserted as text.
const $=id=>document.getElementById(id);
function el(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;}
const observedAt=seconds=>Number.isFinite(seconds)&&seconds>0?new Date(seconds*1000).toLocaleString():null;
const show=v=>v===null||v===undefined?'Unknown':v===true?'Yes':v===false?'No':String(v);
const money=(v,c)=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+(c?' '+c:''):'Unknown';
const shared=true;
let token=''; // Shared Login authenticates every request.
const accountWrites=new Set(['add','edit','remove','terminal-start','terminal-release','terminal-connect','terminal-release-job']);
const terminalState=role=>statusData?.roles?.[role]?.terminal?.state??'unknown';
const fresh=stamp=>Number.isFinite(stamp)&&Date.now()/1000-stamp>=0&&Date.now()/1000-stamp<=5;
const verifiedRole=role=>{const r=statusData?.roles?.[role];return r?.account?.verified===true&&r.account.connected===true&&r.account.stale===false&&fresh(r.account.observed_unix)&&r.terminal?.ownership_verified===true;};
const previewTerminalState=new Proxy({}, {get:(_,r)=>terminalState(r)!=='inactive'});
const previewExposure=new Proxy({}, {get:(_,r)=>!['positions','orders'].every(k=>{const s=overviewExposure?.roles?.[r]?.[k];return s?.available===true&&fresh(s.observed_unix)&&Array.isArray(s.items)&&s.items.length===0;})});

let currentProfile='yellow',currentPage='Overview',currentSub='',statusData=null,catalogueData=null,riskData=null;
const monitoringData={}, monitoringPending=new Set(), httpSamples=[];
let refreshSeconds=5;
try{const saved=Number(localStorage.getItem('mt5-preview-27-09-yellow-refresh-seconds'));if([5,10,30].includes(saved))refreshSeconds=saved;}catch(e){}
let sharedManagement=false,accountScope="none";
let controlState=null,controlPending=false,jobSubmitting=false;
let accountIssue="Checking owner permissions…";
let accountConfig=null,changing=false,accountEditor=null,loadingAccounts=false;
const phases={yellow:1,blue:1}; // View selection only; active phase is persisted by the helper.
let profileLoaded=false;
function profileLabel(){return 'profile '+(currentProfile==='yellow'?'Yellow':'Blue');}
function updateView(){
 document.body.classList.toggle('profile-blue',currentProfile==='blue');
 document.body.classList.toggle('phase-two',phases[currentProfile]===2);document.body.classList.toggle('phase-three',phases[currentProfile]===3);
 document.querySelectorAll('[data-profile]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.profile===currentProfile)));
 const active=accountConfig?.profile_plan?.profiles?.[currentProfile]?.active_phase;
 document.querySelectorAll('[data-phase]').forEach(b=>{
  b.setAttribute('aria-pressed',String(Number(b.dataset.phase)===phases[currentProfile]));
  b.classList.toggle('saved-active',Number(b.dataset.phase)===active);
 });
 $('view-label').textContent=profileLabel()+' · Phase 0'+phases[currentProfile];$('day-route').title=$('view-label').textContent;
 renderSlots();renderPhasePlanning();
}
document.querySelectorAll('[data-profile]').forEach(b=>b.addEventListener('click',()=>{currentProfile=b.dataset.profile;updateView();}));
document.querySelectorAll('[data-phase]').forEach(b=>b.addEventListener('click',()=>{phases[currentProfile]=Number(b.dataset.phase);updateView();}));

function details(role,data){
 const container=$(`${role}-runtime`);
 // Preserve native expand state and height while snapshots refresh.
 let panel=container.querySelector('details');
 if(!panel){panel=el('details',undefined,'host-panel standard-resize');panel.open=true;panel.append(el('summary','Host runtime · '+role.toUpperCase()),el('div'));container.append(panel);}
 const body=panel.lastElementChild;
 if(!data){panel.firstElementChild.textContent='Host runtime · '+role.toUpperCase()+' · Unavailable';body.replaceChildren(el('p','Host snapshot unavailable','page-note'));return;}
 const a=data.account||{}, terminal=data.terminal||{};
 const verified=verifiedRole(role);
 const summary=panel.firstElementChild;
 summary.textContent='Host runtime · '+role.toUpperCase()+' · '+(verified?'Verified':'Unverified');
 const balance=el('div',money(verified?a.balance:null,a.currency),'balance');
 const dl=el('dl');
 for(const [k,v] of [['Equity',money(verified?a.equity:null,a.currency)],['Connected',verified?show(a.connected):'Unverified'],['Last observed',show(observedAt(a.observed_unix))],['Snapshot',verified?'Verified':a.stale?'Stale or unavailable':'Unverified'],['Observer dry run',show(a.dry_run)],['Terminal',show(terminal.state)],['Ownership',show(terminal.ownership_verified)],['Observer',show(data.observer?.state)],['Watchdog',show(data.watchdog?.state)]])dl.append(el('dt',k),el('dd',v));
 body.replaceChildren(el('small',verified?'Verified broker balance':'Balance unavailable'),balance,dl);
}
function row(k,v){const r=el('div',undefined,'page-row');r.append(el('span',k,'muted'),el('b',show(v)));return r;}
function card(title,items){const c=el('section',undefined,'page-card');c.append(el('h3',title),...items);return c;}
function note(s){return el('p',s,'page-note');}
function table(section,keys){
 if(!section?.available)return note('Data unavailable. Use Refresh to check again.');
 if(!section.items?.length)return note('No records.');
 const wrap=el('div',undefined,'catalogue-table'),t=el('table'),head=el('thead'),hr=el('tr');
 for(const [label] of keys)hr.append(el('th',label));
 head.append(hr);t.append(head);
 const body=el('tbody');
 for(const item of section.items){const tr=el('tr');for(const [,key] of keys)tr.append(el('td',show(item[key])));body.append(tr);}
 t.append(body);wrap.append(t);return wrap;
}
const groups={Strategies:['Strategy Catalogue','Models','Risk Manager'],History:['History','Reports']};
const monitoringPages={'Positions & Orders':'exposure','History':'history','Reports':'reports','Time Manager':'time','Performance':'performance','Services':'services'};
function monitorSection(key){return monitoringData[key];}
function monitorRefresh(key){return button('Refresh data',()=>loadMonitoring(key),monitoringPending.has(key));}
function ledgerCards(data){
 return ['local','broker'].map(key=>{
  const section=data?.[key],items=(section?.items||[]).flatMap(p=>
   p.legs.length?p.legs.map(l=>({...p,...l,pair_status:p.status})): [p]);
  return card(key==='local'?'Internal account ledger':'Broker journal (not broker history)',[
   note(section?.truncated?'Last 100 inserted pair records; older records retained.':'Recorded observations; no inferred fills.'),
   table(section?{...section,items}:null,[['Profile','profile'],['Run','run_id'],['Phase','phase'],['Pair','number'],['Side','role'],['Route','mode'],['Order','order_id'],['Position','position'],['State','status'],['Floating','floating'],['Net','net'],['Closed','closed']])]);
 });
}
function reportCards(data){
 return ['local','broker'].map(key=>{const a=data?.sources?.[key];return card(key==='local'?'Internal account report':'Broker journal report',[
  row('Available',a?.available),row('Sampled pairs',a?.available?a.sampled_pairs:null),row('Completed pairs',a?.available?a.completed_pairs:null),row('Truncated',a?.truncated),row('Dispatch samples',a?.dispatch_ms?.n),row('Dispatch P50 (ms)',a?.dispatch_ms?.p50),row('Dispatch P95 (ms)',a?.dispatch_ms?.p95),row('Dispatch P99 (ms)',a?.dispatch_ms?.p99),row('Dispatch max (ms)',a?.dispatch_ms?.max),
 ...(key==='local'?['prop','personal'].map(r=>row(r.toUpperCase()+' closed net USD ('+show(a?.local_closed_net_usd?.[r]?.n)+' legs)',a?.local_closed_net_usd?.[r]?.net)):[]),note('Recent records only; not a total account P/L report.')]);});
}
function latencyStats(){
 const sorted=[...httpSamples].sort((a,b)=>a-b),p=q=>sorted.length?Math.round(sorted[Math.ceil(sorted.length*q)-1]):null;
 return [row('Samples',sorted.length),row('P50 (ms)',p(.5)),row('P95 (ms)',p(.95)),row('P99 (ms)',p(.99)),row('Max (ms)',p(1))];
}
function settingsCards(){
 const interval=el('select');options(interval,[[5,'5 seconds'],[10,'10 seconds'],[30,'30 seconds']]);interval.value=String(refreshSeconds);
 interval.addEventListener('change',()=>{refreshSeconds=Number(interval.value);try{localStorage.setItem('mt5-preview-27-09-yellow-refresh-seconds',String(refreshSeconds));}catch(e){}});
 return [card('Dashboard',[row('Access',shared?(sharedManagement?'Shared Login · owner controls':'Shared Login · read-only'):'Offline preview · simulated API'),row('Profile scope','Local view'),row('Account changes',accountConfig?'Simulated configuration helper':'Unavailable'),row('Trade authorization','Unavailable'),el('label','Refresh interval'),interval,note('Preference saved in this browser only.')]),
 card('Security',[note('Keep the private session token secret. Configuration privileges are independently granted by the owner. No public exposure or order routes.')]),
 card('Backup & recovery',[note('Run as the runtime user. New destination only; never restores live state. Root account configuration and encrypted credentials require coordinated deployment backup.'),
 el('code','mt5 backup "$HOME/mt5-backup-new"'),el('code','mt5 restore "$HOME/mt5-backup-new" "$HOME/mt5-recovery-stage"')])];
}
async function loadMonitoring(key){
 if(!key||monitoringPending.has(key))return;
 monitoringPending.add(key);
 try{monitoringData[key]=await read('/api/monitor/'+key);}catch(e){monitoringData[key]=null;}
 finally{monitoringPending.delete(key);if(monitoringPages[currentSub||currentPage]===key||(key==='events'&&currentPage==='Services'))renderPage();}
}
// Mission 27-05: selection is UI-only per profile. No engine hook, write route,
 // strategy editor, or configuration mutation is introduced.
const previewStrategySelection=new Map(); // Local display only; no strategy write in this review.
function implementedStrategies(c){
 const section=c?.strategies;
 return section?.available&&Array.isArray(section.items)?section.items.filter(x=>x&&typeof x.id==='string'&&typeof x.name==='string'&&x.capability==='signal-only'):[];
}
function renderOverviewChoices(){
 const body=$('overview-choice-body'),summary=$('overview-choice-summary');
 if(!body||!summary)return;
 const available=implementedStrategies(catalogueData),saved=previewStrategySelection.get(currentProfile);
 const selected=available.find(x=>x.id===saved?.id&&x.version===saved?.version);
 summary.textContent=selected?selected.name+' · v'+(selected.version??'—')+(riskData?.risk_percent!=null?' · Risk '+riskData.risk_percent+'%':''):'Not selected';
 summary.classList.toggle('has-choice',!!selected);
 const group=(title)=>{const box=el('div',undefined,'overview-choice-tile');box.append(el('label',title,'choice-label'));return box;};
 const strategy=group('Strategy'),select=el('select');select.setAttribute('aria-label','Select strategy for preview');
 options(select,[['','None'],...available.map(x=>[x.id,x.name+' · v'+(x.version??'—')])]);select.value=selected?.id||'';select.disabled=!available.length;
 select.onchange=()=>{
  const strategy=available.find(x=>x.id===select.value);
  if(strategy)previewStrategySelection.set(currentProfile,{id:strategy.id,version:strategy.version});else previewStrategySelection.delete(currentProfile);
  renderOverviewChoices();
 };
 strategy.append(select,el('small',selected?selected.symbol+' · '+selected.timeframe+' · Signal-only':available.length?'Choose for preview':loadingCatalogue?'Loading catalogue…':'Catalogue unavailable'));
 if(saved&&!selected)strategy.append(el('small','Previous choice unavailable.'));
 const model=group('Model'),modelSelect=el('select');modelSelect.setAttribute('aria-label','Model catalogue');modelSelect.disabled=true;
 const models=catalogueData?.models,items=models?.available&&Array.isArray(models.items)?models.items:[];
 options(modelSelect,[['',loadingCatalogue?'Loading…':items.length?'Selection unavailable':'No verified models'],...items.map(x=>[String(x.id),x.name??String(x.id)])]);
 model.append(modelSelect,el('small',items.length?'Catalogue read-only; no selection contract.':'Model catalogue unavailable in preview.'));
 const risk=group('Risk Manager'),riskSelect=el('select');riskSelect.setAttribute('aria-label','Configured risk manager value');riskSelect.disabled=true;
 options(riskSelect,[['',riskData?.risk_percent!=null?String(riskData.risk_percent)+'% · configured':loadingRisk?'Loading…':'Risk policy unavailable']]);
 risk.append(riskSelect,el('small',riskData?'Read-only · no entry authorization':'No configurable options exposed.'));
 body.replaceChildren(strategy,model,risk);
}

// Read-only lessons, not a local signal detector. Each case is a fixed,
// hand-authored illustration of the backend's legacy_m1.py / legacy_signals.py rules.
const lessonState=new Map();
const lessonExamples={
 spike:[
  {title:'Bullish spike · accepted',bars:[[94,98,93,97],[98,102,97,100],[100,110,100,108]],labels:['Context','Context','Impulse'],accept:true,steps:[
   {show:2,focus:1,title:'Wait for the latest closed M1',detail:'The earlier candles are context only. Spike examines one latest closed M1 candle.',checks:[]},
   {show:3,focus:2,title:'Measure the bullish impulse',detail:'Close exceeds open. Range = 10; positive body = 8; close is 8 above the low.',checks:[['Body 8 / 10 = 80% ≥ 60%',true],['Close position 8 / 10 = 80% ≥ 75%',true]]},
   {show:3,focus:2,title:'Qualified bullish signal',detail:'The candle passes both checks. The backend maps bullish Spike to PROP buy, subject to all timing, risk and authorization gates.',checks:[['Both impulse conditions pass',true]],outcome:'Accepted'}]},
  {title:'Small body · rejected',bars:[[94,98,93,97],[98,102,97,100],[104,110,100,109]],labels:['Context','Context','Impulse'],accept:false,steps:[
   {show:2,focus:1,title:'Wait for close',detail:'Only the latest closed M1 is evaluated.',checks:[]},
   {show:3,focus:2,title:'Body is too small',detail:'Range = 10; body = 5; close is 9 above the low.',checks:[['Body 5 / 10 = 50% ≥ 60%',false],['Close position 9 / 10 = 90% ≥ 75%',true]]},
   {show:3,focus:2,title:'No qualifying event',detail:'A high close alone is insufficient. Body ratio is below 60%; the detector emits no qualified spike (NO_SIGNAL when other gates pass).',checks:[['Both conditions required',false]],outcome:'Rejected'}]},
  {title:'Close away from edge · rejected',bars:[[94,98,93,97],[98,102,97,100],[100,110,100,106.5]],labels:['Context','Context','Impulse'],accept:false,steps:[
   {show:2,focus:1,title:'Wait for close',detail:'Evaluate the completed candle, never an unfinished impulse.',checks:[]},
   {show:3,focus:2,title:'Strong body, insufficient close position',detail:'Range = 10; body = 6.5; close is 6.5 above the low.',checks:[['Body 6.5 / 10 = 65% ≥ 60%',true],['Close position 6.5 / 10 = 65% ≥ 75%',false]]},
   {show:3,focus:2,title:'No qualifying event',detail:'The upper-edge threshold is not met even though the body passes. The detector emits no qualified spike.',checks:[['Both conditions required',false]],outcome:'Rejected'}]},
  {title:'Bearish spike · accepted',bars:[[114,116,112,113],[113,114,108,109],[109,110,100,102]],labels:['Context','Context','Impulse'],accept:true,steps:[
   {show:2,focus:1,title:'Wait for close',detail:'The latest completed M1 candle determines the event direction.',checks:[]},
   {show:3,focus:2,title:'Measure the bearish impulse',detail:'Range = 10; negative body magnitude = 7; high minus close = 8.',checks:[['Bearish body 7 / 10 = 70% ≥ 60%',true],['Bearish close position 8 / 10 = 80% ≥ 75%',true]]},
   {show:3,focus:2,title:'Qualified bearish signal',detail:'The backend maps bearish Spike to PROP sell, subject to timing and the existing execution safeguards.',checks:[['Both impulse conditions pass',true]],outcome:'Accepted'}]}
 ],
 immediate:[
  {title:'Bullish gap · accepted',bars:[[96,100,94,98],[99,111,98,109],[109,112,101,110]],labels:['A','B · Impulse','C'],band:[100,101],accept:true,steps:[
   {show:1,focus:0,title:'Candle A establishes a boundary',detail:'Immediate uses the latest three consecutive closed M1 candles. Candle A high = 2700.',checks:[]},
   {show:2,focus:1,title:'Check impulse B',detail:'B range = 13; bullish body = 10; close minus low = 11.',checks:[['Body 10 / 13 = 76.9% ≥ 60%',true],['Close position 11 / 13 = 84.6% ≥ 75%',true]]},
   {show:3,focus:2,title:'Check the strict gap at C',detail:'C low = 2701; A high = 2700. The comparison is strictly greater, not greater-or-equal.',checks:[['C low 2701 > A high 2700',true],['B meets bullish impulse criteria',true]]},
   {show:3,focus:2,title:'Qualified bullish gap',detail:'Both gap and B pass. Immediate maps bullish gap to PROP sell (inverse of the detected direction), subject to all other gates.',checks:[['Strict gap and impulse pass',true]],outcome:'Accepted'}]},
  {title:'Touching boundary · rejected',bars:[[96,100,94,98],[99,111,98,109],[109,112,100,110]],labels:['A','B · Impulse','C'],band:[100,100],accept:false,steps:[
   {show:1,focus:0,title:'Candle A establishes a boundary',detail:'A high = 2700.',checks:[]},
   {show:2,focus:1,title:'B passes the impulse tests',detail:'B body and close position both qualify.',checks:[['Body 76.9% ≥ 60%',true],['Close position 84.6% ≥ 75%',true]]},
   {show:3,focus:2,title:'C touches A high',detail:'C low = A high = 2700. Equality is not a gap.',checks:[['C low 2700 > A high 2700',false]]},
   {show:3,focus:2,title:'No qualifying gap',detail:'The strict gap condition fails; a strong middle candle cannot replace it. No qualified Immediate event.',checks:[['Strict gap required',false]],outcome:'Rejected'}]},
  {title:'Gap with weak B · rejected',bars:[[96,100,94,98],[104,111,98,109],[109,112,101,110]],labels:['A','B · Impulse','C'],band:[100,101],accept:false,steps:[
   {show:1,focus:0,title:'Candle A establishes a boundary',detail:'A high = 2700.',checks:[]},
   {show:2,focus:1,title:'B lacks sufficient body',detail:'B range = 13; body = 5; close minus low = 11.',checks:[['Body 5 / 13 = 38.5% ≥ 60%',false],['Close position 11 / 13 = 84.6% ≥ 75%',true]]},
   {show:3,focus:2,title:'C makes a strict gap',detail:'C low = 2701 > A high = 2700, but B fails.',checks:[['Strict gap',true],['B impulse',false]]},
   {show:3,focus:2,title:'No qualifying event',detail:'Immediate needs both a strict gap and qualifying middle candle in that direction.',checks:[['All pattern conditions required',false]],outcome:'Rejected'}]},
  {title:'Bearish gap · accepted',bars:[[114,116,110,112],[111,112,99,101],[101,109,98,100]],labels:['A','B · Impulse','C'],band:[109,110],accept:true,steps:[
   {show:1,focus:0,title:'Candle A establishes a boundary',detail:'A low = 2710.',checks:[]},
   {show:2,focus:1,title:'B is a bearish impulse',detail:'B range = 13; negative body magnitude = 10; high minus close = 11.',checks:[['Bearish body 10 / 13 = 76.9% ≥ 60%',true],['Bearish close position 11 / 13 = 84.6% ≥ 75%',true]]},
   {show:3,focus:2,title:'C lies below A',detail:'C high = 2709 < A low = 2710.',checks:[['C high 2709 < A low 2710',true],['B bearish impulse',true]]},
   {show:3,focus:2,title:'Qualified bearish gap',detail:'Immediate maps bearish gap to PROP buy, inverse of detected direction. The signal is not order authorization.',checks:[['Strict gap and impulse pass',true]],outcome:'Accepted'}]}
 ]
};
const lessonDescription={
 spike:'One latest closed M1 candle; directional body/range ≥ 60% and close position toward the relevant edge ≥ 75%. PROP direction follows the detected spike.',
 immediate:'Three consecutive closed M1 candles A–B–C; strict gap between A and C, and middle candle B must qualify as a spike in the gap direction. PROP direction is reversed.'
};
function lessonChart(example,step){
 const svg=sv('svg',{viewBox:'0 0 360 155',role:'img','aria-label':'Illustrative M1 candlesticks · '+step.title,class:'lesson-chart'});
 const low=Math.min(...example.bars.map(b=>b[2]))-2,high=Math.max(...example.bars.map(b=>b[1]))+2;
 const y=n=>12+(high-n)/(high-low)*110, x=i=>55+i*94;
 svg.append(sv('title',{},'Synthetic XAUUSD M1 examples, not market prices'));
 for(let i=0;i<5;i++){const value=high-(high-low)*i/4,yy=y(value);svg.append(sv('line',{x1:14,x2:303,y1:yy,y2:yy,stroke:'var(--border)','stroke-dasharray':'3 3'}),sv('text',{x:307,y:yy+3,fill:'var(--muted)','font-size':9},(2600+value).toFixed(1)));}
 if(example.band&&step.show===3){
  const [lo,hi]=example.band;svg.append(sv('rect',{x:32,y:y(hi),width:250,height:Math.max(1,y(lo)-y(hi)),fill:example.accept?'var(--green)':'var(--red)',opacity:.16}));
  svg.append(sv('line',{x1:32,x2:282,y1:y(lo),y2:y(lo),stroke:example.accept?'var(--green)':'var(--red)','stroke-dasharray':'5 3'}));
  svg.append(sv('line',{x1:32,x2:282,y1:y(hi),y2:y(hi),stroke:example.accept?'var(--green)':'var(--red)','stroke-dasharray':'5 3'}));
 }
 example.bars.forEach(([o,h,l,c],i)=>{
  if(i>=step.show)return;
  const xx=x(i),color=c>=o?'var(--green)':'var(--red)',g=sv('g');
  if(i===step.focus)g.append(sv('rect',{x:xx-24,y:7,width:48,height:120,rx:5,fill:'none',stroke:'var(--profile)','stroke-width':1.4,'stroke-dasharray':'4 3'}));
  g.append(sv('line',{x1:xx,x2:xx,y1:y(h),y2:y(l),stroke:color,'stroke-width':2}),sv('rect',{x:xx-12,y:Math.min(y(o),y(c)),width:24,height:Math.max(2,Math.abs(y(c)-y(o))),fill:color,rx:2}),sv('text',{x:xx,y:143,'text-anchor':'middle',fill:'var(--muted)','font-size':10},example.labels[i]));
  g.append(sv('title',{},'O '+(2600+o)+' · H '+(2600+h)+' · L '+(2600+l)+' · C '+(2600+c)));
  svg.append(g);
 });
 return svg;
}
function catalogueStrategies(c){
 const box=el('section',undefined,'strategy-catalogue lesson-catalogue'),available=implementedStrategies(c);
 if(!c?.strategies?.available){box.append(note(loadingCatalogue?'Loading strategy catalogue…':'Strategy catalogue unavailable. Refresh to read again.'));return box;}
 if(!available.length){box.append(note('No implemented signal strategies are available in the catalogue.'));return box;}
 const grid=el('div',undefined,'strategy-tile-grid lesson-grid');
 for(const item of available){
  const cases=lessonExamples[item.id];if(!cases)continue;
  const key=item.id+':'+item.version;
  const state=lessonState.get(key)||{scenario:0,step:0};lessonState.set(key,state);
  const example=cases[state.scenario],step=example.steps[state.step];
  const tile=el('article',undefined,'page-card strategy-tile lesson-tile'),head=el('div',undefined,'strategy-tile-head'),identity=el('div');
  identity.append(el('small','v'+item.version+' · '+item.symbol+' · '+item.timeframe),el('h3',item.name,'strategy-tile-title'));
  head.append(identity,el('span','Signal-only','strategy-capability'));tile.append(head,el('p',lessonDescription[item.id],'lesson-description'));
  const controls=el('div',undefined,'lesson-controls'),selector=el('select');selector.setAttribute('aria-label',item.name+' educational scenario');options(selector,cases.map((x,i)=>[String(i),x.title]));selector.value=String(state.scenario);
  selector.onchange=()=>{state.scenario=Number(selector.value);state.step=0;renderPage();};controls.append(selector);tile.append(controls);
  tile.append(lessonChart(example,step));
  const progress=el('div',undefined,'lesson-progress');for(let i=0;i<example.steps.length;i++)progress.append(el('span',undefined,i<=state.step?'reached':''));tile.append(progress);
  const stage=el('div',undefined,'lesson-stage');stage.append(el('small','Step '+(state.step+1)+' / '+example.steps.length),el('strong',step.title),el('p',step.detail));
  const checks=el('div',undefined,'lesson-checks');for(const [label,pass] of step.checks){const line=el('div',undefined,'lesson-check '+(pass?'pass':'fail'));line.append(el('span',pass?'✓':'×'),el('span',label));checks.append(line);}stage.append(checks);
  if(step.outcome)stage.append(el('span',step.outcome+' · pattern only','lesson-result '+(step.outcome==='Accepted'?'pass':'fail')));
  tile.append(stage);
  const nav=el('div',undefined,'lesson-nav');nav.append(button('‹ Previous',()=>{state.step--;renderPage();},state.step===0),button('Replay ↻',()=>{state.step=0;renderPage();},state.step===0),button('Next ›',()=>{state.step++;renderPage();},state.step===example.steps.length-1));tile.append(nav);grid.append(tile);
 }
 box.append(grid);
 const gates=el('section',undefined,'page-card lesson-gates');
 gates.append(el('h3','Common signal gates'),el('p','A qualifying candle pattern is only one part of the backend signal path. These lessons assume valid, fresh, consecutive closed M1 data; an active trading session; and arming before confirmation. They do not execute or authorize orders.','lesson-description'));
 const g=el('div',undefined,'lesson-gate-grid');
 for(const [title,reason] of [
  ['Closed data','The latest 1 (Spike) or 3 (Immediate) closed candles must match the exact expected minute timestamps. A stale or incomplete batch is M1_PENDING.'],
  ['Signal freshness','The signal is valid from confirmation until strictly before 60 seconds later. The source also requires an active legacy session.'],
  ['Arming','Confirmation must be strictly after armed_at. If equal or earlier: SIGNAL_BEFORE_ARM, even if the candle pattern qualifies.'],
  ['Session','Weekdays only; from 08:00 Europe/London to before 17:00 America/New_York. Outside this window: SESSION_CLOSED. Time zones follow the backend.']
 ]){const cell=el('div',undefined,'lesson-gate');cell.append(el('strong',title),el('small',reason));g.append(cell);}
 gates.append(g,el('small','Rules: backend units/legacy_m1.py and units/legacy_signals.py · hypothetical OHLC illustrations; no strategy code, configuration or orders are run here.'));box.append(gates);
 return box;
}
function renderPage(){
 if(currentPage==='Overview')return;
 const target=$('tab-content'),c=catalogueData,s=statusData;
 let results=[];
 switch(currentSub||currentPage){
 case 'Strategy Catalogue':results=[catalogueStrategies(c)];break;
 case 'Models':results=[table(c?.models,[['ID','id'],['Name','name'],['Type','type'],['Strategy','strategy'],['Symbol','symbol'],['State','state']])];break;
 case 'Positions & Orders':{
  const roles=monitorSection('exposure')?.roles;
  results=[monitorRefresh('exposure'),note('Host MT5 accounts · independent read-only snapshots. Internal cash records are in History.')];
  for(const role of ['prop','personal'])for(const action of ['positions','orders']){
   const section=roles?.[role]?.[action];
   results.push(card(role.toUpperCase()+' · '+action,[
    row('Observed',section?.available?observedAt(section.observed_unix):null),
    table(section,[['Ticket','ticket'],['Symbol','symbol'],['Type','type'],['Volume','volume'],['Price','price'],['SL','sl'],['TP','tp'],['Profit','profit']])]));
  }
  break;
 }
 case 'Risk Manager':results=[card('Configured host policy',[row('Risk percent',riskData?.risk_percent),row('Evaluation performed',riskData?.evaluation_performed),row('Order submission','Unavailable')]),note(riskData?'Configuration only; not an entry permission.':'Load configured risk policy using Refresh.')];break;
 case 'History':results=[monitorRefresh('history'),card('Profile configuration history',phaseHistory()),...ledgerCards(monitorSection('history')),note('Broker history stays independently time-gated; use the existing account history command.')];break;
 case 'Reports':results=[monitorRefresh('reports'),...reportCards(monitorSection('reports'))];break;
 case 'Time Manager':{const d=monitorSection('time');results=[monitorRefresh('time'),card('Clock evidence',[row('Clock health',d?.clock?.clock_health),row('Attestation diagnostic',d?.clock?.blocking_reason||d?.clock?.error),row('Evidence age (s)',d?.clock?.evidence_age),row('Host NTP',d?.host_sync_claim?.NTP),row('Host synchronized',d?.host_sync_claim?.NTPSynchronized),row('Host query error',d?.host_sync_error)]),note('This panel reports optional UTC attestation and host synchronization. The dashboard API does not expose per-account tick validation.')];break;}
 case 'Performance':{const d=monitorSection('performance');results=[monitorRefresh('performance'),card('Host resources',[row('CPU (%)',d?.cpu_percent),row('RAM used (%)',d?.memory?.used_percent),row('RAM used (KiB)',d?.memory?.used_kib),row('RAM total (KiB)',d?.memory?.total_kib),row('Swap used (KiB)',d?.memory?.swap_used_kib),row('Observed',d?new Date(d.observed_unix*1000).toLocaleTimeString():null)]),card('Dashboard HTTP · current tab (last 100)',latencyStats()),note('HTTP latency and host CPU/RAM are not broker execution latency or individual process usage.')];break;}
 case 'Services':{const d=monitorSection('services'),e=monitorSection('events');results=[monitorRefresh('services'),card('Service inventory', [table(d?{available:true,items:d.items}:null,[['Unit','unit'],['Scope','scope'],['State','state'],['Substate','substate'],['Startup','enablement'],['RAM bytes','memory_bytes'],['CPU time ns','cpu_usage_ns']])]),card('Operator controls',[note('Use the existing authorized CLI for observer and guarded terminal lifecycle. Do not stop a terminal with active execution.'),el('code','mt5 start --role prop'),el('code','mt5 stop --role prop'),el('code','mt5 restart --role prop'),el('code','mt5 terminal status --json')]),card('Observer journal metadata',[monitorRefresh('events'),table(e?{available:e.available,items:e.entries}:null,[['Timestamp (µs)','__REALTIME_TIMESTAMP'],['Priority','PRIORITY'],['System unit','_SYSTEMD_UNIT']]),note('Messages redacted; journal access follows system permissions.')])];break;}
 case 'General Settings':results=settingsCards();break;
 default:results=[note('Not connected.')];
 }
 target.replaceChildren(...results);
}
function message(value){$('account-message').textContent=value;}
function button(title,fn,disabled=false){const b=el('button',title,'secondary');b.type='button';b.disabled=disabled;b.addEventListener('click',fn);return b;}
function expected(a){return Object.fromEntries(['Name','Type','Server','Login'].map(k=>[k,a[k]]));}
async function loadAccounts(){
 if((shared&&!sharedManagement)||loadingAccounts||jobBusy())return;loadingAccounts=true;accountIssue='Loading account catalogue…';
 try{const data=await read('/api/accounts');if(!sharedManagement||!Array.isArray(data.accounts)||!data.slots||!Number.isInteger(data.revision))throw Error('ACCOUNT_CATALOGUE_SCHEMA_INVALID');
  accountConfig=data;accountIssue='';
  const phase=accountConfig.profile_plan?.profiles?.yellow?.active_phase;
  if(!profileLoaded&&[1,2,3].includes(phase)){phases.yellow=phase;profileLoaded=true;}
 }catch(e){accountConfig=null;accountIssue=e.message||'ACCOUNT_CATALOGUE_UNAVAILABLE';}
 loadingAccounts=false;updateView();if(currentSub==='Account Catalogue'&&!accountEditor){renderPage();}else if(currentPage==='History')renderPage();
}
async function change(request){
 if(accountScope==='broker'&&!['add','edit','remove'].includes(request.action)){message('Account delegate · broker management and guarded connection jobs only; owner controls trading.');return false;}if(!accountWrites.has(request.action)){message('Pending · account connection review only. No engine action sent.');return false;}if(changing||!accountConfig||(shared&&!sharedManagement)||jobBusy())return false;changing=true;
 try{
  const body=await requestAPI('/api/accounts',{method:'POST',
   headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
  if(!body.ok)throw Error(body.error?.code||'ACCOUNT_OPERATION_FAILED');
  accountEditor=null;
  if(request.action==='terminal-release')message(request.role.toUpperCase()+' terminal release requested; verify state. Account record retained.');
  else if(request.action==='terminal-start')message(request.role.toUpperCase()+' terminal started. Verify observer status.');
  else message(request.action==='create'?'Internal account created. Select mt5-linux in Add Account.':request.action==='engine-pause'?'Pause requested. Pending exposure is not yet verified empty.':request.action==='engine-launch'?'Background launch requested; verify service status.':'Saved by Backend. Verify account and observer status.');
  await loadAccounts();await refresh();return true;
 }catch(e){message('Not saved or result uncertain: '+e.message+' · refresh before retrying.');await loadAccounts();return false;}
 finally{changing=false;}
}
function accountAction(action,extra){return change({action,revision:accountConfig.revision,...extra});}
function slotAction(action,side,number){
 const opts={profile:currentProfile,phase:phases[currentProfile],side};
 if(action==='assign')opts.number=number;
 return accountAction(action,opts);
}
function options(select,values){for(const [v,label] of values){const o=el('option',label);o.value=v;select.append(o);}}
function renderSlots(){
 const palette=$('account-palette');
 if(palette){
  const used=new Set(Object.values(accountConfig?.slots||{}).map(x=>x.number));
  const chips=(accountConfig?.accounts||[]).filter(a=>!used.has(a.number)).map(a=>{
   const chip=el('span',a.Name,'account-chip');chip.draggable=true;
   chip.addEventListener('dragstart',e=>e.dataTransfer.setData('text/plain',a.number));return chip;
  });
  palette.hidden=currentPage!=='Overview'||chips.length===0;
  palette.replaceChildren(...chips);
 }
 for(const side of ['personal','prop']){
  const box=$(side+'-slot');if(!box)continue;
  const slot=accountConfig?.slots?.[currentProfile+':'+phases[currentProfile]+':'+side];
  const a=accountConfig?.accounts?.find(x=>x.number===slot?.number);
  const title=el('small','Account Slot');
  const plan=accountConfig?.profile_plan,p=plan?.profiles?.[currentProfile];
  const protectedSlot=p?.active_phase===phases[currentProfile]&&plan?.chains?.[p?.chain_id]?.status==='prepared';
  const label=el('span',a?a.Name+' · '+a.Login:accountConfig?'Not assigned in this profile':'Saved slot unavailable');
  if(!accountConfig){box.ondragover=null;box.ondrop=null;box.replaceChildren(title,label,button('Lock Account',()=>{},true));continue;}
  const select=el('select');select.setAttribute('aria-label','Select '+side+' account');
  const assigned=new Set(Object.values(accountConfig.slots).map(x=>x.number));
  options(select,[['','Select account'],...accountConfig.accounts.filter(x=>x.number===slot?.number||!assigned.has(x.number)).map(x=>[x.number,x.Name+' · '+x.Login])]);
  select.value=slot?.number||'';select.disabled=protectedSlot||slot?.locked===true;
  select.addEventListener('change',()=>{if(select.value)slotAction('assign',side,select.value);else if(slot)slotAction('clear',side);});
  box.ondragover=e=>{if(!protectedSlot&&!slot?.locked)e.preventDefault();};
  box.ondrop=e=>{e.preventDefault();if(!protectedSlot&&!slot?.locked){const n=e.dataTransfer.getData('text/plain');if(accountConfig.accounts.some(x=>x.number===n))slotAction('assign',side,n);}};
  const parts=[title,label,select];
  if(a)parts.push(el('small',a.kind==='internal'?(a.balance_source==='local_closed_ledger'?'Local closed balance: ':a.balance_source==='local_execution_held'?'Local execution · balance pending: ':'Local opening balance: ')+show(a.balance)+' '+a.currency:a.verified?'Verified snapshot: '+money(a.balance,a.currency):'Broker verification unavailable'));
  parts.push(button(slot?.locked?'Unlock Account':'Lock Account',()=>slotAction(slot.locked?'unlock':'lock',side),!slot||protectedSlot));
  if(slot&&!slot.locked&&!protectedSlot)parts.push(button('Clear',()=>slotAction('clear',side)));
  box.replaceChildren(...parts);
 }
}
function profileAction(action,extra={}){
 const plan=accountConfig?.profile_plan;if(!plan)return;
 return accountAction(action,{profile:currentProfile,profile_revision:plan.revision,...extra});
}
function phaseHistory(){
 const plan=accountConfig?.profile_plan;
 if(!plan)return [note('Profile configuration unavailable.')];
 const events=plan.events.filter(e=>(e.profile===currentProfile&&e.phase===phases[currentProfile])||
  (e.from_profile===currentProfile&&e.from_phase===phases[currentProfile])).slice(-20).reverse();
 if(!events.length)return [note('No configuration events in this phase.')];
 return events.map(e=>row('#'+e.sequence+' · '+e.kind.replaceAll('_',' '),
  (e.transition==='manual'?'Manual · not a verified pass':e.kind==='verified_pass'?'Verified target reached':e.chain_id?'Chain '+e.chain_id.slice(0,8):'Configuration')+
  (e.from_profile?' · from '+e.from_profile+' phase '+e.from_phase:'')));
}
function renderPhasePlanning(){
 const target=$('phase-planning'),label=$('active-phase-label');
 if(!target||!label)return;
 const plan=accountConfig?.profile_plan,p=plan?.profiles?.[currentProfile],phase=phases[currentProfile];
 if(!p){label.textContent='Active phase unavailable';target.replaceChildren();return;}
 label.textContent='Active: Phase 0'+p.active_phase+(phase===p.active_phase?'':' · Viewing Phase 0'+phase);$('day-route').title=$('view-label').textContent+' · '+label.textContent;
 const c=plan.chains[p.chain_id];
 const approved=accountConfig.phase_policy?.[String(phase)];
 const info=el('div',undefined,'phase-plan-info');
 info.append(el('span',phase===p.active_phase?'Active phase':'Inactive phase view'),
  el('span',approved?'Target '+approved.target_percent+'% · Risk '+approved.trade_risk_percent+'%':'Policy unavailable'));
 const last=plan.events.filter(e=>e.profile===currentProfile&&e.phase===phase&&e.kind==='verified_pass').at(-1);
 if(last)info.append(el('span','Verified pass recorded · chain '+last.chain_id.slice(0,8)));
 if(c&&phase===p.active_phase)info.append(el('span','Plan '+p.chain_id.slice(0,8)+' · '+c.status.replaceAll('_',' ')));
 const actions=el('div',undefined,'subtabs');
 const executions=accountConfig.execution?.runs;
 const execution=executions?.[currentProfile]??accountConfig.execution?.active;
 if(execution?.context?.profile===currentProfile){
  info.append(el('span','Execution fence · '+execution.run_id.slice(0,8)+' · '+execution.state));
  if(execution.session_intent)info.append(el('span',execution.session_intent==='pause'?'Pause requested · awaiting settlement':'Session entry intent · run'));
  const controls=[];
  if(execution.web_launch_revision){
   controls.push(button(execution.reason==='OWNER_WEB_ARMED'?'Start':'Resume',()=>{if(confirm('Launch the owner-approved '+execution.backend+' run?'))
    accountAction('engine-launch',{profile:execution.context.profile,run_id:execution.run_id,launch_revision:execution.web_launch_revision});}));
  }
  if(execution.background_launch)info.append(el('span','Background launch · '+execution.background_launch));
  if(execution.session_intent==='run'&&execution.session_revision&&execution.state==='held'){
   controls.push(button('Pause Entries',()=>{if(confirm('Request pause? Pending pair reconciliation continues.'))
    accountAction('engine-pause',{profile:execution.context.profile,run_id:execution.run_id,session_revision:execution.session_revision});}));
  }
  target.replaceChildren(info,...controls,note('Owner runtime session · configuration locked'),el('code','mt5-account --machine engine pause --profile '+currentProfile));return;
 }
 if(phase!==p.active_phase){
  // Phase activation belongs to the selected Planned Trades column.
 }else if(!c){
  const ready=['prop','personal'].every(side=>accountConfig.slots[currentProfile+':'+phase+':'+side]?.locked);
  actions.append(button('Prepare Chain',()=>profileAction('chain-prepare'),!ready));
 }else{
  if(c.status==='awaiting_accounts'){
   const ready=['prop','personal'].every(side=>accountConfig.slots[currentProfile+':'+phase+':'+side]?.locked);
   actions.append(button('Bind Locked Accounts',()=>profileAction('chain-bind'),!ready));
  }
  actions.append(button('Archive Plan',()=>{if(confirm('Archive this configuration chain? History is retained.'))profileAction('chain-archive');}));
 }
 const readiness=accountConfig.execution?.readiness?.[currentProfile];
 if(readiness?.phase===phase){
  if(readiness.route)info.append(el('span','Route: '+readiness.route));
  for(const [side,binding] of Object.entries(readiness.bindings??{})){
   if(binding.kind==='broker')info.append(el('span',side.toUpperCase()+' · Profile dry run: '+show(binding.profile_dry_run)));
  }
  for(const reason of readiness.blockers??[])info.append(el('span',reason.replaceAll('_',' ')));
 }
 target.replaceChildren(info,actions,note(readiness?.configuration_ready?
  'Full Automatic · owner runtime configuration ready':'Full Automatic · execution readiness required'));
}
function field(name,input){const label=el('label',name,'account-field');label.append(input);return label;}
function input(value='',type='text'){const n=el('input');n.type=type;n.value=value;n.autocomplete='off';return n;}
function editor(action,a){
 const box=el('section',undefined,'page-card account-form');box.dataset.editorAction=action;if(a)box.dataset.accountNumber=a.number;accountEditor=box;
 const cancel=button('Cancel',()=>{accountEditor=null;renderSlots();});
 if(action==='create'){
  const currency=el('select');options(currency,[['USD','USD'],['EUR','EUR'],['GBP','GBP']]);const balance=input('0.00');
  box.append(el('h3','Create Account · mt5-linux'),field('Currency',currency),field('Opening balance',balance),
   button('Create',()=>accountAction('create',{currency:currency.value,opening_balance:balance.value})),cancel);
 }else{
  const name=input(a?.Name||''),type=input(a?.Type||'Forex Hedged USD'),server=input(a?.Server||''),login=input(a?.Login||''),password=input('','password');
  const mode=el('select');options(mode,accountScope==='broker'?[['broker','External broker']]:[['broker','External broker'],['internal','mt5-linux']]);
  const pending=el('select');options(pending,[['','Select created account'],...(accountConfig.pending_internal||[]).map(x=>[x.Login,x.Login+' · '+x.currency+' '+x.opening_balance])]);
  const localRow=field('Internal login',pending);localRow.hidden=true;
  const serverRow=field('Server',server),loginRow=field('Login',login),passwordRow=field('Broker password (stored by host credential service)',password);
  const switchMode=()=>{const local=mode.value==='internal';localRow.hidden=!local;serverRow.hidden=loginRow.hidden=passwordRow.hidden=local;password.value='';};
  mode.addEventListener('change',switchMode);
  box.append(el('h3',action==='edit'?'Edit Account':'Add Account'),field('Name',name),field('Type',type));
  if(action==='add')box.append(field('Server type',mode),localRow,serverRow,loginRow,passwordRow);
  else box.append(note('Login/server identity is immutable. Register a new account for a different identity.'));
  box.append(button('Save',()=>{
   if(action==='edit')change({action,number:a.number,expected:expected(a),Name:name.value,Type:type.value});
   else{const local=mode.value==='internal';const request={Name:name.value,Type:type.value,Server:local?'mt5-linux':server.value,Login:local?pending.value:login.value,password:local?'':password.value};password.value='';accountAction('add',request);}
  }),cancel);
 }
 renderSlots();
}
const accountOpen=new Set(),terminalOpen=new Set();
function accountSection(title,desc){const box=el('section',undefined,'account-section'),head=el('div',undefined,'account-section-head');head.append(el('h3',title));if(desc)head.append(el('small',desc));box.append(head);return {box,head};}
function detailsBox(key,openSet,title,items){const d=el('details');d.open=openSet.has(key);d.append(el('summary',title),...items);d.addEventListener('toggle',()=>{if(d.open)openSet.add(key);else openSet.delete(key);});return d;}
function actionStyle(b,cls){b.classList.add(cls);return b;}
function allocationMessage(text){message(text);const n=$('allocation-notice');if(n)n.textContent=text;}
function makeDropZone(node,onDrop){
 node.addEventListener('dragover',e=>{e.preventDefault();e.dataTransfer.dropEffect='move';node.classList.add('drop-active');});
 node.addEventListener('dragleave',e=>{if(!node.contains(e.relatedTarget))node.classList.remove('drop-active');});
 node.addEventListener('drop',e=>{e.preventDefault();e.stopPropagation();node.classList.remove('drop-active');const n=e.dataTransfer.getData('text/plain');if(accountConfig?.accounts?.some(a=>a.number===n))onDrop(n);else allocationMessage('Unknown registered account.');});
}
const dockFlash=new Set();
function jobBusy(){return jobSubmitting||['queued','running'].includes(controlState?.job?.state);}
function roleJobBusy(role){return jobSubmitting||(['queued','running'].includes(controlState?.job?.state)&&controlState.job.role===role);}
function jobBlocked(){return jobBusy()||controlState?.job?.state==='review_required'||controlState?.available!==true;}
function jobSummary(){const j=controlState?.job;return j?j.role.toUpperCase()+' · '+j.action.replace('terminal-','')+' · '+j.state+(j.error?' · '+j.error:''):controlState?.error||'';}
async function loadAccountControl(){
 if(!sharedManagement||controlPending)return;
 controlPending=true;
 try{const before=controlState?.job?.state;controlState=await read('/api/account-control');
  if(['queued','running'].includes(before)&&!jobBusy()){message(jobSummary());statusData=null;await loadAccounts();await refresh();}
 }catch(e){controlState={available:false,error:e.message};}
 finally{controlPending=false;if(!accountEditor)renderSlots();}
}
async function submitAccountJob(action,role,number){
 if(jobBlocked()||!accountConfig){allocationMessage(jobSummary()||'Account control unavailable');return;}
 const bound=accountConfig.accounts.find(x=>x.host_binding===role);
 const selected=accountConfig.accounts.find(x=>x.number===number);
 if(!selected||selected.kind!=='broker'){allocationMessage('Select a registered broker account.');return;}
 if(selected.host_binding&&selected.host_binding!==role){allocationMessage('Account already bound to another terminal.');return;}
 if(Object.values(accountConfig.slots).some(x=>x.number===number||x.number===bound?.number)){allocationMessage('Clear the account phase allocation before changing its connection.');return;}
 const prompt=action==='terminal-connect'?'Connect '+selected.Name+' to '+role.toUpperCase()+'?':'Release '+role.toUpperCase()+' terminal? Binding and registered account are retained.';
 if(!confirm(prompt+' Confirm that all manual/external writers for this role are paused. Backend checks independent exposure, allocation and engine state; no orders will be sent.'))return;
 jobSubmitting=true;
 const request={action,role,number:String(number),expected_bound:bound?.number??null,request_id:crypto.randomUUID(),confirm_quiesced:true};
 try{const body=await requestAPI('/api/accounts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
  if(!body.ok)throw Error(body.error?.code||'ACCOUNT_JOB_NOT_ACCEPTED');
  controlState=body.data;allocationMessage(jobSummary()+' · no connection asserted until verified');
 }catch(e){allocationMessage('Result uncertain or blocked: '+e.message+' · checking job status; do not retry blindly');controlState={available:false,error:e.message};}
 finally{jobSubmitting=false;await loadAccountControl();}
}
async function dropTerminalAccount(role,number){return submitAccountJob('terminal-connect',role,number);}
function slotFor(phase,role){return accountConfig.slots[currentProfile+':'+phase+':'+role];}
function slotProtected(phase){const p=accountConfig.profile_plan?.profiles?.[currentProfile];return p?.active_phase===phase&&accountConfig.profile_plan?.chains?.[p?.chain_id]?.status==='prepared';}
async function dropPhaseAccount(phase,role,number){
 const slot=slotFor(phase,role);
 if(slot?.locked||slotProtected(phase)){allocationMessage('This phase slot is locked or protected. Unlock or release the plan first.');return;}
 const used=Object.entries(accountConfig.slots).find(([key,v])=>v.number===number&&key!==currentProfile+':'+phase+':'+role);
 if(used){allocationMessage('Account already assigned to '+used[0]+'. Clear the prior unlocked slot first.');return;}
 if(slot?.number===number){allocationMessage('Account already assigned to this phase slot.');return;}
 if(await accountAction('assign',{profile:currentProfile,phase,side:role,number}))allocationMessage('Account assigned to '+role.toUpperCase()+' · Phase 0'+phase+' (all five trades).');
}
function terminalControls(onlyRole){
 const section=accountSection('Terminal Lifecycle','Two managed MT5 roles · guarded account connection');
 const grid=el('div',undefined,'terminal-grid');
 for(const role of (onlyRole?[onlyRole]:['personal','prop'])){
  const occupied=previewTerminalState[role],bound=accountConfig.accounts.find(x=>x.host_binding===role),exposed=previewExposure[role];
  const box=el('article',undefined,'terminal-card'+(occupied?'':' available')),top=el('div',undefined,'managed-card-top'),identity=el('div');
  identity.append(el('b',role.toUpperCase()),el('small','MT5 · managed terminal'));top.append(identity,el('span',verifiedRole(role)?'● Verified':terminalState(role)==='inactive'?'● Stopped':'● Unverified','account-tag '+(occupied?'occupied':'good')));box.append(top);
  const metrics=el('div',undefined,'account-metrics'),connection=el('div'),exposure=el('div');
  connection.append(el('small',occupied?'Connected account':'Retained binding'),el('strong',bound?bound.Login:'—'),el('small',bound?bound.Name:'No account attached'));
  exposure.append(el('small','Broker exposure'),el('strong',exposed?'Unknown / open':'Verified empty'),el('small',exposed?'Release blocked':'No open positions or orders'));
  metrics.append(connection,exposure);box.append(metrics);
  const actions=el('div',undefined,'managed-actions');
  const release=actionStyle(button('Release',()=>submitAccountJob('terminal-release-job',role,bound.number),!bound||!occupied||jobBlocked()),'warning-action');
  release.title=exposed?'Cannot release: exposure unknown or not empty':'Release through the existing guarded lifecycle action';
  const start=actionStyle(button('Connect',()=>dropTerminalAccount(role,bound.number),occupied||!bound||jobBlocked()),'primary-action');
  actions.append(release,start);box.append(actions);
  const selectRow=el('div',undefined,'terminal-select'),select=el('select');select.setAttribute('aria-label','Select broker account for '+role.toUpperCase());
  options(select,[['','Select broker account'],...accountConfig.accounts.filter(x=>x.kind==='broker'&&(!x.host_binding||x.host_binding===role)).map(x=>[x.number,x.Name+' · '+x.Login])]);select.disabled=false;
  const assign=button('Connect',()=>select.value&&dropTerminalAccount(role,select.value),true);assign.title='Guarded broker connection job';
  select.onchange=()=>assign.disabled=!select.value||jobBlocked();selectRow.append(select,assign);box.append(selectRow);
  box.append(el('div',occupied?'Drop a registered broker account to request guarded selection':'Drop a broker account here','terminal-drop-note'));
  makeDropZone(box,number=>dropTerminalAccount(role,number));
  box.append(detailsBox(role,terminalOpen,'Terminal details',[row('State',terminalState(role)),row('Bound account',bound?.Name??'None'),row('Login',bound?.Login??'—'),row('Server',bound?.Server??'—'),row('Exposure',exposed?'Unknown / open · guarded':'Verified empty'),row('Rebinding','Existing CLI: mt5 account select <ref> '+role),row('Release','Existing terminal-release route')]));
  if(onlyRole)return box;
  grid.append(box);
 }
 section.box.append(grid,el('p','Release requires empty exposure and quiescence. It retains the account record. Connect creates a guarded background account-selection job; the same terminal is verified before showing live balance.','section-note'));return section.box;
}
for(const btn of document.querySelectorAll('[data-profile]'))btn.addEventListener('click',()=>{if(currentSub==='Account Catalogue'){accountEditor=null;renderPage();}});
function settings(open){$('settings-menu').hidden=!open;$('settings-toggle').setAttribute('aria-expanded',String(open));$('settings-toggle').querySelector('.menu-arrow').textContent=open?'▾':'▸';}
function navigate(page){
 currentPage=page;currentSub=groups[page]?.[0]||'';renderSlots();
 const overview=page==='Overview';
 $('overview').hidden=!overview;document.querySelector('.mode-heading').hidden=!overview;$('scope').hidden=true;$('tab-placeholder').hidden=overview;
 document.querySelectorAll('[data-tab]').forEach(b=>{if(b.dataset.tab===page)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
 settings(['Time Manager','Performance','Services','General Settings'].includes(page));
 $('tab-title').textContent=page==='History'?'History & Reports':page;
 $('catalogue-refresh').hidden=!usesCatalogue();
 $('subtabs').replaceChildren();
 for(const key of groups[page]||[]){
  const b=el('button',key,'secondary');b.setAttribute('aria-pressed',String(key===currentSub));
  b.addEventListener('click',()=>{currentSub=key;$('subtabs').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));loadCurrentSection();});$('subtabs').append(b);
 }
 accountEditor=null;loadCurrentSection();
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
 $(id).addEventListener('click',()=>{const section=$(body);section.hidden=!section.hidden;$(id).setAttribute('aria-expanded',String(!section.hidden));$(id).textContent=(section.hidden?'▸':'▾')+' '+label;if(id==='chart-toggle'&&!section.hidden&&!chartData)loadChart();});
}
let chartData=null,chartPending=false;
function renderChart(){
 const target=$('chart-content');
 const section=chartData?.roles?.[$('chart-role').value||'personal'];
 const bars=(section?.items||[]).filter(bar=>[bar.open,bar.high,bar.low,bar.close].every(Number.isFinite));
 if(!section?.available||!bars.length){
  target.replaceChildren(note(chartPending?'Loading closed candles…':'Closed candles unavailable.'));
  return;
 }
 const canvas=el('canvas',undefined,'market-candles');
 canvas.width=640;canvas.height=240;
 const last=bars.at(-1);
 const label='Last closed candle · '+last.openTime+' · Close '+show(last.close);
 canvas.setAttribute('aria-label',label);
 const ctx=canvas.getContext('2d');
 const low=Math.min(...bars.map(bar=>bar.low)),high=Math.max(...bars.map(bar=>bar.high));
 const y=price=>220-(price-low)/((high-low)||1)*200;
 const spacing=600/bars.length;
 for(const [i,bar] of bars.entries()){
  const x=20+(i+.5)*spacing;
  ctx.strokeStyle=ctx.fillStyle=bar.close>=bar.open?'#22c55e':'#f87171';
  ctx.beginPath();ctx.moveTo(x,y(bar.high));ctx.lineTo(x,y(bar.low));ctx.stroke();
  ctx.fillRect(x-spacing/4,Math.min(y(bar.open),y(bar.close)),spacing/2,Math.max(1,Math.abs(y(bar.open)-y(bar.close))));
 }
 target.replaceChildren(canvas,note(label),note('Synthetic closed candles for the selected role. Not live market data.'));
}
async function loadChart(){
 if(chartPending||currentPage!=='Overview'||$('chart-body').hidden)return;
 chartPending=true;renderChart();
 try{chartData=await read('/api/chart');}catch(e){chartData=null;}
 finally{chartPending=false;renderChart();}
}
$('chart-role').addEventListener('change',()=>renderChart());
async function requestAPI(path,options={}){
 const headers={...options.headers};
 if(!shared)headers.Authorization='Bearer '+token;
 if(options.method==='POST'&&(path!=='/api/accounts'||!accountWrites.has(JSON.parse(options.body).action)))throw Error('Pending: account connection review only');
 const response=await fetch('/linux-mt5'+path,{...options,cache:'no-store',credentials:'same-origin',headers});
 if(path==='/api/accounts'&&response.status===403)throw Error('OWNER_ACCOUNT_PERMISSION_REQUIRED');
 if(shared && (response.redirected||response.status===401)){
  document.body.hidden=true;location.replace('/projects/');
  throw Error('Access denied');
 }
 if(!response.headers.get('Content-Type')?.includes('application/json'))throw Error('HTTP '+response.status);
 const body=await response.json();
 if(body.schema_version!=='2.2')throw Error('API_SCHEMA_INVALID');
 if(!response.ok&&body.ok)throw Error('Unavailable');
 return body;
}
async function read(path){
 const body=await requestAPI(path);
 if(!body.ok||!body.data||typeof body.data!=='object')throw Error(body.error?.code||'API_DATA_UNAVAILABLE');
 return body.data;
}
function updateSharedManagement(enabled){
 if(sharedManagement===enabled){if(!enabled){accountIssue='OWNER_ACCOUNT_PERMISSION_REQUIRED';renderSlots();}return;}
 sharedManagement=enabled;
 if(enabled){loadAccounts();loadAccountControl();return;}
 accountConfig=null;accountEditor=null;profileLoaded=false;accountIssue='OWNER_ACCOUNT_PERMISSION_REQUIRED';
 updateView();
 if(currentSub==='Account Catalogue'||currentPage==='General Settings')renderPage();
}
let pending=false,loadingCatalogue=false,loadingRisk=false;
async function refresh(){
 if(pending)return;pending=true;$('refresh').disabled=true;const start=performance.now();
 try{
  statusData=await read('/api/status');
  if(shared){accountScope=statusData.account_management_scope||(statusData.account_management===true?'owner':'none');updateSharedManagement(statusData.account_management===true);}
  const elapsed=performance.now()-start;httpSamples.push(elapsed);if(httpSamples.length>100)httpSamples.shift();
  $('latency').textContent='HTTP '+Math.round(elapsed)+' ms';
  $('health').textContent='Status updated '+new Date(statusData.observed_unix*1000).toLocaleTimeString();
 }catch(e){statusData=null;if(shared)updateSharedManagement(false);$('health').textContent='Status unavailable · retrying';$('latency').textContent='HTTP —';}
 for(const role of ['personal','prop'])details(role,statusData?.roles?.[role]);
 const clock='UTC diagnostic · '+show(statusData?.clock?.clock_health);
 $('clock').textContent=clock+' · '+show(statusData?.clock?.blocking_reason||statusData?.clock?.error);
 $('ts-status').textContent=clock;$('footer-clock').textContent=clock;
 if(currentSub!=='Account Catalogue'&&currentPage!=='General Settings'&&!(currentPage==='Strategies'&&currentSub==='Strategy Catalogue'))renderPage();pending=false;$('refresh').disabled=false;
}
async function loadCatalogue(){
 if(loadingCatalogue)return;loadingCatalogue=true;$('catalogue-refresh').disabled=true;
 try{catalogueData=await read('/api/catalogue');}catch(e){catalogueData=null;}
 loadingCatalogue=false;$('catalogue-refresh').disabled=false;renderOverviewChoices();if(usesCatalogue()&&!accountEditor)renderPage();
}
async function loadRisk(){if(loadingRisk)return;loadingRisk=true;try{riskData=await read('/api/risk');}catch(e){riskData=null;}loadingRisk=false;renderOverviewChoices();if(currentSub==='Risk Manager')renderPage();}
function usesCatalogue(){
 return ['Account Catalogue','Strategy Catalogue','Models'].includes(currentSub);
}
function loadCurrentSection(){
 if(currentPage==='Overview'){renderOverviewChoices();if($('overview-choice-box').open){loadCatalogue();loadRisk();}}
 $('catalogue-refresh').hidden=!usesCatalogue();
 renderPage();
 if(usesCatalogue())loadCatalogue();
 if(currentSub==='Account Catalogue')loadAccounts();
 if(currentSub==='Risk Manager')loadRisk();
 loadMonitoring(monitoringPages[currentSub||currentPage]);
 if(currentPage==='Services')loadMonitoring('events');
}
$('refresh').addEventListener('click',()=>{refresh();loadCurrentSection();if(currentPage==='Overview'){loadAccounts();loadChart();}});
$('catalogue-refresh').addEventListener('click',loadCurrentSection);
$('overview-choice-box').addEventListener('toggle',()=>{if($('overview-choice-box').open){renderOverviewChoices();loadCatalogue();loadRisk();}});

async function poll(){if(!document.hidden){await refresh();if(!accountEditor)await loadAccounts();await loadAccountControl();}setTimeout(poll,refreshSeconds*1000);}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){statusData=null;for(const role of ['personal','prop'])details(role,null);refresh();}});
/* V39 Overview presentation adapter; original API and other tabs remain intact. */
const overviewViews={personal:{count:31,offset:0,scale:1},prop:{count:31,offset:0,scale:1}};
let chartMode='single', overviewExposure=null, exposurePending=false;
const fmtPrice=v=>Number.isFinite(v)?v.toFixed(2):'—';
const roleColor=r=>r==='personal'?'#60a5fa':'#34d399';
const svgNS='http://www.w3.org/2000/svg';
function sv(tag,attrs={},label){const e=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(label!=null)e.textContent=label;return e;}
function chartsMini(){
 const box=$('chart-mini');if(!box)return;
 box.hidden=!$('chart-body').hidden;
 const mini=r=>{const a=verifiedRole(r)?statusData?.roles?.[r]?.account:null, p=chartData?.roles?.[r]?.items?.at(-1);const d=el('div');const title=el('strong',r.toUpperCase());title.style.color=roleColor(r);d.append(title,el('div','B '+money(a?.balance,a?.currency)),el('small','Close '+fmtPrice(p?.close)));return d;};
 const mid=el('div');mid.style.textAlign='center';mid.append(el('small','XAUUSD · M1'),el('b',chartMode==='dual'?'DUAL':$('chart-role').value.toUpperCase()));
 box.replaceChildren(mini('personal'),mid,mini('prop'));
}
function drawPlot(svg,r){
 const section=chartData?.roles?.[r], all=section?.items?.filter(b=>[b.open,b.high,b.low,b.close].every(Number.isFinite))||[],view=overviewViews[r];
 const w=Math.max(280,svg.clientWidth||640),h=Math.max(140,svg.clientHeight||230),right=w-62,bottom=h-23,top=10;
 svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.replaceChildren();
 if(!section?.available||!all.length){svg.append(sv('text',{x:w/2,y:h/2,'text-anchor':'middle',fill:'#78869b','font-size':11},chartPending?'Loading closed candles…':'Closed candles unavailable'));return;}
 view.offset=Math.min(Math.max(0,all.length-view.count),Math.round(view.offset));const end=all.length-view.offset,bars=all.slice(Math.max(0,end-view.count),end);
 const low=Math.min(...bars.map(b=>b.low)),high=Math.max(...bars.map(b=>b.high)),mid=(low+high)/2,span=Math.max(0.5,high-low)*1.17*view.scale,hi=mid+span/2;
 const y=v=>top+(hi-v)/span*(bottom-top),dx=(right-10)/bars.length;
 const clip='plotclip-'+r;const defs=sv('defs'),c=sv('clipPath',{id:clip});c.append(sv('rect',{x:0,y:top,width:right,height:bottom-top}));defs.append(c);svg.append(defs);
 for(let i=0;i<6;i++){const v=hi-span*i/5,yy=y(v);svg.append(sv('line',{x1:0,x2:right,y1:yy,y2:yy,stroke:'#252e3c'}),sv('text',{x:right+5,y:yy+3,fill:'#98a5b8','font-size':10},fmtPrice(v)));}
 const group=sv('g',{'clip-path':'url(#'+clip+')'});
 bars.forEach((b,i)=>{const x=5+(i+.5)*dx,col=b.close>=b.open?'#34d399':'#fb7185';group.append(sv('line',{x1:x,x2:x,y1:y(b.high),y2:y(b.low),stroke:col}),sv('rect',{x:x-dx*.29,y:Math.min(y(b.open),y(b.close)),width:Math.max(1,dx*.58),height:Math.max(1,Math.abs(y(b.open)-y(b.close))),fill:col}));});
 const last=bars.at(-1),yy=y(last.close);if(yy>=top&&yy<=bottom){group.append(sv('line',{x1:0,x2:right,y1:yy,y2:yy,stroke:roleColor(r),'stroke-dasharray':'4 4'}));}
 svg.append(group,sv('line',{x1:right,x2:right,y1:0,y2:bottom,stroke:'#354153'}));
 if(yy>=top&&yy<=bottom){svg.append(sv('rect',{x:right,y:yy-8,width:62,height:16,rx:2,fill:roleColor(r)}),sv('text',{x:right+4,y:yy+4,'font-size':10,fill:'#0c1017','font-weight':'bold'},fmtPrice(last.close)));}
 const ticks=[0,Math.floor((bars.length-1)/2),bars.length-1];for(const i of [...new Set(ticks)]){const d=new Date(bars[i].openTime);const t=Number.isFinite(d.getTime())?d.toISOString().slice(11,16):'—';svg.append(sv('text',{x:5+(i+.5)*dx,y:h-7,fill:'#78869b','font-size':10,'text-anchor':i===0?'start':i===bars.length-1?'end':'middle'},t));}
 svg.append(sv('rect',{x:right,y:0,width:62,height:bottom,fill:'transparent',style:'cursor:ns-resize'}));
}
let plotObserver=null;const plotHeights={};
renderChart=function(){
 const target=$('chart-content');if(!target)return;
 plotObserver?.disconnect();target.replaceChildren();target.classList.toggle('dual-chart',chartMode==='dual');
 const list=chartMode==='dual'?['personal','prop']:[$('chart-role').value||'personal'];
 for(const r of list){
  const outer=el('div',undefined,'chart-plot'),head=el('div',undefined,'chart-plot-head'),title=el('b',r.toUpperCase()+' · XAUUSD M1');title.style.color=roleColor(r);
  const last=chartData?.roles?.[r]?.items?.at(-1);const lastText=el('small',last?'Last closed '+fmtPrice(last.close):'No closed candle');
  head.append(title,lastText);const svg=sv('svg',{role:'img','aria-label':r.toUpperCase()+' sample candlestick chart'});
  outer.append(head,svg);const heightKey=chartMode+':'+r;if(plotHeights[heightKey])outer.style.height=plotHeights[heightKey]+'px';target.append(outer);
  let drag=null;const redraw=()=>drawPlot(svg,r);
  svg.addEventListener('wheel',e=>{e.preventDefault();const st=overviewViews[r];st.count=Math.max(7,Math.min(31,Math.round(st.count*(e.deltaY>0?1.2:.82))));redraw();},{passive:false});
  svg.addEventListener('pointerdown',e=>{if(e.button!==0)return;const rect=svg.getBoundingClientRect();const st=overviewViews[r];drag={x:e.clientX,y:e.clientY,offset:st.offset,scale:st.scale,axis:e.clientX-rect.left>rect.width-62};svg.setPointerCapture(e.pointerId);});
  svg.addEventListener('pointermove',e=>{if(!drag)return;const st=overviewViews[r];if(drag.axis)st.scale=Math.max(.15,Math.min(10,drag.scale*Math.exp((e.clientY-drag.y)/95)));else st.offset=Math.max(0,Math.min(31-st.count,Math.round(drag.offset+(e.clientX-drag.x)*st.count/Math.max(1,svg.clientWidth-62))));redraw();});
  for(const name of ['pointerup','pointercancel','lostpointercapture'])svg.addEventListener(name,()=>drag=null);
  svg.addEventListener('dblclick',()=>{overviewViews[r]={count:31,offset:0,scale:1};redraw();});
  if(!plotObserver)plotObserver=new ResizeObserver(entries=>{for(const entry of entries){const s=entry.target;drawPlot(s,s.dataset.role);if(s.parentElement?.offsetHeight>150)plotHeights[s.dataset.mode+':'+s.dataset.role]=s.parentElement.offsetHeight;}});svg.dataset.role=r;svg.dataset.mode=chartMode;plotObserver.observe(svg);redraw();
 }
 target.append(el('div','Wheel: zoom · Drag: pan · Price axis: scale · Double-click: reset · Closed candles from MT5 observer. UTC time.','chart-legend'));chartsMini();
};
for(const b of document.querySelectorAll('[data-chart-mode]'))b.onclick=()=>{chartMode=b.dataset.chartMode;for(const x of document.querySelectorAll('[data-chart-mode]'))x.setAttribute('aria-pressed',String(x===b));$('chart-role').disabled=chartMode==='dual';renderChart();};
$('chart-reset-view').onclick=()=>{for(const r of ['personal','prop'])overviewViews[r]={count:31,offset:0,scale:1};renderChart();};
$('chart-toggle').addEventListener('click',()=>{chartsMini();if(!$('chart-body').hidden)requestAnimationFrame(renderChart);});

const baseDetails=details;
details=function(r,data){baseDetails(r,data);const panel=$(r+'-runtime').querySelector('details');const a=data?.account;const summary=panel?.querySelector('summary');if(summary&&a){const name=el('span','Host runtime · '+(verifiedRole(r)?'Verified':'Unverified'));const balance=el('span',money(verifiedRole(r)?a.balance:null,a.currency)+' / '+money(verifiedRole(r)?a.equity:null,a.currency),'panel-summary');summary.replaceChildren(name,balance);}chartsMini();};
const sideFull={personal:false,prop:false};
let editorSide='personal',allocationView=false;
function launchEditor(action,account,role){editorSide=role;editor(action,account);}
function accountEditActions(a,role){
 const assigned=Object.values(accountConfig.slots).some(x=>x.number===a.number);
 const div=el('div',undefined,'managed-actions');
 div.append(button('Edit',()=>launchEditor('edit',a,role)),button('Remove',()=>{if(confirm('Retire this registered account?'))change({action:'remove',number:a.number,expected:expected(a)});},assigned||!!a.host_binding));
 return div;
}
function dragAccount(node,a){
 node.draggable=true;node.ondragstart=e=>{if(['BUTTON','INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)){e.preventDefault();return;}e.dataTransfer.setData('text/plain',a.number);e.dataTransfer.effectAllowed='move';};
}
function integratedAccount(a,role){
 const slots=Object.entries(accountConfig.slots).filter(([,v])=>v.number===a.number),full=sideFull[role];
 const node=el('article',undefined,full?'managed-card':'account-card');dragAccount(node,a);
 const top=el('div',undefined,'managed-card-top'),ident=el('div');ident.append(el('b',a.Name),el('small',a.Login+' · '+(a.kind==='internal'?'mt5-linux':'Broker')));top.append(ident,el('span',slots.length?'Assigned':'⠿ Available','account-tag'));node.append(top,el('div',money(a.kind==='internal'||(a.verified===true&&fresh(a.observed_unix))?a.balance:null,a.currency),'balance'));
 for(const [k,v] of slots)node.append(el('span',k.replaceAll(':',' · ').toUpperCase()+(v.locked?' · 🔒':' · Assigned'),'slot-chip'));
 if(a.host_binding)node.append(el('small','Retained binding · '+a.host_binding.toUpperCase()));
 node.append(accountEditActions(a,role));if(a.kind==='broker'&&!a.host_binding)node.append(button('Connect PERSONAL',()=>dropTerminalAccount('personal',a.number),jobBlocked()||slots.length>0),button('Connect PROP',()=>dropTerminalAccount('prop',a.number),jobBlocked()||slots.length>0));
 if(full)node.append(detailsBox(a.number,accountOpen,'Account details',[row('ID',a.number),row('Type',a.Type),row('Server',a.Server),row('Login',a.Login),row('Currency',a.currency),row('Balance source',a.balance_source),row('Verified',a.verified),row('Host binding',a.host_binding||'None')]));
 return node;
}
function terminalBalance(bound,role){
 return !roleJobBusy(role)&&bound.kind==='broker'&&bound.verified===true&&fresh(bound.observed_unix)&&verifiedRole(role)?bound.balance:null;
}
function sampleEngaged(){return false;}
renderSlots=function(){
 const palette=$('account-palette');palette.hidden=true;palette.replaceChildren();
 for(const role of ['personal','prop']){
  const target=$(role+'-terminal'),slotBox=$(role+'-slot'),cards=$(role+'-available'),view=$(role+'-view');
  view.textContent=sideFull[role]?'Full ▴':'Full ▾';view.setAttribute('aria-pressed',String(sideFull[role]));
  if(!accountConfig){
   const warning=note(accountIssue==='OWNER_ACCOUNT_PERMISSION_REQUIRED'?'Broker account permission required':accountIssue);warning.style.overflowWrap='anywhere';target.replaceChildren(warning);
   slotBox.hidden=true;
   const head=el('div',undefined,'integrated-card-head');
   head.append(el('b','Accounts'),button('+ Add Broker',()=>{},true));
   cards.replaceChildren(head,note(sharedManagement?'Account catalogue unavailable. Retry before registration.':'Sign in with the configured owner or explicitly delegated broker-account administrator.'),button('Retry account access',async()=>{await refresh();await loadAccounts();}));
   continue;
  }
  const phase=phases[currentProfile],slot=slotFor(phase,role),bound=accountConfig.accounts.find(x=>x.host_binding===role),occupied=previewTerminalState[role],protectedSlot=slotProtected(phase);
  const related=bound?Object.entries(accountConfig.slots).filter(([,v])=>v.number===bound.number):[],locked=related.some(([,v])=>v.locked);
  const lockEntry=slot&&slot.number===bound?.number?[currentProfile+':'+phase+':'+role,slot]:related[0],lockPhase=lockEntry?Number(lockEntry[0].split(':')[1]):phase,lockProtected=slotProtected(lockPhase);
  const box=el('section',undefined,'terminal-monitor'+(occupied?' occupied':' free')+(locked?' locked':''));
  const status=el('div',roleJobBusy(role)?'Account connection job · pending':verifiedRole(role)&&bound?.verified===true&&fresh(bound.observed_unix)?'● Connected · verified':terminalState(role)==='inactive'?'Terminal Stopped':'Terminal · unverified','terminal-status');status.title='Broker identity and runtime verified separately; no simulated connection';box.append(status);
  const screen=el('div',undefined,'terminal-screen');
  if(bound){
    const dock=el('article',undefined,'docked-account'+(dockFlash.has(role)?' snap-in':''));dockFlash.delete(role);
    const balance=terminalBalance(bound,role);
    dock.append(el('small',bound.Login+' · '+bound.Server),el('b',bound.Name),el('strong',money(balance,bound.currency)),el('small','Equity '+money(balance===null||balance!==statusData.roles[role].account.balance?null:statusData.roles[role].account.equity,bound.currency)));
    dock.draggable=true;dock.ondragstart=e=>{e.dataTransfer.setData('application/x-mt5-terminal-role',role);e.dataTransfer.setData('text/plain',bound.number);e.dataTransfer.effectAllowed='move';};
    screen.append(dock);
  }
  makeDropZone(screen,number=>dropTerminalAccount(role,number));box.append(screen);
  const controls=el('div',undefined,'terminal-actions');
  const release=button('Release',()=>submitAccountJob('terminal-release-job',role,bound.number),!bound||!occupied||locked||lockProtected||jobBlocked()||related.length>0);
  release.title=jobBlocked()?jobSummary()||'Account control unavailable':related.length?'Clear phase allocation first':'Guarded release retains registered account and binding; checks empty exposure';
  const lock=button(locked?'Unlock':'Lock',()=>{if(sampleEngaged()){message('Account cannot be changed while sample chain is active.');return;}accountAction(locked?'unlock':'lock',{profile:currentProfile,phase:lockPhase,side:role});},!occupied||!lockEntry||lockProtected||sampleEngaged());lock.title=locked?'Unlock assigned account':'Lock assigned phase account';lock.setAttribute('aria-pressed',String(locked));
  release.dataset.guardDisabled=String(!bound||!occupied||locked||lockProtected||jobBlocked()||related.length>0);lock.dataset.guardDisabled='true';controls.append(release,lock);box.append(controls);if(controlState?.job?.role===role||controlState?.available===false)box.append(note(jobSummary()));
  if(sideFull[role]){
    const full=el('div',undefined,'terminal-full');
    {const prior=target.querySelector('select[aria-label="Select account to connect"]')?.value;const sel=el('select');options(sel,[['','Select account'],...accountConfig.accounts.filter(x=>x.kind==='broker'&&(!x.host_binding||x.host_binding===role)).map(x=>[x.number,x.Name+' · '+x.Login])]);sel.setAttribute('aria-label','Select account to connect');const connect=button('Connect',()=>{if(sel.value)dropTerminalAccount(role,sel.value);},true);if(prior&&Array.from(sel.options).some(o=>o.value===prior))sel.value=prior;sel.onchange=()=>connect.disabled=!sel.value||jobBlocked();sel.onchange();full.append(sel,connect);}
    if(bound){full.append(row('Provider',bound.kind==='internal'?'mt5-linux':bound.Server),row('Balance source',bound.kind==='internal'?'Internal ledger':'Authenticated broker snapshot'),row('Phase slot',lockEntry?'Phase 0'+lockPhase:'Not allocated'),accountEditActions(bound,role));

      if(lockEntry&&!locked&&!lockProtected&&!sampleEngaged())full.append(button('Clear',()=>accountAction('clear',{profile:currentProfile,phase:lockPhase,side:role})));
    }
    box.append(full);
  }
  target.replaceChildren(box);slotBox.hidden=true;slotBox.replaceChildren();
  $(role+'-runtime').hidden=!sideFull[role];$(role+'-positions').hidden=!sideFull[role];
  cards.replaceChildren();const head=el('div',undefined,'integrated-card-head');head.append(el('b',role==='personal'?'Accounts':'Account tools'),button('+ Add Broker',()=>launchEditor('add',null,role),jobBusy()));cards.append(head);
  const free=accountConfig.accounts.filter(x=>!x.host_binding);
  // One card per free account; either card can dock into either permitted role.
  for(const [i,x] of free.entries())if(i%2===(role==='personal'?0:1))cards.append(integratedAccount(x,role));
  if(role==='prop')for(const x of accountConfig.pending_internal||[]){const pending=el('article',undefined,'account-card pending-card');pending.append(el('b','Created · '+x.Login),el('small',money(x.opening_balance,x.currency)+' · registration pending'),button('Register',()=>{launchEditor('add',null,role);const selects=accountEditor?.querySelectorAll('select');if(selects?.length>=2){selects[0].value='internal';selects[0].dispatchEvent(new Event('change'));selects[1].value=x.Login;}}));cards.append(pending);}
  if(accountEditor&&editorSide===role)cards.append(accountEditor);
 }
 renderSamplePlan();
};
for(const role of ['personal','prop'])$(role+'-view').onclick=()=>{sideFull[role]=!sideFull[role];renderSlots();};
function pickPlanView(allocated){allocationView=allocated;$('planned-view').setAttribute('aria-pressed',String(allocated));$('planned-view-cards').setAttribute('aria-pressed',String(!allocated));renderSamplePlan();}
$('planned-view').onclick=()=>pickPlanView(true);
$('planned-view-cards').onclick=()=>pickPlanView(false);
async function loadOverviewExposure(){
 if(exposurePending||currentPage!=='Overview')return;exposurePending=true;
 try{overviewExposure=await read('/api/monitor/exposure');}catch(e){overviewExposure=null;}
 finally{exposurePending=false;renderOverviewExposure();}
}
function renderOverviewExposure(){for(const r of ['personal','prop']){
 const panel=$(r+'-positions');if(!panel)continue;const data=overviewExposure?.roles?.[r],s=data?.positions;
 const status=el('span',s?.available?s.items.length+' position(s)':'Unavailable','panel-summary');const label=panel.querySelector('summary');label.replaceChildren(el('span','Positions & Orders'),status);
 const body=panel.querySelector('.position-body');body.replaceChildren();
 for(const kind of ['positions','orders']){const sec=data?.[kind];body.append(el('small',kind.toUpperCase()));if(!sec?.available||!sec.items?.length){body.append(el('p',sec?.available?'No records':'Snapshot unavailable','sample-note'));continue;}
 for(const item of sec.items){const dl=el('dl');for(const [k,v] of [['Ticket',item.ticket],['Symbol',item.symbol],['Direction',item.type===0?'BUY':item.type===1?'SELL':item.type],['Volume',item.volume],['Entry',item.price],['SL',item.sl],['TP',item.tp],['P/L',item.profit]])dl.append(el('dt',k),el('dd',show(v)));body.append(dl);}}
 body.append(el('small','Host snapshot · independent of selected slot'));
 }}
$('refresh').addEventListener('click',loadOverviewExposure);
document.querySelector('[data-tab="Overview"]').addEventListener('click',()=>{loadChart();loadOverviewExposure();requestAnimationFrame(renderChart);});

/* Session timeline: V39 design, explicit fictional session/news and local-only settings. */
const sampleNews=[{time:570,title:'PMI',impact:'Medium'},{time:810,title:'CPI',impact:'High'},{time:900,title:'Confidence',impact:'Low'},{time:960,title:'Urgent statement',impact:'Immediate'}];
const sessionLanes=[['London',690,1230,'#dbeafe'],['New York',990,90,'#c4b5fd'],['Tokyo',210,750,'#93c5fd'],['China',270,750,'#fcd34d']];
let sessionView='minimal',newsFilter='All',selectedNews=null;
const viewConfig={standard:false,minimal:false,news:true},newsDetailOpen=new Set();
let newsTimelineOpen=false;
const impactColors={Low:'#fbbf24',Medium:'#fb923c',High:'#fb7185',Immediate:'#c4b5fd'};
const impactEnabled=impact=>document.querySelector('[data-hold-impact="'+impact+'"]')?.checked===true;
const newsVisible=n=>newsFilter==='All'||n.impact===newsFilter;
const holdWindow=(n,before,after)=>[modMinute(n.time-before),modMinute(n.time+after)];
const sampleRestrict=[];const minfmt=n=>String(Math.floor(((n%1440+1440)%1440)/60)).padStart(2,'0')+':'+String(((n%1440+1440)%1440)%60).padStart(2,'0');
const minuteVal=id=>{const [h,m]=$(id).value.split(':').map(Number);return Number.isFinite(h)&&Number.isFinite(m)?h*60+m:0;};
const inRange=(m,a,b)=>a===b?false:a<b?m>=a&&m<b:m>=a||m<b;
const liveMinute=()=>{const parts=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Tehran',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date()).map(x=>[x.type,x.value]));return Number(parts.hour)*60+Number(parts.minute)+Number(parts.second)/60;};
const sampleNow=()=>$('ts-clock-mode').value==='live'?Math.floor(liveMinute()):minuteVal('ts-test');
const modMinute=m=>(m%1440+1440)%1440;
function sessionRender(){
 const m=sampleNow(),a=minuteVal('ts-start'),b=minuteVal('ts-end'),before=Math.min(180,Math.max(0,Number($('ts-before').value)||0)),after=Math.min(180,Math.max(0,Number($('ts-after').value)||0));
 const range=n=>holdWindow(n,before,after);
 const activeNews=sampleNews.filter(n=>impactEnabled(n.impact)&&inRange(m,...range(n)));
 const manualHold=sampleRestrict.some(x=>inRange(m,x.a,x.b)),within=inRange(m,a,b);
 const allowed=within&&!manualHold&&!activeNews.length;
 const stamp=$('ts-preview-status');stamp.textContent=allowed?'● SAMPLE: ALLOWED':'● SAMPLE: STANDBY';stamp.style.color=allowed?'#34d399':'#fb7185';
 $('ts-local-clock').textContent=minfmt(m)+' Tehran · '+($('ts-clock-mode').value==='live'?'Live':'Test');$('ts-server-clock').textContent=minfmt(m+Number($('ts-offset').value||0)-210)+' Server · sample';
 const track=$('ts-track');track.replaceChildren();track.append(el('div',undefined,'ts-news-lane'));
 const add=(start,end,cls,style={},label='')=>{for(const [x,y] of (start===end?[]:start<end?[[start,end]]:[[start,1440],[0,end]])){const d=el('div',label,cls);Object.assign(d.style,{left:(x/14.4)+'%',width:((y-x)/14.4)+'%',...style});track.append(d);}};
 for(let i=0;i<13;i++){const e=el('span',undefined,'ts-gridline');e.style.left=i*100/12+'%';track.append(e);}
 if(sessionView==='standard')sessionLanes.forEach(([n,x,y,c],i)=>add(x,y,'ts-lane',{top:3+i*15+'px',background:c},n+' '+minfmt(x)+'–'+minfmt(y)));
 else{
  // Disjoint intervals in one shared band; segment text lists simultaneous sessions.
  const breaks=[0,...sessionLanes.flatMap(x=>[x[1],x[2]]),1440].sort((a,b)=>a-b).filter((x,i,arr)=>!i||x!==arr[i-1]);
  const codes={'London':'LD','New York':'NY','Tokyo':'TK','China':'CN'};
  for(let i=0;i<breaks.length-1;i++){const x=breaks[i],y=breaks[i+1],active=sessionLanes.filter(j=>inRange((x+y)/2,j[1],j[2]));
    const seg=el('div',undefined,'ts-compact-segment'+(!active.length?' empty':''));seg.style.left=x/14.4+'%';seg.style.width=(y-x)/14.4+'%';
    if(active.length)seg.style.background=active.length===1?active[0][3]:'linear-gradient(90deg,'+active.map((j,k)=>j[3]+' '+(k*100/active.length)+'% '+((k+1)*100/active.length)+'%').join(',')+')';
    seg.append(el('span',active.length?active.map(j=>codes[j[0]]).join('·'):'—'));seg.title=minfmt(x)+'–'+(y===1440?'24:00':minfmt(y))+' · '+(active.map(j=>j[0]).join(', ')||'No session');track.append(seg);}
 }
 add(a,b,'ts-allowed');sampleRestrict.forEach((x,i)=>{add(x.a,x.b,'ts-manual');for(const k of ['a','b']){const handle=el('span',undefined,'ts-handle');handle.dataset.i=i;handle.dataset.k=k;handle.style.left=x[k]/14.4+'%';handle.title='Drag restriction '+(k==='a'?'start':'end')+' '+minfmt(x[k]);track.append(handle);}});sampleNews.filter(n=>impactEnabled(n.impact)).forEach(n=>add(...range(n),'ts-blocked'));
 for(const n of sampleNews.filter(newsVisible)){const mark=el('button','◆','ts-news');mark.type='button';mark.style.left=n.time/14.4+'%';mark.style.color=sessionView==='standard'?(n.impact==='High'?'#ff8b9b':n.impact==='Medium'?'#fbbf24':'#a3b3c8'):impactColors[n.impact];mark.title=n.title+' · '+n.impact+' · '+minfmt(n.time)+' Tehran · fictional';mark.append(el('time',minfmt(n.time)));mark.onclick=()=>{selectedNews=n;$('ts-news-detail').textContent=mark.title;if(sessionView==='news'){newsDetailOpen.add(n.title);renderNewsList();}};track.append(mark);}
 const cursor=el('span',undefined,'ts-now');cursor.style.left=($('ts-clock-mode').value==='live'?liveMinute():m)/14.4+'%';track.append(cursor);
 renderNewsState(m,allowed,activeNews,manualHold,within,before,after);
 if(sessionView==='news')renderNewsList();
}
function sessionEdits(){const dest=$('ts-edits');dest.replaceChildren();sampleRestrict.forEach((x,i)=>{const line=el('div',undefined,'ts-edit-row');const a=el('input'),b=el('input');a.type=b.type='time';a.value=minfmt(x.a);b.value=minfmt(x.b);a.setAttribute('aria-label','Restriction start');b.setAttribute('aria-label','Restriction end');a.onchange=()=>{const [h,m]=a.value.split(':').map(Number);if(Number.isFinite(h)){x.a=h*60+m;sessionRender();}};b.onchange=()=>{const [h,m]=b.value.split(':').map(Number);if(Number.isFinite(h)){x.b=h*60+m;sessionRender();}};line.append(el('span','Manual '+(i+1)),a,b,button('Remove',()=>{sampleRestrict.splice(i,1);sessionEdits();sessionRender();}));dest.append(line);});}
$('ts-hours').replaceChildren(...Array.from({length:13},(_,i)=>el('span',String(i*2).padStart(2,'0')+':00')));
for(const id of ['ts-clock-mode','ts-test','ts-offset','ts-before','ts-after','ts-start','ts-end'])$(id).addEventListener('change',sessionRender);
$('ts-settings').onclick=()=>{$('ts-config').hidden=!$('ts-config').hidden;viewConfig[sessionView]=!$('ts-config').hidden;};
$('ts-add').onclick=()=>{sampleRestrict.push({a:sampleNow(),b:modMinute(sampleNow()+120)});$('ts-config').hidden=false;viewConfig[sessionView]=true;$('ts-manual-settings').open=true;sessionEdits();sessionRender();};
$('ts-default').onclick=()=>{$('ts-start').value='11:30';$('ts-end').value='01:30';$('ts-before').value='10';$('ts-after').value='15';$('ts-offset').value='120';sampleRestrict.length=0;for(const c of document.querySelectorAll('[data-hold-impact]'))c.checked=c.dataset.holdImpact==='High';newsFilter='All';updateNewsFilter();sessionEdits();sessionRender();};
let restrictionDrag=null;const track=$('ts-track');
track.addEventListener('pointerdown',e=>{if(!e.target.matches('.ts-handle'))return;restrictionDrag={i:Number(e.target.dataset.i),k:e.target.dataset.k};track.setPointerCapture(e.pointerId);e.preventDefault();});
track.addEventListener('pointermove',e=>{if(!restrictionDrag)return;const rect=track.getBoundingClientRect();const value=Math.round((e.clientX-rect.left)/rect.width*1440/5)*5;sampleRestrict[restrictionDrag.i][restrictionDrag.k]=Math.max(0,Math.min(1439,value));sessionRender();});
for(const event of ['pointerup','pointercancel','lostpointercapture'])track.addEventListener(event,()=>{if(restrictionDrag){restrictionDrag=null;sessionEdits();}});

function renderNewsState(m,allowed,activeNews,manualHold,within,before,after){
 const state=$('ts-news-hold'),card=$('ts-news-hold-card');
 state.textContent=allowed?'ALLOWED':'HOLD';state.style.color=allowed?'#34d399':'#fb7185';card.classList.toggle('is-hold',!allowed);
 const reasons=[];if(activeNews.length)reasons.push(activeNews.map(n=>n.title+' '+minfmt(modMinute(n.time-before))+'–'+minfmt(modMinute(n.time+after))).join(' · '));if(manualHold)reasons.push('Manual restriction');if(!within)reasons.push('Outside allowed window');
 $('ts-news-reason').textContent=allowed?'No active sample restriction':reasons.join(' · ')+' · No sample entries';
 const events=sampleNews.filter(newsVisible).map(n=>({n,wait:modMinute(n.time-m)})).sort((a,b)=>a.wait-b.wait);
 const next=events[0];$('ts-next-time').textContent=next?minfmt(next.n.time):'—';
 $('ts-next-name').textContent=next?next.n.title+' · '+next.n.impact+(next.wait===0?' · Now':next.n.time<m?' · next sample day':' · in '+next.wait+' min'):'No matching news';
}
function renderNewsList(){
 const dest=$('ts-news-list'),before=Math.min(180,Math.max(0,Number($('ts-before').value)||0)),after=Math.min(180,Math.max(0,Number($('ts-after').value)||0));
 const events=sampleNews.filter(newsVisible);
 dest.replaceChildren();
 if(!events.length){dest.append(el('small','No matching sample events.'));return;}
 for(const n of events){
  const enabled=impactEnabled(n.impact),[a,b]=holdWindow(n,before,after),active=enabled&&inRange(sampleNow(),a,b);
  const event=el('details',undefined,'ts-event');event.style.setProperty('--impact',impactColors[n.impact]);event.open=newsDetailOpen.has(n.title);
  const summary=el('summary');summary.append(el('span',minfmt(n.time),'ts-event-time'),el('span',n.title,'ts-event-name'),el('span','◆ '+n.impact+(active?' · HOLD':''),'ts-impact'));
  const info=el('div',undefined,'ts-event-details');
  info.append(el('span',enabled?'Hold window: '+minfmt(a)+' – '+minfmt(b)+' Tehran ('+before+' min before / '+after+' min after)':'Hold rule not enabled for this impact.'));
  info.append(el('span',active?'Status: HOLD ACTIVE':enabled?'Status: configured · outside active window':'Status: display only'));
  info.append(el('span','Fictional economic event · not a live feed'));
  event.append(summary,info);event.addEventListener('toggle',()=>{if(event.open)newsDetailOpen.add(n.title);else newsDetailOpen.delete(n.title);});dest.append(event);
 }
}
function updateNewsFilter(){for(const b of document.querySelectorAll('[data-news-filter]'))b.setAttribute('aria-pressed',String(b.dataset.newsFilter===newsFilter));}
for(const btn of document.querySelectorAll('[data-news-filter]'))btn.onclick=()=>{newsFilter=btn.dataset.newsFilter;updateNewsFilter();sessionRender();};
for(const box of document.querySelectorAll('[data-hold-impact]'))box.addEventListener('change',sessionRender);
function moveNewsFilters(){const controls=$('ts-news-filter-controls');if(sessionView==='news')$('ts-news-calendar').insertBefore(controls,$('ts-news-list'));else $('ts-filter-settings-slot').append(controls);}
function selectSessionView(name){
 if(name===sessionView)return;
 viewConfig[sessionView]=!$('ts-config').hidden;
 if(sessionView==='news')newsTimelineOpen=$('ts-timeline-wrap').open;
 sessionView=name;$('sessions37').dataset.view=name;
 for(const btn of document.querySelectorAll('[data-session-view]'))btn.setAttribute('aria-pressed',String(btn.dataset.sessionView===name));
 $('ts-news-view').hidden=name!=='news';
 $('ts-compact-key').hidden=name==='standard';
 $('ts-timeline-wrap').open=name==='news'?newsTimelineOpen:true;
 $('ts-config').hidden=!viewConfig[name];
 moveNewsFilters();
 sessionRender();
}
for(const btn of document.querySelectorAll('[data-session-view]'))btn.onclick=()=>selectSessionView(btn.dataset.sessionView);
moveNewsFilters();document.querySelector('.ts-info-left').append($('ts-compact-key'));$('ts-compact-key').hidden=false;
sessionRender();
let lastLiveMinute=-1;
setInterval(()=>{if($('ts-clock-mode').value!=='live')return;const m=liveMinute(),cursor=$('ts-track').querySelector('.ts-now');if(cursor)cursor.style.left=m/14.4+'%';if(Math.floor(m)!==lastLiveMinute&&!restrictionDrag){lastLiveMinute=Math.floor(m);sessionRender();}},1000);
$('ts-test').addEventListener('change',()=>{$('ts-clock-mode').value='test';sessionRender();});
function helpOpen(open){$('ts-help-panel').hidden=!open;$('ts-help-toggle').setAttribute('aria-expanded',String(open));if(open&&$('ts-body').hidden)$('ts-toggle').click();}
$('ts-help-toggle').onclick=()=>helpOpen($('ts-help-panel').hidden);
$('ts-help-close').onclick=()=>helpOpen(false);
$('help-timeline').onclick=()=>selectSessionView('minimal');
for(const b of document.querySelectorAll('[data-help-filter]'))b.onclick=()=>{selectSessionView('news');newsFilter=b.dataset.helpFilter;updateNewsFilter();sessionRender();};
$('help-hold').onclick=()=>{selectSessionView('news');$('ts-clock-mode').value='test';$('ts-test').value='13:30';$('ts-before').value='60';$('ts-after').value='60';document.querySelector('[data-hold-impact="High"]').checked=true;newsFilter='High';updateNewsFilter();$('ts-config').hidden=false;$('ts-news-settings').open=true;sessionRender();};
$('help-restrictions').onclick=()=>{$('ts-config').hidden=false;$('ts-manual-settings').open=true;};
$('help-live').onclick=()=>{$('ts-clock-mode').value='live';sessionRender();};

/* Planned trade visual flow: sample walkthrough per profile/phase, not a ledger or engine. */
const sampleActive={yellow:null,blue:null};const samplePlans=new Map(),sampleGroups=[[0,1],[2,3],[4]];
const sampleState=(phase=phases[currentProfile])=>{const key=currentProfile+':'+phase;if(!samplePlans.has(key))samplePlans.set(key,{step:-1,done:0,exited:false,open:new Set(),result:null,continuation:false,waiting:false,ledger:null,reason:null});return samplePlans.get(key);};
function sampleSlot(r,phase=phases[currentProfile]){const ref=accountConfig?.slots?.[currentProfile+':'+phase+':'+r];return {slot:ref,account:accountConfig?.accounts?.find(x=>x.number===ref?.number)};}
function phaseReady(phase){return false && ['personal','prop'].every(r=>{const {slot,account}=sampleSlot(r,phase);return slot?.locked&&account?.host_binding===r&&previewTerminalState[r];});}
const cents=n=>Math.round(Number(n)*100),roundCash=n=>Math.round(n),numCash=n=>n/100;
function sampleBalances(phase){
 const out={};for(const r of ['prop','personal']){const a=sampleSlot(r,phase).account;if(!a||!Number.isFinite(a.balance)||a.balance<=0||!a.currency)return null;out[r]={start:cents(a.balance),balance:cents(a.balance),currency:a.currency,identity:a.Login};}
 return out;
}
function phaseLedger(phase,carry=null){
 const sides=carry?Object.fromEntries(['prop','personal'].map(r=>[r,{start:carry.sides[r].balance,balance:carry.sides[r].balance,currency:carry.sides[r].currency,identity:carry.sides[r].identity}])):sampleBalances(phase);
 const policy=accountConfig?.phase_policy?.[String(phase)];if(!sides||!policy||sides.prop.currency!==sides.personal.currency||Object.values(sides).some(x=>x.balance<=0))return null;
 return {sides,policy:{...policy},closed:[],day:-1,dayPnl:0,losses:0,target:roundCash(sides.prop.start*(1+Number(policy.target_percent)/100)),carry:!!carry};
}
function resetSample(st){st.step=-1;st.done=0;st.exited=false;st.result=null;st.continuation=false;st.waiting=false;st.ledger=null;st.reason=null;st.open.clear();}
function showSamplePhase(phase){phases[currentProfile]=phase;updateView();}
function sampleDay(n){return Math.floor(n/2);}
function sampleQuote(l,n){
 const p=l.policy,base=l.sides.prop.start,balance=l.sides.prop.balance,daily=sampleDay(n)===l.day?l.dayPnl:0,phasePnl=balance-base;
 const budget=Math.floor(Math.min(base,balance)*Number(p.trade_risk_percent)/100),baseline=Math.floor(base*Number(p.trade_risk_percent)/100);
 if(budget<=0||baseline<=0)return null;
 // Explicit fictional 1.000-lot baseline + 0.001 volume grid; mirrors phase_policy resizing.
 const propVolume=Math.floor(Math.min(1,budget/baseline)*1000)/1000,personalBaseline=Number(p.personal_ratio_percent)/100,personalVolume=Math.floor(personalBaseline*propVolume*1000)/1000;
 const stop=Math.ceil(baseline*propVolume),take=Math.max(0,l.target-balance);
 if(propVolume<.001||personalVolume<.001||stop>budget||daily-stop< -base*Number(p.daily_loss_percent)/100||phasePnl-stop< -base*Number(p.total_loss_percent)/100||!take)return null;
 const ratio=personalVolume/propVolume;return {stop,take,ratio,propVolume,personalVolume,guard:roundCash(take*ratio)+cents(p.guard_margin)};
}
function evaluateLedger(l){
 const p=l.policy,b=l.sides.prop.start,pnl=l.sides.prop.balance-b;
 if(l.sides.personal.balance<=0)return ['fail','PERSONAL_EXHAUSTED'];
 if(l.sides.prop.balance<=0||pnl<=-b*Number(p.total_loss_percent)/100)return ['fail','TOTAL_LOSS_LIMIT'];
 if(l.dayPnl<=-b*Number(p.daily_loss_percent)/100)return ['fail','DAILY_LOSS_LIMIT'];
 if(l.sides.prop.balance>=l.target)return ['pass','TARGET_REACHED'];
 if(l.closed.length>=Number(p.profiles?.['five-pairs']?.max_pairs??5))return ['fail','PAIR_LIMIT'];
 if(l.losses>=Number(p.daily_max_losses))return ['day_limit','DAILY_LOSS_COUNT'];return ['active',null];
}
function openSample(st,phase){
 if(!st.ledger)return false;
 const l=st.ledger,n=st.done,day=sampleDay(n);
 if(day!==l.day){l.day=day;l.dayPnl=0;l.losses=0;}
 const q=sampleQuote(l,n);
 if(!q){st.waiting=false;st.step=-1;st.result='fail';st.reason='SAMPLE_RISK_BLOCKED';return false;}
 st.step=n;st.waiting=false;return true;
}
function settleSample(st,phase,adverse=false){
 if(st.step<0||!st.ledger)return;
 const l=st.ledger,n=st.step,q=sampleQuote(l,n);
 if(!q){st.result='fail';st.reason='SAMPLE_RISK_BLOCKED';st.step=-1;return;}
 // Deterministic closed-pair observation; each leg has its own commission, no broker prices.
 const propFee=Math.max(1,roundCash(q.stop*.002)),personalFee=Math.max(1,roundCash(propFee*q.ratio));
 const fraction=[0,.45,.55,.7,1][n]??1;
 // The adverse case models an explicit simulated gap beyond the stop, never a new sizing rule.
 let gross=adverse?-Math.max(q.stop,Math.ceil(l.dayPnl+l.sides.prop.start*Number(l.policy.daily_loss_percent)/100)+100):n===0?-q.stop:roundCash(q.take*fraction)+(n===4?propFee:0);
 let personalGross=roundCash(-gross*q.ratio);if(personalGross<0)personalGross=Math.max(personalGross,-q.guard);
 const legs={prop:{gross,commission:-propFee,swap:0},personal:{gross:personalGross,commission:-personalFee,swap:0}};
 for(const r of ['prop','personal']){const leg=legs[r];leg.net=leg.gross+leg.commission+leg.swap;l.sides[r].balance+=leg.net;leg.balance=l.sides[r].balance;}
 l.dayPnl+=legs.prop.net;l.losses+=legs.prop.net<0?1:0;l.closed.push({number:n+1,day:l.day+1,legs,quote:q,adverse});
 st.done=l.closed.length;st.step=-1;
 const [result,reason]=evaluateLedger(l);st.reason=reason;
 if(result==='pass'||result==='fail'){st.result=result;st.waiting=false;}
 else{st.waiting=true;if(result==='day_limit'&&sampleDay(st.done)===l.day){st.waiting=false;st.result='fail';st.reason='DAY_LIMIT_REQUIRES_NEXT_DAY';}}
}
function advanceSample(phase){
 const current=sampleState(phase);if(current.result!=='pass'||phase>=3||!current.ledger)return;
 if(!['personal','prop'].every(r=>{const a=accountConfig?.accounts?.find(x=>x.Login===current.ledger.sides[r].identity);return a?.host_binding===r&&previewTerminalState[r]&&Object.values(accountConfig.slots).some(v=>v.number===a.number&&v.locked);})){message('Both original terminal accounts must remain docked and locked before next phase.');return;}
 const next=sampleState(phase+1);resetSample(next);next.continuation=true;next.ledger=phaseLedger(phase+1,current.ledger);if(!next.ledger){message('Sample carry-forward unavailable.');return;}openSample(next,phase+1);sampleActive[currentProfile]=phase+1;showSamplePhase(phase+1);
}
function restartSample(){for(const phase of [1,2,3])resetSample(sampleState(phase));const st=sampleState(1);st.ledger=phaseLedger(1);if(st.ledger&&phaseReady(1))openSample(st,1);sampleActive[currentProfile]=1;showSamplePhase(1);}
function shownFinance(phase,st){if(st.ledger)return st.ledger;const sides=sampleBalances(phase);return sides?{sides,closed:[],carry:false,target:null}:null;}
function financeSummary(phase,st,forecast=false){
 const box=el('section',undefined,'phase-finance'),data=forecast?st.ledger:shownFinance(phase,st);box.setAttribute('aria-label',forecast?'Forecast balances':'Recorded sample balances');
 const grid=el('div',undefined,'phase-finance-grid');
 for(const r of ['personal','prop']){
  const a=sampleSlot(r,phase).account,side=data?.sides[r]??(!forecast&&a&&Number.isFinite(a.balance)?{start:cents(a.balance),balance:cents(a.balance),currency:a.currency}:null);
  const panel=el('div',undefined,'finance-role'),title=el('strong',r.toUpperCase());panel.classList.add(r);panel.setAttribute('aria-label',r.toUpperCase());
  const pnl=side?side.balance-side.start:null;
  for(const [name,value,cls] of [['Initial',side?money(numCash(side.start),side.currency):'—',''],['Balance',side?money(numCash(side.balance),side.currency):'—',''],['Closed P/L',side&&data?.closed?.length?(pnl>0?'+':'')+money(numCash(pnl),side.currency):'—',pnl>0?'pnl-positive':pnl<0?'pnl-negative':'']]){
   const line=el('div',undefined,'finance-row');line.append(el('small',name),el('b',value,cls));panel.append(line);
  }
  grid.append(panel);
 }
 box.append(grid);
 return box;
}
/* Reference replay — independent of recorded sample outcome and mock account catalogue.
 * Seed uses the captured START of the chain. For later phases, a completed
 * reference replay is carried forward, never the recorded phase close balance.
 * The scenario is the existing five-pair fictional path, not a promise of profit. */
const copyReference=x=>JSON.parse(JSON.stringify(x));
function emptyReference(ledger){return {step:-1,done:0,waiting:false,exited:false,result:null,reason:null,ledger,open:new Set()};}
function seedFromRecordedStart(phase){
 const recorded=sampleState(phase).ledger;
 if(recorded){
  const l=copyReference(recorded);
  for(const role of ['prop','personal'])l.sides[role].balance=l.sides[role].start;
  l.closed=[];l.day=-1;l.dayPnl=0;l.losses=0;l.target=roundCash(l.sides.prop.start*(1+Number(l.policy.target_percent)/100));
  return l;
 }
 return phaseLedger(phase);
}
function replayReference(seed,phase,count,open=false){
 const r=emptyReference(seed?copyReference(seed):null);
 if(!r.ledger)return r;
 const cap=Math.min(5,Math.max(0,count));
 for(let i=0;i<cap&&!r.result;i++){if(!openSample(r,phase))break;settleSample(r,phase);}
 if(open&&!r.result&&r.done<5)openSample(r,phase);
 return r;
}
function referenceSeed(phase){
 // If a chain-start snapshot exists, keep forecast carry-forward independent
 // even when a recorded phase settles at a different balance or fails.
 let seed=seedFromRecordedStart(1),source='Phase 01 locked opening balances';
 if(seed){
  for(let n=1;n<phase;n++){
   const forecast=replayReference(seed,n,5);
   if(forecast.result!=='pass')return {seed:null,source:'Forecast stopped in Phase 0'+n+': '+(forecast.reason||'target not reached')};
   seed=phaseLedger(n+1,forecast.ledger);
   if(!seed)return {seed:null,source:'Forecast carry-forward unavailable'};
  }
  return {seed,source:phase===1?source:'Independent forecast carried from Phase 0'+(phase-1)+' · anchored to Phase 01 initial'};
 }
 // A standalone explicitly locked phase remains useful without inventing phase 1 balances.
 seed=seedFromRecordedStart(phase);
 return {seed,source:seed?'Phase 0'+phase+' locked opening balances · standalone reference':'Lock both accounts with known same-currency balances to seed reference.'};
}
function referenceFor(phase,recorded){
 const seedInfo=referenceSeed(phase);
 const run=replayReference(seedInfo.seed,phase,recorded.done,recorded.step>=0);
 return {run,source:seedInfo.source};
}
function referenceColumn(phase,recorded){
 const ref=referenceFor(phase,recorded),run=ref.run;
 const col=el('section',undefined,'phase-column expanded simulator-column');
 col.setAttribute('aria-label','Simulator for Phase 0'+phase);
 const header=el('div',undefined,'phase-column-header');header.append(el('span','Simulator'),el('small','P0'+phase));header.title=ref.source+' · Automatic plan-only reference; independent financial data.';col.append(header,phaseIdentities(phase,run,true));
 const body=el('div',undefined,'phase-column-body');
 for(const [i,g] of sampleGroups.entries()){
  const group=el('section',undefined,'day-group day-'+(i+1));group.append(el('div','DAY '+(i+1),'day-label'));
  for(const n of g){group.append(alignedTrade(phase,run,n,true,true,recorded));}
  body.append(group);
 }
 col.append(body,financeSummary(phase,run,true));return col;
}
const tradeId=(phase,n)=>String(phase*100+n+1);
function rowOpening(phase,st,role,n,forecast=false){
 const l=forecast?st.ledger:shownFinance(phase,st),side=l?.sides?.[role];
 if(!side){const a=!forecast&&sampleSlot(role,phase).account;return n===0&&a&&Number.isFinite(a.balance)?{value:cents(a.balance),currency:a.currency}:null;}
 const closed=st.ledger?.closed||[],leg=closed.find(x=>x.number===n+1)?.legs[role];
 if(leg)return {value:leg.balance-leg.net,currency:side.currency};
 if(n===0)return {value:side.start,currency:side.currency};
 const prev=closed.find(x=>x.number===n)?.legs[role];
 if(prev&&(!st.result||st.step===n))return {value:prev.balance,currency:side.currency};
 return null;
}
function phaseIdentities(phase,st,forecast=false){
 const line=el('div',undefined,'phase-identities');
 for(const role of ['personal','prop']){
  const {slot,account}=sampleSlot(role,phase),side=st.ledger?.sides?.[role],locked=slot?.locked||!!(side&&st.ledger?.carry);
  const box=el('div',undefined,'phase-identity '+role+(locked?' locked':''));
  box.append(el('small',role.toUpperCase()),el('b',forecast?(side?.identity||'—'):(side?.identity||account?.Login||'—')));
  box.title=role.toUpperCase()+' · '+(locked?'Locked':account?'Assigned':'Available')+(forecast?' · Strategy reference':'');line.append(box);
 }
 return line;
}
function allocationTrade(phase,st,n,forecast=false,active=st.step){
 const line=el('div',undefined,'phase-trade-row allocation-integrated'+(active===n?' current':'')+(n<st.done?' settled':''));
 for(const role of ['personal','prop']){
  if(role==='prop')line.append(el('div',tradeId(phase,n),'trade-number'));
  const {slot,account}=sampleSlot(role,phase),side=st.ledger?.sides?.[role],assigned=forecast?!!side:!!account||!!side,locked=slot?.locked||!!(side&&st.ledger?.carry);
  const z=el('div',undefined,'phase-slot-zone '+role+(assigned?' assigned':'')+(locked?' locked':''));
  const opening=rowOpening(phase,st,role,n,forecast);
  const identity=forecast?side?.identity:(account?.Name||side?.identity);
  if(identity)z.append(el('small',identity,'allocated-identity'));
  z.append(el('span',opening?money(numCash(opening.value),opening.currency):'—','row-opening'));
  z.title=role.toUpperCase()+' · '+(locked?'Locked':assigned?'Assigned':'Available')+' · '+(opening?'Opening balance':'No opening balance yet');
  if(!forecast&&accountConfig){z.ondragover=e=>{if(!slot?.locked&&!slotProtected(phase)&&e.dataTransfer.types.includes('application/x-mt5-terminal-role')){e.preventDefault();z.classList.add('drop-active');}};z.ondragleave=()=>z.classList.remove('drop-active');z.ondrop=e=>{e.preventDefault();e.stopPropagation();z.classList.remove('drop-active');const source=e.dataTransfer.getData('application/x-mt5-terminal-role'),num=e.dataTransfer.getData('text/plain');if(source===role&&previewTerminalState[role]&&accountConfig.accounts.some(a=>a.number===num&&a.host_binding===role))dropPhaseAccount(phase,role,num);else allocationMessage('Drop matching occupied terminal.');};}
  line.append(z);
 }
 return line;
}
function alignedTrade(phase,st,n,forecast,expanded,recorded=st){
 if(allocationView){const line=allocationTrade(phase,st,n,forecast,recorded.step);if(!expanded&&!forecast)line.onclick=()=>showSamplePhase(phase);return line;}
 const d=el('details',undefined,'trade synced-trade standalone-trade-card'+(recorded.step===n?' active':'')+(n<st.done?' completed':''));
 const summary=el('summary'),header=el('span',undefined,'standalone-trade-head');
 const state=recorded.step===n?'Active':n<st.done?'Closed':'Planned';
 const mark=el('span',state==='Active'?'●':state==='Closed'?'✓':'○','standalone-status '+state.toLowerCase());
 mark.title=state;header.append(el('span','Trade '+tradeId(phase,n),'standalone-id'),mark,el('small',state,'standalone-state'),el('span','▾','standalone-arrow'));
 summary.append(header);
 // The card view has its own single card header and financial strip, not allocation drop boxes.
 const balances=el('span',undefined,'standalone-balances');
 for(const r of ['personal','prop']){const opening=rowOpening(phase,st,r,n,forecast);const span=el('span',opening?money(numCash(opening.value),opening.currency):'—','card-balance '+r);span.title=r.toUpperCase()+' opening balance';balances.append(span);}
 summary.append(balances);summary.title='Trade '+tradeId(phase,n)+' · '+state;d.append(summary);
 // Opening details applies to the selected phase and read-only simulator as a single shared row.
 d.open=expanded&&recorded.open.has(n);
 summary.onclick=e=>{e.preventDefault();if(!expanded&&!forecast){showSamplePhase(phase);return;}if(recorded.open.has(n))recorded.open.delete(n);else recorded.open.add(n);renderSamplePlan();};
 const grid=el('div',undefined,'execution grid');
 for(const r of ['personal','prop']){
  const box=el('div',undefined,'side '+r),fin=(forecast?st.ledger:shownFinance(phase,st))?.sides?.[r],closed=st.ledger?.closed.find(x=>x.number===n+1),leg=closed?.legs[r],q=closed?.quote??(st.step===n&&st.ledger?sampleQuote(st.ledger,n):null),opening=rowOpening(phase,st,r,n,forecast);
  const add=(name,value)=>{const x=el('div',undefined,'aligned-metric');x.append(el('small',name),el('b',fin&&value!=null?money(numCash(value),fin.currency):'—'));box.append(x);};
  add('Initial',opening?.value);add('Balance',leg?.balance??opening?.value);add('Closed P/L',leg?.net);
  if(q){add('SL',r==='prop'?q.stop:q.guard);add('TP',r==='prop'?q.take:roundCash(q.stop*q.ratio));}
  if(leg){add('Gross',leg.gross);add('Commission',leg.commission);add('Swap',leg.swap);}
  grid.append(box);
 }
 d.append(grid);return d;
}
let lastComparisonKey=null;
function renderSamplePlan(){
 const dest=$('sample-trades');if(!dest)return;
 dest.dataset.planView=allocationView?'allocated':'cards';
 const phase=phases[currentProfile],st=sampleState(phase),ready=phaseReady(phase);
 for(const n of [1,2,3]){
  const state=sampleState(n),pair=['personal','prop'].map(r=>sampleSlot(r,n).slot?.number||'').join('|');
  if(state.pair!==undefined&&state.pair!==pair&&!state.continuation&&!state.result){if(state.ledger){state.step=-1;state.waiting=false;state.exited=true;}else resetSample(state);}
  state.pair=pair;
  if(!phaseReady(n)&&(state.step>=0||state.waiting)&&!state.continuation){state.step=-1;state.waiting=false;state.exited=true;}
 }
 const target=$('day-route');target.replaceChildren();sampleGroups.forEach((g,i)=>{const block=el('div',undefined,'route-group day-'+(i+1));block.title=profileLabel()+' · Phase 0'+phase+' · Day '+(i+1);block.append(el('small','Day '+(i+1)));g.forEach(n=>{const item=el('span',tradeId(phase,n),'step'+(st.step===n?' current':n<st.done?' done':''));item.title=profileLabel()+' · Phase 0'+phase+' · Day '+(i+1)+' · Trade '+tradeId(phase,n);block.append(item);});target.append(block);if(i<2)target.append(el('span',undefined,'line'));});target.append(el('small','End'));
 const mini=$('planned-mini');const side=r=>{const a=sampleSlot(r).account,fin=shownFinance(phase,st)?.sides[r];const n=el('span');const t=el('span',r.toUpperCase());t.style.color=roleColor(r);const pnl=fin?fin.balance-fin.start:null;n.append(t,el('b',fin?money(numCash(fin.balance),fin.currency):a?money(a.balance,a.currency):'—'),el('small',fin&&st.ledger?.closed.length?'Closed P/L '+(pnl>0?'+':'')+money(numCash(pnl),fin.currency):fin?'Initial · sample':a?'Slot balance · sample':'Unassigned'));return n;};
 const center=el('span');center.append(el('small','Next Trade · Sample'),el('b',st.result==='pass'?'End':st.result==='fail'?'Failed':st.exited?'Stopped':tradeId(phase,Math.min(st.done,4))));
 mini.replaceChildren(side('personal'),center,side('prop'));
 const controls=$('sample-controls');controls.replaceChildren();
 const start=button('▶ Simulate',()=>{resetSample(st);st.ledger=phaseLedger(phase);if(!st.ledger){message('Sample requires two positive known balances in the same currency.');return;}sampleActive[currentProfile]=phase;openSample(st,phase);renderSamplePlan();},!ready||!phaseLedger(phase)||st.step>=0||st.waiting||[1,2,3].some(n=>n!==phase&&(sampleState(n).step>=0||sampleState(n).waiting)));start.classList.add('simulate');
 const next=button(st.waiting?'▶ Next sample':'Close sample',()=>{if(st.waiting)openSample(st,phase);else settleSample(st,phase);renderSamplePlan();},st.step<0&&!st.waiting);next.classList.add('settle-control');
 const reset=button('Reset sample',()=>{resetSample(st);renderSamplePlan();},!st.ledger&&!st.exited&&!st.result);
 const exit=button('Exit sample',()=>{st.step=-1;st.waiting=false;st.exited=true;renderSamplePlan();},st.step<0&&!st.waiting);
 const fail=button('Fail sample',()=>{settleSample(st,phase,true);renderSamplePlan();},st.step<0);fail.style.color='#fb7185';fail.title='Simulate an adverse gap settlement; assess actual sample closed losses';
 controls.append(start,next,reset,exit,fail);for(const b of controls.querySelectorAll('button'))b.disabled=true;for(const b of document.querySelectorAll('.terminal-actions [data-guard-disabled]'))b.disabled=b.dataset.guardDisabled==='true'||sampleEngaged();for(const r of ['personal','prop']){const dock=$(r+'-terminal')?.querySelector('.docked-account strong'),bound=accountConfig?.accounts?.find(a=>a.host_binding===r),side=st.ledger?.sides?.[r];if(dock&&bound)dock.textContent=money(terminalBalance(bound,r),bound.currency);}
 $('sample-plan-status').textContent='Pending · account connection review only; engine not connected to this UI';
 const transition=$('sample-transition');transition.replaceChildren();transition.hidden=!st.result||(st.result==='pass'&&phase<3);
 if(st.result&&(st.result==='fail'||phase===3)){const card=el('div',undefined,'phase-transition'+(st.result==='fail'?' failed':''));
  if(st.result==='pass'){card.append(el('strong',phase===3?'✓ Sample chain completed':'✓ Phase 0'+phase+' passed · sample only'));if(phase<3)card.append(button('→ Start Phase 0'+(phase+1)+' sample',()=>advanceSample(phase)));}
  else{card.append(el('strong','Phase 0'+phase+' stopped · '+st.reason+' · sample only'));card.append(button('↻ Restart from Phase 01',restartSample));}
  transition.append(card);}
 // Render the same five day/trade cards in all three columns.
 const lastScroll=dest.scrollLeft;dest.replaceChildren();
 for(const nPhase of [1,2,3]){
  const ps=sampleState(nPhase),expanded=nPhase===phase, col=el('section',undefined,'phase-column'+(expanded?' expanded':'')+((sampleActive[currentProfile]??phase)===nPhase?' phase-live':''));
  const header=el('button',undefined,'phase-column-header');header.type='button';header.setAttribute('aria-expanded',String(expanded));header.title='View Phase 0'+nPhase+' · sample only';
  header.append(el('span','Phase 0'+nPhase,'phase-full'),el('span','P0'+nPhase,'phase-short'),el('span',ps.result==='pass'?'✓':ps.result==='fail'?'✕':expanded?'●':'▸','phase-indicator '+(ps.result||'')));header.onclick=()=>{if(nPhase!==phases[currentProfile]){showSamplePhase(nPhase);return;}const active=accountConfig?.profile_plan?.profiles?.[currentProfile]?.active_phase;if(active!==nPhase&&active&&confirm('Activate Phase 0'+nPhase+' configuration? No verified pass or order.'))profileAction('phase-activate',{phase:nPhase});};col.append(header,phaseIdentities(nPhase,ps));
  const body=el('div',undefined,'phase-column-body');
  for(const [i,g] of sampleGroups.entries()){
   const group=el('section',undefined,'day-group day-'+(i+1));group.append(el('div','DAY '+(i+1),'day-label'));
   for(const n of g)group.append(alignedTrade(nPhase,ps,n,false,expanded));
   body.append(group);
  }
  col.append(body,financeSummary(nPhase,ps));dest.append(col);if(expanded)dest.append(referenceColumn(nPhase,ps));
  if(nPhase<3){const canAdvance=ps.result==='pass'&&(sampleActive[currentProfile]??phase)===nPhase;
   const bridge=el('div',undefined,'phase-bridge'+(canAdvance?' ready':''));
   if(canAdvance){const btn=button('',()=>{if(confirm('Start Phase 0'+(nPhase+1)+' visual sample?'))advanceSample(nPhase);});btn.append(el('span','→','bridge-arrow'),el('span','Start P0'+(nPhase+1)));btn.title='Start Phase 0'+(nPhase+1)+' sample';bridge.append(btn);}else bridge.append(el('span','→'));
   dest.append(bridge);
  }
 }
 dest.style.gridTemplateColumns=[...dest.children].map(c=>c.classList.contains('phase-bridge')?'26px':c.classList.contains('expanded')?'minmax(245px,1fr)':'150px').join(' ');
 const comparisonKey=currentProfile+':'+phase+':'+allocationView;
 if(comparisonKey!==lastComparisonKey){lastComparisonKey=comparisonKey;requestAnimationFrame(()=>{const active=dest.querySelector('.phase-column.expanded:not(.simulator-column)'),sim=dest.querySelector('.simulator-column');if(active&&sim){const left=active.getBoundingClientRect().left-dest.getBoundingClientRect().left+dest.scrollLeft;dest.scrollLeft=Math.max(0,left-5);}});}else dest.scrollLeft=lastScroll;
}
loadOverviewExposure();

updateView();poll();loadAccounts();loadChart();
