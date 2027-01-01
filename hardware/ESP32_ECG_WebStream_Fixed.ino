/*
  ECG PROJECT - PERMANENT BPM-STABLE ESP32 CORE
  500 Hz acquisition + ECG filtering + QRS/BPM + UART + optional Wi-Fi

  AD8232 -> ESP32
    GND    -> GND
    3.3V   -> 3V3
    OUTPUT -> GPIO32
    LO+    -> GPIO34
    LO-    -> GPIO35
    SDN    -> GPIO33

  ESP32 GPIO17/TX2 -> Arduino UNO/Mega RX
  Common GND

  No push button. Measurement starts automatically.

  IMPORTANT:
  - qrsDerivativePrevious is used ONLY for the QRS derivative.
  - peakPrevious / peakPrevious2 are used ONLY for 3-sample
    local-maximum detection.
  - The local-maximum detector explicitly advances both peak
    history variables on every sample.
  - Wi-Fi is configured from the PulseBridge dashboard over USB.

  Engineering/educational prototype; not a clinically validated
  diagnostic device.
*/

#include <Arduino.h>
#include <WiFi.h>
#include <Preferences.h>
#include <WiFiUdp.h>
#include <mbedtls/md.h>
#include <stdio.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>

// ================= USER CONFIGURATION =================
// Network work runs on the streaming task.
// USB provisioning and streaming are enabled by default.
#define USE_WIFI 1

#if USE_WIFI
const uint16_t PYTHON_SERVER_PORT = 8080;
WiFiClient pythonClient;
struct TcpSample {
  uint32_t sequence;
  uint32_t deviceUs;
  float raw;
  float filtered;
  float qrs;
  float bpm;
  float rr;
  float quality;
  uint8_t leadOff;
};
QueueHandle_t tcpSampleQueue = nullptr;
volatile bool tcpStreamConnected = false;
#endif

// ================= PINS =================
static const int ECG_PIN  = 32;
static const int LO_PLUS  = 34;
static const int LO_MINUS = 35;
static const int SDN_PIN  = 33;

static const int UART_RX = 16;
static const int UART_TX = 17;

// ================= SAMPLING =================
static const uint32_t SAMPLE_PERIOD_US = 2000UL; // 500 Hz
static const uint32_t STATUS_PERIOD_MS = 1000UL;

// Display is intentionally decimated. ECG acquisition, filtering, QRS
// processing and BPM detection remain at the full 500 Hz rate.
// 100 samples at 500 Hz = 5 display packets per second.
static const uint32_t DISPLAY_DECIMATION = 100UL;

// ================= ADC FAULT LIMITS =================
// These are diagnostic/protection thresholds, not ECG thresholds.
static const int ADC_HIGH_FAULT = 4090;
static const int ADC_LOW_FAULT  = 5;

// ================= BIQUAD =================
struct Biquad {
  float b0, b1, b2, a1, a2;
  float x1, x2, y1, y2;

  float process(float x) {
    float y = b0*x + b1*x1 + b2*x2 - a1*y1 - a2*y2;
    x2 = x1;
    x1 = x;
    y2 = y1;
    y1 = y;
    return y;
  }

  void reset() {
    x1 = 0.0f;
    x2 = 0.0f;
    y1 = 0.0f;
    y2 = 0.0f;
  }
};

// 50 Hz notch, fs=500 Hz
Biquad notch50 = {
  0.98963618f, -1.60126497f, 0.98963618f,
 -1.60126497f, 0.97927235f,
  0,0,0,0
};

// 4th-order 0.5-40 Hz ECG band-pass, fs=500 Hz
Biquad ecgBP[4] = {
  {0.00213880f, 0.00427760f, 0.00213880f,
   -1.22787588f, 0.39352306f, 0,0,0,0},

  {1.0f, 2.0f, 1.0f,
   -1.48666367f, 0.69496756f, 0,0,0,0},

  {1.0f, -2.0f, 1.0f,
   -1.98821547f, 0.98825642f, 0,0,0,0},

  {1.0f, -2.0f, 1.0f,
   -1.99524675f, 0.99528641f, 0,0,0,0}
};

// 3-stage 5-20 Hz QRS branch, fs=500 Hz
Biquad qrsBP[3] = {
  {0.00069934965f, 0.00139869930f, 0.00069934965f,
   -1.81282056f, 0.827271946f, 0,0,0,0},

  {1.0f, 0.0f, -1.0f,
   -1.81090272f, 0.863500732f, 0,0,0,0},

  {1.0f, -2.0f, 1.0f,
   -1.95535341f, 0.959664091f, 0,0,0,0}
};

// ================= QRS INTEGRATION =================
static const int INTEGRATION_SAMPLES = 38; // 76 ms at 500 Hz
float integrationBuffer[INTEGRATION_SAMPLES];
int integrationIndex = 0;
float integrationSum = 0.0f;

