// ============================================================================
//  Simulador SIL (software-in-the-loop) do drone VoaSul
//
//  O FIRMWARE DE VERDADE (src/main.cpp + drivers) roda no PC contra um drone simulado:
//    - fisica: corpo rigido 3D, 4 motores com atraso e desbalanceamento, torque de
//      reacao, centro de gravidade deslocado, arrasto, vento/rajadas, bateria, chao
//      (com o tranco do impacto e queda de lado quando capota);
//    - sensores emulados no nivel do registrador: BMI160 e BMP280 pelo I2C (com falhas
//      injetaveis), sonar gerando os pulsos de ECHO no tempo certo (por interrupcao),
//      IR, ADC da bateria e PMW3901 pela SPI;
//    - piloto virtual mandando os mesmos pacotes "C,..." que a pagina, a 50 Hz;
//    - cenarios com verificacao automatica, cada rodada num processo novo (fork) com
//      parametros sorteados (Monte Carlo).
//
//  cd drone/test && make sim                 # todos os cenarios, varias sementes
//  ./sim_bin <cenario> <semente> -v          # um so, com o Serial do firmware na tela
//  SIM_TRACO=10 ./sim_bin althold 1          # rastreio a cada 0,1 s a partir de t = 10 s
// ============================================================================
#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <functional>
#include <random>
#include <string>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>

#include "config.h"
#include "platform.h"
#include "protocol.h"
#include "receiver.h"

void setup();   // src/main.cpp
void loop();

SerialStub Serial;
TwoWire    Wire;
SimPMW     simPmw;

namespace {

constexpr double G0 = 9.80665;
constexpr double D2R = M_PI / 180.0, R2D = 180.0 / M_PI;
constexpr double SOM = 331.3 + 0.606 * 25.0;   // m/s a 25 C (o firmware usa a mesma conta)

// ---------------------------------------------------------------- algebra
struct V3 { double x = 0, y = 0, z = 0; };
V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
V3 operator*(V3 a, double k) { return {a.x * k, a.y * k, a.z * k}; }
V3 cruz(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
struct Q { double w = 1, x = 0, y = 0, z = 0; };   // corpo -> mundo
V3 gira(const Q &q, V3 v) {                         // R(q) * v
  const double w = q.w, x = q.x, y = q.y, z = q.z;
  return {(1 - 2 * (y * y + z * z)) * v.x + 2 * (x * y - w * z) * v.y + 2 * (x * z + w * y) * v.z,
          2 * (x * y + w * z) * v.x + (1 - 2 * (x * x + z * z)) * v.y + 2 * (y * z - w * x) * v.z,
          2 * (x * z - w * y) * v.x + 2 * (y * z + w * x) * v.y + (1 - 2 * (x * x + y * y)) * v.z};
}
V3 giraInv(const Q &q, V3 v) { return gira(Q{q.w, -q.x, -q.y, -q.z}, v); }
Q normaliza(Q q) {
  const double n = std::sqrt(q.w * q.w + q.x * q.x + q.y * q.y + q.z * q.z);
  return {q.w / n, q.x / n, q.y / n, q.z / n};
}
Q mult(const Q &a, const Q &b) {
  return {a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z, a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
          a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x, a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w};
}

// ---------------------------------------------------------------- parametros
// Mundo: x = frente (para onde o nariz aponta no inicio), y = esquerda, z = cima.
// Corpo: X nariz, Y esquerda, Z cima (o mesmo do ahrs.cpp depois do remapeamento).
struct Params {
  double massa = 0.075, empuxoMax = 0.50, tauMotor = 0.03, kQ = 0.009, braco = 0.045;
  double Ixx = 7e-5, Iyy = 7e-5, Izz = 1.3e-4, arrasto = 0.08, amortAng = 2e-6;
  double cgX = 0, cgY = 0;
  double desbal[4] = {1, 1, 1, 1};
  double ruidoGiro = 0.15, vibGiro = 1.5, biasGiro[3] = {0, 0, 0};
  double ruidoAcel = 0.01, vibAcel = 0.06, biasAcel[3] = {0, 0, 0};
  double ruidoBaro = 0.20, derivaBaro = 0.02;        // m rms, m/sqrt(s)
  double ruidoSonar = 0.01, outlierSonar = 0.02;
  V3 vento; double rajada = 0;
  double rInterna = 0.10, ocv0 = 4.15, capacidadeAh = 0.53, iMotorMax = 2.8;
  double falhaI2C = 0;
  bool fluxo = false, sonarBaixo = true, sonarFrente = true;
  double paredeX = 1e9, paredeEsqY = 1e9;
  double inclinacaoInicialDeg = 0;
};

// ---------------------------------------------------------------- estado do firmware
enum EstadoFw { FW_BOOT, FW_CALIB, FW_DESARMADO, FW_ARMADO, FW_POUSO, FW_FATAL };
const char *nomeFw(EstadoFw e) {
  static const char *n[] = {"BOOT", "CALIB", "DESARMADO", "ARMADO", "POUSO", "FATAL"};
  return n[e];
}

struct Evento { uint64_t t; uint8_t pino; int nivel; };

// ---------------------------------------------------------------- mundo
struct Mundo {
  Params P;
  std::mt19937_64 rng;
  std::normal_distribution<double> gauss{0.0, 1.0};
  std::uniform_real_distribution<double> uni{0.0, 1.0};
  double n01() { return gauss(rng); }
  double u01() { return uni(rng); }

  uint64_t us = 0;            // relogio da simulacao
  uint64_t proxFisica = 0;
  bool dentro = false;        // evita reentrar (ISR chamando micros)
  const double DTF = 0.0005;  // fisica a 2 kHz

  // corpo
  V3 pos, vel, w, acel; Q q;
  double T[4] = {0, 0, 0, 0};
  bool noChao = true;
  bool motorFalho[4] = {false, false, false, false};
  // bateria
  double cargaAh = 0, vBat = 4.15, corrente = 0, ocvForcado = 0;
  // impacto no chao: o trem de pouso amortece em ~15 ms e o acelerometro sente o tranco
  double impactoAcel = 0; uint64_t impactoAteUs = 0;
  // vento
  V3 rajadaV;
  // sensores
  double derivaBaroM = 0;
  bool imuViva = true;
  int pinoNivel[64];
  int pinoTrigAnt[64];
  void (*isr[64])() = {nullptr};
  std::vector<Evento> eventos;
  bool sonarOcupado[64] = {false};
  uint8_t bmiPmu = 0;         // BMI160 emulado
  // BMP280 emulado (coeficientes do exemplo da folha de dados)
  uint16_t T1 = 27504; int16_t T2 = 26435, T3 = -1000;
  uint16_t P1 = 36477; int16_t P2 = -10685, P3 = 3024, P4 = 2855, P5 = 140, P6 = -7, P7 = 15500, P8 = -14600, P9 = 6000;

  // rastreio
  EstadoFw fw = FW_BOOT;
  std::vector<std::pair<double, std::string>> transicoes;
  std::vector<std::string> log;
  bool verbose = false;
  bool testePermitido = false;   // cenario do teste de motor: um motor ligado desarmado e esperado
  std::vector<std::string> falhas;
  double maxImpacto = 0, maxZ = 0, maxTilt = 0, minParede = 1e9;
  Telemetry tele{}; int nTele = 0; int teleRuim = 0; int teleMaior = 0;

  // piloto
  std::function<bool(double, std::string &)> piloto;   // devolve false = nao manda nada
  uint64_t proxPacote = 0;
  double perdaPacote = 0.02;

  double t() const { return us * 1e-6; }

  void inicia(const Params &p, uint64_t semente) {
    P = p;
    rng.seed(semente);
    for (int i = 0; i < 64; i++) { pinoNivel[i] = 0; pinoTrigAnt[i] = 0; }
    pinoNivel[PIN_IR_LEFT] = pinoNivel[PIN_IR_RIGHT] = 1;     // FC-51: HIGH = livre
    vBat = P.ocv0;
    if (P.inclinacaoInicialDeg != 0) {
      const double a = P.inclinacaoInicialDeg * D2R / 2;
      q = Q{std::cos(a), std::sin(a), 0, 0};                    // rolado em torno do nariz
    }
  }

  // ---------------- fisica ----------------
  double dutyMotor(int i) const {
    static const uint8_t pinos[4] = {PIN_MOTOR_FR, PIN_MOTOR_RR, PIN_MOTOR_RL, PIN_MOTOR_FL};
    return platHostPwm[pinos[i]] / double((1 << MOTOR_PWM_BITS) - 1);
  }

  void passoFisica() {
    const double dt = DTF;
    double soma = 0, isum = 0.15;
    for (int i = 0; i < 4; i++) {
      const double u = dutyMotor(i);
      const double k = u * vBat / 4.2;
      const double alvo = motorFalho[i] ? 0.0 : P.empuxoMax * P.desbal[i] * k * k;
      T[i] += (alvo - T[i]) * (dt / P.tauMotor);
      soma += T[i];
      isum += P.iMotorMax * k * k;
    }
    corrente = isum;
    cargaAh += isum * dt / 3600.0;
    const double soc = std::max(0.0, 1.0 - cargaAh / P.capacidadeAh);
    const double ocv = ocvForcado > 0 ? ocvForcado : 3.55 + (P.ocv0 - 3.55) * soc;
    vBat = ocv - isum * P.rInterna;

    // motores no corpo (X nariz, Y esquerda) e sentido de giro
    const double a = P.braco * std::sqrt(0.5);
    const double mx[4] = {+a, -a, -a, +a};      // FR RR RL FL
    const double my[4] = {-a, -a, +a, +a};
    const double sg[4] = {-1, +1, -1, +1};      // reacao no corpo: helice anti-horaria -> -Z
    V3 tau;
    for (int i = 0; i < 4; i++) {
      tau.x += (my[i] - P.cgY) * T[i];
      tau.y += -(mx[i] - P.cgX) * T[i];
      tau.z += sg[i] * P.kQ * T[i];
    }
    tau = tau - w * P.amortAng;

    if (P.rajada > 0)
      rajadaV = rajadaV * (1 - 0.5 * dt) + V3{n01(), n01(), 0.3 * n01()} * (P.rajada * std::sqrt(dt));
    const V3 ar = P.vento + rajadaV;
    const V3 fEmpuxo = gira(q, V3{0, 0, soma});
    V3 F = fEmpuxo + V3{0, 0, -P.massa * G0} - (vel - ar) * P.arrasto;

    // parado no chao (pousado, deitado ou na rampa inicial) ate o empuxo levantar
    if (noChao && fEmpuxo.z <= P.massa * G0 * 1.001) {
      vel = V3{0, 0, 0}; w = V3{0, 0, 0}; acel = V3{0, 0, 0};
      return;
    }
    noChao = false;
    acel = F * (1.0 / P.massa);
    vel = vel + acel * dt;
    pos = pos + vel * dt;

    const V3 Iw{P.Ixx * w.x, P.Iyy * w.y, P.Izz * w.z};       // I w' = tau - w x (I w)
    const V3 wd = tau - cruz(w, Iw);
    w = w + V3{wd.x / P.Ixx, wd.y / P.Iyy, wd.z / P.Izz} * dt;
    const Q dq{-q.x * w.x - q.y * w.y - q.z * w.z, q.w * w.x + q.y * w.z - q.z * w.y,
               q.w * w.y - q.x * w.z + q.z * w.x, q.w * w.z + q.x * w.y - q.y * w.x};
    q = normaliza(Q{q.w + 0.5 * dt * dq.w, q.x + 0.5 * dt * dq.x, q.y + 0.5 * dt * dq.y, q.z + 0.5 * dt * dq.z});

    if (pos.z <= 0) {
      if (-vel.z > maxImpacto && (fw == FW_ARMADO || fw == FW_POUSO || fw == FW_DESARMADO)) maxImpacto = -vel.z;
      if (vel.z < -0.05) { impactoAcel = -vel.z / 0.015; impactoAteUs = us + 15000; }
      pos.z = 0;
      noChao = true;
      vel = V3{0, 0, 0}; w = V3{0, 0, 0}; acel = V3{0, 0, 0};
      // chegou quase nivelado: fica sobre os pes; muito inclinado (pane, capotou): deita de lado
      const double yaw = std::atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z));
      const Q y0{std::cos(yaw / 2), 0, 0, std::sin(yaw / 2)};
      if (tilt() < 50) {
        q = y0;
      } else {
        const V3 zb = gira(q, V3{0, 0, 1});
        V3 eixo = cruz(V3{0, 0, 1}, zb);
        const double n = std::sqrt(eixo.x * eixo.x + eixo.y * eixo.y);
        eixo = n < 1e-6 ? V3{1, 0, 0} : eixo * (1.0 / n);
        const double h = 45 * D2R;                       // meia volta de 90 graus
        q = normaliza(mult(Q{std::cos(h), eixo.x * std::sin(h), eixo.y * std::sin(h), 0}, y0));
      }
    }
    if (!std::isfinite(pos.x + pos.y + pos.z + q.w + w.x + w.y + w.z)) falhas.push_back("fisica virou NaN");
  }

