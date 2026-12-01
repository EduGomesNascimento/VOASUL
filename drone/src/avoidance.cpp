#include "avoidance.h"
#include "config.h"
#include <math.h>

void Avoidance::apply(const Rangefinders &rf, float &rollSp, float &pitchSp, float dt) {
  frontBlocked = false;

  if (!_enabled) {
    _prevDist = -1; _prevStamp = 0; _vFecha = 0;
    _frontRamp = 0;
    _sideRamp = 0;
    frontBias = sideBias = 0;
    return;
  }

  // Limita o avanco para o sonar da frente continuar olhando para a frente (e a
  // velocidade caber na distancia de frenagem).
  if (pitchSp < -AVOID_MAX_FWD_TILT_DEG) pitchSp = -AVOID_MAX_FWD_TILT_DEG;

  // ---- Ultrassom frontal ----
  float wantFront = 0;
  float allowed = 1.0f;   // fracao do avanco do piloto que ainda passa
  if (rf.frontValid && rf.frontStampMs != _prevStamp) {
    // velocidade de aproximacao pela variacao da distancia entre duas leituras novas
    if (_prevDist > 0 && _prevStamp != 0) {
      const float dts = (rf.frontStampMs - _prevStamp) * 0.001f;
      if (dts > 0.02f && dts < 0.3f) {
        float v = (_prevDist - rf.frontDistance) / dts;
        v = constrain(v, -4.0f, 4.0f);              // eco perdido/outlier nao vira 30 m/s
        _vFecha += (v - _vFecha) * 0.5f;
      }
    }
    _prevDist = rf.frontDistance;
    _prevStamp = rf.frontStampMs;
  } else if (!rf.frontValid) {
    _prevDist = -1;
    _vFecha *= (1.0f - constrain(dt * 2.0f, 0.0f, 1.0f));   // sem parede a vista: esquece devagar
  }

  if (rf.frontValid && rf.frontDistance < AVOID_FRONT_SLOW_M) {
    const float d = rf.frontDistance;
    const float folga = d - AVOID_FRONT_STOP_M;
    // O freio leva ~0,4 s para fazer efeito (mediana do sonar + inclinar o drone): nesse
    // tempo ele ainda anda vFecha * 0,4. A velocidade permitida conta com isso.
    const float folgaUtil = folga - fmaxf(_vFecha, 0.0f) * AVOID_LATENCIA_S;
    const float vPermitida = folgaUtil > 0 ? sqrtf(2.0f * AVOID_DECEL_MS2 * folgaUtil) : 0.0f;
    const float freio = (_vFecha - vPermitida) * AVOID_KV_DEG;
    const float recuo = folga < 0 ? (-folga / AVOID_FRONT_STOP_M) * AVOID_MAX_TILT_DEG : 0.0f;
    wantFront = constrain(fmaxf(freio, recuo), 0.0f, AVOID_MAX_TILT_DEG);
    // avanco do piloto: inteiro a SLOW, nada no STOP
    allowed = constrain(folga / (AVOID_FRONT_SLOW_M - AVOID_FRONT_STOP_M), 0.0f, 1.0f);
    frontBlocked = folga < 0.3f;
  }

  // ---- IR laterais ----
  float wantSide = 0;
  if (rf.irLeft && !rf.irRight)  wantSide =  AVOID_IR_TILT_DEG;   // foge para a direita
  if (rf.irRight && !rf.irLeft)  wantSide = -AVOID_IR_TILT_DEG;   // foge para a esquerda
  // Os dois ao mesmo tempo (corredor estreito): nao ha lado bom, nao desvia.

  // Rampa de 50 graus/s no IR: ele e digital e liga/desliga de uma vez, e o degrau direto
  // no setpoint daria um solavanco. A frente ja vem proporcional: rampa mais rapida.
  const float rate = 50.0f * dt;
  _frontRamp += constrain(wantFront - _frontRamp, -3.0f * rate, 3.0f * rate);
  _sideRamp  += constrain(wantSide  - _sideRamp,  -rate, rate);

  frontBias = _frontRamp;
  sideBias  = _sideRamp;

  // Pitch negativo = nariz para baixo = avanca. Para recuar, pitch positivo.
  // Alem de empurrar para tras, cortamos o avanco pedido pelo piloto: sem isso
  // o piloto com o manche todo a frente venceria o desvio e bateria assim mesmo.
  if (pitchSp < 0.0f) pitchSp *= allowed;
  pitchSp += frontBias;
  rollSp  += sideBias;

  pitchSp = constrain(pitchSp, -MAX_ANGLE_DEG, MAX_ANGLE_DEG);
  rollSp  = constrain(rollSp,  -MAX_ANGLE_DEG, MAX_ANGLE_DEG);
}
