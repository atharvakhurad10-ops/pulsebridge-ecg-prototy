// Test the actual browser routines with deterministic synthetic input.
const fs=require('node:fs'),assert=require('node:assert/strict');
const script=name=>fs.readFileSync('studio/'+name,'utf8').split('<script>')[1].split('</script>')[0];
const monitor=script('polar.html'),studio=script('PulseBridge-Studio.html');
new Function(monitor); new Function(studio);
const {heart,ecg,encode}=new Function(monitor.slice(monitor.indexOf('function ecg('),monitor.indexOf('let user='))+';return {heart,ecg,encode}')();
const {synth,predict,vector,compare,gaps}=new Function(studio.split('const $=')[0]+';return {synth,predict,vector,compare,gaps}')();
if(process.argv[2]==='classifier'){
 for(const kind of ['clean','flat','noise','clip','drift','hum']){
  for(const n of [1500,4500,7500,10500,13500,16500]){
   const f=synth(n,kind);assert.equal(predict(vector(f.wave)),kind);
   assert.equal(f.bpm*f.rr,60000);
   assert.match(compare([f],n,[f.bpm,f.rr,f.quality]),/match sample/);
   assert.match(compare([f],n,[f.bpm,f.rr+1,f.quality]),/Mismatch/);
  }
 }
 assert.equal(gaps([{seq:100},{seq:400}]),2);
 console.log('36 generated windows · 6 signal patterns · 3 rates · comparison and gaps');
}else if(process.argv[2]==='packets'){
 const view=a=>new DataView(Uint8Array.from(a).buffer);
 assert.deepEqual(heart(view([16,60,0,4])),{bpm:60,rr:1000});
 assert.deepEqual(heart(view([25,75,0,1,0,0,4,51,3])),{bpm:75,rr:800});
 assert.deepEqual(heart(view([4,80])),{bpm:0,rr:0});
 assert.throws(()=>heart(view([16,60,1])));
 assert.throws(()=>ecg(view([0,1])));
 let seq=0;
 for(let i=0;i<200;i++){
  const n=i%2?27:73;
  const v=new DataView(new ArrayBuffer(10+n*3));v.setBigUint64(1,BigInt(i+1),true);
  const wave=Array.from({length:n},(_,j)=>j===0?-8388608:j===1?8388607:Math.round(Math.sin((seq+j)/11)*2000)||0);
  wave.forEach((x,j)=>{v.setUint16(10+3*j,x,true);v.setInt8(12+3*j,x>>16)});
  const f=ecg(v);assert.deepEqual(f.wave,wave);assert.equal(f.stamp,BigInt(i+1));
  seq+=n;
  const packet=Buffer.from(encode({seq,bpm:75,rr:800,wave:f.wave}));
  assert.equal(packet.length,12+n*3);assert.equal(packet[0],165);assert.equal(packet[1],72);
  assert.equal(packet[2],n);assert.equal(packet.readUInt32LE(3),seq);
  assert.equal(packet.readUInt16LE(7),75);assert.equal(packet.readUInt16LE(9),800);
  wave.forEach((x,j)=>assert.equal(packet.readIntLE(11+3*j,3),x));
  assert.equal(packet.reduce((a,b)=>a+b,0)%256,0)
 }
 assert.equal(seq,10000);
 console.log('10,000 signed samples · 200 packets · BPM, RR, sequence and checksum');
}else throw Error('Choose classifier or packets');
