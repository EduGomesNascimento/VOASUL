#include "receiver.h"
#include "config.h"
#include "platform.h"
#include "websocket.h"
#include "webui.h"
#include "protocol.h"

#include <WiFi.h>
#include <WiFiUdp.h>
#if PLATFORM_ESP32
  #include <esp_now.h>
#endif

static WiFiServer      *gHttp = nullptr;
static WebSocketServer  gWs;
static WiFiUDP          gUdp;
static Receiver        *gSelf = nullptr;

static void onWsText(const char *line) {
  if (gSelf) gSelf->handlePacket(line);
}

// ---- estacao terra (ESP-NOW): o callback roda na tarefa do WiFi; so copia o pacote ----
static plat_lock_t   gRadioMux;
static char          gRadioBuf[96];
static volatile bool gRadioNovo = false;
static uint8_t       gTerraMac[6];          // quem mandou o ultimo comando (callback)
static uint8_t       gPeerMac[6];           // a terra cadastrada como peer (so a tarefa de rede)
static bool          gTerraConhecida = false;

#if PLATFORM_ESP32
static void radioRecebe(const uint8_t *mac, const uint8_t *data, int len) {
  const int n = (int)strlen(RADIO_ID);
  if (len <= n || len >= (int)sizeof(gRadioBuf) || memcmp(data, RADIO_ID, n) != 0) return;
  platLock(gRadioMux);
  memcpy(gRadioBuf, data + n, len - n);
  gRadioBuf[len - n] = '\0';
  gRadioNovo = true;
  if (mac) { memcpy(gTerraMac, mac, 6); }
  platUnlock(gRadioMux);
}
#if ESP_ARDUINO_VERSION_MAJOR >= 3
static void onEspNow(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  radioRecebe(info ? info->src_addr : nullptr, data, len);
}
#else
static void onEspNow(const uint8_t *mac, const uint8_t *data, int len) { radioRecebe(mac, data, len); }
#endif

// telemetria de volta para a terra que mandou o ultimo comando
static void radioEnvia(const char *json) {
  uint8_t mac[6];
  platLock(gRadioMux);
  memcpy(mac, gTerraMac, 6);
  platUnlock(gRadioMux);
  // Compara com o peer JA cadastrado (gPeerMac), nao com gTerraMac: o callback sobrescreve
  // gTerraMac, entao a comparacao antiga era sempre igual e uma terra nova nunca virava peer.
  if (!gTerraConhecida || memcmp(mac, gPeerMac, 6) != 0) {
    if (gTerraConhecida) esp_now_del_peer(gPeerMac);
    esp_now_peer_info_t peer = {};
    memcpy(peer.peer_addr, mac, 6);
    peer.channel = WIFI_CHANNEL;
    peer.ifidx = WIFI_IF_AP;          // o drone so tem o AP ligado
    gTerraConhecida = esp_now_add_peer(&peer) == ESP_OK;
    memcpy(gPeerMac, mac, 6);
  }
  char buf[260];
  const int n = snprintf(buf, sizeof(buf), TELE_ID "%s", json);
  if (n > 0 && n < (int)sizeof(buf)) esp_now_send(mac, (const uint8_t *)buf, n);
}
#endif

void Receiver::begin() {
  gSelf = this;

  platStartAP(WIFI_AP_SSID, WIFI_AP_PASS);
  Serial.printf("[WIFI] AP \"%s\"  ->  http://%s\n",
                WIFI_AP_SSID, platApIP().c_str());

  gHttp = new WiFiServer(HTTP_PORT);
  gHttp->begin();

  gWs.begin(WS_PORT);
  gWs.onText(onWsText);

  gUdp.begin(UDP_PORT);

  platLockInit(gRadioMux);
#if PLATFORM_ESP32
  if (esp_now_init() == ESP_OK && esp_now_register_recv_cb(onEspNow) == ESP_OK) {
    Serial.printf("[TERRA] ESP-NOW ouvindo no canal %d\n", WIFI_CHANNEL);
  } else {
    Serial.println("[TERRA] ESP-NOW nao iniciou: so o celular direto no drone controla");
  }
#endif
}