  // angulos verdadeiros na convencao do firmware (ahrs.h)
  double roll() const { const V3 zb = gira(q, V3{0, 0, 1}); const V3 yb = gira(q, V3{0, 1, 0}); return std::atan2(yb.z, zb.z) * R2D; }
  double pitch() const { const V3 xb = gira(q, V3{1, 0, 0}); return std::asin(std::max(-1.0, std::min(1.0, xb.z))) * R2D; }
  double yaw() const { const V3 xb = gira(q, V3{1, 0, 0}); return -std::atan2(xb.y, xb.x) * R2D; }
  double tilt() const { return std::acos(std::max(-1.0, std::min(1.0, gira(q, V3{0, 0, 1}).z))) * R2D; }

  void avanca(uint64_t ate) {
    if (dentro) return;
    dentro = true;
    while (proxFisica <= ate) {
      for (size_t i = 0; i < eventos.size();) {               // pulsos de ECHO devidos
        if (eventos[i].t <= proxFisica) {
          const Evento e = eventos[i];
          eventos.erase(eventos.begin() + i);
          const uint64_t salva = us;
          us = e.t;
          pinoNivel[e.pino] = e.nivel;
          if (!e.nivel) sonarOcupado[e.pino] = false;
          if (isr[e.pino]) isr[e.pino]();
          us = salva;
        } else {
          i++;
        }
      }
      passoFisica();
      sensoresDiscretos();
      metricas();
      proxFisica += (uint64_t)(DTF * 1e6);
    }
    dentro = false;
  }

  void sensoresDiscretos() {
#if TEM_IR
    pinoNivel[PIN_IR_LEFT] = (P.paredeEsqY - pos.y) < 0.20 ? 0 : 1;   // FC-51 ativo em LOW
    pinoNivel[PIN_IR_RIGHT] = 1;
#else
    pinoNivel[PIN_IR_LEFT] = u01() < 0.5;    // J3 vazio: pino 36/39 solto, le qualquer coisa
    pinoNivel[PIN_IR_RIGHT] = u01() < 0.5;
#endif
    if (P.fluxo && simPmw.plugged) {                // PMW3901 acumulando contagens
      const double h = std::max(0.02, pos.z + 0.01);
      const V3 vb = giraInv(q, vel);
      const double vF = vb.x, vR = -vb.y;
      const double pitchRate = -w.y, rollRate = w.x;   // rad/s, convencao do firmware
      const double fF = vF / h + pitchRate, fR = vR / h - rollRate;
      const double K = FLOW_RAD_PER_COUNT;
      simPmw.accDy += (float)(-fF * DTF / K);          // FLOW_SIGN_FWD = -1
      simPmw.accDx += (float)(fR * DTF / K);           // FLOW_SIGN_RIGHT = +1
      simPmw.squal = pos.z > 0.05 ? 80 : 10;
    }
  }

