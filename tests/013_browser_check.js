/* Run with Node + Playwright/Chromium. Only synthetic HTTP test responses,
   never connects to a broker or VPS. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',headless:true,args:['--no-sandbox']});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[],posts=[];page.on('pageerror',e=>errors.push(e.message));
 let registered=false,bound=false,stale=false,active=false,job=null;
 page.on('dialog',dialog=>dialog.accept());
 const now=()=>Date.now()/1000;
 const plan={revision:1,profiles:{yellow:{active_phase:1,chain_id:null},blue:{active_phase:1,chain_id:null}},chains:{},events:[]};
 const account=()=>({number:'42',Name:'Fixture account',Type:'Broker',Server:'Fixture server',Login:'123456',kind:'broker',host_binding:bound?'personal':null,verified:bound&&!stale,balance:bound&&!stale?1234.56:null,currency:bound?'USD':null,observed_unix:stale?now()-60:now()});
 const snapshot=role=>({account:{balance:1234.56,equity:1240.78,currency:'USD',connected:bound&&active&&role==='personal',verified:bound&&active&&!stale&&role==='personal',stale:stale||!bound||!active||role!=='personal',observed_unix:stale?now()-60:now()},terminal:{state:bound&&active&&role==='personal'?'active':'inactive',ownership_verified:bound&&active&&!stale&&role==='personal'},observer:{state:'inactive'},watchdog:{state:'inactive'}});
 await page.route('https://fixture.invalid/linux-mt5/**',async route=>{
 const name=new URL(route.request().url()).pathname.split('/linux-mt5/')[1];
 if(name.startsWith('013')){const type=name.endsWith('.html')?'text/html':name.endsWith('.css')?'text/css':'text/javascript';return route.fulfill({contentType:type,headers:{'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self';"},body:fs.readFileSync(path.join(__dirname,'../src/linux_mt5/dashboard/assets',name))});}
 let data={};
 if(route.request().method()==='POST'){const body=route.request().postDataJSON();posts.push(body.action);
 if(body.action==='add'){assert.equal(body.password,'fixture-only');registered=true;}
 else{assert.ok(['terminal-connect','terminal-release-job'].includes(body.action));assert.equal(body.confirm_quiesced,true);assert.equal(body.number,'42');job={action:body.action,role:body.role,number:body.number,request_id:body.request_id,state:'queued'};data={available:true,job,trading_authorized:false};}}
 else if(name==='api/status')data={roles:{personal:snapshot('personal'),prop:snapshot('prop')},clock:{},observed_unix:now(),account_management:true};
 else if(name==='api/account-control')data={available:true,job,trading_authorized:false};
 else if(name==='api/accounts')data={revision:1,accounts:registered?[account()]:[],slots:{},pending_internal:[],profile_plan:plan,execution:{runs:{},readiness:{}},phase_policy:{}};
 else if(name==='api/monitor/exposure')data={roles:{}};
 else if(name==='api/chart')data={roles:{}};
 return route.fulfill({contentType:'application/json',body:JSON.stringify({schema_version:'2.2',ok:true,data})});
 });
 await page.goto('https://fixture.invalid/linux-mt5/013.html');
 await page.getByRole('button',{name:'+ Add Broker',exact:true}).waitFor();
 await page.getByRole('button',{name:'+ Add Broker',exact:true}).click();
 const form=page.locator('.account-form');
 await form.locator('input').nth(0).fill('Fixture account');
 await form.locator('input').nth(2).fill('Fixture server');
 await form.locator('input').nth(3).fill('123456');
 await form.locator('input[type=password]').fill('fixture-only');
 await form.getByRole('button',{name:'Save',exact:true}).click();
 await page.getByText('Fixture account',{exact:true}).first().waitFor();
 assert.deepEqual(posts,['add']);
 await page.getByRole('button',{name:'Connect PERSONAL',exact:true}).click();
 await page.locator('#personal-terminal').getByText(/queued/).waitFor();
 assert.deepEqual(posts,['add','terminal-connect']);
 bound=true;active=true;job.state='verified';await page.locator('#refresh').click();
 await page.locator('#personal-terminal').getByText('● Connected · verified',{exact:true}).waitFor();
 await page.locator('#personal-terminal').getByText('1,234.56 USD',{exact:true}).waitFor();
 await page.locator('#personal-terminal').getByText('Equity 1,240.78 USD',{exact:true}).waitFor();
 stale=true;await page.locator('#refresh').click();
 await page.locator('#personal-terminal').getByText('Terminal · unverified',{exact:true}).waitFor();
 await page.locator('#personal-terminal').getByText('Equity Unknown',{exact:true}).waitFor();
 assert.deepEqual(posts,['add','terminal-connect']);
 assert.deepEqual(errors,[]);
 console.log('013 browser: registration POST, queued guarded connection, verified balance/equity, stale fail-closed PASS (synthetic only)');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
