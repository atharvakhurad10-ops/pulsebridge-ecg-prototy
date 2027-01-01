/* PulseBridge classic Uno, MCUFRIEND 320x240.
   Use with the matching ESP32 sketch. GPIO17 TX2 to D0 RX, common GND.
   Disconnect that jumper during Uno upload. Simulator bench use only.
*/
#include <MCUFRIEND_kbv.h>
#include <Adafruit_GFX.h>
#include <stdlib.h>
#include <string.h>

MCUFRIEND_kbv tft;

// ===================== COLORS =====================
#define C_BLACK       0x0000
#define C_WHITE       0xFFFF
#define C_CYAN        0x07FF
#define C_GREEN       0x07E0
#define C_RED         0xF800
#define C_YELLOW      0xFFE0
#define C_BLUE        0x001F
#define C_NAVY        0x000F
#define C_PANEL       0x10A2
#define C_PANEL2      0x18C3
#define C_LINE        0x051F
#define C_DARKGREEN   0x0320
#define C_DARKYELLOW  0x8400
#define C_GRAY        0x8410

// ===================== UART =====================
static char rxLine[96];
static uint8_t rxPos = 0;

// ===================== DATA =====================
char bpmText[7]="--", rrText[8]="--", qualityText[6]="--", frameText[12]="--";
const char *statusText="WAITING";
bool liveLink=false, dirty=false;
unsigned long lastPacketMs=0;
// 300 columns x 10 ms. The LCD controller owns the pixels.
static uint16_t column=0;
static uint32_t traceSeq=0, traceTime=0;
static uint8_t tail=0;
static bool visible=false;
static const int X0=10,Y0=49;
void wipeTrace() {
  if (visible) tft.fillRect(X0,Y0,300,101,C_BLACK);
  visible=false; column=0;
}
int fromHex(char a) {
  if (a>='0' && a<='9') return a-'0';
  if (a>='A' && a<='F') return a-'A'+10;
  return -1;
}
void plotColumn(const char* s) {
  if (strlen(s)!=19 || *s!='W') return;
  uint8_t b[9],crc=0;
  for (byte i=0;i<9;i++) {
    int h=fromHex(s[2*i+1]),l=fromHex(s[2*i+2]);
    if (h<0 || l<0) return;
    b[i]=(h<<4)|l;
    crc^=b[i];
    for (byte j=0;j<8;j++) crc=(crc<<1)^((crc&128)?7:0);
  }
  uint32_t n=((uint32_t)b[0]<<24)|((uint32_t)b[1]<<16)|((uint32_t)b[2]<<8)|b[3];
  uint8_t first=b[4],top=b[5],bottom=b[6],last=b[7];
  if (crc || n%5 || bottom>100 || top>first || top>last ||
      bottom<first || bottom<last) return;
  if (visible && n==traceSeq) return;
  if (visible && (n<traceSeq || n-traceSeq>1500 || millis()-traceTime>=250)) wipeTrace();
  bool join=visible && n-traceSeq==5;
  if (visible && !join) {
    // Preserve missing time as a blank region, including across wrap.
    uint16_t gap=(n-traceSeq)/5-1;
    uint16_t a=gap<300-column?gap:300-column;
    if (a) tft.fillRect(X0+column,Y0,a,101,C_BLACK);
    if (gap>a) tft.fillRect(X0,Y0,gap-a,101,C_BLACK);
    column=(column+gap)%300;
  }
  int x=X0+column;
  tft.drawFastVLine(x,Y0,101,C_BLACK);
  tft.drawFastVLine(X0+(column+4)%300,Y0,101,C_BLACK);
  if (column%50==0) {
    for (byte y=0;y<=100;y+=10) tft.drawPixel(x,Y0+y,C_PANEL2);
  } else if (column%4==0) tft.drawPixel(x,Y0+50,C_DARKGREEN);
  if (join && column) {
    if (tail<top) top=tail;
    if (tail>bottom) bottom=tail;
  }
  tft.drawFastVLine(x,Y0+top,bottom-top+1,top==0||bottom==100?C_YELLOW:C_GREEN);
  tail=last; traceSeq=n; traceTime=millis(); visible=true;
  column=(column+1)%300;
}

void drawStaticScreen() {
  tft.fillScreen(C_BLACK);
  tft.setTextColor(C_CYAN); tft.setTextSize(2);
  tft.setCursor(9,6); tft.print(F("PulseBridge"));
  tft.setTextSize(1); tft.setCursor(9,30);
  tft.print(F("BENCH   FILTERED ECG   3 s   8 counts/px"));
  tft.drawRect(8,47,304,105,C_PANEL2);
  tft.setCursor(10,163); tft.print(F("HEART RATE / BPM"));
  tft.setCursor(126,163); tft.print(F("RR / ms"));
  tft.setCursor(240,163); tft.print(F("QUALITY"));
  tft.drawFastHLine(10,204,300,C_PANEL2);
  tft.setCursor(10,218); tft.print(F("METRIC SAMPLE"));
}