  void metricas() {
    maxZ = std::max(maxZ, pos.z);
    if (fw == FW_ARMADO || fw == FW_POUSO) maxTilt = std::max(maxTilt, tilt());
    minParede = std::min(minParede, P.paredeX - pos.x);
  }

  // ---------------- sonar (HC-SR04) ----------------
  void trigger(uint8_t trig) {
    uint8_t echo; bool ativo; double d = -1;
    if (trig == PIN_SONAR_DOWN_TRIG) {
      echo = PIN_SONAR_DOWN_ECHO; ativo = P.sonarBaixo;
      const double c = gira(q, V3{0, 0, 1}).z;
      if (c > std::cos(35 * D2R)) d = (pos.z + 0.015) / c;
    } else {
      echo = PIN_SONAR_FRONT_ECHO; ativo = P.sonarFrente;
      const double pt = pitch();
      if (std::fabs(yaw()) < 20 && std::fabs(pt) < 15) d = (P.paredeX - pos.x) / std::cos(pt * D2R);
      if (pt < -15) {                                    // nariz para baixo: o feixe pega o chao
        const double dChao = (pos.z + 0.02) / std::sin(-pt * D2R);
        if (d < 0 || dChao < d) d = dChao;
      }
    }
    if (!ativo || sonarOcupado[echo]) return;
    sonarOcupado[echo] = true;
    const uint64_t sobe = us + 460;
    uint64_t desce;
    if (d >= 0.02 && d <= 4.0) {
      if (u01() < P.outlierSonar) d = 0.05 + 3.5 * u01();
      d += P.ruidoSonar * n01();
      desce = sobe + (uint64_t)std::max(60.0, 2 * d / SOM * 1e6);
    } else {
      desce = sobe + 38000;                    // sem eco: o HC-SR04 segura o ECHO ~38 ms
    }
    eventos.push_back({sobe, echo, 1});
    eventos.push_back({desce, echo, 0});
  }

  // ---------------- BMI160 ----------------
  void amostraImu(uint8_t *b) {
    const double vib = std::min(1.0, (dutyMotor(0) + dutyMotor(1) + dutyMotor(2) + dutyMotor(3)) / 4);
    const V3 wDeg = w * R2D;
    double g[3] = {-wDeg.y, wDeg.x, wDeg.z};          // modulo = inverso do remapeamento do ahrs.cpp
    V3 aw = acel;
    if (us < impactoAteUs) aw.z += impactoAcel;
    const V3 fb = giraInv(q, aw * (1.0 / G0) + V3{0, 0, 1});
    double a[3] = {-fb.y, fb.x, fb.z};
    for (int i = 0; i < 3; i++) {
      g[i] += P.biasGiro[i] + (P.ruidoGiro + P.vibGiro * vib) * n01();
      a[i] += P.biasAcel[i] + (P.ruidoAcel + P.vibAcel * vib) * n01();
    }
    auto pk = [&](int idx, double v, double lsb) {
      long r = std::lround(v * lsb);
      r = std::max(-32768L, std::min(32767L, r));
      b[idx] = (uint8_t)(r & 0xFF); b[idx + 1] = (uint8_t)((r >> 8) & 0xFF);
    };
    for (int i = 0; i < 3; i++) pk(2 * i, g[i], 32.8);
    for (int i = 0; i < 3; i++) pk(6 + 2 * i, a[i], 4096.0);
  }

  // ---------------- BMP280 ----------------
  int32_t tFine(int32_t adcT) const {
    int32_t var1 = ((((adcT >> 3) - ((int32_t)T1 << 1))) * ((int32_t)T2)) >> 11;
    int32_t var2 = (((((adcT >> 4) - ((int32_t)T1)) * ((adcT >> 4) - ((int32_t)T1))) >> 12) * ((int32_t)T3)) >> 14;
    return var1 + var2;
  }
  double pressaoDe(int32_t adcP, int32_t tf) const {
    int64_t v1 = ((int64_t)tf) - 128000;
    int64_t v2 = v1 * v1 * (int64_t)P6;
    v2 = v2 + ((v1 * (int64_t)P5) << 17);
    v2 = v2 + (((int64_t)P4) << 35);
    v1 = ((v1 * v1 * (int64_t)P3) >> 8) + ((v1 * (int64_t)P2) << 12);
    v1 = (((((int64_t)1) << 47) + v1)) * ((int64_t)P1) >> 33;
    if (v1 == 0) return 0;
    int64_t p = 1048576 - adcP;
    p = (((p << 31) - v2) * 3125) / v1;
    v1 = (((int64_t)P9) * (p >> 13) * (p >> 13)) >> 25;
    v2 = (((int64_t)P8) * p) >> 19;
    p = ((p + v1 + v2) >> 8) + (((int64_t)P7) << 4);
    return p / 256.0;
  }
  void amostraBaro(uint8_t *b) {
    int32_t lo = 0, hi = (1 << 20) - 1;              // 25 C -> adcT (t_fine cresce com adcT)
    while (lo < hi) { const int32_t m = (lo + hi) / 2; if (((tFine(m) * 5 + 128) >> 8) < 2500) lo = m + 1; else hi = m; }
    const int32_t adcT = lo, tf = tFine(adcT);
    derivaBaroM += P.derivaBaro * std::sqrt(0.04) * n01();
    const double h = pos.z + derivaBaroM + P.ruidoBaro * n01();
    const double pa = 101325.0 * std::pow(1.0 - h / 44330.0, 5.255);
    int32_t plo = 0, phi = (1 << 20) - 1;            // pressao cai com adcP
    while (plo < phi) { const int32_t m = (plo + phi) / 2; if (pressaoDe(m, tf) > pa) plo = m + 1; else phi = m; }
    const int32_t adcP = plo;
    b[0] = (uint8_t)(adcP >> 12); b[1] = (uint8_t)(adcP >> 4); b[2] = (uint8_t)((adcP & 0xF) << 4);
    b[3] = (uint8_t)(adcT >> 12); b[4] = (uint8_t)(adcT >> 4); b[5] = (uint8_t)((adcT & 0xF) << 4);
  }
  uint8_t calibBaro(uint8_t i) const {
    const uint16_t c[12] = {T1, (uint16_t)T2, (uint16_t)T3, P1, (uint16_t)P2, (uint16_t)P3,
                            (uint16_t)P4, (uint16_t)P5, (uint16_t)P6, (uint16_t)P7, (uint16_t)P8, (uint16_t)P9};
    const uint16_t v = c[i / 2];
    return (i & 1) ? (uint8_t)(v >> 8) : (uint8_t)(v & 0xFF);
  }

  // ---------------- Serial do firmware ----------------
  void linhaSerial(const std::string &l) {
    if (verbose) printf("  [%8.3f] %s\n", t(), l.c_str());
    log.push_back(l);
    if (log.size() > 400) log.erase(log.begin());
    if (l.rfind("[FC] ", 0) != 0) return;
    const std::string m = l.substr(5);
    EstadoFw novo = fw;
    auto tem = [&](const char *s) { return m.find(s) != std::string::npos; };
    if (tem("calibrando")) novo = FW_CALIB;
    else if (tem("subindo os motores")) novo = FW_ARMADO;
    else if (tem("pousando")) novo = FW_POUSO;
    else if (tem("BMI160 nao") || tem("falha ao calibrar") || tem("IMU parou")) novo = FW_FATAL;
    else if (tem("pronto") || tem("desarmado") || tem("inclinacao excessiva") || tem("motores cortados")) novo = FW_DESARMADO;
    if (novo != fw) { fw = novo; transicoes.push_back({t(), m}); }
  }
};

Mundo W;

void avancaUs(uint64_t d) { W.us += d; W.avanca(W.us); }

}  // namespace

