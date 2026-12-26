import {useEffect,useState} from 'react'

type Session={session_id:string,started_at:string,status:string}
const labels={bpm:'Heart rate · bpm',rr_ms:'RR interval · ms',sqi:'Signal quality · %'}
type Key=keyof typeof labels
type Values=Record<Key,number|null>
type Report=Omit<Session,'session_id'>&{source:string,packets:number,samples:number,coverage:number|null,
 missing:number|null,flat:number,off:number,uncertain:number,means:Values,valid:Values,trend:Values[],group_size:number}
const colors=['#09786e','#955219']
const date=(s:string)=>new Date(s).toLocaleString()
const show=(v:number|null|undefined)=>v??'—'

async function read(url:string,signal:AbortSignal,method='GET'){
 const response=await fetch(url,{signal,method})
 if(!response.ok)throw Error('Request failed')
 return response.json()
}

export default function Review({base}:{base:string}){
 const [list,setList]=useState<Session[]>([]),[a,A]=useState(''),[b,B]=useState('')
 const [reports,setReports]=useState<Report[]>([]),[message,msg]=useState('Loading recordings…')
 const [metric,set]=useState<Key>('sqi'),[cursor,move]=useState(50),[version,refresh]=useState(0)
 const [request,ask]=useState(''),[answer,say]=useState('')
 const url=(id:string)=>base+'/'+encodeURIComponent(id)
 useEffect(()=>{
  const c=new AbortController()
  msg('Loading recordings…')
  read(base+'?limit=500',c.signal).then(data=>{
   const rows:Session[]=data.items.filter((s:Session)=>s.status!=='recording')
   setList(rows); A(rows[0]?.session_id||'')
   msg(rows.length?'Loading review…':'No finished recordings yet. Check History or try the simulation.')
  }).catch(()=>{if(!c.signal.aborted)msg('Could not load recordings. Try refreshing.')})
  return ()=>c.abort()
 },[base,version])
 useEffect(()=>{
  if(!a)return
  const c=new AbortController()
  msg('Checking saved packets…')
  Promise.all([a,b].filter(Boolean).map(id=>read(url(id)+'/review',c.signal)))
   .then(data=>{if(!c.signal.aborted){setReports(data);msg('')}})
   .catch(()=>{if(!c.signal.aborted)msg('Review unavailable. Refresh the list and try again.')})
  return ()=>c.abort()
 },[a,b,base])
 useEffect(()=>{
  if(!request)return
  const c=new AbortController()
  say('Preparing explanation…')
  read(url(request)+'/explain',c.signal,'POST').then(r=>{if(!c.signal.aborted)say(r.engine+' · '+r.text)})
   .catch(()=>{if(!c.signal.aborted){say('Explanation unavailable.');ask('')}})
  return ()=>c.abort()
 },[request,base])
 function select(x:string,y:string){
  ask('');say('');setReports([]);A(x);B(y)
 }
 function save(){
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify({order:'A then B',reports},null,2)],{type:'application/json'}))
  link.download='pulsebridge-review.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 const all=reports.flatMap(r=>r.trend.map(t=>t[metric])).filter((v):v is number=>v!==null)
 const lo=all.length?Math.min(...all):0, hi=all.length?Math.max(...all):0
 const y=(v:number)=>hi===lo?82:147-130*(v-lo)/(hi-lo)
 const delta=reports[0]?.means[metric],other=reports[1]?.means[metric]
 return <section className="panel page-panel rv">
 <style>{`
 .rv{display:grid;gap:18px;min-width:0}.rv .row-r{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
 .rv label,.rv article{flex:1 1 230px;min-width:0}.rv button,.rv select{font:inherit;font-size:13px;border:1px solid #aacdc8;padding:10px 13px;background:white;color:#14554e;border-radius:10px;cursor:pointer}
 .rv select{width:100%;margin-top:6px}.rv button:hover,.rv button[aria-pressed=true]{background:#11685f;color:white}
 .rv article,.rv figure{margin:0;padding:17px;border:1px solid #d9e7e6;border-radius:16px;background:#f8fbfb;color:#183c42}
 .rv dl{display:grid;grid-template-columns:1fr auto;gap:7px;font-size:14px}.rv dd{font-weight:650;text-align:right}
 .rv small{display:block;line-height:1.6;color:#4c676e}.rv input{width:100%;accent-color:#136e65}.rv svg{display:block;width:100%}
 @media print{body *{visibility:hidden}.rv,.rv *{visibility:visible}.rv{position:absolute;inset:0;display:block}.rv button,.rv select,.rv input,.rv label{display:none}.rv article,.rv figure{break-inside:avoid}}
 `}</style>
 <div className="row-r"><h3 style={{marginRight:'auto'}}>Compare recordings</h3>
 <button onClick={()=>{select('','');setList([]);refresh(v=>v+1)}}>Refresh</button>
 {reports.length>0&&<><button onClick={save}>Save JSON</button><button onClick={()=>window.print()}>Print / PDF</button></>}</div>
 {list.length>0&&<div className="row-r">{[a,b].map((id,i)=><label key={i}>{i?'B · Compare with':'A · Recording'}
 <select value={id} onChange={e=>i?select(a,e.target.value):select(e.target.value,b===e.target.value?'':b)}>
 {i===1&&<option value="">No comparison</option>}
 {list.filter(s=>!i||s.session_id!==a).map((s,j)=><option key={s.session_id} value={s.session_id}>{date(s.started_at)} · {s.status} ({j+1})</option>)}
 </select></label>)}{b&&<button onClick={()=>select(b,a)}>Swap</button>}</div>}
 {message&&<p role="status">{message}</p>}
 {!!reports.length&&<>
 <div className="row-r">{(Object.keys(labels) as Key[]).map(k=><button key={k} aria-pressed={metric===k} onClick={()=>set(k)}>{labels[k]}</button>)}</div>
 <figure><strong>{labels[metric]}</strong> {delta!=null&&other!=null&&<span> · Mean A − B = {Number((delta-other).toFixed(2))}</span>}
 {all.length?<><svg viewBox="0 0 760 170" role="img" aria-label={labels[metric]+' by relative packet position'}>
 {[17,82,147].map(h=><line key={h} x1="60" x2="750" y1={h} y2={h} stroke="#cee0df"/>)}
 {(hi===lo?[hi]:[hi,lo]).map(v=><text key={v} x="0" y={y(v)+5} fill="#416463" fontSize="13">{v}</text>)}
 {reports.map((r,i)=>{let start=true
 return <g key={i}>{r.trend.map((t,j)=>{
 const v=t[metric],x=60+690*j/Math.max(1,r.trend.length-1)
 if(v===null){start=true;return null}
 const prev=r.trend[j-1]?.[metric]
 const line=!start&&prev!=null?<line x1={x-690/(r.trend.length-1)} x2={x} y1={y(prev)} y2={y(v)} stroke={colors[i]} strokeWidth="2" strokeDasharray={i?'5 3':undefined}/>:null
 start=false
 return <g key={j}>{line}<circle cx={x} cy={y(v)} r={j===Math.round(cursor*(r.trend.length-1)/100)?5:1.6} fill={colors[i]}/></g>
 })}</g>})}
 <line x1={60+6.9*cursor} x2={60+6.9*cursor} y1="5" y2="165" stroke="#54727b" strokeDasharray="3 4"/>
 </svg><input type="range" aria-label="Inspect recording position" value={cursor} onChange={e=>move(+e.target.value)}/>
 <div className="row-r">{cursor}% {reports.map((r,i)=><b key={i} style={{color:colors[i]}}>{i?'B':'A'} · {show(r.trend[Math.round(cursor*(r.trend.length-1)/100)]?.[metric])}</b>)}</div></>:<p>No values recorded for this metric.</p>}
 <small>Each trace follows its own packet order. Time and gaps are compressed. Use replay for individual samples.</small></figure>
 <div className="row-r">{reports.map((r,i)=><article key={i} style={{borderTop:'4px solid '+colors[i]}}>
 <strong style={{color:colors[i]}}>{i?'B':'A'} · {r.source} · {r.status}</strong><small>{date(r.started_at)}</small>
 <dl><dt>Packet mean · {labels[metric]}</dt><dd>{show(r.means[metric])}</dd>
 <dt>Packets with values</dt><dd>{r.valid[metric]} / {r.packets}</dd>
 <dt>Samples saved</dt><dd>{r.samples.toLocaleString()}</dd>
 <dt>Sequence coverage</dt><dd>{r.coverage==null?'Unknown':r.coverage+'%'}</dd>
 <dt>Missing samples</dt><dd>{show(r.missing)}</dd>
 <dt>Constant packets</dt><dd>{r.flat}</dd>
 <dt>Lead-off packets</dt><dd>{r.off}</dd></dl>
 <small>{r.uncertain>0?'Sequence numbers overlap or are incomplete. ':''}Up to {r.group_size} packet(s) per point. Coverage only checks the recorded span.</small>
 </article>)}</div>
 <div><button disabled={!!request} onClick={()=>ask(a)}>Explain A</button>
 <small>Shares recording status, source and technical counts with the configured AI. Excludes dates, IDs, vital values and waveform. Saved exports contain dated measurements.</small>
 <p role="status">{answer}</p></div>
 <small>Educational prototype. Recording quality cannot establish heart health.</small>
 </>}
 </section>
}
