// Arduino do SIMULADOR (test/sim): o firmware de verdade roda no PC contra um drone
// simulado. Tempo, pinos, interrupcoes, ADC e Serial sao do mundo simulado (sim.cpp).
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <cstdarg>
#include <strings.h>

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define RISING 1
#define FALLING 2
#define CHANGE 3
#define IRAM_ATTR
typedef uint8_t byte;

// Igual ao do Arduino-ESP32 (macro): NaN passa direto, como na placa.
#define constrain(amt, low, high) ((amt) < (low) ? (low) : ((amt) > (high) ? (high) : (amt)))

unsigned long millis();
unsigned long micros();
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t val);
int  digitalRead(uint8_t pin);
int  analogRead(uint8_t pin);
uint32_t analogReadMilliVolts(uint8_t pin);
void analogReadResolution(uint8_t);
void attachInterrupt(int pin, void (*isr)(), int mode);
int  digitalPinToInterrupt(uint8_t p);

struct SerialStub {
  void begin(unsigned long) {}
  void println(const char *s);
  void println() { println(""); }
  void print(const char *s);
  int  printf(const char *fmt, ...) __attribute__((format(printf, 2, 3)));
};
extern SerialStub Serial;

class String {
public:
  String() { _b[0] = '\0'; }
  String(const char *s) { snprintf(_b, sizeof(_b), "%s", s ? s : ""); }
  const char *c_str() const { return _b; }
private:
  char _b[64];
};
