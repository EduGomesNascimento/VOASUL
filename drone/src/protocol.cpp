#include "protocol.h"
#include "config.h"
#include <math.h>
#include <stdlib.h>
#include <stdio.h>

static float limita(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

bool parseCommand(const char *line, ControlInput &cmd, uint32_t nowMs) {
  if (!line || line[0] != 'C' || line[1] != ',') return false;
  // So digitos, sinal, ponto, expoente e virgula; no fim, no maximo espaco/\r/\n. Isso
  // barra hexadecimal ("0x10"), "nan"/"inf" escritos por extenso e lixo no fim da linha:
  // pacote estranho nao pode ser aceito como comando (nem segurar o failsafe).
  int virgulas = 0;
  for (const char *c = line + 2; *c; c++) {
    if (*c == ',') { virgulas++; continue; }
    if ((*c >= '0' && *c <= '9') || *c == '+' || *c == '-' || *c == '.' || *c == 'e' || *c == 'E') continue;
    if (*c == ' ' || *c == '\r' || *c == '\n') {
      for (const char *d = c; *d; d++) if (*d != ' ' && *d != '\r' && *d != '\n') return false;
      break;
    }
    return false;
  }
  if (virgulas != 4) return false;

  float v[4];
  const char *p = line + 2;
  char *end;
  for (uint8_t i = 0; i < 4; i++) {
    v[i] = strtof(p, &end);
    if (end == p) return false;              // pacote truncado: descarta inteiro
    // "nan" e "inf" passam pelo strtof e escapam do constrain (toda comparacao com
    // NaN e falsa): chegariam aos motores. Descarta.
    if (!isfinite(v[i])) return false;
    if (*end != ',') return false;           // separador obrigatorio entre campos
    p = end + 1;
  }
  const long flags = strtol(p, &end, 10);
  if (end == p || flags < 0 || flags > 255) return false;
  if (*end != '\0' && *end != ' ' && *end != '\r' && *end != '\n') return false;   // ex.: "3e5"


  cmd.roll     = limita(v[0], -1.0f, 1.0f);
  cmd.pitch    = limita(v[1], -1.0f, 1.0f);
  cmd.yaw      = limita(v[2], -1.0f, 1.0f);
  cmd.throttle = limita(v[3],  0.0f, 1.0f);
  cmd.arm      = flags & 1;
  cmd.altHold  = flags & 2;
  cmd.avoid    = flags & 4;
  cmd.land     = flags & 8;
  // So marca o link como vivo depois de um pacote inteiro e valido: lixo na rede nao
  // pode segurar o failsafe.
  cmd.lastPacketMs = nowMs ? nowMs : 1;
  return true;
}

bool parseMotorTest(const char *line, ControlInput &cmd, uint32_t nowMs) {
  if (!line || line[0] != 'M' || line[1] != ',') return false;
  const char *p = line + 2;
  if (*p < '0' || *p > '4' || p[1] != ',') return false;   // 4 = os quatro juntos
  const int8_t motor = (int8_t)(*p - '0');
  p += 2;
  for (const char *c = p; *c; c++) {             // so numero decimal simples
    if ((*c >= '0' && *c <= '9') || *c == '.') continue;
    if (*c == '\r' || *c == '\n') { if (c[1] && c[1] != '\n') return false; break; }
    return false;
  }
  char *end;
  const float duty = strtof(p, &end);
  if (end == p || !isfinite(duty) || duty < 0.0f) return false;
  cmd.testMotor = motor;
  cmd.testDuty = duty > MOTOR_TEST_MAX ? MOTOR_TEST_MAX : duty;
  cmd.testMs = nowMs ? nowMs : 1;
  cmd.arm = false;                               // teste de motor = drone desarmado
  cmd.throttle = 0.0f;
  cmd.lastPacketMs = nowMs ? nowMs : 1;
  return true;
}

static float fin(float v) { return isfinite(v) ? v : 0.0f; }

int formatTelemetry(char *buf, size_t size, const Telemetry &t) {
  // fr = distancia do sonar da frente (m, -1 = nada); ir = bit 1 esquerdo, bit 2 direito,
  // -1 = IR desligado no firmware.
  // So o que a pagina mostra: cabe com folga num pacote ESP-NOW (250 bytes com o prefixo).
  const int n = snprintf(buf, size,
    "{\"r\":%.1f,\"p\":%.1f,\"y\":%.0f,\"alt\":%.2f,\"vz\":%.2f,\"vb\":%.2f,"
    "\"armed\":%d,\"snr\":%d,\"fr\":%.2f,\"ir\":%d,\"hz\":%u,\"st\":\"%.48s\",\"rr\":\"%.20s\",\"rn\":%u}",
    fin(t.roll), fin(t.pitch), fin(t.yaw), fin(t.altitude), fin(t.verticalSpeed), fin(t.vbat),
    t.armed ? 1 : 0, t.usingSonar ? 1 : 0, fin(t.front), t.irOn ? ((t.irL ? 1 : 0) | (t.irR ? 2 : 0)) : -1,
    (unsigned)t.loopHz, t.status ? t.status : "", t.reset ? t.reset : "", (unsigned)t.resets);
  return (n > 0 && (size_t)n < size) ? n : -1;
}
