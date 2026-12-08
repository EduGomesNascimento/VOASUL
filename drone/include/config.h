#pragma once
#include <Arduino.h>
#include "platform.h"

// ============================================================================
//  Ajustes de voo, comuns as duas placas.
//  Pinos e driver de motor ficam no arquivo de placa incluido abaixo.
// ============================================================================

#if PLATFORM_PICO
  #include "board_pico.h"
#elif PLATFORM_ESP32
  #include "board_esp32.h"
#elif defined(SIM_PINOS_ESP32)
  #include "board_esp32.h"   // simulador do PC (test/sim): pinagem real do drone
#else
  #include "board_host.h"
#endif

/* Layout quad X visto de cima, nariz para o topo da folha:
 *
 *      M4 (FL, horario)        M1 (FR, anti-horario)
 *                   \          /
 *                    \        /
 *                     [placa]            nariz ^
 *                    /        \
 *                   /          \
 *      M3 (RL, anti-horario)   M2 (RR, horario)
 */

// ---------------------------------------------------------------- SENSORES I2C
#define BMI160_I2C_ADDR    0x69   // 0x68 se SDO ligado ao GND
#define BMP280_I2C_ADDR    0x76   // 0x77 se SDO ligado ao VCC

// ---------------------------------------------------------------- MOTORES
#define MOTOR_IDLE         0.08f  // throttle minimo com o drone armado
#define MOTOR_MAX          0.95f  // teto, deixa margem para o PID corrigir
// Teste de motor pela pagina (MOTORES). Ate MOTOR_TEST_ALTO e o teste sem helice; acima disso e o
// teste de empuxo (drone PRESO na balanca), limitado a MOTOR_TEST_ALTO_MS seguidos por aperto.
#define MOTOR_TEST_MAX       MOTOR_MAX
#define MOTOR_TEST_ALTO      0.30f
#define MOTOR_TEST_ALTO_MS   3000
#define MOTOR_TEST_RAMPA     1.5f   // subida maxima no teste (por segundo): 0->95% em ~0,6 s, sem pico de corrente
#define MOTOR_TEST_TIMEOUT_MS 400   // sem pacote de teste por isso: para (igual ao failsafe)
#define MOTOR_TEST_VBAT_MIN  3.0f   // abaixo disso (ja descontada a queda da carga) nao testa

// --- partida suave ---
// Motor parado e rotor travado: a unica coisa que limita a corrente e a
// resistencia do enrolamento, ~0,7 ohm num 1020. Sao ~5 A por motor, ~20 A nos
// quatro, e baixar o duty NAO resolve -- o duty limita a media, e quem derruba
// o VSYS e o PICO de cada pulso. O rotor so deixa de travar quando ganha
// rotacao e gera contra-fem. Dai a rampa: da tempo de cada motor pegar
// rotacao, e a corrente cai sozinha.
// Um motor de cada vez: cada um sobe em MOTOR_SPOOL_MS e o seguinte so larga quando o anterior
// ja girou. So um rotor travado por vez: o pico ao armar cai para 1/4 (antes os quatro se
// sobrepunham e a bateria fraca afundava a ponto de reiniciar o ESP32). Armar leva ~2 s.
#define MOTOR_SPOOL_MS       500  // 0 -> MOTOR_IDLE ao armar, por motor
#define MOTOR_SPOOL_STAGGER  500  // defasagem entre os 4 (ms) = um de cada vez

