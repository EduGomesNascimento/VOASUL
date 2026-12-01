#pragma once
#include <Arduino.h>
#include "receiver.h"

// Protocolo de texto entre o celular/estacao terra e o drone, sem nada de rede:
// funcoes puras, as mesmas no ESP32 e nos testes do PC (test/ e test/sim/).

// Interpreta "C,<roll>,<pitch>,<yaw>,<throttle>,<flags>".
//  - valores fora da faixa sao limitados (roll/pitch/yaw -1..1, throttle 0..1);
//  - pacote truncado, numero invalido (nan, inf) ou flags fora de 0..255: descarta
//    o pacote INTEIRO, devolve false e nao mexe em cmd (nem no lastPacketMs).
// Em caso de sucesso preenche cmd e marca cmd.lastPacketMs = nowMs.
bool parseCommand(const char *line, ControlInput &cmd, uint32_t nowMs);

// "M,<motor 0-3 ou 4 = todos>,<potencia 0..1>": teste de motor na bancada. Zera o armar e o throttle
// (teste so com o drone desarmado) e corta a potencia em MOTOR_TEST_MAX.
bool parseMotorTest(const char *line, ControlInput &cmd, uint32_t nowMs);

// Monta o JSON de telemetria que a pagina mostra. Numero nao finito vira 0, para o
// JSON continuar valido. Devolve o tamanho escrito (sempre < size) ou -1 se nao coube.
int formatTelemetry(char *buf, size_t size, const Telemetry &t);
