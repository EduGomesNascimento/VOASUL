// Teste das duas rotas de radio (include/rotas.h) contra um radio simulado no PC.
//
//   cd drone/test && make rotas
//
// Simula a terra mandando 50 comandos/s e o drone devolvendo 10 telemetrias/s, cada rota
// com a sua perda de pacotes (que muda no meio do teste), e confere: o drone nunca fica
// 0,4 s sem comando (o failsafe nao dispara), a rota troca quando deve e volta quando a
// normal se recupera, e nada chega duplicado ou fora de ordem.
#include "rotas.h"

#include <cstdio>
#include <cstdlib>
#include <functional>
#include <random>
#include <string>

static int falhas = 0, oks = 0;
static void ok(bool c, const std::string &t) {
  printf("%s %s\n", c ? "OK   " : "FALHA", t.c_str());
  (c ? oks : falhas)++;
}

struct Resultado {
  double maiorBuracoMs = 0;     // maior tempo sem comando novo no drone
  double entregues = 0, enviados = 0;
  double usoLonga = 0;          // fracao dos pacotes da terra que foram tambem/so pela longa
  uint32_t trocas = 0;
  uint8_t principalFim = 0;
  double tTrocaLonga = -1, tVoltaNormal = -1;
  bool foraDeOrdem = false;
};

// perda(r, t) = probabilidade de perder um pacote na rota r no instante t (s)
static Resultado roda(double dur, std::function<double(int, double)> perda, unsigned semente,
                      bool longaExiste = true) {
  std::mt19937 rng(semente);
  std::uniform_real_distribution<double> U(0, 1);
  Rotas terra, drone;
  Sequencia seqDrone, seqTerra;
  Resultado R;
  bool droneConheceLonga = false, terraConheceLonga = false;
  uint16_t seqC = 0, seqT = 0, ultimoAceito = 0;
  double ultimoCmd = 0;
  uint32_t usosL = 0;
  for (int k = 0; k * 0.002 < dur; k++) {            // passo de 2 ms
    const double t = k * 0.002;
    const uint32_t ms = (uint32_t)(t * 1000) + 1;
    auto entrega = [&](int r) { return (r == ROTA_LONGA && !longaExiste) ? false : U(rng) >= perda(r, t); };
    // terra -> drone: comando a cada 20 ms
    if (k % 10 == 0) {
      const uint8_t m = terra.escolhe(ms);
      const uint16_t s = ++seqC;
      R.enviados++;
      if (m & 2) usosL++;
      bool chegou = false;
      for (int r = 0; r < ROTAS; r++) {
        if (!(m & (1 << r))) continue;
        if (r == ROTA_LONGA && !terraConheceLonga) continue;
        const bool e = entrega(r);
        terra.ack(r, e, ms);
        if (e) {
          drone.rx(r, ms);
          if (r == ROTA_LONGA) droneConheceLonga = true;
          if (seqDrone.aceita(s, ms)) {
            if ((int16_t)(uint16_t)(s - ultimoAceito) <= 0 && ultimoAceito) R.foraDeOrdem = true;
            ultimoAceito = s;
            chegou = true;
          }
        }
      }
      if (chegou) {
        R.entregues++;
        R.maiorBuracoMs = std::max(R.maiorBuracoMs, (t - ultimoCmd) * 1000);
        ultimoCmd = t;
      }
    }
    // drone -> terra: telemetria a cada 100 ms + o "hello" que abre a rota longa
    if (k % 50 == 25) {
      drone.conhecida[ROTA_LONGA] = droneConheceLonga;
      const uint8_t m = drone.escolhe(ms);
      const uint16_t s = ++seqT;
      for (int r = 0; r < ROTAS; r++) {
        if (!(m & (1 << r))) continue;
        if (r == ROTA_LONGA && !droneConheceLonga) continue;
        const bool e = entrega(r);
        drone.ack(r, e, ms);
        if (e) { terra.rx(r, ms); seqTerra.aceita(s, ms); }
      }
      if (longaExiste && entrega(ROTA_NORMAL)) terraConheceLonga = true;   // VH2 pela rota normal
      terra.conhecida[ROTA_LONGA] = terraConheceLonga;
    }
    const uint8_t antes = R.principalFim;
    R.principalFim = terra.principal;
    if (antes == ROTA_NORMAL && terra.principal == ROTA_LONGA && R.tTrocaLonga < 0) R.tTrocaLonga = t;
    if (antes == ROTA_LONGA && terra.principal == ROTA_NORMAL && R.tTrocaLonga >= 0 && R.tVoltaNormal < 0)
      R.tVoltaNormal = t;
  }
  R.maiorBuracoMs = std::max(R.maiorBuracoMs, (dur - ultimoCmd) * 1000);
  R.usoLonga = usosL / R.enviados;
  R.trocas = terra.trocas;
  return R;
}

