#include "platform.h"
#include "config.h"
#include <Wire.h>

#if !PLATFORM_HOST
  #include <WiFi.h>
#endif
#if PLATFORM_ESP32
  #include <esp_wifi.h>
  #include <esp_system.h>
  #include <esp_attr.h>
#endif

// ---------------------------------------------------------------- PWM

static uint8_t  gPwmBits = 10;

#if PLATFORM_ESP32
static uint32_t gPwmFreq = 20000;
#endif

void platPwmBegin(uint32_t freqHz, uint8_t bits) {
  gPwmBits = bits;
#if PLATFORM_PICO
  // No RP2040 a frequencia e a escala do analogWrite sao globais, definidas
  // uma vez antes de anexar os pinos.
  analogWriteFreq(freqHz);
  analogWriteRange((1u << bits) - 1);
#elif PLATFORM_ESP32
  gPwmFreq = freqHz;
#else
  (void)freqHz;
#endif
}

void platPwmAttach(uint8_t pin) {
#if PLATFORM_PICO
  pinMode(pin, OUTPUT);
  // O GPIO do RP2040 sai de fabrica com 4 mA de capacidade. A porta do MOSFET
  // e um capacitor de ~6,5 nC: com 4 mA ela leva ~1,6 us para carregar, o que
  // a 20 kHz deixa o transistor em transicao 3% do tempo. Nessa faixa ele nao
  // esta nem ligado nem desligado, e dissipa mais do que conduzindo.
  // Com 12 mA a transicao cai para ~540 ns e a perda de chaveamento vai a um
  // terco. Se ainda assim o MOSFET esquentar, baixe MOTOR_PWM_FREQ para 12000.
  gpio_set_drive_strength(pin, GPIO_DRIVE_STRENGTH_12MA);
  gpio_set_slew_rate(pin, GPIO_SLEW_RATE_FAST);
  analogWrite(pin, 0);
#elif PLATFORM_ESP32
  #if ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcAttach(pin, gPwmFreq, gPwmBits);
  #else
    static uint8_t ch = 0;
    ledcSetup(ch, gPwmFreq, gPwmBits);
    ledcAttachPin(pin, ch);
    ch++;
  #endif
#else
  pinMode(pin, OUTPUT);
#endif
}

#if PLATFORM_HOST
uint16_t platHostPwm[64];
#endif

void platPwmWrite(uint8_t pin, uint16_t duty) {
#if PLATFORM_PICO
  analogWrite(pin, duty);
#elif PLATFORM_ESP32
  ledcWrite(pin, duty);
#else
  if (pin < 64) platHostPwm[pin] = duty;
#endif
}

// ---------------------------------------------------------------- I2C

void platI2CBegin(uint8_t sda, uint8_t scl, uint32_t clockHz) {
#if PLATFORM_PICO
  Wire.setSDA(sda);
  Wire.setSCL(scl);
  Wire.begin();
  Wire.setClock(clockHz);
#elif PLATFORM_ESP32
  Wire.begin(sda, scl, clockHz);
#else
  (void)sda; (void)scl; (void)clockHz;
#endif
}

TwoWire *platI2C2Begin(uint8_t sda, uint8_t scl, uint32_t clockHz) {
#if PLATFORM_ESP32
  Wire1.begin(sda, scl, clockHz);
  return &Wire1;
#else
  (void)sda; (void)scl; (void)clockHz;
  return &Wire;
#endif
}

// ---------------------------------------------------------------- ADC

void platAdcBegin(uint8_t pin) {
#if PLATFORM_PICO
  // O ADC do RP2040 e sempre de 12 bits e le 0..3,3 V; nao ha atenuacao.
  analogReadResolution(12);
  (void)pin;
#elif PLATFORM_ESP32
  pinMode(pin, INPUT);
  analogReadResolution(12);
  analogSetPinAttenuation(pin, ADC_11db);   // fundo de escala ~3,3 V
#else
  (void)pin;
#endif
}

