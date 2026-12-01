// ============================================================================
//  Estacao TERRA: ESP32-C3 Super Mini na capinha do celular.
//
//   celular --Wi-Fi--> terra --ESP-NOW--> drone
//   celular <--Wi-Fi-- terra <--ESP-NOW-- drone (telemetria)
//
//  - Cria a rede "VOASUL-TERRA" e serve a MESMA pagina de pilotagem do drone
//    (http://192.168.4.1). O celular manda os comandos "C,..." para a terra.
//  - Cada comando vai na hora para o drone por ESP-NOW (prefixo RADIO_ID), por duas rotas:
//    a normal e a de longo alcance (LR 250 kbps); ve include/rotas.h.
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
#include "rotas.h"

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
static uint8_t       droneMac[ROTAS][6];        // endereco do drone em cada rota
static volatile bool droneMacNovo[ROTAS] = {false, false};
static bool          droneConhecido[ROTAS] = {false, false};
static Rotas         rotas;                     // por onde mandar os comandos (sob mux)
static Sequencia     seqTele;                   // descarta telemetria repetida/atrasada (sob mux)
static uint16_t      seqCmd = 0;
static uint32_t      ultimaTele = 0, cmds = 0, teles = 0, viaLonga = 0;

// ---------------------------------------------------------------- ESP-NOW
static void anotaDrone(uint8_t rota, const uint8_t *mac) {
  if (!droneConhecido[rota] || memcmp(mac, droneMac[rota], 6) != 0) {
    memcpy(droneMac[rota], mac, 6);
    droneMacNovo[rota] = true;
  }
}

static void recebe(const uint8_t *mac, const uint8_t *data, int len) {
  if (!mac) return;
  // "VH2:AABBCCDDEEFF" = o drone avisando o endereco da interface da rota longa
  const int nh = (int)strlen(HELLO_ID);
  if (RADIO_LONGO_ALCANCE && len == nh + 12 && memcmp(data, HELLO_ID, nh) == 0) {
    uint8_t m[6];
    for (int i = 0; i < 6; i++) {
      char h[3] = {(char)data[nh + 2 * i], (char)data[nh + 2 * i + 1], 0};
      m[i] = (uint8_t)strtoul(h, nullptr, 16);
    }
    portENTER_CRITICAL(&mux);
    anotaDrone(ROTA_LONGA, m);
    portEXIT_CRITICAL(&mux);
    return;
  }
  const int n = (int)strlen(TELE_ID);
  if (len <= n + 4 || len >= (int)sizeof(teleBuf) + n || memcmp(data, TELE_ID, n) != 0) return;
  char linha[sizeof(teleBuf) + 8];
  memcpy(linha, data + n, len - n);
  linha[len - n] = '\0';
  const uint8_t rota = linha[0] == 'L' ? ROTA_LONGA : (linha[0] == 'N' ? ROTA_NORMAL : 0xFF);
  uint16_t seq;
  const char *json = rota < ROTAS ? rotaLeSeq(linha + 1, seq) : nullptr;
  if (!json || strlen(json) >= sizeof(teleBuf)) return;
  const uint32_t agora = millis();
  portENTER_CRITICAL(&mux);
  rotas.rx(rota, agora);
  anotaDrone(rota, mac);
  if (seqTele.aceita(seq, agora)) {
    strcpy(teleBuf, json);
    teleNova = true;
    if (rota == ROTA_LONGA) viaLonga++;
  }
  portEXIT_CRITICAL(&mux);
}

