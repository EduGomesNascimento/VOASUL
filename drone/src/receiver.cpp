#include "receiver.h"
#include "config.h"
#include "platform.h"
#include "websocket.h"
#include "webui.h"
#include "protocol.h"

#include <WiFi.h>
#include <WiFiUdp.h>
#include "rotas.h"
#if PLATFORM_ESP32
  #include <esp_now.h>
  #include <esp_wifi.h>
#endif

static WiFiServer      *gHttp = nullptr;
static WebSocketServer  gWs;
static WiFiUDP          gUdp;
static Receiver        *gSelf = nullptr;

static void onWsText(const char *line) {
  if (gSelf) gSelf->handlePacket(line);
}

// ---- estacao terra (ESP-NOW), duas rotas (include/rotas.h) ----
// Os callbacks rodam na tarefa do WiFi: so copiam e anotam; peer e envio ficam no poll().
static plat_lock_t   gRadioMux;
static char          gRadioBuf[96];
static volatile bool gRadioNovo = false;
#if PLATFORM_ESP32
static uint8_t       gTerraMac[ROTAS][6];      // de onde veio o ultimo pacote, por rota (callback)
static bool          gTerraVista[ROTAS] = {false, false};
static uint8_t       gPeerMac[ROTAS][6];       // o peer cadastrado de cada rota (so o poll)
static bool          gPeerOk[ROTAS] = {false, false};
static Rotas         gRotas;                   // por onde mandar a telemetria (sob gRadioMux)
static Sequencia     gSeqCmd;                  // descarta comando repetido/atrasado (sob gRadioMux)
static uint16_t      gSeqTele = 0;
static uint8_t       gMinhaStaMac[6];
static volatile uint32_t gTerraOuvidaMs = 0;   // ultimo quadro valido da terra (comando OU presenca)

