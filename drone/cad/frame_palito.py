#!/usr/bin/env python3
"""
Tutorial do frame de PALITO DE PICOLE (X) do drone VS-1: onde fica cada coisa.

    python3 frame_palito.py        # -> ../docs/FRAME_PALITO.pdf (A4 em pe, 5 paginas)

Pagina 5 e o gabarito em tamanho real (1:1) para montar o X em cima dele.

Medidas que mandam no desenho:
  - helice 80 mm (raio 40) e a regiao de componentes da placa = disco de cobre de 97 mm;
  - helice a 5 mm do disco: centro do motor a >= 48,5 + 37,5 + 5 = 91 mm do centro -> 92 mm;
  - palito de picole comum: 114 x 10 x 2 mm.
"""
import math
import os

from reportlab.lib.colors import Color, HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

AQUI = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.abspath(os.path.join(AQUI, '..', 'docs', 'FRAME_PALITO.pdf'))
LIB = '/usr/share/fonts/truetype/liberation/'
pdfmetrics.registerFont(TTFont('S', LIB + 'LiberationSans-Regular.ttf'))
pdfmetrics.registerFont(TTFont('SB', LIB + 'LiberationSans-Bold.ttf'))

W, H = A4
MM = 72 / 25.4
VERDE = HexColor('#1a7a5a')
MADEIRA = HexColor('#e8c88f')
MADEIRA2 = HexColor('#d9b06a')
BORDA = HexColor('#8a6a33')
PLACA = HexColor('#c8c27a')
CINZA = HexColor('#777777')
VERM = HexColor('#c0392b')
AZUL = HexColor('#1f4e9c')

# ---------------------------------------------------------------- geometria (mm)
PAL_C, PAL_L, PAL_E = 114.0, 10.0, 2.0     # palito comum
R_MOTOR = 92.0                              # centro do motor ao centro do drone
R_PONTA = 87.0                              # fim da viga (o poste fica de 83 a 87)
HELICE = 80.0                               # helice.py: o maximo sem passar por cima do disco
PLACA_LADO = 100.0
DISCO = 97.0
VIGA = 2 * R_PONTA                          # 174 mm de ponta a ponta
CORTE = VIGA - PAL_C                        # 60 mm: pedaco que completa cada camada
POSTE = PAL_C / 2                           # 57 mm: meio palito
Z = dict(chao=0, viga1=35, viga2=39, topo_viga=43, placa=49, placa_topo=50.6, comp=66,
         motor_base=40, motor_topo=60, helice=63, poste_topo=57)
c45 = math.sqrt(0.5)
MOTORES = [('FR', +1, +1, 'anti-horário', 2), ('FL', -1, +1, 'horário', 1),
           ('RR', +1, -1, 'horário', 1), ('RL', -1, -1, 'anti-horário', 2)]   # viga 1 = FL-RR (baixo)


def txt(c, x, y, s, size=9, font='S', cor=black, al='l'):
    c.setFont(font, size)
    c.setFillColor(cor)
    {'l': c.drawString, 'c': c.drawCentredString, 'r': c.drawRightString}[al](x, y, s)


def quebra(s, larg, fonte='S', size=9):
    out = []
    for par in s.split('\n'):
        atual = ''
        for p in par.split(' '):
            t = (atual + ' ' + p).strip()
            if pdfmetrics.stringWidth(t, fonte, size) <= larg:
                atual = t
            else:
                out.append(atual)
                atual = p
        out.append(atual)
    return out


def paragrafo(c, x, y, s, larg, size=9.2, entre=None, font='S', cor=black, marca=None):
    entre = entre or size * 1.32
    mw = (max(12, pdfmetrics.stringWidth(marca, 'SB', size) + 7)) if marca else 0
    for i, ln in enumerate(quebra(s, larg - mw, font, size)):
        if marca and i == 0:
            txt(c, x, y, marca, size, 'SB', VERDE)
        txt(c, x + mw, y, ln, size, font, cor)
        y -= entre
    return y


def titulo(c, s, sub=None):
    txt(c, 36, H - 46, s, 17, 'SB')
    if sub:
        txt(c, 36, H - 62, sub, 9, 'S', CINZA)
    c.setStrokeColor(VERDE)
    c.setLineWidth(1.4)
    c.line(36, H - 70, W - 36, H - 70)


TOTAL_PAGINAS = 6


def rodape(c, n):
    txt(c, 36, 20, 'Drone VoaSul VS-1 - frame de palito (gerado por cad/frame_palito.py)', 7, 'S', CINZA)
    txt(c, W - 36, 20, f'{n} / {TOTAL_PAGINAS}', 8, 'SB', CINZA, 'r')