#if ESP_ARDUINO_VERSION_MAJOR >= 3
static void onEspNow(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  recebe(info ? info->src_addr : nullptr, data, len);
}
static void onEnviado(const esp_now_send_info_t *info, esp_now_send_status_t st) {
  const uint8_t *mac = info ? info->des_addr : nullptr;
#else
static void onEspNow(const uint8_t *mac, const uint8_t *data, int len) { recebe(mac, data, len); }
static void onEnviado(const uint8_t *mac, esp_now_send_status_t st) {
#endif
  if (!mac) return;
  portENTER_CRITICAL(&mux);
  for (uint8_t r = 0; r < ROTAS; r++)                 // broadcast nao tem confirmacao: nao conta
    if (droneConhecido[r] && memcmp(mac, droneMac[r], 6) == 0) rotas.ack(r, st == ESP_NOW_SEND_SUCCESS, millis());
  portEXIT_CRITICAL(&mux);
}

static bool addPeer(const uint8_t *mac, uint8_t rota) {
  esp_now_peer_info_t p = {};
  memcpy(p.peer_addr, mac, 6);
  p.channel = WIFI_CHANNEL;
  p.ifidx = rota == ROTA_LONGA ? WIFI_IF_STA : WIFI_IF_AP;
  bool ok = esp_now_add_peer(&p) == ESP_OK;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  if (ok && rota == ROTA_LONGA) {
    esp_now_rate_config_t rc = {};
    rc.phymode = WIFI_PHY_MODE_LR;
    rc.rate = WIFI_PHY_RATE_LORA_250K;
    ok = esp_now_set_peer_rate_config(mac, &rc) == ESP_OK;
  }
#endif
  return ok;
}

// Texto -> drone. Antes de conhecer o drone vai em broadcast pela rota normal; depois, direto
// (o radio confirma a entrega e repete se perder), pela(s) rota(s) que o Rotas escolher.
// Mesma sequencia nas duas: o drone usa a primeira que chegar.
static uint32_t ultimoEnvio = 0;
static void enviaDrone(const char *texto) {
  uint8_t mac[ROTAS][6];
  bool conhecido[ROTAS];
  portENTER_CRITICAL(&mux);
  const uint8_t m = rotas.escolhe(millis());
  memcpy(mac, droneMac, sizeof(mac));
  memcpy(conhecido, droneConhecido, sizeof(conhecido));
  portEXIT_CRITICAL(&mux);
  const uint16_t seq = ++seqCmd;
  for (uint8_t r = 0; r < ROTAS; r++) {
    if (!(m & (1u << r))) continue;
    if (r == ROTA_LONGA && !conhecido[r]) continue;
    char buf[110];
    const int n = snprintf(buf, sizeof(buf), RADIO_ID "%cS%u:%s", r ? 'L' : 'N', (unsigned)seq, texto);
    if (n <= 0 || n >= (int)sizeof(buf)) return;
    esp_now_send(conhecido[r] ? mac[r] : BROADCAST, (const uint8_t *)buf, n);
  }
  ultimoEnvio = millis();
}

// Comando do celular -> drone
static void onWsText(const char *line) {
  if ((line[0] != 'C' && line[0] != 'M') || line[1] != ',') return;   // comando ou teste de motor
  enviaDrone(line);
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
#if RADIO_LONGO_ALCANCE
  // a STA (que nunca conecta em rede nenhuma) carrega a rota de longo alcance; o AP do celular
  // continua em b/g/n normal
  esp_wifi_set_protocol(WIFI_IF_STA, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G | WIFI_PROTOCOL_11N |
                                     WIFI_PROTOCOL_LR);
#endif

  if (esp_now_init() != ESP_OK) Serial.println("[TERRA] ESP-NOW falhou");
  esp_now_register_recv_cb(onEspNow);
  esp_now_register_send_cb(onEnviado);
  addPeer(BROADCAST, ROTA_NORMAL);

  http.begin();
  wsServer.begin(WS_PORT);
  wsServer.onText(onWsText);
  Serial.printf("[TERRA] rede \"%s\" -> http://%s  (canal %d)\n", TERRA_SSID,
                WiFi.softAPIP().toString().c_str(), WIFI_CHANNEL);
}

void loop() {
  serveHttp();
  wsServer.poll();

  for (uint8_t r = 0; r < ROTAS; r++) {     // o drone respondeu: passa a falar direto com ele
    if (!droneMacNovo[r]) continue;
    uint8_t mac[6];
    portENTER_CRITICAL(&mux);
    memcpy(mac, droneMac[r], 6);
    droneMacNovo[r] = false;
    portEXIT_CRITICAL(&mux);
    static uint8_t peerMac[ROTAS][6];
    if (droneConhecido[r]) esp_now_del_peer(peerMac[r]);   // drone trocado (ou religado): troca o peer
    memcpy(peerMac[r], mac, 6);
    const bool ok = addPeer(mac, r);
    portENTER_CRITICAL(&mux);
    droneConhecido[r] = ok;
    if (r == ROTA_LONGA) rotas.conhecida[ROTA_LONGA] = ok;
    portEXIT_CRITICAL(&mux);
    Serial.printf("[TERRA] drone, rota %s: %02X:%02X:%02X:%02X:%02X:%02X%s\n", r ? "LONGA" : "normal",
                  mac[0], mac[1], mac[2], mac[3], mac[4], mac[5], ok ? "" : " (FALHOU)");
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

  // Sem comando do celular (pagina fechada, ou esperando a 1a telemetria para comecar):
  // "P" de presenca a 10 Hz, para o drone mandar a telemetria. O drone nao trata P como comando.
  if (millis() - ultimoEnvio >= 100) enviaDrone("P");

  const bool droneOk = ultimaTele && millis() - ultimaTele < 1000;
  static uint32_t status = 0;
  if (millis() - status > 500) {             // estado do enlace para a pagina
    status = millis();
    portENTER_CRITICAL(&mux);
    const uint8_t pri = rotas.principal;
    const int eN = (int)(rotas.entrega[ROTA_NORMAL] * 100), eL = (int)(rotas.entrega[ROTA_LONGA] * 100);
    const bool lc = droneConhecido[ROTA_LONGA];
    portEXIT_CRITICAL(&mux);
    if (wsServer.clientCount()) {
      char s[96];
      snprintf(s, sizeof(s), "{\"terra\":1,\"drone\":%d,\"rota\":\"%c\",\"eN\":%d,\"eL\":%d}",
               droneOk ? 1 : 0, pri ? 'L' : 'N', eN, lc ? eL : -1);
      wsServer.broadcast(s);
    }
    Serial.printf("[TERRA] celular %u | comandos %lu | telemetria %lu (longa %lu) | drone %s | rota %s, "
                  "entrega normal %d%% longa %d%% | trocas %lu\n", wsServer.clientCount(), (unsigned long)cmds,
                  (unsigned long)teles, (unsigned long)viaLonga, droneOk ? "ok" : "sem sinal",
                  pri ? "LONGA" : "normal", eN, lc ? eL : -1, (unsigned long)rotas.trocas);
  }
  led(droneOk || (millis() / 250) % 2);
  delay(1);
}
