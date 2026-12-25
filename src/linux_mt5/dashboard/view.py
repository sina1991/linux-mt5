"""Static assets. All service data is rendered as text, never as markup."""
HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Linux-MT5 Dashboard</title><link rel="stylesheet" href="/app.css"><script defer src="/app.js"></script></head>
<body><main><header><div><h1>Linux-MT5</h1><p>Management dashboard · Read only</p></div><div class="pill">Trading disabled</div></header>
<section class="toolbar"><span id="health" role="status">Connecting…</span><button id="refresh">Refresh</button></section>
<div id="roles" class="roles"></div><section class="panel"><h2>Clock evidence</h2><p id="clock">Unknown</p></section>
<section class="toolbar"><h2>Configuration</h2><button id="catalogue-refresh">Load catalogue</button></section>
<div id="catalogue" class="catalogue"><p>Catalogue is loaded on demand.</p></div>
</main></body></html>"""

CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#162338;font:15px system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:36px 24px}header,.toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px}
h1{font-size:30px;margin:0}h2{font-size:17px;margin:0 0 14px}p{color:#536276;margin:8px 0}
.pill{background:#e2eee9;color:#205943;padding:8px 12px;border-radius:20px;font-weight:600;white-space:nowrap}
.toolbar{margin:24px 0 12px}.roles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.panel{background:white;border:1px solid #dfe5ec;border-radius:12px;padding:20px;margin-bottom:12px;overflow-wrap:anywhere}
.metrics{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0}.metric small{display:block;color:#536276}.metric strong{display:block;font-size:26px;font-variant-numeric:tabular-nums}
dl{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0 0}dt{color:#536276}dd{margin:0;text-align:right}
button{border:1px solid #bcc8d8;border-radius:8px;background:white;padding:9px 14px;font:inherit;cursor:pointer}button:disabled{opacity:.5;cursor:wait}
table{width:100%;border-collapse:collapse;text-align:left}th,td{padding:9px;border-bottom:1px solid #e6ebf0}th{color:#536276;font-weight:600}.scroll{overflow-x:auto}
@media(max-width:640px){main{padding:20px 12px}.roles{grid-template-columns:1fr}header{align-items:flex-start}.metric strong{font-size:22px}}"""

JS = """'use strict';
const byId=id=>document.getElementById(id);
let token=location.hash.slice(1);
if(token){sessionStorage.setItem('mt5-preview-token',token);history.replaceState(null,'',location.pathname);}
else{token=sessionStorage.getItem('mt5-preview-token')||'';}
function el(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=String(text);if(cls)node.className=cls;return node;}
const show=v=>v===null||v===undefined?'Unknown':v===true?'Yes':v===false?'No':String(v);
const money=(value,cur)=>typeof value==='number'?value.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})+' '+(cur||''):'Unknown';
function roleCard(role,data){const a=data.account;const card=el('section',undefined,'panel');
card.append(el('h2',role.toUpperCase()),el('p',a.verified?'Verified snapshot':a.stale?'Stale or unavailable snapshot':'Unverified snapshot'));
const metrics=el('div',undefined,'metrics');for(const key of ['balance','equity']){const m=el('div',undefined,'metric');m.append(el('small',key==='balance'?'Balance':'Equity'),el('strong',money(a[key],a.currency)));metrics.append(m);}card.append(metrics);
const details=el('dl');for(const [k,v] of [['Connected',a.connected],['Dry run',a.dry_run],['Terminal',data.terminal.state],['Ownership verified',data.terminal.ownership_verified],['Observer',data.observer.state],['Watchdog',data.watchdog.state]])details.append(el('dt',k),el('dd',show(v)));card.append(details);return card;}
async function read(path){const response=await fetch(path,{cache:'no-store',headers:{Authorization:'Bearer '+token}});const body=await response.json();if(!response.ok||!body.ok)throw Error('Unavailable');return body.data;}
let pending=false;
async function refresh(){if(pending)return;pending=true;byId('refresh').disabled=true;try{const data=await read('/api/status');byId('roles').replaceChildren(...Object.entries(data.roles).map(([role,info])=>roleCard(role,info)));byId('clock').textContent=show(data.clock.clock_health)+' · '+show(data.clock.blocking_reason||data.clock.error);byId('health').textContent='Updated '+new Date(data.observed_unix*1000).toLocaleTimeString();}catch(e){byId('health').textContent='Status unavailable · retrying';byId('roles').replaceChildren();byId('clock').textContent='Unknown';}finally{pending=false;byId('refresh').disabled=false;}}
function table(title,section,keys){const panel=el('section',undefined,'panel');panel.append(el('h2',title));if(!section.available||!section.items.length){panel.append(el('p',section.available?'No records':'Unavailable or permission required'));return panel;}const wrap=el('div',undefined,'scroll');const table=el('table');const head=el('thead');const header=el('tr');for(const key of keys)header.append(el('th',key));head.append(header);table.append(head);const body=el('tbody');for(const item of section.items){const tr=el('tr');for(const key of keys)tr.append(el('td',show(item[key])));body.append(tr);}table.append(body);wrap.append(table);panel.append(wrap);return panel;}
async function catalogue(){const button=byId('catalogue-refresh');button.disabled=true;try{const d=await read('/api/catalogue');byId('catalogue').replaceChildren(table('Accounts',d.accounts,['number','Name','Role','active_role','verified']),table('Models',d.models,['id','name','type','strategy','symbol','state']),table('Strategies',d.strategies,['name','capability','symbol','timeframe']));}catch(e){byId('catalogue').replaceChildren(el('p','Catalogue unavailable'));}finally{button.disabled=false;}}
byId('refresh').addEventListener('click',refresh);byId('catalogue-refresh').addEventListener('click',catalogue);
async function poll(){if(!document.hidden){await refresh();}setTimeout(poll,5000);}poll();
"""
