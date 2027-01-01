// Compile the production sketches against a deterministic display and USB transport.
#include "MCUFRIEND_kbv.h"
Wire usb,uart;
namespace relay {
Wire &Serial=usb,&Serial2=uart;
#include "../PolarRelay/PolarRelay.ino"
}
namespace uno {
Wire &Serial=uart;
#include "../PolarTFT/PolarTFT.ino"
}
void deliver(){
  std::string hex;
  assert(std::getline(std::cin,hex));
  for(size_t i=0;i<hex.size();i+=2)usb.write(std::stoi(hex.substr(i,2),nullptr,16));
  relay::loop();
  while(uart.available())uno::loop();
}
int main(){
  relay::setup();uno::setup();ticks=800;
  deliver();
  assert(usb.banner=="PB-H10-DISPLAY-1");
  assert(uno::lastSeq==3 && uno::prevY==162);
  assert(uno::screen.rows[38].find("BPM 60   RR 1000 ms")==0);
  assert(uno::screen.rows[60].find("#3 ")==0);
  deliver(); // Corrupted checksum
  assert(uno::lastSeq==3 && uno::x==3);
  deliver(); // Gap with unknown heart rate
  assert(uno::screen.clears==1 && uno::lastSeq==8 && uno::x==1);
  assert(uno::screen.rows[38].find("BPM --   RR -- ms")==0);
  assert(uno::prevY==84);
  deliver(); // Truncated frame
  ticks+=300;
  for(int i=1;i<=100;i++){
    deliver();
    assert(uno::lastSeq==8+uint32_t(i)*100);
    assert(uno::prevY==236);
  }
  assert(uno::x==10001%320);
  ticks+=3000;uno::loop();
  assert(!uno::lastSeq && uno::screen.rows[40]=="Waiting for data");
  std::cout<<"PASS USB banner, TFT metrics, signed samples, corruption, gap reset, truncation, 10000 samples, timeout\n";
}