// Previous QRS-filtered sample for derivative.
// DO NOT remove this.
float qrsDerivativePrevious = 0.0f;

// Three-sample local-maximum history.
// DO NOT confuse these with qrsDerivativePrevious.
float peakPrevious = 0.0f;
float peakPrevious2 = 0.0f;

// ================= DETECTOR =================
static const uint32_t LEARNING_SAMPLES = 1000UL; // 2 s at 500 Hz
static const uint32_t MIN_RR_US = 300000UL;      // 200 BPM
static const uint32_t MAX_RR_US = 2000000UL;     // 30 BPM
static const uint32_t REFRACTORY_US = 280000UL;  // 280 ms

static const float PROMINENCE_FACTOR = 0.30f;

uint32_t learningSamples = 0;
float learningSum = 0.0f;
float learningSqSum = 0.0f;
bool detectorReady = false;

float signalLevel = 0.0f;
float noiseLevel = 0.0f;
float threshold = 0.0f;

bool havePeak = false;
uint32_t lastPeakUs = 0;

// ================= RR =================
static const int RR_HISTORY_SIZE = 9;
float rrHistory[RR_HISTORY_SIZE];
int rrCount = 0;

// ================= OUTPUT =================
float latestRaw = 0.0f;
float latestFiltered = 0.0f;
float latestQRS = 0.0f;
float latestBPM = 0.0f;
float latestRR = 0.0f;
float latestQuality = 0.0f;

// ================= QUALITY =================
float qualityAbsSum = 0.0f;
float qualityDiffSum = 0.0f;
uint32_t qualitySamples = 0;
float previousFiltered = 0.0f;

// ================= STATE =================
enum RhythmState {
  RHYTHM_LEARNING,
  RHYTHM_STABLE,
  RHYTHM_VARIABLE
};

RhythmState rhythmState = RHYTHM_LEARNING;

uint32_t sampleCounter = 0;
uint32_t nextSampleUs = 0;
uint32_t lastStatusMs = 0;

// Persistent lead-off state.
// Lead-off persistence is handled by leadOffCount/leadOffLatched below.
// (No one-sample lead-off reset is allowed.)

// Hardware fault filtering. Short transients on LO+/LO- or the ADC input
// must NOT erase a valid BPM/RR result. A fault is accepted only after
// 25 consecutive samples (50 ms at 500 Hz).
static const uint16_t FAULT_CONFIRM_SAMPLES = 25;
uint16_t adcFaultCount = 0;
bool adcFaultLatched = false;
uint16_t leadOffCount = 0;
bool leadOffLatched = false;

// ================= HELPERS =================
bool leadOff() {
  return (digitalRead(LO_PLUS) == HIGH ||
          digitalRead(LO_MINUS) == HIGH);
}

bool adcSaturated(int raw) {
  return (raw >= ADC_HIGH_FAULT || raw <= ADC_LOW_FAULT);
}

void resetFilters() {
  notch50.reset();

  for (int i = 0; i < 4; i++) {
    ecgBP[i].reset();
  }

  for (int i = 0; i < 3; i++) {
    qrsBP[i].reset();
  }

  for (int i = 0; i < INTEGRATION_SAMPLES; i++) {
    integrationBuffer[i] = 0.0f;
  }

  integrationIndex = 0;
  integrationSum = 0.0f;

  qrsDerivativePrevious = 0.0f;
  peakPrevious = 0.0f;
  peakPrevious2 = 0.0f;
  previousFiltered = 0.0f;
}

void resetDetector() {
  learningSamples = 0;
  learningSum = 0.0f;
  learningSqSum = 0.0f;
  detectorReady = false;

  signalLevel = 0.0f;
  noiseLevel = 0.0f;
  threshold = 0.0f;

  havePeak = false;
  lastPeakUs = 0;

  rrCount = 0;

  for (int i = 0; i < RR_HISTORY_SIZE; i++) {
    rrHistory[i] = 0.0f;
  }

  latestBPM = 0.0f;
  latestRR = 0.0f;

  rhythmState = RHYTHM_LEARNING;
}

void resetProcessing() {
  resetFilters();
  resetDetector();

  latestRaw = 0.0f;
  latestFiltered = 0.0f;
  latestQRS = 0.0f;
  latestQuality = 0.0f;

  qualityAbsSum = 0.0f;
  qualityDiffSum = 0.0f;
  qualitySamples = 0;
}

float processMainECG(float raw) {
  float x = notch50.process(raw);

  for (int i = 0; i < 4; i++) {
    x = ecgBP[i].process(x);
  }

  return x;
}

