// MODO_FONTE: o limite fica no Motors::write, entao vale para armar, voo e teste de motor.
// Compilado com -DMODO_FONTE=1 (make fonte).
#include <cstdio>
#include <cmath>
#include "config.h"
#include "motors.h"

extern unsigned long stubMillis, stubMicros;
static int falhas = 0;
static void ok(const char *s, bool c) { printf("  %s  %s\n", c ? "ok  " : "FALHOU", s); if (!c) falhas++; }
static void passa(Motors &m, int idx, float duty, float seg) {
  for (int i = 0; i < (int)(seg * 400); i++) {
    stubMicros += 2500; stubMillis = stubMicros / 1000;
    m.testa(idx, duty);
  }
}
static float soma(Motors &m) { float s = 0; for (int i = 0; i < 4; i++) s += m.pwm(i); return s; }

int main() {
  printf("\n--- MODO_FONTE ---\n");
  Motors m; m.begin();
  stubMicros = 1000000; stubMillis = 1000;

  passa(m, 0, 0.95f, 0.30f);
  ok("rampa: em 0,3 s nao passa de FONTE_RAMPA*0,3", m.pwm(0) <= FONTE_RAMPA * 0.30f + 0.01f);
  passa(m, 0, 0.95f, 3.0f);
  ok("um motor pedindo 95% fica no FONTE_MAX_DUTY", fabsf(m.pwm(0) - FONTE_MAX_DUTY) < 0.001f);

  passa(m, 4, 0.95f, 5.0f);
  ok("os 4 pedindo 95%: soma <= FONTE_MAX_SOMA", soma(m) <= FONTE_MAX_SOMA + 0.001f);
  for (int i = 0; i < 4; i++) ok("  e nenhum passa do teto por motor", m.pwm(i) <= FONTE_MAX_DUTY + 0.001f);

  m.stop();
  ok("stop zera na hora", soma(m) == 0.0f);

  // armado + mixer: throttle alto tambem e cortado
  m.setEnabled(true); m.armStart();
  for (int i = 0; i < 4000; i++) {
    stubMicros += 2500; stubMillis = stubMicros / 1000;
    m.mix(0.9f, 0.1f, -0.1f, 0.05f, 0.0025f);
  }
  ok("armado com throttle 90%: soma <= FONTE_MAX_SOMA", soma(m) <= FONTE_MAX_SOMA + 0.001f);
  m.setEnabled(false);
  ok("desarmar zera", soma(m) == 0.0f);

  printf(falhas ? "\n%d FALHA(S)\n" : "\nMODO_FONTE ok\n", falhas);
  return falhas != 0;
}