// ---------------------------------------------------------------- LED

uint32_t platAdcReadMv(uint8_t pin) {
#if PLATFORM_ESP32
  return analogReadMilliVolts(pin);
#else
  return (uint32_t)(analogRead(pin) * (VBAT_ADC_FULLSCALE_MV / VBAT_ADC_MAX) + 0.5f);
#endif
}

void platLedBegin() {
#if !PLATFORM_HOST
  pinMode(PIN_STATUS_LED, OUTPUT);
#endif
}

void platLedWrite(bool on) {
#if !PLATFORM_HOST
  digitalWrite(PIN_STATUS_LED, on ? HIGH : LOW);
#else
  (void)on;
#endif
}

// ---------------------------------------------------------------- WiFi

void platStartAP(const char *ssid, const char *pass) {
#if PLATFORM_PICO
  WiFi.mode(WIFI_AP);
  WiFi.softAP(ssid, pass);
#elif PLATFORM_ESP32
#if RADIO_LONGO_ALCANCE
  // AP para o celular (rede reserva) + STA so para a rota de longo alcance da terra (nunca
  // conecta em rede nenhuma: no AP_STA o radio fica no canal do AP).
  WiFi.mode(WIFI_AP_STA);
  esp_wifi_set_protocol(WIFI_IF_STA, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G | WIFI_PROTOCOL_11N |
                                     WIFI_PROTOCOL_LR);
#else
  WiFi.mode(WIFI_AP);
#endif
#if WIFI_ONLY_11B
  // Antes do softAP, para o AP ja nascer anunciando so as taxas do 11b.
  esp_wifi_set_protocol(WIFI_IF_AP, WIFI_PROTOCOL_11B);
#endif
  WiFi.softAP(ssid, pass, WIFI_CHANNEL);
  // Antes ficava no maximo (19,5 dBm). Com bateria fraca, o pico de corrente de cada
  // transmissao somado ao dos motores reiniciava o ESP32: agora DRONE_TX_POWER (config.h),
  // e a rota de longo alcance da terra cobre o alcance perdido.
  WiFi.setTxPower(DRONE_TX_POWER);   // ver config.h: potencia menor = pico de corrente menor
  WiFi.setSleep(false);   // o sleep de WiFi adiciona dezenas de ms de latencia
#else
  (void)ssid; (void)pass;
#endif
}

String platApIP() {
#if !PLATFORM_HOST
  return WiFi.softAPIP().toString();
#else
  return String("0.0.0.0");
#endif
}

// ---------------------------------------------------------------- motivo do ultimo reset

#if PLATFORM_ESP32
// Memoria RTC que sobrevive a reset (mas nao a tirar a bateria): conta os reinicios sozinhos.
RTC_NOINIT_ATTR static uint32_t gRstMarca;
RTC_NOINIT_ATTR static uint32_t gRstVezes;
static const char *gRstMotivo = nullptr;

static void leReset() {
  if (gRstMotivo) return;
  const esp_reset_reason_t r = esp_reset_reason();
  if (r == ESP_RST_POWERON || gRstMarca != 0x5EC0FFEEu) { gRstMarca = 0x5EC0FFEEu; gRstVezes = 0; }
  switch (r) {
    case ESP_RST_BROWNOUT: gRstMotivo = "queda de energia"; break;
    case ESP_RST_PANIC:    gRstMotivo = "travou (erro)"; break;
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT:      gRstMotivo = "travou (watchdog)"; break;
    default:               gRstMotivo = ""; break;
  }
  if (*gRstMotivo && gRstVezes < 65535) gRstVezes++;
}
const char *platResetMotivo() { leReset(); return gRstMotivo; }
uint16_t platResetVezes() { leReset(); return (uint16_t)gRstVezes; }
#else
const char *platResetMotivo() { return ""; }
uint16_t platResetVezes() { return 0; }
#endif
