"""Offline numerical integration check. No serial ports or live data."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import AsyncMock, Mock, patch

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent / "backend"))
from app import main


def extract(source, start, end):
    pos = source.index(start)
    return source[pos:source.index(end, pos)]


def harness():
    esp = (root / "ESP32_ECG_WebStream_Fixed.ino").read_text(encoding="utf-8-sig")
    uno = (root / "ECGenius_UNO_TFT_DASHBOARD.ino").read_text(encoding="utf-8-sig")
    return r"""
#include <cassert>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cstdint>
typedef unsigned char byte;
uint32_t sampleCounter;
uint32_t micros(){return sampleCounter*2000;}
uint32_t millis(){return micros()/1000;}
float latestBPM,latestRR,latestQuality,latestFiltered;
bool leadOffLatched;
struct UART {
  char frame[96];
  void write(const uint8_t *s,int len) {
    assert(len>0 && len<96 && s[len-1]=='\n');
    memcpy(frame,s,len); frame[len-1]=0;
  }
} Serial2;
""" + extract(uno, "char bpmText", "// 300 columns") + extract(
        uno, "void clearFrame(", "void readESP32Serial("
    ) + extract(esp,"struct TcpSample {","QueueHandle_t tcpSampleQueue") + extract(
        esp, "void sendSampleToDisplay()", "// ================= OPTIONAL"
    ) + r"""
int main(){
  for(sampleCounter=1;sampleCounter<=3001;sampleCounter++){
    leadOffLatched=sampleCounter==1501 || sampleCounter==3001;
    latestBPM=sampleCounter<=100?0:sampleCounter<=1500?76.3f:82.1f;
    latestRR=sampleCounter<=100?0:sampleCounter<=1500?786.4f:731.0f;
    latestQuality=(sampleCounter/100*17)%101;
    float raw=2000,filtered=latestFiltered=(int)(sampleCounter%127)-63,qrs=1;
    if(leadOffLatched){
      char off[]="STATE=LEAD_OFF";
      processLine(off);
      assert(!liveLink && !strcmp(frameText,"--"));
    } else if(sampleCounter%100==0 && sampleCounter!=1900){
      sendSampleToDisplay();
      processLine(Serial2.frame);
      assert(liveLink && lastPacketMs==millis());
      printf("T %s %s %s %s\n",frameText,bpmText,rrText,qualityText);
    }
    if(sampleCounter==800) continue;
    char payload[140];
    int used=0, i=0;
""" + extract(esp,"TcpSample sample = {","// Never wait for Wi-Fi") + r"""
    TcpSample batch[]={sample};
""" + extract(esp,"int length = snprintf(payload + used","if (length <= 0") + r"""
    assert(length>0 && length<(int)sizeof(payload));
    printf("N %s",payload);
  }
}
"""


async def compare(rows, folder):
    tft = {}
    reader = asyncio.StreamReader()
    for row in rows.splitlines():
        if row.startswith("T "):
            _, seq, bpm, rr, quality = row.split()
            tft[int(seq[1:])] = (bpm, rr, quality)
        else:
            assert row.startswith("N ")
            reader.feed_data((row[2:]+"\n").encode())
    reader.feed_eof()
    writer = Mock(wait_closed=AsyncMock())
    with patch.object(main, "DB_PATH", folder/"simulation.db"), patch.object(
        main, "TCP_ENABLED", False
    ), patch.object(main.hub, "publish", new_callable=AsyncMock) as publish:
        async with main.lifespan(main.app):
            await main.serve_esp32(reader, writer)
            events = [call.args[1] for call in publish.await_args_list]
            assert sum(e["type"]=="session_ended" for e in events)==2
            assert not main.active_device_sessions and not main.display_packets
            with main.connect_db() as db:
                assert db.execute("SELECT SUM(sample_count) FROM recording_sessions").fetchone()[0]==2998
    web = {}
    for e in events:
        if e["type"]!="packet":
            continue
        p=e["packet"]
        web[p["sequence"]] = tuple("--" if x is None else f"{x:.1f}" for x in
                                   (p["bpm"], p["rr_ms"])) + (f"{p['sqi']:.0f}%",)
    assert tft.keys()-web.keys()=={800}
    assert web.keys()-tft.keys()=={1900}
    common=tft.keys() & web.keys()
    assert len(common)==28
    for seq in common:
        assert tft[seq]==web[seq], (seq,tft[seq],web[seq])
    assert web[100][:2]==("--","--")
    assert web[200][:2]==("76.3","786.4") and web[2000][:2]==("82.1","731.0")
    print("PASS: 28 shared frames, 84 fields matched, TCP #800 and UART #1900 absent as injected.")
    print("PASS: two sessions, 2998 stored samples, lead-off cleared state, recovery verified.")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        cpp,exe=folder/"check.cpp",folder/"check.exe"
        cpp.write_text(harness(),encoding="utf-8")
        subprocess.run([os.getenv("CXX","g++"),"-std=c++17",str(cpp),"-o",str(exe)],check=True)
        asyncio.run(compare(subprocess.check_output([str(exe)],text=True),folder))