// ============================================================================
//  "Arduino" do simulador
// ============================================================================
unsigned long micros() { if (!W.dentro) avancaUs(1); return (unsigned long)(uint32_t)W.us; }
unsigned long millis() { return (unsigned long)(uint32_t)(W.us / 1000); }
void delay(unsigned long ms) { avancaUs((uint64_t)ms * 1000); }
void delayMicroseconds(unsigned int us) { avancaUs(us); }
void pinMode(uint8_t, uint8_t) {}
void digitalWrite(uint8_t pin, uint8_t val) {
  if (pin >= 64) return;
  if ((pin == PIN_SONAR_DOWN_TRIG || pin == PIN_SONAR_FRONT_TRIG) && W.pinoTrigAnt[pin] == 1 && val == 0)
    W.trigger(pin);                       // borda de descida do TRIG dispara o sonar
  W.pinoTrigAnt[pin] = val;
}
int digitalRead(uint8_t pin) { return pin < 64 ? W.pinoNivel[pin] : 0; }
uint32_t analogReadMilliVolts(uint8_t pin) {
  if (pin != PIN_VBAT) return 0;
  const double mv = W.vBat * VBAT_DIV_R2 / (VBAT_DIV_R1 + VBAT_DIV_R2) * 1000.0 + 4.0 * W.n01();
  return (uint32_t)std::max(0.0, mv);
}
int analogRead(uint8_t pin) { return (int)(analogReadMilliVolts(pin) * 4095.0 / 3300.0); }
void analogReadResolution(uint8_t) {}
void attachInterrupt(int pin, void (*f)(), int) { if (pin >= 0 && pin < 64) W.isr[pin] = f; }
int digitalPinToInterrupt(uint8_t p) { return p; }

void SerialStub::print(const char *s) { W.linhaSerial(s); }
void SerialStub::println(const char *s) { W.linhaSerial(s); }
int SerialStub::printf(const char *fmt, ...) {
  char b[512];
  va_list ap; va_start(ap, fmt); const int n = vsnprintf(b, sizeof(b), fmt, ap); va_end(ap);
  std::string s(b);
  size_t i = 0, j;
  while ((j = s.find('\n', i)) != std::string::npos) { W.linhaSerial(s.substr(i, j - i)); i = j + 1; }
  if (i < s.size()) W.linhaSerial(s.substr(i));
  return n;
}

// ---------------------------------------------------------------- I2C emulado
static uint8_t gPonteiro[128];
void TwoWire::beginTransmission(uint8_t addr) { _addr = addr; _ntx = 0; }
size_t TwoWire::write(uint8_t v) { if (_ntx < sizeof(_tx)) _tx[_ntx++] = v; return 1; }
static bool presente(uint8_t a) { return (a == BMI160_I2C_ADDR && W.imuViva) || a == BMP280_I2C_ADDR; }
static bool falhou() { return W.P.falhaI2C > 0 && W.u01() < W.P.falhaI2C; }
uint8_t TwoWire::endTransmission(bool) {
  avancaUs(30);
  if (!presente(_addr) || falhou()) return 2;          // NACK
  if (_ntx >= 1) gPonteiro[_addr] = _tx[0];
  if (_ntx >= 2 && _addr == BMI160_I2C_ADDR && _tx[0] == 0x7E) {
    if (_tx[1] == 0xB6) W.bmiPmu = 0;                  // soft reset
    if (_tx[1] == 0x11) W.bmiPmu |= 0x10;              // acelerometro normal
    if (_tx[1] == 0x15) W.bmiPmu |= 0x04;              // giroscopio normal
  }
  return 0;
}
int TwoWire::requestFrom(int addr, int len) {
  avancaUs(20 + 25 * len);
  _nrx = 0; _irx = 0;
  if (!presente((uint8_t)addr) || falhou() || len > (int)sizeof(_rx)) return 0;
  const uint8_t reg = gPonteiro[addr];
  uint8_t snap[16] = {0};
  if (addr == BMI160_I2C_ADDR && reg == 0x0C) W.amostraImu(snap);
  if (addr == BMP280_I2C_ADDR && reg == 0xF7) W.amostraBaro(snap);
  for (int i = 0; i < len; i++) {
    const uint8_t r = (uint8_t)(reg + i);
    uint8_t v = 0;
    if (addr == BMI160_I2C_ADDR) {
      if (r == 0x00) v = 0xD1;
      else if (r == 0x03) v = W.bmiPmu;
      else if (r >= 0x0C && r < 0x18) v = snap[r - 0x0C];
    } else {
      if (r == 0xD0) v = 0x58;
      else if (r >= 0x88 && r < 0xA0) v = W.calibBaro(r - 0x88);
      else if (r >= 0xF7 && r <= 0xFC) v = snap[r - 0xF7];
    }
    _rx[_nrx++] = v;
  }
  return len;
}
int TwoWire::read() { return _irx < _nrx ? _rx[_irx++] : -1; }
int TwoWire::available() { return _nrx - _irx; }

// ---------------------------------------------------------------- receptor (rede) do simulador
void Receiver::begin() {}
void Receiver::poll() {
  while (W.us >= W.proxPacote) {      // um pacote a cada 20 ms (+-4 ms), com perda
    W.proxPacote += 16000 + (uint64_t)(8000 * W.u01());
    std::string linha;
    if (W.piloto && W.piloto(W.t(), linha) && W.u01() >= W.perdaPacote) handlePacket(linha.c_str());
  }
}
void Receiver::handlePacket(const char *line, bool) {
  if (!parseCommand(line, cmd, millis()) && !cmd.arm) parseMotorTest(line, cmd, millis());   // igual ao receiver.cpp
}
bool Receiver::radioActive() const { return false; }
bool Receiver::linkAlive() const { return cmd.lastPacketMs && millis() - cmd.lastPacketMs < FAILSAFE_TIMEOUT_MS; }
void Receiver::sendTelemetry(const Telemetry &t) {
  if (millis() - _lastTeleMs < 100) return;
  _lastTeleMs = millis();
  char buf[230];
  const int n = formatTelemetry(buf, sizeof(buf), t);
  if (n < 0 || strstr(buf, "nan") || strstr(buf, "inf")) W.teleRuim++;
  if (n > W.teleMaior) W.teleMaior = n;
  W.tele = t;
  W.nTele++;
}

