#pragma once
// ============================================================================
//  ROTAS DE RADIO entre a estacao terra e o drone (usado pelos DOIS lados).
//
//  Dois caminhos ao mesmo tempo, no mesmo canal:
//    rota 0  NORMAL  ESP-NOW comum (1 Mbps), interface AP     -> rapido, alcance normal
//    rota 1  LONGA   ESP-NOW Long Range 250 kbps, interface STA -> mais lento, alcanca bem mais
//
//  Como escolhe (cada pacote unicast e confirmado pelo radio do outro lado: ACK):
//    - manda pela rota PRINCIPAL;
//    - a cada ROTA_TESTE_N pacotes manda uma copia pela outra, so para medir como ela esta;
//    - se o ultimo pacote da principal FALHOU, ou ela esta muda ou entregando mal (< 80%),
//      o proximo vai pelas DUAS;
//    - a principal e a que entrega mais (media movel dos ACKs). A NORMAL tem preferencia
//      (mais rapida): a LONGA so assume quando a normal esta claramente pior, e devolve
//      quando a normal se recupera.
//
//  Cada pacote leva um numero de sequencia. Quem recebe descarta copia e pacote atrasado:
//  sem isso, um "armar" velho chegando pela rota lenta DEPOIS de um "desarmar" rearmaria.
//
//  Sem nada de Arduino aqui: test/rotas testa isto no PC.
// ============================================================================
#include <stdint.h>

#ifndef ROTA_TESTE_N
#define ROTA_TESTE_N        5       // 1 em cada 5 pacotes tambem vai pela rota reserva
#endif
#ifndef ROTA_MUDA_MS
#define ROTA_MUDA_MS        300     // rota sem receber nada por isso = muda
#endif

enum { ROTA_NORMAL = 0, ROTA_LONGA = 1, ROTAS = 2 };

struct Rotas {
  float    entrega[ROTAS] = {1.0f, 0.5f};   // media movel do ACK (1 = tudo entregue)
  uint32_t ultimoRx[ROTAS] = {0, 0};        // ms do ultimo sinal de vida (pacote recebido ou ACK)
  bool     conhecida[ROTAS] = {false, false};  // ja sei o endereco do outro lado nesta rota
  bool     falhou[ROTAS] = {false, false};  // o ultimo envio por esta rota falhou
  uint8_t  principal = ROTA_NORMAL;
  uint32_t enviados = 0, trocas = 0;

  // resultado do envio (callback do ESP-NOW). Entrega confirmada tambem prova que a rota vive.
  void ack(uint8_t r, bool ok, uint32_t agora) {
    if (r >= ROTAS) return;
    entrega[r] += ((ok ? 1.0f : 0.0f) - entrega[r]) * 0.12f;   // ~8 pacotes de memoria
    falhou[r] = !ok;
    if (ok) ultimoRx[r] = agora ? agora : 1;
  }
  // chegou pacote valido por esta rota
  void rx(uint8_t r, uint32_t agora) {
    if (r >= ROTAS) return;
    ultimoRx[r] = agora ? agora : 1;
    conhecida[r] = true;
  }
  bool viva(uint8_t r, uint32_t agora) const {
    return ultimoRx[r] && (uint32_t)(agora - ultimoRx[r]) < ROTA_MUDA_MS;
  }

  // Escolhe por onde vai o proximo pacote: bit 0 = NORMAL, bit 1 = LONGA.
  // So entra rota cujo endereco do outro lado ja e conhecido (a NORMAL sempre: broadcast).
  uint8_t escolhe(uint32_t agora) {
    reavalia(agora);
    const uint8_t outra = principal ^ 1;
    uint8_t m = 1u << principal;
    const bool reservaPronta = conhecida[outra] || outra == ROTA_NORMAL;
    if (reservaPronta) {
      // socorro: o ultimo falhou, a principal esta muda ou entregando mal -> vai pelas duas
      if (falhou[principal] || !viva(principal, agora) || entrega[principal] < 0.80f) m |= 1u << outra;
      else if (enviados % ROTA_TESTE_N == 0) m |= 1u << outra;              // medicao
    }
    enviados++;
    return m;
  }

  void reavalia(uint32_t agora) {
    const bool vN = viva(ROTA_NORMAL, agora), vL = viva(ROTA_LONGA, agora);
    if (!conhecida[ROTA_LONGA]) { principal = ROTA_NORMAL; return; }
    uint8_t nova = principal;
    if (principal == ROTA_NORMAL) {
      // a normal piorou de verdade e a longa esta melhor, ou a normal emudeceu e a longa nao
      if ((entrega[ROTA_NORMAL] < 0.60f && entrega[ROTA_LONGA] > entrega[ROTA_NORMAL] + 0.20f) ||
          (!vN && vL))
        nova = ROTA_LONGA;
    } else {
      // volta para a rapida quando ela se recupera (ou quando a longa emudece)
      if ((entrega[ROTA_NORMAL] > 0.85f && vN) || (!vL && vN))
        nova = ROTA_NORMAL;
    }
    if (nova != principal) { principal = nova; trocas++; }
  }
};

// Filtro de sequencia de quem RECEBE: aceita so pacote mais novo que o ultimo aceito.
// Copia (mesma sequencia pela outra rota) e pacote atrasado sao descartados.
// Ressincroniza quando o outro lado reinicia (sequencia volta ao zero) ou depois de um
// silencio (o que estava em transito ja morreu).
struct Sequencia {
  uint16_t ultima = 0;
  uint32_t ultimaMs = 0;
  bool     tem = false;
  uint32_t copias = 0, atrasados = 0;

  bool aceita(uint16_t seq, uint32_t agora) {
    const int16_t d = (int16_t)(uint16_t)(seq - ultima);
    const bool silencio = !tem || (uint32_t)(agora - ultimaMs) > 500;
    if (!silencio && d <= 0 && d > -200) {
      if (d == 0) copias++; else atrasados++;
      return false;
    }
    ultima = seq;
    ultimaMs = agora ? agora : 1;
    tem = true;
    return true;
  }
};

// "S<seq>:" logo depois do prefixo de radio. Devolve o resto da linha ou nullptr.
static inline const char *rotaLeSeq(const char *p, uint16_t &seq) {
  if (*p != 'S') return nullptr;
  uint32_t v = 0;
  int n = 0;
  for (p++; *p >= '0' && *p <= '9' && n < 6; p++, n++) v = v * 10 + (uint32_t)(*p - '0');
  if (!n || *p != ':' || v > 65535) return nullptr;
  seq = (uint16_t)v;
  return p + 1;
}