static void radioRecebe(const uint8_t *mac, const uint8_t *data, int len) {
  const int n = (int)strlen(RADIO_ID);
  if (!mac || len <= n + 4 || len >= (int)sizeof(gRadioBuf) + n || memcmp(data, RADIO_ID, n) != 0) return;
  char linha[sizeof(gRadioBuf) + 8];
  memcpy(linha, data + n, len - n);
  linha[len - n] = '\0';
  const uint8_t rota = linha[0] == 'L' ? ROTA_LONGA : (linha[0] == 'N' ? ROTA_NORMAL : 0xFF);
  uint16_t seq;
  const char *texto = rota < ROTAS ? rotaLeSeq(linha + 1, seq) : nullptr;
  if (!texto || strlen(texto) >= sizeof(gRadioBuf)) return;
  const uint32_t agora = millis();
  platLock(gRadioMux);
  gRotas.rx(rota, agora);                      // a rota esta viva mesmo se o pacote for copia
  memcpy(gTerraMac[rota], mac, 6);
  gTerraVista[rota] = true;
  gTerraOuvidaMs = agora ? agora : 1;
  // "P" = presenca da terra (10 por segundo, mesmo sem comando): so faz o drone responder com
  // telemetria. Sem isso a pagina (que espera a telemetria para comecar a mandar) e o drone
  // (que esperava comando para mandar telemetria) ficavam um esperando o outro.
  if (texto[0] == 'P' && texto[1] == '\0') { platUnlock(gRadioMux); return; }
  // Copia que chegou pela outra rota, ou pacote velho chegando depois de um novo: fora.
  // (um "armar" atrasado depois de um "desarmar" seria uma borda de subida falsa)
  if (gSeqCmd.aceita(seq, agora)) {
    strcpy(gRadioBuf, texto);
    gRadioNovo = true;
  }
  platUnlock(gRadioMux);
}
#if ESP_ARDUINO_VERSION_MAJOR >= 3
static void onEspNow(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  radioRecebe(info ? info->src_addr : nullptr, data, len);
}
static void onEnviado(const esp_now_send_info_t *info, esp_now_send_status_t st) {
  const uint8_t *mac = info ? info->des_addr : nullptr;
#else
static void onEspNow(const uint8_t *mac, const uint8_t *data, int len) { radioRecebe(mac, data, len); }
static void onEnviado(const uint8_t *mac, esp_now_send_status_t st) {
#endif
  if (!mac) return;
  platLock(gRadioMux);
  for (uint8_t r = 0; r < ROTAS; r++)
    if (gPeerOk[r] && memcmp(mac, gPeerMac[r], 6) == 0) gRotas.ack(r, st == ESP_NOW_SEND_SUCCESS, millis());
  platUnlock(gRadioMux);
}

// Cadastra (ou troca) o peer de uma rota. A rota longa vai pela interface STA, em Long Range.
static bool radioPeer(uint8_t rota, const uint8_t *mac) {
  if (gPeerOk[rota] && memcmp(mac, gPeerMac[rota], 6) == 0) return true;
  if (gPeerOk[rota]) esp_now_del_peer(gPeerMac[rota]);
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, mac, 6);
  peer.channel = WIFI_CHANNEL;
  peer.ifidx = rota == ROTA_LONGA ? WIFI_IF_STA : WIFI_IF_AP;
  bool ok = esp_now_add_peer(&peer) == ESP_OK;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  if (ok && rota == ROTA_LONGA) {
    esp_now_rate_config_t rc = {};
    rc.phymode = WIFI_PHY_MODE_LR;
    rc.rate = WIFI_PHY_RATE_LORA_250K;
    ok = esp_now_set_peer_rate_config(mac, &rc) == ESP_OK;
  }
#endif
  platLock(gRadioMux);
  memcpy(gPeerMac[rota], mac, 6);
  gPeerOk[rota] = ok;
  platUnlock(gRadioMux);
  if (ok) Serial.printf("[TERRA] rota %s: %02X:%02X:%02X:%02X:%02X:%02X\n", rota ? "LONGA" : "normal",
                        mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  return ok;
}

// Telemetria de volta para a terra, pela(s) rota(s) que o Rotas escolher.
static void radioEnvia(const char *json) {
  uint8_t mac[ROTAS][6];
  bool vista[ROTAS];
  platLock(gRadioMux);
  memcpy(mac, gTerraMac, sizeof(mac));
  memcpy(vista, gTerraVista, sizeof(vista));
  platUnlock(gRadioMux);
  for (uint8_t r = 0; r < ROTAS; r++)
    if (vista[r] && (r == ROTA_NORMAL || RADIO_LONGO_ALCANCE)) radioPeer(r, mac[r]);
  platLock(gRadioMux);
  gRotas.conhecida[ROTA_LONGA] = gPeerOk[ROTA_LONGA];
  const uint8_t m = gRotas.escolhe(millis());
  platUnlock(gRadioMux);
  const uint16_t seq = ++gSeqTele;
  for (uint8_t r = 0; r < ROTAS; r++) {
    if (!(m & (1u << r)) || !gPeerOk[r]) continue;
    char buf[260];
    const int n = snprintf(buf, sizeof(buf), TELE_ID "%cS%u:%s", r ? 'L' : 'N', (unsigned)seq, json);
    if (n > 0 && n <= 250) esp_now_send(mac[r], (const uint8_t *)buf, n);
  }
  // 1 por segundo, pela rota normal: o endereco da minha interface STA, para a terra abrir a
  // rota longa (ela so sabe o endereco do AP, que e de onde sai a telemetria normal).
  static uint32_t ultHello = 0;
  if (RADIO_LONGO_ALCANCE && gPeerOk[ROTA_NORMAL] && millis() - ultHello > 1000) {
    ultHello = millis();
    char h[32];
    const int n = snprintf(h, sizeof(h), HELLO_ID "%02X%02X%02X%02X%02X%02X", gMinhaStaMac[0], gMinhaStaMac[1],
                           gMinhaStaMac[2], gMinhaStaMac[3], gMinhaStaMac[4], gMinhaStaMac[5]);
    esp_now_send(mac[ROTA_NORMAL], (const uint8_t *)h, n);
  }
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
  esp_wifi_get_mac(WIFI_IF_STA, gMinhaStaMac);
  if (esp_now_init() == ESP_OK && esp_now_register_recv_cb(onEspNow) == ESP_OK) {
    esp_now_register_send_cb(onEnviado);
    Serial.printf("[TERRA] ESP-NOW ouvindo no canal %d (rota longa %s)\n", WIFI_CHANNEL,
                  RADIO_LONGO_ALCANCE ? "ligada" : "desligada");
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
#if PLATFORM_ESP32
  // terra por perto (mandando comando ou so presenca): manda a telemetria para ela
  const uint32_t ouvida = gTerraOuvidaMs;
  const bool terra = radioActive() || (ouvida && now - ouvida < 1000);
#else
  const bool terra = false;
#endif
  if (gWs.clientCount() == 0 && !terra) return;

  char buf[230];
  if (formatTelemetry(buf, sizeof(buf), t) < 0) return;

  if (gWs.clientCount()) gWs.broadcast(buf);
#if PLATFORM_ESP32
  if (terra) radioEnvia(buf);
#endif
}
