const fs=require('node:fs');
const page=fs.readFileSync('studio/polar.html','utf8');
const source=page.slice(page.indexOf('function encode('),page.indexOf('let user='));
const encode=new Function(source+';return encode')();
function frame(seq,wave,bpm=60,rr=1000){
  return Buffer.from(encode({seq,wave,bpm,rr}));
}
const emit=b=>console.log(b.toString('hex'));
emit(frame(3,[0,50,-50]));
const bad=frame(4,[100]);bad[11]^=1;emit(bad);
emit(frame(8,[8388607],0,0));
emit(frame(9,[0]).subarray(0,7));
for(let i=1;i<=100;i++)emit(frame(8+100*i,Array(100).fill(-8388608)));
