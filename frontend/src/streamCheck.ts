import type { Packet } from './App'

export function streamCheck(packets: Packet[], online: boolean, fresh: boolean) {
  const end = packets.at(-1)
  if (end?.simulated) return ['Demo recording', 'The example repeats 75 BPM. It cannot verify the Uno display or ESP32 link.']
  if (!online) return ['Browser disconnected', 'The dashboard socket is offline. Check the local server before troubleshooting Wi-Fi.']
  if (!fresh || !end) return ['Waiting for ESP32', 'The browser is connected. No fresh display frame is available. Check the receiver status in Live monitoring.']
  let start = packets.length-1
  while(start>=0 && !packets[start].simulated && packets[start].session_id===end.session_id) start--
  const rows = packets.slice(start+1)
  let missing=0, constant=0, uncertain=false
  for (const [i,p] of rows.entries()) {
    if (p.samples.length>1 && p.samples.every(x=>x===p.samples[0])) constant++
    if (!Number.isSafeInteger(p.sequence) || p.sequence_start == null ||
        !Number.isSafeInteger(p.sequence_start) || p.sequence-p.sequence_start+1 !== p.samples.length) uncertain=true
    else if(i) {
      const delta=p.sequence_start-rows[i-1].sequence-1
      if(delta<0) uncertain=true
      else missing+=delta
    }
  }
  const continuity = uncertain ? 'Continuity unknown. Check sample indices.' : rows.length<2 ? 'Waiting for a second frame.' :
    missing ? missing+' missing sample positions between frames.' : 'No gaps between these frames.'
  return ['ESP32 · #'+end.sequence, rows.length+' frames checked. '+continuity+' '+constant+' constant frames. Compare the same # on the TFT to check agreement.']
}