float processQRS(float filtered) {
  float x = filtered;

  for (int i = 0; i < 3; i++) {
    x = qrsBP[i].process(x);
  }

  // Derivative stage.
  float derivative = x - qrsDerivativePrevious;
  qrsDerivativePrevious = x;

  // Squaring.
  float squared = derivative * derivative;

  // 76 ms moving-window integration.
  integrationSum -= integrationBuffer[integrationIndex];
  integrationBuffer[integrationIndex] = squared;
  integrationSum += squared;

  integrationIndex++;
  if (integrationIndex >= INTEGRATION_SAMPLES) {
    integrationIndex = 0;
  }

  return integrationSum / (float)INTEGRATION_SAMPLES;
}

void updateLearning(float qrs) {
  if (detectorReady) return;

  learningSamples++;
  learningSum += qrs;
  learningSqSum += qrs * qrs;

  if (learningSamples >= LEARNING_SAMPLES) {

    float mean =
      learningSum / (float)learningSamples;

    float variance =
      (learningSqSum / (float)learningSamples) -
      (mean * mean);

    if (variance < 0.0f) {
      variance = 0.0f;
    }

    float stddev = sqrtf(variance);

    noiseLevel = mean + 0.5f * stddev;
    signalLevel = mean + 2.0f * stddev;

    if (signalLevel <= noiseLevel) {
      signalLevel = noiseLevel + 1e-6f;
    }

    threshold =
      noiseLevel +
      0.25f * (signalLevel - noiseLevel);

    if (threshold < 1e-12f) {
      threshold = 1e-12f;
    }

    detectorReady = true;
    rhythmState = RHYTHM_LEARNING;
  }
}

void updateAdaptiveThreshold(float qrs) {
  if (!detectorReady) return;

  if (qrs > threshold) {
    signalLevel =
      0.995f * signalLevel +
      0.005f * qrs;
  } else {
    noiseLevel =
      0.995f * noiseLevel +
      0.005f * qrs;
  }

  if (signalLevel < noiseLevel) {
    signalLevel = noiseLevel + 1e-9f;
  }

  threshold =
    noiseLevel +
    0.25f * (signalLevel - noiseLevel);

  if (threshold < 1e-12f) {
    threshold = 1e-12f;
  }
}

float medianRR() {
  if (rrCount <= 0) {
    return 0.0f;
  }

  float temp[RR_HISTORY_SIZE];

  for (int i = 0; i < rrCount; i++) {
    temp[i] = rrHistory[i];
  }

  for (int i = 0; i < rrCount - 1; i++) {
    for (int j = i + 1; j < rrCount; j++) {
      if (temp[j] < temp[i]) {
        float t = temp[i];
        temp[i] = temp[j];
        temp[j] = t;
      }
    }
  }

  if (rrCount & 1) {
    return temp[rrCount / 2];
  }

  return 0.5f *
         (temp[rrCount / 2 - 1] +
          temp[rrCount / 2]);
}

bool rrPlausible(float rrMs) {
  return (rrMs >= 300.0f &&
          rrMs <= 2000.0f);
}

bool acceptRR(float rrMs) {
  if (!rrPlausible(rrMs)) {
    return false;
  }

  // Reject a new interval only after enough history exists.
  if (rrCount >= 3) {

    float med = medianRR();

    float deviation =
      fabsf(rrMs - med) /
      (med + 1e-6f);

    if (deviation > 0.30f) {
      return false;
    }
  }

  if (rrCount < RR_HISTORY_SIZE) {
    rrHistory[rrCount++] = rrMs;
  } else {
    for (int i = 1; i < RR_HISTORY_SIZE; i++) {
      rrHistory[i - 1] = rrHistory[i];
    }

    rrHistory[RR_HISTORY_SIZE - 1] = rrMs;
  }

  if (rrCount < 3) {
    latestRR = rrMs;
    latestBPM = 0.0f;
    rhythmState = RHYTHM_LEARNING;
    return true;
  }

  float med = medianRR();

  latestRR = med;
  latestBPM = 60000.0f / med;

  float mean = 0.0f;

  for (int i = 0; i < rrCount; i++) {
    mean += rrHistory[i];
  }

  mean /= (float)rrCount;

  float variance = 0.0f;

  for (int i = 0; i < rrCount; i++) {
    float d = rrHistory[i] - mean;
    variance += d * d;
  }

  variance /= (float)rrCount;

  float cv =
    sqrtf(variance) /
    (mean + 1e-6f);

  rhythmState =
    (cv < 0.12f)
      ? RHYTHM_STABLE
      : RHYTHM_VARIABLE;

  return true;
}