# ---------------------------------------------------------------- desenho em planta
class Planta:
    """Vista de cima: (x, y) em mm, x para a direita, y para a FRENTE (nariz)."""

    def __init__(self, c, cx, cy, escala):
        self.c, self.cx, self.cy, self.k = c, cx, cy, escala * MM

    def p(self, x, y):
        return self.cx + x * self.k, self.cy + y * self.k

    def retangulo_girado(self, x, y, comp, larg, ang, fill, stroke=BORDA, lw=0.8, dash=None):
        c = self.c
        c.saveState()
        c.translate(*self.p(x, y))
        c.rotate(ang)
        if fill is not None:
            c.setFillColor(fill)
        c.setStrokeColor(stroke)
        c.setLineWidth(lw)
        if dash:
            c.setDash(*dash)
        c.rect(-comp / 2 * self.k, -larg / 2 * self.k, comp * self.k, larg * self.k, stroke=1, fill=1 if fill else 0)
        c.restoreState()

    def circulo(self, x, y, r, stroke, fill=None, lw=0.8, dash=None):
        c = self.c
        c.setStrokeColor(stroke)
        c.setLineWidth(lw)
        if dash:
            c.setDash(*dash)
        if fill is not None:
            c.setFillColor(fill)
        c.circle(*self.p(x, y), r * self.k, stroke=1, fill=1 if fill is not None else 0)
        c.setDash()

    def viga(self, sinal, camadas=True, cor=MADEIRA):
        """Viga na diagonal: sinal +1 = FR-RL (de cima), -1 = FL-RR (de baixo)."""
        ang = 45 if sinal > 0 else -45
        self.retangulo_girado(0, 0, VIGA, PAL_L, ang, cor)
        if camadas:   # marca as emendas (a 27 mm do centro, uma em cada camada)
            for s, d in ((+1, (2, 1.5)), (-1, (1, 1.5))):
                u = s * (VIGA / 2 - CORTE)
                x, y = u * c45, u * c45 * (1 if sinal > 0 else -1)
                self.retangulo_girado(x, y, 0.6, PAL_L, ang, BORDA, BORDA, 0.3)

    def poste(self, sx, sy):
        r = R_PONTA - 2
        self.retangulo_girado(sx * r * c45, sy * r * c45, 4, PAL_L, 45 if sx == sy else -45, MADEIRA2)

    def seta_giro(self, x, y, r, horario, cor):
        c = self.c
        px, py = self.p(x, y)
        rr = r * self.k
        c.setStrokeColor(cor)
        c.setLineWidth(1.6)
        ini, ext = (110, -280) if horario else (70, 280)
        c.arc(px - rr, py - rr, px + rr, py + rr, ini, ext)
        fim = math.radians(ini + ext)
        ex, ey = px + rr * math.cos(fim), py + rr * math.sin(fim)
        t = fim + (-math.pi / 2 if horario else math.pi / 2)
        pth = c.beginPath()
        pth.moveTo(ex + 6 * math.cos(t), ey + 6 * math.sin(t))
        pth.lineTo(ex + 5 * math.cos(t + 2.5), ey + 5 * math.sin(t + 2.5))
        pth.lineTo(ex + 5 * math.cos(t - 2.5), ey + 5 * math.sin(t - 2.5))
        pth.close()
        c.setFillColor(cor)
        c.drawPath(pth, stroke=0, fill=1)


def rotulo(c, de, para, s, cor=black, size=8, al='l', font='SB'):
    c.setStrokeColor(cor)
    c.setLineWidth(0.6)
    c.line(*de, *para)
    c.setFillColor(cor)
    c.circle(*de, 1.6, stroke=0, fill=1)
    dx = 3 if al == 'l' else -3
    for i, ln in enumerate(s.split('\n')):
        txt(c, para[0] + dx, para[1] - 3 - i * (size + 1.5), ln, size, font if i == 0 else 'S', cor, al)


def vista_de_cima(c, cx, cy, k, detalhes=True):
    pl = Planta(c, cx, cy, k)
    # helices (tracejado) e motores
    for nome, sx, sy, giro, _ in MOTORES:
        mx, my = sx * R_MOTOR * c45, sy * R_MOTOR * c45
        pl.circulo(mx, my, HELICE / 2, HexColor('#9bb7d4'), Color(0.6, 0.72, 0.85, alpha=0.15), 0.7, (3, 2))
    # bateria e sonar de baixo (por baixo: tracejado)
    pl.retangulo_girado(0, 0, 40, 25, 0, Color(0.85, 0.3, 0.25, alpha=0.25), VERM, 0.9, (3, 2))
    pl.retangulo_girado(0, -50, 112, PAL_L, 0, MADEIRA2)                                 # travessa de tras
    pl.retangulo_girado(0, 50, 112, PAL_L, 0, MADEIRA2)                                  # travessa da frente
    pl.retangulo_girado(0, -52, 45, 20, 0, Color(0.12, 0.3, 0.6, alpha=0.25), AZUL, 0.9, (3, 2))   # sonar baixo
    pl.retangulo_girado(0, 57, 45, 6, 0, AZUL, AZUL, 0.9)                                # sonar frente (em pe)
    for xx in (-11, 11):
        pl.circulo(xx, 62, 7.5, AZUL, HexColor('#c9c9c9'), 0.8)
    # vigas: de baixo (FL-RR) e de cima (FR-RL)
    pl.viga(-1)
    pl.viga(+1, cor=HexColor('#f0d6a4'))
    for nome, sx, sy, giro, _ in MOTORES:
        pl.poste(sx, sy)
    # placa (por cima de tudo, meio transparente) e o disco de componentes
    pl.retangulo_girado(0, 0, PLACA_LADO, PLACA_LADO, 0, Color(0.78, 0.76, 0.48, alpha=0.55), HexColor('#8a8440'), 1.0)
    pl.circulo(0, 0, DISCO / 2, HexColor('#8a8440'), None, 0.7, (2, 2))
    pl.retangulo_girado(0, 1, 55, 28, 0, Color(0.1, 0.1, 0.1, alpha=0.8), black)                 # ESP32
    pl.retangulo_girado(0, 33, 36, 12, 0, Color(0.1, 0.2, 0.5, alpha=0.9), black)                # MT3608
    pl.retangulo_girado(6, -36, 16, 4, 0, Color(0.1, 0.1, 0.1, alpha=0.9), black)                # J2
    for xx, yy in ((15.6, 15.6), (-15.6, 15.6), (15.6, -15.6), (-15.6, -15.6)):                  # calcos
        pl.retangulo_girado(xx, yy, 8, 8, 0, Color(0.95, 0.95, 0.95, alpha=0.9), CINZA, 0.6)
    pl.retangulo_girado(0, 0, 40, 25, 0, None, HexColor('#ff6b5b'), 1.4, (3, 2))   # bateria (por baixo)
    for nome, sx, sy, giro, _ in MOTORES:
        mx, my = sx * R_MOTOR * c45, sy * R_MOTOR * c45
        pl.circulo(mx, my, 5, black, HexColor('#bbbbbb'), 1.0)
        pl.seta_giro(mx, my, 13, giro == 'horário', VERM if giro == 'horário' else VERDE)
    # nariz
    x0, y0 = pl.p(0, 112)
    c.setFillColor(VERDE)
    pth = c.beginPath()
    pth.moveTo(x0, y0 + 14)
    pth.lineTo(x0 - 9, y0)
    pth.lineTo(x0 + 9, y0)
    pth.close()
    c.drawPath(pth, stroke=0, fill=1)
    txt(c, x0, y0 + 18, 'FRENTE (nariz)', 9, 'SB', VERDE, 'c')
    return pl


