#pragma once
#include <Arduino.h>

// Comandos vindos do celular/PC.
//
// Dois caminhos, ambos ativos ao mesmo tempo:
//   - WebSocket (porta 81): usado pela pagina HTML embarcada, funciona em
//     qualquer navegador de celular.
//   - UDP (porta 4210): para um transmissor dedicado no futuro; tem menos
//     latencia, mas o navegador nao consegue falar UDP.
//
// Protocolo de texto, um pacote por linha:
//   C,<roll>,<pitch>,<yaw>,<throttle>,<flags>
//     roll/pitch/yaw : -1.0 .. 1.0
//     throttle       :  0.0 .. 1.0
//     flags (bitmask): 1=armar  2=alt-hold  4=desvio de obstaculos  8=pousar
//
// Estacao terra (ESP-NOW, so no ESP32): o mesmo pacote com o prefixo RADIO_ID. Enquanto a
// terra manda, os pacotes do celular ligado direto no drone sao ignorados.

struct ControlInput {
  float roll = 0, pitch = 0, yaw = 0, throttle = 0;
  bool  arm = false;
  bool  altHold = false;
  bool  avoid = true;
  bool  land = false;            // pedido de pouso (botao POUSAR da pagina)
  uint32_t lastPacketMs = 0;
  // Teste de motor (bancada, SEM helice): "M,motor,potencia" enquanto o botao esta apertado.
  int8_t   testMotor = -1;       // 0 FR, 1 RR, 2 RL, 3 FL, 4 = os quatro; -1 = nenhum
  float    testDuty  = 0;        // 0..MOTOR_TEST_MAX
  uint32_t testMs    = 0;        // millis() do ultimo pacote de teste
};

struct Telemetry {
  float roll, pitch, yaw;
  float altitude, verticalSpeed;
  float ground, front;
  bool  irL, irR;
  bool  irOn;            // false = IR desligado no firmware (TEM_IR 0): a pagina mostra "desligado"
  float vbat;
  bool  armed, altHold, avoid, usingSonar;
  float m[4];
  uint16_t loopHz;
  uint8_t flow;          // FlowStatus: 0 ausente, 1 sem leitura, 2 lendo, 3 segurando
  float flowVf, flowVr;  // m/s (frente, direita)
  uint8_t flowSq;        // qualidade da imagem
  const char *status;
  const char *reset;     // motivo do ultimo reinicio sozinho ("" = nenhum)
  uint16_t resets;       // quantos reinicios sozinhos desde que ligou
};

class Receiver {
public:
  void begin();
  void poll();
  void sendTelemetry(const Telemetry &t);
  bool linkAlive() const;
  bool radioActive() const;      // a terra mandou pacote ha pouco: ela manda

  // Publico porque o callback do WebSocket e uma funcao livre, fora da classe.
  void handlePacket(const char *line, bool fromRadio = false);

  ControlInput cmd;

private:
  uint32_t _lastTeleMs = 0;
  uint32_t _lastRadioMs = 0;
  void serveHttp();
};