static std::string f(double v) { char b[32]; snprintf(b, sizeof b, "%.0f", v); return b; }
static std::string p(double v) { char b[32]; snprintf(b, sizeof b, "%.1f%%", v * 100); return b; }

int main() {
  const int N = 30;   // sementes por cenario
  printf("== rotas: %d sementes por cenario ==\n", N);

  auto pior = [&](const char *nome, double dur, std::function<double(int, double)> perda, bool longa,
                  std::function<void(const Resultado &, std::string &)> confere) {
    std::string erro;
    double buraco = 0, entrega = 1, uso = 0;
    for (int s = 1; s <= N && erro.empty(); s++) {
      const Resultado R = roda(dur, perda, s, longa);
      if (R.foraDeOrdem) erro = "pacote fora de ordem aceito (semente " + std::to_string(s) + ")";
      buraco = std::max(buraco, R.maiorBuracoMs);
      entrega = std::min(entrega, R.entregues / R.enviados);
      uso = std::max(uso, R.usoLonga);
      if (erro.empty()) confere(R, erro);
      if (!erro.empty()) erro += " (semente " + std::to_string(s) + ")";
    }
    ok(erro.empty(), std::string(nome) + ": maior buraco " + f(buraco) + " ms, entrega minima " + p(entrega) +
                         ", uso da longa ate " + p(uso) + (erro.empty() ? "" : "  -> " + erro));
  };

  // 1) As duas boas: fica na normal, a longa so leva 1 em 5 (medicao)
  pior("as duas boas", 30, [](int, double) { return 0.02; }, true, [](const Resultado &R, std::string &e) {
    if (R.principalFim != ROTA_NORMAL || R.trocas) e = "trocou de rota sem motivo";
    if (R.maiorBuracoMs > 100) e = "buraco de " + f(R.maiorBuracoMs) + " ms";
    if (R.usoLonga > 0.30) e = "longa usada demais (" + p(R.usoLonga) + ")";
  });

  // 2) A normal morre de vez aos 10 s (drone longe): a longa assume sem disparar o failsafe
  pior("normal morre aos 10 s", 30, [](int r, double t) { return r == ROTA_NORMAL && t > 10 ? 1.0 : 0.03; }, true,
       [](const Resultado &R, std::string &e) {
         if (R.principalFim != ROTA_LONGA) e = "nao passou para a longa";
         if (R.tTrocaLonga < 10 || R.tTrocaLonga > 10.5) e = "trocou em " + std::to_string(R.tTrocaLonga) + " s";
         if (R.maiorBuracoMs >= 200) e = "ficou " + f(R.maiorBuracoMs) + " ms sem comando";
       });

  // 3) Interferencia: a normal perde 70% entre 10 e 20 s, depois volta
  pior("normal com 70% de perda e volta", 35,
       [](int r, double t) { return r == ROTA_NORMAL ? (t > 10 && t < 20 ? 0.70 : 0.02) : 0.05; }, true,
       [](const Resultado &R, std::string &e) {
         if (R.tTrocaLonga < 10 || R.tTrocaLonga > 11.5) e = "nao passou para a longa a tempo";
         if (R.tVoltaNormal < 20 || R.tVoltaNormal > 23) e = "nao voltou para a normal (" + std::to_string(R.tVoltaNormal) + ")";
         if (R.principalFim != ROTA_NORMAL) e = "terminou na longa";
         if (R.maiorBuracoMs >= 300) e = "ficou " + f(R.maiorBuracoMs) + " ms sem comando";
       });

  // 4) Rajadas: as duas rotas perdendo 30% ao mesmo tempo (o pior caso real: mesmo canal)
  pior("as duas com 30% de perda", 30, [](int, double) { return 0.30; }, true, [](const Resultado &R, std::string &e) {
    if (R.maiorBuracoMs >= 300) e = "ficou " + f(R.maiorBuracoMs) + " ms sem comando";
    if (R.entregues / R.enviados < 0.82) e = "entrega baixa (uma rota so daria 70%)";
  });

  // 5) A longa nao funciona nesta placa: tudo igual a antes, so pela normal
  pior("longa inexistente", 20, [](int, double) { return 0.02; }, false, [](const Resultado &R, std::string &e) {
    if (R.principalFim != ROTA_NORMAL || R.trocas) e = "trocou para uma rota que nao existe";
    if (R.maiorBuracoMs > 100) e = "buraco de " + f(R.maiorBuracoMs) + " ms";
  });

  // 6) A longa cai aos 5 s enquanto e a principal: volta para a normal
  pior("longa cai sendo a principal", 30,
       [](int r, double t) { return r == ROTA_NORMAL ? (t > 3 && t < 8 ? 1.0 : 0.02) : (t > 12 ? 1.0 : 0.03); }, true,
       [](const Resultado &R, std::string &e) {
         if (R.principalFim != ROTA_NORMAL) e = "ficou presa na longa morta";
         if (R.maiorBuracoMs >= 300) e = "ficou " + f(R.maiorBuracoMs) + " ms sem comando";
       });

  // ---- filtro de sequencia
  {
    Sequencia s;
    ok(s.aceita(10, 100) && !s.aceita(10, 101), "copia pela outra rota e descartada");
    ok(s.aceita(11, 120) && !s.aceita(10, 125), "pacote atrasado (mais velho) e descartado");
    ok(s.aceita(13, 140), "pacote perdido no meio nao trava (aceita o 13 depois do 11)");
    // armar velho chegando pela rota lenta depois do desarmar: tem de ser descartado
    Sequencia a;
    bool arm = false, armAnt = false, bordas = 0;
    struct P { uint16_t seq; bool arm; uint32_t ms; } fila[] = {{1, true, 0}, {2, true, 20}, {3, false, 40},
                                                                  {2, true, 43}, {4, false, 60}};
    int sub = 0;
    for (auto &q : fila) if (a.aceita(q.seq, q.ms)) { arm = q.arm; if (arm && !armAnt) sub++; armAnt = arm; }
    (void)bordas;
    ok(sub == 1, "armar atrasado depois do desarmar NAO vira borda de subida (bordas: " + std::to_string(sub) + ")");
    Sequencia r;
    r.aceita(5000, 100);
    ok(!r.aceita(4999, 200) && r.aceita(1, 900), "terra reiniciou (sequencia volta a 1): aceita depois do silencio");
    Sequencia v;
    v.aceita(65534, 100);
    ok(v.aceita(65535, 120) && v.aceita(0, 140) && v.aceita(1, 160), "sequencia dando a volta em 65535");
  }
  // ---- leitura do quadro
  {
    uint16_t q = 0;
    const char *t = rotaLeSeq("S123:C,0,0,0,0.5,3", q);
    ok(t && q == 123 && std::string(t) == "C,0,0,0,0.5,3", "le S123: e devolve o comando");
    ok(!rotaLeSeq("S:C,0", q) && !rotaLeSeq("S70000:C", q) && !rotaLeSeq("X12:C", q) && !rotaLeSeq("S12C", q) &&
           !rotaLeSeq("S1234567:C", q),
       "quadro estranho e recusado");
  }
  printf("\n%d ok, %d falha(s)\n", oks, falhas);
  return falhas ? 1 : 0;
}