# ---------------------------------------------------------------- paginas
def marcador(c, x, y, n, cor=black):
    c.setFillColor(white)
    c.setStrokeColor(cor)
    c.setLineWidth(1.2)
    c.circle(x, y, 7, stroke=1, fill=1)
    txt(c, x, y - 3, str(n), 8, 'SB', cor, 'c')


def pagina_onde_fica(c):
    titulo(c, 'Frame de palito: onde fica cada coisa',
           'Vista de CIMA, frente para cima. Tracejado = fica por BAIXO. Medidas em mm.')
    pl = vista_de_cima(c, W / 2, H - 350, 0.76)
    P = pl.p
    for nome, sx, sy, giro, _ in MOTORES:
        mx, my = sx * R_MOTOR * c45, sy * R_MOTOR * c45
        x, y = P(mx - sx * 2, my - sy * 22)
        txt(c, x, y, nome, 9, 'SB', VERM if giro == 'horário' else VERDE, 'c')
    marcas = [
        (1, P(-45, 45), BORDA), (2, P(45, 45), BORDA), (3, P(-66, -55), BORDA), (4, P(78, 52), VERM),
        (5, P(-38, 38), HexColor('#6b6520')), (6, P(26, -15.6), CINZA), (7, P(-27, -2), VERM), (8, P(45, -50), BORDA),
        (9, P(30, 62), AZUL), (10, P(-30, -55), AZUL), (11, P(-92, 92), HexColor('#5b7fa6')),
    ]
    for n, (x, y), cor in marcas:
        marcador(c, x, y, n, cor)
    legenda = [
        ('Viga de BAIXO', 'diagonal FL-RR, 2 palitos de espessura (4 mm), 174 mm'),
        ('Viga de CIMA', 'diagonal FR-RL, igual, colada por cima da outra no centro, a 90°'),
        ('Postes (4)', 'palito duplo de 57 mm em pé na ponta de cada viga: segura o motor e é o pé'),
        ('Motores', 'a 92 mm do centro. FR e RL: anti-horário (hélice CCW). FL e RR: horário (hélice CW)'),
        ('Placa', '~100 x 100, MT3608 para a FRENTE, ESP32 no centro, sobre os calços'),
        ('Calços (4)', 'espuma de 6 mm sobre as vigas, a 22 mm do centro'),
        ('Bateria', 'por BAIXO, no centro do X, com velcro (desliza para acertar o equilíbrio)'),
        ('Travessas (2)', 'palito de 112 mm por BAIXO dos braços, a 50 mm do centro (frente e trás)'),
        ('Sonar da FRENTE', 'colado na frente da travessa da frente, olhando para o nariz'),
        ('Sonar de BAIXO', 'colado embaixo da travessa de trás, olhando para o chão'),
        ('Hélices 80 mm', 'nunca passam por cima do disco de cobre (Ø97); nos cantos da placa podem'),
    ]
    y = 252
    for n, (t, s_) in enumerate(legenda, 1):
        marcador(c, 44, y + 3, n)
        txt(c, 58, y, t, 8.8, 'SB')
        txt(c, 150, y, s_, 8.6)
        y -= 14.5
    y -= 4
    txt(c, 36, y, 'Medidas que não podem mudar:', 9.5, 'SB', VERDE)
    y -= 13
    for m, s_ in [('92 mm', 'do centro do drone ao centro de CADA motor (de motor a motor na diagonal: 184 mm)'),
                  ('90°', 'entre as duas vigas: um X quadrado'),
                  ('Equilíbrio', 'levante pelas pontas de 2 braços opostos (e dos outros 2): não pode tombar')]:
        txt(c, 44, y, m, 8.6, 'SB')
        txt(c, 110, y, s_, 8.6)
        y -= 12.5
    rodape(c, 1)


# ---------------------------------------------------------------- pagina dos sensores
SENSORES = [
    dict(nome='SONAR DE BAIXO', cor=HexColor('#1f6fd1'), olha='olha para o CHÃO',
         onde='Embaixo da travessa de TRÁS (a 5 cm do centro, para trás), no meio da largura.',
         prende='Cola quente: a plaquinha azul encostada por baixo da travessa, os 2 "olhos" virados para o chão.',
         fios='Vcc J2-6 · Gnd J2-1 · Trig J2-3 · Echo J2-2',
         dica='Nada pode ficar na frente dos olhos: nem bateria, nem fio pendurado, nem pé.',
         topo=(0, -52, 45, 20), lado='baixo'),
    dict(nome='SONAR DA FRENTE', cor=HexColor('#e67e22'), olha='olha para a FRENTE (nariz)',
         onde='Na frente da travessa da FRENTE (a 5 cm do centro, para a frente), no meio da largura.',
         prende='Cola quente: plaquinha em pé, colada na face da frente da travessa, olhos para o nariz.',
         fios='Vcc VOUT+ do MT3608 · Gnd J3-4 (ou VOUT-) · Trig J2-5 · Echo J2-4',
         dica='Fica ABAIXO da placa: a placa não pode tapar os olhos. Reto, sem inclinar para cima ou para baixo.',
         topo=(0, 57, 45, 8), lado='frente'),
    dict(nome='GIROSCÓPIO BMI160 e BARÔMETRO BMP280', cor=HexColor('#8e44ad'), olha='já vêm soldados na placa',
         onde='JÁ ESTÃO NA PLACA, soldados embaixo do ESP32. Não precisa fazer nada.',
         prende='Só confira: a placa vai com o MT3608 para a FRENTE e o ESP32 bem no centro do X.',
         fios='Já ligados pelas trilhas (BMI160 no IO16/IO18, BMP280 no IO21/IO22).',
         dica='Por isso a placa tem de ficar no CENTRO e reta: o giroscópio mede a inclinação do drone todo.',
         topo=None, lado='placa'),
    dict(nome='IR ESQUERDO e DIREITO (FC-51)', cor=HexColor('#7f8c8d'), olha='olhariam para os LADOS',
         onde='DESLIGADOS no firmware por enquanto: não monte. Quando tiver os FC-51: um de cada lado, no meio.',
         prende='Cola quente embaixo da beira da placa (esquerda e direita), LEDs para fora. Fita isolante antes da cola.',
         fios='Ver ligacao_sensores.pdf (IR esquerdo no J3, IR direito no J3 + J4).',
         dica='O sensor de domo branco (PIR) não serve. Com os FC-51, troque TEM_IR para 1 e grave de novo.',
         topo=None, lado='ir'),
]


