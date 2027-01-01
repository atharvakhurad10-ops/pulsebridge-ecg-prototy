import { useEffect, useMemo, useRef, useState } from 'react';
import { Activity, Search, X, ArrowUpRight, Sparkles, Pause, Play, Download } from 'lucide-react';
import './studio.css';
import type { Packet } from './App';

type Panel = 'search'|'settings'|'status'|'';
type Props = {
  packets: Packet[]; online: boolean; api: string; ready: boolean;
  fresh: boolean; navigate: (page:string)=>void; ask:(question:string)=>void;
};
const pages = [
  ['overview','Overview','Dashboard and recent packets'],
  ['monitor','Live monitoring','Freeze, inspect and export a signal'],
  ['history','Recording history','Sessions, CSV and SVG'],
  ['assistant','Ask Pulse','Explain a signal or prepare a demo'],
  ['reports','AI reports','Request a report explanation'],
  ['replay','Replay lab','Synthetic demo and interval measurements']
];

export function useWorkspace(){
  const [panel,open]=useState<Panel>('');
  const [compact,setCompact]=useState(()=>localStorage.getItem('pb-compact')==='true');
  useEffect(()=>{
    const handle=(e:KeyboardEvent)=>{
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();open('search')}
    };
    window.addEventListener('keydown',handle);
    return ()=>window.removeEventListener('keydown',handle);
  },[]);
  return {panel,open,compact,toggle:()=>{
    localStorage.setItem('pb-compact',String(!compact));setCompact(!compact);
  }};
}

export function WorkspaceDialog({workspace,info}:{workspace:ReturnType<typeof useWorkspace>;info:Props}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [query,setQuery]=useState('');
  const {panel,open}=workspace;
  useEffect(()=>{dialog.current?.showModal()},[]);
  const packet=info.packets.at(-1);
  const status=[
    ['Database',info.api],['Browser stream',info.online?'Open':'Reconnecting'],
    ['Latest packet',packet?(packet.simulated?'Simulated':info.fresh?'Recent':'Historical or time unknown'):'None received'],
    ['Lead status at capture',packet?.lead_status||'Unknown'],
    ['AI provider',info.ready?'Configured':'Unavailable']
  ];
  return <dialog className="pb-dialog" ref={dialog} onClose={()=>open('')} aria-label={panel}>
    <div className="pb-line"><h3>{panel==='search'?'Quick navigation':panel==='settings'?'Display settings':'Connection details'}</h3>
      <button onClick={()=>open('')} aria-label="Close"><X size={18}/></button></div>
    {panel==='search'?<>
      <label className="pb-find"><Search size={17}/><input autoFocus placeholder="Search dashboard tools" value={query} onChange={e=>setQuery(e.target.value)}/></label>
      {pages.filter(row=>row.join(' ').toLowerCase().includes(query.trim().toLowerCase())).map(([id,name,detail])=>
        <button className="pb-destination" key={id} onClick={()=>{open('');if(id==='replay')window.open('/replay.html','_blank','noopener');else info.navigate(id)}}>
          <span>{name}<small>{detail}</small></span><ArrowUpRight size={16}/></button>)}
      {!pages.some(row=>row.join(' ').toLowerCase().includes(query.trim().toLowerCase()))&&<p>No matching tools.</p>}
    </>:panel==='settings'?<>
      <label className="pb-line">Compact signal display<input type="checkbox" checked={workspace.compact} onChange={workspace.toggle}/></label>
      <p>Applies to the overview and live monitor on this browser. Press Ctrl or ⌘ + K to find a tool.</p>
    </>:status.map(([name,value])=><div className="pb-line" key={name}>{name}<b>{value}</b></div>)}
  </dialog>
}

function windowData(packets:Packet[],seconds:number){
  const latest=packets.at(-1);
  const rate=latest?.sample_rate_hz;
  const rows:{index:number;filtered:number;raw:number|null;packet:Packet;offset:number;gap:boolean}[]=[];
  if(!latest)return {rows,rate};
  const first=rate?latest.sequence-Math.round(seconds*rate)+1:latest.sequence-latest.samples.length+1;
  let last:number|undefined;
  for(let j=packets.length-1;j>=0;j--){
    const p=packets[j];
    if(p.sequence<first || p.sample_rate_hz!==rate || p.simulated!==latest.simulated ||
       p.lead_status!==latest.lead_status || (last!==undefined && p.sequence>=last))break;
    const start=p.sequence_start??p.sequence-p.samples.length+1;
    for(let i=p.samples.length-1;i>=0 && start+i>=first;i--){
      rows.push({packet:p,offset:i,index:start+i,filtered:p.samples[i],raw:p.raw_samples?.[i]??null,gap:last!==undefined && last!==start+i+1});
      last=start+i;
    }
    if(!rate)break;
  }
  return {rows:rows.reverse(),rate};
}