// Teto de subida do throttle COMUM, em fracao por segundo. 4,0 = do zero ao
// maximo em 250 ms. Vale so para o valor medio dos quatro motores; o
// diferencial que o PID produz passa intacto, entao a malha de atitude nao
// ganha atraso nenhum com isso. Descida nao e limitada -- cortar potencia
// depressa e sempre seguro.
// ---------------------------------------------------------------- MODO FONTE (bancada)
// Para testar com fonte FRACA no lugar da bateria. Vale para TUDO que liga motor (armar, voo e a
// tela MOTORES), direto no PWM -- nao tem como uma parte do codigo passar por cima:
//   - cada motor no maximo FONTE_MAX_DUTY;
//   - os 4 somados no maximo FONTE_MAX_SOMA (o que sobra para um, falta para o outro);
//   - o PWM sobe no maximo FONTE_RAMPA por segundo. O pico na partida e o que derruba fonte:
//     motor parado nao tem forca contra-eletromotriz e puxa quase a corrente de travado.
// PWM limita a corrente MEDIA. Um capacitor de 470-1000 uF na entrada da placa faz a fonte ver
// essa media em vez dos pulsos. Com bateria boa: MODO_FONTE 0 (ou grave o binario normal).
#ifndef MODO_FONTE
#define MODO_FONTE        0
#endif
#define FONTE_MAX_DUTY    0.35f   // por motor
#define FONTE_MAX_SOMA    0.60f   // os 4 juntos (ex.: 1 motor a 35% + outro a 25%, ou 4 a 15%)
#define FONTE_RAMPA       0.40f   // por segundo: 0 -> 35% em ~0,9 s
#define MOTOR_SLEW_UP        4.0f

// ---------------------------------------------------------------- BATERIA
#define VBAT_DIV_R1        10000.0f  // VBAT --[R1]--+--[R2]-- GND, meio no ADC
#define VBAT_DIV_R2        10000.0f
#define VBAT_ADC_SCALE     1.0f      // ajuste fino: tensao_real / tensao_lida
#define VBAT_WARN_V        3.55f
#define VBAT_CRITICAL_V    3.35f
#define VBAT_ARM_MIN_V     3.50f     // abaixo disso (em repouso) nao arma: a LiPo esta quase vazia
#define VBAT_SAG_COMP_V    0.45f     // queda estimada da celula com throttle 100% (ver battery.cpp)
// Armado e ainda NO CHAO: a bateria afunda com a partida dos motores. Nesse tempo a bateria
// critica nao derruba nada (no ar continua valendo: pousa sozinho).
#define VBAT_TOLERA_CHAO_MS 10000

// ---------------------------------------------------------------- ULTRASSOM
// A placa tem os conectores do sonar (J2, 2x HC-SR04) e do IR (J3, 2x FC-51).
// Se montar sem eles, troque para 0: pino solto daria altura e obstaculo falsos.
// IR DESLIGADO (0): os sensores que temos sao PIR (domo branco, HC-SR501), que so sentem
// calor de gente se mexendo, nao parede, e pedem 5 V (o J3 da 3,3 V). Com o J3 vazio os
// pinos 36/39 ficam soltos (nao tem pull-up) e dariam obstaculo falso. Chegando 2 FC-51,
// ligue no J3 e volte para 1. O desvio pelo sonar da frente (botao DESVIO) continua valendo.
#ifndef TEM_SONAR
#define TEM_SONAR             1
#endif
#ifndef TEM_IR
#define TEM_IR                0
#endif
#define SONAR_PERIOD_MS       25    // disparos alternados -> 20 Hz por sensor
#define SONAR_TIMEOUT_US      25000 // ~4 m ida e volta
#define SONAR_MIN_M           0.03f
#define SONAR_MAX_M           3.50f
#define SONAR_MAX_TILT_DEG    30.0f

// ---------------------------------------------------------------- IR
// Modulos FC-51: saida digital, LOW = obstaculo. Alimentar em 3,3 V.
#define IR_ACTIVE_LOW      1

// ---------------------------------------------------------------- LOOP
#define LOOP_HZ            400
#define LOOP_PERIOD_US     (1000000UL / LOOP_HZ)

// ---------------------------------------------------------------- RADIO
#define WIFI_AP_SSID       "VOASUL-DRONE"   // rede do proprio drone (reserva; o normal e a terra)
#define WIFI_AP_PASS       "voar1234"     // minimo 8 caracteres

