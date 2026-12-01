# Estação terra: ESP32-C3 na capinha do celular

```
celular ──Wi-Fi──> ESP32-C3 "terra" ──ESP-NOW──> drone
celular <──Wi-Fi── ESP32-C3 "terra" <──ESP-NOW── drone   (telemetria)
```

O celular não fala direto com o drone: ele conecta no Wi-Fi da **terra**, um ESP32-C3 preso atrás
do celular. A terra repassa cada comando ao drone por **ESP-NOW**, o rádio direto entre ESP32, e
devolve a telemetria. A página é a mesma de sempre, só que servida pela terra.

**Por que assim:** o ESP-NOW é mais rápido e tem mais alcance que o Wi-Fi do celular, e o drone não
precisa mais segurar a conexão Wi-Fi do celular enquanto voa.

## Peças

| Peça | Qtd | Preço | Observação |
|---|---|---|---|
| ESP32-C3 Super Mini | 1 | ~R$ 11 | a versão **Plus**, com conector de antena externa, alcança mais |
| Cabo USB-C ↔ USB-C curto (OTG) | 1 | ~R$ 8 | a terra é alimentada pelo próprio celular |
| Fita dupla face ou velcro | — | já tem | prende o C3 na capinha |

Se o celular não alimentar acessórios pelo USB-C (alguns precisam ligar o "OTG" nas configurações),
use um power bank pequeno.

## Gravar

```bash
cd drone
pio run -e terra -t upload        # terra (ESP32-C3)
pio run -e esp32dev -t upload     # drone (ESP32)
```

Se o upload não começar no C3: segure o BOOT, aperte e solte o RESET e solte o BOOT.

## Usar

1. Ligue o drone e plugue a terra no celular.
2. No celular, conecte na rede **VOASUL-TERRA** (senha `voar1234`) e abra **http://192.168.4.1**.
3. No topo da página aparece **"terra + drone ok"** com o ponto verde aceso. Se aparecer
   **"SEM SINAL DO DRONE"**, o drone não está respondendo (desligado, longe ou em outro canal).
4. Pilote como antes: ALT HOLD, ARMAR, POUSAR e os dois manches.

**LED da terra:** aceso = drone respondendo; piscando = sem sinal do drone.

## Como app no celular

Com o celular na VOASUL-TERRA, abra `http://192.168.4.1` no Safari e toque em **Compartilhar → Adicionar à
Tela de Início**. Aparece o ícone **VoaSul**: ele abre o controle em tela cheia, sem a barra do Safari, e
funciona sem internet. Deite o celular (paisagem). **Desligue o Bloqueio Automático** enquanto voa: tela
apagada derruba a conexão e o drone pousa sozinho. O ícone e o manifesto vêm da terra (`/icone.png`,
`/manifest.webmanifest`).

## Pelo site (painel do piloto)

`voasul.com.br/perfil/SEU-NOME/controle-drone` guarda o registro do drone e o diário de voo (no próprio
celular) e tem o botão **Pilotar**, que mostra o passo a passo e abre esta página com `?volta=...&drone=...`.
Depois do voo, o botão **SITE** (no topo do controle) leva os voos de volta para o diário: troque o Wi-Fi
para a internet antes de tocar nele. A página só aceita voltar para `https://voasul.com.br/`.

## Segurança

- Se o celular desconectar da terra, ou a terra perder o drone, o drone recebe nada por 0,4 s e
  **pousa sozinho**.
- Enquanto a terra manda, um celular ligado direto no Wi-Fi do drone (**VOASUL-DRONE**, a rede
  reserva) só vê a telemetria, não comanda. Sem a terra, ele volta a comandar.

## Como funciona (para o relatório de Comunicações)

| | |
|---|---|
| Canal | 1 (fixo, `WIFI_CHANNEL` em `include/config.h`), o mesmo nos dois |
| Rotas | **duas ao mesmo tempo**: N = ESP-NOW normal (1 Mbps, interface AP) e L = ESP-NOW **Long Range** (250 kbps, interface STA, alcança bem mais). Lógica em `include/rotas.h` |
| Quadro | prefixo + rota + `S<sequência>:` + texto. Comando: `VS2:NS1234:C,roll,pitch,yaw,throttle,flags` (50/s). Telemetria: `VT2:LS88:{json}` (10/s, até 250 bytes) |
| Escolha | manda pela rota principal; 1 em cada 5 também pela outra (para medir); se o último falhou, a rota emudeceu ou entrega menos de 80%, vai pelas duas. A longa vira principal quando a normal cai abaixo de 60% e a longa está 20 pontos melhor (ou a normal emudece); volta para a normal quando ela passa de 85% |
| Presença | sem comando do celular (página fechada ou esperando a 1ª telemetria), a terra manda `P` 10 vezes por segundo; o drone responde com telemetria e não trata `P` como comando |
| Sequência | quem recebe descarta cópia (a mesma sequência pela outra rota) e pacote atrasado: um "armar" velho nunca chega depois de um "desarmar" |
| Endereço | antes de ouvir o drone, a terra manda em broadcast pela rota normal; depois, direto (o rádio confirma e repete). O drone manda `VH2:<MAC da STA>` 1 vez por segundo para a terra abrir a rota longa |
| Versão | terra e drone precisam estar gravados com a mesma versão (`VS2`). Desligar a rota longa: `RADIO_LONGO_ALCANCE 0` em `include/config.h` |
| Teste | `cd test && make rotas`: rádio simulado com perda (normal morre, interferência de 70%, as duas com 30%, longa inexistente) |
| Código | terra: `src/terra/terra.cpp`; drone: `src/receiver.cpp`; rotas: `include/rotas.h` |

**Para testar o alcance:** o Serial da terra (GRAVAR.bat opção 7) mostra a cada 0,5 s quantos
comandos foram, quantas telemetrias voltaram (e quantas pela rota longa), a rota principal e a
entrega de cada rota. O topo da página mostra "rádio 98%" ou "LONGO ALCANCE 91%". Comparando os dois números a cada 10 m, sai a taxa de perda de pacotes.
