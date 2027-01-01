"""Host-only round trip of real firmware functions. Run python hardware/test_trace.py."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
esp = (ROOT / "ESP32_ECG_WebStream_Fixed.ino").read_text(encoding="utf-8-sig")
uno = (ROOT / "ECGenius_UNO_TFT_DASHBOARD.ino").read_text(encoding="utf-8-sig")
code = r"""
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
using std::isfinite;
typedef unsigned char byte;
uint32_t now = 0;
uint32_t millis(){return now;}
struct Output {
  int room=128, count=0;
  char frame[21]={};
  int availableForWrite(){return room;}
  void write(const uint8_t *p, int n){
    assert(n==20 && p[19]=='\n');
    memcpy(frame,p,19); frame[19]=0; ++count;
  }
} Serial2;
#define C_BLACK 0
#define C_PANEL2 1
#define C_DARKGREEN 2
#define C_GREEN 3
#define C_YELLOW 4
struct Screen {
  int x=0,y=0,h=0,color=0,draws=0,erased=0;
  void drawPixel(int,int,int){}
  void fillRect(int a,int b,int w,int height,int) {
    assert(a>=10 && a+w<=310 && b==49 && height==101);
    erased+=w;
  }
  void drawFastVLine(int a,int b,int height,int c){
    assert(a>=10 && a<310 && b>=49 && b+height<=150 && height>0);
    if(c!=C_BLACK){ x=a; y=b; h=height; color=c; ++draws; }
  }
} tft;
"""
code += esp[esp.index("void traceColumn("):esp.index("void sendSampleToDisplay(")]
code += uno[uno.index("static uint16_t column="):uno.index("void drawStaticScreen(")]
code += r"""
void group(uint32_t n,float peak=0) {
  for(int i=0;i<5;i++) traceColumn(n-4+i,i==2?peak:0);
  now+=10;
}
int main(){
  group(5,320);
  assert(Serial2.count==1);
  plotColumn(Serial2.frame);
  assert(tft.x==10 && tft.y==59 && tft.h==41 && tail==50);
  plotColumn(Serial2.frame);
  assert(tft.draws==1);
  group(10);
  Serial2.frame[12]^=1;
  plotColumn(Serial2.frame);
  plotColumn("W0012");
  assert(tft.draws==1);
  group(15,-480);
  plotColumn(Serial2.frame);
  assert(tft.x==12 && tft.h==51 && tft.color==C_YELLOW && tft.erased==1);
  for(int n=20;n<=1505;n+=5){group(n);plotColumn(Serial2.frame);}
  assert(column==1 && tft.x==10 && tft.draws==300);
  Serial2.room=0; group(1510);
  assert(Serial2.count==301);
  Serial2.room=128;
  traceColumn(1511,0);traceColumn(1514,0);traceColumn(1515,0);
  assert(Serial2.count==301);
  now+=300; group(1520); plotColumn(Serial2.frame);
  assert(column==1 && tft.erased==301);
  group(5); plotColumn(Serial2.frame);
  assert(traceSeq==5 && column==1 && tft.erased==601);
  wipeTrace(); assert(!visible && column==0);
  puts("PASS: peak, CRC, truncation, duplicate, gap, clipping, wrap, congestion, partial group, timeout, reset");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    cpp = Path(tmp) / "trace.cpp"
    exe = Path(tmp) / "trace.exe"
    cpp.write_text(code, encoding="utf-8")
    subprocess.run([os.environ.get("CXX","g++"),"-std=c++17",str(cpp),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
