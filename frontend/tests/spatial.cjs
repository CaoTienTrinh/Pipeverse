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
const snap=async name=>{if(process.env.CAPTURE)await p.screenshot({path:process.env.CAPTURE+'/'+name+'.png'})};
const click=async s=>p.locator(s).first().click();
const tool=i=>click('.sp-rail button:nth-child('+i+')');
await p.route('**/spatial.js',async route=>{
  const response=await route.fetch();
  await route.fulfill({response,body:(await response.text()).replace('map=new maplibregl.Map','map=window.testMap=new maplibregl.Map')});
});
await p.goto(base+'/login');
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

const loaded=()=>p.waitForSelector('.sp[data-status=success]');
const stageLevel=n=>p.waitForSelector('.sp[data-level=L'+n+']');
const city=name=>p.selectOption('.sp-top select:first-child',name);
const moveDone=async()=>{await p.waitForTimeout(700);await p.waitForFunction(()=>!testMap.isMoving());await p.waitForTimeout(600)};
const stats=()=>p.locator('.sp-kpi b').allTextContents();
const camera=()=>p.evaluate(()=>[...testMap.getCenter().toArray(),testMap.getZoom()]);
const overview=p.waitForResponse(r=>r.url().includes('/map-overview?')&&r.status()===200);
await click('.va-nav [data-nav=map]');
const summary=await (await overview).json();
await loaded();await moveDone();await snap('01-overview');
const names=summary.cities.map(r=>r.city);
assert.equal(await p.locator('.sp-city').count(),names.length);
assert.equal(await p.locator('.sp-top select:first-child').inputValue(),'');
assert.equal(await p.evaluate(()=>performance.getEntriesByType('resource').some(r=>r.name.includes('/map-tasks?'))),false);
const sum=(field)=>summary.cities.reduce((a,r)=>a+r[field],0);
assert.equal(+(await stats())[1].replaceAll('.',''),sum('tasks'));
console.log('TC01/02',summary.day,await stats(),await camera());
await p.evaluate(()=>window.firstMap=testMap);
await p.selectOption('.sp-drawer select','groups_count');
for(const name of names)await click('.sp-city[data-name="'+name+'"]');
assert.equal(await p.locator('.sp-city[aria-pressed=true]').count(),4);
await click('.sp-inspector button:text("Bỏ chọn")');
await p.selectOption('.sp-drawer select','tasks');
await tool(6);
await click('.sp-drawer button:text("Lưu góc nhìn")');
const saved=await camera();
await p.evaluate(()=>testMap.jumpTo({zoom:5.8}));
await click('.sp-drawer button:text("Mở góc đã lưu")');await moveDone();
assert(Math.abs((await camera())[2]-saved[2])<0.01);
await tool(1);
const before=await camera();
await click('.sp-city[data-name=Yantai]');await p.mouse.move(0,0);
assert.deepEqual(before,await camera());
await snap('02-selected');
await click('.sp-inspector .sp-action');await loaded();await stageLevel(2);await moveDone();
assert.equal(await p.evaluate(()=>testMap.getLayoutProperty('tasks','visibility')),'none');
assert.equal(+(await stats())[0].replaceAll('.',''),summary.cities.find(r=>r.city==='Yantai').tasks);
console.log('TC03/04',await camera());await snap('03-city');
await click('.sp-inspector .sp-action');await stageLevel(3);await moveDone();await snap('04-area');
await click('.sp-inspector .sp-action');await stageLevel(4);await moveDone();await snap('05-street');
await p.evaluate(()=>testMap.jumpTo({zoom:14.9}));
await stageLevel(4);
assert.equal(await p.evaluate(()=>testMap.getLayoutProperty('building','visibility')),'visible');
await tool(2);await click('.sp-drawer .sp-row');await stageLevel(5);await moveDone();await snap('06-entity');
await click('.sp-home');await loaded();await stageLevel(1);await moveDone();
assert(await p.evaluate(()=>firstMap===testMap));
assert.equal(await p.locator('.sp-top input[type=date]').first().inputValue(),summary.day);
console.log('TC05/06 one map');
await p.route('**/api/logistics/map-overview?*',r=>r.fulfill({status:503,body:'test'}));
await p.selectOption('.sp-top select[aria-label="Nghiệp vụ"]','delivery');
await p.waitForSelector('.sp[data-status=error]');await snap('07-error');
assert.deepEqual(await stats(),['—','—','—']);
await p.route('**/api/logistics/map-tasks?*',r=>r.fulfill({status:503,body:'test'}));
await p.evaluate(()=>testMap.jumpTo({center:[92,53],zoom:2}));
await city('Chongqing');await moveDone();
const [x,y,z]=await camera();
assert(x>105&&x<111&&y>28&&y<33&&z>5);
assert.deepEqual(await stats(),['—','—','—']);
console.log('TC07',x,y,z);
await p.unroute('**/api/logistics/map-overview?*');
await p.unroute('**/api/logistics/map-tasks?*');
await click('.sp-message button');await loaded();
await p.route('**/api/logistics/map-tasks?*city=Shanghai',async r=>{
  await new Promise(resolve=>setTimeout(resolve,1000));await r.continue();
});
await city('Shanghai');await city('Hangzhou');await city('Jilin');await loaded();await moveDone();
assert.equal(await p.locator('.sp-inspector h2').innerText(),'Jilin');
assert.equal(await p.locator('.sp-top select:first-child').inputValue(),'Jilin');
await click('.sp-home');await loaded();await moveDone();
assert.equal(await p.locator('.sp-top select[aria-label="Nghiệp vụ"]').inputValue(),'delivery');
assert.equal(+(await stats())[1].replaceAll('.',''),sum('delivery'));
console.log('TC08',await stats());
await p.selectOption('.sp-top select[aria-label="Nghiệp vụ"]','all');await loaded();

