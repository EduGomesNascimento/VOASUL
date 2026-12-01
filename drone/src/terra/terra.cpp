// ============================================================================
//  Estacao TERRA: ESP32-C3 Super Mini na capinha do celular.
//
//   celular --Wi-Fi--> terra --ESP-NOW--> drone
//   celular <--Wi-Fi-- terra <--ESP-NOW-- drone (telemetria)
//
//  - Cria a rede "VOASUL-TERRA" e serve a MESMA pagina de pilotagem do drone
//    (http://192.168.4.1). O celular manda os comandos "C,..." para a terra.
//  - Cada comando vai na hora para o drone por ESP-NOW (prefixo RADIO_ID).
//  - A telemetria do drone (prefixo TELE_ID) volta para o celular.
//  - Energia: o proprio celular, por um cabo USB-C OTG.
//  - LED: aceso = drone respondendo; piscando = sem sinal do drone.
//
//  Compila no perfil 'terra' do platformio.ini:  pio run -e terra -t upload
// ============================================================================
#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "config.h"
#include "websocket.h"
#include "webui.h"
#include "icone.h"

#ifndef TERRA_TX_POWER
#define TERRA_TX_POWER WIFI_POWER_8_5dBm
#endif

#define TERRA_SSID   "VOASUL-TERRA"
#define TERRA_PASS   WIFI_AP_PASS
#define PIN_LED      8              // LED azul do C3 Super Mini (acende com LOW)

static const uint8_t BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static WiFiServer      http(HTTP_PORT);
static WebSocketServer wsServer;

static portMUX_TYPE  mux = portMUX_INITIALIZER_UNLOCKED;
static char          teleBuf[256];
static volatile bool teleNova = false;
static uint8_t       droneMac[6];
static volatile bool droneMacNovo = false;
static bool          droneConhecido = false;
static uint32_t      ultimaTele = 0, cmds = 0, teles = 0;

// ---------------------------------------------------------------- ESP-NOW
static void recebe(const uint8_t *mac, const uint8_t *data, int len) {
  const int n = (int)strlen(TELE_ID);
  if (len <= n || len >= (int)sizeof(teleBuf) || memcmp(data, TELE_ID, n) != 0) return;
  portENTER_CRITICAL(&mux);
  memcpy(teleBuf, data + n, len - n);
  teleBuf[len - n] = '\0';
  teleNova = true;
  if (mac && (!droneConhecido || memcmp(mac, droneMac, 6) != 0)) {
    memcpy(droneMac, mac, 6);
    droneMacNovo = true;
  }
  portEXIT_CRITICAL(&mux);
}
#if ESP_ARDUINO_VERSION_MAJOR >= 3
static void onEspNow(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  recebe(info ? info->src_addr : nullptr, data, len);
}
#else
static void onEspNow(const uint8_t *mac, const uint8_t *data, int len) { recebe(mac, data, len); }
#endif

static void addPeer(const uint8_t *mac) {
  esp_now_peer_info_t p = {};
  memcpy(p.peer_addr, mac, 6);
  p.channel = WIFI_CHANNEL;
  p.ifidx = WIFI_IF_AP;
  esp_now_add_peer(&p);
}

// Comando do celular -> drone. Antes de conhecer o drone vai em broadcast; depois, direto
// para ele (assim o radio confirma a entrega e repete se perder).
static void onWsText(const char *line) {
  if ((line[0] != 'C' && line[0] != 'M') || line[1] != ',') return;   // comando ou teste de motor
  char buf[96];
  const int n = snprintf(buf, sizeof(buf), RADIO_ID "%s", line);
  if (n <= 0 || n >= (int)sizeof(buf)) return;
  esp_now_send(droneConhecido ? droneMac : BROADCAST, (const uint8_t *)buf, n);
  cmds++;
}

// ---------------------------------------------------------------- pagina
// Manifesto do "app" (Android); no iPhone valem as tags apple-* da pagina.
static const char MANIFESTO[] =
  "{\"name\":\"VoaSul Controle\",\"short_name\":\"VoaSul\",\"start_url\":\"/\",\"display\":\"fullscreen\","
  "\"orientation\":\"landscape\",\"background_color\":\"#0d1117\",\"theme_color\":\"#0d1117\","
  "\"icons\":[{\"src\":\"/icone.png\",\"sizes\":\"180x180\",\"type\":\"image/png\"}]}";

static void escreve(WiFiClient &c, const uint8_t *d, size_t n) {
  size_t enviado = 0;
  while (enviado < n && c.connected()) {
    const size_t bloco = (n - enviado > 1024) ? 1024 : (n - enviado);
    const size_t w = c.write(d + enviado, bloco);
    if (w == 0) break;
    enviado += w;
    delay(0);
  }
}

