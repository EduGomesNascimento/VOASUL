// SPI do simulador: um PMW3901 (fluxo optico) que enxerga o chao do drone simulado.
// Sem o modulo (padrao), o MISO "flutua" em 0xFF e o firmware detecta que nao tem.
#pragma once
#include <cstdint>
#define HSPI 2
#define MSBFIRST 1
#define SPI_MODE3 3

struct SimPMW {
  bool    plugged = false;    // J4 com o modulo?
  float   accDx = 0, accDy = 0;  // movimento acumulado desde a ultima leitura (contagens)
  uint8_t squal = 80;
  int     step = 0;
  uint8_t addr = 0;
  int16_t latchDx = 0, latchDy = 0;
};
extern SimPMW simPmw;

struct SPISettings { SPISettings(uint32_t, uint8_t, uint8_t) {} };
struct SPIClass {
  explicit SPIClass(uint8_t) {}
  void begin(int8_t, int8_t, int8_t, int8_t) {}
  void beginTransaction(const SPISettings &) { simPmw.step = 0; }
  void endTransaction() {}
  uint8_t transfer(uint8_t b) {
    SimPMW &s = simPmw;
    const int k = s.step++;
    if (k == 0) {
      s.addr = b;
      if (s.plugged && b == 0x16) {        // rajada: trava o acumulado e zera
        s.latchDx = (int16_t)s.accDx; s.latchDy = (int16_t)s.accDy;
        s.accDx -= s.latchDx; s.accDy -= s.latchDy;
      }
      return s.plugged ? 0x00 : 0xFF;
    }
    if (!s.plugged) return 0xFF;
    if (s.addr & 0x80) return 0;                           // escrita
    if (s.addr == 0x00) return 0x49;                       // ID
    if (s.addr == 0x5F) return 0xB6;                       // ID invertido
    if (s.addr == 0x16) {
      const uint8_t m = (s.latchDx || s.latchDy) ? 0xB0 : 0x30;
      const uint8_t r[12] = {m, 0, (uint8_t)s.latchDx, (uint8_t)(s.latchDx >> 8),
                             (uint8_t)s.latchDy, (uint8_t)(s.latchDy >> 8), s.squal, 0x40, 0x80, 0x10, 0x01, 0x00};
      return r[(k - 1) % 12];
    }
    return 0;
  }
};