assert.equal(await p.locator('.va-nav button').count(),3);
assert.equal(await p.locator('.va-session [data-nav=accounts]').count(),role==='admin'?1:0);
await p.waitForTimeout(2200);

for(const width of [1280,960,390,1440]){
  await p.setViewportSize({width,height:900});
  await p.waitForTimeout(400);
  console.log(width,await p.evaluate(()=>[document.body.scrollWidth,document.body.scrollHeight,document.querySelector('.sp-stage').clientWidth]));
  if(width===390){await moveDone();await snap('mobile');}
}
await p.locator('input[aria-label="Từ ngày"]').fill('2021-06-01');
await p.locator('input[aria-label="Đến ngày"]').fill('2021-06-30');
await city('Shanghai');await p.waitForSelector('.sp[data-status=partial]');
assert.match(await p.locator('.sp-inspector').innerText(),/5.000/);
await p.locator('input[aria-label="Đến ngày"]').fill('2021-06-08');
await p.locator('input[aria-label="Từ ngày"]').fill('2021-06-08');
await city('Jilin');await loaded();await moveDone();
const layer=p.locator('.sp-layer input[type=checkbox]').last();
await layer.check();
await tool(2);
await click('.sp-drawer .sp-row');
await click('.sp-inspector summary');
await click('.sp-inspector details button');
assert.match(await p.locator('.sp-inspector').innerText(),/Kết thúc/);
await click('.sp-inspector button:text("Bỏ chọn")');
await tool(1);assert(await layer.isChecked());
await tool(4);
await click('.sp-action');
const rect=await p.locator('.sp-stage').boundingBox();
await p.mouse.click(rect.x+200,rect.y+180);
await p.mouse.click(rect.x+430,rect.y+390);
assert.match(await p.locator('.sp-drawer').innerText(),/km²/);
await tool(3);
const list=p.locator('.sp-drawer .sp-row');
for(let i=0;i<5;i++)await list.nth(i).click();
assert.match(await p.locator('.sp-inspector h2').innerText(),/4\/4/);
await click('.sp-inspector button:text("Bỏ chọn")');
const records=await p.evaluate(async()=>await (await fetch('/api/logistics/map-tasks?city=Jilin&day=2021-06-08')).json());
const candidates=[[1,8]];
for(let i=0;i<20;i++)for(let j=i+1;j<20;j++){
  const a=records[i],b=records[j],d=Math.hypot((a.lng-b.lng)*80000,(a.lat-b.lat)*111195);
  if(d>400&&d<1700)candidates.push([i,j]);
}
let success=false;
for(const [i,j] of candidates.slice(0,12)){
  await list.nth(i).click();await list.nth(j).click();
  await p.waitForTimeout(1700);
  await click('.sp-inspector .sp-action');
  const panel=await p.locator('.sp-inspector').innerText();
  console.log('pair',i,await p.locator('.sp-message').innerText(),panel.match(/Đề xuất · .+ m/gi));
  if(panel.includes('Đề xuất · ')){await p.waitForTimeout(1200);success=true;break}
  await click('.sp-inspector button:text("Bỏ chọn")');
}
await p.selectOption('.sp-top select:first-child','Shanghai');
await p.waitForFunction(()=>document.querySelector('.sp-kpi b')?.textContent!=='—'&&location.search.includes('Shanghai'));
await p.waitForTimeout(2300);

await p.evaluate(()=>window.testMap.jumpTo({center:[121.49,31.238],zoom:16,pitch:60}));
await p.waitForTimeout(2200);

console.log('Buildings',await p.evaluate(()=>window.testMap.querySourceFeatures('osm',{sourceLayer:'building'}).length));
assert(success,'no valid route');
await click('.va-nav [data-nav=analysis]');
for(let i=1;i<=5;i++){
  await click('.vx-tabs:not(.sp-modules) a:nth-child('+i+')');
  await p.waitForSelector('.analysis-content > :not(button)');
  assert.equal(await p.locator('.analysis-status').innerText(),'');
}
console.log('5 analytics views OK');
await click('.sp-modules a:nth-child(3)');
await p.waitForSelector('.sp-dag button');
console.log(await p.locator('.sp-dag').innerText());

await click('.sp-modules a:nth-child(5)');
assert.equal(await p.locator('.sp-module button').count(),0);
await click('.va-nav [data-nav=map]');
await p.waitForFunction(()=>document.querySelector('.sp')?.dataset.status==='success');
await p.locator('.sp-bottom input').fill('1');
await p.locator('.sp-bottom input').dispatchEvent('input');
await click('.sp-bottom button');
await p.route('**/api/logistics/map-tasks?*',r=>r.fulfill({json:[]}));
await p.selectOption('.sp-top select:first-child','Hangzhou');
await p.waitForFunction(()=>document.querySelector('.sp-message').textContent.includes('Không có dữ liệu'));
await p.unroute('**/api/logistics/map-tasks?*');
await p.route('**/api/logistics/map-tasks?*',r=>r.fulfill({status:503,body:'unavailable'}));
await p.selectOption('.sp-top select:first-child','Yantai');
await p.waitForSelector('.sp-message button');
await p.unroute('**/api/logistics/map-tasks?*');
await click('.sp-message button');
await p.waitForFunction(()=>document.querySelector('.sp')?.dataset.status==='success');
await p.evaluate(()=>{localStorage.setItem('vasha-language','en');localStorage.setItem('vasha-theme','dark')});
await p.reload();
await p.waitForFunction(()=>document.querySelector('.sp')?.dataset.status==='success');
await p.waitForTimeout(1200);

assert.deepEqual(errors,[]);
}finally{await browser.close()}
})()