// ============================================================================
//  Cenarios
// ============================================================================
namespace {

std::string cmdLinha(double r, double p, double y, double thr, int flags) {
  char b[96];
  snprintf(b, sizeof(b), "C,%.3f,%.3f,%.3f,%.3f,%d", r, p, y, thr, flags);
  return b;
}

// Imita a pagina (webui.h): desarmado ou no 1o segundo depois de armar manda thr = 0.
struct Pagina {
  bool arm = false, alt = true, av = false, land = false;
  double armT = 0, thr = 0.5, roll = 0, pitch = 0, yaw = 0;
  std::string linha(double t) const {
    const int f = (arm ? 1 : 0) | (alt ? 2 : 0) | (av ? 4 : 0) | (land ? 8 : 0);
    const double th = (!arm || t - armT < 1.0) ? 0.0 : thr;
    return cmdLinha(roll, pitch, yaw, th, f);
  }
};

// throttle de pairar "que o piloto conhece" (para o modo manual)
double pairarStick() {
  const double k = std::sqrt(W.P.massa * G0 / (4 * W.P.empuxoMax)) * 4.2 / 3.95;
  return std::min(1.0, k / MOTOR_MAX);
}

std::string lixo() {
  static const char *fixos[] = {
    "C,nan,0,0,0.5,3", "C,0,inf,0,0.5,3", "C,0,0,-inf,0.5,3", "C,0,0,0,nan,3", "C,1e40,0,0,0.5,3",
    "C,0,0,0,0.5,-1", "C,0,0,0,0.5,9999", "C,0,0", "C,", "C", "", "X,0,0,0,0.5,3", "C,0;0;0;0.5;3",
    "C,0,0,0,0.5", "C, ,,,,", "C,0x10,0,0,0.5,3", "C,-nan,0,0,0.5,3", "C,0,0,0,0.5,3,extra,extra,extra",
    "C,0,0,0,0.5,3e5", "C,1,1,1,1,3 lixo", "C,infinity,0,0,0.5,3", "C,0,0,0,0.5,3,", "C,,,,,3"};
  const int nf = sizeof(fixos) / sizeof(fixos[0]);
  const int k = (int)(W.u01() * (nf + 4));
  if (k < nf) return fixos[k];
  std::string s = "C,";
  const int n = 1 + (int)(W.u01() * 60);
  for (int i = 0; i < n; i++) s += (char)(1 + (int)(W.u01() * 254));
  return s;
}

struct Cenario {
  std::string nome;
  double duracao;
  std::function<void(Params &)> ajusta;            // parametros do cenario
  std::function<void()> prepara;                   // piloto
  std::function<void(double)> durante;             // a cada loop do firmware
  std::function<void()> confere;                   // verificacao final
};

void falha(const std::string &s) { W.falhas.push_back(s); }
void exige(bool ok, const std::string &s) { if (!ok) falha(s); }
std::string num(double v) { char b[32]; snprintf(b, sizeof(b), "%.2f", v); return b; }

double tTransicao(const char *texto, double depois = 0) {
  for (auto &tr : W.transicoes) if (tr.first >= depois && tr.second.find(texto) != std::string::npos) return tr.first;
  return -1;
}

struct Janela {
  double t0 = 0, t1 = 0; std::vector<double> z, roll, pitch, vh;
  Janela() {}
  Janela(double a, double b) : t0(a), t1(b) {}
  void amostra(double t) {
    if (t < t0 || t > t1) return;
    z.push_back(W.pos.z); roll.push_back(W.roll()); pitch.push_back(W.pitch());
    vh.push_back(std::hypot(W.vel.x, W.vel.y));
  }
  static double media(const std::vector<double> &v) { double s = 0; for (double x : v) s += x; return v.empty() ? 0 : s / v.size(); }
  static double desvio(const std::vector<double> &v) { const double m = media(v); double s = 0; for (double x : v) s += (x - m) * (x - m); return v.empty() ? 0 : std::sqrt(s / v.size()); }
  static double p95abs(std::vector<double> v) { for (double &x : v) x = std::fabs(x); std::sort(v.begin(), v.end()); return v.empty() ? 0 : v[(size_t)(0.95 * (v.size() - 1))]; }
};

Pagina pg;
Janela jan;
double tPerdeLink = 1e9, tSoLixo0 = 1e9, tSoLixo1 = 0, lixoFrac = 0;
double zAlvoPiloto = 1.0;

// Piloto padrao: arma em ALT HOLD as 4,5 s e segura o manche para cima ate a altura
// desejada (como uma pessoa olhando o drone), depois solta no centro.
void pilotoAltHold(double subirAte, double pousarEm) {
  W.piloto = [=](double t, std::string &l) {
    static bool chegou = false;
    if (t < 4.0 || t >= tPerdeLink) return false;
    if (t >= tSoLixo0 && t < tSoLixo1) { l = lixo(); return true; }
    if (lixoFrac > 0 && W.u01() < lixoFrac) { l = lixo(); return true; }
    if (t >= 4.5 && !pg.arm) { pg.arm = true; pg.armT = t; }
    if (W.pos.z >= zAlvoPiloto) chegou = true;
    pg.thr = (!chegou && t < subirAte + 6.0) ? 0.85 : 0.5;
    if (t >= pousarEm) pg.land = true;
    l = pg.linha(t);
    return true;
  };
}

// voo com o manche todo para a frente contra uma parede
void pilotoParede() {
  W.piloto = [](double t, std::string &l) {
    static bool chegou = false;
    if (t < 4.0) return false;
    if (t >= 4.5 && !pg.arm) { pg.arm = true; pg.armT = t; }
    if (W.pos.z >= 1.0) chegou = true;
    pg.thr = chegou ? 0.5 : 0.85;
    pg.pitch = (t > 10 && t < 23) ? -1.0 : 0.0;
    l = pg.linha(t);
    return true;
  };
}

std::vector<Cenario> cenarios() {
  std::vector<Cenario> C;

  C.push_back({"repouso", 8, nullptr, [] { W.piloto = nullptr; }, nullptr, [] {
    exige(W.fw == FW_DESARMADO, std::string("deveria terminar DESARMADO, terminou ") + nomeFw(W.fw));
    exige(tTransicao("subindo") < 0, "armou sozinho");
  }});

  C.push_back({"althold", 40, nullptr, [] { jan = Janela{12, 20}; pilotoAltHold(7.0, 20); },
    [](double t) { jan.amostra(t); }, [] {
      exige(tTransicao("subindo") > 0 && tTransicao("subindo") < 4.7, "nao armou em ate 0,2 s");
      exige(W.maxZ > 0.8, "nao subiu ate 1 m (max " + num(W.maxZ) + ")");
      const double zm = Janela::media(jan.z), zs = Janela::desvio(jan.z);
      exige(zm > 0.7 && zm < 1.6, "altura media fora (" + num(zm) + " m)");
      exige(zs < 0.12, "altura oscilando (desvio " + num(zs) + " m)");
      exige(Janela::p95abs(jan.roll) < 5 && Janela::p95abs(jan.pitch) < 5,
            "atitude instavel pairando (p95 roll " + num(Janela::p95abs(jan.roll)) + ", pitch " + num(Janela::p95abs(jan.pitch)) + ")");
      exige(tTransicao("POUSAR") > 0, "nao entrou no pouso pelo botao");
      exige(tTransicao("pousado", 20) > 0 && tTransicao("pousado", 20) < 32, "nao desarmou pousado em 12 s");
      exige(W.maxImpacto < 0.8, "pouso duro (" + num(W.maxImpacto) + " m/s)");
    }});

  C.push_back({"manual", 30, nullptr, [] {
      W.piloto = [](double t, std::string &l) {
        if (t < 4.0) return false;
        Pagina p; p.alt = false;
        p.arm = t >= 4.5; p.armT = 4.5;
        p.thr = std::max(0.0, std::min(1.0, pairarStick() + 0.35 * (1.0 - W.pos.z) - 0.25 * W.vel.z));
        if (t >= 9.5 && t < 11.0) p.roll = 0.4;
        if (t >= 12.0 && t < 13.5) p.pitch = 0.4;
        if (t >= 14.5 && t < 15.5) p.yaw = 0.5;
        if (t >= 16.5 && t < 18.0) { p.roll = -0.4; p.pitch = -0.4; }
        if (t >= 21) p.land = true;
        l = p.linha(t);
        return true;
      };
    },
    [](double t) {
      static std::vector<double> rr, pp, yy;
      static bool feito = false;
      if (t > 10.3 && t < 11.0) rr.push_back(W.roll());
      if (t > 12.8 && t < 13.5) pp.push_back(W.pitch());
      if (t > 15.0 && t < 15.5) yy.push_back(-W.w.z * R2D);
      if (t > 20 && !feito) {
        feito = true;
        const double r = Janela::media(rr), p = Janela::media(pp), y = Janela::media(yy);
        exige(std::fabs(r - 10) < 2.5, "roll nao seguiu o manche (" + num(r) + " graus, queria 10)");
        exige(std::fabs(p - 10) < 2.5, "pitch nao seguiu o manche (" + num(p) + " graus, queria 10)");
        exige(std::fabs(y - 90) < 25, "yaw nao seguiu o manche (" + num(y) + " graus/s, queria 90)");
      }
    },
    [] {
      exige(W.maxTilt < 35, "inclinou demais (" + num(W.maxTilt) + " graus): instavel");
      exige(tTransicao("pousado", 21) > 0, "nao pousou no fim");
      exige(W.maxImpacto < 1.0, "pouso duro (" + num(W.maxImpacto) + " m/s)");
    }});

  C.push_back({"failsafe_baixo", 34, nullptr, [] { tPerdeLink = 14; pilotoAltHold(6.5, 99); }, nullptr, [] {
    const double tl = tTransicao("sinal perdido");
    exige(tl > 14 && tl < 14.6, "failsafe nao entrou em ate 0,6 s (" + num(tl) + ")");
    exige(tTransicao("pousado", 14) > 0 && tTransicao("pousado", 14) < 26, "nao pousou em 12 s");
    exige(W.maxImpacto < 0.8, "pouso duro (" + num(W.maxImpacto) + " m/s)");
  }});

  C.push_back({"failsafe_alto", 80, nullptr, [] { zAlvoPiloto = 6.0; tPerdeLink = 24; pilotoAltHold(18.0, 99); }, nullptr, [] {
    exige(W.maxZ > 5.0, "nao subiu acima do alcance do sonar (max " + num(W.maxZ) + " m)");
    exige(tTransicao("sinal perdido") > 24, "failsafe nao entrou");
    exige(tTransicao("pousado", 24) > 0, "nao pousou (ou estourou o tempo)");
    exige(tTransicao("tempo esgotado") < 0, "desarmou por tempo, nao por ter pousado");
    exige(W.maxImpacto < 1.0, "pouso duro (" + num(W.maxImpacto) + " m/s)");
  }});

  C.push_back({"bateria_critica", 60, nullptr, [] { pilotoAltHold(6.5, 99); }, [](double t) {
    // a bateria descarrega depressa (0,04 V/s), mas continua: um degrau direto para 3,3 V
    // em vazio deixaria o drone sem forca para pairar antes de o firmware poder fazer algo
    static double ocv12 = 0;
    if (t > 12) {
      if (ocv12 == 0) ocv12 = W.vBat + W.corrente * W.P.rInterna;
      W.ocvForcado = std::max(3.20, ocv12 - 0.04 * (t - 12));
    }
  }, [] {
    const double tl = tTransicao("bateria critica");
    exige(tl > 12 && tl < 40, "nao pousou por bateria critica (" + num(tl) + ")");
    exige(tTransicao("pousado", 12) > 0, "nao desarmou no chao");
    exige(W.maxImpacto < 0.8, "pouso duro (" + num(W.maxImpacto) + " m/s)");
  }});

  // Bateria fraca afundando logo depois de armar, drone ainda no chao (throttle no zero):
  // antes o "bateria critica" pousava = desarmava em 2 s. Agora segura VBAT_TOLERA_CHAO_MS
  // armado e so entao desarma, com aviso.
  C.push_back({"bateria_cai_no_chao", 20, nullptr, [] {
      W.piloto = [](double t, std::string &l) {
        if (t < 4.0) return false;
        l = cmdLinha(0, 0, 0, 0, t >= 4.5 ? 1 : 0);
        return true;
      };
    }, [](double t) {
      if (t > 5.0) W.ocvForcado = 3.25;            // afundou com os motores girando
    }, [] {
      const double ta = tTransicao("subindo");
      const double tf = tTransicao("bateria fraca no chao");
      exige(ta > 4.4 && ta < 4.7, "nao armou");
      exige(tTransicao("bateria critica") < 0, "pousou/desarmou pela bateria logo depois de armar");
      exige(tTransicao("desarmado", 4.6) < 0 || tTransicao("desarmado", 4.6) >= tf, "desarmou antes da hora");
      exige(tf > ta + 9.9 && tf < ta + 11.0, "nao desarmou com aviso depois da tolerancia (" + num(tf - ta) + " s)");
    }});

  C.push_back({"pane_motor", 20, nullptr, [] { pilotoAltHold(6.5, 99); }, [](double t) {
    if (t > 12) W.motorFalho[1] = true;
    static double tCorte = -1;
    if (tCorte < 0 && W.fw == FW_DESARMADO && t > 12) tCorte = t;
    if (tCorte > 0 && t > tCorte + 0.003)
      for (int i = 0; i < 4; i++) if (W.dutyMotor(i) > 0) { falha("motor girando depois do corte"); tCorte = 1e9; break; }
  }, [] {
    const double tc = tTransicao("inclinacao excessiva");
    exige(tc > 12 && tc < 14, "nao cortou os motores ao capotar (" + num(tc) + ")");
  }});

  C.push_back({"desvio_frente", 30, [](Params &p) { p.paredeX = 2.5; }, [] { pg.av = true; pilotoParede(); }, nullptr, [] {
    exige(W.minParede > 0.12, "bateu na parede (chegou a " + num(W.minParede) + " m)");
  }});

  C.push_back({"sem_desvio_bate", 30, [](Params &p) { p.paredeX = 2.5; }, [] { pg.av = false; pilotoParede(); }, nullptr, [] {
    exige(W.minParede < 0.05, "o cenario de desvio nao testa nada: sem DESVIO tambem nao chegou na parede (" + num(W.minParede) + ")");
  }});

#if TEM_IR
  C.push_back({"desvio_ir", 22, [](Params &p) { p.paredeEsqY = 0.15; }, [] { pg.av = true; pilotoAltHold(6.5, 99); }, nullptr, [] {
    exige(W.pos.y < -0.25, "IR esquerdo nao afastou o drone para a direita (y = " + num(W.pos.y) + ")");
  }});
#else
  // IR desligado no firmware (os sensores que temos sao PIR): parede ao lado, DESVIO ligado
  // e pinos 36/39 soltos -> nada pode empurrar o drone para o lado.
  C.push_back({"ir_desligado", 22, [](Params &p) { p.paredeEsqY = 0.15; }, [] { pg.av = true; pilotoAltHold(6.5, 99); },
    [](double) {
      static bool avisou = false;
      if (!avisou && W.nTele && (W.tele.irL || W.tele.irR)) { avisou = true; falha("IR desligado, mas o firmware acusou obstaculo lateral"); }
    }, [] {
      exige(W.nTele > 0 && !W.tele.irOn, "telemetria diz que o IR esta ligado");
    }});
#endif

  C.push_back({"i2c_ruidoso", 36, [](Params &p) { p.falhaI2C = 0.03; }, [] { jan = Janela{12, 22}; pilotoAltHold(7.0, 22); },
    [](double t) { jan.amostra(t); }, [] {
      exige(W.fw != FW_FATAL && tTransicao("IMU parou") < 0, "3% de falhas no I2C derrubou o voo");
      exige(Janela::desvio(jan.z) < 0.15, "instavel com I2C ruidoso (" + num(Janela::desvio(jan.z)) + ")");
      exige(tTransicao("pousado", 22) > 0, "nao pousou");
    }});

  C.push_back({"imu_morta", 16, nullptr, [] { pilotoAltHold(6.5, 99); }, [](double t) {
    if (t > 12) W.imuViva = false;
    if (t > 12.2)
      for (int i = 0; i < 4; i++) if (W.dutyMotor(i) > 0) { falha("motor ligado com o IMU morto"); W.imuViva = true; break; }
  }, [] {
    const double tf = tTransicao("IMU parou");
    exige(tf > 12 && tf < 12.15, "nao parou ao perder o IMU (" + num(tf) + ")");
  }});

  C.push_back({"pacotes_lixo", 36, nullptr, [] { lixoFrac = 0.3; tSoLixo0 = 15; tSoLixo1 = 40; jan = Janela{12.5, 15}; pilotoAltHold(7.0, 99); },
    [](double t) { jan.amostra(t); }, [] {
      exige(Janela::desvio(jan.z) < 0.15, "instavel com 30% de pacotes lixo");
      const double tl = tTransicao("sinal perdido");
      exige(tl > 15 && tl < 15.5, "pacotes lixo seguraram o link vivo (failsafe em " + num(tl) + ")");
      exige(tTransicao("pousado", 15) > 0, "nao pousou");
    }});

  C.push_back({"recusa_throttle", 14, nullptr, [] {
      W.piloto = [](double t, std::string &l) {
        if (t < 4.0) return false;
        l = cmdLinha(0, 0, 0, t < 9 ? 0.6 : 0.0, 1);   // cliente que nao e a pagina: throttle alto
        return true;
      };
    }, nullptr, [] {
      const double ta = tTransicao("subindo");
      exige(ta < 0 || ta >= 9, "armou com o throttle alto");
      exige(ta >= 9 && ta < 9.2, "nao armou depois de baixar o throttle");
    }});

  C.push_back({"recusa_inclinado", 10, [](Params &p) { p.inclinacaoInicialDeg = 32; }, [] { pilotoAltHold(6.5, 99); }, nullptr, [] {
    exige(tTransicao("subindo") < 0, "armou inclinado 32 graus");
  }});

  C.push_back({"recusa_bateria", 10, [](Params &p) { p.ocv0 = 3.25; }, [] { pilotoAltHold(6.5, 99); }, nullptr, [] {
    exige(tTransicao("subindo") < 0, "armou com a bateria em 3,25 V");
  }});

  C.push_back({"desarmar_no_ar", 18, nullptr, [] {
      W.piloto = [](double t, std::string &l) {
        static bool chegou = false;
        if (t < 4.0) return false;
        if (t >= 4.5 && !pg.arm) { pg.arm = true; pg.armT = t; }
        if (W.pos.z >= 1.0) chegou = true;
        if (t >= 12) pg.arm = false;
        pg.thr = chegou ? 0.5 : 0.85;
        l = pg.linha(t);
        return true;
      };
    }, [](double t) {
      static double tDes = -1;
      if (tDes < 0) tDes = tTransicao("desarmado pelo piloto");
      if (tDes > 0 && t > tDes + 0.003)
        for (int i = 0; i < 4; i++) if (W.dutyMotor(i) > 0) { falha("motor ligado depois de desarmar"); tDes = 1e9; break; }
    }, [] {
      const double td = tTransicao("desarmado pelo piloto");
      exige(td > 12 && td < 12.06, "nao desarmou na hora (" + num(td) + ")");
    }});

  C.push_back({"vento", 36, [](Params &p) { p.vento = V3{1.2, 0.5, 0}; p.rajada = 1.5; }, [] { jan = Janela{12, 25}; pilotoAltHold(7.0, 25); },
    [](double t) { jan.amostra(t); }, [] {
      exige(Janela::desvio(jan.z) < 0.25, "altura instavel no vento (" + num(Janela::desvio(jan.z)) + ")");
      exige(W.maxTilt < 30, "inclinou demais no vento (" + num(W.maxTilt) + ")");
      exige(tTransicao("pousado", 25) > 0, "nao pousou");
    }});

  C.push_back({"sem_sonar", 45, [](Params &p) { p.sonarBaixo = false; }, [] { jan = Janela{12, 20}; pilotoAltHold(7.0, 20); },
    [](double t) { jan.amostra(t); }, [] {
      exige(Janela::desvio(jan.z) < 0.35, "alt hold so com barometro oscilando demais (" + num(Janela::desvio(jan.z)) + ")");
      exige(tTransicao("pousado", 20) > 0, "nao pousou sem sonar");
      exige(tTransicao("tempo esgotado") < 0, "sem sonar desarmou por tempo");
      exige(W.maxImpacto < 1.0, "pouso duro sem sonar (" + num(W.maxImpacto) + " m/s)");
    }});

  C.push_back({"fluxo_optico", 30, [](Params &p) { p.fluxo = true; p.vento = V3{0.6, 0, 0}; }, [] {
      simPmw.plugged = true; jan = Janela{14, 24}; pilotoAltHold(6.5, 99);
    }, [](double t) { jan.amostra(t); }, [] {
      exige(Janela::media(jan.vh) < 0.15, "fluxo optico nao segurou a deriva (vel media " + num(Janela::media(jan.vh)) + " m/s)");
    }});

  C.push_back({"arma_desarma", 30, nullptr, [] {
      W.piloto = [](double t, std::string &l) {
        if (t < 4.0) return false;
        const bool arm = t >= 4.5 && std::fmod(t - 4.5, 4.0) < 2.0;   // 2 s armado, 2 s nao
        l = cmdLinha(0, 0, 0, 0, arm ? 1 : 0);                        // modo manual, throttle 0
        return true;
      };
    }, [](double) {
      if (W.fw == FW_ARMADO)
        for (int i = 0; i < 4; i++) if (W.dutyMotor(i) > MOTOR_IDLE + 0.002) {
          falha("motor acima do idle armado no chao com throttle 0"); break;
        }
    }, [] {
      int armou = 0; for (auto &tr : W.transicoes) if (tr.second.find("subindo") != std::string::npos) armou++;
      exige(armou >= 6, "nao armou todas as vezes (" + std::to_string(armou) + ")");
    }});

  // Sinal cai 1 s em voo e volta com a pagina ainda "armada" e o throttle no zero: o drone
  // tem de seguir pousando devagar e, pousado, NAO pode se rearmar sozinho.
  C.push_back({"sinal_volta", 32, nullptr, [] {
      W.piloto = [](double t, std::string &l) {
        if (t < 4.0) return false;
        if (t >= 14.0 && t < 15.0) return false;                      // 1 s sem nada
        if (t >= 15.0) { l = cmdLinha(0, 0, 0, 0, 1); return true; }  // volta: armado, manual, throttle 0
        Pagina p; p.alt = false; p.arm = t >= 4.5; p.armT = 4.5;
        p.thr = std::max(0.0, std::min(1.0, pairarStick() + 0.35 * (1.0 - W.pos.z) - 0.25 * W.vel.z));
        l = p.linha(t);
        return true;
      };
    }, nullptr, [] {
      const double tl = tTransicao("sinal perdido");
      exige(tl > 14 && tl < 14.6, "nao entrou no pouso ao perder o sinal (" + num(tl) + ")");
      exige(tTransicao("pousado", 14) > 0, "nao pousou depois que o sinal voltou");
      exige(tTransicao("desarmado pelo piloto", 14) < 0, "desarmou no ar quando o sinal voltou");
      exige(W.maxImpacto < 0.8, "pouso duro (" + num(W.maxImpacto) + " m/s)");
      int armou = 0; for (auto &tr : W.transicoes) if (tr.second.find("subindo") != std::string::npos) armou++;
      exige(armou == 1, "rearmou sozinho depois de pousar (" + std::to_string(armou) + " vezes armado)");
    }});

  // Teste de motor da pagina (MOTORES): so desarmado, um motor, ate 30%, para ao soltar.
  C.push_back({"teste_motor", 20, nullptr, [] {
      W.testePermitido = true;
      W.piloto = [](double t, std::string &l) {
        if (t < 4.0) return false;
        if (t >= 5 && t < 7) l = "M,0,0.10";                              // FR a 10%
        else if (t >= 8 && t < 9) l = "M,2,0.90";                         // RL pedindo 90%
        else if (t >= 9.5 && t < 10.5) l = cmdLinha(0, 0, 0, 0, 1);       // arma (manual, throttle 0)
        else if (t >= 10.5 && t < 11.0) l = "M,1,0.20";                   // teste com o drone ARMADO
        else if (t >= 11.0 && t < 12.0) l = cmdLinha(0, 0, 0, 0, 1);
        else if (t >= 13.0 && t < 17.5) l = "M,4,0.50";                   // os 4 a 50% por 4,5 s
        else if (t >= 18.0 && t < 18.6) l = "M,4,0.50";                   // soltou e apertou de novo
        else l = cmdLinha(0, 0, 0, 0, 0);
        return true;
      };
    }, [](double t) {
      auto um = [](int alvo, double duty) {
        for (int i = 0; i < 4; i++) {
          const double d = W.dutyMotor(i);
          if (i == alvo ? std::fabs(d - duty) > 0.012 : d > 0) return false;
        }
        return true;
      };
      static bool f1 = false, f2 = false, f3 = false, f4 = false;
      if (t > 5.3 && t < 6.9 && !um(0, 0.10) && !f1) { f1 = true; falha("FR nao girou sozinho a 10%"); }
      if (t > 7.45 && t < 7.9 && !um(-1, 0) && !f2) { f2 = true; falha("motor nao parou 0,4 s depois de soltar o botao"); }
      if (t > 8.7 && t < 8.95 && !um(2, 0.90) && !f3) { f3 = true; falha("RL nao foi a 90% (forca total)"); }
      auto todos = [](double duty) {
        for (int i = 0; i < 4; i++) if (std::fabs(W.dutyMotor(i) - duty) > 0.012) return false;
        return true;
      };
      static bool f5 = false, f6 = false, f7 = false, f8 = false;
      if (t > 13.05 && t < 13.12 && W.dutyMotor(0) > 0.2 && !f8) { f8 = true; falha("teste sem rampa: pulou direto para a potencia"); }
      if (t > 13.5 && t < 15.9 && !todos(0.50) && !f5) { f5 = true; falha("os 4 motores nao giraram juntos a 50%"); }
      if (t > 16.2 && t < 17.4 && !todos(0.0) && !f6) { f6 = true; falha("potencia alta passou de 3 s seguidos"); }
      if (t > 18.4 && t < 18.58 && !todos(0.50) && !f7) { f7 = true; falha("nao voltou a girar depois de soltar e apertar"); }
      if (t > 10.55 && t < 10.85 && W.fw != FW_ARMADO && !f4) { f4 = true; falha("pacote de teste desarmou o drone armado"); }
    }, [] {
      exige(tTransicao("subindo") > 9.4, "nao armou depois do teste");
    }});

  return C;
}

// ---------------------------------------------------------------- invariantes a cada loop
void invariantes() {
  for (int i = 0; i < 4; i++) {
    const double d = W.dutyMotor(i);
    if (!std::isfinite(d) || d < 0 || d > MOTOR_MAX + 0.002) { falha("duty de motor invalido: " + num(d)); return; }
    if ((W.fw == FW_DESARMADO || W.fw == FW_FATAL || W.fw == FW_CALIB || W.fw == FW_BOOT) && d > 0) {
      if (W.testePermitido && W.fw == FW_DESARMADO && d <= MOTOR_TEST_MAX + 0.002) {
        int ligados = 0;
        for (int j = 0; j < 4; j++) ligados += W.dutyMotor(j) > 0;
        if (ligados == 1 || ligados == 4) continue;   // um motor, ou os quatro (teste de empuxo)
        falha("teste de motor ligou 2 ou 3 motores"); return;
      }
      falha(std::string("motor ligado com o firmware em ") + nomeFw(W.fw)); return;
    }
  }
}

Params sorteia(uint64_t semente) {
  std::mt19937_64 r(semente * 7919 + 13);
  std::uniform_real_distribution<double> u(0, 1);
  auto f = [&](double a, double b) { return a + (b - a) * u(r); };
  Params p;
  p.massa = f(0.062, 0.085);
  const double duty = f(0.50, 0.65);              // pairar entre ~50% e ~65% do duty (acima disso o drone esta pesado demais)
  const double kk = duty * 3.95 / 4.2;
  p.empuxoMax = p.massa * G0 / (4 * kk * kk);
  p.tauMotor = f(0.02, 0.05);
  p.kQ = f(0.006, 0.012);
  p.braco = f(0.045, 0.060);
  p.Ixx = f(5e-5, 1.0e-4); p.Iyy = p.Ixx * f(0.9, 1.1); p.Izz = (p.Ixx + p.Iyy) * f(0.8, 1.0);
  p.arrasto = f(0.05, 0.12);
  p.cgX = f(-0.003, 0.003); p.cgY = f(-0.003, 0.003);
  for (double &d : p.desbal) d = f(0.92, 1.08);
  p.ruidoGiro = f(0.08, 0.25); p.vibGiro = f(0.5, 2.5);
  for (double &b : p.biasGiro) b = f(-3, 3);
  p.ruidoAcel = f(0.005, 0.015); p.vibAcel = f(0.02, 0.10);
  for (double &b : p.biasAcel) b = f(-0.02, 0.02);
  p.ruidoBaro = f(0.10, 0.30); p.derivaBaro = f(0.005, 0.03);
  p.ruidoSonar = f(0.003, 0.015); p.outlierSonar = f(0.0, 0.04);
  p.rInterna = f(0.07, 0.15);
  p.ocv0 = f(4.05, 4.2);
  return p;
}

int roda(const Cenario &c, uint64_t semente, bool verbose) {
  Params p = sorteia(semente);
  if (c.ajusta) c.ajusta(p);
  W.inicia(p, semente);
  W.verbose = verbose;
  if (c.prepara) c.prepara();
  setup();
  double proxTraco = 0;
  const char *traco = getenv("SIM_TRACO");
  const double tracoDe = traco ? atof(traco) : 1e9;
  while (W.t() < c.duracao && W.falhas.size() < 5) {
    loop();
    invariantes();
    if (c.durante) c.durante(W.t());
    if (W.t() >= tracoDe && W.t() >= proxTraco) {
      proxTraco = W.t() + 0.1;
      printf("  t %6.2f | x %5.2f y %5.2f z %5.2f vz %5.2f | roll %5.1f pitch %5.1f yaw %6.1f | fw alt %5.2f vz %5.2f | "
             "duty %.2f %.2f %.2f %.2f | %s\n", W.t(), W.pos.x, W.pos.y, W.pos.z, W.vel.z, W.roll(), W.pitch(), W.yaw(),
             W.tele.altitude, W.tele.verticalSpeed, W.dutyMotor(0), W.dutyMotor(1), W.dutyMotor(2), W.dutyMotor(3),
             nomeFw(W.fw));
    }
  }
  if (W.teleRuim) falha("telemetria com JSON invalido (" + std::to_string(W.teleRuim) + "x)");
  if (W.teleMaior >= 226) falha("telemetria grande demais para o ESP-NOW (" + std::to_string(W.teleMaior) + " bytes)");
  if (W.nTele == 0) falha("nenhuma telemetria saiu");
  if (W.tele.loopHz && (W.tele.loopHz < 380 || W.tele.loopHz > 420)) falha("loop fora de 400 Hz (" + std::to_string(W.tele.loopHz) + ")");
  if (c.confere) c.confere();
  if (W.falhas.empty()) {
    printf("OK     %-18s semente %-4llu  zmax %5.2f m  tilt %4.1f  impacto %4.2f m/s", c.nome.c_str(),
           (unsigned long long)semente, W.maxZ, W.maxTilt, W.maxImpacto);
    if (W.P.paredeX < 1e8) printf("  parede a %.2f m", W.minParede);
    printf("\n");
    return 0;
  }
  printf("FALHA  %-18s semente %-4llu  (massa %.0f g, pairar %.0f%%)\n", c.nome.c_str(), (unsigned long long)semente,
         p.massa * 1000, 100 * pairarStick() * MOTOR_MAX);
  for (auto &f : W.falhas) printf("         - %s\n", f.c_str());
  printf("         transicoes:");
  for (auto &tr : W.transicoes) printf(" [%.2f %s]", tr.first, tr.second.c_str());
  printf("\n");
  return 1;
}

}  // namespace