bool confirmPeak(uint32_t peakUs) {

  if (!havePeak) {
    havePeak = true;
    lastPeakUs = peakUs;
    return true;
  }

  uint32_t rrUs =
    peakUs - lastPeakUs;

  if (rrUs < REFRACTORY_US) {
    return false;
  }

  // Only physiologically plausible intervals are allowed to move the
  // timing reference. This is important for recovery after one missed or
  // rejected beat: otherwise the detector can remain locked to an old peak.
  if (rrUs < MIN_RR_US ||
      rrUs > MAX_RR_US) {
    return false;
  }

  float rrMs =
    rrUs / 1000.0f;

  bool accepted =
    acceptRR(rrMs);

  // Always advance the peak timing reference after a plausible interval,
  // even when the RR was rejected as a variability/outlier. This prevents
  // one false/missed beat from permanently poisoning subsequent RR timing.
  lastPeakUs = peakUs;

  return accepted;
}

// ================= CORRECTED R-PEAK DETECTOR =================
void detectRPeak(float integrated, uint32_t nowUs) {

  // peakPrevious is the middle sample of a 3-sample window:
  //
  // peakPrevious2  peakPrevious  integrated
  //       x1            x2           x3
  //
  // x2 is a local maximum when x2 > x1 and x2 >= x3.

  bool localMaximum =
    (peakPrevious > peakPrevious2) &&
    (peakPrevious >= integrated);

  // SAVE THE CURRENT SAMPLE HISTORY ON EVERY CALL.
  // This was the critical missing operation in the previous code.
  float candidateValue = peakPrevious;

  peakPrevious2 = peakPrevious;
  peakPrevious = integrated;

  if (!localMaximum) {
    return;
  }

  if (!detectorReady) {
    return;
  }

  if (candidateValue <= threshold) {
    return;
  }

  float requiredLevel =
    noiseLevel +
    PROMINENCE_FACTOR *
    (signalLevel - noiseLevel);

  if (candidateValue < requiredLevel) {
    return;
  }

  // The candidate is one sample behind the current sample.
  uint32_t candidateUs =
    nowUs - SAMPLE_PERIOD_US;

  if (havePeak) {

    uint32_t elapsed =
      candidateUs - lastPeakUs;

    if (elapsed < REFRACTORY_US) {
      return;
    }
  }

  bool accepted =
    confirmPeak(candidateUs);

  // Adapt the signal level only when a real peak was accepted,
  // or when this is the first peak establishing the reference.
  if (accepted) {
    signalLevel =
      0.99f * signalLevel +
      0.01f * candidateValue;
  }
}

void updateQuality(float filtered) {

  float absSignal =
    fabsf(filtered);

  float diff =
    filtered - previousFiltered;

  previousFiltered =
    filtered;

  qualityAbsSum += absSignal;
  qualityDiffSum += fabsf(diff);
  qualitySamples++;

  if (qualitySamples >= 250) {

    float signalMean =
      qualityAbsSum /
      (float)qualitySamples;

    float noiseMean =
      qualityDiffSum /
      (float)qualitySamples;

    float ratio =
      signalMean /
      (noiseMean + 1e-6f);

    float score =
      100.0f *
      ratio /
      (ratio + 1.0f);

    latestQuality =
      constrain(score, 0.0f, 100.0f);

    qualityAbsSum = 0.0f;
    qualityDiffSum = 0.0f;
    qualitySamples = 0;
  }
}

const char* rhythmText() {

  if (rhythmState == RHYTHM_STABLE) {
    return "STABLE";
  }

  if (rhythmState == RHYTHM_VARIABLE) {
    return "VARIABLE";
  }

  return "LEARNING";
}

// ================= UNO/MEGA UART =================

void sendStatusToDisplay(const char* state) {
  Serial2.print("STATE=");
  Serial2.println(state);
}

// Five consecutive filtered samples per 10 ms column. Send the envelope
// plus endpoints so a narrow peak survives horizontal compression.
// W + 8 hex sample digits + first/top/bottom/last (2 each) + CRC-8 + LF.
void traceColumn(uint32_t seq, float value) {
  static uint32_t prev;
  static uint8_t count, first, top, bottom;
  if (!isfinite(value)) { count=0; return; }
  if (seq != prev+1U) count=0;
  prev=seq;
  uint8_t y = value >= 400 ? 0 : value <= -400 ? 100 : 50-(int)roundf(value/8);
  if (!count) top=bottom=first=y;
  if (y<top) top=y;
  if (y>bottom) bottom=y;
  ++count;
  if (seq%5) return;
  bool complete=count==5;
  count=0;
  if (!complete || Serial2.availableForWrite()<20) return;
  const char hex[]="0123456789ABCDEF";
  uint8_t data[9]={(uint8_t)(seq>>24),(uint8_t)(seq>>16),(uint8_t)(seq>>8),
                   (uint8_t)seq,first,top,bottom,y,0};
  char line[20]; line[0]='W'; line[19]='\n';
  for (int i=0;i<9;i++) {
    if (i<8) {
      data[8]^=data[i];
      for (int j=0;j<8;j++) data[8]=(data[8]<<1)^((data[8]&128)?7:0);
    }
    line[1+i*2]=hex[data[i]>>4]; line[2+i*2]=hex[data[i]&15];
  }
  Serial2.write((const uint8_t*)line,sizeof(line));
}

