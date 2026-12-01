#pragma once
#include <Arduino.h>
#include "rangefinder.h"

// Desvio de obstaculos: soma uma inclinacao de fuga aos setpoints de angulo.
//
// - Ultrassom frontal: freia pela VELOCIDADE de aproximacao. A cada distancia d ate a
//   parede existe uma velocidade maxima que ainda da para parar antes de
//   AVOID_FRONT_STOP_M (v = raiz(2 a (d - stop))); o que passar disso vira inclinacao
//   para tras. Mais perto que o stop, empurra para tras pela distancia. O avanco
//   pedido pelo piloto tambem vai sumindo ao se aproximar, para os dois nao brigarem.
// - IR esquerdo/direito: sao digitais (so ligado/desligado), entao geram um
//   degrau lateral fixo para o lado oposto, com rampa para nao ser brusco.

class Avoidance {
public:
  void setEnabled(bool en) { _enabled = en; }
  bool enabled() const { return _enabled; }

  // Recebe os setpoints do piloto (graus) e devolve corrigidos.
  void apply(const Rangefinders &rf, float &rollSp, float &pitchSp, float dt);

  bool  frontBlocked = false;
  float frontBias = 0;   // graus aplicados no pitch
  float sideBias  = 0;   // graus aplicados no roll

private:
  bool  _enabled = true;
  float _frontRamp = 0;
  float _sideRamp  = 0;
  float _prevDist = -1;        // ultima leitura da frente
  uint32_t _prevStamp = 0;
  float _vFecha = 0;           // m/s, > 0 = aproximando da parede
};
