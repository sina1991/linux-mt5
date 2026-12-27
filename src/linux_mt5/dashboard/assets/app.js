'use strict';
// V39 presentation only. All dynamic service fields are inserted as text.
const $=id=>document.getElementById(id);
function el(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;}
const observedAt=seconds=>Number.isFinite(seconds)&&seconds>0?new Date(seconds*1000).toLocaleString():null;
const show=v=>v===null||v===undefined?'Unknown':v===true?'Yes':v===false?'No':String(v);
const money=(v,c)=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+(c?' '+c:''):'Unknown';
const candidate=location.pathname.match(/^\/linux-mt5\/2715-(blue|yellow)(-mobile)?\.html$/);
const inSlot=Boolean(candidate)||location.pathname==='/linux-mt5-preview-27-13/linux-mt5-preview-27-13.html';
const shared=inSlot||location.pathname==='/linux-mt5/';
const slotProfile=candidate?candidate[1]:inSlot?new URLSearchParams(location.search).get('profile'):null;
if(inSlot&&!['yellow','blue'].includes(slotProfile)){location.replace('/projects/');throw Error('Choose a profile');}
const prefKey=name=>inSlot?(candidate?'27-15:':'27-13:')+slotProfile+':'+name:name;
let confirmed=null;const expandedRole={};
if(inSlot){
 document.body.classList.toggle('connected-slot',true);
 $('preview-profile-label').hidden=false;$('project-back').hidden=false;
 $('profiles39').hidden=true;$('scope').hidden=true;
 $('preview-profile-label').textContent=slotProfile==='blue'?'Profile Blue':'Profile Yellow';
 document.title='Linux-MT5 · '+$('preview-profile-label').textContent+(candidate?' · '+(candidate[2]?'V3.0.3-M':slotProfile==='blue'?'V3.0.1L':'V3.0.1D'):'');
}
let token=shared?'':location.hash.slice(1);
if(!shared){
try{
 if(token)sessionStorage.setItem('mt5-preview-token',token);
 else token=sessionStorage.getItem('mt5-preview-token')||'';
}catch(e){/* A fragment can still authenticate when browser storage is disabled. */}
if(location.hash)history.replaceState(null,'',location.pathname);
}
let currentProfile=slotProfile||'yellow',currentPage='Overview',currentSub='',statusData=null,catalogueData=null,riskData=null;
const monitoringData={}, monitoringPending=new Set(), httpSamples=[];
let refreshSeconds=5;
try{const saved=Number(localStorage.getItem(prefKey('mt5-refresh-seconds')));if([5,10,30].includes(saved))refreshSeconds=saved;}catch(e){}
let sharedManagement=false;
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
 $('view-label').textContent=profileLabel()+' · Phase 0'+phases[currentProfile];
 renderSlots();renderPhasePlanning();renderModelChoice();renderPlan();renderChoices();
}
document.querySelectorAll('[data-profile]').forEach(b=>b.addEventListener('click',()=>{if(inSlot)return;confirmed=null;currentProfile=b.dataset.profile;updateView();}));
document.querySelectorAll('[data-phase]').forEach(b=>b.addEventListener('click',()=>{phases[currentProfile]=Number(b.dataset.phase);updateView();}));