export function SignalStudio({info,compact}:{info:Props;compact:boolean}){
  const [held,hold]=useState<Packet[]|null>(null);
  const [seconds,change]=useState(5);
  const [raw,showRaw]=useState(false);
  const [cursor,inspect]=useState<number|null>(null);
  const packets=held||info.packets;
  const p=packets.at(-1);
  const {rows,rate}=useMemo(()=>windowData(packets,seconds),[packets,seconds]);
  const first=rows[0]?.index??0;
  const span=(rows.at(-1)?.index??0)-first;
  const missing=span+1-rows.length;
  const hasRaw=rows.some(r=>r.raw!==null);
  const geometry=useMemo(()=>{
    let min=Infinity,max=-Infinity;
    for(const r of rows){
      min=Math.min(min,r.filtered);max=Math.max(max,r.filtered);
      if(raw&&r.raw!=null){min=Math.min(min,r.raw);max=Math.max(max,r.raw)}
    }
    const x=(i:number)=>1000*(i-first)/(span||1);
    const y=(v:number)=>110-190*(v-(min+max)/2)/(max-min||1);
    function path(key:'raw'|'filtered'){
      let line='',start=true;
      for(const row of rows){
        const v=row[key];
        if(v===null){start=true;continue}
        line+=(start?'M':'L')+x(row.index).toFixed(2)+' '+y(v).toFixed(2);
        start=row.gap;
      }
      return line;
    }
    return {filtered:path('filtered'),raw:raw?path('raw'):'',x,y,min,max};
  },[rows,raw,first,span]);
  const selected=cursor===null?undefined:rows.find(r=>r.index===cursor);
  const status=held?'Frozen snapshot':!p?'Standby':info.fresh?'Receiving':'Last capture';
  const save=()=>{
    const csv=['sample_index,time_seconds,filtered_adc,raw_adc,qrs,firmware_bpm,rr_ms,signal_quality_percent,lead_status',
      ...rows.map(r=>[r.index,((r.index-first)/Number(rate)).toFixed(6),r.filtered,r.raw,r.packet.qrs_samples?.[r.offset]??'',r.packet.bpm??'',r.packet.rr_ms??'',r.packet.sqi??'',r.packet.lead_status??'unknown'].join(','))];
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([csv.join('\n')],{type:'text/csv'}));
    a.download=(p?.simulated?'simulated-':'')+'pulsebridge-window.csv';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
  return <section className={'pb-scope'+(compact?' pb-small':'')}>
    <div className="pb-line"><div><div className="pb-label"><Activity size={15}/> SIGNAL STUDIO</div>
      <h2>{status}{p?.simulated?' · Simulated':''}</h2></div>
      <div className="pb-tools">
        {[1,3,5,10].map(s=><button key={s} disabled={!rate} aria-pressed={seconds===s} onClick={()=>{change(s);inspect(null)}}>{s}s</button>)}
        <button disabled={!hasRaw} aria-pressed={raw&&hasRaw} onClick={()=>showRaw(!raw)}>Raw</button>
        <button disabled={!p} onClick={()=>{hold(held?null:info.packets);inspect(null)}}>{held?<Play size={15}/>:<Pause size={15}/>}{held?'Resume':'Freeze'}</button>
      </div>
    </div>
    {rows.length?<><div className="pb-details"><span>Filtered ADC · {geometry.min.toFixed(1)} to {geometry.max.toFixed(1)}{raw&&hasRaw?' incl. raw':''}</span>
      <span>{rate?rate+' Hz':'Rate unknown'} · {rows.length} samples</span><span>{missing} skipped indices</span>
      <span>{rate?(span/rate).toFixed(3)+' s shown':'Latest packet'} · {new Date(p!.timestamp).toLocaleTimeString()}</span></div>
      <svg className="pb-grid" viewBox="0 0 1000 220" preserveAspectRatio="none" aria-label="Filtered signal with optional raw overlay"
        onPointerMove={e=>{const box=e.currentTarget.getBoundingClientRect();inspect(first+Math.round(span*(e.clientX-box.left)/box.width))}}
        onPointerLeave={()=>inspect(null)}>
        {raw&&<path d={geometry.raw} stroke="#9eaef9"/>}
        <path d={geometry.filtered} stroke="#55ebcf" strokeWidth="1.8"/>
        {cursor!==null&&cursor>=first&&cursor<=first+span&&<path d={'M'+geometry.x(cursor)+' 0v220'} stroke="#ffc784"/>}
      </svg>
      <div className="pb-line"><small>{selected?'#'+selected.index+' · Filtered '+selected.filtered+' · Raw '+(selected.raw??'—'):cursor!==null?'No sample at this index':held?'Display paused. Incoming packets continue.':'Move over the trace to inspect ADC values'}</small>
        <div className="pb-tools"><button onClick={save} disabled={!rate||rows.length<2}><Download size={14}/> Window CSV</button>
        <button onClick={()=>info.ask('How can I check signal continuity and compare raw and filtered ADC values?')}><Sparkles size={14}/> Explain signals</button></div></div>
    </>:<div className="pb-empty"><Activity size={38}/><h3>Waiting for ECG samples</h3>
      <p>{info.online?'The browser stream is open. No signal has arrived.':'The browser is waiting for the backend stream.'}</p>
      <div className="pb-tools"><a href="/replay.html" target="_blank" rel="noopener noreferrer">Launch synthetic demo ↗</a>
      <button onClick={()=>info.ask('Walk me through the ESP32 to FastAPI to browser signal chain. What should I check if no packets arrive?')}>Ask about setup</button></div></div>}
  </section>
}