def mini_topo(c, cx, cy, k, destaque):
    """Vista de cima pequena: o frame em cinza e so o sensor em cor."""
    pl = Planta(c, cx, cy, k)
    cinza1, cinza2 = HexColor('#d5d5d5'), HexColor('#b0b0b0')
    pl.retangulo_girado(0, 0, VIGA, PAL_L, -45, cinza1, cinza2, 0.5)
    pl.retangulo_girado(0, 0, VIGA, PAL_L, 45, cinza1, cinza2, 0.5)
    pl.retangulo_girado(0, -50, 112, PAL_L, 0, cinza1, cinza2, 0.5)
    pl.retangulo_girado(0, 50, 112, PAL_L, 0, cinza1, cinza2, 0.5)
    for _, sx, sy, _, _ in MOTORES:
        pl.circulo(sx * R_MOTOR * c45, sy * R_MOTOR * c45, 5, cinza2, cinza1, 0.6)
    pl.retangulo_girado(0, 0, PLACA_LADO, PLACA_LADO, 0, Color(0.85, 0.83, 0.65, alpha=0.5), cinza2, 0.6)
    pl.retangulo_girado(0, 1, 55, 28, 0, Color(0.3, 0.3, 0.3, alpha=0.35), cinza2, 0.5)
    pl.retangulo_girado(0, 33, 36, 12, 0, Color(0.3, 0.3, 0.5, alpha=0.35), cinza2, 0.5)
    cor = destaque['cor']
    if destaque['lado'] in ('baixo', 'frente'):
        x, y, w_, h_ = destaque['topo']
        pl.retangulo_girado(x, y, w_, h_, 0, cor, black, 1.0, (3, 2) if destaque['lado'] == 'baixo' else None)
        for xx in (-11, 11):
            pl.circulo(xx, y + (5 if destaque['lado'] == 'frente' else 0), 6 if destaque['lado'] == 'frente' else 7,
                       black, HexColor('#dddddd'), 0.8)
    elif destaque['lado'] == 'placa':
        pl.retangulo_girado(7.5, -3, 13, 18, 0, cor, black, 1.0)
        pl.retangulo_girado(-12.5, -3, 11.5, 15, 0, HexColor('#b07cc6'), black, 1.0)
    else:
        for sx in (-1, 1):
            pl.retangulo_girado(sx * 52, 0, 8, 32, 0, cor, black, 1.0, (3, 2))
            x0, y0 = pl.p(sx * 58, 0)
            seta_simples(c, x0, y0, x0 + sx * 16, y0, cor)
    # frente (ao lado do desenho, para nao bater no titulo da faixa)
    x0, y0 = pl.p(-84, -14)
    seta_simples(c, x0, y0, x0, y0 + 26, VERDE)
    txt(c, x0, y0 - 9, 'FRENTE', 6.5, 'SB', VERDE, 'c')


def seta_simples(c, x0, y0, x1, y1, cor, lw=2.2):
    c.setStrokeColor(cor)
    c.setFillColor(cor)
    c.setLineWidth(lw)
    c.line(x0, y0, x1, y1)
    a = math.atan2(y1 - y0, x1 - x0)
    pth = c.beginPath()
    pth.moveTo(x1 + 2 * math.cos(a), y1 + 2 * math.sin(a))
    pth.lineTo(x1 - 7 * math.cos(a - 0.45), y1 - 7 * math.sin(a - 0.45))
    pth.lineTo(x1 - 7 * math.cos(a + 0.45), y1 - 7 * math.sin(a + 0.45))
    pth.close()
    c.drawPath(pth, stroke=0, fill=1)


