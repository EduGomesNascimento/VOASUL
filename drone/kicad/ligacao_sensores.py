#!/usr/bin/env python3
"""
Folha de ligacao dos sensores externos: HC-SR04 (x2) no J2 e FC-51 (x2) no J3.

    python3 ligacao_sensores.py      # saidas/ligacao_sensores.pdf (A4 em pe)

A ordem dos pinos do J2/J3 sai da placa (drone.kicad_pcb, via pcbnew), entao o desenho
acompanha se o conector mudar. lista_componentes.py junta esta folha no componentes.pdf.
"""
import os

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

AQUI = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(AQUI, 'saidas')
LIB = '/usr/share/fonts/truetype/liberation/'
pdfmetrics.registerFont(TTFont('S', LIB + 'LiberationSans-Regular.ttf'))
pdfmetrics.registerFont(TTFont('SB', LIB + 'LiberationSans-Bold.ttf'))

W, H = A4
VERDE = HexColor('#1a7a5a')
COR = {'5V': HexColor('#d62828'), '3V3': HexColor('#f77f00'), 'GND': HexColor('#222222'),
       'TRIG': HexColor('#e9c46a'), 'ECHO': HexColor('#2a6fdb'), 'OUT': HexColor('#7b2cbf')}
AZUL_PLACA = HexColor('#1f4e9c')


def pinos_da_placa():
    """numero do pino -> (x mm, rede) do J2 e do J3, lidos da placa."""
    try:
        import pcbnew
        b = pcbnew.LoadBoard(os.path.join(AQUI, 'drone.kicad_pcb'))
        r = {}
        for fp in b.GetFootprints():
            if fp.GetReference() in ('J2', 'J3'):
                r[fp.GetReference()] = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), p.GetNetname(),
                                                        p.GetShape() == pcbnew.PAD_SHAPE_RECT)
                                        for p in fp.Pads()}
        return r
    except Exception:   # sem KiCad: a ordem que esta na placa hoje
        return {'J2': {'1': (99.5, 'GND', False), '2': (102.04, 'ECHO_B5', False), '3': (104.58, 'TRIG_B', False),
                       '4': (107.12, 'ECHO_F5', False), '5': (109.66, 'TRIG_F', False), '6': (112.2, '+5V', False)},
                'J3': {'1': (79.0, '+3V3', True), '2': (81.54, 'IR_E', False), '3': (84.08, 'IR_D', False),
                       '4': (86.62, 'GND', False)}}


NOME_REDE = {'GND': ('GND', 'GND'), 'ECHO_B5': ('ECHO baixo', 'ECHO'), 'TRIG_B': ('TRIG baixo', 'TRIG'),
             'ECHO_F5': ('ECHO frente', 'ECHO'), 'TRIG_F': ('TRIG frente', 'TRIG'), '+5V': ('VCC 5 V', '5V'),
             '+3V3': ('VCC 3,3 V', '3V3'), 'IR_E': ('OUT esquerdo', 'OUT'), 'IR_D': ('OUT direito', 'OUT')}


def txt(c, x, y, s, size=9, font='S', cor=black, al='l'):
    c.setFont(font, size)
    c.setFillColor(cor)
    {'l': c.drawString, 'c': c.drawCentredString, 'r': c.drawRightString}[al](x, y, s)


def conector(c, x0, y, pinos, passo, titulo):
    """Barra de pinos vista de cima; devolve {numero: (x, y)} da ponta de cada pino."""
    n = len(pinos)
    larg = passo * (n - 1) + 16
    c.setFillColor(HexColor('#333333'))
    c.roundRect(x0 - 8, y - 8, larg, 16, 2, stroke=0, fill=1)
    pos = {}
    for k, num in enumerate(sorted(pinos, key=int)):
        x = x0 + k * passo
        _, rede, quadrado = pinos[num]
        nome, tipo = NOME_REDE.get(rede, (rede, 'GND'))
        c.setFillColor(HexColor('#d4af37'))
        if quadrado:
            c.rect(x - 3, y - 3, 6, 6, stroke=0, fill=1)
        else:
            c.circle(x, y, 3, stroke=0, fill=1)
        txt(c, x, y + 13, num, 9, 'SB', al='c')
        c.saveState()
        c.translate(x + 3, y - 14)
        c.rotate(-60)
        txt(c, 0, 0, nome, 8, 'SB', COR[tipo])
        c.restoreState()
        pos[num] = (x, y)
    txt(c, x0 - 8, y - 66, titulo, 10, 'SB')
    return pos


