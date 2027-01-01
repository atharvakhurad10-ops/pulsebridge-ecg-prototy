#pragma once
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <deque>
#include <iostream>
#include <sstream>
#include <string>
#define F(x) x
#define SERIAL_8N1 0
uint32_t ticks=0;
uint32_t millis(){return ticks;}
void delay(int dt){ticks+=dt;}
int32_t constrain(int32_t x,int32_t lo,int32_t hi){return std::clamp(x,lo,hi);}
struct Wire {
  std::deque<uint8_t> bytes;
  std::string banner;
  void begin(int baud,int=0,int=0,int=0){assert(baud==115200);}
  void println(const char *line){banner=line;}
  bool available(){return !bytes.empty();}
  void write(uint8_t x){bytes.push_back(x);}
  uint8_t read(){auto v=bytes.front();bytes.pop_front();return v;}
};
struct MCUFRIEND_kbv {
  int y=0,clears=0;
  std::string rows[240];
  void begin(int){}
  int readID(){return 0x9341;}
  void setRotation(int){}
  void setTextWrap(bool){}
  void setTextColor(int,int){}
  void setTextSize(int){}
  void setCursor(int,int row){y=row;rows[y].clear();}
  void fillScreen(int){for(auto &r:rows)r.clear();}
  void fillRect(int,int top,int,int,int){if(top==82)clears++;}
  void drawFastVLine(int x,int,int,int){assert(x>=0&&x<320);}
  void drawPixel(int,int,int){}
  void drawLine(int,int,int,int,int){}
  template<class T>void print(T v){std::ostringstream out;out<<v;rows[y]+=out.str();}
};
