const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('hardware/bench/index.html','utf8');
const code=html.split('<script>')[1].split('</script>')[0];
let fields={},cb,points=0;
const ctx={clearRect(){points=0},beginPath(){},lineTo(x,y){assert(y>=0&&y<=400);points++},stroke(){}};
const scope={document:{getElementById(id){return fields[id]??={getContext(){return ctx}}}},FormData:class{constructor(d){this.get=k=>d[k]}},performance:{now(){return scope.time}},time:1,setInterval(f){cb=f},AbortController,AbortSignal,setTimeout(){},clearTimeout(){},fetch:async()=>({ok:false})};
vm.createContext(scope);vm.runInContext(code,scope);
const frame=(seq,bpm,rr,quality)=>{scope.f={seq,bpm,rr,quality,wave:Array(1500).fill(0)};vm.runInContext('display(f)',scope)};
function check(id,rate,rr,quality){fields.check.onsubmit({preventDefault(){},target:{id,rate,rr,quality}});return fields.result.textContent}
frame(100,60,1000,92);frame(200,75,800,88);frame(400,100,600,96);
assert.equal(points,1500);assert.match(check(100,60,1000,92),/match/);assert.match(check(300,60,1000,92),/Unavailable/);
assert.match(check(400,100,601,96),/Mismatch in rr/);
for(let i=5;i<=130;i++)frame(i*100,100,600,96);
assert.match(check(100,60,1000,92),/Unavailable/);
frame(100,60,1000,92);assert.match(check(13000,100,600,96),/Unavailable/);
scope.time=2300;cb();assert.equal(fields.rate.textContent,'—');assert.equal(points,0);
console.log('PASS: render, history, match, gap, mismatch, eviction, reset, timeout');
function status(state,setup,ip=''){
 scope.net={state,setup,ip,host:'pb-123456.local'};vm.runInContext('networkView(net)',scope)
}
status('idle',true);assert.equal(fields.settings.hidden,false);assert.equal(fields.links.hidden,true);
status('ready',true,'192.168.1.24');assert.equal(fields.openIP.href,'http://192.168.1.24/');
assert.equal(fields.openLocal.href,'http://pb-123456.local/');
status('ready',false,'192.168.1.24');assert.equal(fields.settings.hidden,true);
status('rejected',true);assert.match(fields.hint.textContent,/password/);assert.equal(fields.links.hidden,true);
status('overlap',true);assert.match(fields.hint.textContent,/another network/);
status('offline',true);assert.match(fields.hint.textContent,/offline/);
console.log('PASS: setup, LAN, address links, failed join, conflict, fallback');