def hcsr04(c, x, y, titulo, sub):
    """HC-SR04 de frente, pinos para BAIXO: Vcc, Trig, Echo, Gnd da esquerda para a direita."""
    c.setFillColor(AZUL_PLACA)
    c.roundRect(x, y, 112, 60, 4, stroke=0, fill=1)
    for cx, letra in ((x + 28, 'T'), (x + 84, 'R')):
        c.setFillColor(HexColor('#c9c9c9'))
        c.circle(cx, y + 34, 21, stroke=0, fill=1)
        c.setFillColor(HexColor('#555555'))
        c.circle(cx, y + 34, 14, stroke=0, fill=1)
        txt(c, cx, y + 3, letra, 7, 'SB', white, 'c')
    pinos = {}
    for k, (nome, tipo) in enumerate([('Vcc', '5V'), ('Trig', 'TRIG'), ('Echo', 'ECHO'), ('Gnd', 'GND')]):
        px = x + 41 + k * 10
        c.setFillColor(HexColor('#d4af37'))
        c.rect(px - 2, y - 9, 4, 9, stroke=0, fill=1)
        c.saveState()
        c.translate(px + 2.5, y + 3)
        c.rotate(90)
        txt(c, 0, 0, nome, 6, 'S', white)
        c.restoreState()
        pinos[nome] = (px, y - 9, tipo)
    txt(c, x + 56, y + 76, titulo, 9.5, 'SB', al='c')
    txt(c, x + 56, y + 66, sub, 7.5, 'S', HexColor('#555555'), al='c')
    return pinos