// Redraw just one changed character per loop to service the UART often.
char painted[44];
void updateDashboard() {
  const char* fields[]={bpmText,rrText,qualityText,frameText,liveLink?"LIVE":statusText};
  const uint8_t widths[]={5,6,4,11,12};
  const uint8_t left[]={10,126,240,102,167};
  byte k=0;
  for (byte i=0;i<5;i++) {
    byte len=strlen(fields[i]);
    for (byte j=0;j<widths[i];j++,k++) {
      char ch=j<len?fields[i][j]:' ';
      if (painted[k]==ch) continue;
      byte size=i==3?1:2;
      tft.setTextSize(size);
      tft.setTextColor(i==4&&!liveLink?C_YELLOW:i==0?C_GREEN:C_WHITE,C_BLACK);
      tft.setCursor(left[i]+6*size*j,i==3?218:i==4?6:180);
      tft.write(ch);
      painted[k]=ch;
      return;
    }
  }
  dirty=false;
}

void clearFrame(const char *reason) {
  if (!liveLink && !strcmp(reason,statusText)) return;
  statusText=reason;
  liveLink=false;
  strcpy(bpmText,"--"); strcpy(rrText,"--");
  strcpy(qualityText,"--"); strcpy(frameText,"--");
  dirty=true;
}

bool numberField(const char *s, byte digits, byte decimals) {
  byte n=0;
  while (*s>='0' && *s<='9') { ++n; ++s; }
  if (!n || n>digits) return false;
  if (decimals && *s++!='.') return false;
  for (byte i=0;i<decimals;++i,++s) if (*s<'0'||*s>'9') return false;
  return *s==0;
}

// Commit all fields together. Never combine asynchronous legacy status lines.
void processLine(char *line) {
  if (!strcmp(line,"STATE=LEAD_OFF")) { clearFrame("LEAD OFF"); return; }
  if (!strcmp(line,"STATE=ADC_INPUT_FAULT")) { clearFrame("INPUT FAULT"); return; }
  if (!strcmp(line,"STATE=STARTING") || !strcmp(line,"STATE=RELEARNING")) {
    clearFrame("WAITING"); return;
  }
  if (strncmp(line,"ECG,",4)) return;
  char *cursor=line+4;
  char *seq=strsep(&cursor,",");
  char *wave=strsep(&cursor,",");
  char *rate=strsep(&cursor,",");
  char *quality=strsep(&cursor,",");
  char *off=strsep(&cursor,",");
  char *rr=strsep(&cursor,",");
  if (!off || cursor) return;
  if (!rr) { clearFrame("UPDATE ESP32"); return; }
  if (!numberField(seq,10,0) || !numberField(*wave=='-'?wave+1:wave,10,2) ||
      !numberField(rate,3,1) || !numberField(quality,3,0) ||
      !numberField(rr,4,1) || atoi(quality)>100 || strtoul(seq,NULL,10)%100UL) return;
  if (!strcmp(off,"1")) { clearFrame("LEAD OFF"); return; }
  if (strcmp(off,"0")) return;
  float b=atof(rate), r=atof(rr);
  strcpy(bpmText,b>0 && b<300 ? rate : "--");
  strcpy(rrText,r>0 && r<5000 ? rr : "--");
  strcpy(qualityText,quality); strcat(qualityText,"%");
  strcpy(frameText,"#"); strcat(frameText,seq);
  lastPacketMs=millis(); liveLink=true; dirty=true;
}

void readESP32Serial() {
  static bool overflow=false;
  while (Serial.available()) {
    char c=Serial.read();
    if (c=='\r') continue;
    if (c=='\n') {
      rxLine[rxPos]=0;
      if (!overflow && rxPos) {
        if (rxLine[0]=='W') plotColumn(rxLine);
        else {
          processLine(rxLine);
          if (!strncmp(rxLine,"STATE=",6) || (!liveLink && !strncmp(rxLine,"ECG,",4))) wipeTrace();
        }
      }
      rxPos=0; overflow=false;
    } else if (rxPos<sizeof(rxLine)-1 && c) rxLine[rxPos++]=c;
    else overflow=true;
  }
}
void setup() {
  Serial.begin(115200);

  uint16_t ID = tft.readID();

  // Common MCUFRIEND fallback for modules that do not report a useful ID.
  if (ID == 0x0000 || ID == 0xFFFF || ID == 0xD3D3) {
    ID = 0x9341;
  }

  tft.begin(ID);
  tft.setRotation(1);
  tft.setTextWrap(false);

  drawStaticScreen();
  dirty=true;
  updateDashboard();

  lastPacketMs = millis();
}
void loop() {
  readESP32Serial();
  if (liveLink && millis()-lastPacketMs>=2000UL) clearFrame("WAITING");
  if (visible && millis()-traceTime>=250UL) wipeTrace();
  if (dirty) updateDashboard();
}