def mini_lado(c, x0, y0, k, destaque):
    """Vista de lado pequena (tras a esquerda, frente a direita) com o sensor e para onde ele olha."""
    def P(x, z):
        return x0 + (x + 95) * k, y0 + z * k
    cinza1, cinza2 = HexColor('#d5d5d5'), HexColor('#a8a8a8')
    def ret(xa, xb, za, zb, fill, stroke=cinza2, lw=0.5, dash=None):
        c.setFillColor(fill)
        c.setStrokeColor(stroke)
        c.setLineWidth(lw)
        if dash:
            c.setDash(*dash)
        (ax, ay), (bx, by) = P(xa, za), P(xb, zb)
        c.rect(ax, ay, bx - ax, by - ay, stroke=1, fill=1)
        c.setDash()
    c.setStrokeColor(HexColor('#888888'))
    c.setLineWidth(1)
    c.line(*P(-95, 0), *P(95, 0))
    for sx in (-1, 1):
        ret(sx * 60 - 2, sx * 60 + 2, 0, 57, cinza1)
        ret(sx * 65 - 5, sx * 65 + 5, 40, 60, cinza1)
    ret(-61.5, 61.5, 35, 43, cinza1)
    ret(-50, 50, 49, 50.6, HexColor('#e2dfb8'))
    ret(-27, 27, 50.6, 66, HexColor('#c8c8c8'))
    ret(-20, 20, 27, 35, HexColor('#efc9c4'))
    ret(-60, -40, 33, 35, cinza1)
    ret(40, 60, 33, 35, cinza1)
    txt(c, P(-80, 0)[0], P(0, 0)[1] - 9, 'trás', 6.5, 'S', CINZA, 'c')
    txt(c, P(80, 0)[0], P(0, 0)[1] - 9, 'frente', 6.5, 'SB', VERDE, 'c')
    cor = destaque['cor']
    lado = destaque['lado']
    if lado == 'baixo':
        ret(-61, -39, 19, 33, cor, black, 1.0)
        c.setFillColor(Color(cor.red, cor.green, cor.blue, alpha=0.18))
        pth = c.beginPath()
        pth.moveTo(*P(-55, 19)); pth.lineTo(*P(-64, 0)); pth.lineTo(*P(-36, 0)); pth.lineTo(*P(-45, 19)); pth.close()
        c.drawPath(pth, stroke=0, fill=1)
        seta_simples(c, P(-50, 18)[0], P(-50, 18)[1], P(-50, 4)[0], P(-50, 4)[1], cor)
    elif lado == 'frente':
        ret(52, 58, 15, 35, cor, black, 1.0)
        c.setFillColor(Color(cor.red, cor.green, cor.blue, alpha=0.18))
        pth = c.beginPath()
        pth.moveTo(*P(58, 30)); pth.lineTo(*P(95, 40)); pth.lineTo(*P(95, 10)); pth.lineTo(*P(58, 20)); pth.close()
        c.drawPath(pth, stroke=0, fill=1)
        seta_simples(c, P(59, 25)[0], P(59, 25)[1], P(85, 25)[0], P(85, 25)[1], cor)
    elif lado == 'placa':
        ret(-12, 12, 50.6, 54, cor, black, 1.0)
        txt(c, P(0, 70)[0], P(0, 70)[1], 'embaixo do ESP32', 6.5, 'SB', cor, 'c')
    else:
        txt(c, P(0, 20)[0], P(0, 20)[1], '(nos lados: ver a vista de cima)', 6.5, 'S', CINZA, 'c')


def pagina_sensores(c):
    titulo(c, 'Onde fica cada sensor', 'Cinza = o drone. Em cor = o sensor. A seta mostra para onde ele "olha".')
    y = H - 82
    alt = 172
    for i, sen in enumerate(SENSORES):
        topo = y - alt
        cor = sen['cor']
        c.setStrokeColor(cor)
        c.setLineWidth(1.6)
        c.roundRect(30, topo + 4, W - 60, alt - 8, 6, stroke=1, fill=0)
        c.setFillColor(cor)
        c.roundRect(30, y - 26, W - 60, 22, 6, stroke=0, fill=1)
        c.rect(30, y - 26, W - 60, 10, stroke=0, fill=1)
        txt(c, 42, y - 19, f'{i + 1}.  {sen["nome"]}', 11.5, 'SB', white)
        txt(c, W - 42, y - 19, sen['olha'], 10, 'SB', white, 'r')
        mini_topo(c, 100, topo + 80, 0.27, sen)
        txt(c, 100, topo + 11, 'vista de cima', 7, 'S', CINZA, 'c')
        mini_lado(c, 168, topo + 42, 0.74, sen)
        txt(c, 168 + 95 * 0.74, topo + 11, 'vista de lado', 7, 'S', CINZA, 'c')
        xt, lt = 332, W - 332 - 40
        yy = y - 44
        for rot, campo in (('Onde', 'onde'), ('Como prender', 'prende'), ('Fios', 'fios'), ('Atenção', 'dica')):
            txt(c, xt, yy, rot, 8.2, 'SB', cor)
            yy = paragrafo(c, xt, yy - 10, sen[campo], lt, 8.2, entre=10) - 4
        y -= alt + 2
    rodape(c, 2)


