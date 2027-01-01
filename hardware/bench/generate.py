"""Build an isolated pair of synthetic-only Arduino sketches in a new folder."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
base=here.parent
out=Path(sys.argv[1])
for name in ['BenchTFT','BenchESP']:
    (out/name).mkdir(parents=True,exist_ok=False)
uno=(base/'ECGenius_UNO_TFT_DASHBOARD.ino').read_text(encoding='utf-8-sig')
uno=uno.replace('BENCH   FILTERED ECG   3 s   8 counts/px','SIMULATION   PB-Bench   Key').replace('liveLink?"LIVE"','liveLink?"SIM ONLY"')
uno=uno.replace('void readESP32Serial() {',r'''
void showKey(const char* line) {
  static char previous[13]={};
  if (strlen(line)!=16 || !strcmp(previous,line+4)) return;
  for (byte i=4;i<16;i++) if (!isxdigit(line[i])) return;
  strcpy(previous,line+4);
  tft.setTextSize(1); tft.setTextColor(C_YELLOW,C_BLACK);
  tft.setCursor(180,30); tft.print(previous);
}
void readESP32Serial() {''').replace("if (rxLine[0]=='W')",'''if (!strncmp(rxLine,"KEY,",4)) showKey(rxLine);
        else if (rxLine[0]=='W')''')
(out/'BenchTFT/BenchTFT.ino').write_text('#include <ctype.h>\n'+uno,encoding='utf-8')
source=(base/'ESP32_ECG_WebStream_Fixed.ino').read_text(encoding='utf-8-sig')
uart=source[source.index('void traceColumn('):source.index('// ================= OPTIONAL PYTHON WIFI',source.index('void traceColumn('))]
page=(here/'index.html').read_text(encoding='utf-8')
sketch=(here/'bench.cpp.in').read_text(encoding='utf-8').replace('/*UART*/',uart)
assert all(s not in sketch for s in ('analogRead','adc1_get','WiFi.begin','sendPythonPacket'))
(out/'BenchESP/BenchESP.ino').write_text(sketch,encoding='utf-8')
(out/'BenchESP/page.h').write_text('static const char page[] PROGMEM=R"BENCH('+page+')BENCH";\n',encoding='utf-8')
