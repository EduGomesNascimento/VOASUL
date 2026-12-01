// I2C do simulador: as transacoes vao para o BMI160 e o BMP280 emulados (sim.cpp),
// registrador por registrador, com falhas injetaveis.
#pragma once
#include <Arduino.h>

class TwoWire {
public:
  void    begin(int, int, uint32_t) {}
  void    begin() {}
  void    setSDA(uint8_t) {}
  void    setSCL(uint8_t) {}
  void    setClock(uint32_t) {}
  void    setTimeOut(uint16_t) {}
  void    beginTransmission(uint8_t addr);
  size_t  write(uint8_t v);
  uint8_t endTransmission(bool stop = true);
  int     requestFrom(int addr, int len);
  int     read();
  int     available();
private:
  uint8_t _addr = 0, _tx[32] = {0}, _ntx = 0, _rx[32] = {0}, _nrx = 0, _irx = 0;
};
extern TwoWire Wire;
