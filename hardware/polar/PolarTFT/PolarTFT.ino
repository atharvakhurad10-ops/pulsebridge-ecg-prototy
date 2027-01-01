// MCUFRIEND 320x240. Receive only. No synthetic fallback or sensor input.
#include <MCUFRIEND_kbv.h>
MCUFRIEND_kbv screen;
uint8_t packet[314];
uint16_t used=0,x=0;
int prevY=-1;
uint32_t lastFrame=0,lastByte=0,lastSeq=0;
void clearTrace(){
  screen.fillRect(0,82,320,158,0);
  prevY=-1;x=0;
}
void waiting(){
  screen.fillScreen(0);
  screen.setTextColor(0xffff,0);screen.setTextSize(2);
  screen.setCursor(6,8);screen.print(F("Polar H10 | 130 Hz"));
  screen.setCursor(6,40);screen.print(F("Waiting for data"));
  lastFrame=lastSeq=0;prevY=-1;x=0;
}
void setup(){
  Serial.begin(115200);
  uint16_t id=screen.readID();
  if (!id || id==0xffff || id==0xd3d3) id=0x9341;
  screen.begin(id);screen.setRotation(1);screen.setTextWrap(false);
  waiting();
}
uint16_t wordAt(int n){return packet[n]|((uint16_t)packet[n+1]<<8);}
void showFrame(){
  uint32_t seq=wordAt(3)|((uint32_t)wordAt(5)<<16);
  if (!lastSeq) screen.fillRect(0,34,320,46,0);
  else if (seq!=lastSeq+packet[2]) clearTrace();
  lastSeq=seq;
  uint16_t bpm=wordAt(7),rr=wordAt(9);
  screen.setCursor(6,38);screen.print(F("BPM "));
  if(bpm)screen.print(bpm);else screen.print(F("--"));
  screen.print(F("   RR "));
  if(rr)screen.print(rr);else screen.print(F("--"));
  screen.print(F(" ms      "));
  screen.setCursor(6,60);screen.print('#');screen.print(seq);screen.print(F("        "));
  for(int i=11;i<used-1;i+=3){
    int32_t v=(int32_t)wordAt(i)|((int32_t)packet[i+2]<<16);
    if(v&0x800000L)v-=16777216L;
    int y=160-constrain(v/25,-76,76);
    screen.drawFastVLine(x,82,158,0);
    screen.drawPixel(x,160,0x2945);
    if(x && prevY>=0)screen.drawLine(x-1,prevY,x,y,0x07f0);
    prevY=y;x=(x+1)%320;
  }
  lastFrame=millis();
}
void loop(){
  if(lastSeq && millis()-lastFrame>=3000)waiting();
  if(!Serial.available())return;
  if(millis()-lastByte>250)used=0;
  lastByte=millis();
  uint8_t b=Serial.read();
  if(!used && b!=0xa5)return;
  if(used==1 && b!=0x48){used=b==0xa5?1:0;return;}
  packet[used++]=b;
  if(used==3 && (!b || b>100)){used=0;return;}
  if(used>=3 && used==12+3*packet[2]){
    uint8_t sum=0;
    for(int i=0;i<used;i++)sum+=packet[i];
    if(!sum)showFrame();
    used=0;
  }
}