def pagina_lado(c):
    titulo(c, 'Vista de lado: as alturas', 'Do chão para cima, em mm. É isso que garante hélice livre e sonar no lugar.')
    x0, y0 = 36, 560
    k = 0.64 * MM                                   # escala ~0,6
    def P(x, z):
        return x0 + (x + 100) * k, y0 + z * k
    c.setStrokeColor(CINZA)
    c.setLineWidth(1.2)
    c.line(*P(-110, 0), *P(110, 0))
    txt(c, P(-110, 0)[0], P(-110, 0)[1] - 12, 'chão', 8, 'S', CINZA)
    def ret(xa, xb, za, zb, fill, stroke=BORDA, dash=None):
        c.setFillColor(fill)
        c.setStrokeColor(stroke)
        c.setLineWidth(0.8)
        if dash:
            c.setDash(*dash)
        (ax, ay), (bx, by) = P(xa, za), P(xb, zb)
        c.rect(ax, ay, bx - ax, by - ay, stroke=1, fill=1)
        c.setDash()
    # visto de lado (de quem olha o lado direito): braço FR na frente, RR atrás -> x = -y do drone
    xm = R_MOTOR * c45
    for s in (-1, 1):
        xp = s * (R_PONTA - 2) * c45
        ret(xp - 2, xp + 2, 0, Z['poste_topo'], MADEIRA2)                    # poste/pe
        ret(s * xm - 5, s * xm + 5, Z['motor_base'], Z['motor_topo'], HexColor('#bbbbbb'), black)  # motor
        ret(s * xm - 0.5, s * xm + 0.5, Z['motor_topo'], Z['helice'], black, black)              # eixo
        c.setStrokeColor(AZUL)
        c.setLineWidth(2)
        c.line(*P(s * xm - 37.5, Z['helice']), *P(s * xm + 37.5, Z['helice']))                  # helice
    ret(-(R_PONTA) * c45, R_PONTA * c45, Z['viga1'], Z['viga2'], MADEIRA)                         # viga de baixo
    ret(-(R_PONTA) * c45, R_PONTA * c45, Z['viga2'], Z['topo_viga'], HexColor('#f0d6a4'))         # viga de cima
    for xx in (-15.6, 15.6):
        ret(xx - 4, xx + 4, Z['topo_viga'], Z['placa'], HexColor('#eeeeee'), CINZA)               # calcos
    ret(-50, 50, Z['placa'], Z['placa_topo'], PLACA, HexColor('#8a8440'))                         # placa
    ret(-27.5, 27.5, Z['placa_topo'], Z['comp'], HexColor('#333333'), black)                       # ESP32 + barras
    ret(-20, 20, 27, 35, Color(0.85, 0.3, 0.25, alpha=0.5), VERM)                                  # bateria
    ret(-60, -40, 33, 35, MADEIRA2)                                                                 # travessa tras
    ret(-61, -39, 19, 33, Color(0.12, 0.3, 0.6, alpha=0.5), AZUL)                                   # sonar baixo
    ret(40, 60, 33, 35, MADEIRA2)                                                                   # travessa frente
    ret(52, 58, 15, 35, Color(0.12, 0.3, 0.6, alpha=0.5), AZUL)                                     # sonar frente
    txt(c, P(-50, 0)[0], P(-50, 0)[1] - 12, 'TRÁS', 8, 'SB', CINZA, 'c')
    txt(c, P(50, 0)[0], P(50, 0)[1] - 12, 'FRENTE', 8, 'SB', VERDE, 'c')
    # cotas
    ocupado = []
    def cota(z, s, cor=black):
        xa = P(105, z)
        c.setStrokeColor(cor)
        c.setDash(1, 2)
        c.setLineWidth(0.5)
        c.line(P(-100, z)[0], xa[1], xa[0], xa[1])
        c.setDash()
        ty = xa[1] - 3
        while any(abs(ty - o) < 9 for o in ocupado):   # rotulos de alturas vizinhas nao se encavalam
            ty += 9
        ocupado.append(ty)
        c.line(xa[0], xa[1], xa[0] + 4, ty + 3)
        txt(c, xa[0] + 6, ty, s, 7.4, 'S', cor)
    cota(Z['comp'], f'{Z["comp"]}  topo do ESP32 (fora das hélices)')
    cota(Z['helice'], f'{Z["helice"]}  hélices (12 mm acima da placa)', AZUL)
    cota(Z['placa'], f'{Z["placa"]}  placa (sobre calço de espuma de 6 mm)')
    cota(Z['viga2'], f'{Z["viga1"]}-{Z["topo_viga"]}  as duas vigas (2 palitos cada)', BORDA)
    cota(27, '27  fundo da bateria', VERM)
    cota(19, '19  face do sonar de baixo (~2 cm do chão)', AZUL)

    y = 470
    txt(c, 36, y, 'Por que assim', 11, 'SB', VERDE)
    y -= 15
    for s in [
        'Os 4 postes vão do chão até 57 mm: são o pé e o suporte do motor ao mesmo tempo. Os 4 motores ficam na MESMA '
        'altura (topo a 60 mm), mesmo com uma viga 4 mm acima da outra.',
        'Hélice a 63 mm e placa a 50 mm: 12 mm de folga em cima dos cantos da placa. Os componentes altos (ESP32, MT3608, '
        'resistores) ficam dentro do disco de cobre, onde a hélice não chega.',
        'Bateria e sonar de baixo ficam entre o chão e as vigas, sem encostar no chão. O sonar enxerga o chão a ~2 cm '
        'quando pousado: o firmware conta com isso para desligar no pouso.',
        'Espuma (fita dupla face grossa) entre as vigas e a placa: segura e amortece a vibração que chega no BMI160.',
    ]:
        y = paragrafo(c, 36, y, s, W - 72, 9, marca='-') - 3
    rodape(c, 3)