// Sends one display packet only when called by the 5 Hz decimated path.
void sendSampleToDisplay() {

  // Same printf precision and sample number as the Wi-Fi stream.
  char frame[84];
  int n=snprintf(frame,sizeof(frame),"ECG,%lu,%.2f,%.1f,%.0f,%u,%.1f\n",
      (unsigned long)sampleCounter,latestFiltered,latestBPM,latestQuality,
      (unsigned)leadOffLatched,latestRR);
  if (n>0 && n<(int)sizeof(frame)) Serial2.write((const uint8_t*)frame,n);
}

// ================= OPTIONAL PYTHON WIFI =================

#if USE_WIFI

// USB provisioning runs in the network task. Never print credentials.
Preferences prefs;
String pairKey, hostHint;
bool haveProfile = false;
uint32_t joinStarted = 0;
String alternateProfile;
bool usingAlternate = false;

String decodeHex(const String &hex) {
  String out;
  if (hex.length() % 2) return "";
  for (unsigned i=0; i<hex.length(); i+=2) {
    if (!isxdigit(hex[i]) || !isxdigit(hex[i+1])) return "";
    char ch = strtoul(hex.substring(i,i+2).c_str(), nullptr, 16);
    if (!ch) return "";
    out += ch;
  }
  return out;
}

bool applyProfile(String line, bool save) {
  int a=line.indexOf(':'), b=line.indexOf(':',a+1), c=line.indexOf(':',b+1);
  if (a<=0 || b<=a || c<=b) return false;
  String name=decodeHex(line.substring(0,a)), password=decodeHex(line.substring(a+1,b));
  String key=line.substring(b+1,c), hint=line.substring(c+1);
  IPAddress ip;
  if (!name.length() || name.length()>32 || password.length()<8 || password.length()>63 ||
      key.length()!=64 || !ip.fromString(hint)) return false;
  for (int i=0;i<64;i++) if (!isxdigit(key[i])) return false;
  if (save) {
    // Only retain another SSID for the same paired receiver. Never restore a former laptop.
    String previous=prefs.getString("profile","");
    int sep=previous.indexOf(':');
    String other=(sep>0 && previous.substring(0,sep)!=line.substring(0,a))
      ? previous : prefs.getString("alternate","");
    if (other.indexOf(":"+key+":") < 0 || other.startsWith(line.substring(0,a)+":")) other="";
    if (prefs.putString("profile",line)!=line.length()) return false;
    if (other.length()) {
      if (prefs.putString("alternate",other)!=other.length()) {
        prefs.remove("alternate");
        other="";
      }
    } else prefs.remove("alternate");
    alternateProfile=other;
    usingAlternate=false;
  }
  joinStarted=millis();
  pairKey=key;
  hostHint=hint;
  bool switching=haveProfile;
  haveProfile=true;
  if (save || switching) {
    tcpStreamConnected=false;
    pythonClient.stop();
    WiFi.disconnect();
    vTaskDelay(pdMS_TO_TICKS(150));
  }
  WiFi.begin(name.c_str(),password.c_str());
  return true;
}

void usbSettings() {
  static String line;
  while (Serial.available()) {
    char ch=Serial.read();
    if (ch=='\n') {
      if (line=="PB1?") Serial.println("PB1:READY");
      if (line.startsWith("PB1:SET:")) {
        bool ok=applyProfile(line.substring(8),true);
        Serial.println(ok?"PB1:SAVED":"PB1:INVALID");
      }
      if (line=="PB1:STATUS") {
        Serial.print("PB1:LINK:");
        Serial.print(!haveProfile ? "EMPTY" : WiFi.status()!=WL_CONNECTED ? "JOINING" :
                     tcpStreamConnected ? "STREAM" : "SEARCH");
        Serial.print(usingAlternate ? ":BACKUP:" : ":PRIMARY:");
        Serial.println(alternateProfile.length() ? 2 : 1);
      }
      if (line=="PB1:CLEAR") {
        prefs.remove("profile");
        prefs.remove("alternate");
        alternateProfile="";
        usingAlternate=false;
        pairKey="";
        hostHint="";
        tcpStreamConnected=false;
        pythonClient.stop();
        haveProfile=false;
        WiFi.disconnect(false,true);
        Serial.println("PB1:CLEARED");
      }
      line="";
    } else if (ch!='\r' && line.length()<340) line+=ch;
  }
}

