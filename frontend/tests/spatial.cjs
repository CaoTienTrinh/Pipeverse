const {chromium}=require('playwright');
(async()=>{
const browser=await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
try{
const p=await browser.newPage({viewport:{width:1440,height:900}});
p.setDefaultTimeout(9000);
p.on('pageerror',e=>console.log('ERROR',e.message));
p.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,100))});
p.on('requestfailed',r=>{if(!r.failure().errorText.includes('ABORT'))console.log(r.url().slice(0,90),r.failure().errorText)});
const role=process.argv[2]||'user';
const assert=require('node:assert/strict');
const base=process.env.VASHA_URL||'http://127.0.0.1:3000';
const errors=[];
p.on('pageerror',e=>errors.push(e.message));
const click=async s=>p.locator(s).first().click();
await p.goto(base+'/login');
await p.waitForSelector('#username');
const password=require('node:crypto').randomUUID();
await p.evaluate(async secret=>{
  const passwordHash=await VashaAccounts.hashPassword(secret);
  VashaAccounts.save([{id:'u1',username:'admin',name:'VASHA Admin',active:true,role:'ADMIN',change:false,passwordHash},
    {id:'u2',username:'test',name:'VASHA User',role:'USER',active:true,change:false,passwordHash}]);
},password);
await p.fill('#username',role==='admin'?'admin':'test');
await p.fill('#password',password);
assert(await p.isDisabled('#login-form .submit'));
await p.check('#login-consent');
await click('#login-form .submit');
await p.waitForURL('**/vasha-'+role+'.html');

const apiCalls=[];
p.on('request',req=>{if(new URL(req.url()).pathname.startsWith('/api/'))apiCalls.push(req.url())});
await click('.va-nav [data-nav=analysis]');
const tabs=p.locator('.analysis-heading + nav a');
await tabs.first().waitFor();
assert.equal(await tabs.count(),5);
for(let i=0;i<5;i++){
  await tabs.nth(i).click();
  await p.locator('.analysis-empty[role=status]').waitFor();
}
await click('.va-nav [data-nav=map]');
await p.waitForSelector('.sp[data-status=empty]');
await p.waitForSelector('.sp-map canvas');
for(const width of [1440,960,390]){
  await p.setViewportSize({width,height:900});
  await p.waitForFunction(()=>{
    const map=document.querySelector('.sp-map');
    const canvas=map.querySelector('canvas');
    return map.clientHeight>100 && map.clientWidth>100 &&
      Math.abs(map.clientHeight-canvas.clientHeight)<=1 &&
      Math.abs(map.clientWidth-canvas.clientWidth)<=1;
  });
}
assert.deepEqual(apiCalls,[]);
assert.deepEqual(errors,[]);
}finally{await browser.close()}
})()