def pagina_material(c):
    titulo(c, 'Material e cortes', 'Palito de picolé comum: 114 x 10 x 2 mm. Compre um pacote (vem 50 a 100).')
    y = H - 96
    txt(c, 36, y, 'Peças de palito', 11, 'SB', VERDE)
    y -= 6
    linhas = [
        ('2 vigas', '2 palitos inteiros + 2 pedaços de 60 mm cada', '4 + 2 = 6', 'ver o desenho abaixo'),
        ('4 postes', '2 pedaços de 57 mm colados (palito duplo)', '4', 'meio palito = 57 mm'),
        ('2 travessas', '1 palito inteiro (cortado em 112 mm)', '2', 'frente e trás, por baixo'),
        ('calços de 4 mm', 'pedacinhos de 10 mm, 2 colados (palito duplo)', '1', 'viga de baixo e travessas'),
        ('reforços', 'triângulos das sobras (54 mm)', 'sobras', 'nos cantos poste/viga'),
    ]
    xs = [36, 112, 330, 400]
    y -= 14
    for cab, x in zip(('Peça', 'Como é', 'Palitos', 'Obs.'), xs):
        txt(c, x, y, cab, 8.8, 'SB')
    for ln in linhas:
        y -= 15
        c.setStrokeColor(HexColor('#dddddd'))
        c.line(36, y + 11, W - 36, y + 11)
        for v, x in zip(ln, xs):
            txt(c, x, y, v, 8.8, 'SB' if x == 36 else 'S')
    y -= 14
    txt(c, 36, y, 'Total: ~13 palitos (compre 20, sempre quebra algum). Peso do frame: ~18 g (o impresso pesava 25 g).',
        8.8, 'SB', VERDE)

    # ---- desenho da viga em 2 camadas
    y -= 34
    txt(c, 36, y, 'A viga: 2 camadas com as emendas desencontradas (174 mm)', 11, 'SB', VERDE)
    y -= 22
    k = 2.55   # pt por mm
    x0 = 36 + 8
    def barra(xa, comp, yy, cor, rot):
        c.setFillColor(cor)
        c.setStrokeColor(BORDA)
        c.setLineWidth(0.8)
        c.rect(x0 + xa * k, yy, comp * k, 2 * k * 2.2, stroke=1, fill=1)
        txt(c, x0 + (xa + comp / 2) * k, yy + 3, rot, 7.6, 'SB', black, 'c')
    yc = y - 14
    barra(0, CORTE, yc, MADEIRA2, 'pedaço 60')
    barra(CORTE, PAL_C, yc, MADEIRA, 'palito inteiro 114')
    barra(0, PAL_C, yc - 2 * k * 2.2, MADEIRA, 'palito inteiro 114')
    barra(PAL_C, CORTE, yc - 2 * k * 2.2, MADEIRA2, 'pedaço 60')
    txt(c, x0 + VIGA * k + 8, yc + 3, 'camada de cima', 8, 'S', CINZA)
    txt(c, x0 + VIGA * k + 8, yc - 2 * k * 2.2 + 3, 'camada de baixo', 8, 'S', CINZA)
    yb = yc - 2 * k * 2.2 - 14
    c.setStrokeColor(black)
    c.setLineWidth(0.6)
    c.line(x0, yb, x0 + VIGA * k, yb)
    for xx in (0, CORTE, PAL_C, VIGA):
        c.line(x0 + xx * k, yb - 3, x0 + xx * k, yb + 3)
    txt(c, x0 + VIGA / 2 * k, yb - 12, '174 mm de ponta a ponta  -  emendas a 60 e a 114 mm, nunca uma em cima da outra',
        8, 'S', black, 'c')
    y = yb - 34
    y = paragrafo(c, 36, y, 'Cole as duas camadas inteiras uma na outra (cola de madeira ou epóxi em toda a face) e '
                  'deixe secar prensada entre dois livros. Assim a viga fica com 4 mm de espessura do começo ao fim: '
                  'dura o bastante para o braço não vibrar.', W - 72, 9)

    y -= 10
    txt(c, 36, y, 'Outras coisas', 11, 'SB', VERDE)
    y -= 15
    for m, s in [
        ('Cola', 'Cola de madeira (PVA) ou epóxi 5 min (tipo Araldite) nas vigas e postes. Massa epóxi (Durepoxi) '
                 'faz um bom filete no canto poste/viga. Cola quente só no que se tira depois: motor, sonar, fios.'),
        ('Fixação', '8 abraçadeiras de nylon finas (2,5 mm) para os motores; velcro para a bateria; fita dupla face '
                    'de espuma grossa (3 mm) para os calços da placa.'),
        ('Ferramentas', 'Estilete ou serrinha, lixa 120, régua de aço, esquadro (ou a quina de um livro), '
                        'prendedores de roupa para segurar enquanto seca, impressão do gabarito (página 6) a 100%.'),
        ('Hélices', '80 mm, furo de 1 mm: 2 CW + 2 CCW. CW nos motores que giram horário, CCW nos anti-horário.'),
    ]:
        y = paragrafo(c, 36, y, s, W - 72, 9, marca=m) - 4
    rodape(c, 4)


def pagina_passos(c):
    titulo(c, 'Passo a passo', 'Faça na ordem. Espere a cola secar entre os passos 2, 3 e 4.')
    y = H - 96
    passos = [
        ('Imprima o gabarito', 'Página 6, em 100% (sem "ajustar à página"). Meça a régua de 100 mm. Cole o papel na mesa '
         'com fita e ponha um plástico (saco de mercado) por cima, para a cola não grudar.'),
        ('Faça as 2 vigas', 'Corte 4 pedaços de 60 mm. Para cada viga: palito inteiro + pedaço de 60 em cima, pedaço de '
         '60 + palito inteiro embaixo (página 4). Cole, alinhe com a régua e deixe secar prensada.'),
        ('Monte o X', 'Viga de BAIXO na diagonal FL-RR do gabarito, viga de CIMA na diagonal FR-RL, cruzando no centro. '
         'Confira 90° com o esquadro e que as 4 pontas caem nas marcas de 87 mm. Cole o cruzamento com bastante cola.'),
        ('Postes (motor + pé)', 'Cole 2 pedaços de 57 mm um no outro (4 postes). Cada poste fica EM PÉ na ponta de uma '
         'viga, com o pé no chão e a viga encostada nele: a face de baixo da viga de BAIXO a 35 mm do chão, a da viga de '
         'CIMA a 39 mm. Use um calço de 35 mm (caixa de fósforo, livros) para segurar a altura. Reforce o canto com um '
         'triângulo de sobra ou um filete de Durepoxi.'),
        ('Travessas', 'Um palito de 112 mm por BAIXO dos braços da frente (a 50 mm do centro) e outro por baixo dos de '
         'trás. Embaixo do braço da viga de CIMA vai o calço de 4 mm (2 pedacinhos de 10 mm), para a travessa ficar reta.'),
        ('Motores', 'Encoste o motor na face de FORA do poste, em pé, eixo para cima, com o topo a 60 mm do chão. Duas '
         'abraçadeiras em volta do motor e do poste, e um ponto de cola quente. FR e RL anti-horário; FL e RR horário '
         '(vistos de cima). Os fios correm por cima da viga até a placa, presos com fita.'),
        ('Placa', '4 calços de espuma de 6 mm sobre as vigas, a ~22 mm do centro (marcados no gabarito). Na viga de '
         'BAIXO, que está 4 mm mais baixa, ponha um palito duplo de 10 mm embaixo da espuma. Placa por cima com o MT3608 '
         'para a FRENTE e o ESP32 no centro. Nada da parte de baixo da placa pode encostar nas vigas.'),
        ('Bateria e sonares', 'Bateria embaixo do cruzamento, com velcro (fio para trás). Sonar de BAIXO colado (cola '
         'quente) embaixo da travessa de trás, olhando o chão. Sonar da FRENTE colado na frente da travessa da frente, '
         'olhando para o nariz. Ligação dos fios: kicad/saidas/ligacao_sensores.pdf.'),
        ('Conferir', 'Gire cada hélice com o dedo: não pode tocar em nada. Pese (até ~130 g). Levante pelas pontas de 2 '
         'braços opostos (e depois dos outros 2): o drone não pode tombar. Se tombar, escorregue a bateria no velcro.'),
    ]
    for i, (t, s) in enumerate(passos, 1):
        c.setFillColor(VERDE)
        c.circle(46, y + 3, 9, stroke=0, fill=1)
        txt(c, 46, y, str(i), 10, 'SB', white, 'c')
        txt(c, 62, y, t, 10.5, 'SB')
        y = paragrafo(c, 62, y - 14, s, W - 62 - 36, 9) - 8
    c.setStrokeColor(VERM)
    c.setLineWidth(1.2)
    c.roundRect(36, y - 52, W - 72, 52, 5, stroke=1, fill=0)
    paragrafo(c, 48, y - 16, 'Hélice só depois de testar os motores sem ela (fase 6 do plano de montagem). Primeiro '
              'voo amarrado (fase 9). Se o drone ficar acima de 135 g, fale comigo antes de voar.', W - 96, 9.2,
              font='SB', cor=VERM)
    rodape(c, 5)