// Challenge the paired computer on the local network. Never send the key over Wi-Fi.
bool locateReceiver(IPAddress &ip) {
  WiFiUDP udp;
  if (!udp.begin(38082)) return false;
  char nonce[33];
  snprintf(nonce,sizeof(nonce),"%08lx%08lx%08lx%08lx",(unsigned long)esp_random(),
    (unsigned long)esp_random(),(unsigned long)esp_random(),(unsigned long)esp_random());
  String query=String("PB1 ")+nonce;
  IPAddress hint;
  hint.fromString(hostHint);
  for (IPAddress target : {hint, WiFi.broadcastIP()}) {
    udp.beginPacket(target,38081);
    udp.print(query);
    udp.endPacket();
  }
  uint32_t start=millis();
  while (millis()-start<650) {
    if (udp.parsePacket()) {
      ip=udp.remoteIP();
      char answer[66]={};
      int n=udp.read((uint8_t*)answer,65);
      if (n!=64) continue;
      String msg=query+" "+ip.toString();
      unsigned char mac[32];
      if (mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
          (const unsigned char*)pairKey.c_str(),pairKey.length(),
          (const unsigned char*)msg.c_str(),msg.length(),mac)!=0) continue;
      char expected[65];
      for (int i=0;i<32;i++) snprintf(expected+2*i,3,"%02x",mac[i]);
      if (memcmp(answer,expected,64)==0) {
        hostHint=ip.toString();
        return true;
      }
    }
    vTaskDelay(pdMS_TO_TICKS(15));
  }
  return false;
}

void maintainWiFi() {

  static bool reportedConnected = false;

  if (WiFi.status() == WL_CONNECTED) {
    if (!reportedConnected) {
      Serial.print("WIFI_CONNECTED IP=");
      Serial.println(WiFi.localIP());
      reportedConnected = true;
    }
    return;
  }

  if (reportedConnected) {
    Serial.println("WIFI_DISCONNECTED");
    reportedConnected = false;
  }
}

void sendPythonPacket(
  float raw,
  float filtered,
  float qrs
) {
  if (tcpSampleQueue == nullptr || !tcpStreamConnected) return;
  TcpSample sample = {
    sampleCounter, micros(), raw, filtered, qrs,
    latestBPM, latestRR, latestQuality,
    (uint8_t)leadOffLatched
  };
  // Never wait for Wi-Fi/TCP in the 500 Hz acquisition loop.
  if (xQueueSend(tcpSampleQueue, &sample, 0) != pdTRUE) {
    static uint32_t lastDropReport = 0;
    if (millis() - lastDropReport >= 5000UL) {
      lastDropReport = millis();
      Serial.println("TCP_QUEUE_FULL: TCP stream is slower than acquisition");
    }
  }
}

void tcpStreamTask(void*) {
  uint32_t lastTcpAttempt = 0;
  uint32_t lastActivity = 0;
  TcpSample sample;
  TcpSample batch[10];
  for (;;) {
    usbSettings();
    // The laptop may be on a hotspot while the home router remains in range.
    // Keep a working stream, otherwise rotate after a bounded discovery window.
    bool associated=WiFi.status()==WL_CONNECTED;
    if (associated && tcpStreamConnected && pythonClient.connected()) joinStarted=millis();
    if (haveProfile && millis()-joinStarted >= (associated ? 45000UL : 20000UL)) {
      joinStarted=millis();
      if (alternateProfile.length()) {
        String next=usingAlternate ? prefs.getString("profile","") : alternateProfile;
        if (applyProfile(next,false)) usingAlternate=!usingAlternate;
      } else if (!associated) applyProfile(prefs.getString("profile",""),false);
    }
    if (!haveProfile || WiFi.status() != WL_CONNECTED) {
      if (tcpStreamConnected) pythonClient.stop();
      tcpStreamConnected = false;
      xQueueReset(tcpSampleQueue);
      vTaskDelay(pdMS_TO_TICKS(100));
      continue;
    }
    if (!pythonClient.connected()) {
      tcpStreamConnected = false;
      xQueueReset(tcpSampleQueue);
      uint32_t now = millis();
      if (now - lastTcpAttempt < 2000UL) {
        vTaskDelay(pdMS_TO_TICKS(50));
        continue;
      }
      lastTcpAttempt = now;
      IPAddress receiver;
      if (!locateReceiver(receiver) || !pythonClient.connect(receiver, PYTHON_SERVER_PORT, 1000)) {
        Serial.println("TCP_CONNECT_FAILED");
        vTaskDelay(pdMS_TO_TICKS(100));
        continue;
      }
      Serial.println("TCP_CONNECTED");
      lastActivity=millis();
      tcpStreamConnected = true;
    }
    if (xQueueReceive(tcpSampleQueue, &sample, pdMS_TO_TICKS(100)) != pdTRUE) {
      // Keep the receiver's 15-second idle timer alive without generating measurements.
      if (millis()-lastActivity>=3000UL) {
        lastActivity=millis();
        if (pythonClient.print("PB1:IDLE\n")!=9) {
          tcpStreamConnected=false;
          pythonClient.stop();
        }
      }
      continue;
    }
    lastActivity=millis();
    int count = 1;
    batch[0] = sample;
    // Briefly wait for a full group so Wi-Fi writes happen in ~20 ms batches.
    while (count < 10 && xQueueReceive(tcpSampleQueue, &batch[count], pdMS_TO_TICKS(18)) == pdTRUE) {
      count++;
    }
    char payload[1400];
    size_t used = 0;
    bool formatOk = true;
    for (int i = 0; i < count; i++) {
      int length = snprintf(payload + used, sizeof(payload) - used,
        "%lu,%lu,%.2f,%.4f,%.6f,%.1f,%.1f,%.0f,%u\n",
        (unsigned long)batch[i].sequence, (unsigned long)batch[i].deviceUs,
        batch[i].raw, batch[i].filtered, batch[i].qrs, batch[i].bpm, batch[i].rr,
        batch[i].quality, (unsigned)batch[i].leadOff);
      if (length <= 0 || (size_t)length >= sizeof(payload) - used) {
        formatOk = false;
        break;
      }
      used += (size_t)length;
    }
    if (!formatOk || pythonClient.write((const uint8_t*)payload, used) != used) {
      tcpStreamConnected = false;
      pythonClient.stop();
      Serial.println("TCP_WRITE_FAILED");
    }
    taskYIELD();
  }
}

