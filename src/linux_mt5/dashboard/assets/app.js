'use strict';
// V39 presentation only. All dynamic service fields are inserted as text.
const $=id=>document.getElementById(id);
function el(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;}
const observedAt=seconds=>Number.isFinite(seconds)&&seconds>0?new Date(seconds*1000).toLocaleString():null;
const show=v=>v===null||v===undefined?'Unknown':v===true?'Yes':v===false?'No':String(v);
const money=(v,c)=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+(c?' '+c:''):'Unknown';
const shared=location.pathname==='/linux-mt5/';
let token=shared?'':location.hash.slice(1);
if(!shared){
try{
 if(token)sessionStorage.setItem('mt5-preview-token',token);
 else token=sessionStorage.getItem('mt5-preview-token')||'';
}catch(e){/* A fragment can still authenticate when browser storage is disabled. */}
if(location.hash)history.replaceState(null,'',location.pathname);
}
let currentProfile='yellow',currentPage='Overview',currentSub='',statusData=null,catalogueData=null,riskData=null;
const monitoringData={}, monitoringPending=new Set(), httpSamples=[];
let refreshSeconds=5;
try{const saved=Number(localStorage.getItem('mt5-refresh-seconds'));if([5,10,30].includes(saved))refreshSeconds=saved;}catch(e){}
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
 renderSlots();renderPhasePlanning();renderModelChoice();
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
 interval.addEventListener('change',()=>{refreshSeconds=Number(interval.value);try{localStorage.setItem('mt5-refresh-seconds',String(refreshSeconds));}catch(e){}});
 return [card('Dashboard',[row('Access',shared?(sharedManagement?'Shared Login · owner controls':'Shared Login · read-only'):'Loopback / SSH tunnel'),row('Profile scope','Local view'),row('Account changes',accountConfig?'Authorized configuration helper':'Unavailable'),row('Trade authorization','Unavailable'),el('label','Refresh interval'),interval,note('Preference saved in this browser only.')]),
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
function renderPage(){
 if(currentPage==='Overview')return;
 const target=$('tab-content'),c=catalogueData,s=statusData;
 let results=[];
 switch(currentSub||currentPage){
 case 'Account Catalogue':
  results=accountPage(c);break;
 case 'Strategy Catalogue':results=[table(c?.strategies,[['Strategy','name'],['Capability','capability'],['Symbol','symbol'],['Timeframe','timeframe']])];break;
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
  if(request.action==='terminal-release')message(request.role.toUpperCase()+' terminal stopped. Account record retained.');
  else if(request.action==='terminal-start')message(request.role.toUpperCase()+' terminal started. Verify observer status.');
  else message(request.action==='create'?'Internal account created. Select mt5-linux in Add Account.':request.action==='engine-pause'?'Pause requested. Pending exposure is not yet verified empty.':request.action==='engine-launch'?'Background launch requested; verify service status.':'Saved. No runtime binding changed.');
  await loadAccounts();return true;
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
  const reason=item.reasons[key];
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
 if(!p){label.textContent='Active phase unavailable';target.replaceChildren();return;}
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
function terminalControls(){
 const controls=el('div',undefined,'subtabs');
 for(const role of ['prop','personal']){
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
 $('overview').hidden=!overview;document.querySelector('.mode-heading').hidden=!overview;$('scope').hidden=!overview;$('tab-placeholder').hidden=overview;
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
function renderRoleChart(role){
 const panel=el('section',undefined,'market-role');
 const account=statusData?.roles?.[role]?.account;
 const state=account?.verified===true&&account.stale===false
  ?(account.connected===true?'Connected':account.connected===false?'Disconnected':'Unknown'):'Unverified';
 panel.append(el('strong',role.toUpperCase()),note(state));
 const section=chartData?.roles?.[role];
 const bars=(section?.items||[]).filter(bar=>[bar.open,bar.high,bar.low,bar.close].every(Number.isFinite));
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
 const roles=selected==='dual'?['personal','prop']:[selected||'personal'];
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
 accountConfig=null;accountEditor=null;profileLoaded=false;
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
 if(currentSub!=='Account Catalogue'&&currentPage!=='General Settings')renderPage();pending=false;$('refresh').disabled=false;
}
async function loadCatalogue(){
 if(loadingCatalogue)return;loadingCatalogue=true;$('catalogue-refresh').disabled=true;
 try{catalogueData=await read('/api/catalogue');}catch(e){catalogueData=null;}
 loadingCatalogue=false;$('catalogue-refresh').disabled=false;if(usesCatalogue()&&!accountEditor)renderPage();
}
async function loadRisk(){if(loadingRisk)return;loadingRisk=true;try{riskData=await read('/api/risk');}catch(e){riskData=null;}loadingRisk=false;if(currentSub==='Risk Manager')renderPage();}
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
$('refresh').addEventListener('click',()=>{refresh();loadCurrentSection();if(currentPage==='Overview'){loadAccounts();loadChart();}});
$('catalogue-refresh').addEventListener('click',loadCurrentSection);
async function poll(){if(!document.hidden){await refresh();}setTimeout(poll,refreshSeconds*1000);}
document.addEventListener('visibilitychange',()=>{if(!document.hidden){statusData=null;for(const role of ['personal','prop'])details(role,null);refresh();}});
updateView();poll();loadAccounts();loadChart();