def pagina_gabarito(c):
    titulo(c, 'Gabarito em tamanho real (1:1)', 'Imprima em 100%. A régua tem de medir 100 mm. Monte o X por cima.')
    pl = Planta(c, W / 2, H / 2 - 30, 1.0)
    P = pl.p
    # helices (so o contorno, para conferir a folga)
    for nome, sx, sy, giro, _ in MOTORES:
        mx, my = sx * R_MOTOR * c45, sy * R_MOTOR * c45
        pl.circulo(mx, my, HELICE / 2, HexColor('#9bb7d4'), None, 0.5, (3, 3))
    pl.retangulo_girado(0, 0, PLACA_LADO, PLACA_LADO, 0, None, HexColor('#b5ae5a'), 0.6, (4, 3))
    pl.circulo(0, 0, DISCO / 2, HexColor('#b5ae5a'), None, 0.5, (2, 2))
    pl.retangulo_girado(0, -50, 112, PAL_L, 0, None, BORDA, 0.6, (2, 2))
    pl.retangulo_girado(0, 50, 112, PAL_L, 0, None, BORDA, 0.6, (2, 2))
    for sinal, nome in ((-1, 'viga de BAIXO (FL-RR)'), (+1, 'viga de CIMA (FR-RL)')):
        ang = 45 if sinal > 0 else -45
        pl.retangulo_girado(0, 0, VIGA, PAL_L, ang, None, BORDA, 1.1)
    for nome, sx, sy, giro, _ in MOTORES:
        pl.poste(sx, sy)
        mx, my = sx * R_MOTOR * c45, sy * R_MOTOR * c45
        pl.circulo(mx, my, 5, black, None, 1.0)
        c.setStrokeColor(black)
        c.setLineWidth(0.4)
        x, y = P(mx, my)
        c.line(x - 7, y, x + 7, y)
        c.line(x, y - 7, x, y + 7)
        tx, ty = P(mx + sx * 10, my + sy * 12)
        txt(c, tx, ty, f'{nome} {giro}', 8, 'SB', VERM if giro == 'horário' else VERDE, 'l' if sx > 0 else 'r')
        # marca dos 87 mm (ponta da viga)
    for xx, yy in ((15.6, 15.6), (-15.6, 15.6), (15.6, -15.6), (-15.6, -15.6)):
        pl.retangulo_girado(xx, yy, 8, 8, 0, None, CINZA, 0.6)
    cx, cy = P(0, 0)
    c.setStrokeColor(black)
    c.setLineWidth(0.5)
    c.line(cx - 6, cy, cx + 6, cy)
    c.line(cx, cy - 6, cx, cy + 6)
    txt(c, *P(0, 114), 'FRENTE', 10, 'SB', VERDE, 'c')
    txt(c, *P(-60, 63), 'viga de BAIXO', 7.5, 'S', BORDA, 'c')
    txt(c, *P(60, 70), 'viga de CIMA', 7.5, 'S', BORDA, 'c')
    txt(c, *P(0, -57.5), 'travessa de trás (por baixo)', 7, 'S', BORDA, 'c')
    txt(c, *P(0, 42), 'travessa da frente (por baixo)', 7, 'S', BORDA, 'c')
    txt(c, *P(0, -3), 'centro', 7, 'S', CINZA, 'c')
    txt(c, *P(26, 22), 'calço', 7, 'S', CINZA, 'l')
    txt(c, *P(0, 26), 'contorno da placa e disco de cobre (tracejado)', 6.5, 'S', HexColor('#8a8440'), 'c')
    # regua de 100 mm
    rx, ry = W / 2 - 50 * MM, 60
    c.setStrokeColor(black)
    c.setLineWidth(1)
    c.line(rx, ry, rx + 100 * MM, ry)
    for i in range(11):
        h = 8 if i % 5 == 0 else 5
        c.line(rx + i * 10 * MM, ry, rx + i * 10 * MM, ry + h)
    txt(c, W / 2, ry - 12, 'RÉGUA: tem de medir 100 mm. Se não medir, a impressão está fora de escala.', 8, 'SB', black, 'c')
    rodape(c, 6)


def main():
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    c = canvas.Canvas(SAIDA, pagesize=A4)
    c.setTitle('VS-1 - frame de palito de picole')
    c.setAuthor('VoaSul')
    for f in (pagina_onde_fica, pagina_sensores, pagina_lado, pagina_material, pagina_passos, pagina_gabarito):
        f(c)
        c.showPage()
    c.save()
    print('salvo:', SAIDA)


if __name__ == '__main__':
    main()