#endif

// ================= SETUP =================

void setup() {

  Serial.begin(115200);

  Serial2.begin(
    115200,
    SERIAL_8N1,
    UART_RX,
    UART_TX
  );

  pinMode(LO_PLUS, INPUT);
  pinMode(LO_MINUS, INPUT);

  pinMode(SDN_PIN, OUTPUT);
  digitalWrite(SDN_PIN, HIGH);

  analogReadResolution(12);

  analogSetPinAttenuation(
    ECG_PIN,
    ADC_11db
  );

  resetProcessing();

#if USE_WIFI
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);
  prefs.begin("pulsebridge",false);
  if (!applyProfile(prefs.getString("profile",""),false)) Serial.println("PB1:SETUP_REQUIRED");
  else {
    String other=prefs.getString("alternate","");
    if (other.indexOf(":"+pairKey+":")>=0) alternateProfile=other;
  }
  tcpSampleQueue = xQueueCreate(128, sizeof(TcpSample));
  if (tcpSampleQueue != nullptr) {
    xTaskCreatePinnedToCore(tcpStreamTask, "ecg_tcp_stream", 10240, nullptr, 1, nullptr, 0);
  } else {
    Serial.println("TCP_QUEUE_CREATE_FAILED");
  }
  Serial.println("WIFI_CONNECTING");
#endif

  nextSampleUs =
    micros() + SAMPLE_PERIOD_US;

  lastStatusMs =
    millis();

  Serial.println();
  Serial.println("================================");
  Serial.println("PERMANENT BPM-STABLE ECG ESP32 CORE");
  Serial.println("================================");
  Serial.println("Sampling: 500 Hz");
  Serial.println("Display UART: 100 Hz trace, 5 Hz metrics");
  Serial.println("Display baud: 115200");
  Serial.println("ADC fault confirm: 25 samples");
  Serial.println("Notch: 50 Hz");
  Serial.println("ECG band: 0.5-40 Hz");
  Serial.println("QRS band: 5-20 Hz");
  Serial.println("QRS integration: 76 ms");
  Serial.println("Automatic start");
  Serial.println("No push button");
  Serial.println("AD8232 OUT -> GPIO32");
  Serial.println("LO+ -> GPIO34");
  Serial.println("LO- -> GPIO35");
  Serial.println("SDN -> GPIO33");
#if USE_WIFI
  Serial.println("WiFi: ON (TCP streaming enabled)");
#else
  Serial.println("WiFi: OFF");
#endif
  Serial.println("================================");

  Serial2.println("STATE=STARTING");
}

// ================= LOOP =================