// Serve a pagina de pilotagem. Um cliente por chamada: nao ha motivo para
// otimizar algo que roda uma vez por carregamento de pagina.
void Receiver::serveHttp() {
  WiFiClient c = serverAccept(*gHttp);
  if (!c) return;

  // Consome os cabecalhos ate a linha em branco, com teto de tempo para o
  // caso de um cliente que abre a conexao e nao fala nada.
  const uint32_t deadline = millis() + 400;
  uint8_t nl = 0;
  while (c.connected() && millis() < deadline) {
    if (!c.available()) { delay(1); continue; }
    const char ch = (char)c.read();
    if (ch == '\n') { if (++nl == 2) break; }
    else if (ch != '\r') nl = 0;
  }

  const size_t n = strlen(WEBUI_HTML);
  char head[192];
  const int hn = snprintf(head, sizeof(head),
    "HTTP/1.1 200 OK\r\n"
    "Content-Type: text/html; charset=utf-8\r\n"
    "Content-Length: %u\r\n"
    "Cache-Control: no-cache\r\n"
    "Connection: close\r\n\r\n", (unsigned)n);
  c.write((const uint8_t *)head, hn);

  // Em blocos: a pagina tem alguns KB e nao cabe de uma vez no buffer de TCP.
  size_t sent = 0;
  while (sent < n && c.connected()) {
    const size_t chunk = (n - sent > 1024) ? 1024 : (n - sent);
    const size_t w = c.write((const uint8_t *)WEBUI_HTML + sent, chunk);
    if (w == 0) break;
    sent += w;
    delay(0);
  }
  c.stop();
}

bool Receiver::radioActive() const {
  return _lastRadioMs != 0 && (millis() - _lastRadioMs) < RADIO_TIMEOUT_MS;
}

void Receiver::handlePacket(const char *line, bool fromRadio) {
  // Dois controles ao mesmo tempo brigariam: enquanto a terra manda, o celular direto so assiste.
  if (!fromRadio && radioActive()) return;
  // parseCommand (protocol.cpp) descarta pacote truncado, nan/inf e flags absurdas, e so
  // entao marca o link como vivo.
  // Teste de motor so vale com o drone desarmado: armado, um "M" e ignorado (senao um pacote
  // perdido de teste desarmaria o drone no ar).
  const bool ok = parseCommand(line, cmd, millis()) || (!cmd.arm && parseMotorTest(line, cmd, millis()));
  if (ok && fromRadio) _lastRadioMs = millis();
}

void Receiver::poll() {
  serveHttp();
  gWs.poll();

  if (gRadioNovo) {
    char linha[sizeof(gRadioBuf)];
    platLock(gRadioMux);
    memcpy(linha, gRadioBuf, sizeof(linha));
    gRadioNovo = false;
    platUnlock(gRadioMux);
    handlePacket(linha, true);
  }

  const int sz = gUdp.parsePacket();
  if (sz > 0) {
    char buf[96];
    const int n = gUdp.read(buf, sizeof(buf) - 1);
    if (n > 0) {
      buf[n] = '\0';
      handlePacket(buf);
    }
  }
}

bool Receiver::linkAlive() const {
  return cmd.lastPacketMs != 0 && (millis() - cmd.lastPacketMs) < FAILSAFE_TIMEOUT_MS;
}

void Receiver::sendTelemetry(const Telemetry &t) {
  const uint32_t now = millis();
  if (now - _lastTeleMs < 100) return;   // 10 Hz basta e nao rouba CPU
  _lastTeleMs = now;
  const bool terra = radioActive();
  if (gWs.clientCount() == 0 && !terra) return;

  char buf[230];
  if (formatTelemetry(buf, sizeof(buf), t) < 0) return;

  if (gWs.clientCount()) gWs.broadcast(buf);
#if PLATFORM_ESP32
  if (terra) radioEnvia(buf);
#endif
}