// So 802.11b no ESP32. O pacote de controle tem ~20 bytes a 50 Hz, entao a
// taxa nao importa -- e taxa baixa compra sensibilidade: o receptor do ESP32
// ouve -98 dBm a 1 Mbit/s (11b) contra -93 dBm a 6 Mbit/s (11g/n). Sao 5 dB a
// mais no sentido celular -> drone, que e o sentido dos comandos.
// Todo aparelho de WiFi 2,4 GHz fala 11b; se mesmo assim o celular nao achar a
// rede, ponha 0 aqui.
#define WIFI_ONLY_11B      1
// Potencia do radio do DRONE. No maximo (19,5 dBm) cada transmissao puxa um pico de corrente
// que, somado aos motores, derrubava a bateria fraca e reiniciava o ESP32. 13 dBm: ~1/4 da
// potencia irradiada e pico menor; o alcance perdido a rota de longo alcance (LR) compensa.
#define DRONE_TX_POWER     WIFI_POWER_13dBm
#define HTTP_PORT          80
#define WS_PORT            81
#define UDP_PORT           4210
#define FAILSAFE_TIMEOUT_MS 400           // sem comando -> pouso automatico
#define WIFI_CHANNEL       1              // canal do AP e do ESP-NOW (fixo; a terra usa o mesmo)

// ---------------------------------------------------------------- ESTACAO TERRA
// ESP32-C3 na capinha do celular (src/terra/): o celular conecta no Wi-Fi da terra e a
// terra fala com o drone por ESP-NOW. Comandos chegam com o prefixo RADIO_ID (o mesmo
// pacote "C,..." do celular); a telemetria volta para a terra com o prefixo TELE_ID.
// Enquanto a terra manda, o celular ligado direto no Wi-Fi do drone so assiste.
// Quadro: prefixo + rota ('N' normal / 'L' longo alcance) + "S<sequencia>:" + texto.
//   ex.: VS2:NS1234:C,0.000,0.000,0.000,0.540,3      (ver include/rotas.h)
// Versao 2 (com rota e sequencia): terra e drone precisam estar AMBOS gravados com ela.
#define RADIO_ID           "VS2:"
#define TELE_ID            "VT2:"
#define HELLO_ID           "VH2:"   // drone -> terra, 1 por segundo: endereco da rota longa
// Segunda rota de radio: ESP-NOW Long Range (250 kbps) pela interface STA, ao lado da
// normal. 0 = so a rota normal (como antes).
#define RADIO_LONGO_ALCANCE 1
#define RADIO_TIMEOUT_MS   300

// ---------------------------------------------------------------- COMANDOS
#define MAX_ANGLE_DEG      25.0f
#define MAX_YAW_RATE_DPS   180.0f

// ---------------------------------------------------------------- PID
// Erro em graus/s -> saida em fracao do throttle (0..1).
// Comece com metade destes valores no primeiro voo amarrado.
#define PID_RATE_ROLL_KP   0.00180f
#define PID_RATE_ROLL_KI   0.00600f
#define PID_RATE_ROLL_KD   0.000040f

#define PID_RATE_PITCH_KP  0.00180f
#define PID_RATE_PITCH_KI  0.00600f
#define PID_RATE_PITCH_KD  0.000040f

#define PID_RATE_YAW_KP    0.00400f
#define PID_RATE_YAW_KI    0.01000f
#define PID_RATE_YAW_KD    0.0f

#define PID_I_LIMIT        0.20f
#define PID_OUT_LIMIT      0.40f

// Corte do filtro passa-baixa do termo D, em Hz. Derivar amplifica ruido, e a
// vibracao das helices chega ao giroscopio em centenas de Hz. Sem este filtro
// o termo D vira comando de motor e o drone "chia" parado no ar.
// Helice maior vibra mais: com 75 mm ou mais, va para 60 Hz. Se depois de
// baixar o corte ainda oscilar so com throttle alto, o problema e helice
// desbalanceada, e nao ganho de PID.
#define PID_D_LPF_HZ       80.0f
#define PID_ALT_D_LPF_HZ   15.0f   // a velocidade vertical ja vem suave do estimador

// Malha externa de angulo: erro em graus -> setpoint de graus/s
#define PID_ANGLE_KP       4.5f
#define PID_ANGLE_MAX_DPS  250.0f

