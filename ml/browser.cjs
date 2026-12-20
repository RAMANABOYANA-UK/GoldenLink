const {chromium}=require('playwright-core'),assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'msedge',headless:true});
 try{
 const ctx=await b.newContext({viewport:{width:390,height:844},deviceScaleFactor:1.5});
 const p=await ctx.newPage();
 p.on('pageerror',e=>console.error(e.message));
 p.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,400))});
 p.on('response',r=>{if(!r.ok())console.log(r.status(),r.url())});
 const base=process.env.BASE||'http://127.0.0.1:8010';
 await p.goto(base+'/mobile');
 const ready=async()=>{
   await p.waitForFunction(()=>!document.querySelector('#replay').disabled,null,{timeout:16000});
   console.log(await p.locator('#modelState').innerText());
 };
 await ready();
 for(let i=0;i<5;i++){
   await p.selectOption('#scenario',{index:i});
   await p.click('#replay');
   const label=await p.locator('#result').innerText();
   console.log(label,await p.locator('#scores').innerText());
   assert.equal(label,'Synthetic · '+await p.locator('#scenario option:checked').textContent());
   if(!i)await p.locator('#classifier').screenshot({path:'classifier-preview.png'});
 }
 await p.locator('#custom summary').click();
 await p.locator('#input0').fill('5');
 await p.locator('#input1').fill('180');
 await p.locator('#input2').fill('190000');
 await p.locator('#input3').fill('20');
 await p.locator('#input4').fill('8');
 await p.locator('#input5').fill('3');
 assert.match(await p.innerText('#result'),/Collision/);
 console.log('Changed door slam to collision through input sliders');
 await p.evaluate(()=>{
   armed=true;
   window.addEventListener('devicemotion',motion);
   const now=Date.now();
   speeds=[{t:now-1000,speed:20},{t:now+1000,speed:8},{t:now+2000,speed:3}];
   let count=0;
   const timer=setInterval(()=>{
     const ev=new Event('devicemotion');
     ev.acceleration={x:count<9?49.05:0,y:0,z:0};
     ev.rotationRate={alpha:count===3?38:0,beta:0,gamma:0};
     window.dispatchEvent(ev);
     if(++count>16)clearInterval(timer);
   },20);
 });
 await p.waitForSelector('#stop',{state:'visible',timeout:6000});
 assert.match(await p.innerText('#result'),/Sensor · Collision/);
 await p.click('#stop');
 console.log('Synthetic device events triggered live pipeline');
 await p.waitForFunction(()=>document.querySelector('#cache').textContent.includes('cached'));
 await ctx.setOffline(true);
 await p.reload();
 await ready();
 await p.click('#test');
 await p.waitForSelector('#stop',{state:'visible'});
 await p.click('#stop');
 assert.match(await p.innerText('#status'),/Cancelled/);
 await p.click('#sos');
 await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('Queued'));
 await ctx.setOffline(false);
 await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('Awaiting'));
 console.log('Offline reload, classifier, countdown, cancellation, queued SOS and reconnect passed');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
