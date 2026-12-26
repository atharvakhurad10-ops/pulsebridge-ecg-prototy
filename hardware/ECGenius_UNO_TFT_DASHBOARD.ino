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
// ===================== SCREEN GEOMETRY =====================
static const int W = 320;
static const int H = 240;

// Header
static const int HEADER_X = 4;
static const int HEADER_Y = 4;
static const int HEADER_W = 312;
static const int HEADER_H = 48;

// Main panels
static const int LEFT_X  = 8;
static const int RIGHT_X = 164;
static const int TOP_Y   = 60;
static const int BOX_W   = 148;
static const int BOX_H   = 68;

static const int MID_Y = 136;
static const int MID_H = 42;

static const int SYS_Y = 184;
static const int SYS_H = 42;

// ===================== HELPERS =====================

void safeCopy(char *dst, const char *src, size_t maxLen) {
  if (maxLen == 0) return;

  size_t i = 0;
  while (src[i] != '\0' && i < maxLen - 1) {
    dst[i] = src[i];
    i++;
  }
  dst[i] = '\0';
}

void clearValueArea(int x, int y, int w, int h) {
  tft.fillRect(x, y, w, h, C_NAVY);
}

void drawPanel(int x, int y, int w, int h) {
  tft.fillRect(x, y, w, h, C_NAVY);
  tft.drawRoundRect(x, y, w, h, 6, C_CYAN);
}

void printCentered(const char *txt, int cx, int y, uint8_t size, uint16_t color) {
  int16_t x1, y1;
  uint16_t tw, th;

  tft.setTextSize(size);
  tft.getTextBounds(txt, 0, y, &x1, &y1, &tw, &th);

  tft.setTextColor(color, C_NAVY);
  tft.setCursor(cx - (tw / 2), y);
  tft.print(txt);
}

void drawStaticScreen() {
  tft.fillScreen(C_BLACK);

  // ---------------- HEADER ----------------
  tft.drawRoundRect(HEADER_X, HEADER_Y, HEADER_W, HEADER_H, 7, C_CYAN);

  tft.setTextSize(2);
  tft.setTextColor(C_CYAN, C_BLACK);
  tft.setCursor(13, 10);
  tft.print("PulseBridge");

  tft.setTextSize(1);
  tft.setTextColor(C_WHITE, C_BLACK);
  tft.setCursor(14, 33);
  tft.print("BENCH MONITOR  |  500 Hz ECG CORE");


  // ---------------- MAIN CARDS ----------------
  drawPanel(LEFT_X, TOP_Y, BOX_W, BOX_H);
  drawPanel(RIGHT_X, TOP_Y, BOX_W, BOX_H);

  tft.setTextSize(1);
  tft.setTextColor(C_CYAN, C_NAVY);

  tft.setCursor(LEFT_X + 12, TOP_Y + 9);
  tft.print("HEART RATE");

  tft.setCursor(RIGHT_X + 12, TOP_Y + 9);
  tft.print("RR INTERVAL");

  // Units
  tft.setTextColor(C_WHITE, C_NAVY);
  tft.setCursor(LEFT_X + 112, TOP_Y + 48);
  tft.print("BPM");

  tft.setCursor(RIGHT_X + 118, TOP_Y + 48);
  tft.print("ms");

  // ---------------- MID CARDS ----------------
  drawPanel(LEFT_X, MID_Y, BOX_W, MID_H);
  drawPanel(RIGHT_X, MID_Y, BOX_W, MID_H);

  tft.setTextColor(C_CYAN, C_NAVY);

  tft.setCursor(LEFT_X + 12, MID_Y + 8);
  tft.print("LEAD STATUS");

  tft.setCursor(RIGHT_X + 12, MID_Y + 8);
  tft.print("SIGNAL QUALITY");

  // ---------------- SYSTEM ----------------
  drawPanel(LEFT_X, SYS_Y, 304, SYS_H);

  tft.setTextColor(C_CYAN, C_NAVY);
  tft.setCursor(LEFT_X + 12, SYS_Y + 7);
  tft.print("DISPLAY SAMPLE");

  tft.setTextColor(C_WHITE, C_NAVY);
  tft.setCursor(LEFT_X + 12, SYS_Y + 25);
  tft.print("ESP32");

  // Footer line
  tft.drawFastHLine(8, 232, 304, C_LINE);
  tft.setTextSize(1);
  tft.setTextColor(C_GRAY, C_BLACK);
  tft.setCursor(10, 234);
  tft.print("PulseBridge  |  5 Hz  |  Simulator only");
}

void updateDashboard() {
  clearValueArea(LEFT_X+8,TOP_Y+24,101,32);
  clearValueArea(RIGHT_X+8,TOP_Y+24,109,32);
  printCentered(bpmText, LEFT_X+59, TOP_Y+27, 3, C_GREEN);
  printCentered(rrText, RIGHT_X+62, TOP_Y+27, 3, C_GREEN);
  clearValueArea(LEFT_X+8,MID_Y+19,132,19);
  printCentered(liveLink ? "LEAD ON" : statusText, LEFT_X+74,MID_Y+21,
                liveLink ? 2 : 1, liveLink ? C_GREEN : C_YELLOW);
  clearValueArea(RIGHT_X+8,MID_Y+19,132,19);
  printCentered(qualityText, RIGHT_X+74,MID_Y+21,2,C_CYAN);
  clearValueArea(LEFT_X+100,SYS_Y+17,190,22);
  printCentered(frameText,LEFT_X+194,SYS_Y+19,2,C_WHITE);
  tft.fillRect(243,15,65,18,C_BLACK);
  tft.setTextColor(liveLink ? C_GREEN : C_YELLOW,C_BLACK);
  tft.setTextSize(1); tft.setCursor(249,20);
  tft.print(liveLink ? "LIVE" : "WAITING");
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
      if (!overflow && rxPos) processLine(rxLine);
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
  updateDashboard();

  lastPacketMs = millis();
}
void loop() {
  readESP32Serial();
  if (liveLink && millis()-lastPacketMs>=2000UL) clearFrame("WAITING");
  if (dirty) { dirty=false; updateDashboard(); }
}