void loop() {

#if USE_WIFI
  maintainWiFi();
#endif

  uint32_t nowUs =
    micros();

  if ((int32_t)(nowUs - nextSampleUs) < 0) {
    return;
  }

  // Keep the 500 Hz timing reference.
  nextSampleUs += SAMPLE_PERIOD_US;

  sampleCounter++;

  bool currentLeadOff =
    leadOff();

  // ---------- LEAD-OFF FILTERING ----------
  // LO+ / LO- can briefly glitch. Never erase BPM/RR because of one
  // transient sample. Require 25 consecutive lead-off samples first.
  if (currentLeadOff) {

    if (leadOffCount < FAULT_CONFIRM_SAMPLES) {
      leadOffCount++;
    }

    if (leadOffCount >= FAULT_CONFIRM_SAMPLES) {

      if (!leadOffLatched) {
        resetProcessing();
        leadOffLatched = true;
        Serial2.println("STATE=LEAD_OFF");
        latestBPM = 0.0f;
        latestRR = 0.0f;
        latestQuality = 0.0f;
#if USE_WIFI
        // Close the backend recording as soon as the debounced lead-off edge
        // is confirmed, without waiting for the next one-second status tick.
        sendPythonPacket(0.0f, 0.0f, 0.0f);
#endif
      }

      if (millis() - lastStatusMs >= STATUS_PERIOD_MS) {
        lastStatusMs = millis();
        Serial.println("LEAD_OFF_CONFIRMED");
        sendStatusToDisplay("LEAD_OFF");
      }
    }

    latestRaw = (float)analogRead(ECG_PIN);
    return;
  }

  // A valid LO state breaks the consecutive lead-off condition. If a real
  // lead-off had been confirmed, start a clean learning cycle.
  leadOffCount = 0;

  if (leadOffLatched) {
    resetProcessing();
    leadOffLatched = false;
    Serial2.println("STATE=RELEARNING");
    Serial.println("STATE=RELEARNING");
    return;
  }

  // ---------- RAW ----------
  int rawADC =
    analogRead(ECG_PIN);

  latestRaw =
    (float)rawADC;

  // ---------- ADC SATURATION FILTERING ----------
  // A single ADC rail sample is not enough to declare a hardware fault.
  // Preserve the current BPM/RR through short ADC glitches.
  if (adcSaturated(rawADC)) {

    if (adcFaultCount < FAULT_CONFIRM_SAMPLES) {
      adcFaultCount++;
    }

    if (adcFaultCount >= FAULT_CONFIRM_SAMPLES) {

      if (!adcFaultLatched) {
        resetProcessing();
        adcFaultLatched = true;
        Serial2.println("STATE=ADC_INPUT_FAULT");
        latestBPM = 0.0f;
        latestRR = 0.0f;
        latestQuality = 0.0f;
      }

      if (millis() - lastStatusMs >= STATUS_PERIOD_MS) {
        lastStatusMs = millis();
        Serial.print("ADC_INPUT_FAULT RAW=");
        Serial.print(rawADC);
        Serial.print(" COUNT=");
        Serial.println(adcFaultCount);
        sendStatusToDisplay("ADC_INPUT_FAULT");
      }
    }

    // Never feed a rail value into the filters.
    return;
  }

  // A valid ADC sample breaks the consecutive-fault condition. If a
  // persistent fault had been confirmed, start a clean learning cycle.
  adcFaultCount = 0;

  if (adcFaultLatched) {
    resetProcessing();
    adcFaultLatched = false;
    Serial2.println("STATE=RELEARNING");
    Serial.println("STATE=RELEARNING");
    return;
  }

  float raw =
    (float)rawADC;

  // ---------- MAIN ECG ----------
  float filtered =
    processMainECG(raw);

  latestFiltered =
    filtered;

  // ---------- QRS ----------
  float qrs =
    processQRS(filtered);

  latestQRS =
    qrs;

  // ---------- LEARNING ----------
  updateLearning(qrs);

  // ---------- ADAPTIVE THRESHOLD ----------
  updateAdaptiveThreshold(qrs);

  // ---------- R-PEAK ----------
  detectRPeak(
    qrs,
    nowUs
  );

  // ---------- QUALITY ----------
  updateQuality(filtered);

  // ---------- DISPLAY ----------
  traceColumn(sampleCounter, filtered);
  // Continue sending numerical frames at 5 Hz.
  if ((sampleCounter % DISPLAY_DECIMATION) == 0UL) {
    sendSampleToDisplay();
  }

#if USE_WIFI
  sendPythonPacket(
    raw,
    filtered,
    qrs
  );
#endif

  // ---------- STATUS ----------
  if (sampleCounter % DISPLAY_DECIMATION == 0 && millis() - lastStatusMs >= STATUS_PERIOD_MS) {

    lastStatusMs =
      millis();

    Serial.print("BPM=");
    Serial.print(latestBPM, 1);

    Serial.print(" RR=");
    Serial.print(latestRR, 1);

    Serial.print(" QUALITY=");
    Serial.print(latestQuality, 0);

    Serial.print(" LEARNING=");
    Serial.print(detectorReady ? 0 : 1);

    Serial.print(" SAMPLES=");
    Serial.println(sampleCounter);


  }
}

