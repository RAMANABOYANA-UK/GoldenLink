const fs=require('node:fs'),assert=require('node:assert/strict');
const source=fs.readFileSync('app.py','utf8').split('MOBILE = r"""')[1].split('<script>')[1].split('</script>')[0];
const nodes={specialist:{value:'general'}};
global.document={getElementById:n=>nodes[n]??={}};
global.window={addEventListener(){},removeEventListener(){}};
const storage=new Map();
global.localStorage={getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)};
global.setInterval=()=>{};
let online=false,sends=0;
global.fetch=async(url,opts)=>{
  if(!online)throw Error();
  if(url==='/sos')sends++;
  return {ok:true,json:async()=>({crash_id:JSON.parse(opts.body).crash_id,event:'NO_RESOURCE',reason:'test'})};
};
const later=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  await eval('(async()=>{'+source+`
    await later();
    begin("Motion demo");
    assert.equal(job.phase,"waiting");
    id("stop").onclick();
    assert.equal(job,null);
    begin("Phone motion");

    assert.equal(job.packet.source,"Phone motion");
    job.start-=12500;
    await tick();
    assert.equal(JSON.parse(storage.get(key)).phase,"queued");
    assert.match(id("status").textContent,/Queued/);
    online=true;
    nextCheck=0;
    await tick();
    assert.equal(job.phase,"received");
    assert.equal(sends,1);
    console.log("Countdown cancellation, offline queue and retry passed");
  })()`);
})();