function details(role,data){
 const container=$(`${role}-runtime`);
 // Preserve native expand state and height while snapshots refresh.
 let panel=container.querySelector('details');
 if(!panel){panel=el('details',undefined,'host-panel standard-resize');panel.open=true;panel.append(el('summary','Host runtime · '+role.toUpperCase()),el('div'));container.append(panel);}
 const body=panel.lastElementChild;
 if(!data){panel.firstElementChild.textContent='Host runtime · '+role.toUpperCase()+' · Unavailable';body.replaceChildren(el('p','Host snapshot unavailable','page-note'));return;}
 const a=data.account||{}, terminal=data.terminal||{};
 const verified=a.verified===true&&a.stale===false;
 const summary=panel.firstElementChild;
 summary.textContent='Host runtime · '+role.toUpperCase()+' · '+(verified?'Verified':'Unverified');
 const balance=el('div',money(a.balance,a.currency),'balance');
 const dl=el('dl');
 for(const [k,v] of [['Last equity',money(a.equity,a.currency)],['Connected',verified?show(a.connected):'Unverified'],['Last observed',show(observedAt(a.observed_unix))],['Snapshot',verified?'Verified':a.stale?'Stale or unavailable':'Unverified'],['Observer dry run',show(a.dry_run)],['Terminal',show(terminal.state)],['Ownership',show(terminal.ownership_verified)],['Observer',show(data.observer?.state)],['Watchdog',show(data.watchdog?.state)]])dl.append(el('dt',k),el('dd',v));
 body.replaceChildren(el('small',verified?'Installed account balance':'Last reported balance'),balance,dl);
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
const groups={Accounts:['Account Catalogue','Positions & Orders'],Strategies:['Strategy Catalogue','Models','Risk Manager'],History:['History','Reports']};
const monitoringPages={'Positions & Orders':'exposure','History':'history','Reports':'reports','Time Manager':'time','Performance':'performance','Services':'services'};
function smokePanel(){
 const result=el('div');result.setAttribute('role','status');
 const check=button('Run read-only API checks',async()=>{
  check.disabled=true;result.replaceChildren();
  const checks=[
   ['Status & sessions','/api/status',d=>d.roles?.prop&&d.roles.personal&&typeof d.session?.active==='boolean'],
   ['Accounts & engine','/api/accounts',d=>d.profile_plan?.profiles?.yellow&&d.profile_plan.profiles.blue&&d.execution?.runs&&d.slots],
   ['Strategy catalogue','/api/catalogue',d=>['spike','immediate'].every(id=>d.strategies?.items?.some(item=>item.id===id))],
   ['Market Chart','/api/chart',d=>d.timeframe==='M1'&&['prop','personal'].every(k=>Array.isArray(d.roles?.[k]?.items))],
   ['Practice replay','/api/chart/practice/123456',d=>d.synthetic===true&&d.frames?.length===60],
   ['Exposure','/api/monitor/exposure',d=>d.roles?.prop&&d.roles.personal],
   ['Risk','/api/risk',d=>d.trading_authorized===false&&'evaluation_performed' in d],
   ['History','/api/monitor/history',d=>d.broker&&d.local],
   ['Reports','/api/monitor/reports'+(inSlot?'/'+slotProfile:''),d=>d.sources?.broker&&d.sources.local],
   ['Time','/api/monitor/time',d=>'clock' in d],
   ['Performance','/api/monitor/performance',d=>'cpu_percent' in d],
   ['Services','/api/monitor/services',d=>Array.isArray(d.items)]
  ];
  for(const [name,path,valid] of checks){
   if(path==='/api/accounts'&&shared&&!sharedManagement){result.append(row(name,'BLOCKED · owner required'));continue;}
   try{
    const data=await read(path);
    const unavailable=(path==='/api/chart'&&['prop','personal'].some(k=>!data.roles?.[k]?.available||!data.roles[k].items.length))||
     (path==='/api/monitor/exposure'&&['prop','personal'].some(k=>!data.roles?.[k]?.orders?.available||!data.roles[k].positions?.available));
    result.append(row(name,!valid(data)?'BLOCKED · response':unavailable?'PENDING · data unavailable':'PASS · API'));
   }catch(e){result.append(row(name,'BLOCKED · unavailable'));}
  }
  check.disabled=false;
 });
 return card('API Smoke Test',[note('GET only · checks connections, not execution or price freshness.'),check,result]);
}
function monitorSection(key){return monitoringData[key];}
function monitorRefresh(key){return button('Refresh data',()=>loadMonitoring(key),monitoringPending.has(key));}
function ledgerCards(data){
 return ['local','broker'].map(key=>{
  const section=data?.[key],items=(section?.items||[]).filter(p=>!inSlot||p.profile===currentProfile).flatMap(p=>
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
 interval.addEventListener('change',()=>{refreshSeconds=Number(interval.value);try{localStorage.setItem(prefKey('mt5-refresh-seconds'),String(refreshSeconds));}catch(e){}});
 return [card('Dashboard',[row('Access',shared?(sharedManagement?'Shared Login · owner controls':'Shared Login · read-only'):'Loopback / SSH tunnel'),row('Profile scope','Local view'),row('Account changes',accountConfig?'Authorized configuration helper':'Unavailable'),row('Trade authorization','Unavailable'),el('label','Refresh interval'),interval,note('Preference saved in this browser only.')]),
 smokePanel(),card('Security',[note('Keep the private session token secret. Configuration privileges are independently granted by the owner. No public exposure or order routes.')]),
 card('Backup & recovery',[note('Run as the runtime user. New destination only; never restores live state. Root account configuration and encrypted credentials require coordinated deployment backup.'),
 el('code','mt5 backup "$HOME/mt5-backup-new"'),el('code','mt5 restore "$HOME/mt5-backup-new" "$HOME/mt5-recovery-stage"')])];
}
async function loadMonitoring(key){
 if(!key||monitoringPending.has(key))return;
 monitoringPending.add(key);
 try{monitoringData[key]=await read('/api/monitor/'+key+(inSlot&&key==='reports'?'/'+slotProfile:''));}catch(e){monitoringData[key]=null;}
 finally{monitoringPending.delete(key);if(key==='exposure')renderInventory();if(key==='history')renderPlan();if(monitoringPages[currentSub||currentPage]===key||(key==='events'&&currentPage==='Services'))renderPage();}
}
function renderPage(){
 if(currentPage==='Overview')return;
 const target=$('tab-content'),c=catalogueData,s=statusData;
 let results=[];
 switch(currentSub||currentPage){
 case 'Account Catalogue':
  results=accountPage(c);break;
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
 if((shared&&!sharedManagement)||loadingAccounts)return;loadingAccounts=true;
 try{const data=await read('/api/accounts');accountConfig=(!shared||sharedManagement)&&Array.isArray(data.accounts)&&data.slots?data:null;
  if(!profileLoaded&&accountConfig?.profile_plan){for(const p of ['blue','yellow'])phases[p]=accountConfig.profile_plan.profiles[p].active_phase;profileLoaded=true;}
 }catch(e){accountConfig=null;}
 loadingAccounts=false;updateView();if(currentSub==='Account Catalogue'&&!accountEditor){renderPage();}else if(currentPage==='History')renderPage();
}
async function change(request){
 if(changing||!accountConfig||(shared&&!sharedManagement))return false;changing=true;
 try{
  const body=await requestAPI('/api/accounts',{method:'POST',
   headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
  if(!body.ok)throw Error(body.error?.code||'ACCOUNT_OPERATION_FAILED');
  accountEditor=null;
  confirmed=null;
  if(request.action==='engine-confirm'&&body.data?.confirmed&&body.data.confirmation){
   confirmed={...request,token:body.data.confirmation,until:Date.now()+119000};
   message('Settings confirmed for this ticket. Engine not started.');
  }else if(request.action==='engine-stop')message('Stop requested · verify settlement and exposure.');
  else if(request.action==='terminal-release')message(request.role.toUpperCase()+' terminal stopped. Account record retained.');
  else if(request.action==='terminal-start')message(request.role.toUpperCase()+' terminal started. Verify observer status.');
  else message(request.action==='create'?'Internal account created. Select mt5-linux in Add Account.':request.action==='engine-pause'?'Pause requested. Pending exposure is not yet verified empty.':request.action==='engine-launch'?'Background launch requested; verify service status.':'Saved. No runtime binding changed.');
  await loadAccounts();return true;
 }catch(e){confirmed=null;message('Not saved or result uncertain: '+e.message+' · refresh before retrying.');await loadAccounts();return false;}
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
  if(expandedRole[side])$(side+'-terminal').replaceChildren(terminalControls(side));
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
function renderModelChoice(){
 const target=$('model-choice');
 const planning=accountConfig?.model_planning;
 if(!planning?.available){
  target.replaceChildren(note(shared&&!sharedManagement?'Read-only session':planning?.error||'Model planning unavailable'));
  return;
 }
 const profile=currentProfile,phase=phases[profile],key=profile+':'+phase;
 const saved=planning.choices[key];
 const selected=planning.items.find(item=>item.id===saved);
 const select=el('select');
 select.setAttribute('aria-label','Phase model');
 options(select,[['','No model']]);
 for(const item of planning.items){
  const strategy=planning.strategies?.[key];
  const reason=item.reasons[key]||(strategy&&strategy!==item.strategy?'MODEL_STRATEGY_MISMATCH':null);
  const option=el('option',item.name+(reason?' · '+reason:''));
  option.value=item.id;
  option.disabled=Boolean(reason);
  select.append(option);
 }
 select.value=selected?.id||'';
 const held=Boolean(accountConfig.execution?.runs?.[profile]);
 const status=el('small');
 const save=button('Save model',async()=>{
  save.disabled=true;
  const ok=await change({action:'select-model',profile,phase,revision:accountConfig.revision,
   model_revision:planning.revision,model_id:select.value||null});
  if(!ok&&currentProfile===profile&&phases[profile]===phase){
   $('model-choice').append(note($('account-message').textContent||'Refresh and retry.'));
  }
 });
 function preview(){
  const item=planning.items.find(model=>model.id===select.value);
  status.textContent=item?[item.strategy,item.symbol,item.timeframe,'Volume '+item.volume,item.reasons[key]].filter(Boolean).join(' · '):'';
  save.disabled=held||Boolean(item?.reasons[key])||(select.value||null)===(saved||null);
 }
 select.disabled=held;
 select.addEventListener('change',preview);
 preview();
 target.replaceChildren(row('Saved model',selected?.name||(saved?'Model unavailable':'None')),select,save,status,
  note('Planning only · Execution uses the separately approved configuration.'));
 if(!planning.items.length)target.append(note('No configured models.'));
 if(held)target.append(note('PROFILE_EXECUTION_HELD'));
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
 const bar=$('sample-controls');bar.replaceChildren();
 if(!p){bar.append(note(shared&&!sharedManagement?'Read only · owner access required':'Account configuration unavailable'));label.textContent='Active phase unavailable';target.replaceChildren();return;}
 label.textContent='Active: Phase 0'+p.active_phase+(phase===p.active_phase?'':' · Viewing Phase 0'+phase);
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
  const profile=currentProfile, settings=execution.owner_settings;
  const key={profile,run_id:execution.run_id}, revision=accountConfig.revision;
  const locked=execution.context.accounts||{};
  const summary=[profile+' · Phase '+execution.context.phase,execution.backend,execution.strategy,
   'PROP #'+show(locked.prop),'PERSONAL #'+show(locked.personal),'Market '+show(settings?.market_role),
   'Risk '+show(settings?.risk_percent)+'%','Daily pairs '+show(settings?.daily_pairs)].join(' · ');
  info.append(note(summary));
  if(execution.web_launch_revision&&settings&&phase===execution.context.phase){
   const ticket={...key,revision,launch_revision:execution.web_launch_revision};
   const ready=confirmed&&confirmed.profile===profile&&confirmed.revision===revision&&confirmed.run_id===key.run_id&&
    confirmed.launch_revision===ticket.launch_revision&&confirmed.until>Date.now();
   bar.append(button('Confirm settings',()=>{
    if(confirm('Check the owner-approved settings. This step does not start the engine.\n'+summary))
     change({action:'engine-confirm',...ticket});
   }),button(execution.reason==='OWNER_WEB_ARMED'?'▶ Start Chain':'▶ Resume',()=>{
    if(!ready||!confirmed||confirmed.until<=Date.now()){confirmed=null;renderPhasePlanning();message('Confirm settings again.');return;}
    if(confirm('Start the approved engine? Broker orders may be submitted.\n'+summary)){
     const token=confirmed.token;confirmed=null;
     change({action:'engine-launch',...ticket,confirmation:token});
    }
   },!ready));
  }else if(execution.web_launch_revision)bar.append(note('View the armed phase to confirm settings.'));
  if(execution.background_launch)info.append(el('span','Background launch · '+execution.background_launch));
  if(execution.session_intent==='run'&&execution.session_revision&&execution.state==='held'){
   const session={...key,revision,session_revision:execution.session_revision};
   bar.append(button('Pause Entries',()=>{if(confirm('Pause new entries? Reconciliation continues.'))
    change({action:'engine-pause',...session});}));
   if(settings&&execution.background_launch==='claimed')bar.append(button(execution.backend==='local'?'Stop session':'Stop Engine',()=>{
    if(confirm('Stop this session after outstanding work is reconciled? This is not immediate liquidation.\n'+summary))
     change({action:'engine-stop',...session});
   }));
  }
  if(!bar.children.length)bar.append(note(execution.session_intent==='pause'?'Entry paused · verify exposure':execution.reason||execution.session_intent||execution.state));
  target.replaceChildren(info,note('Owner runtime session · configuration locked'));return;
 }
 bar.append(button('Check settings',async()=>{
  await loadAccounts();
  const r=accountConfig?.execution?.readiness?.[currentProfile];
  message(!r?'Settings unavailable':r.configuration_ready?'Configuration ready · owner arm-web required':(r.blockers||[]).join(' · ')||'Configuration not ready');
 }),button('▶ Start Chain',()=>{},true),button('Stop Engine',()=>{},true),note('Owner arm-web ticket required before Start.'));
 if(phase!==p.active_phase){
  actions.append(button('Activate Phase 0'+phase,()=>{if(confirm('Activate this phase configuration? This is not a verified target or order.'))profileAction('phase-activate',{phase});}));
 }else if(!c){
  const ready=['prop','personal'].every(side=>accountConfig.slots[currentProfile+':'+phase+':'+side]?.locked);
  actions.append(button('Prepare Chain',()=>profileAction('chain-prepare'),!ready));
 }else{
  if(c.status==='awaiting_accounts'){
   const ready=['prop','personal'].every(side=>accountConfig.slots[currentProfile+':'+phase+':'+side]?.locked);
   actions.append(button('Bind Locked Accounts',()=>profileAction('chain-bind'),!ready));
  }
  const other=currentProfile==='blue'?'yellow':'blue';
  const select=el('select');select.setAttribute('aria-label','Destination phase');
  options(select,[[String(phase),'Phase 0'+phase],...(phase<3?[[String(phase+1),'Phase 0'+(phase+1)]]:[])]);
  select.value=String(phase);
  actions.append(select,button('Continue in '+(other==='blue'?'Blue':'Yellow'),()=>{
    if(confirm('Move this configuration chain to the other profile? No trade is moved or marked passed.'))
      profileAction('chain-transfer',{destination:other,phase:Number(select.value)});
  },!!plan.profiles[other].chain_id||!!executions?.[other]||execution?.context?.profile===other),button('Archive Plan',()=>{if(confirm('Archive this configuration chain? History is retained.'))profileAction('chain-archive');}));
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
 const box=el('section',undefined,'page-card account-form');accountEditor=box;
 const cancel=button('Cancel',()=>{accountEditor=null;renderPage();});
 if(action==='create'){
  const currency=el('select');options(currency,[['USD','USD'],['EUR','EUR'],['GBP','GBP']]);const balance=input('0.00');
  box.append(el('h3','Create Account · mt5-linux'),field('Currency',currency),field('Opening balance',balance),
   button('Create',()=>accountAction('create',{currency:currency.value,opening_balance:balance.value})),cancel);
 }else{
  const name=input(a?.Name||''),type=input(a?.Type||'Forex Hedged USD'),server=input(a?.Server||''),login=input(a?.Login||''),password=input('','password');
  const mode=el('select');options(mode,[['broker','External broker'],['internal','mt5-linux']]);
  const pending=el('select');options(pending,[['','Select created account'],...(accountConfig.pending_internal||[]).map(x=>[x.Login,x.Login+' · '+x.currency+' '+x.opening_balance])]);
  const localRow=field('Internal login',pending);localRow.hidden=true;
  const serverRow=field('Server',server),loginRow=field('Login',login),passwordRow=field('Password',password);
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
 renderPage();
}
function terminalControls(selected){
 if(!accountConfig||(shared&&!sharedManagement))return note('Owner controls unavailable');
 const controls=el('div',undefined,'subtabs');
 for(const role of selected?[selected]:['prop','personal']){
  for(const [action,label] of [['terminal-release','Release terminal'],['terminal-start','Start terminal']]){
   controls.append(button(label+' · '+role.toUpperCase(),()=>{
    if(confirm(label+' for '+role.toUpperCase()+'? Confirm that manual and external writers are paused and the role observer and watchdog are stopped.')){
     change({action,role,confirm_quiesced:true});
    }
   }));
  }
 }
 return card('Terminal lifecycle',[controls,note('Release stops the managed terminal after the existing exposure checks. Account bindings and history are retained.')]);
}
function accountPage(c){
 if(!accountConfig){
  const listing=table(c?.accounts,[['ID','number'],['Name','Name'],['Type','Type'],['Currency','currency'],['Verified','verified']]);
  if(shared&&!sharedManagement)return [note('Shared Login · read-only account catalogue'),listing];
  const controls=el('div',undefined,'subtabs');for(const title of ['Add Account','Create Account','Edit Account','Remove Account'])controls.append(button(title,()=>{},true));
  return [controls,note('Account management unavailable. Start with the authorized catalogue helper.'),listing];
 }
 const controls=el('div',undefined,'subtabs');controls.append(button('Add Account',()=>editor('add')),button('Create Account',()=>editor('create')));
 const rows=accountConfig.accounts.map(a=>{
  const label=el('div',undefined,'account-record');label.draggable=true;label.addEventListener('dragstart',e=>e.dataTransfer.setData('text/plain',a.number));
  label.append(el('b',a.Name),el('span',a.Type+' · '+a.Server+' · '+a.Login),el('span',a.kind==='internal'?(a.balance_source==='local_closed_ledger'?'Local closed balance: ':a.balance_source==='local_execution_held'?'Local execution · balance pending: ':'Local opening balance: ')+show(a.balance)+' '+a.currency:a.verified?'Verified · '+money(a.balance,a.currency):'Not verified'));
  const actions=el('div',undefined,'subtabs');
  actions.append(button('Edit',()=>editor('edit',a)),button('Remove',()=>{if(confirm('Retire this account?'))change({action:'remove',number:a.number,expected:expected(a)});}));
  for(const side of ['personal','prop'])actions.append(button('Assign '+side.toUpperCase(),()=>{slotAction('assign',side,a.number);},Object.values(accountConfig.slots).some(s=>s.number===a.number)));
  label.append(actions);return label;
 });
 return [controls,terminalControls(),note(profileLabel()+' · Phase 0'+phases[currentProfile]+' · Choose accounts for each slot on Overview.'),...(accountEditor?[accountEditor]:[]),...rows];
}
function settings(open){$('settings-menu').hidden=!open;$('settings-toggle').setAttribute('aria-expanded',String(open));$('settings-toggle').querySelector('.menu-arrow').textContent=open?'▾':'▸';}
function navigate(page){
 currentPage=page;currentSub=groups[page]?.[0]||'';renderSlots();
 const overview=page==='Overview';
 $('overview').hidden=!overview;document.querySelector('.mode-heading').hidden=!overview;$('scope').hidden=inSlot||!overview;$('tab-placeholder').hidden=overview;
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
let chartData=null,chartPending=false,chartWindow=120,dual=false;
document.querySelectorAll('[data-chart-mode]').forEach(b=>b.addEventListener('click',()=>{
 dual=b.dataset.chartMode==='dual';$('chart-role').disabled=dual;
 document.querySelectorAll('[data-chart-mode]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
 renderChart();
}));
document.querySelectorAll('[data-session-view]').forEach(b=>b.addEventListener('click',()=>{
 const news=b.dataset.sessionView==='news';
 $('ts-news-list').hidden=!news;$('ts-timeline-wrap').hidden=news;
 document.querySelectorAll('[data-session-view]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
}));
$('chart-reset-view').addEventListener('click',()=>{chartWindow=120;renderChart();});
$('chart-content').addEventListener('wheel',e=>{
 if(!e.ctrlKey)return;
 e.preventDefault();chartWindow=Math.max(8,Math.min(500,chartWindow+(e.deltaY>0?8:-8)));renderChart();
},{passive:false});
for(const role of ['personal','prop']){
 const toggle=$(role+'-view'),panel=$(role+'-positions');
 $(role+'-runtime').hidden=inSlot;
 toggle.addEventListener('click',()=>{
  const open=!expandedRole[role];expandedRole[role]=open;
  toggle.setAttribute('aria-pressed',String(open));toggle.textContent=open?'Compact ▴':'Full ▾';
  $(role+'-runtime').hidden=!open;
  $(role+'-terminal').replaceChildren(...(open?[terminalControls(role)]:[]));
 });
 panel.addEventListener('toggle',()=>{if(panel.open)loadMonitoring('exposure');});
}
function renderInventory(){
 for(const role of ['personal','prop']){
  const panel=$(role+'-positions');if(!panel.open)continue;
  const inventory=monitoringData.exposure?.roles?.[role];
  panel.lastElementChild.replaceChildren(...['positions','orders'].flatMap(k=>[
   el('strong','Host '+k),table(inventory?.[k],[['Symbol','symbol'],['Volume','volume'],['Ticket','ticket']])]));
 }
}
function renderRoleChart(role){
 const panel=el('section',undefined,'market-role');
 const account=statusData?.roles?.[role]?.account;
 const state=account?.verified===true&&account.stale===false
  ?(account.connected===true?'Connected':account.connected===false?'Disconnected':'Unknown'):'Unverified';
 panel.append(el('strong',role.toUpperCase()),note(state));
 const section=chartData?.roles?.[role];
 const bars=(section?.items||[]).slice(-chartWindow).filter(bar=>[bar.open,bar.high,bar.low,bar.close].every(Number.isFinite));
 if(!section?.available||!bars.length){
  panel.append(note(chartPending?'Loading closed candles…':'Closed candles unavailable.'));
  return panel;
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
 panel.append(canvas,note(label));
 return panel;
}
function renderChart(){
 const target=$('chart-content'),selected=$('chart-role').value;
 const roles=dual||selected==='dual'?['personal','prop']:[selected||'personal'];
 const panels=el('div',undefined,'market-panels');
 panels.append(...roles.map(renderRoleChart));
 target.replaceChildren(panels,note('Closed candles. The timestamps reflect the last received bars.'));
}
async function loadChart(){
 if(chartPending||currentPage!=='Overview'||$('chart-body').hidden)return;
 chartPending=true;renderChart();
 try{chartData=await read('/api/chart');}catch(e){chartData=null;}
 finally{chartPending=false;renderChart();}
}
$('chart-role').addEventListener('change',renderChart);
async function requestAPI(path,options={}){
 const headers={...options.headers};
 if(!shared)headers.Authorization='Bearer '+token;
 const response=await fetch(shared?'/linux-mt5'+path:path,{...options,cache:'no-store',headers});
 if(shared && (response.redirected||[401,403].includes(response.status))){
  document.body.hidden=true;location.replace('/projects/');
  throw Error('Access denied');
 }
 const body=await response.json();
 if(body.schema_version!=='2.2')throw Error('Unavailable');
 if(!response.ok&&body.ok)throw Error('Unavailable');
 return body;
}
async function read(path){
 const body=await requestAPI(path);
 if(!body.ok||!body.data||typeof body.data!=='object')throw Error('Unavailable');
 return body.data;
}
function updateSharedManagement(enabled){
 if(sharedManagement===enabled)return;
 sharedManagement=enabled;
 if(enabled){loadAccounts();return;}
 accountConfig=null;accountEditor=null;profileLoaded=false;confirmed=null;
 updateView();
 if(currentSub==='Account Catalogue'||currentPage==='General Settings')renderPage();
}
let pending=false,loadingCatalogue=false,loadingRisk=false;
async function refresh(){
 if(pending)return;pending=true;$('refresh').disabled=true;const start=performance.now();
 try{
  statusData=await read('/api/status');
  if(shared)updateSharedManagement(statusData.account_management===true);
  const elapsed=performance.now()-start;httpSamples.push(elapsed);if(httpSamples.length>100)httpSamples.shift();
  $('latency').textContent='HTTP '+Math.round(elapsed)+' ms';
  $('health').textContent='Updated '+new Date(statusData.observed_unix*1000).toLocaleTimeString();
 }catch(e){statusData=null;if(shared)updateSharedManagement(false);$('health').textContent='Status unavailable · retrying';$('latency').textContent='HTTP —';}
 for(const role of ['personal','prop'])details(role,statusData?.roles?.[role]);
 if(currentPage==='Overview'&&!$('chart-body').hidden)renderChart();
 const clock='UTC diagnostic · '+show(statusData?.clock?.clock_health);
 $('clock').textContent=clock+' · '+show(statusData?.clock?.blocking_reason||statusData?.clock?.error);
 $('ts-status').textContent=clock;$('footer-clock').textContent=clock;
 renderSession();
 if(currentSub!=='Account Catalogue'&&currentPage!=='General Settings'&&currentSub!=='Strategy Catalogue')renderPage();pending=false;$('refresh').disabled=false;
}
async function loadCatalogue(){
 if(loadingCatalogue)return;loadingCatalogue=true;$('catalogue-refresh').disabled=true;
 try{catalogueData=await read('/api/catalogue');}catch(e){catalogueData=null;}
 loadingCatalogue=false;renderChoices();$('catalogue-refresh').disabled=false;if(usesCatalogue()&&!accountEditor)renderPage();
}
async function loadRisk(){if(loadingRisk)return;loadingRisk=true;try{riskData=await read('/api/risk');}catch(e){riskData=null;}loadingRisk=false;renderChoices();if(currentSub==='Risk Manager')renderPage();}
function usesCatalogue(){
 return ['Account Catalogue','Strategy Catalogue','Models'].includes(currentSub);
}
function loadCurrentSection(){
 $('catalogue-refresh').hidden=!usesCatalogue();
 renderPage();
 if(usesCatalogue())loadCatalogue();
 if(currentSub==='Account Catalogue')loadAccounts();
 if(currentSub==='Risk Manager')loadRisk();
 loadMonitoring(monitoringPages[currentSub||currentPage]);
 if(currentPage==='Services')loadMonitoring('events');
}
$('refresh').addEventListener('click',()=>{refresh();loadCurrentSection();if(currentPage==='Overview'){loadAccounts();loadChart();loadMonitoring('history');loadRisk();loadCatalogue();}});
$('catalogue-refresh').addEventListener('click',loadCurrentSection);
async function poll(){
 if(!document.hidden){
  await refresh();
  if(currentPage==='Overview'){
   loadChart();
   if(['personal','prop'].some(r=>$(r+'-positions').open))loadMonitoring('exposure');
   if((candidate&&sharedManagement||accountConfig?.execution?.runs?.[currentProfile])&&!changing&&!accountEditor&&!(candidate&&['SELECT','INPUT','TEXTAREA'].includes(document.activeElement?.tagName))){
    await loadAccounts();
    loadMonitoring('history');
   }
  }
 }
 setTimeout(poll,refreshSeconds*1000);
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){statusData=null;for(const role of ['personal','prop'])details(role,null);refresh();}});

const svgNS='http://www.w3.org/2000/svg';
function sv(tag,attrs={},label){const e=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(label!=null)e.textContent=label;return e;}
function implementedStrategies(c){
 const section=c?.strategies;
 return section?.available&&Array.isArray(section.items)?section.items.filter(x=>x&&typeof x.id==='string'&&typeof x.name==='string'&&x.capability==='signal-only'):[];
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

function sampleSlot(r,phase=phases[currentProfile]){const ref=accountConfig?.slots?.[currentProfile+':'+phase+':'+r];return {slot:ref,account:accountConfig?.accounts?.find(x=>x.number===ref?.number)};}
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

(function(){
const theme=document.getElementById('theme-style'),appearance=document.getElementById('theme-appearance'),palette=document.getElementById('theme-light-palette');
let lastAppearance=slotProfile==='blue'?'light':'dark';
if(inSlot){
 theme.value='old';
 try{
  const saved=JSON.parse(localStorage.getItem(prefKey('skin')));
  if(saved&&Array.from(theme.options).some(o=>o.value===saved.style)&&['dark','light'].includes(saved.mode)){
   theme.value=saved.style;lastAppearance=saved.mode;
  }
 }catch(e){}
}
const variants={
 ivory:['old','light'],inverse:['old','light'],pastel:['old','light'],
 'terra-clay':['solid','light'],'sage-stone':['solid','light'],'slate-navy':['solid','dark'],
 'lagoon-glow':['glass','dark'],'amethyst-haze':['glass','dark'],'pearl-prism':['glass','light'],
 'retro-silver':['old','light'],'deep-copper':['old','dark'],'vintage-olive':['old','light']
};
function apply(){
 const original=theme.value==='original',variant=variants[theme.value];
 if(original||variant){appearance.value=original?'dark':variant[1];appearance.disabled=true;}
 else{appearance.disabled=false;appearance.value=lastAppearance;}
 document.body.dataset.theme=variant?variant[0]:theme.value;
 document.body.dataset.variant=variant?theme.value:'';
 document.body.dataset.appearance=appearance.value;
 if(inSlot)try{localStorage.setItem(prefKey('skin'),JSON.stringify({style:theme.value,mode:lastAppearance}));}catch(e){}
 palette.media=(!original&&appearance.value==='light')?'all':'not all';
}
theme.addEventListener('change',apply);
appearance.addEventListener('change',()=>{lastAppearance=appearance.value;apply();});
apply();
})();

function renderChoices(){
 const planning=accountConfig?.model_planning;
 const profile=currentProfile,phase=phases[profile],key=profile+':'+phase;
 const selected=planning?.strategies?.[key];
 const model=planning?.items?.find(item=>item.id===planning.choices[key]);
 $('overview-choice-summary').textContent=[selected,model?.name].filter(Boolean).join(' · ')||'No saved selection';
 $('risk-choice').replaceChildren(note(riskData?.risk_percent!=null?'Host policy · '+riskData.risk_percent+'%':'Policy unavailable'));
 const target=$('strategy-choice');
 const available=implementedStrategies(catalogueData);
 if(!planning?.strategies||!available.length){
  target.replaceChildren(note(selected||'Selection unavailable'));
  return;
 }
 const select=el('select');
 select.setAttribute('aria-label','Phase strategy');
 options(select,[['','No strategy'],...available.map(item=>[item.id,item.name])]);
 select.value=selected||'';
 select.disabled=Boolean(accountConfig.execution?.runs?.[profile]);
 const save=button('Save strategy',async()=>{
  save.disabled=true;
  await change({action:'select-strategy',revision:accountConfig.revision,model_revision:planning.revision,
   profile,phase,strategy:select.value||null});
 },true);
 const status=note('Save before owner approval.');
 select.addEventListener('change',()=>{
  const conflict=model&&select.value&&model.strategy!==select.value;
  status.textContent=conflict?'Clear the incompatible model first.':'Planning only';
  save.disabled=Boolean(conflict)||select.value===(selected||'');
 });
 target.replaceChildren(select,save,status);
}

function renderSession(){
 const session=statusData?.session;
 const run=accountConfig?.execution?.runs?.[currentProfile];
 const readiness=accountConfig?.execution?.readiness?.[currentProfile];
 const reasons=[run?.reason,...(readiness?.blockers||[])].filter(Boolean);
 const windowText=session?[observedAt(session.opens),observedAt(session.closes)].join(' – '):'Unavailable';
 const times=run?.news_times||[];
 $('ts-preview-status').textContent=!session?'Unknown':!session.active?'Hold · session':run?.news_hold?'Hold · news':run?.news_hold===false?'Session open':'Session open · news unknown';
 $('ts-news-list').replaceChildren(...(times.length?times.map(t=>row('Owner calendar',observedAt(t))):
  [note(run?.calendar_until?'No scheduled events in the supplied calendar.':'Owner calendar unavailable.')]));
 const track=$('ts-timeline-wrap');
 if(session&&Number.isFinite(session.opens)&&Number.isFinite(session.closes)){
  const axis=sv('svg',{viewBox:'0 0 540 48',role:'img','aria-label':windowText});
  const span=session.closes-session.opens;
  const x=t=>Math.max(10,Math.min(530,10+520*(t-session.opens)/span));
  axis.append(sv('rect',{x:10,y:15,width:520,height:12,rx:4,fill:session.weekday?'#239776':'#8797ad'}));
  for(const stamp of times){
   if(stamp+600<session.opens||stamp-3600>session.closes)continue;
   axis.append(sv('rect',{x:x(stamp-3600),y:15,width:x(stamp+600)-x(stamp-3600),height:12,fill:'#da5662'}));
  }
  const now=statusData.observed_unix;
  if(now>=session.opens&&now<session.closes)axis.append(sv('line',{x1:x(now),x2:x(now),y1:7,y2:34,stroke:'currentColor','stroke-width':3}));
  axis.append(sv('text',{x:10,y:45,'font-size':11,fill:'currentColor'},'London open'),sv('text',{x:530,y:45,'text-anchor':'end','font-size':11,fill:'currentColor'},'New York close'));
  track.replaceChildren(axis,note('Session window · red = calendar hold · filters only'));
 }else track.replaceChildren(note('Session window unavailable.'));
 $('session-window').replaceChildren(row('Entry window · local time',windowText),
  row('Session',session?(session.active?'Open':'Hold · SESSION_CLOSED'):'Unavailable'),
  row('Execution blockers',reasons.join(' · ')||'No additional evidence'),
  row('Run strategy',run?.strategy),
  row('News gate',run?.news_hold==null?'Unavailable':run.news_hold?'Hold':'Clear'),
  row('Next scheduled event',observedAt(run?.next_news)),
  row('Calendar valid until',observedAt(run?.calendar_until)));
}

let planView='cards';
function executionRows(phase){
 const run=accountConfig?.execution?.runs?.[currentProfile];
 if(!run||run.context?.phase!==phase)return [];
 const history=monitoringData.history;
 const rows=[...(history?.local?.items||[]),...(history?.broker?.items||[])];
 return rows.filter(item=>item.run_id===run.run_id&&item.profile===currentProfile&&item.phase===phase);
}

// Candidate layout uses the approved split-role card geometry. Only the simulator
// may use projected outcomes; recorded rows never inherit simulated values.
const candidateOpenCards=new Set();
function candidatePlanColumn(phase,simulation){
 const column=el('section',undefined,'phase-column expanded'+(simulation?' simulator-column':''));
 const title=simulation?'Simulator':'Phase 0'+phase;
 column.append(el('div',title,'phase-column-header'));
 const rows=executionRows(phase),accounts=['personal','prop'].map(role=>sampleSlot(role,phase));
 const forecast={ledger:simulation&&accounts.every(x=>x.slot?.locked&&x.account)?phaseLedger(phase):null,done:0,step:-1};
 const identity=el('div',undefined,'phase-identities');
 for(const role of ['personal','prop']){
  const {slot,account}=sampleSlot(role,phase),item=el('div',undefined,'phase-identity '+role+(slot?.locked?' locked':''));
  item.append(el('small',role.toUpperCase()),el('b',account?.Name||'Unassigned'),el('small',account?money(account.balance,account.currency):'—'));identity.append(item);
 }
 column.append(identity);
 if(simulation)column.append(note(forecast.ledger?'Hypothetical · independent reference':'Lock two accounts with known same-currency balances.'));
 const body=el('div',undefined,'phase-column-body');
 for(let number=1;number<=5;number++){
  if(simulation&&forecast.ledger&&!forecast.result&&openSample(forecast,phase))settleSample(forecast,phase);
  const matches=rows.filter(item=>item.number===number),pair=matches.length===1?matches[0]:null;
  const simulated=forecast.ledger?.closed[number-1],state=simulation?(simulated?'Simulated':forecast.reason):pair?.status;
  const closed=!simulation&&pair?.legs?.length===2&&pair.legs.every(l=>l.closed===true);
  const line=el('div',undefined,'phase-trade-row allocation-integrated'+(closed?' settled':''));
  const trade=el('details',undefined,'trade synced-trade'+(closed?' completed':''));
  const key=currentProfile+':'+phase+':'+number+':'+simulation;
  trade.open=candidateOpenCards.has(key);trade.addEventListener('toggle',()=>{if(trade.open)candidateOpenCards.add(key);else candidateOpenCards.delete(key);});
  const summary=el('summary');summary.title='Trade '+(phase*100+number)+' · '+(state||'No verified record');
  const grid=el('div',undefined,'execution grid');
  for(const role of ['personal','prop']){
   if(role==='prop')line.append(el('div',String(phase*100+number),'trade-number'));
   const {slot,account}=sampleSlot(role,phase),leg=pair?.legs?.find(item=>item.role===role),simLeg=simulated?.legs?.[role];
   const zone=el('div',undefined,'phase-slot-zone '+role+(slot?.locked?' locked':''));
   const pnl=simulation?(simLeg?money(numCash(simLeg.net),account?.currency):'—'):(leg?.net==null?'—':show(leg.net));
   zone.append(el('small',role.toUpperCase()),el('span',pnl,'row-opening'));line.append(zone);
   const side=el('div',undefined,'side '+role);
   side.append(row('Account',account?.Name),row('State',simulation?(simLeg?'Simulated':'Unavailable'):leg?.status),row('Net P/L',pnl));
   if(!simulation)side.append(row('Floating',leg?.floating),row('Closed',leg?.closed),row('Reason',leg?.reason));
   grid.append(side);
  }
  summary.append(line,el('small',state||'No verified record','trade-status'));trade.append(summary,grid);
  if(planView==='allocated')body.append(line);else body.append(trade);
 }
 column.append(body);
 if(simulation&&forecast.ledger)for(const [role,side] of Object.entries(forecast.ledger.sides))column.append(row(role.toUpperCase()+' simulated ending balance',money(numCash(side.balance),side.currency)));
 return column;
}

function planColumn(phase,simulation){
 const column=el('section',undefined,'phase-column expanded'+(simulation?' simulator-column':''));
 const title=simulation?'Simulator':'Phase 0'+phase;
 column.append(el('div',title,'phase-column-header'));
 const rows=executionRows(phase);
 const accounts=['personal','prop'].map(role=>sampleSlot(role,phase));
 const canSimulate=accounts.every(item=>item.slot?.locked&&item.account);
 const forecast={ledger:simulation&&canSimulate?phaseLedger(phase):null,done:0,step:-1};
 if(simulation){
  if(!forecast.ledger){
   column.append(note('Lock two accounts with known balances in the same currency.'));
   return column;
  }
  column.append(note('Hypothetical five-pair path · current balances'));
 }else{
  for(const {account} of accounts){
   if(account)column.append(row(account.Name,money(account.balance,account.currency)));
  }
 }
 for(let number=1;number<=5;number++){
  const matches=rows.filter(item=>item.number===number);
  const pair=matches.length===1?matches[0]:null;
  if(simulation&&!forecast.result&&openSample(forecast,phase))settleSample(forecast,phase);
  const simulated=forecast.ledger?.closed[number-1];
  const trade=el('details',undefined,planView==='cards'?'standalone-trade-card':'allocation-integrated');
  trade.open=planView==='allocated';
  const state=simulation?(simulated?'Simulated':forecast.reason):pair?.status;
  trade.append(el('summary','Trade '+(phase*100+number)+' · '+(state||'No verified record')));
  for(const role of ['personal','prop']){
   const {slot,account}=sampleSlot(role,phase);
   const leg=pair?.legs?.find(item=>item.role===role);
   const result=simulation?(simulated?money(numCash(simulated.legs[role].net),account?.currency):'—')
    :[leg?.status,leg?.net,leg?.reason].filter(x=>x!=null).join(' · ');
   if(planView==='allocated')trade.append(row(role.toUpperCase(),account?account.Name+(slot.locked?' · Locked':' · Assigned'):'Unassigned'));
   trade.append(row(role.toUpperCase()+' result',result||'—'));
  }
  column.append(trade);
 }
 if(simulation){
  for(const [role,side] of Object.entries(forecast.ledger.sides)){
   column.append(row(role.toUpperCase(),money(numCash(side.balance),side.currency)));
  }
 }
 return column;
}

function renderPlan(){
 const phase=phases[currentProfile],target=$('sample-trades');
 target.dataset.planView=planView;
 $('planned-view').setAttribute('aria-pressed',String(planView==='allocated'));
 $('planned-view-cards').setAttribute('aria-pressed',String(planView==='cards'));
 $('planned-mini').textContent=profileLabel()+' · Phase 0'+phase+' · Active run records';
 if(candidate){const mini=$('planned-mini'),rows=executionRows(phase),latest=rows.filter(r=>Number.isInteger(r.number)).sort((a,b)=>b.number-a.number)[0];const planned=el('span',latest?'Last recorded trade '+(phase*100+latest.number):'No verified trade record');mini.replaceChildren(el('span','PERSONAL · '+money(sampleSlot('personal',phase).account?.balance,sampleSlot('personal',phase).account?.currency)),planned,el('span','PROP · '+money(sampleSlot('prop',phase).account?.balance,sampleSlot('prop',phase).account?.currency)));}
 const columns=candidate?[...([1,2,3].map(n=>{const col=candidatePlanColumn(n,false);col.classList.toggle('expanded',n===phase);const header=col.firstElementChild;header.replaceChildren(button('Phase 0'+n,()=>{phases[currentProfile]=n;updateView();}));return col;})),candidatePlanColumn(phase,true)]:[planColumn(phase,false),planColumn(phase,true)];
 if(inSlot){
  const route=$('day-route');
  const current=accountConfig?.execution?.runs?.[currentProfile];
  const rows=executionRows(phase);
  const steps=Array.from({length:5},(_,i)=>{
   const matches=rows.filter(p=>p.number===i+1);
   const item=matches.length===1?matches[0]:null;
   const step=el('span',String(100*phase+i+1),'step');
   step.title=item?.status||'No verified record';
   if(item?.legs?.length===2&&item.legs.every(l=>l.closed===true))step.classList.toggle('recorded',true);
   return step;
  });
  const label=$('view-label'),active=$('active-phase-label');
  label.textContent='P0'+phase;active.textContent=current?'Run · P0'+current.context.phase+' · '+current.state:
   'Active · '+show(accountConfig?.profile_plan?.profiles?.[currentProfile]?.active_phase);
  route.replaceChildren(label,...steps,active);
 }
 target.replaceChildren(...columns);
 renderSession();
}
$('planned-view').addEventListener('click',()=>{planView='allocated';renderPlan();});
$('planned-view-cards').addEventListener('click',()=>{planView='cards';renderPlan();});
$('overview-choice-box').addEventListener('toggle',()=>{
 if($('overview-choice-box').open){loadCatalogue();loadRisk();}
});
updateView();
poll();
loadAccounts();
loadChart();
loadMonitoring('history');

// A modal keeps account controls inert. No writes or shared live-chart state.
(function practiceReplay(){
 const modal=$('practice'), get=id=>$('pr-'+id);
 let frames=[], index=0, timer=null, generation=0, seed;
 function pause(){
  clearInterval(timer);timer=null;get('play').textContent='پخش';
 }
 function draw(){
  const method=get('method').value, visible=frames.slice(0,index+1);
  const frame=visible[index], bar=frame.bar, decision=frame[method];
  const high=Math.max(...visible.map(f=>f.bar.high)),low=Math.min(...visible.map(f=>f.bar.low));
  const y=p=>197-(p-low)*162/(high-low||1);
  const plot=sv('svg',{viewBox:'0 0 760 234',role:'img','aria-label':'کندل‌های فرضی یک دقیقه‌ای و سیگنال پراپ'});
  for(let n=0;n<=3;n++){
   const p=low+n*(high-low)/3;
   plot.append(sv('line',{x1:8,x2:680,y1:y(p),y2:y(p),stroke:'currentColor',opacity:.14}),
    sv('text',{x:686,y:y(p)+5,fill:'currentColor','font-size':15},p.toFixed(2)));
  }
  let count=0,last=-1;
  visible.forEach((f,i)=>{
   const b=f.bar,x=15+i*11.1,color=b.close>=b.open?'#119c80':'#e45361';
   plot.append(sv('line',{x1:x,x2:x,y1:y(b.high),y2:y(b.low),stroke:color}),
    sv('rect',{x:x-3.5,y:y(Math.max(b.open,b.close)),width:7,height:Math.max(1,Math.abs(y(b.open)-y(b.close))),fill:color}));
   if(f[method].sides){
    count++;
    if(i<index)last=i;
    const buy=f[method].sides[0]==='buy';
    plot.append(sv('text',{x,y:buy?y(b.low)+17:y(b.high)-7,'text-anchor':'middle',fill:'currentColor','font-size':12},buy?'▲':'▼'));
   }
  });
  get('plot').replaceChildren(plot);
  get('range').value=index+1;get('prev').disabled=!index;get('next').disabled=index===59;
  get('hit').disabled=!frames.some(f=>f[method].sides);
  get('time').textContent='کد '+seed+' · کندل '+(index+1)+' از ۶۰ · ساعت فرضی '+bar.openTime.slice(11,16)+' · بسته شدن '+bar.close.toFixed(2)+' · تعداد سیگنال '+count;
  const side=s=>s==='buy'?'خرید':'فروش';
  get('signal').textContent=decision.sides?'پراپ: '+side(decision.sides[0])+'  |  شخصی: '+side(decision.sides[1]):'صبر کنید · سیگنال تازه‌ای نیست';
  get('why').textContent=decision.reason==='M1_PENDING'?'این روش به سه کندل بسته نیاز دارد. به کندل بعدی بروید.':
   method==='spike'?(decision.sides?'کندل قوی است. پراپ هم‌جهت حرکت کندل است.':'بدنه یا محل بسته شدن برای یک حرکت قوی کافی نیست.'):
   (decision.sides?'بین کندل اول و سوم فاصله افتاده و کندل وسط قوی است. پراپ خلاف جهت حرکت است.':'شرط فاصله بین دو کندل و قدرت کندل میانی هم‌زمان برقرار نیست.');
  let effect='';
  if(last>=0){
   const delta=bar.close-visible[last].bar.close;
   const move=visible[last][method].sides[0]==='buy'?delta:-delta;
   effect='از سیگنال کندل '+(last+1)+' تا اینجا قیمت '+Math.abs(delta).toFixed(2)+' واحد '+(move===0?'تغییر کرده (بدون حرکت).':move>0?'به نفع پراپ و خلاف جهت شخصی حرکت کرده.':'به نفع شخصی و خلاف جهت پراپ حرکت کرده.');
  }
  get('effect').textContent=effect;
 }
 function seek(i){pause();index=i;draw();}
 function play(){
  if(timer)return pause();
  if(index===59)seek(0);
  get('play').textContent='مکث';
  timer=setInterval(()=>{index++;draw();if(index===59)pause();},Number(get('speed').value));
 }
 async function load(code){
  const id=++generation;pause();frames=[];get('run').hidden=true;get('plot').replaceChildren();
  if(!/^[1-9][0-9]{5}$/.test(code)){get('msg').textContent='کد شش رقمی معتبر وارد کنید.';return;}
  get('code').value=code;get('msg').textContent='در حال ساخت نمودار تمرینی…';
  try{
   const data=await read('/api/chart/practice/'+code);
   if(id!==generation)return;
   if(data.synthetic!==true||String(data.seed)!==code||data.frames.length!==60)throw Error();
   frames=data.frames;seed=code;get('msg').textContent='پخش را بزنید یا با نوار زیر نمودار یک کندل را انتخاب کنید.';
   seek(59);get('run').hidden=false;
  }catch(e){if(id===generation)get('msg').textContent='تمرین بارگذاری نشد. اتصال را بررسی کنید و دوباره تلاش کنید.';}
 }
 const random=()=>load(String(100000+crypto.getRandomValues(new Uint32Array(1))[0]%900000));
 $('practice-open').addEventListener('click',()=>{modal.showModal();random();});
 modal.addEventListener('close',()=>{generation++;pause();frames=[];get('run').hidden=true;get('plot').replaceChildren();get('code').value='';});
 get('exit').addEventListener('click',()=>modal.close());
 get('load').addEventListener('click',()=>load(get('code').value.trim().replace(/[۰-۹]/g,c=>String(c.charCodeAt(0)-1776))));
 get('random').addEventListener('click',random);
 get('method').addEventListener('change',()=>{if(frames.length)seek(index);});
 get('play').addEventListener('click',play);
 get('prev').addEventListener('click',()=>seek(Math.max(0,index-1)));
 get('next').addEventListener('click',()=>seek(Math.min(59,index+1)));
 get('reset').addEventListener('click',()=>seek(0));
 get('range').addEventListener('input',()=>seek(Number(get('range').value)-1));
 get('hit').addEventListener('click',()=>{const method=get('method').value,i=frames.findIndex((f,n)=>n>index&&f[method].sides);seek(i>=0?i:frames.findIndex(f=>f[method].sides));});
 get('speed').addEventListener('change',()=>{if(timer){pause();play();}});
})();

/* Mobile UI adapter for 27-13. No API calls, no new account/chain state.
   Reads the existing display model; forwards only to existing UI controls. */
(function(){
'use strict';
if(typeof matchMedia!=='function'||(candidate&&!candidate[2]))return;
const by=id=>document.getElementById(id);
const q=(sel,root=document)=>root.querySelector(sel);
const make=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
const btn=(text,label,cls='mobile-icon')=>{const b=make('button',cls,text);b.type='button';b.setAttribute('aria-label',label);b.title=label;return b;};
const put=(n,v)=>{v=String(v);if(n.textContent!==v)n.textContent=v;};
const mq=matchMedia(candidate?'all':'(max-width: 767px), (max-width: 1100px) and (max-height: 600px) and (pointer: coarse)');
const body=document.body, overview=by('overview'), header=q('.main-dashboard-header'), chart=by('chart-box'), chain=q('#overview .chain'), sessions=by('sessions37');
const nav=q('.dashboard-sidebar');
const top=make('div','mobile-only');top.id='mobile-topbar';
const navBtn=btn('☰','Open navigation'), systemBtn=btn('⚙','Show dashboard controls');
navBtn.setAttribute('aria-expanded','false');systemBtn.setAttribute('aria-expanded','false');
const brand=make('div','mobile-brand');brand.append(make('b',null,'Linux-MT5'),make('small',null,profileLabel()+(candidate?' · V3.0.3-M':' · 27-14')));
top.append(navBtn,brand,make('span','mobile-simulation','Monitor'),systemBtn);header.prepend(top);
const dismiss=btn('','Close navigation','mobile-only');dismiss.id='mobile-nav-dismiss';dismiss.hidden=true;body.append(dismiss);
const closeNav=btn('✕ Close','Close navigation','mobile-only');nav.prepend(closeNav);
function navigation(open){body.classList.toggle('mobile-nav-open',open);navBtn.setAttribute('aria-expanded',String(open));dismiss.hidden=!open;if(open)closeNav.focus();}
navBtn.onclick=()=>navigation(!body.classList.contains('mobile-nav-open'));dismiss.onclick=closeNav.onclick=()=>{navigation(false);navBtn.focus();};
nav.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>navigation(false)));
if(candidate){for(const [label,action] of [['Profile & Phase Settings',()=>{navigate('Overview');by('phase-selector-2715').scrollIntoView();}],['Models',()=>{navigate('Strategies');by('subtabs').children[1]?.click();}],['Risk Manager',()=>{navigate('Strategies');by('subtabs').children[2]?.click();}],['Trading Sessions',()=>{navigate('Overview');sessionsHead.setOpen(true);sessions.scrollIntoView();}]]){const link=btn(label,label,'secondary');link.onclick=()=>{navigation(false);action();};nav.append(link);}}
systemBtn.onclick=()=>{const on=body.classList.toggle('mobile-system-open');systemBtn.setAttribute('aria-expanded',String(on));};

const monitor=make('section','mobile-only');monitor.id='mobile-monitor';monitor.setAttribute('aria-label','Mobile chain monitor');
const status=make('div','mobile-status-card');
const headline=make('div','mobile-row');const phaseLabel=make('span','mobile-kicker','Phase —'), tradeLabel=make('span','mobile-kicker','Trade —');headline.append(phaseLabel,tradeLabel);
const state=make('strong',null,'Loading…');state.id='mobile-state';state.setAttribute('aria-live','polite');
const detail=make('div');detail.id='mobile-state-detail';
const route=make('div');route.id='mobile-route';route.setAttribute('aria-label','Trade progress');
for(let i=0;i<5;i++)route.append(make('span',null,'—'));
const metrics=make('div','mobile-metrics');
const daily=make('div'),dayValue=make('b',null,'—');daily.append(make('span',null,'Recorded closed pairs'),dayValue);
const losses=make('div'),lossValue=make('b',null,'—');losses.append(make('span',null,'Run strategy'),lossValue);metrics.append(daily,losses);
const hold=make('div');hold.id='mobile-hold';hold.textContent='Session filter · unavailable';
status.append(headline,state,detail,route,metrics,hold);
const accounts=make('div');accounts.id='mobile-accounts';const accountNodes={};
for(const role of ['personal','prop']){
 const card=make('article','mobile-account '+role);
 const row=make('div','mobile-row'),roleName=make('span','mobile-role',role.toUpperCase()),accountName=make('span','mobile-account-name','—');row.append(roleName,accountName);
 const equity=make('div','mobile-equity','Equity —');const balance=make('div','mobile-balance','—'),pnl=make('div','mobile-pnl','Closed P/L —'),slot=make('small',null,'Terminal —');
 card.append(row,balance,equity,pnl,slot);accounts.append(card);accountNodes[role]={accountName,balance,equity,pnl,slot};
}
monitor.append(status,accounts);overview.prepend(monitor);if(candidate){const controls=by('sample-controls');controls.classList.add('mobile-engine-controls');monitor.append(controls);}
function panelHeading(panel,label,defaultClosed,existingBody,existingToggle){
 const h=make('div','mobile-only mobile-panel-heading'),toggle=btn('','Toggle '+label,'mobile-collapse'),title=make('span',null,label),sub=make('span','mobile-sub');
 toggle.append(title,sub);h.append(toggle);panel.prepend(h);
 panel.classList.toggle('mobile-panel-closed',defaultClosed);
 toggle.setAttribute('aria-expanded',String(!defaultClosed));
 function setOpen(open){
  panel.classList.toggle('mobile-panel-closed',!open);toggle.setAttribute('aria-expanded',String(open));
  if(open&&existingBody?.hidden)existingToggle?.click();
  if(panel===chart&&open)requestAnimationFrame(()=>{if(!by('chart-body').hidden)renderChart();});
 }
 toggle.onclick=()=>{
  if(panel===chart&&chart.classList.contains('mobile-fullscreen'))fullscreen(false);
  setOpen(panel.classList.contains('mobile-panel-closed'));
 };
 return {h,toggle,sub,setOpen};
}
const chartHead=panelHeading(chart,'Market Chart',false,by('chart-body'),by('chart-toggle'));
const chartMenu=btn('⋯','Chart controls','mobile-icon mobile-chart-tools-button'),full=btn('⛶','Expand chart fullscreen');
full.id='mobile-chart-full';chartHead.h.append(chartMenu,full);
chartMenu.setAttribute('aria-expanded','false');
chartMenu.onclick=()=>{chartHead.setOpen(true);const on=chart.classList.toggle('mobile-tools-open');chartMenu.setAttribute('aria-expanded',String(on));};
function fullscreen(on){
 if(on){chartHead.setOpen(true);navigation(false);}
 chart.classList.toggle('mobile-fullscreen',on);body.classList.toggle('mobile-chart-full',on);
 full.textContent=on?'✕':'⛶';full.title=on?'Exit fullscreen chart':'Expand chart fullscreen';full.setAttribute('aria-label',full.title);
 requestAnimationFrame(()=>{if(mq.matches&&currentPage==='Overview'&&!by('chart-body').hidden)renderChart();});
}
full.onclick=()=>fullscreen(!chart.classList.contains('mobile-fullscreen'));
const planHead=panelHeading(chain,'Planned Trades',true,by('chain-content'),by('planned-toggle'));
const planTools=btn('⋯','Trade view and controls');planTools.setAttribute('aria-expanded','false');planHead.h.append(planTools);
planTools.onclick=()=>{planHead.setOpen(true);const on=chain.classList.toggle('mobile-tools-open');planTools.setAttribute('aria-expanded',String(on));};
const sessionsHead=panelHeading(sessions,'Trading Sessions',true,by('ts-body'),by('ts-toggle'));
const roleHeads={};for(const r of ['personal','prop'])roleHeads[r]=panelHeading(q('#overview>.role-column.'+r),r.toUpperCase()+' terminal & accounts',true);
const phasePicker=make('div','mobile-only');phasePicker.id='mobile-phase-picker';const phaseButtons=[];
for(const n of [1,2,3]){
 const b=btn('P0'+n,'View Phase 0'+n,'secondary');phaseButtons.push(b);
 b.onclick=()=>{by('sample-trades').classList.remove('mobile-reference');if(phases[currentProfile]!==n){const original=q('[data-phase="'+n+'"]');original?.click();}schedule();};
 phasePicker.append(b);
}
const sim=btn('Simulator','View reference simulator','secondary');sim.onclick=()=>{by('sample-trades').classList.toggle('mobile-reference');schedule();};phasePicker.append(sim);
q('.planned-phases').prepend(phasePicker);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&mq.matches&&!by('practice').open){if(chart.classList.contains('mobile-fullscreen'))fullscreen(false);else if(body.classList.contains('mobile-nav-open'))navigation(false);else if(body.classList.contains('mobile-system-open'))systemBtn.click();}});

let queued=false;
function schedule(){if(!mq.matches||queued)return;queued=true;requestAnimationFrame(()=>{queued=false;update();});}
function update(){
 if(!mq.matches)return;
 if(currentPage!=='Overview'){if(chart.classList.contains('mobile-fullscreen'))fullscreen(false);return;}
 const viewPhase=phases[currentProfile], execution=accountConfig?.execution;
 const run=execution?.runs?.[currentProfile];
 const phase=run?.context?.phase??accountConfig?.profile_plan?.profiles?.[currentProfile]?.active_phase;
 const rows=phase?executionRows(phase):[];
 const resolved=rows.filter(r=>r.legs?.length===2&&r.legs.every(l=>l.closed===true));
 const latest=[...rows].sort((a,b)=>b.number-a.number)[0];
 const blockers=[run?.reason,...(execution?.readiness?.[currentProfile]?.blockers||[])].filter(Boolean);
 put(brand.lastElementChild,profileLabel()+(candidate?' · V3.0.3-M':' · 27-14'));
 put(phaseLabel,phase?'Active phase 0'+phase:'Active phase unavailable');
 put(tradeLabel,latest?'Last record · '+(phase*100+latest.number):'Trade —');
 put(state,run?.state||(execution?'No active run':'Execution unavailable'));
 put(detail,[run?.strategy,latest?.status,...new Set(blockers)].filter(Boolean).join(' · ')||'No additional evidence');
 status.dataset.tone=blockers.length?'hold':'idle';
 for(let i=0;i<5;i++){
  const c=route.children[i], matches=rows.filter(r=>r.number===i+1);
  const item=matches.length===1?matches[0]:null;
  c.dataset.state=item&&resolved.includes(item)?'closed':item?.status==='open'?'open':'planned';
  put(c,(c.dataset.state==='closed'?'✓ ':'')+(phase?phase*100+i+1:'—'));
  c.title=item?.status||'No verified record';
 }
 const history=monitoringData.history?.[run?.backend==='local'?'local':'broker'];
 put(dayValue,run&&history?.available?resolved.length+(history.truncated?' recorded':''):'—');
 put(lossValue,run?.strategy||'—');
 const session=statusData?.session?.active, news=run?.news_hold;
 const filter=(session==null?'Session unknown':session?'Session open':'Session hold')+' · '+(news==null?'News unknown':news?'News hold':'News clear');
 hold.dataset.hold=String(session===false||news===true);
 put(hold,filter+' · Filters only');put(sessionsHead.sub,filter);
 for(const r of ['personal','prop']){
  const n=accountNodes[r], host=statusData?.roles?.[r]?.account;
  const {slot,account}=phase?sampleSlot(r,phase):{};
  const last=[...resolved].sort((a,b)=>b.number-a.number)[0];
  const net=last?.legs.find(l=>l.role===r)?.net;
  put(n.accountName,account?.Name||(host?'Host account':'No verified slot'));
  put(n.balance,account?money(account.balance,account.currency):host?.verified===true&&host.stale===false?money(host.balance,host.currency):'—');
  put(n.equity,'Equity · '+(account && account.kind==='internal'?'Unavailable':host?.verified===true&&host.stale===false&&(!account||account.host_binding===r)?money(host.equity,host.currency):'—'));
  put(n.pnl,'Last pair P/L · '+(net??'—'));
  n.pnl.classList.toggle('mobile-positive',Number(net)>0);
  n.pnl.classList.toggle('mobile-negative',Number(net)<0);
  const connected=host?.verified===true&&host.stale===false?host.connected:null;
  put(n.slot,'Host · '+(connected==null?'Unverified':connected?'Connected':'Disconnected'));
  const viewed=sampleSlot(r,viewPhase);
  put(roleHeads[r].sub,viewed.account?viewed.account.Name+(viewed.slot.locked?' · Locked':' · Assigned'):'Phase 0'+viewPhase);
 }
 put(chartHead.sub,'XAUUSD M1 · '+(dual?'Dual':by('chart-role').value.toUpperCase()));
 put(planHead.sub,'View phase 0'+viewPhase);
 const reference=by('sample-trades').classList.contains('mobile-reference');
 phaseButtons.forEach((b,i)=>b.setAttribute('aria-pressed',String(!reference&&viewPhase===i+1)));
 sim.setAttribute('aria-pressed',String(reference));
}
const observer=new MutationObserver(schedule);
by('chart-role').addEventListener('change',schedule);
for(const b of document.querySelectorAll('[data-chart-mode]'))b.addEventListener('click',schedule);
for(const id of ['sample-trades','personal-runtime','prop-runtime','session-window','view-label','chart-content','overview-choice-summary']){
 const n=by(id);if(n)observer.observe(n,{childList:true,subtree:true,characterData:true});
}
observer.observe(overview,{attributes:true,attributeFilter:['hidden']});
function layout(){
 if(mq.matches){
  if(!body.classList.contains('mobile-ui')){body.classList.add('mobile-ui');}
  if(!chart.classList.contains('mobile-panel-closed')&&by('chart-body').hidden&&currentPage==='Overview')by('chart-toggle').click();
  schedule();
 }else if(body.classList.contains('mobile-ui')){
  navigation(false);fullscreen(false);body.classList.remove('mobile-ui','mobile-system-open');systemBtn.setAttribute('aria-expanded','false');
  if(currentPage==='Overview'&&!by('chart-body').hidden)requestAnimationFrame(renderChart);
 }
}
if(mq.addEventListener)mq.addEventListener('change',layout);else mq.addListener(layout);
layout();
})();