// Altitude: erro em metros -> velocidade vertical desejada (m/s)
#define PID_ALT_KP         1.60f
#define PID_ALT_VZ_KP      0.25f
#define PID_ALT_VZ_KI      0.12f
#define PID_ALT_VZ_KD      0.010f
#define ALT_HOLD_MAX_VZ    0.8f
#define ALT_THROTTLE_SPAN  0.35f

// ---------------------------------------------------------------- AHRS
// Peso do acelerometro no horizonte artificial (rad/s por unidade de erro). Era 1,5:
// numa manobra (drone acelerando para o lado) o acelerometro mede a aceleracao junto com
// a gravidade, e com peso alto o horizonte ia para "nivelado" -- o simulador (test/sim)
// mostrou 14 graus de inclinacao real pedindo 10. Com 0,5 o erro some e entra menos
// vibracao; o giroscopio calibrado no boot segura o resto.
#ifndef AHRS_MAHONY_KP
#define AHRS_MAHONY_KP     0.5f
#endif
#define AHRS_MAHONY_KI     0.005f

// ---------------------------------------------------------------- OBSTACULOS
#define AVOID_FRONT_STOP_M     0.50f  // distancia em que o drone para (mais perto: recua)
#define AVOID_FRONT_SLOW_M     2.50f  // a partir daqui o sonar da frente comeca a frear
#define AVOID_DECEL_MS2        1.20f  // desaceleracao planejada (bem abaixo dos ~2 m/s2 de 12 graus)
#define AVOID_LATENCIA_S       0.40f  // atraso entre o sonar ver e o drone comecar a frear
#define AVOID_KV_DEG           14.0f  // graus de freio por m/s acima da velocidade permitida
// Com o DESVIO ligado o nariz nao abaixa mais que isto: o HC-SR04 tem feixe de ~15 graus e,
// com o drone muito inclinado para a frente, passa a medir o CHAO e nao ve a parede.
#define AVOID_MAX_FWD_TILT_DEG 10.0f
#define AVOID_MAX_TILT_DEG     12.0f
#define AVOID_IR_TILT_DEG      8.0f

// ---------------------------------------------------------------- FLUXO OPTICO (opcional)
// PMW3901 no J4. Sem o modulo nada disto roda (o firmware detecta no boot).
// O fluxo so tem escala (m/s) com o sonar de baixo lendo a altura.
#define FLOW_MIN_HEIGHT_M      0.08f  // abaixo disso o PMW3901 fica fora de foco
#define FLOW_MAX_HEIGHT_M      2.50f
#define FLOW_MIN_SQUAL         20     // qualidade minima da imagem (chao liso demais = 0)
#define FLOW_OUTLIER_COUNTS    120    // salto maior que isto num quadro e erro de leitura
#define FLOW_RAD_PER_COUNT     0.0205f // 42 graus de campo / 35 pixels (mesmo valor da Bitcraze)
#define FLOW_LPF_HZ            6.0f

// Montagem do modulo (lente para baixo). Confira com o teste do PLANO_DE_MONTAGEM:
// empurrando o drone para a FRENTE com a mao, "vf" tem de ficar positivo;
// para a DIREITA, "vr" positivo. Se nao, troque o sinal aqui.
// Modulo girado 90 graus: FLOW_SWAP_XY 1.
#define FLOW_SWAP_XY           0
#define FLOW_SIGN_FWD         -1      // frente = -dy (como no Crazyflie)
#define FLOW_SIGN_RIGHT        1      // direita = +dx

// Freio da deriva: inclinacao contra a velocidade lida.
#define FLOW_KP_DEG_PER_MPS    8.0f   // graus por m/s
#define FLOW_KI_DEG_PER_M      3.0f   // graus por m de deriva acumulada
#define FLOW_I_LIMIT_DEG       4.0f
#define FLOW_MAX_TILT_DEG      8.0f   // teto da correcao (o piloto sempre manda mais)
#define FLOW_RAMP_DPS          60.0f  // quao depressa a correcao entra e sai