int main(int argc, char **argv) {
  setvbuf(stdout, nullptr, _IOLBF, 0);
  const auto C = cenarios();
  if (argc >= 3) {                                // um cenario, uma semente
    for (auto &c : C) if (c.nome == argv[1]) return roda(c, strtoull(argv[2], nullptr, 10), argc > 3);
    fprintf(stderr, "cenario desconhecido: %s\n", argv[1]);
    return 2;
  }
  const int sementes = argc >= 2 ? atoi(argv[1]) : 12;
  const int paralelos = 4;
  int total = 0, falhas = 0, rodando = 0;
  for (auto &c : C) {
    for (int s = 1; s <= sementes; s++) {
      if (rodando >= paralelos) { int st; wait(&st); rodando--; if (!WIFEXITED(st) || WEXITSTATUS(st)) falhas++; }
      const pid_t pid = fork();
      if (pid == 0) _exit(roda(c, (uint64_t)s, false));
      rodando++; total++;
    }
  }
  while (rodando) { int st; wait(&st); rodando--; if (!WIFEXITED(st) || WEXITSTATUS(st)) falhas++; }
  printf("\n%d rodadas (%zu cenarios x %d sementes), %d falha(s)\n", total, C.size(), sementes, falhas);
  return falhas ? 1 : 0;
}
