#include "battery.h"
#include "config.h"
#include "platform.h"

void Battery::begin() {
  platAdcBegin(PIN_VBAT);
  _init = false;
  update();
}

void Battery::update(float carga) {
  const uint32_t now = millis();
  if (_init && (now - _lastMs) < 50) return;
  _lastMs = now;

  uint32_t acc = 0;
  for (uint8_t i = 0; i < 8; i++) acc += platAdcReadMv(PIN_VBAT);
  const float mv = acc / 8.0f;

  const float divider = (VBAT_DIV_R1 + VBAT_DIV_R2) / VBAT_DIV_R2;
  const float v = (mv / 1000.0f) * divider * VBAT_ADC_SCALE;

  if (!_init) { voltage = v; _init = true; }
  else        { voltage += (v - voltage) * 0.05f; }   // filtro lento

  // Sob carga a celula afunda (resistencia interna + fios): com os motores pairando, 3,3 V
  // no terminal ainda e uma bateria com folga. Sem compensar, um drone pesado (pairando
  // perto de 70%) entraria em "bateria critica" logo depois de decolar com a bateria cheia.
  // A estimativa e grosseira (proporcional ao throttle medio), mas o erro dela vai para o
  // lado seguro depois do pouso: parado, a compensacao zera.
  if (carga < 0) carga = 0;
  if (carga > 1) carga = 1;
  compensada = voltage + VBAT_SAG_COMP_V * carga;

  warning = compensada < VBAT_WARN_V;

  // O critico so vale se persistir por 2 s. Um pico de corrente derruba a
  // tensao instantaneamente; cortar o voo por causa de uma rajada de throttle
  // seria pior do que a bateria fraca.
  if (compensada < VBAT_CRITICAL_V) {
    if (!_low) { _low = true; _lowSinceMs = now; }
    critical = (now - _lowSinceMs) > 2000;
  } else {
    _low = false;
    critical = false;
  }
}
