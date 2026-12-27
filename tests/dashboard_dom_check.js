// Dependency-free browser-logic harness. It tests the actual packaged JS against
// a minimal DOM contract; it is not a CSS/real-browser visual test.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.join(__dirname,'../src/linux_mt5/dashboard/assets');
const candidate=process.argv.find(x=>/^2715-(blue|yellow)(-mobile)?\.html$/.test(x));
const html=fs.readFileSync(path.join(root,candidate||'index.html'),'utf8');
class Node {
 constructor(tag='div',attributes={}) {
  this.tagName=tag;this.attrs=attributes;this.children=[];this.handlers={};this.textContent='';this.hidden=false;this.disabled=false;
  this.dataset={};for(const [k,v] of Object.entries(attributes))if(k.startsWith('data-'))this.dataset[k.slice(5)]=v;
  this.classList={values:new Set((attributes.class||'').split(' ')),contains:key=>this.classList.values.has(key),toggle:(key,flag)=>{if(flag===undefined)flag=!this.classList.values.has(key);flag?this.classList.values.add(key):this.classList.values.delete(key);return flag;}};
  this.style={setProperty:()=>{}};this.clientWidth=1300;
 }
 append(...children){this.children.push(...children);}
 replaceChildren(...children){this.children=children;}
 get firstElementChild(){return this.children[0];}
 get lastElementChild(){return this.children.at(-1);}
 setAttribute(k,v){this.attrs[k]=v;}
 removeAttribute(k){delete this.attrs[k];}
 addEventListener(k,f){this.handlers[k]=f;}
 click(){this.handlers.click?.({});}
 querySelector(s){return this.children.find(x=>x.tagName===s)||(s==='details'?null:new Node());}
 querySelectorAll(s){return this.children.filter(x=>x.tagName===s);}
 getContext(){return {beginPath(){},moveTo(){},lineTo(){},stroke(){},fillRect(){}};}
 getBoundingClientRect(){return {width:245,left:0,right:1300};}
}
const all=[],byId=new Map();
for(const m of html.matchAll(/<([a-z][\w-]*)([^<>]*)>/gi)){
 const attrs=Object.fromEntries([...m[2].matchAll(/([\w-]+)="([^"]*)"/g)].map(a=>[a[1],a[2]]));
 const n=new Node(m[1],attrs);all.push(n);if(attrs.id)byId.set(attrs.id,n);
}
const get=id=>byId.get(id);
const select=s=>s.startsWith('[data-')?all.filter(n=>Object.hasOwn(n.attrs,s.slice(1,-1))):s==='.splitter'?all.filter(n=>n.attrs.class?.startsWith('splitter')):[];
const phase=n=>select('[data-phase]').find(x=>x.dataset.phase===String(n));
const profile=n=>select('[data-profile]').find(x=>x.dataset.profile===n);
const tab=n=>select('[data-tab]').find(x=>x.dataset.tab===n);
const doc={body:new Node(),hidden:false,getElementById:get,createElement:t=>new Node(t),createElementNS:(_,tag)=>new Node(tag),querySelectorAll:select,querySelector:()=>new Node(),addEventListener:()=>{}};
const payload={roles:{personal:{account:{balance:450,verified:true,stale:false}},prop:{account:{balance:6000,verified:true,stale:false}}},clock:{clock_health:'unknown'},observed_unix:1};
let calls=[];
const managed=process.argv.includes('--shared-managed');
const shared=managed||process.argv.includes('--shared');
payload.account_management=managed;
const ctx={document:doc,location:{hash:shared?'':'#test',pathname:candidate?'/linux-mt5/'+candidate:shared?'/linux-mt5/':'/'},history:{replaceState(){}},sessionStorage:{setItem(){},getItem(){return 'test';}},performance:{now:()=>1},setTimeout(){},
 fetch:async(p,opts)=>{
  if(shared){
   if(!p.startsWith('/linux-mt5/')||opts.headers.Authorization)throw Error('Invalid shared request');
   p=p.slice('/linux-mt5'.length);
  }
  calls.push([p,opts]);
  const available=items=>({available:true,items});
  const inventory={
   personal:{positions:available([{symbol:'PERSONAL fixture'}]),orders:available([])},
   prop:{positions:{available:false,items:[]},orders:available([{symbol:'PROP fixture'}])}
  };
  const responses={
   '/api/status':payload,
   '/api/accounts':{accounts:[],slots:{},revision:3},
   '/api/catalogue':{accounts:available([{Name:'<script>unsafe</script>'}]),
                     models:available([{name:'Model fixture'}]),
                     strategies:available([{id:'spike',name:'Strategy fixture',capability:'signal-only',symbol:'XAUUSD',timeframe:'M1',version:'1.0'}])},
   '/api/chart':{roles:{
    personal:available([{openTime:'2025-01-03T22:00:00+00:00',open:2000,high:2002,low:1999,close:2000}]),
    prop:available([{openTime:'2025-01-03T22:00:00+00:00',open:2000,high:2002,low:1999,close:2001}])
   }},
   '/api/monitor/exposure':{roles:inventory}
  };
  return {ok:true,json:async()=>({schema_version:'2.2',ok:true,data:responses[p]||{}})};
 }};

vm.runInNewContext(fs.readFileSync(path.join(root,'app.js'),'utf8'),ctx);
if(candidate){assert.equal(vm.runInContext('currentProfile',ctx),candidate.includes('blue')?'blue':'yellow');assert.equal(vm.runInContext('shared',ctx),true);assert.equal(get('sample-controls').children.length,1);setImmediate(()=>{assert.ok(calls.some(([p])=>p==='/api/status'));assert.ok(calls.every(([,opts])=>!opts.method));assert.equal(calls.some(([p])=>p==='/api/accounts'),managed);console.log('27-15 candidate DOM contract passed',candidate,managed?'managed':'read-only');});}else{
assert.equal(profile('yellow').attrs['aria-pressed'],'true');
phase(2).click();profile('blue').click();assert.equal(phase(1).attrs['aria-pressed'],'true');
phase(3).click();profile('yellow').click();assert.equal(phase(2).attrs['aria-pressed'],'true');
get('layout-lock').click();assert.equal(get('layout-lock').attrs['aria-pressed'],'true');
get('settings-toggle').click(); // actual markup starts hidden; harness only tests routing below.
tab('Time Manager').click();assert.equal(get('tab-title').textContent,'Time Manager');
tab('History').click();assert.equal(get('tab-title').textContent,'History & Reports');assert.equal(get('subtabs').children.length,2);
tab('Accounts').click();assert.equal(get('subtabs').children.length,2);
if(shared)assert.match(get('tab-content').children[0].textContent,/read-only/);
else {
 assert.equal(get('tab-content').children[0].children.length,4);
 assert.ok(get('tab-content').children[0].children.every(b=>b.disabled));
}
for(const page of ['Accounts','Strategies','History','Performance','Services','General Settings']){tab(page).click(); for(const sub of get('subtabs').children)sub.click();}
tab('Overview').click();assert.equal(get('overview').hidden,false);assert.equal(get('tab-placeholder').hidden,true);
get('chart-toggle').click();assert.equal(get('chart-body').hidden,true);
// Inject the management response into the already loaded script context.
// A phase-view click must not send a mutation or change the persisted active phase.
if(!shared){
vm.runInContext(`accountConfig={accounts:[],slots:{},revision:0,profile_plan:{revision:1,profiles:{yellow:{active_phase:1,chain_id:null},blue:{active_phase:3,chain_id:null}},chains:{},events:[]},phase_policy:{1:{target_percent:'8',trade_risk_percent:'2'}}};updateView();`,ctx);
assert.ok(get('active-phase-label').textContent.includes('Active: Phase 01'));
const beforeCalls=calls.length;
phase(3).click();
assert.ok(get('active-phase-label').textContent.includes('Viewing Phase 03'));
assert.equal(calls.length,beforeCalls);
assert.ok(phase(1).classList.contains('saved-active'));
profile('blue').click();
assert.ok(get('active-phase-label').textContent.includes('Active: Phase 03'));
assert.equal(calls.length,beforeCalls);

}
const rendered=node=>[node.textContent,...node.children.map(rendered)].join(' ');
setImmediate(async()=>{
 for(const key of ['exposure','reports','services','events','performance','time','history']){
  assert.ok(calls.some(([p])=>p==='/api/monitor/'+key),key);
 }
 for(const route of ['/api/catalogue','/api/risk'])assert.ok(calls.some(([p])=>p===route),route);
 assert.equal(calls.some(([p])=>p==='/api/accounts'),!shared||managed);
 assert.ok(calls.every(([,opts])=>!opts.method&&
  (shared?!opts.headers.Authorization:opts.headers.Authorization==='Bearer test')));
 assert.match(rendered(get('personal-runtime')),/450/);
 assert.match(rendered(get('prop-runtime')),/6,000/);
 assert.match(rendered(get('chart-content')),/Close 2000/);
 get('chart-role').value='prop';
 get('chart-role').handlers.change();
 assert.match(rendered(get('chart-content')),/Close 2001/);
 get('chart-role').value='dual';
 get('chart-role').handlers.change();
 const dualChart=rendered(get('chart-content'));
 assert.match(dualChart,/PERSONAL.*Close 2000/);
 assert.match(dualChart,/PROP.*Close 2001/);
 tab('Accounts').click();
 if(shared&&!managed)assert.match(rendered(get('tab-content')),/<script>unsafe<\/script>/);
 if(managed){
  assert.match(rendered(get('tab-content')),/Create Account/);
  assert.equal(await vm.runInContext("accountAction('engine-pause',{profile:'blue'})",ctx),true);
  const post=calls.find(([,opts])=>opts.method==='POST');
  assert.equal(post[0],'/api/accounts');
  assert.equal(post[1].headers.Authorization,undefined);
  assert.deepEqual(JSON.parse(post[1].body),{action:'engine-pause',profile:'blue',revision:3});
 }
 get('subtabs').children[1].click();
 const exposure=rendered(get('tab-content'));
 assert.match(exposure,/PERSONAL fixture/);
 assert.match(exposure,/PROP fixture/);
 assert.match(exposure,/Data unavailable/);
 assert.match(exposure,/No records/);
 tab('Strategies').click();
 assert.match(rendered(get('tab-content')),/Strategy fixture/);
 get('subtabs').children[1].click();
 assert.match(rendered(get('tab-content')),/Model fixture/);
 vm.runInContext("details('personal',null)",ctx);
 assert.match(rendered(get('personal-runtime')),/Unavailable/);
 assert.doesNotMatch(rendered(get('personal-runtime')),/Verified/);
 console.log('V39 DOM contract passed');
});

}