// Serve a pagina de controle, o icone do app (/icone.png) e o manifesto. So a primeira linha
// do pedido importa ("GET /icone.png HTTP/1.1"); o resto dos cabecalhos e descartado.
static void serveHttp() {
  WiFiClient c = http.accept();
  if (!c) return;
  char linha[40];
  uint8_t li = 0, nl = 0;
  bool primeira = true;
  const uint32_t prazo = millis() + 400;
  while (c.connected() && millis() < prazo) {
    if (!c.available()) { delay(1); continue; }
    const char ch = (char)c.read();
    if (primeira && ch != '\r' && ch != '\n' && li < sizeof(linha) - 1) linha[li++] = ch;
    if (ch == '\n') { primeira = false; if (++nl == 2) break; }
    else if (ch != '\r') nl = 0;
  }
  linha[li] = '\0';

  const char *tipo = "text/html; charset=utf-8", *cache = "no-cache";
  const uint8_t *corpo = (const uint8_t *)WEBUI_HTML;
  size_t n = strlen(WEBUI_HTML);
  if (strncmp(linha, "GET /icone.png", 14) == 0) {
    tipo = "image/png"; cache = "max-age=604800"; corpo = ICONE_PNG; n = ICONE_PNG_LEN;
  } else if (strncmp(linha, "GET /manifest.webmanifest", 25) == 0) {
    tipo = "application/manifest+json"; corpo = (const uint8_t *)MANIFESTO; n = strlen(MANIFESTO);
  }
  char head[200];
  const int hn = snprintf(head, sizeof(head),
    "HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %u\r\nCache-Control: %s\r\n"
    "Connection: close\r\n\r\n", tipo, (unsigned)n, cache);
  c.write((const uint8_t *)head, hn);
  escreve(c, corpo, n);
  c.stop();
}

static void led(bool on) { digitalWrite(PIN_LED, on ? LOW : HIGH); }

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  led(false);

  WiFi.mode(WIFI_AP_STA);
  WiFi.softAP(TERRA_SSID, TERRA_PASS, WIFI_CHANNEL);
  // ESP32-C3 Super Mini: a antena da placa e mal casada e, em potencia alta (19,5 dBm), o celular
  // ve a rede mas nao conecta ou nao recebe resposta. Em 8,5 dBm funciona e ainda alcanca o drone
  // a dezenas de metros. Placa com antena externa (Super Mini Plus): pode subir em TERRA_TX_POWER.
  WiFi.setTxPower(TERRA_TX_POWER);
  WiFi.setSleep(false);
  esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE);

  if (esp_now_init() != ESP_OK) Serial.println("[TERRA] ESP-NOW falhou");
  esp_now_register_recv_cb(onEspNow);
  addPeer(BROADCAST);

  http.begin();
  wsServer.begin(WS_PORT);
  wsServer.onText(onWsText);
  Serial.printf("[TERRA] rede \"%s\" -> http://%s  (canal %d)\n", TERRA_SSID,
                WiFi.softAPIP().toString().c_str(), WIFI_CHANNEL);
}

void loop() {
  serveHttp();
  wsServer.poll();

  if (droneMacNovo) {                       // o drone respondeu: passa a falar direto com ele
    uint8_t mac[6];
    portENTER_CRITICAL(&mux);
    memcpy(mac, droneMac, 6);
    droneMacNovo = false;
    portEXIT_CRITICAL(&mux);
    addPeer(mac);
    droneConhecido = true;
    Serial.printf("[TERRA] drone %02X:%02X:%02X:%02X:%02X:%02X\n", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  }
  if (teleNova) {                            // telemetria do drone -> celular
    char json[sizeof(teleBuf)];
    portENTER_CRITICAL(&mux);
    memcpy(json, teleBuf, sizeof(json));
    teleNova = false;
    portEXIT_CRITICAL(&mux);
    ultimaTele = millis();
    teles++;
    if (wsServer.clientCount()) wsServer.broadcast(json);
  }

  const bool droneOk = ultimaTele && millis() - ultimaTele < 1000;
  static uint32_t status = 0;
  if (millis() - status > 500) {             // estado do enlace para a pagina
    status = millis();
    if (wsServer.clientCount()) {
      char s[48];
      snprintf(s, sizeof(s), "{\"terra\":1,\"drone\":%d}", droneOk ? 1 : 0);
      wsServer.broadcast(s);
    }
    Serial.printf("[TERRA] celular %u | comandos %lu | telemetria %lu | drone %s\n", wsServer.clientCount(),
                  (unsigned long)cmds, (unsigned long)teles, droneOk ? "ok" : "sem sinal");
  }
  led(droneOk || (millis() / 250) % 2);
  delay(1);
}
