import { useState } from 'react';
import { Activity, HeartPulse, Radio, Timer, ArrowUpRight, ChevronDown } from 'lucide-react';
import type { Packet } from './App';
import './monitor.css';

type Locale='en'|'hi'|'mr';
export type Receiver={ws_drops?:number;hardware?:string; recording?:boolean; discovery?:boolean; mode?:string; assistant?:string; esp32_tcp_listener?:string};
export function greetingAt(hour:number,language:Locale){
  const period=hour<5||hour>=21?3:hour<12?0:hour<17?1:2;
  return {en:['Good morning','Good afternoon','Good evening','Good night'],
    hi:['सुप्रभात','नमस्कार','शुभ संध्या','शुभ रात्रि'],
    mr:['शुभ सकाळ','शुभ दुपार','शुभ संध्याकाळ','शुभ रात्री']}[language][period];
}
export function isCurrent(p:Packet|null,now:number,online:boolean){
  if(!p||!online||p.simulated||p.lead_status!=='connected')return false;
  const ms=now-Date.parse(p.timestamp);
  return ms>=0 && ms<2000;
}
export function Clock({now,locale}:{now:number;locale:Locale}){
  const lang={en:'en-IN',hi:'hi-IN',mr:'mr-IN'}[locale];
  return <div className="ward-clock"><b>{new Date(now).toLocaleTimeString(lang,{hour:'2-digit',minute:'2-digit',second:'2-digit'})}</b>
    <small>{new Date(now).toLocaleDateString(lang,{weekday:'short',day:'numeric',month:'short',year:'numeric'})} · {Intl.DateTimeFormat().resolvedOptions().timeZone}</small></div>;
}
const guides={
  en:[
    'Heart rate is the estimate sent by your ESP32 in beats per minute. The TFT and web page take their values from the same calculation. Their updates may arrive at different times.',
    'RR is the interval the device reports between detected beats, in milliseconds. A missing value means the device has not provided an interval.',
    'Signal quality is a score from the firmware. It describes the recording, not your health. Movement or poor contact can affect it.',
    'A dash means we do not have a current reading. Check that the laptop receiver is open and the board is paired. History keeps previous recordings separate.'
  ],
  hi:['हृदय गति का अनुमान ESP32 देता है। स्क्रीन और वेबसाइट पर एक ही गणना दिखाई जाती है। समय में थोड़ा अंतर हो सकता है।','RR दो पहचानी गई धड़कनों के बीच का समय है। यह मिलीसेकंड में है।','यह अंक सिग्नल की गुणवत्ता बताता है। इससे स्वास्थ्य का पता नहीं चलता।','डैश का अर्थ है कि अभी नई रीडिंग उपलब्ध नहीं है। बोर्ड और लैपटॉप का कनेक्शन जाँचें।'],
  mr:['हृदयगतीचा अंदाज ESP32 देते. दोन्ही स्क्रीनवर एकाच गणनेचा निकाल दिसतो. थोडा उशीर होऊ शकतो.','RR म्हणजे दोन ओळखलेल्या ठोक्यांमधील वेळ. तो मिलिसेकंदात मोजला जातो.','हा आकडा सिग्नलची गुणवत्ता दर्शवतो. तो आरोग्याचा निर्देशांक नाही.','डॅश म्हणजे सध्या नवीन मोजमाप उपलब्ध नाही. बोर्ड आणि लॅपटॉपचे कनेक्शन तपासा.']
};
export function Guide({locale}:{locale:Locale}){
  return <div className="ward-guide"><b>Quick explanations · Available offline</b>
   {['BPM','RR','Signal quality','Missing readings'].map((name,i)=><details key={name}><summary>{name}</summary><p>{guides[locale][i]}</p></details>)}</div>;
}
export function Bedside({live,rows,rx,online,locale,ask,now}:{live:Packet|null;rows:Packet[];rx:Receiver;online:boolean;locale:Locale;ask:(q:string)=>void;now:number}){
  const [expanded,set]=useState(-1);
  const [sample,selectSample]=useState('');
  const match=sample?rows.find(r=>String(r.sequence)===sample):undefined;
  const last=rows.at(-1);
  const demo=rx.mode==='demo'||!!last?.simulated;
  const p=demo?last:live||undefined;
  const state=demo?'SIMULATED DATA':!online?'RECONNECTING':live?'SIGNAL RECEIVED':rx.hardware==='connected'?'WAITING FOR SAMPLES':'WAITING FOR ESP32';
  const stats=[
    ['Heart rate',p?.bpm?.toFixed(1),'BPM',HeartPulse,'#60e8c3','bpm'],
    ['RR interval',p?.rr_ms?.toFixed(1),'ms',Timer,'#9fc5ff','rr_ms'],
    ['Signal quality',p?.sqi?.toFixed(0),'%',Radio,'#f7cc84','sqi']
  ] as const;
  const clocks=live?rows.flatMap(r=>{
    if(r.device_micros_first==null||r.device_micros_last==null||r.samples.length<2)return [];
    const dt=(r.device_micros_last-r.device_micros_first)>>>0;
    return dt?[dt/(r.samples.length-1)]:[];
  }):[];
  const mean=clocks.reduce((s,n)=>s+n,0)/clocks.length;
  const spread=Math.sqrt(clocks.reduce((s,n)=>s+(n-mean)**2,0)/clocks.length);
  const age=last?Math.max(0,Math.floor((now-Date.parse(last.timestamp))/1000)):0;
  return <section className="ward" aria-label="Device measurements">
    <div className="ward-meta"><span className={demo?'mock':live?'ok':''}><Activity size={15}/>{state}</span>
      <span>{last?'Sample #'+last.sequence+' · '+(demo?'Example recording':age+'s ago'):'No measurement received'} · Single lead</span></div>
    <details style={{padding:'10px 0'}}><summary>Receiver diagnostics · {online?'WebSocket connected':'offline'}</summary>
      <p>Server queue drops since launch · {rx.ws_drops??'—'} · across all clients</p>
      <p>Device clock estimate · {mean?(1e6/mean).toFixed(2)+' Hz':'unavailable'} · target 500 Hz</p>
      <p>Variation of packet mean intervals · {clocks.length>1?spread.toFixed(2)+' µs':'unavailable'} · {clocks.length} recent packets</p>
      <p>Only packet endpoints are stored. Individual sample jitter cannot be inferred.</p>
    </details>
    <div className="ward-stats">{stats.map(([label,value,unit,Icon,color,key],i)=>{
      const recent=p?rows.slice(-50):[];
      const values=recent.flatMap(r=>r[key]==null?[]:[r[key] as number]);
      const lo=Math.min(...values),hi=Math.max(...values);
      let segment=false;
      const line=recent.map((r,j)=>{
        const v=r[key];
        if(v==null){segment=false;return ''}
        const step=segment&&!r.sequence_gaps?'L':'M';
        segment=true;
        return step+(j*100/Math.max(1,recent.length-1))+' '+(hi===lo?15:27-24*(v-lo)/(hi-lo));
      }).join(' ');
      return <button key={key} aria-expanded={expanded===i} onClick={()=>set(expanded===i?-1:i)}>
        <span><Icon size={17} color={color}/>{label}<ChevronDown size={14}/></span>
        <div><strong style={{color}}>{value??'—'}</strong> {unit}
        {values.length>1&&<svg aria-hidden="true" viewBox="0 0 100 30"><path d={line} fill="none" stroke={color} strokeWidth="2"/></svg>}</div>
        <small>{value==null?'No current value':values.length>1?'Recent range '+lo.toFixed(1)+' – '+hi.toFixed(1):'Device estimate'}</small>
      </button>
    })}</div>
    {expanded>=0&&<div className="ward-insight">{guides[locale][expanded]} <button onClick={()=>ask('Explain '+stats[expanded][0]+' and its limitations in simple terms.')}>Ask the assistant <ArrowUpRight size={14}/></button></div>}
    <div className="ward-links"><span>Browser {online?'online':'offline'}</span><span>ESP32 {demo?'disabled':rx.hardware||'unknown'}</span>
    <span>{demo?'Demo only':rx.recording?'Session open':'No active session'}</span><span>{rx.assistant||'Checking assistant'}</span>
    {!demo&&<a href="/setup.html">Pair ESP32 ↗</a>}</div>
    {!demo&&<details style={{padding:'12px 18px',fontSize:14}}>
      <summary style={{cursor:'pointer'}}>Compare a TFT sample</summary>
      <p>Enter the number after # on the Uno. Search covers the last 120 received frames in this session. The board cannot confirm what its screen drew.</p>
      <label>Sample # <input aria-label="TFT sample number" inputMode="numeric" placeholder="e.g. 12500" value={sample} onChange={e=>selectSample(e.target.value.replace(/[^0-9]/g,'').slice(0,10))} style={{width:120,padding:7,borderRadius:6,color:'#163d46',background:'#fff'}}/></label>
      <p role="status">{match?'Recorded #'+match.sequence+' · '+(match.bpm?.toFixed(1)??'—')+' BPM · RR '+(match.rr_ms?.toFixed(1)??'—')+' ms · Quality '+(match.sqi?.toFixed(0)??'—')+'%':sample?'No matching sample in the current buffer.':''}</p>
    </details>}
  </section>
}