def fc51(c, x, y, titulo):
    c.setFillColor(HexColor('#0d5c2e'))
    c.roundRect(x, y, 46, 74, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#eeeeee'))
    c.circle(x + 15, y + 64, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#222222'))
    c.circle(x + 31, y + 64, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#2b6cb0'))
    c.rect(x + 16, y + 34, 14, 14, stroke=0, fill=1)
    pinos = {}
    for k, (nome, tipo) in enumerate([('VCC', '3V3'), ('GND', 'GND'), ('OUT', 'OUT')]):
        px = x + 11 + k * 12
        c.setFillColor(HexColor('#d4af37'))
        c.rect(px - 2, y - 9, 4, 9, stroke=0, fill=1)
        c.saveState()
        c.translate(px + 2, y + 3)
        c.rotate(90)
        txt(c, 0, 0, nome, 6.5, 'S', white)
        c.restoreState()
        pinos[nome] = (px, y - 9, tipo)
    txt(c, x + 23, y + 86, titulo, 9.5, 'SB', al='c')
    txt(c, x + 23, y + 78, 'LEDs para o obstáculo', 7, 'S', HexColor('#555555'), al='c')
    return pinos


def fio(c, a, b, tipo, meio=None):
    c.setStrokeColor(COR[tipo])
    c.setLineWidth(2.2)
    p = c.beginPath()
    p.moveTo(*a)
    if meio is None:
        meio = (a[1] + b[1]) / 2
    p.curveTo(a[0], meio, b[0], meio, b[0], b[1])
    c.drawPath(p, stroke=1, fill=0)


def main():
    pl = pinos_da_placa()
    os.makedirs(OUT, exist_ok=True)
    saida = os.path.join(OUT, 'ligacao_sensores.pdf')
    c = canvas.Canvas(saida, pagesize=A4)
    c.setTitle('Drone VoaSul - ligacao dos sensores')

    txt(c, 40, H - 50, 'Drone VoaSul - ligação dos sensores (J2 e J3)', 16, 'SB')
    txt(c, 40, H - 66, 'Placa vista de CIMA, com a frente (MT3608) para cima. Siga o NOME escrito em cada pino, '
        'não a cor do fio.', 8.5, 'S', HexColor('#444444'))
    txt(c, 40, H - 79, 'IR (J3): DESLIGADO no firmware atual - só para quando houver FC-51. Os sonares (J2) '
        'valem já.', 8.5, 'SB', HexColor('#c0392b'))

    # ---------------------------------------------------------------- conectores na placa
    y_con = H - 330
    txt(c, W / 2, y_con - 92, 'Conectores vistos de cima. O J2 fica na borda de TRÁS da placa; o J3 logo à frente dele, '
        'do lado esquerdo.', 7.5, 'S', HexColor('#666666'), 'c')

    j3 = conector(c, 96, y_con, pl['J3'], 22, 'J3  IR (FC-51 x2)')
    j2 = conector(c, 300, y_con, pl['J2'], 22, 'J2  SONAR (HC-SR04 x2)')
    txt(c, 96, y_con - 76, 'pino 1 = ilha quadrada (a da esquerda)', 7, 'S', HexColor('#666666'))
    txt(c, 300, y_con - 76, 'pino 1 = o da ESQUERDA (ilhas todas redondas)', 7, 'S', HexColor('#666666'))

    # ---------------------------------------------------------------- HC-SR04 -> J2
    sb = hcsr04(c, 262, y_con + 140, 'SONAR DE BAIXO', 'altura - virado para o CHÃO')
    sf = hcsr04(c, 412, y_con + 140, 'SONAR DA FRENTE', 'desvio - virado para o NARIZ')
    lig_b = {'Vcc': '6', 'Trig': '3', 'Echo': '2', 'Gnd': '1'}
    lig_f = {'Vcc': '6', 'Trig': '5', 'Echo': '4', 'Gnd': '1'}
    for son, lig, dx in ((sb, lig_b, -6), (sf, lig_f, 6)):
        for nome, num in lig.items():
            x, yy, tipo = son[nome]
            bx, by = j2[num]
            fio(c, (x, yy), (bx, by + 22), tipo, meio=yy - 45)

    # ---------------------------------------------------------------- FC-51 -> J3
    fe = fc51(c, 60, y_con + 150, 'IR ESQUERDO')
    fd = fc51(c, 150, y_con + 150, 'IR DIREITO')
    for f, out in ((fe, '2'), (fd, '3')):
        for nome, num in (('VCC', '1'), ('GND', '4'), ('OUT', out)):
            x, yy, tipo = f[nome]
            bx, by = j3[num]
            fio(c, (x, yy), (bx, by + 22), tipo, meio=yy - 40)

    # ---------------------------------------------------------------- tabelas
    y = y_con - 120
    txt(c, 40, y, 'Tabela de ligação', 12, 'SB', VERDE)
    y -= 8
    linhas = [
        ('Sonar de BAIXO', 'Vcc', 'J2 pino 6', 'Gnd', 'J2 pino 1', 'Trig', 'J2 pino 3', 'Echo', 'J2 pino 2'),
        ('Sonar da FRENTE', 'Vcc', 'J2 pino 6', 'Gnd', 'J2 pino 1', 'Trig', 'J2 pino 5', 'Echo', 'J2 pino 4'),
        ('IR ESQUERDO', 'VCC', 'J3 pino 1', 'GND', 'J3 pino 4', 'OUT', 'J3 pino 2', '', ''),
        ('IR DIREITO', 'VCC', 'J3 pino 1', 'GND', 'J3 pino 4', 'OUT', 'J3 pino 3', '', ''),
    ]
    xs = [40, 140, 170, 250, 280, 362, 392, 474, 504]
    for ln in linhas:
        y -= 18
        c.setStrokeColor(HexColor('#dddddd'))
        c.setLineWidth(0.6)
        c.line(40, y - 5, W - 40, y - 5)
        txt(c, xs[0], y, ln[0], 9, 'SB')
        for k in range(4):
            if ln[1 + 2 * k]:
                txt(c, xs[1 + 2 * k], y, ln[1 + 2 * k], 9, 'SB')
                txt(c, xs[2 + 2 * k], y, '-> ' + ln[2 + 2 * k], 9)

    y -= 30
    txt(c, 40, y, 'Atenção', 12, 'SB', VERDE)
    avisos = [
        'O J2 tem UM pino de 5 V (6) e UM de GND (1) para os DOIS sonares: emende os dois fios Vcc num só '
        '(e os dois Gnd), em Y, com solda e termo-retrátil. O mesmo no J3: os dois VCC no pino 1 e os dois GND no 4.',
        'O ECHO vai DIRETO no J2: o divisor de 5 V para 3,3 V (1k/2k) já está na placa.',
        'Nunca inverta Vcc e Gnd: o sensor queima na hora. Ligue tudo com a bateria DESCONECTADA.',
        'O FC-51 vai no 3,3 V (pino 1 do J3), NUNCA no 5 V: a saída dele sai no nível do VCC.',
    ]
    for a in avisos:
        y -= 15
        for k, ln in enumerate(quebra(a, W - 95, 'S', 8.6)):
            txt(c, 52 if k else 40, y, ('- ' if k == 0 else '') + ln, 8.6)
            y -= 11.5
        y += 11.5

    # ---------------------------------------------------------------- PIR
    y -= 30
    c.setStrokeColor(HexColor('#c0392b'))
    c.setLineWidth(1.4)
    c.roundRect(40, y - 136, W - 80, 146, 6, stroke=1, fill=0)
    txt(c, 54, y - 8, 'O sensor de DOMO BRANCO (PIR, HC-SR501) NÃO serve como o IR do drone', 11, 'SB',
        HexColor('#c0392b'))
    pir = [
        'Ele sente o CALOR de uma pessoa ou bicho se MEXENDO. Parede, móvel e chão não aparecem para ele: '
        'o drone não desviaria de nada e ainda reagiria a quem passasse perto.',
        'Ele precisa de 5 a 20 V (o J3 dá 3,3 V) e a saída dele é ao contrário da do FC-51 (sobe quando detecta).',
        'Pernas do PIR, se quiser usar em outro projeto: a do MEIO é a saída (OUT); as das pontas são VCC e GND '
        '(tire o domo, ele sai puxando, e leia a escrita embaixo).',
        'POR ISSO O FIRMWARE VEM COM O IR DESLIGADO (TEM_IR 0): deixe o J3 VAZIO. O botão DESVIO continua '
        'valendo para o sonar da frente. Se um dia arrumar 2 FC-51 (placa verde, 2 LEDs, 3 pinos), ligue no J3 '
        'como na tabela, troque TEM_IR para 1 em include/config.h e grave de novo.',
    ]
    yy = y - 26
    for a in pir:
        for k, ln in enumerate(quebra(a, W - 125, 'S', 8.6)):
            txt(c, 66 if k else 54, yy, ('- ' if k == 0 else '') + ln, 8.6)
            yy -= 11.5
        yy -= 2

    txt(c, 40, 30, 'Gerado por kicad/ligacao_sensores.py a partir da placa (drone.kicad_pcb).', 7,
        'S', HexColor('#888888'))
    c.save()
    print('salvo:', saida)


def quebra(s, larg, fonte, size):
    out, atual = [], ''
    for p in s.split(' '):
        t = (atual + ' ' + p).strip()
        if pdfmetrics.stringWidth(t, fonte, size) <= larg:
            atual = t
        else:
            out.append(atual)
            atual = p
    out.append(atual)
    return out


if __name__ == '__main__':
    main()
