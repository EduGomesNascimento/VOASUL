#!/usr/bin/env python3
"""
Manual do drone VS-1 "estilo antigo": esquemario de servico dos anos 80, batido a maquina.

    pip install reportlab pymupdf pillow cairosvg
    python3 manual_antigo.py        # -> MANUAL_VS1_ESQUEMARIO.pdf (nesta pasta)

As folhas de esquema e da placa entram como desenho VETORIAL (copiadas de
../esquema.pdf e ../../kicad/saidas/), entao continuam nitidas no zoom e na impressao.
Rode depois de `python3 ../esquema.py` sempre que o esquema mudar.

Fontes (pasta fontes/, licencas junto): Special Elite (maquina de escrever, Apache 2.0),
Courier Prime e Old Standard TT (OFL).
"""
import io
import math
import os
import json
import random
import re
import sys

import fitz
from PIL import Image, ImageDraw, ImageOps
from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

AQUI = os.path.dirname(os.path.abspath(__file__))
DRONE = os.path.abspath(os.path.join(AQUI, '..', '..'))
SITE = os.path.abspath(os.path.join(DRONE, '..'))
SAIDA = os.path.join(AQUI, 'MANUAL_VS1_USO_E_SERVICO.pdf')
ESQUEMA_PDF = os.path.join(DRONE, 'docs', 'esquema.pdf')
COMPONENTES_PDF = os.path.join(DRONE, 'kicad', 'saidas', 'componentes_pagina.pdf')
COBRE_PDF = os.path.join(DRONE, 'kicad', 'saidas', 'transferencia_B_Cu.pdf')
FOTO_3D = os.path.join(DRONE, 'kicad', 'saidas', 'drone3d_iso.png')
FOTO_REAL = os.path.join(DRONE, 'docs', 'fotos', 'vs1_prototipo_dez2026.jpg')
LOGO_SVG = os.path.join(SITE, 'assets', 'img', 'logo-voasul-branco.svg')

W, H = landscape(A4)
F = os.path.join(AQUI, 'fontes')
pdfmetrics.registerFont(TTFont('Maquina', os.path.join(F, 'SpecialElite-Regular.ttf')))
pdfmetrics.registerFont(TTFont('Tipo', os.path.join(F, 'CourierPrime-Regular.ttf')))
pdfmetrics.registerFont(TTFont('TipoN', os.path.join(F, 'CourierPrime-Bold.ttf')))
pdfmetrics.registerFont(TTFont('Serifa', os.path.join(F, 'OldStandard-Regular.ttf')))
pdfmetrics.registerFont(TTFont('SerifaN', os.path.join(F, 'OldStandard-Bold.ttf')))
pdfmetrics.registerFont(TTFont('Grotesca', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'))

PAPEL = Color(0.955, 0.935, 0.875)
TINTA = Color(0.13, 0.12, 0.11)
CIANO = Color(0.47, 0.78, 0.80)
CARIMBO = Color(0.72, 0.16, 0.14)

ML, MR, MT, MB = 62, 42, 46, 44          # margens (a esquerda leva os furos)
rnd = random.Random(1985)
INSERCOES = []                            # (pagina, pdf, pagina_pdf, retangulo, recorte)
PAGINAS = []                              # titulos para o indice
ROTULOS = []                              # encarte: numero impresso de cada pagina (70-A...)

# =============================================================== idiomas
# O texto do manual e escrito em portugues aqui mesmo; as outras linguas saem de
# traducoes/<lingua>.json ({texto em portugues: traducao}). Texto sem traducao sai em
# portugues e e listado no fim (python3 manual_antigo.py --faltando en).
# A listagem do programa (parte III) nao e traduzida: e o codigo-fonte como esta.
LANG = 'pt'
TR = {}
TR_VALORES = set()
FALTA = set()
COLETA = None
IDIOMAS = {
    'pt': ('MANUAL_VS1_USO_E_SERVICO.pdf', 'VS-1 - Manual de Uso e Servico'),
    'en': ('MANUAL_VS1_USER_AND_SERVICE_EN.pdf', 'VS-1 - User and Service Manual'),
    'es': ('MANUAL_VS1_USO_Y_SERVICIO_ES.pdf', 'VS-1 - Manual de Uso y Servicio'),
}


def T(s):
    if not isinstance(s, str) or not any(ch.isalpha() for ch in s):
        return s
    if COLETA is not None and s not in COLETA:
        COLETA[s] = None
    if LANG == 'pt':
        return s
    t = TR.get(s)
    if t is None:
        m = re.match(r'(- |\d+\. )(.+)$', s, re.S)
        if m and m.group(2) in TR:
            return m.group(1) + TR[m.group(2)]
        resto = s.split('. ', 1)[1] if re.match(r'\d+\. ', s) else None
        if s not in TR_VALORES and resto not in TR_VALORES:
            FALTA.add(s)
        return s
    return t


# =============================================================== papel e maquina

def papel(c, furos=True, fundo=PAPEL):
    c.setFillColor(fundo)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    r = random.Random(len(PAGINAS) * 7 + 3)
    # (sem manchas de tempo: circulos com alpha muito baixo viram arcos pretos
    #  no leitor de PDF do iPhone)
    # pontinhos da fibra do papel
    for _ in range(700):
        g = r.uniform(0.35, 0.7)
        c.setFillColor(Color(g, g * 0.95, g * 0.85, alpha=r.uniform(0.08, 0.3)))
        c.circle(r.uniform(0, W), r.uniform(0, H), r.uniform(0.15, 0.55), stroke=0, fill=1)
    if furos:
        y = 26
        while y < H - 20:
            c.setFillColor(Color(0.78, 0.76, 0.72))
            c.circle(20, y, 5.2, stroke=0, fill=1)
            c.setFillColor(Color(0.99, 0.99, 0.98))
            c.circle(20.6, y - 0.4, 4.4, stroke=0, fill=1)
            y += 21.3


def maquina(c, x, y, s, size=10.5, fonte='Maquina', cor=TINTA, sobe=0.28, alinha='esq', trad=True):
    """Texto batido a maquina: cada tipo cai um pouco fora da linha e com tinta diferente."""
    if trad:
        s = T(s)
    if alinha != 'esq':
        w = pdfmetrics.stringWidth(s, fonte, size)
        x -= w if alinha == 'dir' else w / 2
    for ch in s:
        if ch != ' ':
            k = rnd.uniform(0.0, 0.22)
            c.setFillColor(Color(cor.red + k * 0.5, cor.green + k * 0.5, cor.blue + k * 0.45,
                                 alpha=rnd.uniform(0.82, 1.0)))
            c.setFont(fonte, size)
            c.drawString(x, y, ch)
        x += pdfmetrics.stringWidth(ch, fonte, size)
    return x


def quebra(s, largura, fonte, size):
    linhas = []
    for par in s.split('\n'):
        atual = ''
        for p in par.split(' '):
            t = (atual + ' ' + p) if atual else p
            if pdfmetrics.stringWidth(t, fonte, size) <= largura or not atual:
                atual = t
            else:
                linhas.append(atual)
                atual = p
        linhas.append(atual)
    return linhas


def texto(c, x, y, s, largura, size=10.5, entre=None, fonte='Maquina', recuo=0):
    entre = entre or size * 1.45
    for i, ln in enumerate(quebra(T(s), largura - recuo, fonte, size)):
        maquina(c, x + (recuo if i else 0), y, ln, size, fonte, trad=False)
        y -= entre
    return y


def sublinha(c, x0, x1, y, lw=0.7):
    c.setStrokeColor(TINTA)
    c.setLineWidth(lw)
    p = c.beginPath()
    p.moveTo(x0, y)
    xx = x0
    while xx < x1:
        xx = min(x1, xx + 18)
        p.lineTo(xx, y + rnd.uniform(-0.35, 0.35))
    c.drawPath(p, stroke=1, fill=0)


def titulo(c, x, y, s, size=11):
    x1 = maquina(c, x, y, s, size)
    sublinha(c, x, x1, y - 2.6)
    return y - size * 2.0


def carimbo(c, x, y, linhas, ang=12, size=13):
    c.saveState()
    c.translate(x, y)   # carimbo reto: ang fica so por compatibilidade
    linhas = [T(l) for l in linhas]
    w = max(pdfmetrics.stringWidth(l, 'Grotesca', size) for l in linhas) + 18
    h = len(linhas) * size * 1.25 + 10
    c.setStrokeColor(Color(CARIMBO.red, CARIMBO.green, CARIMBO.blue, alpha=0.75))
    c.setLineWidth(2.2)
    c.roundRect(-w / 2, -h / 2, w, h, 6, stroke=1, fill=0)
    c.setLineWidth(0.8)
    c.roundRect(-w / 2 + 3, -h / 2 + 3, w - 6, h - 6, 4, stroke=1, fill=0)
    for i, l in enumerate(linhas):
        c.setFillColor(Color(CARIMBO.red, CARIMBO.green, CARIMBO.blue, alpha=rnd.uniform(0.6, 0.8)))
        c.setFont('Grotesca', size)
        c.drawCentredString(0, h / 2 - 8 - size * (i + 0.85) * 1.2, l)
    c.restoreState()


def nova_pagina(c, titulo_indice=None, furos=True):
    if PAGINAS:
        c.showPage()
    PAGINAS.append(T(titulo_indice) if titulo_indice else None)
    papel(c, furos)
    n = len(PAGINAS)
    if ROTULOS:
        maquina(c, W / 2, 22, f'- {ROTULOS[n - 1]} -', 10, alinha='centro')
        maquina(c, ML, 22, 'VOASUL · VS-1 · MANUAL DE USO E SERVIÇO', 6.8, 'Tipo')
        maquina(c, W - MR, 22, 'ENCARTE: GRAMPEAR ENTRE AS PÁGS. 70 E 71', 6.8, 'Tipo', alinha='dir')
    elif n > 1:
        maquina(c, W / 2, 22, f'- {n} -', 10, alinha='centro')
        maquina(c, ML, 22, 'VOASUL · VS-1 · MANUAL DE USO E SERVIÇO', 6.8, 'Tipo')
        maquina(c, W - MR, 22, '2ª EDIÇÃO · DEZ 2026', 6.8, 'Tipo', alinha='dir')


# =============================================================== tabela "de tipografia"

def tabela(c, x, y, colunas, linhas, fs=8.2, fcab=7.4, pad=3.2, entre=None, cab_alt=17):
    """colunas = [(cabecalho, largura)]; celula com \\n ou texto longo quebra sozinha."""
    entre = entre or fs * 1.28
    larg = sum(w for _, w in colunas)
    c.setStrokeColor(TINTA)
    # cabecalho em serifa, caixa alta espacada (como nos impressos da epoca)
    alturas = []
    for row in linhas:
        n = max(len(quebra(T(str(cel)), w - 2 * pad, 'Tipo', fs)) for (_, w), cel in zip(colunas, row))
        alturas.append(n * entre + 2 * pad + 1)
    total = cab_alt + sum(alturas)
    c.setLineWidth(0.9)
    c.rect(x, y - total, larg, total, stroke=1, fill=0)
    xx = x
    for cab, w in colunas:
        c.setFillColor(TINTA)
        c.setFont('SerifaN', fcab)
        cab_u = T(cab).upper()
        tw = pdfmetrics.stringWidth(cab_u, 'SerifaN', fcab) + 0.6 * len(cab_u)
        cx = xx + (w - tw) / 2
        for ch in cab_u:
            c.drawString(cx, y - cab_alt / 2 - fcab / 3, ch)
            cx += pdfmetrics.stringWidth(ch, 'SerifaN', fcab) + 0.6
        xx += w
        if xx < x + larg - 1:
            c.setLineWidth(0.6)
            c.line(xx, y, xx, y - total)
    c.setLineWidth(0.9)
    c.line(x, y - cab_alt, x + larg, y - cab_alt)
    yy = y - cab_alt
    for row, h in zip(linhas, alturas):
        xx = x
        for (_, w), cel in zip(colunas, row):
            ly = yy - pad - fs
            for ln in quebra(T(str(cel)), w - 2 * pad, 'Tipo', fs):
                maquina(c, xx + pad, ly, ln, fs, 'Tipo', sobe=0.15, trad=False)
                ly -= entre
            xx += w
        yy -= h
        c.setLineWidth(0.45)
        c.line(x, yy, x + larg, yy)
    return y - total


# =============================================================== imagens

def meio_tom(caminho, largura_px=1500, celula=7, cor=(30, 28, 26), fundo=(244, 238, 223), contraste=1.25):
    """Foto em retícula de meio-tom, como num impresso offset barato."""
    im = Image.open(caminho).convert('L')
    im = ImageOps.autocontrast(im, cutoff=1)
    esc = largura_px / im.width
    im = im.resize((largura_px, int(im.height * esc)))
    pequeno = im.resize((im.width // celula, im.height // celula))
    out = Image.new('RGB', im.size, fundo)
    d = ImageDraw.Draw(out)
    px = pequeno.load()
    for j in range(pequeno.height):
        for i in range(pequeno.width):
            v = 1 - px[i, j] / 255.0
            v = min(1.0, max(0.0, (v - 0.04) * contraste))
            r = celula * 0.72 * math.sqrt(v)
            if r > 0.35:
                cx, cy = i * celula + celula / 2 + (celula / 2 if j % 2 else 0), j * celula + celula / 2
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cor)
    buf = io.BytesIO()
    out.save(buf, 'PNG')
    buf.seek(0)
    return ImageReader(buf), out.width, out.height


def logo_branco(altura_px=420):
    import cairosvg
    png = cairosvg.svg2png(url=LOGO_SVG, output_height=altura_px)
    return ImageReader(io.BytesIO(png))


def insere_pdf(c, src, pno, x, y, w, h, recorte=None, moldura=True):
    """Marca o lugar; o desenho vetorial e colado depois (pymupdf)."""
    INSERCOES.append((len(PAGINAS) - 1, src, pno, (x, y, w, h), recorte))
    if moldura:
        c.setStrokeColor(TINTA)
        c.setLineWidth(0.8)
        c.rect(x - 3, y - 3, w + 6, h + 6, stroke=1, fill=0)


# =============================================================== desenhos

def caixa(c, x, y, w, h, linhas, size=8.6, grossa=False):
    c.setStrokeColor(TINTA)
    c.setLineWidth(1.4 if grossa else 0.9)
    c.setFillColor(Color(1, 1, 1, alpha=0.35))
    c.rect(x, y, w, h, stroke=1, fill=1)
    n = len(linhas)
    for i, l in enumerate(linhas):
        f = 'TipoN' if i == 0 else 'Tipo'
        maquina(c, x + w / 2, y + h / 2 + (n - 1) * size * 0.62 - i * size * 1.25 - size * 0.3, l,
                size if i == 0 else size - 1, f, alinha='centro', sobe=0.12)


def seta(c, x0, y0, x1, y1, rotulo=None, lado=1, dupla=False, lw=1.0):
    c.setStrokeColor(TINTA)
    c.setFillColor(TINTA)
    c.setLineWidth(lw)
    c.line(x0, y0, x1, y1)
    a = math.atan2(y1 - y0, x1 - x0)

    def ponta(px, py, ang):
        p = c.beginPath()
        p.moveTo(px, py)
        p.lineTo(px - 7 * math.cos(ang - 0.35), py - 7 * math.sin(ang - 0.35))
        p.lineTo(px - 7 * math.cos(ang + 0.35), py - 7 * math.sin(ang + 0.35))
        p.close()
        c.drawPath(p, stroke=0, fill=1)
    ponta(x1, y1, a)
    if dupla:
        ponta(x0, y0, a + math.pi)
    if rotulo:
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        nx, ny = -math.sin(a) * 7 * lado, math.cos(a) * 7 * lado
        maquina(c, mx + nx, my + ny - 2.5, rotulo, 7.2, 'Tipo', alinha='centro', sobe=0.1)


def osciloscopio(c, x, y, w, h, n, titulo_, traco, legenda):
    """Quadrinho numerado com a forma de onda, como no rodape dos esquemas antigos."""
    c.setStrokeColor(TINTA)
    c.setLineWidth(0.9)
    c.rect(x, y, w, h, stroke=1, fill=0)
    gx, gy, gw, gh = x + 8, y + 26, w - 16, h - 52
    c.setLineWidth(0.25)
    c.setStrokeColor(Color(0.3, 0.3, 0.3, alpha=0.6))
    c.setDash(1, 2)
    for i in range(1, 10):
        c.line(gx + gw * i / 10, gy, gx + gw * i / 10, gy + gh)
    for j in range(1, 6):
        c.line(gx, gy + gh * j / 6, gx + gw, gy + gh * j / 6)
    c.setDash()
    c.setStrokeColor(TINTA)
    c.setLineWidth(0.6)
    c.rect(gx, gy, gw, gh, stroke=1, fill=0)
    pts = traco()
    c.setLineWidth(1.3)
    p = c.beginPath()
    for i, (u, v) in enumerate(pts):
        X, Y = gx + u * gw, gy + v * gh
        (p.moveTo if i == 0 else p.lineTo)(X, Y)
    c.drawPath(p, stroke=1, fill=0)
    c.circle(x + 11, y + h - 11, 7.5, stroke=1, fill=0)
    maquina(c, x + 11, y + h - 14, str(n), 8.5, 'TipoN', alinha='centro', sobe=0.05)
    maquina(c, x + 23, y + h - 14, titulo_, 7.6, 'TipoN', sobe=0.1)
    maquina(c, x + 8, y + 9, legenda, 6.9, 'Tipo', sobe=0.1)


def quadrada(duty, ciclos, alto=0.8, baixo=0.15):
    pts = []
    for k in range(ciclos):
        t0 = k / ciclos
        t1 = t0 + duty / ciclos
        pts += [(t0, baixo), (t0, alto), (t1, alto), (t1, baixo), ((k + 1) / ciclos, baixo)]
    return pts


# =============================================================== paginas

def capa(c):
    nova_pagina(c, None)
    # bloco ciano manchado
    c.setFillColor(CIANO)
    c.rect(0, H * 0.43, W, H * 0.57, stroke=0, fill=1)
    r = random.Random(7)
    for _ in range(2600):
        g = r.uniform(-1, 1)
        c.setFillColor(Color(0.47 + 0.12 * g, 0.78 + 0.08 * g, 0.80 + 0.07 * g, alpha=0.18))
        c.circle(r.uniform(0, W), r.uniform(H * 0.43, H), r.uniform(0.5, 3.5), stroke=0, fill=1)
    # foto do drone em meio-tom sobre o ciano
    img, iw, ih = meio_tom(FOTO_3D, 1300, 8, cor=(22, 60, 66), fundo=(255, 255, 255))
    c.saveState()
    p = c.beginPath()
    p.rect(30, H * 0.43, W * 0.5, H * 0.57)
    c.clipPath(p, stroke=0)
    # o branco do meio-tom vira "transparente" por mascara
    c.drawImage(img, 18, H * 0.43 - 30, width=W * 0.52, height=W * 0.52 * ih / iw, mask=[250, 255, 250, 255, 250, 255])
    c.restoreState()
    c.setFillColor(TINTA)
    c.setFont('SerifaN', 30)
    c.drawRightString(W - 64, H - 92, TR.get('CAPA1', 'MANUAL DE USO') if LANG != 'pt' else 'MANUAL DE USO')
    c.drawRightString(W - 64, H - 124, TR.get('CAPA2', 'E SERVIÇO') if LANG != 'pt' else 'E SERVIÇO')
    c.setFont('SerifaN', 21)
    c.drawRightString(W - 64, H - 152, T('QUADRICÓPTERO VS-1'))
    c.setFont('Serifa', 12)
    c.drawRightString(W - 64, H - 174, T('Uso, Esquemário, Especificações e Listagem do Programa'))
    # faixa preta com a marca
    c.setFillColor(Color(0.06, 0.06, 0.06))
    c.rect(W * 0.40, H * 0.255, W * 0.60, H * 0.21, stroke=0, fill=1)
    c.drawImage(logo_branco(), W * 0.47, H * 0.315, height=H * 0.13, width=H * 0.13 * 901 / 354, mask='auto')
    c.setFillColor(Color(0.95, 0.95, 0.95))
    c.setFont('Grotesca', 13)
    c.drawRightString(W - 40, H * 0.272, T('Departamento Técnico Nacional'))
    c.setFillColor(TINTA)
    c.setFont('Grotesca', 12)
    c.drawRightString(W - 40, H * 0.205, T('Seção de Treinamento e'))
    c.drawRightString(W - 40, H * 0.175, T('Literatura Técnica'))
    c.setFont('Tipo', 8)
    c.drawString(64, 52, T('ESP32 . BMI160 . BMP280 . HC-SR04 x2 . FC-51 x2 . PMW3901 (opc.) . ESP-NOW'))
    c.drawString(64, 40, T('Esquema rev. B  .  Firmware de 01/12/2026  .  2a edicao: uso + servico + listagem'))


def expediente(c):
    nova_pagina(c, None)
    y = H - 80
    for l in ['PROIBIDA A REPRODUÇÃO TOTAL OU PARCIAL SEM', 'PRÉVIA AUTORIZAÇÃO, POR ESCRITO, DA VOASUL,',
              'DEPARTAMENTO TÉCNICO, SETOR DE LITERATURA', 'TÉCNICA.']:
        maquina(c, W * 0.30, y, l, 9.5, 'Tipo')
        y -= 14
    y = 150
    for l in ['VOASUL', 'DEPARTAMENTO TÉCNICO', 'SETOR DE LITERATURA TÉCNICA', 'voasul.com.br']:
        maquina(c, W * 0.30, y, l, 9.5, 'Tipo')
        y -= 14
    y = 150
    for l in ['2a EDIÇÃO', '1a IMPRESSÃO', 'DEZEMBRO - 2026', '(esquema rev. B)']:
        maquina(c, W * 0.66, y, l, 9.5, 'Tipo')
        y -= 14


def apresentacao(c):
    nova_pagina(c, 'Notas e apresentação')
    x, lar = ML + 20, W - ML - MR - 40
    y = titulo(c, x, H - MT - 10, 'NOTAS SOBRE O QUADRICÓPTERO VS-1 DA VOASUL', 10.5)
    y = texto(c, x, y, 'O VS-1 é um quadricóptero micro, de montagem caseira, com placa de face única, '
              'controladora ESP32 e pilotagem pelo celular. O código do modelo é formado por letras e '
              'algarismos, como nos exemplos abaixo:', lar, 9.6)
    y -= 4
    for l in ['A primeira letra (V) indica a marca VoaSul.',
              'A segunda letra (S) indica a categoria do aparelho: sistema de voo.',
              'O algarismo (1) indica a primeira versão da placa, de face única e Ø 97 mm.',
              'O prefixo VS1: é o mesmo que viaja em cada pacote de rádio (ver Protocolo de comunicação).']:
        y = texto(c, x + 10, y, l, lar - 10, 9.6)
    y -= 8
    y = titulo(c, x, y, 'APRESENTAÇÃO:', 10.5)
    y = texto(c, x, y, 'Este manual tem três partes. A PARTE I, de USO, é para quem vai pilotar: gravar, '
              'ligar, a tela do celular, o teste dos motores, a segurança automática e a bateria. A PARTE '
              'II, de SERVIÇO, é para o técnico: características, diagrama esquemático, guia da placa, '
              'formas de onda, peças e substitutos, montagem em fases, defeitos, todos os parâmetros do '
              'firmware e o protocolo de rádio. A PARTE III é a listagem completa do programa. Tudo '
              'confere com o firmware de 01/12/2026, que passou por 720 ensaios de voo simulado sem '
              'nenhuma falha.', lar, 9.6)
    y -= 4
    y = texto(c, x, y, 'O seu manuseio é bastante simples:-', lar, 9.6)
    for l in ['1o) Identificar a peça ou o sintoma (pelo índice, na página seguinte).',
              '2o) Na tabela de equivalência, localizar a referência (por exemplo, Q2, R13, J4) e o '
              'substituto aceito.',
              '3o) Os esquemas são divididos por bloco: potência, controle e sensores. Localizado o '
              'bloco, fica fácil encontrar o ponto de medida e a tensão esperada (Formas de onda).']:
        y = texto(c, x + 10, y, l, lar - 10, 9.6, recuo=26)
    y -= 4
    y = texto(c, x, y, 'Com mais este trabalho esperamos ir de encontro aos nossos montadores, bem como '
              'aos estudantes e técnicos em geral, procurando facilitar seu trabalho na montagem e na '
              'assistência técnica dos aparelhos de nossa fabricação.', lar, 9.6)
    y -= 6
    maquina(c, x, y, 'Sem mais,', 9.6)
    maquina(c, W - MR - 150, y - 26, 'Atenciosamente', 9.6, alinha='centro')
    maquina(c, W - MR - 150, y - 50, 'VOASUL - DEPARTAMENTO TÉCNICO', 9.6, alinha='centro')


INDICE = []   # preenchido no fim (titulo, pagina)


def indice_placeholder(c):
    nova_pagina(c, None)
    return len(PAGINAS) - 1


def indice_desenha(doc, pagina_idx):
    """O indice e escrito por ultimo, direto no PDF, quando ja se sabe a pagina de cada item."""
    pg = doc[pagina_idx]
    itens = [(t, i + 1) for i, t in enumerate(PAGINAS) if t]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    y0 = titulo(c, ML + 20, H - MT - 10, 'ÍNDICE', 12) - 4
    porcol = (len(itens) + 1) // 2
    lar = (W - ML - MR - 80) / 2
    fs, entre = 8.8, min(19, (y0 - MB - 10) / porcol)
    for k, (t, n) in enumerate(itens):
        col, row = divmod(k, porcol)
        x, y = ML + 20 + col * (lar + 40), y0 - row * entre
        parte_ = t.startswith(T('PARTE'))
        fonte = 'TipoN' if parte_ else 'Maquina'
        x1 = maquina(c, x, y, t.upper() if parte_ else t, fs, fonte)
        num = f'{n:>2}'
        wn = pdfmetrics.stringWidth(num, 'Maquina', fs)
        pontos = ''
        while pdfmetrics.stringWidth(pontos + ' .', 'Maquina', fs) < (x + lar - wn - 8) - x1 - 6:
            pontos += ' .'
        maquina(c, x1 + 4, y, pontos, fs, cor=Color(0.35, 0.33, 0.3))
        maquina(c, x + lar, y, num, fs, alinha='dir')
    carimbo(c, W - 170, 110, ['DEPTO. TÉCNICO', 'CONFERIDO', '01 DEZ 2026'], ang=-9, size=11)
    c.save()
    buf.seek(0)
    src = fitz.open('pdf', buf.read())
    pg.show_pdf_page(pg.rect, src, 0)


def caracteristicas(c):
    nova_pagina(c, 'Características técnicas')
    y = titulo(c, ML, H - MT, 'CARACTERÍSTICAS TÉCNICAS', 11)
    linhas = [
        ('Tipo', 'Quadricóptero em X, micro, auto-nivelante (solta o manche e ele volta à horizontal)'),
        ('Controladora', 'ESP32 DevKitC 38 pinos (WROOM-32), 2 núcleos a 240 MHz'),
        ('Laço de controle', '400 Hz: filtro de Mahony + PID em cascata (ângulo -> velocidade angular)'),
        ('Atitude', 'BMI160: giroscópio 1000 graus/s, acelerômetro 8 g; I2C 0x69 em barramento próprio'),
        ('Altitude', 'HC-SR04 para baixo (até 3,5 m) + BMP280 (I2C 0x76) + aceleração vertical'),
        ('Obstáculos', 'HC-SR04 frontal (freia pela velocidade e para a ~0,5 m). IR laterais DESLIGADOS '
                        '(TEM_IR 0): só com 2 FC-51, o PIR de domo não serve'),
        ('Fluxo óptico', 'PMW3901 pela SPI, opcional: segura a posição de 8 cm a 2,5 m de altura'),
        ('Motores', '4 coreless 1020, MOSFET AO3400A, PWM de 20 kHz com 10 bits; hélice de 2 pás, 80 mm, furo 1 mm'),
        ('Alimentação', 'LiPo 1S 3,7 V 500 a 650 mAh, 70C ou mais (30C e 45C não aguentam o tranco dos motores), BT2.0 ou XT30; '
                         'step-up MT3608 ajustado em 5,0 V'),
        ('Rádio', 'ESP-NOW no canal 1 pela estação terra (ESP32-C3), duas rotas: normal e longo alcance '
                  '(LR 250 kbps), troca automática; 50 comandos/s, 10 telemetrias/s'),
        ('Pilotagem', 'Página no celular: rede VOASUL-TERRA, endereço 192.168.4.1'),
        ('Limites de voo', 'Inclinação 25 graus (10 para a frente com DESVIO); guinada 180 graus/s; '
                           'subida e descida 0,8 m/s em ALT HOLD'),
        ('Proteções', 'Sem sinal por 0,4 s: pousa. Bateria crítica: pousa. Capotou (>70 graus por 0,4 s) '
                      'ou IMU parou: corta os motores'),
        ('Peso e empuxo', 'Até 126 g (sem sonar frontal e IR); empuxo/peso de 1,4 ou mais para voar'),
        ('Placa', 'Face única, disco de fenolite de 97 mm, trilhas de 1 mm ou mais, 4 jumpers fixos'),
    ]
    yb = tabela(c, ML, y, [('Característica', 128), ('Especificação', W - ML - MR - 128)], linhas, fs=8.6)
    texto(c, ML, yb - 20, 'CONVENÇÃO DOS EIXOS: roll positivo = inclinado para a DIREITA; pitch positivo = '
          'nariz para CIMA; yaw positivo = girado para a DIREITA. A frente do drone é o lado do MT3608 '
          '(seta do frame).', W - ML - MR, 8.8)


def blocos(c):
    nova_pagina(c, 'Diagrama em blocos')
    titulo(c, ML, H - MT, 'DIAGRAMA EM BLOCOS', 11)
    # coordenadas a mao, em pontos
    caixa(c, 80, 395, 120, 54, ['BATERIA', 'LiPo 1S 3,7 V', '500-650 mAh'], grossa=True)
    caixa(c, 80, 270, 120, 54, ['STEP-UP U2', 'MT3608', 'saída 5,0 V'])
    caixa(c, 290, 345, 150, 100, ['CONTROLADORA U1', 'ESP32 DevKitC', '400 Hz no núcleo 1',
                                  'rádio no núcleo 0', 'LED no GPIO 2'], grossa=True)
    caixa(c, 290, 470, 150, 46, ['DRIVERS Q1-Q4', 'AO3400A + SS34 + 100 nF'])
    caixa(c, 520, 470, 120, 46, ['MOTORES M1-M4', 'coreless 1020'])
    caixa(c, 520, 395, 120, 46, ['U3 BMI160', 'giro + acel (Wire1)'])
    caixa(c, 520, 335, 120, 46, ['U4 BMP280', 'barômetro (Wire)'])
    caixa(c, 520, 255, 120, 56, ['U5 / U6 HC-SR04', 'baixo: altura', 'frente: desvio'])
    caixa(c, 520, 185, 120, 46, ['U7 / U8 FC-51', 'desligado (TEM_IR 0)'])
    caixa(c, 520, 115, 120, 46, ['J4 PMW3901', 'fluxo óptico (opc.)'])
    caixa(c, 290, 150, 150, 60, ['ESTAÇÃO TERRA', 'ESP32-C3 na capinha', 'do celular'])
    caixa(c, 80, 150, 120, 60, ['CELULAR', 'página de pilotagem', '192.168.4.1'])
    caixa(c, 690, 420, 100, 56, ['DIVISOR R9/R10', '10k / 10k', '-> GPIO 35'])
    seta(c, 140, 395, 140, 324, 'VBAT', lado=-1)
    seta(c, 200, 422, 290, 495, 'VBAT')
    seta(c, 200, 297, 290, 380, '+5 V')
    c.setStrokeColor(TINTA)
    c.setLineWidth(1.0)
    c.line(110, 449, 110, 540)
    c.line(110, 540, 740, 540)
    seta(c, 740, 540, 740, 476, None)
    maquina(c, 420, 545, 'VBAT', 7.2, 'Tipo', sobe=0.1)
    seta(c, 690, 456, 441, 441, 'VBAT/2', lado=1)
    seta(c, 365, 445, 365, 470, 'PWM 20 kHz', lado=-1)
    seta(c, 440, 493, 520, 493, 'dreno')
    seta(c, 440, 420, 520, 418, 'I2C 0x69', dupla=True)
    seta(c, 440, 395, 520, 358, 'I2C 0x76', dupla=True)
    seta(c, 440, 375, 520, 283, 'TRIG / ECHO', dupla=True)
    seta(c, 440, 360, 520, 208, 'IR', lado=-1)
    seta(c, 440, 350, 520, 138, 'SPI', lado=-1, dupla=True)
    seta(c, 365, 345, 365, 210, 'ESP-NOW  canal 1', lado=-1, dupla=True)
    seta(c, 290, 180, 200, 180, 'Wi-Fi VOASUL-TERRA', dupla=True)
    texto(c, 80, 95, 'Ligação de força em traço grosso na placa (2,5 mm): bateria -> motores -> MOSFET -> GND. '
          'O resto é sinal. O GND dos MOSFETs volta à bateria por caminho próprio, separado do GND do '
          'ESP32 e dos sensores (terra em estrela).', 380, 8.2)


def esquema(c, folha, titulo_indice):
    nova_pagina(c, titulo_indice)
    # folha A3 do esquema reduzida para caber; fica como "encarte"
    w = W - ML - MR
    h = w * 841.89 / 1190.55
    if h > H - MT - MB - 8:
        h = H - MT - MB - 8
        w = h * 1190.55 / 841.89
    x = ML + (W - ML - MR - w) / 2
    insere_pdf(c, ESQUEMA_PDF, folha, x, MB + 4, w, h)


def equivalencia(c):
    nova_pagina(c, 'Equivalência entre referência e peça')
    y = titulo(c, ML, H - MT, 'EQUIVALÊNCIA ENTRE REFERÊNCIA E PEÇA', 11)
    linhas = [
        ('J1', 'Bateria LiPo 1S', '500-650 mAh, 70C, BT2.0 / XT30', 'Molex 51005 ou PH2.0 (perdem tensão). NUNCA 2S'),
        ('U1', 'ESP32 DevKitC 38 pinos', 'WROOM-32, fileiras a 25,4 mm', 'WROOM-32U com antena externa'),
        ('U2', 'Step-up MT3608', 'ajustado em 5,0 V', 'outro step-up de 2 A, mesma pinagem'),
        ('U3', 'GY-BMI160 (7 pinos)', 'I2C 0x69 (SAO no 3V3)', '-'),
        ('U4', 'GY-BMP280-3.3 (6 pinos)', 'I2C 0x76 (SDO no GND)', '-'),
        ('U5, U6', 'Ultrassom HC-SR04', '5 V, ECHO por divisor', 'HC-SR04P (3 a 5 V)'),
        ('U7, U8', 'IR de obstáculo FC-51', '3 pinos, no 3V3; hoje DESLIGADO', 'PIR de domo (HC-SR501) NÃO serve'),
        ('J4', 'Fluxo óptico PMW3901', 'opcional, SPI', 'deixe vazio: o drone voa igual'),
        ('Q1-Q4', 'MOSFET canal N, SOT-23', 'AO3400A', 'SI2302'),
        ('D1-D4', 'Diodo Schottky, SMA', 'SS34', 'SS14, SS24, 1N5819'),
        ('C1', 'Eletrolítico D8', '1000 uF 10-16 V', '680 a 1500 uF'),
        ('C2', 'Eletrolítico D6,3', '470 uF 10-16 V', '330 a 680 uF'),
        ('C3-C6', 'Cerâmico 0805', '100 nF', '47 a 220 nF'),
        ('R1-R4', 'Resistor de porta', '100 ohm', '100 a 220 ohm'),
        ('R5-R8', 'Pull-down da porta', '10 k', '8k2 + 2k em série'),
        ('R9, R10', 'Divisor da bateria', '10 k / 10 k', 'par igual entre 4k7 e 47 k'),
        ('R11, R12', 'Divisor do ECHO (série)', '1 k', '-'),
        ('R13, R14', 'Divisor do ECHO (terra)', '2 k', '1k8 ou 2k2'),
        ('M1-M4', 'Motor coreless', '1020, 2 CW + 2 CCW', '8520 (mais forte, mais corrente)'),
        ('-', 'Hélice 2 pás', '80 mm, furo 1,0 mm (cad/helice.py)', '65 a 75 mm injetada'),
        ('F (bancada)', 'Fusível de lâmina', '3 A', '4 A. O de 5 A já não protege a placa'),
    ]
    tabela(c, ML, y, [('Ref.', 62), ('Peça', 168), ('Valor / tipo', 200), ('Substituto aceito', W - ML - MR - 430)],
           linhas, fs=8.3)


def pinagem(c):
    nova_pagina(c, 'Pinagem do ESP32 e conectores')
    y = titulo(c, ML, H - MT, 'PINAGEM DO ESP32 (include/board_esp32.h)', 11)
    linhas = [
        ('17', 'M_FR', 'R1 -> porta Q1 (motor frente-direita)', 'quieto no boot'),
        ('4', 'M_RR', 'R2 -> porta Q2 (trás-direita)', 'quieto no boot'),
        ('23', 'M_RL', 'R3 -> porta Q3 (trás-esquerda)', 'quieto no boot'),
        ('19', 'M_FL', 'R4 -> porta Q4 (frente-esquerda)', 'quieto no boot'),
        ('21 / 22', 'SDA / SCL', 'U4 BMP280 (Wire)', '400 kHz'),
        ('16 / 18', 'SDA2 / SCL2', 'U3 BMI160 (Wire1)', 'barramento próprio'),
        ('14', 'TRIG baixo', 'J2 pino 3', 'solta PWM no boot: inofensivo'),
        ('27', 'ECHO baixo', 'R11/R13 -> J2 pino 2', 'divisor 1k/2k'),
        ('13', 'TRIG frente', 'J2 pino 5', '-'),
        ('12', 'ECHO frente', 'R12/R14 -> J2 pino 4', 'strap: o 2k o segura em 0'),
        ('36 (VP)', 'IR esquerdo', 'J3 pino 2', 'só entrada'),
        ('39 (VN)', 'IR direito', 'J3 pino 3', 'só entrada'),
        ('35', 'VBAT_ADC', 'meio de R9/R10', 'ADC1 (o ADC2 não lê com Wi-Fi)'),
        ('32/33/25/26', 'MISO/SCK/MOSI/CS', 'J4 (PMW3901)', 'opcional'),
        ('2', 'LED', 'LED azul da placa', 'código de piscadas: ver Pilotando'),
    ]
    yb = tabela(c, ML, y, [('GPIO', 70), ('Sinal', 105), ('Vai para', 190), ('Obs.', 165)], linhas, fs=8.2)
    x2 = ML + 548
    yy = titulo(c, x2, H - MT, 'CONECTORES', 11)
    for nome, desc in [('J1 bateria', '+ na ilha QUADRADA (a de fora)'),
                       ('J2 sonar', '1 GND  2 ECHO baixo  3 TRIG baixo  4 ECHO frente  5 TRIG frente  6 VCC 5 V'),
                       ('J3 IR', '1 VCC 3V3  2 OUT esq.  3 OUT dir.  4 GND'),
                       ('J4 fluxo', 'cima: MISO SCK MOSI   baixo: 3V3 GND CS'),
                       ('Motores', '+ (vermelho) na ilha quadrada')]:
        maquina(c, x2, yy, nome, 9, 'TipoN')
        yy = texto(c, x2 + 6, yy - 12, desc, W - MR - x2 - 6, 8.4) - 6
    texto(c, ML, yb - 18, 'Pinos 1, 3, 5, 14 e 15 soltam sinal durante o reset: nenhum deles vai em motor. '
          'Pinos de strap (0, 2, 5, 12, 15) não puxam carga no boot.', 530, 8.4)


def placa(c):
    nova_pagina(c, 'Guia da placa de circuito impresso')
    titulo(c, ML, H - MT, 'GUIA DA PLACA  (face única, Ø 97 mm, escala reduzida)', 11)
    # lado dos componentes (copia 1 da pagina de componentes) e lado do cobre
    insere_pdf(c, COMPONENTES_PDF, 0, ML + 10, 150, 330, 330, recorte=(120, 25, 475, 380))
    insere_pdf(c, COBRE_PDF, 0, ML + 380, 150, 330, 330, recorte=(120, 105, 455, 446))
    maquina(c, ML + 175, 133, 'LADO DOS COMPONENTES (visto de cima)', 8.6, 'TipoN', alinha='centro')
    maquina(c, ML + 545, 133, 'LADO DO COBRE (visto de cima, sem espelhar)', 8.6, 'TipoN', alinha='centro')
    texto(c, ML, 108, 'Imprima as folhas reais a 100% (kicad/saidas/folha_transferencia_A4.pdf e '
          'folha_serigrafia_A4.pdf) e confira a régua de 100 mm. Jumpers: JF1 (3V3 do J4), JF2 (GND, fio '
          '20-22 AWG: leva a corrente do motor RL), JF3 e JF4 (GND dos sensores), mais os do roteamento: '
          'fio rígido encapado, reto e encostado na placa. A placa da JLCPCB já vem sem jumpers.',
          W - ML - MR, 8.4)


def formas_de_onda(c):
    nova_pagina(c, 'Formas de onda e tensões')
    titulo(c, ML, H - MT, 'FORMAS DE ONDA  (pontas na porta, no TRIG, no ECHO e no barramento)', 11)
    bw, bh, gap = 192, 140, 10
    x0, y1 = ML, H - MT - 165
    osciloscopio(c, x0, y1, bw, bh, 1, 'PORTA DO MOSFET (PWM)', lambda: quadrada(0.58, 5),
                 '3,3 Vpp  20 kHz  pairando ~58%')
    osciloscopio(c, x0 + bw + gap, y1, bw, bh, 2, 'TRIG DO SONAR',
                 lambda: [(0, .15), (.08, .15), (.08, .8), (.12, .8), (.12, .15), (.58, .15), (.58, .8),
                          (.62, .8), (.62, .15), (1, .15)], '3,3 V  10 us a cada 50 ms (sem escala)')
    osciloscopio(c, x0 + 2 * (bw + gap), y1, bw, bh, 3, 'ECHO DEPOIS DO DIVISOR',
                 lambda: [(0, .15), (.15, .15), (.15, .78), (.47, .78), (.47, .15), (1, .15)],
                 '3,3 V (5 V antes)  58 us por cm')
    y2 = y1 - bh - gap
    osciloscopio(c, x0, y2, bw, bh, 4, 'I2C  SCL (400 kHz)', lambda: quadrada(0.5, 8),
                 '3,3 Vpp  2,5 us por ciclo')
    osciloscopio(c, x0 + bw + gap, y2, bw, bh, 5, 'VBAT EM VOO (ESCALA DE 30 s)',
                 lambda: [(i / 60, 0.78 - 0.18 * i / 60 - (0.18 if 18 < i < 24 else 0) -
                           (0.12 if 40 < i < 44 else 0)) for i in range(61)],
                 '4,1 -> 3,8 V; afunda ao acelerar')
    osciloscopio(c, x0 + 2 * (bw + gap), y2, bw, bh, 6, 'PACOTES ESP-NOW',
                 lambda: sum([[(k / 10, .15), (k / 10, .7), (k / 10 + .012, .7), (k / 10 + .012, .15)]
                              for k in range(10)], []) + [(1, .15)],
                 'comando a cada 20 ms; telemetria 100 ms')
    xt = x0 + 3 * (bw + gap)
    yy = titulo(c, xt - 2, H - MT, 'TENSÕES', 11)
    linhas = [('VBAT', '3,5-4,2 V'), ('+5V', '5,0-5,1 V'), ('3V3', '3,20-3,35'), ('VBAT_ADC', 'VBAT/2'),
              ('porta parado', '0 V'), ('ECHO', 'máx 3,4 V'), ('saída IR', '0 / 3,3')]
    tabela(c, xt - 2, yy + 8, [('Ponto', 70), ('Valor', W - MR - xt - 68)], linhas, fs=7.4)
    texto(c, ML, y2 - 26, 'Medidas com o multímetro na escala de 20 V DC, ponta preta no GND da bateria. As formas '
          'de onda 1 a 4 e 6 pedem osciloscópio; sem ele, a média de uma onda PWM no multímetro dá a tensão '
          'vezes o duty (3,3 V x 58% = 1,9 V).', W - ML - MR, 8.6)


def montagem(c):
    nova_pagina(c, 'Montagem em fases (1 de 2)')
    y = titulo(c, ML, H - MT, 'ROTEIRO DE MONTAGEM  -  cada fase só começa com a anterior aprovada', 11)
    col = (W - ML - MR - 24) / 2
    fases = [
        ('FASE 0 - DECISÕES', 'Veja se o ESP32 é WROOM-32 (antena desenhada) ou 32U (conector U.FL). Meça 25,4 mm '
         'entre as fileiras. Bateria 1S de 500 a 650 mAh, 70C. Disco de fenolite de face simples.'),
        ('FASE 1 - FIRMWARE NO USB', 'GRAVAR.bat opções 1 e 2, ou pelo PlatformIO (-e esp32dev e -e terra). '
         'Monitor a 115200: o boot não pode reiniciar em loop. A rede aparece e a página abre.'),
        ('FASE 2 - SENSORES NA PROTOBOARD', 'BMI160 em 16/18 (0x69), BMP280 em 21/22 (0x76). Parado: roll e pitch '
         'em +-1 grau. Inclinar o nariz para baixo dá pitch NEGATIVO; para a direita, roll positivo.'),
        ('FASE 3 - FABRICAR A PLACA', 'Laser, toner no máximo, 100%, sem espelhar. Cobre lixado e sem dedo. '
         'Ferro 3 a 5 min. Percloreto morno. Furos 0,9 / 1,0 / 1,3 mm. Teste: VBAT, 5V e 3V3 contra GND em '
         'aberto; continuidade de cada rede.'),
        ('FASE 4 - SOLDAR, EM ORDEM', 'MOSFETs, diodos (faixa para fora), jumpers, BMI160 e BMP280 embaixo do '
         'ESP32, resistores em pé, 100 nF, barras fêmea (com o ESP32 encaixado), J2-J4, eletrolíticos '
         '(listra no GND), MT3608, bateria e motores por último.'),
        ('FASE 5 - PRIMEIRO LIGA SEM ESP32', 'Bateria -> fusível de 3 A -> placa. Gire o trimpot do MT3608 até '
         '5,0 V. Portas dos MOSFETs em 0 V. Nada esquenta.'),
    ]
    for i, (t, d) in enumerate(fases):
        x = ML + (i % 2) * (col + 24)
        if i % 2 == 0 and i:
            y = min(y_esq, y_dir) - 22
        yy = y if i % 2 == 0 else y_ini
        if i % 2 == 0:
            y_ini = y
        maquina(c, x, yy, t, 10, 'TipoN')
        yfim = texto(c, x + 8, yy - 15, d, col - 8, 9.8)
        if i % 2 == 0:
            y_esq = yfim
        else:
            y_dir = yfim

    nova_pagina(c, 'Montagem em fases (2 de 2)')
    y = titulo(c, ML, H - MT, 'ROTEIRO DE MONTAGEM  (continuação)', 11)
    fases = [
        ('FASE 6 - COM ESP32, SEM HÉLICE', '3V3 entre 3,2 e 3,35 V. Calibre a bateria contra o multímetro. '
         'Botão MOTORES, modo SENTIDO: um motor por vez a 10%, confira o sentido (Ajustes). Soltou o botão '
         'ou caiu o Wi-Fi: o motor para em 0,4 s.'),
        ('FASE 7 - MECÂNICA E PESAGEM', 'Motores nos tubos sem cola, placa no degrau com fita espuma, seta do '
         'frame = frente = lado do MT3608. Bateria embaixo, no centro, com velcro. Até 126 g; centro de '
         'gravidade a +-3 mm do meio.'),
        ('FASE 8 - EMPUXO NA BALANÇA', 'MOTORES, modo FORÇA TOTAL, de cabeça para baixo sobre um peso. Empuxo/peso 1,6: ótimo; 1,4 a 1,6: '
         'voa sem sonar da frente e IR; 1,3 a 1,4: só amarrado; abaixo de 1,3: NÃO VOE.'),
        ('FASE 9 - VOO AMARRADO', 'Duas linhas de 50 cm em pontas opostas. Tomba sempre para um lado: centro '
         'de gravidade ou motor fraco. Zumbido: P ou D alto. Balanço lento crescente: P baixo ou I alto. '
         'Gira no eixo: hélice ou sentido trocado.'),
        ('FASE 10 - PRIMEIRO VOO LIVRE', 'Lugar fechado e amplo, sem vento e sem gente perto. Bateria acima '
         'de 4,1 V. Decole a 0,5-1 m, paire 20 s, pouse. Cinco voos curtos sem susto.'),
        ('FASE 11-12 - ALCANCE E EXTRAS', 'Tabela distância x RSSI x perda a cada 10 m. Sonar da frente, IR '
         'e fluxo óptico: um de cada vez, cada um com o seu teste antes de voar.'),
    ]
    for i, (t, d) in enumerate(fases):
        x = ML + (i % 2) * (col + 24)
        if i % 2 == 0 and i:
            y = min(y_esq, y_dir) - 22
        yy = y if i % 2 == 0 else y_ini
        if i % 2 == 0:
            y_ini = y
        maquina(c, x, yy, t, 10, 'TipoN')
        yfim = texto(c, x + 8, yy - 15, d, col - 8, 9.8)
        if i % 2 == 0:
            y_esq = yfim
        else:
            y_dir = yfim
    carimbo(c, W - 150, 80, ['HÉLICE SÓ', 'NA FASE 8'], ang=8, size=12)


def ajustes(c):
    nova_pagina(c, 'Ajustes e sentido dos motores')
    y = titulo(c, ML, H - MT, 'AJUSTES', 11)
    itens = [
        ('1. Step-up MT3608', 'Sem o ESP32 na placa, gire o trimpot multivoltas até medir 5,0 a 5,1 V na saída. '
         'Leva muitas voltas: é normal.'),
        ('2. Leitura da bateria', 'Compare a tensão da página com o multímetro. Errou mais de 0,05 V: corrija '
         'VBAT_ADC_SCALE em include/config.h (tensão real / tensão lida).'),
        ('3. Nível do BMI160', 'Ligue o drone NIVELADO e sem mexer: a calibração leva ~3 s (LED piscando '
         'rápido). Ligado inclinado, o Serial avisa e o nível não é gravado.'),
        ('4. Sinais do sensor', 'Nariz para cima = pitch positivo. Direita para baixo = roll positivo. Trocado: '
         'corrija só o remapeamento em src/ahrs.cpp.'),
        ('5. Ganhos do PID', 'Amarrado e com os ganhos pela metade, suba PID_RATE_*_KP até oscilar, volte a 70% '
         'disso e só então mexa no KI.'),
        ('6. Fluxo óptico', 'Empurre para a frente: 1o número positivo; para a direita: 2o positivo. Trocado: '
         'FLOW_SIGN_FWD / FLOW_SIGN_RIGHT; eixos trocados: FLOW_SWAP_XY 1.'),
    ]
    for t, d in itens:
        maquina(c, ML, y, t, 9.2, 'TipoN')
        y = texto(c, ML + 8, y - 13, d, 420, 8.7) - 7
    # sentido dos motores, visto de cima
    cx, cy, a = 650, 300, 105
    maquina(c, cx, H - MT, 'SENTIDO DE GIRO (VISTO DE CIMA)', 10, 'TipoN', alinha='centro')
    seta(c, cx, cy + 40, cx, cy + 92, None, lw=2.0)
    maquina(c, cx, cy + 100, 'FRENTE (MT3608)', 8.5, 'TipoN', alinha='centro')
    c.setLineWidth(5)
    c.setStrokeColor(TINTA)
    for sx, sy in [(1, 1), (1, -1), (-1, -1), (-1, 1)]:
        c.line(cx, cy, cx + sx * a * 0.62, cy + sy * a * 0.62)
    c.setLineWidth(1.0)
    c.circle(cx, cy, 30, stroke=1, fill=0)
    maquina(c, cx, cy - 3, 'VS-1', 8, 'TipoN', alinha='centro')
    motores = [(1, 1, 'M1 FR', 'GPIO 17', 'ANTI-HORÁRIO', -1), (1, -1, 'M2 RR', 'GPIO 4', 'HORÁRIO', 1),
               (-1, -1, 'M3 RL', 'GPIO 23', 'ANTI-HORÁRIO', -1), (-1, 1, 'M4 FL', 'GPIO 19', 'HORÁRIO', 1)]
    for sx, sy, nome, gpio, sentido, s in motores:
        mx, my = cx + sx * a * 0.85, cy + sy * a * 0.85
        c.setLineWidth(1.2)
        c.circle(mx, my, 34, stroke=1, fill=0)
        c.circle(mx, my, 6, stroke=1, fill=1)
        # arco com ponta indicando o sentido
        c.setLineWidth(1.4)
        ini, ext = (30, 250) if s < 0 else (150, -250)
        c.arc(mx - 26, my - 26, mx + 26, my + 26, ini, ext)
        fim = math.radians(ini + ext)
        px, py = mx + 26 * math.cos(fim), my + 26 * math.sin(fim)
        tang = fim + (math.pi / 2 if s < 0 else -math.pi / 2)
        p = c.beginPath()
        p.moveTo(px + 7 * math.cos(tang), py + 7 * math.sin(tang))
        p.lineTo(px + 6 * math.cos(tang + 2.4), py + 6 * math.sin(tang + 2.4))
        p.lineTo(px + 6 * math.cos(tang - 2.4), py + 6 * math.sin(tang - 2.4))
        p.close()
        c.setFillColor(TINTA)
        c.drawPath(p, stroke=0, fill=1)
        tx = mx + sx * 46
        al = 'esq' if sx > 0 else 'dir'
        maquina(c, tx, my + 8, nome, 8.6, 'TipoN', alinha=al)
        maquina(c, tx, my - 3, gpio, 7.8, 'Tipo', alinha=al)
        maquina(c, tx, my - 14, sentido, 7.8, 'Tipo', alinha=al)
    texto(c, 520, 120, 'Girou para o lado errado: troque os dois fios daquele motor. Girou o motor errado: '
          'confira os pinos. Hélices CW e CCW nos motores certos, senão o drone gira no próprio eixo.',
          W - MR - 520, 8.4)


def operacao(c):
    nova_pagina(c, 'Operação e estação terra')
    y = titulo(c, ML, H - MT, 'OPERAÇÃO', 11)
    passos = [
        'Ligue a bateria com o drone NIVELADO no chão e não encoste nele: o LED pisca rápido (calibração).',
        'Plugue a estação terra (ESP32-C3) no celular. Ligue o OTG se o celular pedir.',
        'Conecte o celular na rede VOASUL-TERRA (senha voar1234) e abra http://192.168.4.1.',
        'No topo: "terra + drone ok" com o ponto verde. "SEM SINAL DO DRONE": drone desligado ou longe.',
        'ARMAR só funciona com o throttle embaixo, o drone nivelado (menos de 25 graus) e bateria boa.',
        'Manche esquerdo: throttle e guinada. Manche direito: rolagem e arfagem (volta ao centro).',
        'ALT HOLD: manche esquerdo no meio segura a altura; acima sobe, abaixo desce (até 0,8 m/s).',
        'DESVIO: liga o freio pelo sonar da frente (IR desligado nesta versão). O nariz não abaixa mais que 10 graus; a ~0,5 m ele para.',
        'POUSAR: desce a ~0,4 m/s e desliga sozinho ao tocar o chão.',
    ]
    for i, p in enumerate(passos, 1):
        y = texto(c, ML, y, f'{i}. {T(p)}', 470, 8.9, recuo=14) - 3
    y = titulo(c, ML, y - 14, 'CHECKLIST ANTES DE CADA VOO', 11)
    for item in ['bateria em 4,1 V ou mais', 'hélices firmes e nos motores certos (CW / CCW)',
                 'nada solto: fio, fita, velcro', 'celular conectado e telemetria chegando',
                 'você a 3 m, com o polegar pronto para baixar o throttle']:
        c.setStrokeColor(TINTA)
        c.setLineWidth(0.8)
        c.rect(ML + 4, y - 2, 9, 9, stroke=1, fill=0)
        maquina(c, ML + 22, y, item, 9.2)
        y -= 17
    xt = ML + 500
    yy = titulo(c, xt, H - MT, 'LED DE ESTADO (GPIO 2)', 11)
    yb = tabela(c, xt, yy + 8, [('Piscada', 92), ('Estado', W - MR - xt - 92)],
                [('80 ms', 'calibrando: NÃO ENCOSTE'), ('400 ms', 'pronto, desarmado'),
                 ('1 s', 'armado, em voo'), ('150 ms', 'pousando sozinho'), ('40 ms', 'falha: ver Serial')], fs=8.2)
    yy = titulo(c, xt, yb - 22, 'ESTAÇÃO TERRA', 11)
    texto(c, xt, yy, 'LED aceso: drone respondendo. Piscando: sem sinal do drone. Celular -> Wi-Fi -> terra -> '
          'ESP-NOW -> drone. Sem a terra, a rede reserva VOASUL-DRONE mostra a telemetria e volta a comandar.',
          W - MR - xt, 8.4)


def mensagens(c):
    nova_pagina(c, 'Mensagens do firmware e proteções')
    y = titulo(c, ML, H - MT, 'MENSAGENS (Serial e topo da página)', 11)
    linhas = [
        ('calibrando - nao encoste no drone', 'medindo o giroscópio (3 s)', 'esperar, sem tocar'),
        ('pronto - desarmado', 'pode armar', '-'),
        ('... (MODO FONTE: motores limitados)', 'firmware de bancada (opção [8])', 'para voar: gravar a [1]'),
        ('baixe o throttle antes de armar', 'throttle acima de 5%', 'manche esquerdo embaixo'),
        ('coloque o drone nivelado para armar', 'inclinado mais de 25 graus', 'nivelar'),
        ('bateria muito fraca para armar', 'bateria crítica', 'carregar'),
        ('subindo os motores... / ARMADO', 'partida suave de 0,6 s', '-'),
        ('pousando (botao POUSAR)', 'pouso pedido', '-'),
        ('sinal perdido - pousando sozinho', 'nada recebido por 0,4 s', 'reaproximar, conferir a terra'),
        ('bateria critica - pousando sozinho', 'abaixo de 3,35 V (compensada) por 2 s', 'trocar a bateria'),
        ('pousado - desarmado', 'tocou o chão', '-'),
        ('inclinacao excessiva - motores cortados', 'capotou: mais de 70 graus por 0,4 s', 'ver hélices e motores'),
        ('BMI160 nao respondeu ...', 'IMU fora do ar no boot (3 tentativas)', 'solda de 16/18, 3V3, SAO'),
        ('IMU parou de responder', 'IMU caiu em voo: motores cortados', 'fios/solda do BMI160'),
        ('drone inclinado no boot ... NAO calibrado', 'ligado fora do nível', 'religar nivelado'),
        ('desarmado pelo piloto', 'DESARMAR + 2o toque', '-'),
        ('pouso: tempo esgotado - desarmado', 'pouso demorou demais', 'ver sonar e bateria'),
        ('teste: motor FR (RR, RL, FL, os 4 motores)', 'teste MOTORES rodando', 'soltar para parar'),
        ('teste: 3 s em potencia alta - solte ...', 'limite do FORÇA TOTAL', 'soltar e apertar de novo'),
        ('teste bloqueado: bateria abaixo de 3,0 V', 'bateria vazia', 'carregar'),
        ('bateria fraca no chao - desarmado', 'armado no chão, bateria baixa por 10 s', 'carregar / trocar'),
        ('aviso "o drone reiniciou: ..."', 'reset sozinho (rr/rn)', 'queda de energia: ver Defeitos'),
    ]
    tabela(c, ML, y, [('Mensagem', 268), ('Significa', 250), ('O que fazer', W - ML - MR - 518)], linhas,
           fs=7.5, entre=9.2, pad=2.6)


def defeitos(c):
    nova_pagina(c, 'Guia de pesquisa de defeitos')
    y = titulo(c, ML, H - MT, 'GUIA DE PESQUISA DE DEFEITOS', 11)
    linhas = [
        ('A rede VOASUL-TERRA não aparece', 'terra sem energia; firmware da terra', 'ligar o OTG ou usar power bank; regravar (-e terra)'),
        ('"SEM SINAL DO DRONE"', 'drone desligado, longe ou em outro canal', 'ligar; os dois no canal 1 (WIFI_CHANNEL)'),
        ('LED a 40 ms e não arma', 'falha fatal (IMU)', 'Serial; solda de IO16/IO18; BMI160 com SAO e CS no 3V3'),
        ('Um motor não gira', 'MOSFET, R de porta ou solda', 'teste MOTORES; medir PWM na porta (onda 1, Formas de onda)'),
        ('Motor gira desarmado', 'MOSFET em curto ou sem pull-down', 'medir R5-R8 (10 k) e trocar Q'),
        ('Gira no próprio eixo ao decolar', 'hélice ou sentido trocado', 'ver Ajustes e sentido dos motores'),
        ('Capota assim que sai do chão', 'motor no canal errado ou BMI160 girado', 'teste de inclinação da fase 2'),
        ('Oscila rápido (zumbido)', 'ganho P ou D alto', 'baixar PID_RATE_*_KP / KD'),
        ('Balança devagar e cresce', 'P baixo ou I alto', 'subir KP ou baixar KI'),
        ('Altura sobe e desce em ALT HOLD', 'vento da hélice no BMP280; sonar solto', 'espuma no BMP280; firmar o sonar'),
        ('Pousa sozinho logo depois de decolar', 'bateria fraca ou drone pesado (paira acima de 65%)', 'carregar; tirar peso; fios mais grossos'),
        ('ESP32 reinicia ao acelerar', '5 V afundando', 'C2 colado no pino 5V; reajustar o MT3608; fio da bateria'),
        ('Sonar sem leitura', 'sem 5 V, divisor aberto, ou rente ao chão (< 3 cm)', 'medir 5 V no J2 e o divisor 1k/2k'),
        ('Fluxo óptico "sem leitura"', 'chão liso ou fora de 8 cm a 2,5 m', 'piso com textura; voar na faixa'),
        ('Gravação não começa', 'cabo só de carga; driver', 'cabo de dados; GRAVAR.bat [6]; BOOT (C3: BOOT + RESET)'),
        ('Conexão cai e volta', 'ESP32 do drone reiniciando (a tela avisa "reiniciou")',
         'fio da bateria direto no J1; C2; bateria 70C; ver reset na opção [7]'),
        ('192.168.4.1 não abre (tempo esgotado)', 'celular saiu da rede (sem internet)',
         'desligar Assistência Wi-Fi e entrada automática; reabrir'),
        ('Motor não gira no teste mas gira com 3 V', 'driver: MOSFET, R de porta, solda',
         'medir a porta com o botão apertado; trocar Q'),
        ('Teste para sozinho', 'soltou o botão, sinal caiu 0,4 s ou 3 s em força alta', 'normal: apertar de novo'),
        ('Tensão cai ao ligar os motores', 'bateria de C baixo ou conector fino; na fonte, luz C.C. = limite de corrente',
         'bateria 70C+ e BT2.0/XT30; fonte com AMPS em HI e CURRENT no máximo; firmware [8]'),
        ('Bateria vai a ~1 V em segundos', 'curto, MOSFET em curto ou bateria estragada',
         'fonte a 4 V, limite 0,5 A: parado tem de dar ~0,01 A. Célula < 3 V parada: descartar'),
        ('ROLL / PITCH longe de 0 com o drone reto', 'BMI160 torto, solto ou pendurado nos fios',
         'colar o BMI160 reto, face para cima; religar nivelado. NÃO armar antes'),
    ]
    tabela(c, ML, y, [('Sintoma', 205), ('Causa provável', 245), ('Correção', W - ML - MR - 450)], linhas,
           fs=7.2, entre=8.8, pad=2.4)


def ensaios(c):
    nova_pagina(c, 'Ensaios de laboratório (simulação)')
    y = titulo(c, ML, H - MT, 'ENSAIOS DE LABORATÓRIO - firmware real contra drone simulado (drone/test/sim)', 11)
    linhas = [
        ('repouso', 'ligado parado 8 s', 'não arma sozinho', '30/30'),
        ('althold', 'sobe a 1 m, paira, pousa pelo botão', 'altura +-12 cm; impacto 0,47 m/s', '30/30'),
        ('manual', 'manobras no modo manual', 'segue 10 graus e 90 graus/s', '30/30'),
        ('failsafe baixo / alto', 'perde o sinal a 1 m e a 6 m', 'pousa (barômetro acima de 3,5 m)', '60/60'),
        ('bateria crítica', 'bateria descarregando em voo', 'pousa sozinho, impacto 0,53 m/s', '30/30'),
        ('pane de motor', 'um motor para em voo', 'corta ao capotar em < 2 s', '30/30'),
        ('desvio frente', 'manche à frente contra parede', 'para a 0,44 m ou mais', '30/30'),
        ('IR desligado', 'parede ao lado; pinos 36/39 soltos', 'nunca acusa obstáculo lateral', '30/30'),
        ('I2C ruidoso', '3% das leituras falham', 'voa estável', '30/30'),
        ('IMU morta', 'BMI160 para em voo', 'motores cortados em < 0,15 s', '30/30'),
        ('pacotes lixo', '30% dos pacotes corrompidos', 'ignora; não segura o failsafe', '30/30'),
        ('recusas', 'throttle alto, 32 graus, 3,25 V', 'não arma', '90/90'),
        ('vento / sem sonar / fluxo', 'rajadas; só barômetro; PMW3901', 'altura estável; deriva < 0,15 m/s', '90/90'),
        ('desarmar no ar / arma-desarma', 'comandos do piloto', 'motor para na hora; idle no chão', '60/60'),
        ('sinal volta', 'sinal some 1 s em voo e volta', 'segue pousando; não rearma sozinho', '30/30'),
        ('teste de motor', 'FR 10%, RL 90%, os 4 a 50%, armado', 'rampa, limite de 3 s, ignora armado', '30/30'),
        ('bateria cai no chão', 'afunda logo depois de armar', 'segura 10 s armado, depois avisa', '30/30'),
    ]
    yb = tabela(c, ML, y, [('Ensaio', 150), ('Condição', 215), ('Critério', 230), ('Resultado', 80)], linhas, fs=7.5, entre=9.2, pad=2.6)
    texto(c, ML, yb - 18, 'Em toda rodada: motor nunca acima de 95%, nunca ligado desarmado; telemetria válida; '
          'laço a 400 Hz. 24 cenários x 30 sorteios de peso, motores, sensores e bateria = 720 rodadas, '
          'nenhuma falha. Repetir: cd drone/test && make sim.', 680, 8.4)
    carimbo(c, W - 120, 120, ['APROVADO', '720 / 720'], ang=-14, size=15)


def anotacoes(c):
    nova_pagina(c, 'Anotações do técnico')
    titulo(c, ML, H - MT, 'ANOTAÇÕES DO TÉCNICO', 11)
    c.setStrokeColor(Color(0.4, 0.4, 0.45, alpha=0.5))
    c.setLineWidth(0.4)
    yy = H - MT - 40
    while yy > MB + 20:
        c.line(ML, yy, W - MR, yy)
        yy -= 22
    c.setFillColor(PAPEL)
    c.rect(W - MR - 306, H - MT - 160, 312, 116, stroke=0, fill=1)
    tabela(c, W - MR - 300, H - MT - 52, [('Medida', 150), ('Anotado', 150)],
           [('Peso total (g)', ''), ('Empuxo / peso', ''), ('Pairar (% throttle)', ''), ('VBAT lida / real', ''),
            ('Alcance (m)', '')], fs=8.4, entre=15)


def contracapa(c):
    nova_pagina(c, None, furos=True)
    c.setFillColor(CIANO)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    r = random.Random(11)
    for _ in range(2600):
        g = r.uniform(-1, 1)
        c.setFillColor(Color(0.47 + 0.12 * g, 0.78 + 0.08 * g, 0.80 + 0.07 * g, alpha=0.18))
        c.circle(r.uniform(0, W), r.uniform(0, H), r.uniform(0.5, 3.5), stroke=0, fill=1)
    c.setFillColor(Color(0.06, 0.06, 0.06))
    c.rect(0, 60, W, 70, stroke=0, fill=1)
    c.drawImage(logo_branco(260), W / 2 - 80, 72, height=46, width=46 * 901 / 354, mask='auto')


# =============================================================== PARTES (folhas de rosto)

def parte(c, numero, nome, sub, itens):
    nova_pagina(c, f"{T('PARTE')} {numero} - {T(nome).title()}")
    c.setFillColor(CIANO)
    c.rect(0, H * 0.52, W, H * 0.48, stroke=0, fill=1)
    r = random.Random(numero.__len__() * 31 + len(nome))
    for _ in range(1600):
        g = r.uniform(-1, 1)
        c.setFillColor(Color(0.47 + 0.12 * g, 0.78 + 0.08 * g, 0.80 + 0.07 * g, alpha=0.18))
        c.circle(r.uniform(0, W), r.uniform(H * 0.52, H), r.uniform(0.5, 3.5), stroke=0, fill=1)
    c.setFillColor(TINTA)
    c.setFont('SerifaN', 44)
    c.drawString(ML + 40, H - 150, f"{T('PARTE')} {numero}")
    c.setFont('SerifaN', 26)
    c.drawString(ML + 40, H - 190, T(nome))
    c.setFont('Serifa', 13)
    c.drawString(ML + 40, H - 214, T(sub))
    y = H * 0.52 - 40
    for t in itens:
        y = texto(c, ML + 40, y, t, W - ML - MR - 80, 10.2) - 4
    return y


# =============================================================== PARTE I - USO

def conheca(c):
    nova_pagina(c, 'Conheça o VS-1 e o que ele precisa')
    y = titulo(c, ML, H - MT, 'O CONJUNTO', 11)
    caixa(c, ML + 4, H - 150, 130, 62, ['CELULAR', 'Safari ou Chrome', 'a página vira "app"'], grossa=True)
    caixa(c, ML + 225, H - 150, 150, 62, ['ESTAÇÃO TERRA', 'ESP32-C3 Super Mini', 'no USB do celular'])
    caixa(c, ML + 470, H - 150, 130, 62, ['DRONE VS-1', 'ESP32 + sensores', 'bateria própria'], grossa=True)
    seta(c, ML + 134, H - 119, ML + 225, H - 119, 'Wi-Fi VOASUL-TERRA', dupla=True)
    seta(c, ML + 375, H - 119, ML + 470, H - 119, 'ESP-NOW canal 1', dupla=True)
    maquina(c, ML + 4, H - 170, 'Sem a terra: o celular entra direto na rede VOASUL-DRONE (reserva, alcance menor).',
            8.6, 'Tipo')
    y = titulo(c, ML, H - 196, 'ESPECIFICAÇÕES PARA O USUÁRIO', 11)
    linhas = [
        ('Peso de decolagem', 'até 126 g (pese o seu: pág. de anotações)'),
        ('Bateria', 'LiPo 1S 3,7 V, 500 a 650 mAh, 70C ou mais, conector BT2.0 ou XT30 com polaridade marcada'),
        ('Tempo de voo', 'estimado em 4 a 6 min com 650 mAh; meça o seu nos primeiros voos'),
        ('Alcance', 'NÃO MEDIDO: faça a tabela distância x sinal da fase 11 antes de voar longe'),
        ('Altura', 'sonar até 3,5 m; acima disso segura pelo barômetro (menos preciso)'),
        ('Velocidades', 'inclina até 25 graus; gira até 180 graus/s; sobe e desce até 0,8 m/s (ALT HOLD)'),
        ('Comandos', '50 por segundo; telemetria 10 por segundo na tela'),
        ('Redes', 'VOASUL-TERRA e VOASUL-DRONE, senha voar1234; página em 192.168.4.1'),
        ('Ambiente', 'lugar fechado e amplo, sem vento, sem gente perto, piso com textura'),
    ]
    tabela(c, ML, y, [('Item', 120), ('Valor', 330)], linhas, fs=8.2)
    xt = ML + 478
    yy = titulo(c, xt, H - 196, 'ENERGIA DA ESTAÇÃO TERRA', 11)
    for t, d in [
        ('Android', 'cabo OTG (USB-C ou micro-USB). Ligue o OTG nos ajustes se o celular pedir.'),
        ('iPhone 15 ou mais novo', 'porta USB-C: cabo USB-C para USB-C direto. O iPhone fornece até 4,5 W; '
         'a terra pede menos de 0,3 A (TX em 8,5 dBm).'),
        ('iPhone com Lightning', 'adaptador Lightning-USB para câmera. O simples libera ~100 mA e pode dizer '
         '"acessório requer muita energia". Use o modelo "para USB 3", com entrada de carga, ou um power bank.'),
        ('Power bank', 'serve em qualquer celular. Alguns desligam sozinhos com carga pequena: escolha um '
         'que fique ligado.'),
        ('O DRONE', 'nunca pelo celular: voa sempre com a LiPo dele.'),
    ]:
        maquina(c, xt, yy, t, 8.8, 'TipoN')
        yy = texto(c, xt + 6, yy - 12, d, W - MR - xt - 6, 8.3) - 6


def foto_prototipo(c):
    """A foto do prototipo montado, em preto e branco, como nas fotos dos manuais antigos."""
    nova_pagina(c, 'O VS-1 montado (foto)')
    y = titulo(c, ML, H - MT, 'O VS-1 MONTADO', 11)
    im = Image.open(FOTO_REAL)
    im = ImageOps.exif_transpose(im).convert('L')
    w0, h0 = im.size
    im = im.crop((int(w0 * 0.15), int(h0 * 0.05), int(w0 * 0.90), int(h0 * 0.92)))
    im = ImageOps.autocontrast(im, cutoff=1)
    im.thumbnail((1400, 1400))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=82)
    buf.seek(0)
    iw, ih = im.size
    ah = y - MB - 46
    aw = ah * iw / ih
    x = ML + 6
    c.setFillColor(Color(1, 1, 1))
    c.rect(x - 8, MB + 30, aw + 16, ah + 16, stroke=0, fill=1)          # borda branca de foto
    c.drawImage(ImageReader(buf), x, MB + 38, width=aw, height=ah)
    c.setStrokeColor(TINTA)
    c.setLineWidth(0.6)
    c.rect(x - 8, MB + 30, aw + 16, ah + 16, stroke=1, fill=0)
    maquina(c, x - 8, MB + 16, 'Foto 1 - protótipo montado no frame de palito, com as hélices impressas de 80 mm.', 8.2, 'Tipo')
    xt = x + aw + 34
    yy = titulo(c, xt, y, 'O QUE SE VÊ NA FOTO', 10)
    for t in [
        'No centro, a controladora ESP32 encaixada na placa de face única.',
        'Nas pontas, os 4 motores coreless 1020 colados nos braços de palito, com as hélices impressas.',
        'Na borda, o sonar HC-SR04 que mede a distância.',
        'Os fios vermelho e preto vão para a fonte de bancada (teste em MODO FONTE) ou para a bateria.',
        'Os dois capacitores eletrolíticos (C1 e C2) seguram a tensão quando os motores puxam corrente.',
    ]:
        yy = texto(c, xt, yy, '- ' + t, W - MR - xt, 8.6, recuo=8) - 4
    texto(c, xt, yy - 10, 'Antes de voar: fios presos (nada solto perto das hélices), BMI160 colado reto e '
          'bateria 1S de 70C ou mais.', W - MR - xt, 8.6)


def primeiro_uso(c):
    nova_pagina(c, 'Primeiro uso: gravar e ligar')
    y = titulo(c, ML, H - MT, 'GRAVAR O PROGRAMA (só na primeira vez ou numa versão nova)', 11)
    for i, p in enumerate([
        'No computador com Windows, abra a pasta "gravar" do pacote e dê dois cliques em GRAVAR.bat.',
        'Placa nova ou porta COM que não aparece: opção [6], instala o driver CP210x (pede administrador).',
        'TIRE A BATERIA do drone. O ESP32 fica na placa: o cabo USB alimenta ele sozinho. Com a bateria '
        'junto, o step-up e o USB brigam pelo 5 V.',
        'Cabo USB de DADOS (cabo só de carga não grava). Escolha [1] para o drone ou [2] para a terra.',
        'Se ficar parado em "Connecting...": segure BOOT no ESP32 (no C3: segure BOOT, aperte RESET, solte BOOT).',
        'Terminou com "Hard resetting": pronto. Opção [7] mostra as mensagens do ESP (monitor serial).',
    ], 1):
        y = texto(c, ML, y, f'{i}. {T(p)}', 450, 8.9, recuo=14) - 3
    yb = tabela(c, ML + 470, H - MT + 8, [('Opção', 46), ('O que faz', W - MR - ML - 516)], [
        ('[1]', 'grava o DRONE (ESP32 DevKit 38 pinos), arquivo completo a partir de 0x0'),
        ('[2]', 'grava a ESTAÇÃO TERRA (ESP32-C3 Super Mini)'),
        ('[3] [4]', 'apaga a memória do drone / da terra (use se der erro estranho)'),
        ('[5]', 'lista as portas USB/COM'),
        ('[6]', 'instala o driver USB CP2102 / CP210x'),
        ('[7]', 'monitor serial a 115200, sem reiniciar o ESP ao abrir'),
        ('[8]', 'drone em MODO FONTE: motores limitados (35% cada, 60% os 4) para testar com fonte de bancada'),
        ('[0]', 'sair'),
    ], fs=8.2)
    y = titulo(c, ML, min(y, yb) - 18, 'LIGAR PELA PRIMEIRA VEZ', 11)
    for i, p in enumerate([
        'Drone NIVELADO no chão. Ligue a bateria e não encoste: LED piscando rápido = calibrando (3 s).',
        'Plugue a terra no celular (página anterior). O LED dela acende quando acha o drone.',
        'Ajustes -> Wi-Fi -> VOASUL-TERRA, senha voar1234. No iPhone, desligue "Entrar automaticamente" nas '
        'outras redes e a "Assistência Wi-Fi": senão ele troca de rede sozinho porque esta não tem internet.',
        'Abra http://192.168.4.1. No topo deve aparecer o ponto verde e "pronto - desarmado".',
        'Virar app: no Safari, Compartilhar -> Adicionar à Tela de Início ("VoaSul"). Abre em tela cheia, '
        'deitado. No Chrome do Android: menu -> Instalar app.',
    ], 1):
        y = texto(c, ML, y, f'{i}. {T(p)}', W - ML - MR, 8.9, recuo=14) - 3
    carimbo(c, W - 140, 90, ['SEM BATERIA', 'PARA GRAVAR'], ang=-8, size=12)


def tela(c):
    nova_pagina(c, 'A tela de pilotagem')
    titulo(c, ML, H - MT, 'A TELA DE PILOTAGEM (celular deitado)', 11)
    x, y, w, h = ML + 10, 210, 470, 270
    c.setStrokeColor(TINTA)
    c.setLineWidth(2.2)
    c.roundRect(x, y, w, h, 26, stroke=1, fill=0)
    c.setLineWidth(0.8)
    c.roundRect(x + 22, y + 12, w - 44, h - 24, 6, stroke=1, fill=0)
    ix, iy, iw, ih = x + 22, y + 12, w - 44, h - 24
    # barra de cima
    c.line(ix, iy + ih - 30, ix + iw, iy + ih - 30)
    c.circle(ix + 12, iy + ih - 15, 4, stroke=1, fill=1)
    maquina(c, ix + 22, iy + ih - 18, 'pronto - desarmado', 7, 'Tipo')
    bx = ix + 116
    for nome, bw in [('ALT HOLD', 44), ('DESVIO', 36), ('POUSAR', 36), ('MOTORES', 42), ('SITE', 26), ('ARMAR', 44)]:
        c.roundRect(bx, iy + ih - 25, bw, 18, 3, stroke=1, fill=0)
        maquina(c, bx + bw / 2, iy + ih - 19, nome, 5.6, 'TipoN', alinha='centro', sobe=0.05)
        bx += bw + 4
    # manches
    for cx in (ix + 78, ix + iw - 78):
        c.circle(cx, iy + 92, 62, stroke=1, fill=0)
        c.circle(cx, iy + 92 if cx > ix + 200 else iy + 40, 15, stroke=1, fill=0)
    # telemetria no meio
    for i, t in enumerate(['roll  0.0', 'pitch 0.0', 'alt  0.00', 'bat  4.12', 'frente -']):
        maquina(c, ix + iw / 2, iy + 150 - i * 13, t, 6.8, 'Tipo', alinha='centro', sobe=0.05)
    maquina(c, ix + iw / 2, iy + 10, 'mensagens e avisos', 6.4, 'Tipo', alinha='centro', sobe=0.05)
    # chamadas numeradas
    def bola(px, py, n, tx, ty):
        c.setLineWidth(0.6)
        c.line(px, py, tx, ty)
        c.setFillColor(PAPEL)
        c.circle(tx, ty, 7, stroke=1, fill=1)
        maquina(c, tx, ty - 2.6, str(n), 7.5, 'TipoN', alinha='centro', sobe=0.05)
    bola(ix + 12, iy + ih - 15, 1, ix + 12, y + h + 22)
    bola(ix + 138, iy + ih - 7, 2, ix + 138, y + h + 22)
    bola(ix + 222, iy + ih - 7, 3, ix + 222, y + h + 22)
    bola(ix + 265, iy + ih - 7, 4, ix + 265, y + h + 22)
    bola(ix + 342, iy + ih - 7, 5, ix + 342, y + h + 22)
    bola(ix + 78, iy + 40, 6, x - 4, y + 60)
    bola(ix + iw - 78, iy + 92, 7, x + w + 6, y + 60)
    bola(ix + iw / 2 + 22, iy + 108, 8, x + w / 2 + 40, y - 18)
    legenda = [
        ('1', 'Ponto verde = terra e drone conversando. Ao lado: o que o drone faz agora e o rádio ("rádio 98%" ou "LONGO ALCANCE").'),
        ('2', 'ALT HOLD (aceso) segura a altura; DESVIO freia diante de parede pelo sonar da frente.'),
        ('3', 'POUSAR: desce a ~0,4 m/s e desliga sozinho ao tocar o chão.'),
        ('4', 'MOTORES: teste dos motores, só com o drone desarmado. SITE: o painel do piloto.'),
        ('5', 'ARMAR (os motores sobem um de cada vez, ~2 s). Armado, vira DESARMAR, que pede um 2o toque em 2 s (evita toque sem querer).'),
        ('6', 'Manche esquerdo: subir/descer (fica onde você soltar) e girar no eixo.'),
        ('7', 'Manche direito: inclinar para os lados e para frente/trás. Soltou, volta ao centro.'),
        ('8', 'Telemetria: atitude, altura, bateria, distância à frente, laço em Hz.'),
    ]
    tabela(c, ML + 510, H - MT + 8, [('No', 26), ('Função', W - MR - ML - 536)], legenda, fs=8.0)
    texto(c, ML, 150, 'Em pé, a página pede para deitar o celular. A primeira vez pelo Safari mostra a dica de '
          'instalar na Tela de Início; toque OK para fechar. A página só manda comandos depois que a '
          'telemetria do drone chega: ao reconectar, ela adota o estado do drone (se ele estava pousando '
          'sozinho, continua pousando) em vez de mandar "desarmar" no ar.', W - ML - MR, 8.8)


def operacao(c):
    nova_pagina(c, 'Pilotando: passo a passo')
    y = titulo(c, ML, H - MT, 'PILOTANDO', 11)
    passos = [
        'Bateria acima de 4,1 V, hélices certas (CW/CCW, pág. de ajustes), drone nivelado, você a 3 m.',
        'Throttle (manche esquerdo) TODO EMBAIXO. Toque ARMAR: os motores sobem um de cada vez (~2 s) e ficam em idle.',
        'Não arma se: throttle acima de 5%, inclinado mais de 25 graus, bateria abaixo de 3,50 V em repouso '
        'ou sem sinal. A mensagem do topo diz qual foi.',
        'Arme sempre com um toque NOVO. Se o sinal cair e voltar, ou depois de um pouso automático, o drone '
        'não se rearma sozinho.',
        'ALT HOLD ligado: manche esquerdo no meio = segura a altura; acima sobe, abaixo desce (até 0,8 m/s).',
        'ALT HOLD desligado (manual): o throttle é direto. Só para quem já voa bem.',
        'DESVIO: o nariz não abaixa mais que 10 graus e o sonar da frente freia; a ~0,5 m ele para.',
        'Pousar: toque POUSAR ou desça devagar até tocar. Ele desarma sozinho no chão.',
        'Emergência: DESARMAR + 2o toque corta os motores NA HORA, mesmo no ar. Ele cai.',
    ]
    for i, p in enumerate(passos, 1):
        y = texto(c, ML, y, f'{i}. {T(p)}', 470, 8.8, recuo=14) - 3
    y = titulo(c, ML, y - 10, 'CHECKLIST ANTES DE CADA VOO', 11)
    for item in ['bateria em 4,1 V ou mais', 'hélices firmes e nos motores certos (CW / CCW)',
                 'nada solto: fio, fita, velcro', 'celular na VOASUL-TERRA e telemetria chegando',
                 'você a 3 m, com o polegar pronto para baixar o throttle']:
        c.setStrokeColor(TINTA)
        c.setLineWidth(0.8)
        c.rect(ML + 4, y - 2, 9, 9, stroke=1, fill=0)
        maquina(c, ML + 22, y, item, 9.0)
        y -= 16
    xt = ML + 500
    yy = titulo(c, xt, H - MT, 'LED DE ESTADO (GPIO 2)', 11)
    yb = tabela(c, xt, yy + 8, [('Piscada', 92), ('Estado', W - MR - xt - 92)],
                [('80 ms', 'calibrando: NÃO ENCOSTE'), ('400 ms', 'pronto, desarmado'),
                 ('1 s', 'armado, em voo'), ('150 ms', 'pousando sozinho'), ('40 ms', 'falha: ver Serial')], fs=8.2)
    yy = titulo(c, xt, yb - 22, 'LED DA ESTAÇÃO TERRA', 11)
    texto(c, xt, yy, 'Aceso: drone respondendo. Piscando: sem sinal do drone (ligado? longe? outro canal?).',
          W - MR - xt, 8.4)


def teste_motores(c):
    nova_pagina(c, 'Teste dos motores pelo celular')
    y = titulo(c, ML, H - MT, 'TESTE DOS MOTORES (botão MOTORES, só desarmado)', 11)
    col = (W - ML - MR - 30) / 2
    for i, (t, d) in enumerate([
        ('MODO SENTIDO  -  SEM HÉLICE, até 30%',
         'Para conferir se cada motor gira e para que lado. Tire as 4 hélices, marque "Tirei as 4 '
         'hélices", escolha a força (5 a 30%) e SEGURE o botão do motor: FR, RR, RL, FL ou OS 4 JUNTOS. '
         'Soltou, parou.'),
        ('MODO FORÇA TOTAL  -  COM HÉLICE, até 95%',
         'Para medir o empuxo na balança (fase 8). Drone de cabeça para baixo, preso em cima de um peso, '
         'ninguém perto. Marque "O drone está PRESO...". Acima de 30% vale por 3 s seguidos: depois para '
         'e pede para soltar e apertar de novo (motor coreless esquenta).'),
    ]):
        x = ML + i * (col + 30)
        maquina(c, x, y, t, 9.4, 'TipoN')
        texto(c, x + 6, y - 14, d, col - 6, 8.9)
    y -= 112
    y = titulo(c, ML, y, 'O QUE O DRONE FAZ SOZINHO DURANTE O TESTE', 11)
    tabela(c, ML, y, [('Proteção', 210), ('Como funciona', W - ML - MR - 210)], [
        ('Só desarmado', 'pacote de teste com o drone armado é ignorado; armar encerra o teste'),
        ('Rampa', 'a força sobe no máximo 150% por segundo (0 a 95% em ~0,6 s): sem pico de corrente que '
                  'reinicie o ESP. Para baixo é na hora.'),
        ('Soltou o botão / caiu o sinal', 'sem pacote de teste por 0,4 s: o motor para'),
        ('3 s em força alta', 'acima de 30%, para depois de 3 s seguidos; solte e aperte de novo'),
        ('Bateria', 'bloqueia só abaixo de 3,0 V já descontada a queda da carga ("teste bloqueado: bateria '
                    'abaixo de 3,0 V"). Motor puxando a tensão para baixo não interrompe mais o teste.'),
        ('Telas', 'topo mostra "teste: motor FR" etc. O comando de voo não é mandado durante o teste.'),
    ], fs=8.3)
    texto(c, ML, 112, 'Motor que não gira no teste mas gira com 3 V direto nele: o defeito está no driver '
          '(MOSFET Q, resistor de porta ou solda). Meça a porta do MOSFET daquele motor com o botão apertado: '
          'deve subir; ver guia de defeitos.', W - ML - MR - 180, 8.6)
    carimbo(c, W - 120, 95, ['SEM HÉLICE', 'ATÉ 30%'], ang=10, size=12)


def modo_fonte(c):
    nova_pagina(c, 'Bancada com fonte: MODO FONTE')
    y = titulo(c, ML, H - MT, 'TESTAR COM FONTE DE BANCADA  -  MODO FONTE (GRAVAR.bat opção [8])', 11)
    col = (W - ML - MR - 30) / 2
    y = texto(c, ML, y, 'Para testar o drone com uma fonte de bancada no lugar da bateria. Fonte de laboratório '
              'costuma entregar só 1 a 3 A, e os 4 motores no máximo pedem 6 a 12 A: sem limite, a fonte entra '
              'em limite de corrente, a tensão despenca e o ESP32 reinicia. O MODO FONTE segura os motores dentro '
              'do que ela aguenta. Ele NÃO VOA: para voar, grave de novo a opção [1].', W - ML - MR, 8.9) - 6
    ya = titulo(c, ML, y, 'O QUE O MODO FONTE LIMITA', 10)
    ya = tabela(c, ML, ya, [('Limite', 120), ('Valor', col - 120)], [
        ('Cada motor', 'no máximo 35% de PWM (FONTE_MAX_DUTY)'),
        ('Os 4 somados', 'no máximo 60% (FONTE_MAX_SOMA): o que sobra para um falta para o outro'),
        ('Subida', '0 a 35% em ~0,9 s (FONTE_RAMPA): motor parado puxa quase a corrente de travado'),
        ('Onde vale', 'em tudo que liga motor: armar, voar e a tela MOTORES. Direto no PWM, nada passa por cima'),
        ('Na tela', 'a mensagem fica "pronto - desarmado (MODO FONTE: motores limitados)"'),
    ], fs=8.0)
    texto(c, ML, ya - 12, 'O PWM limita a corrente MÉDIA, não os pulsos. Um capacitor de 470 a 1000 uF (10 V ou mais, '
          '- no GND) na entrada da placa faz a fonte ver a média. Os limites ficam em include/config.h.',
          col, 8.3)
    xb = ML + col + 30
    yb = titulo(c, xb, y, 'COMO LIGAR A FONTE', 10)
    for i, p in enumerate([
        'Saída da fonte DESLIGADA. Ajuste 4,0 V. Corrente: botão AMPS em HI e CURRENT no máximo.',
        'Fios no lugar da bateria (J1). Confira a polaridade 2 vezes: invertido queima o ESP32 e os MOSFETs.',
        'Fio grosso e curto: garra de teste fina perde tensão com 2 a 3 A.',
        'Ligue a saída. Meça NA PLACA: perto de 4 V. Nunca acima de 4,2 V medido na placa.',
        'Primeiro sem hélice, um motor de cada vez pela tela MOTORES. Anote a corrente de cada um.',
    ], 1):
        yb = texto(c, xb, yb, f'{i}. {T(p)}', col, 8.6, recuo=14) - 2
    y2 = min(ya - 52, yb) - 10
    y2 = titulo(c, ML, y2, 'LENDO O VISOR DA FONTE', 10)
    tabela(c, ML, y2, [('O que aparece', 250), ('Significa', 230), ('O que fazer', W - ML - MR - 480)], [
        ('motores parados: ~0,01 A, luz C.V. (verde)', 'placa boa, sem curto', 'pode testar os motores'),
        ('motores parados: mais de 0,3 A', 'curto: MOSFET em curto ou diodo invertido', 'desligar; o MOSFET que esquentou é o culpado'),
        ('girando: luz C.C. (vermelha) e a tensão cai', 'a fonte bateu no limite de corrente', 'AMPS em HI, CURRENT no máximo; menos força na tela'),
        ('com a fonte tudo gira e nada reinicia', 'a placa está boa: o problema era a bateria', 'bateria 1S 70C+, conector BT2.0 / XT30'),
        ('com a fonte também cai ou reinicia', 'defeito na placa (fusível, MOSFET, fiação)', 'ver Guia de pesquisa de defeitos'),
    ], fs=7.8, entre=9.4, pad=2.6)
    carimbo(c, W - 120, 80, ['MODO FONTE', 'NÃO VOA'], ang=-10, size=12)


def seguranca(c):
    nova_pagina(c, 'Segurança automática e bateria')
    y = titulo(c, ML, H - MT, 'O QUE O DRONE FAZ SOZINHO', 11)
    yb = tabela(c, ML, y, [('Situação', 150), ('Reação', 300)], [
        ('Sinal perdido 0,4 s', 'pousa devagar (~0,4 m/s) e desarma no chão; o sinal voltando não cancela '
                                'o pouso nem rearma'),
        ('Bateria crítica', 'no ar: abaixo de 3,35 V (compensada) por 2 s, pousa sozinho. No chão, logo '
                            'depois de armar: tolera 10 s, depois desarma e avisa'),
        ('Capotou', 'mais de 70 graus por 0,4 s: corta os motores'),
        ('IMU parou', 'o BMI160 parou de responder: corta os motores'),
        ('Reiniciou sozinho', 'a tela avisa o motivo (ex.: "queda de energia") e quantas vezes'),
        ('Pouso demorado', 'tempo esgotado no pouso: desarma ("pouso: tempo esgotado")'),
        ('Pacote estranho', 'ignorado: lixo no rádio não segura o failsafe'),
    ], fs=8.2)
    xt = ML + 478
    yy = titulo(c, xt, H - MT, 'BATERIA LiPo 1S', 11)
    yb2 = tabela(c, xt, yy + 8, [('Tensão', 70), ('Significa', W - MR - xt - 70)], [
        ('4,20 V', 'cheia'),
        ('4,10 V', 'mínimo para começar a voar'),
        ('3,55 V', 'aviso'),
        ('3,50 V', 'abaixo disso (em repouso) não arma'),
        ('3,35 V', 'crítica: no ar pousa sozinho; no chão tolera 10 s'),
        ('3,0 V', 'teste de motor bloqueado; não descarregue abaixo'),
        ('3,8 V', 'para guardar por mais de uma semana'),
    ], fs=8.2)
    yy = titulo(c, xt, yb2 - 20, 'CUIDADOS', 11)
    for t in ['Bateria de 70C ou mais. Com menos, a tensão despenca quando os motores puxam e o ESP32 reinicia.',
              'Carregador próprio de 1S (4,20 V), em cima de superfície que não queima, olhando.',
              'Estufada, furada ou quente: não use. Descarte em ponto de coleta, nunca no lixo.',
              'Desligue a bateria ao terminar: o ESP32 continua puxando corrente.']:
        yy = texto(c, xt, yy, '- ' + t, W - MR - xt, 8.5, recuo=8) - 2
    y = titulo(c, ML, yb - 22, 'SE A CONEXÃO CAI E VOLTA', 11)
    y = texto(c, ML, y, 'Terra e drone falam por duas rotas de rádio ao mesmo tempo: a normal e a de LONGO '
              'ALCANCE. Cada pacote é confirmado; se a normal falha, o seguinte vai pelas duas e a melhor vira '
              'a principal. O topo da tela mostra "rádio 98%" (normal) ou "LONGO ALCANCE 91%".', 450, 8.6) - 4
    texto(c, ML, y, 'Se mesmo assim cai e volta, quase sempre é o ESP32 do drone REINICIANDO por queda de '
          'tensão quando os motores puxam corrente (a tela mostra "o drone reiniciou: queda de energia"): '
          'nenhum rádio resolve isso. Fio grosso e curto da bateria direto em J1, capacitor C2 no pino 5V, '
          'bateria carregada e 70C ou mais. No celular: desligue a Assistência Wi-Fi e a entrada automática.',
          450, 8.6)


def painel_site(c):
    nova_pagina(c, 'Painel do piloto no site')
    y = titulo(c, ML, H - MT, 'PAINEL DO PILOTO  -  voasul.com.br/perfil/SEU-NOME/', 11)
    for i, p in enumerate([
        'Abra voasul.com.br/perfil/ seguido do seu nome de usuário (ex.: /perfil/joao/). Não tem senha nem '
        'cadastro: os dados ficam guardados SÓ naquele celular.',
        'Registre o drone: apelido, número de série e peças. A página do drone fica em '
        '/perfil/SEU-NOME/controle-drone/registro-drone.',
        'Ela traz o roteiro "Ligue o drone -> Plugue a terra -> Troque o Wi-Fi -> Abra o controle", o checklist '
        'e o botão que abre a tela de pilotagem (192.168.4.1).',
        'Na tela de pilotagem, o botão SITE volta ao painel. O voo é anotado no diário: duração, bateria no '
        'início e no fim.',
        'Cópia de segurança: o painel exporta um arquivo com os seus dados. Trocou de celular ou limpou o '
        'navegador: importe o arquivo.',
        'Para usar o site, o celular precisa sair da rede do drone e voltar para a internet.',
    ], 1):
        y = texto(c, ML, y, f'{i}. {T(p)}', W - ML - MR - 220, 9.0, recuo=14) - 4
    carimbo(c, W - 150, H - 150, ['DADOS SÓ', 'NO CELULAR'], ang=-10, size=12)


# =============================================================== PARTE II - extras de servico

DESCR = {
    'MODO_FONTE': '1 = motores limitados para testar com fonte de bancada (GRAVAR.bat [8])',
    'VBAT_TOLERA_CHAO_MS': 'no chão, logo depois de armar, tolera bateria crítica por isto (ms)',
    'DRONE_TX_POWER': 'potência do rádio do drone (menor = pico de corrente menor)',
    'RADIO_LONGO_ALCANCE': '1 = rota de longo alcance (LR) ligada',
    'SONAR_MIN_M': 'leitura mínima válida do sonar (m)',
    'SONAR_MAX_M': 'leitura máxima válida do sonar (m)',
    'SONAR_MAX_TILT_DEG': 'acima desta inclinação o sonar de baixo é ignorado',
    'HTTP_PORT': 'porta da página de pilotagem',
    'FLOW_MAX_HEIGHT_M': 'acima disso o fluxo óptico é ignorado',
    'FLOW_I_LIMIT_DEG': 'limite do integrador do fluxo óptico (graus)',
    'MOTOR_TEST_MAX': 'teto do teste pela página (= MOTOR_MAX)',
    'MOTOR_TEST_ALTO': 'acima disso é teste de empuxo (com hélice)',
    'MOTOR_TEST_ALTO_MS': 'tempo máximo seguido em potência alta (ms)',
    'MOTOR_SLEW_UP': 'subida máxima do throttle comum (por segundo)',
    'VBAT_DIV_R2': 'resistor de baixo do divisor (ohm)',
    'VBAT_WARN_V': 'aviso de bateria (V)',
    'VBAT_CRITICAL_V': 'crítica: pousa sozinho (V, compensada)',
    'TEM_SONAR': '1 = sonares instalados',
    'TEM_IR': '0 = FC-51 laterais desligados',
    'IR_ACTIVE_LOW': 'saída do FC-51 vai a 0 quando vê',
    'LOOP_HZ': 'frequência do laço de controle',
    'LOOP_PERIOD_US': 'período do laço (us)',
    'WIFI_ONLY_11B': 'rede reserva só em 802.11b (alcance)',
    'HTTP_PORT': 'página de pilotagem',
    'WS_PORT': 'WebSocket (comandos e telemetria)',
    'UDP_PORT': 'comandos por UDP (alternativa)',
    'RADIO_ID': 'prefixo dos comandos no ESP-NOW',
    'TELE_ID': 'prefixo da telemetria no ESP-NOW',
    'RADIO_TIMEOUT_MS': 'terra: sem telemetria -> "sem sinal"',
    'MAX_ANGLE_DEG': 'inclinação máxima pedida pelo manche',
    'MAX_YAW_RATE_DPS': 'guinada máxima (graus/s)',
    'PID_I_LIMIT': 'limite do integrador (rate)',
    'PID_OUT_LIMIT': 'limite da saída do PID (rate)',
    'PID_D_LPF_HZ': 'filtro do termo D (Hz)',
    'PID_ANGLE_KP': 'malha de ângulo: graus/s por grau',
    'PID_ANGLE_MAX_DPS': 'teto da velocidade pedida pela malha de ângulo',
    'PID_ALT_KP': 'altura: m/s por m de erro',
    'PID_ALT_VZ_KP': 'velocidade vertical: P',
    'PID_ALT_VZ_KI': 'velocidade vertical: I',
    'PID_ALT_VZ_KD': 'velocidade vertical: D',
    'ALT_HOLD_MAX_VZ': 'subida/descida máx. em ALT HOLD (m/s)',
    'ALT_THROTTLE_SPAN': 'faixa de throttle que o ALT HOLD usa',
    'AHRS_MAHONY_KP': 'filtro de Mahony: confiança no acelerômetro',
    'AHRS_MAHONY_KI': 'filtro de Mahony: correção do giro',
    'AVOID_MAX_FWD_TILT_DEG': 'com DESVIO: nariz abaixa no máximo isto',
    'AVOID_MAX_TILT_DEG': 'freio: inclinação máxima',
    'AVOID_IR_TILT_DEG': 'empurrão lateral do IR (se ligado)',
    'FLOW_SWAP_XY': 'fluxo óptico: troca os eixos',
    'FLOW_LPF_HZ': 'filtro do fluxo óptico (Hz)',
}
for _e in ('ROLL', 'PITCH', 'YAW'):
    for _k in ('KP', 'KI', 'KD'):
        DESCR.setdefault(f'PID_RATE_{_e}_{_k}', f'PID de velocidade angular, {_e.lower()}: {_k[1]}')


def parametros_lidos():
    """Le include/config.h: (secao, nome, valor, comentario) de cada #define."""
    sec, out = '', []
    for ln in open(os.path.join(DRONE, 'include', 'config.h'), encoding='utf-8'):
        s = ln.strip()
        if s.startswith('// ----') and s.strip('-/ '):
            sec = s.strip('-/ ').strip()
            continue
        if not s.startswith('#define'):
            continue
        corpo, _, com = s[7:].partition('//')
        partes = corpo.split(None, 1)
        nome, valor = partes[0], (partes[1].strip() if len(partes) > 1 else '')
        out.append((sec, nome, valor, com.strip() or DESCR.get(nome, '')))
    return out


def parametros(c):
    ps = parametros_lidos()
    por_pag = 32
    paginas = [ps[i:i + por_pag] for i in range(0, len(ps), por_pag)]
    larg = (W - ML - MR - 16) / 2
    cols = [('Nome', 128), ('Valor', 62), ('Função', larg - 190)]
    for k, grupo in enumerate(paginas):
        nova_pagina(c, 'Parâmetros do firmware (include/config.h)' if k == 0 else None)
        titulo(c, ML, H - MT, T('PARÂMETROS DO FIRMWARE  -  include/config.h  ({a} de {b})').format(a=k + 1, b=len(paginas)), 11)
        meio = (len(grupo) + 1) // 2
        for j, metade in enumerate((grupo[:meio], grupo[meio:])):
            linhas = [(n, v.replace('f', '') if v[:1].isdigit() or v[:1] == '-' else v, d) for _, n, v, d in metade]
            tabela(c, ML + j * (larg + 16), H - MT - 18, cols, linhas, fs=6.6, fcab=6.6, pad=2.4, cab_alt=14)
        if k == len(paginas) - 1:
            texto(c, ML, MB + 16, T('Tabela tirada automaticamente do arquivo ({n} parâmetros). Mudou um '
                  'valor: grave de novo (pág. de gravação). Pinos: include/board_esp32.h.').format(n=len(ps)),
                  W - ML - MR, 8.2)


def protocolo(c):
    nova_pagina(c, 'Protocolo de comunicação')
    y = titulo(c, ML, H - MT, 'PROTOCOLO DE COMUNICAÇÃO', 11)
    y = texto(c, ML, y, 'Celular -> Wi-Fi (rede VOASUL-TERRA, canal 1, página na porta 80, WebSocket na 81) -> '
              'terra -> ESP-NOW no canal 1 -> drone, por DUAS ROTAS: N = normal (1 Mbps, interface AP) e L = '
              'longo alcance (Long Range 250 kbps, interface STA). Quadro: VS2: (comando) ou VT2: (telemetria) '
              '+ rota + S<sequência>: + texto, ex. VS2:NS1234:C,0,0,0,0.54,3. Manda pela rota principal, 1 em 5 '
              'também pela outra (medição); falhou ou entregando menos de 80%: pelas duas. Quem recebe descarta '
              'cópia e pacote atrasado pela sequência. O drone manda VH2:<endereço STA> 1 vez por segundo para '
              'abrir a rota L. Sem comando do celular, a terra manda P (presença) 10 vezes por segundo e o drone '
              'responde com telemetria. Terra e drone precisam da mesma versão (VS2).', W - ML - MR, 8.2) - 6
    maquina(c, ML, y, 'COMANDO DE VOO (50 por segundo)', 9.4, 'TipoN')
    maquina(c, ML + 8, y - 15, 'C,roll,pitch,yaw,throttle,flags        ex.: C,0.000,-0.120,0.000,0.540,3', 9.0, 'Tipo')
    yb = tabela(c, ML + 8, y - 24, [('Campo', 80), ('Faixa', 70), ('Significado', 230)], [
        ('roll', '-1 a 1', 'direita positivo (x 25 graus)'),
        ('pitch', '-1 a 1', 'nariz para cima positivo'),
        ('yaw', '-1 a 1', 'girar à direita (x 180 graus/s)'),
        ('throttle', '0 a 1', 'potência / altura no ALT HOLD'),
        ('flags', '0 a 255', '1 armar, 2 ALT HOLD, 4 DESVIO, 8 POUSAR'),
    ], fs=7.8)
    maquina(c, ML, yb - 18, 'TESTE DE MOTOR (50 por segundo, só desarmado)', 9.4, 'TipoN')
    maquina(c, ML + 8, yb - 33, 'M,motor,força        ex.: M,4,0.30', 9.0, 'Tipo')
    texto(c, ML + 8, yb - 47, 'motor 0 FR, 1 RR, 2 RL, 3 FL, 4 os quatro; força 0 a 0,95. Recebe M: '
          'o comando conta como desarmado.', 380, 8.4)
    xt = ML + 420
    maquina(c, xt, y, 'TELEMETRIA (10 por segundo, JSON)', 9.4, 'TipoN')
    tabela(c, xt, y - 8, [('Campo', 46), ('Significado', W - MR - xt - 46)], [
        ('r p y', 'roll, pitch, yaw (graus)'),
        ('alt vz', 'altura (m) e velocidade vertical (m/s)'),
        ('vb', 'bateria (V)'),
        ('armed', '1 armado'),
        ('snr', '1 altura pelo sonar, 0 pelo barômetro'),
        ('fr', 'sonar da frente (m), -1 nada'),
        ('ir', 'bit 1 esquerdo, bit 2 direito; -1 IR desligado'),
        ('hz', 'laço de controle medido (Hz)'),
        ('st', 'mensagem de estado (até 48 letras)'),
        ('rr rn', 'motivo do último reinício e contagem'),
    ], fs=7.8)
    texto(c, ML, MB + 30, 'Regras de validação: comando com campo a menos, hexadecimal, "nan"/"inf" ou lixo no fim '
          'é descartado inteiro e NÃO conta como sinal (não segura o failsafe). Valores fora da faixa são '
          'limitados. Sem pacote válido por 0,4 s: pouso automático.', W - ML - MR, 8.4)


def gravar_compilar(c):
    nova_pagina(c, 'Compilar, gravar e simular')
    y = titulo(c, ML, H - MT, 'COMPILAR E GRAVAR PELO CÓDIGO-FONTE', 11)
    linhas_cmd = [
        ('pio run -e esp32dev -t upload', 'compila e grava o DRONE'),
        ('pio run -e terra -t upload', 'compila e grava a ESTAÇÃO TERRA (ESP32-C3)'),
        ('pio device monitor -b 115200', 'mensagens do ESP'),
        ('cd test && make sim', 'roda os 24 cenários do simulador (./sim_bin 30 = 720 rodadas)'),
        ('cd test && make sim_ir', 'mesmo ensaio com os IR ligados (TEM_IR 1)'),
        ('cd test && make rotas', 'as duas rotas de rádio contra rádio simulado com perda'),
        ('pio run -e esp32dev_fonte -t upload', 'drone em MODO FONTE (motores limitados; = GRAVAR.bat [8])'),
        ('cd test && make check', 'testes de lógica, rotas de rádio e o limite do MODO FONTE'),
        ('esptool merge-bin ...', 'gera os .bin COMPLETOS (0x0) que o GRAVAR.bat usa'),
    ]
    yb = tabela(c, ML, y, [('Comando (pasta drone/)', 230), ('Para que serve', 230)], linhas_cmd, fs=8.2)
    y = titulo(c, ML, yb - 22, 'ONDE FICA CADA COISA', 11)
    tabela(c, ML, y, [('Pasta / arquivo', 160), ('Conteúdo', 300)], [
        ('include/config.h', 'todos os ajustes (tabela das páginas anteriores)'),
        ('include/board_esp32.h', 'pinos do drone'),
        ('src/main.cpp', 'máquina de estados: calibra, arma, voa, pousa, proteções'),
        ('src/receiver.cpp', 'rádio do drone (ESP-NOW, rede reserva, WebSocket)'),
        ('include/rotas.h', 'as duas rotas de rádio e o filtro de sequência'),
        ('src/webui.h', 'a página de pilotagem (HTML e JavaScript)'),
        ('src/terra/terra.cpp', 'a estação terra'),
        ('test/sim', 'simulador: o firmware real contra um drone virtual'),
        ('gravar/', 'GRAVAR.bat, driver e binários prontos'),
    ], fs=8.2)
    xt = ML + 500
    yy = titulo(c, xt, H - MT, 'BIBLIOTECAS', 11)
    yy = texto(c, xt, yy, 'Nenhuma além do núcleo Arduino do ESP32. Os sensores são lidos direto nos registradores '
               'e o WebSocket (com SHA-1) é próprio: nada muda quando uma biblioteca é atualizada.',
               W - MR - xt, 8.6) - 10
    yy = titulo(c, xt, yy, 'PARTIÇÃO E VELOCIDADE', 11)
    texto(c, xt, yy, 'Drone: partição huge_app, gravação a 921600. Terra: USB CDC no boot (a porta COM é o '
          'próprio USB do C3). Compilado com -O2 e constantes em float (o ESP32 não tem double em hardware).',
          W - MR - xt, 8.6)


# =============================================================== PARTE III - listagem

LISTAGEM = ['platformio.ini', 'include/config.h', 'include/board_esp32.h', 'include/platform.h', 'src/platform.cpp',
            'src/main.cpp', 'include/receiver.h', 'src/receiver.cpp', 'include/protocol.h', 'src/protocol.cpp',
            'include/rotas.h', 'src/webui.h', 'include/websocket.h', 'src/websocket.cpp', 'include/sha1.h', 'src/sha1.cpp',
            'include/motors.h', 'src/motors.cpp', 'include/battery.h', 'src/battery.cpp', 'include/ahrs.h',
            'src/ahrs.cpp', 'include/bmi160.h', 'src/bmi160.cpp', 'include/bmp280.h', 'src/bmp280.cpp',
            'include/altitude.h', 'src/altitude.cpp', 'include/pid.h', 'src/pid.cpp', 'include/rangefinder.h',
            'src/rangefinder.cpp', 'include/avoidance.h', 'src/avoidance.cpp', 'include/opticalflow.h',
            'src/opticalflow.cpp', 'src/terra/terra.cpp', 'include/board_host.h', 'include/board_pico.h']
LISTA_PAG = []          # (arquivo, linhas, pagina 1-based)
FORMULARIO = Color(0.972, 0.968, 0.940)
ZEBRA = Color(0.84, 0.92, 0.84)
FITA = Color(0.16, 0.17, 0.22)
TROCA = {'■': '#', '□': 'o', '\t': '    '}


def listagem(c):
    fs, lh = 6.1, 7.0
    xl0, xl1 = 40, W - 40              # area entre as tiras de trator
    gap = 16
    larg_col = (xl1 - xl0 - gap) / 2
    cw = pdfmetrics.stringWidth('M', 'Tipo', fs)
    ncar = int((larg_col - 6 * cw) / cw)
    y_top, y_bot = H - 44, 30
    nlin = int((y_top - y_bot) / lh)
    # monta a fita de linhas: (numero, texto, tipo)
    fita = []
    for arq in LISTAGEM:
        cam = os.path.join(DRONE, arq)
        src = open(cam, encoding='utf-8').read().rstrip('\n').split('\n')
        fita.append(('', f"==== {arq}  ({len(src)} {T('linhas')}) " + '=' * 60, 'cab', arq, len(src)))
        for i, ln in enumerate(src, 1):
            for a, b in TROCA.items():
                ln = ln.replace(a, b)
            ln = ln.rstrip()
            pedacos = [ln[k:k + ncar] for k in range(0, max(len(ln), 1), ncar)] or ['']
            for j, p in enumerate(pedacos):
                fita.append((f'{i:4d}' if j == 0 else '   +', p, 'cod', arq, 0))
        fita.append(('', '', 'cod', arq, 0))
    fita.append(('', '**** FIM DA LISTAGEM ****  include/icone.h (imagem do ícone, 66 linhas de bytes) não impressa',
                 'cab', None, 0))
    por_pag = 2 * nlin
    total_pag = (len(fita) + por_pag - 1) // por_pag
    for k in range(total_pag):
        nova_pagina(c, None, furos=False)
        # papel continuo por cima do papel envelhecido
        c.setFillColor(FORMULARIO)
        c.rect(0, 0, W, H, stroke=0, fill=1)
        for r in range(0, nlin, 6):
            yy = y_top - r * lh - 3 * lh + lh * 0.72
            c.setFillColor(ZEBRA)
            c.rect(xl0 - 6, yy, xl1 - xl0 + 12, 3 * lh, stroke=0, fill=1)
        # tiras de trator com picote
        c.setStrokeColor(Color(0.55, 0.55, 0.5))
        c.setLineWidth(0.4)
        c.setDash(1.5, 1.5)
        c.line(30, 0, 30, H)
        c.line(W - 30, 0, W - 30, H)
        c.setDash()
        yh = 12
        while yh < H:
            for xh in (15, W - 15):
                c.setFillColor(Color(0.80, 0.79, 0.75))
                c.circle(xh, yh, 4.6, stroke=0, fill=1)
                c.setFillColor(Color(0.99, 0.99, 0.98))
                c.circle(xh + 0.4, yh - 0.3, 3.9, stroke=0, fill=1)
            yh += 18
        # cabecalho da impressora e numero da folha
        bloco = fita[k * por_pag:(k + 1) * por_pag]
        arq_atual = next((f[3] for f in bloco if f[3]), '')
        c.setFillColor(FITA)
        c.setFont('TipoN', 7.4)
        c.drawString(xl0, H - 26, f"VOASUL VS-1   {T('LISTAGEM DO PROGRAMA')}   FIRMWARE 01/12/2026   {arq_atual}")
        c.drawRightString(xl1, H - 26, f"{T('FOLHA')} {k + 1:03d} / {total_pag:03d}")
        c.setFont('Tipo', 7)
        c.drawCentredString(W / 2, 14, f'- {len(PAGINAS)} -')
        for i, (num, s, tipo, arq, nl) in enumerate(bloco):
            col, row = divmod(i, nlin)
            x = xl0 + col * (larg_col + gap)
            y = y_top - row * lh
            if tipo == 'cab':
                if arq:
                    LISTA_PAG.append((arq, nl, len(PAGINAS)))
                c.setFillColor(FITA)
                c.setFont('TipoN', fs)
                c.drawString(x, y, s[:ncar + 6])
                continue
            # fita da impressora: tinta varia um pouco de linha para linha
            a = rnd.uniform(0.78, 0.95)
            c.setFillColor(Color(FITA.red, FITA.green, FITA.blue, alpha=a))
            c.setFont('Tipo', fs)
            c.drawString(x, y, num)
            c.drawString(x + 6 * cw, y, s)


def parte3_sumario(doc, pagina_idx):
    """Sumario dos arquivos na folha de rosto da parte III (escrito depois, quando ja ha paginas)."""
    pg = doc[pagina_idx]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    x0, y0 = ML + 40, H * 0.52 - 92
    porcol = (len(LISTA_PAG) + 2) // 3
    for i, (arq, nl, p) in enumerate(LISTA_PAG):
        col, row = divmod(i, porcol)
        x = x0 + col * 236
        y = y0 - row * 11.4
        maquina(c, x, y, arq, 7.6, 'Tipo', sobe=0.08)
        maquina(c, x + 196, y, f'{p:>3}', 7.6, 'Tipo', alinha='dir', sobe=0.08)
    c.save()
    buf.seek(0)
    pg.show_pdf_page(pg.rect, fitz.open('pdf', buf.read()), 0)


# =============================================================== encarte: calculos
# Folhas avulsas para grampear entre a 70 (fim da listagem) e a 71 (Anotacoes do tecnico)
# de um manual ja impresso: numeradas 70-A a 70-J, o resto da numeracao nao muda.

ENC_ROTULOS = ['70-A', '70-B', '70-C', '70-D', '70-E', '70-F', '70-G', '70-H', '70-I', '70-J']
ENC_FS = 9.4


def conta(c, x, y, linhas, larg, fs=9.0):
    """Quadro de conta: linhas em tipo fixo, fundo claro, como o rascunho do engenheiro."""
    entre = fs * 1.40
    h = len(linhas) * entre + 8
    c.setStrokeColor(TINTA)
    c.setLineWidth(0.7)
    c.setFillColor(Color(1, 1, 1, alpha=0.4))
    c.rect(x, y - h, larg, h, stroke=1, fill=1)
    yy = y - 4 - fs
    for ln in linhas:
        maquina(c, x + 6, yy, ln, fs, 'Tipo', sobe=0.1)
        yy -= entre
    return y - h - 15


def rotulado(c, x, y, rot, s, larg, fs=ENC_FS):
    """Paragrafo que comeca com um rotulo em negrito na mesma linha (O QUE E: ...)."""
    rot = T(rot) + ' '
    wr = pdfmetrics.stringWidth(rot, 'TipoN', fs)
    maquina(c, x, y, rot, fs - 0.3, 'TipoN', trad=False)
    palavras = T(s).split(' ')
    prim = ''
    while palavras and pdfmetrics.stringWidth((prim + ' ' + palavras[0]).strip(), 'Maquina', fs) <= larg - wr:
        prim = (prim + ' ' + palavras.pop(0)).strip()
    maquina(c, x + wr, y, prim, fs, trad=False)
    y -= fs * 1.42
    if palavras:
        y = texto(c, x, y, ' '.join(palavras), larg, fs)
    return y - 5


def selo_peso(c, xd, y, nivel):
    """Selinho vermelho no fim do titulo: PESO ALTO / MEDIO / BAIXO."""
    s = T('PESO ' + nivel)
    w = pdfmetrics.stringWidth(s, 'Grotesca', 7.4) + 10
    c.saveState()
    c.setStrokeColor(Color(CARIMBO.red, CARIMBO.green, CARIMBO.blue, alpha=0.8))
    c.setFillColor(Color(CARIMBO.red, CARIMBO.green, CARIMBO.blue, alpha=0.8))
    c.setLineWidth(1.1)
    c.roundRect(xd - w, y - 3, w, 12, 3, stroke=1, fill=0)
    c.setFont('Grotesca', 7.4)
    c.drawCentredString(xd - w / 2, y, s)
    c.restoreState()


def secao(c, x, y, larg, num, nome, nivel, oque, porque, como, linhas=None, extra=None, peso=''):
    """Uma conta completa: O QUE E, POR QUE CALCULAR, COMO CHEGAR (+ quadro/tabela), PESO NO DRONE."""
    maquina(c, x, y, f'{num}. ' + T(nome), 10.6, trad=False)
    sublinha(c, x, x + min(larg - 80, pdfmetrics.stringWidth(f'{num}. ' + T(nome), 'Maquina', 10.6)), y - 2.6)
    selo_peso(c, x + larg, y, nivel)
    y -= 22
    y = rotulado(c, x, y, 'O QUE É:', oque, larg)
    y = rotulado(c, x, y, 'POR QUE CALCULAR:', porque, larg)
    y = rotulado(c, x, y, 'COMO CHEGAR:', como, larg) - 2
    if linhas:
        y = conta(c, x, y, linhas, larg)
    if extra:
        y = extra(y) - 14
    y = rotulado(c, x, y, 'PESO NO DRONE:', peso, larg)
    return y


def _cols():
    col = (W - ML - MR - 34) / 2
    return col, ML, ML + col + 34


def _tab(c, x, larg, cols, linhas, pad=2.5):
    """Tabela pequena do encarte; a ultima coluna fica com o que sobrar da largura."""
    soma = sum(w for _, w in cols[:-1])
    cols = cols[:-1] + [(cols[-1][0], larg - soma)]
    return lambda y: tabela(c, x, y, cols, linhas, fs=8.4, fcab=7.3, entre=10.2, pad=pad, cab_alt=16)


# --------------------------------------------------------------- figuras do encarte

def _fig(c, num, nome, top):
    """Moldura da figura na faixa de baixo da pagina; devolve (x, y, w, h) da area util."""
    x, w = ML, W - ML - MR
    y0 = MB + 22
    h = top - y0
    c.setStrokeColor(TINTA)
    c.setLineWidth(0.6)
    c.rect(x, y0, w, h, stroke=1, fill=0)
    maquina(c, x + 8, top - 13, f"{T('FIG.')} {num} - " + T(nome), 8.6, 'TipoN', trad=False)
    return x + 14, y0 + 10, w - 28, h - 32


def _linha(c, pts, lw=1.1, tracejada=False):
    c.setStrokeColor(TINTA)
    c.setLineWidth(lw)
    if tracejada:
        c.setDash(3, 2)
    p = c.beginPath()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    c.drawPath(p, stroke=1, fill=0)
    c.setDash()


def fig_corrente(c, top):
    x, y, w, h = _fig(c, 1, 'CORRENTE x EMPUXO: I = 12 A x (fração do empuxo)^1,5', top)
    gx, gy, gw, gh = x + 40, y + 16, w * 0.55, h - 22
    _linha(c, [(gx, gy + gh), (gx, gy), (gx + gw, gy)], 0.9)
    for i in range(0, 11, 2):
        xx = gx + gw * i / 10
        c.line(xx, gy, xx, gy - 3)
        maquina(c, xx, gy - 12, f'{i * 10}%', 7, 'Tipo', alinha='centro', trad=False)
    for a in (0, 3, 6, 9, 12):
        yy = gy + gh * a / 12
        c.line(gx, yy, gx - 3, yy)
        maquina(c, gx - 6, yy - 2.5, f'{a} A', 7, 'Tipo', alinha='dir', trad=False)
    _linha(c, [(gx + gw * k / 50, gy + gh * (k / 50) ** 1.5) for k in range(51)], 1.4)
    for fr, rot in ((0.70, '126 g: 7,0 A'), (0.783, '141 g: 8,3 A')):
        px, py = gx + gw * fr, gy + gh * fr ** 1.5
        _linha(c, [(px, gy), (px, py), (gx, py)], 0.6, tracejada=True)
        c.circle(px, py, 2.2, stroke=0, fill=1)
        maquina(c, px - 6, py + 5, rot, 7.6, 'Tipo', alinha='dir')
    maquina(c, gx + gw / 2, gy - 22, 'empuxo para pairar (% do máximo)', 7.4, 'Tipo', alinha='centro')
    xt = gx + gw + 40
    texto(c, xt, y + h - 10, 'A curva sobe mais depressa que uma reta: os últimos gramas são os mais caros. '
          'Passar de 70% para 78% do empuxo (126 para 141 g) custa 1,3 A a mais, e a bateria dura 16% menos.',
          x + w - xt, 8.6)


def fig_caminho(c, top):
    x, y, w, h = _fig(c, 2, 'O CAMINHO DA TENSÃO COM OS 4 MOTORES NO MÁXIMO (12 A)', top)
    nomes = ['BATERIA', 'CONECTOR', 'FIOS', 'TRILHA', 'MOSFET', 'MOTOR']
    v70 = ['3,70 V', '3,40 V', '3,34 V', '3,21 V', '3,06 V', '2,97 V']
    v30 = ['3,70 V', '2,86 V', '2,62 V', '2,49 V', '2,34 V', '2,25 V']
    quedas = ['-0,30 / -0,84', '-0,06 / -0,24', '-0,13', '-0,15', '-0,09']
    n = len(nomes)
    bw = (w - 120) / n - 18
    yb = y + h - 34
    for i, nm in enumerate(nomes):
        bx = x + 110 + i * (bw + 18)
        caixa(c, bx, yb, bw, 26, [nm], size=8.2, grossa=(i in (0, 5)))
        maquina(c, bx + bw / 2, yb - 13, v70[i], 8.4, 'TipoN', alinha='centro', trad=False)
        maquina(c, bx + bw / 2, yb - 25, v30[i], 8.4, 'Tipo', alinha='centro', trad=False)
        if i < n - 1:
            seta(c, bx + bw + 1, yb + 13, bx + bw + 17, yb + 13, lw=0.9)
            maquina(c, bx + bw + 9, yb + 29, quedas[i], 6.6, 'Tipo', alinha='centro', trad=False)
    maquina(c, x, yb - 13, '70C + BT2.0', 8.4, 'TipoN')
    maquina(c, x, yb - 25, '30C + Molex', 8.4, 'Tipo')
    maquina(c, x, yb + 30, 'queda (V):', 6.8, 'Tipo')
    maquina(c, x, y + 2, 'A maior perda é dentro da própria bateria: por isso a taxa C pesa mais que tudo.', 8.4)


def fig_pwm(c, top):
    x, y, w, h = _fig(c, 3, 'PWM A 60%: QUEM LEVA A CORRENTE DO MOTOR', top)
    lx = x + 150
    gw = w - 160 - 150
    per = gw / 3
    linhas = [('porta do MOSFET (3,3 V)', 'on'), ('corrente no MOSFET', 'on'), ('corrente no diodo SS34', 'off')]
    hh = (h - 26) / 3
    for k, (nm, qual) in enumerate(linhas):
        base = y + h - 14 - (k + 1) * hh + 4
        alto = base + hh * 0.55
        maquina(c, x, base + hh * 0.2, nm, 7.8, 'Tipo')
        pts = [(lx, base)]
        for p in range(3):
            x0 = lx + p * per
            x1 = x0 + per * 0.6
            if qual == 'on':
                pts += [(x0, base), (x0, alto), (x1, alto), (x1, base), (x0 + per, base)]
            else:
                pts += [(x0, base), (x1, base), (x1, alto), (x0 + per, alto), (x0 + per, base)]
        _linha(c, pts, 1.2)
    yb = y + 4
    seta(c, lx, yb, lx + per, yb, dupla=True, lw=0.7)
    maquina(c, lx + per / 2, yb + 4, '50 us (20 kHz)', 7.2, 'Tipo', alinha='centro', trad=False)
    seta(c, lx + per, yb, lx + per * 1.6, yb, dupla=True, lw=0.7)
    maquina(c, lx + per * 1.3, yb + 4, 'D = 60%', 7.2, 'Tipo', alinha='centro', trad=False)
    xt = lx + gw + 16
    texto(c, xt, y + h - 22, 'O motor é uma bobina: a corrente não para quando o MOSFET abre. Ela continua pelo '
          'diodo, que por isso esquenta MAIS quando o motor está devagar (D pequeno).', x + w - xt, 8.2)


def fig_logica(c, top):
    x, y, w, h = _fig(c, 4, 'ALIMENTAÇÃO DA LÓGICA E LEITURA DA BATERIA', top)
    bw, bh = 96, 32
    yb = y + h - bh - 2
    blocos = [('BATERIA', '3,0 a 4,2 V'), ('STEP-UP MT3608', '~85%'), ('5,0 V', 'sonar 15 mA'),
              ('AMS1117 (DevKit)', '5 V -> 3,3 V'), ('ESP32 + SENSORES', '122 mA média')]
    corr = [('0,22 A', 'pico 0,52 A'), ('0,137 A', ''), ('0,122 A', ''), ('0,122 A', '')]
    gap = (w - len(blocos) * bw) / (len(blocos) - 1)
    for i, (a_, b_) in enumerate(blocos):
        bx = x + i * (bw + gap)
        caixa(c, bx, yb, bw, bh, [a_, b_], size=7.8, grossa=(i == 0))
        if i < len(blocos) - 1:
            seta(c, bx + bw + 2, yb + bh / 2, bx + bw + gap - 2, yb + bh / 2, lw=0.9)
            maquina(c, bx + bw + gap / 2, yb + bh / 2 + 5, corr[i][0], 6.8, 'Tipo', alinha='centro', trad=False)
            if corr[i][1]:
                maquina(c, bx + bw + gap / 2, yb + bh / 2 - 11, corr[i][1], 6.8, 'Tipo', alinha='centro', trad=False)
    # divisor da bateria, deitado embaixo da bateria
    dx = x + 20
    dy = yb - 22
    _linha(c, [(dx, yb), (dx, dy)], 0.9)
    caixa(c, dx + 4, dy - 9, 50, 18, ['R9 10k'], size=7.2)
    _linha(c, [(dx, dy), (dx + 4, dy)], 0.9)
    _linha(c, [(dx + 54, dy), (dx + 74, dy)], 0.9)
    c.circle(dx + 74, dy, 1.8, stroke=0, fill=1)
    caixa(c, dx + 94, dy - 9, 50, 18, ['R10 10k'], size=7.2)
    _linha(c, [(dx + 74, dy), (dx + 94, dy)], 0.9)
    _linha(c, [(dx + 144, dy), (dx + 160, dy)], 0.9)
    maquina(c, dx + 164, dy - 2.5, 'GND', 7.2, 'Tipo', trad=False)
    _linha(c, [(dx + 74, dy), (dx + 74, dy - 16)], 0.9)
    maquina(c, dx + 78, dy - 22, 'GPIO 35 = VBAT / 2', 7.2, 'Tipo')
    xt = x + 250
    texto(c, xt, dy + 4, 'O step-up mantém a potência: com a bateria em 3,0 V ele puxa 23% mais corrente que em '
          '3,7 V. É assim que um pico de rádio com a bateria afundada derruba o ESP32. O divisor gasta só '
          '0,21 mA: não é ele que descarrega a bateria esquecida.', x + w - xt, 8.2)


def fig_enlace(c, top):
    x, y, w, h = _fig(c, 5, 'DIAGRAMA DE NÍVEIS DO COMANDO (terra -> drone, a 100 m)', top)
    larg_txt = 190
    gx, gw = x + 52, w - larg_txt - 70
    vmin, vmax = -108, 14
    Y = lambda v: y + 2 + (v - vmin) / (vmax - vmin) * (h - 4)
    _linha(c, [(gx, Y(vmax)), (gx, Y(vmin))], 0.8)
    for v in (10, -30, -70, -100):
        c.line(gx - 3, Y(v), gx, Y(v))
        maquina(c, gx - 6, Y(v) - 2.5, f'{v} dBm', 6.8, 'Tipo', alinha='dir', trad=False)
    for v, rot, dy in ((-97, 'sensibilidade rota N: -97 dBm', 3), (-102, 'rota L: -102 dBm', -9)):
        _linha(c, [(gx, Y(v)), (gx + gw, Y(v))], 0.7, tracejada=True)
        maquina(c, gx + 8, Y(v) + dy, rot, 6.8, 'Tipo')
    pts = [(gx, Y(8.5)), (gx + gw * 0.12, Y(8.5)), (gx + gw * 0.50, Y(-71.6)), (gx + gw * 0.64, Y(-71.6)),
           (gx + gw * 0.80, Y(-91.6)), (gx + gw, Y(-91.6))]
    _linha(c, pts, 1.4)
    maquina(c, gx + 4, Y(8.5) + 4, 'sai da terra: +8,5 dBm', 7.2, 'Tipo')
    maquina(c, gx + gw * 0.31 + 8, Y(-31), 'espaço livre, 100 m: -80 dB', 7.2, 'Tipo')
    maquina(c, gx + gw * 0.50, Y(-71.6) + 4, 'chega: -71,6 dBm', 7.2, 'Tipo')
    maquina(c, gx + gw * 0.80, Y(-91.6) + 4, 'chão e corpo: -91,6', 7.2, 'Tipo')
    xt = x + w - larg_txt
    texto(c, xt, y + h - 6, 'A 100 m no espaço livre sobram 25 dB. Com chão e corpo sobram só 5 dB na rota N: é o '
          'limite. A rota L tem mais 5 dB, por isso é ela que segura o drone longe.', larg_txt, 8.0)


def fig_fresnel(c, top):
    x, y, w, h = _fig(c, 6, 'ZONA DE FRESNEL A 100 m (altura exagerada)', top)
    chao = y + 14
    meia = (w - 40) / 2 - 10
    for k, (ht, rot, ok) in enumerate(((0.8, 'terra na mesa (0,8 m)', False), (2.0, 'terra no alto (2 m)', True))):
        x0 = x + 10 + k * (meia + 30)
        x1 = x0 + meia
        esc = (h - 40) / 3.4      # pontos por metro (vertical exagerado)
        c.setStrokeColor(TINTA)
        c.setLineWidth(1.2)
        c.line(x0 - 6, chao, x1 + 6, chao)
        for i in range(int(meia / 8)):
            c.line(x0 + i * 8, chao, x0 + i * 8 - 5, chao - 5)
        ya, yd = chao + ht * esc, chao + 1.0 * esc
        cx, cy = (x0 + x1) / 2, (ya + yd) / 2
        r = 1.8 * esc
        c.saveState()
        p = c.beginPath()
        p.rect(x0 - 6, chao, meia + 12, h)
        c.clipPath(p, stroke=0)
        c.setDash(3, 2)
        c.setLineWidth(0.9)
        c.ellipse(x0, cy - r, x1, cy + r, stroke=1, fill=0)
        c.restoreState()
        if not ok:
            c.saveState()
            p = c.beginPath()
            p.rect(x0, chao - r * 2, meia, r * 2)
            c.clipPath(p, stroke=0)
            c.setFillColor(Color(0.72, 0.16, 0.14, alpha=0.25))
            c.ellipse(x0, cy - r, x1, cy + r, stroke=0, fill=1)
            c.restoreState()
        c.setFillColor(TINTA)
        _linha(c, [(x0, ya), (x1, yd)], 0.8)
        c.rect(x0 - 4, ya - 3, 8, 6, stroke=0, fill=1)
        c.circle(x1, yd, 3.2, stroke=0, fill=1)
        maquina(c, x0 + 6, ya + 6, rot, 7.6, 'Tipo')
        maquina(c, x1 - 4, yd + 6, 'drone (1 m)', 7.6, 'Tipo', alinha='dir')
        maquina(c, cx, chao - 12 if ok else chao + 4, 'livre' if ok else 'charuto cortado pelo chão', 7.4,
                'TipoN', alinha='centro')


def fig_tempo(c, top):
    x, y, w, h = _fig(c, 7, 'UM COMANDO NO AR, EM ESCALA (1 Mbps, rota N): 1,55 ms', top)
    partes = [('DIFS', 50), ('sorteio', 310), ('preâmbulo', 192), ('quadro 85 bytes', 680), ('SIFS', 10),
              ('ACK', 304)]
    tot = sum(t for _, t in partes)
    bx, bw = x + 10, w - 20
    yb = y + h / 2 - 6
    xx = bx
    for i, (nm, t) in enumerate(partes):
        ww = bw * t / tot
        c.setStrokeColor(TINTA)
        c.setLineWidth(0.9)
        c.setFillColor(Color(0.13, 0.12, 0.11, alpha=0.12 if nm in ('quadro 85 bytes', 'ACK', 'preâmbulo') else 0.0))
        c.rect(xx, yb, ww, 20, stroke=1, fill=1)
        c.setFillColor(TINTA)
        acima = i % 2 == 0
        maquina(c, xx + ww / 2, yb + 26 if acima else yb - 12, f'{T(nm)} {t} us', 7.4, 'Tipo', alinha='centro',
                trad=False)
        xx += ww
    maquina(c, bx, y - 2, 'Escuro = rádio falando; claro = esperando. Quase 1/4 do tempo é espera: é ela que evita '
            'que terra, celular e vizinhos falem juntos.', 8.0)


def fig_failsafe(c, top):
    x, y, w, h = _fig(c, 8, 'FAILSAFE NA LINHA DO TEMPO', top)
    lx, lw = x + 110, w - 130
    yt = y + h - 26
    maquina(c, x, yt - 3, 'comandos (20 ms)', 7.6, 'Tipo')
    n = 34
    for i in range(n):
        xx = lx + lw * i / n
        if i < 8:
            c.setFillColor(TINTA)
            c.rect(xx - 1.5, yt - 4, 3, 10, stroke=0, fill=1)
        elif i < 28:
            c.setStrokeColor(Color(0.72, 0.16, 0.14))
            c.setLineWidth(0.9)
            c.line(xx - 3, yt - 3, xx + 3, yt + 5)
            c.line(xx - 3, yt + 5, xx + 3, yt - 3)
    c.setFillColor(TINTA)
    x8, x28 = lx + lw * 8 / n, lx + lw * 28 / n
    seta(c, x8, yt - 14, x28, yt - 14, dupla=True, lw=0.7)
    maquina(c, (x8 + x28) / 2, yt - 26, '20 perdidos seguidos = 0,4 s', 7.6, 'TipoN', alinha='centro')
    _linha(c, [(x28, yt + 8), (x28, y + 4)], 0.8, tracejada=True)
    maquina(c, x28 + 4, yt - 3, 'POUSO AUTOMÁTICO', 7.8, 'TipoN')
    yv = y + 8
    maquina(c, x, yv + 10, 'velocidade (pior caso)', 7.6, 'Tipo')
    _linha(c, [(lx, yv), (x8, yv), (x28, yv + 30), (x28 + 30, yv + 30)], 1.3)
    maquina(c, x28 - 4, yv + 34, '1,8 m/s, 0,37 m', 7.4, 'Tipo', alinha='dir', trad=False)
    maquina(c, x8 + 4, yv - 9, 'último comando: 25 graus', 7.2, 'Tipo')


def enc_capa(c):
    nova_pagina(c, 'Encarte: cálculos de potência e de comunicação')
    c.setFillColor(CIANO)
    c.rect(0, H * 0.55, W, H * 0.45, stroke=0, fill=1)
    r = random.Random(7070)
    for _ in range(1600):
        g = r.uniform(-1, 1)
        c.setFillColor(Color(0.47 + 0.12 * g, 0.78 + 0.08 * g, 0.80 + 0.07 * g, alpha=0.18))
        c.circle(r.uniform(0, W), r.uniform(H * 0.55, H), r.uniform(0.5, 3.5), stroke=0, fill=1)
    c.setFillColor(TINTA)
    c.setFont('SerifaN', 40)
    c.drawString(ML + 40, H - 120, T('ENCARTE'))
    c.setFont('SerifaN', 25)
    c.drawString(ML + 40, H - 158, T('CÁLCULOS DE POTÊNCIA'))
    c.drawString(ML + 40, H - 186, T('E DE COMUNICAÇÃO'))
    c.setFont('Serifa', 13)
    c.drawString(ML + 40, H - 210, T('as contas por trás da bateria, dos fios, das peças e do rádio do VS-1'))
    c.setFont('Serifa', 10.5)
    c.drawRightString(W - MR - 20, H - 120, T('páginas 70-A a 70-J'))
    c.drawRightString(W - MR - 20, H - 135, T('grampear entre a 70 e a 71'))

    larg = (W - ML - MR - 40 - 2 * 26) / 3
    x1, x2, x3 = ML + 20, ML + 20 + larg + 26, ML + 20 + 2 * (larg + 26)
    y0 = H * 0.55 - 34
    y = titulo(c, x1, y0, 'O QUE É ESTE CAPÍTULO', 10)
    y = texto(c, x1, y, 'De onde saem os números do manual, conta por conta: quanta corrente os motores puxam, '
              'por que a bateria tem que ser 70C, quanto tempo o drone voa, quanto esquenta cada peça, até onde '
              'o rádio alcança e por que o failsafe é 0,4 s.', larg, 8.6) - 4
    texto(c, x1, y, 'São valores típicos, com o drone da 2ª edição (126 g, motores 1020, hélice de 80 mm, '
          'LiPo 1S 650 mAh). Troque pelos que você medir: a conta é a mesma.', larg, 8.6)

    y = titulo(c, x2, y0, 'COMO LER CADA CONTA', 10)
    for rot, s in [('O QUE É:', 'o número que se calcula.'),
                   ('POR QUE CALCULAR:', 'o que ele decide no projeto.'),
                   ('COMO CHEGAR:', 'a física e a conta, passo a passo.'),
                   ('PESO NO DRONE:', 'quanto aquilo mexe no voo.')]:
        y = rotulado(c, x2, y, rot, s, larg, 8.6)
    y -= 4
    for nivel, s in [('ALTO', 'decide se o drone voa ou não.'),
                     ('MÉDIO', 'muda o desempenho ou o alcance.'),
                     ('BAIXO', 'conferência: aguenta com folga.')]:
        selo_peso(c, x2 + 74, y, nivel)
        maquina(c, x2 + 82, y, s, 8.6)
        y -= 17

    y = titulo(c, x3, y0, 'ONDE GRAMPEAR', 10)
    bw, bh = (larg - 16) / 3, 38
    for i, (a, b) in enumerate([('70', 'listagem'), ('70-A a 70-J', 'este encarte'), ('71', 'anotações')]):
        caixa(c, x3 + i * (bw + 8), y - bh, bw, bh, [a, b], size=7.8, grossa=(i == 1))
    y -= bh + 22
    y = titulo(c, x3, y, 'NESTE ENCARTE', 10)
    for pag, s in [('70-B a 70-E', 'Potência: corrente, bateria, queda de tensão, tempo de voo, MOSFET, '
                    'capacitor, lógica e leitura da bateria'),
                   ('70-F a 70-I', 'Comunicação: enlace, alcance, Fresnel, sinal esperado, pacote, tempo no ar, '
                    'atraso e failsafe'),
                   ('70-J', 'Resumo do que cada conta decide e as medidas para anotar')]:
        maquina(c, x3, y, pag, 8.2, 'TipoN')
        y = texto(c, x3 + 62, y, s, larg - 62, 8.2) - 3


def enc_potencia_1(c):
    nova_pagina(c, 'Potência: corrente e bateria')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE POTÊNCIA (1 de 4)  -  CORRENTE DOS MOTORES E BATERIA', 11)
    ya = secao(c, xa, y, col, 1, 'QUANTO OS MOTORES PUXAM', 'ALTO',
          'a corrente que os quatro motores tiram da bateria no máximo e pairando. É o número de onde saem '
          'todas as outras contas de potência.',
          'sem ele não dá para escolher bateria, fio, conector nem MOSFET, nem saber quanto tempo o drone voa.',
          'a hélice empurra o ar. O empuxo cresce com o quadrado da rotação e a potência que ela pede, com o '
          'cubo. Juntando as duas: potência ~ empuxo elevado a 1,5. A tensão quase não muda, então a corrente '
          'segue a potência. Para pairar, o empuxo iguala o peso.',
          ['I máx   = 4 motores x 3 A           = 12 A',
           'E/P     = 180 g / 126 g             = 1,43',
           'pairar  = 126 g / 180 g             = 0,70 do empuxo',
           'I pair. = 12 A x 0,70^1,5           = 7,0 A',
           'P pair. = 7,0 A x 3,7 V             = 26 W'],
          peso='é a conta que manda no drone. Cada grama sobe a corrente de pairar: com todos os sensores '
          '(141 g) o E/P cai para 1,28 e a corrente vai a 8,3 A. Os 3 A por motor são típicos do 1020 com '
          'hélice de 80 mm: meça o seu e refaça.')
    yb = secao(c, xb, y, col, 2, 'QUE BATERIA AGUENTA (TAXA C)', 'ALTO',
          'a corrente que a bateria consegue entregar. A taxa C diz quantas vezes a capacidade: 70C numa '
          'bateria de 0,65 Ah = 45 A.',
          'bateria de C baixo não entrega o pico dos motores: a tensão despenca e o ESP32 reinicia no ar. Foi '
          'o que aconteceu com as de 30C e 45C.',
          'some o pico dos motores com a lógica e divida pela capacidade em Ah. Depois multiplique por 2 a 3: '
          'o C impresso é otimista, e perto do limite a célula esquenta e perde tensão.',
          ['I pico  = 12 A + 0,5 A (lógica)     = 12,5 A',
           'C mín.  = 12,5 A / 0,65 Ah          = 19C (no papel)',
           'x 2 a 3 (C otimista, queda, calor)  = 40C a 60C',
           'compre                              = 70C ou mais'],
          peso='é a diferença entre voar e reiniciar no ar. Uma 70C de 650 mAh pesa uns 16 a 18 g, 2 a 4 g a '
          'mais que uma 30C: o E/P cai de 1,43 para ~1,40. Compensa: com a 30C o drone nem segura o ESP32 '
          'ligado quando os motores puxam.')
    fig_corrente(c, min(ya, yb) - 8)


def enc_potencia_2(c):
    nova_pagina(c, 'Potência: queda de tensão e tempo de voo')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE POTÊNCIA (2 de 4)  -  QUEDA DE TENSÃO E TEMPO DE VOO', 11)
    ya = secao(c, xa, y, col, 3, 'QUEDA DE TENSÃO COM OS 4 NO MÁXIMO', 'ALTO',
          'quanto da tensão da bateria se perde até chegar no motor: dentro da célula, no conector, nos fios '
          'e na trilha da placa.',
          'o empuxo cai com o QUADRADO da tensão no motor, e o step-up do ESP32 desiste perto de 2,5 V. '
          'Cada 0,1 V conta.',
          'lei de Ohm em cada trecho: queda = I x R, com I = 12 A. Os trechos estão em série, então as quedas '
          'somam. Chega na placa a tensão da bateria menos a soma.',
          extra=_tab(c, xa, col, [('Trecho', 176), ('R (mOhm)', 50), ('70C+BT2.0', 63), ('30C+Molex', 0)], [
              ('Célula (resistência interna)', '25 / 70', '0,30 V', '0,84 V'),
              ('Conector', '5 / 20', '0,06 V', '0,24 V'),
              ('Fios 22 AWG, 20 cm ida e volta', '11', '0,13 V', '0,13 V'),
              ('Trilha comum (2 x 50 mm)', '12', '0,15 V', '0,15 V'),
              ('Chega na placa (de 3,7 V)', '', '3,06 V', '2,34 V'),
              ('Empuxo que sobra ((V-0,09)/3,6)²', '', '68%', '39%'),
          ]),
          peso='com 70C + BT2.0 chegam 3,06 V; com 30C + Molex, 2,34 V e o ESP32 reinicia. O firmware já '
          'desconta 0,45 V (VBAT_SAG_COMP_V, uns 37 miliohms no total). Fio 20 AWG no lugar do 22 tira mais '
          '0,05 V e pesa só ~0,5 g a mais.')
    yb = secao(c, xb, y, col, 4, 'TEMPO DE VOO', 'MÉDIO',
          'quantos minutos a bateria segura o drone pairando.',
          'para planejar os voos de ajuste e não descer a LiPo abaixo do seguro.',
          'capacidade em Ah dividida pela corrente dá horas; vezes 60, minutos. Só se usa 80% da carga: tirar '
          'mais estraga a LiPo.',
          ['t (min) = 0,8 x capacidade / I pairar x 60',
           '650 mAh: 0,8 x 0,65 / 7,0 x 60      = 4,5 min',
           '530 mAh: 0,8 x 0,53 / 7,0 x 60      = 3,6 min',
           '1000 mAh (134 g, I = 7,7 A)          = 6,2 min'],
          peso='não decide se voa, decide quanto tempo. Bateria maior dá mais tempo, mas pesa: a de 1000 mAh '
          '(22 g) dá 6,2 min, só que o E/P cai para 1,34 e o drone fica mole. Pairando acima de 70% do '
          'throttle, o tempo cai mais rápido que a conta.')
    fig_caminho(c, min(ya, yb) - 8)


def enc_potencia_3(c):
    nova_pagina(c, 'Potência: MOSFET, diodo e capacitor')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE POTÊNCIA (3 de 4)  -  MOSFET, DIODO E CAPACITOR', 11)
    ya = secao(c, xa, y, col, 5, 'CALOR NO MOSFET E NO DIODO', 'BAIXO',
          'o calor que o MOSFET AO3400A e o diodo SS34 de cada motor produzem.',
          'peça que esquenta demais queima ou solta a solda, e toda perda é energia que não vira empuxo.',
          'conduzindo, o MOSFET é um resistor de ~30 miliohms (porta em 3,3 V): I² x R x D, com D a fração do '
          'tempo ligado. Na troca há tensão E corrente juntas por ~0,4 us, 20 mil vezes por segundo. Desligado, '
          'a corrente do motor gira pelo diodo: 0,4 V x I x (1 - D).',
          extra=_tab(c, xa, col, [('Perda', 66), ('Conta', 112), ('Máx. 3 A, 95%', 80), ('Pairar 1,75 A, 60%', 0)], [
              ('Condução', 'I² x R x D', '0,26 W', '0,06 W'),
              ('Chaveamento', '½ x V x I x 0,4 us x 20 kHz', '0,04 W', '0,03 W'),
              ('Diodo SS34', '0,4 V x I x (1 - D)', '0,06 W', '0,28 W'),
              ('Queda no MOSFET', 'I x R', '0,09 V', '0,05 V'),
          ]),
          peso='menos de 0,3 W por peça: SOT-23 e SMA aguentam sem dissipador, desde que o cobre em volta fique. '
          'O que importa aqui é o defeito: MOSFET quente com o motor PARADO é curto (Guia de pesquisa de '
          'defeitos).')
    yb = secao(c, xb, y, col, 6, 'CAPACITOR C1 (1000 uF)', 'MÉDIO',
          'quanto o capacitor de entrada segura a tensão nos pulsos do PWM.',
          'o PWM liga e desliga os motores 20 mil vezes por segundo. Sem capacitor, esses pulsos vão direto '
          'para a bateria e os fios e a tensão da placa "pula".',
          'tensão = carga / capacitância, e carga = corrente x tempo: dV = I x dt / C. No PWM o tempo é um '
          'pedaço do período de 50 us; numa queda longa, são milissegundos.',
          ['período do PWM = 1 / 20 kHz         = 50 us',
           'ondulação = I x D x (1 - D) x T / C',
           '   = 7 A x 0,25 x 50 us / 1000 uF   = 0,09 V',
           'queda longa: 0,5 A x 2 ms / 1000 uF = 1 V'],
          peso='MÉDIO contra o ruído dos pulsos e NENHUM contra queda longa: em 2 ms já perdeu 1 V. Pesa 2 a 3 g; '
          'capacitor maior pesa mais e não conserta bateria fraca. Queda longa se resolve com 70C e fio grosso.')
    fig_pwm(c, min(ya, yb) - 8)


def enc_potencia_4(c):
    nova_pagina(c, 'Potência: lógica e leitura da bateria')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE POTÊNCIA (4 de 4)  -  LÓGICA E LEITURA DA BATERIA', 11)
    ya = secao(c, xa, y, col, 7, 'LÓGICA: ESP32, STEP-UP E SENSORES', 'MÉDIO',
          'a corrente da parte que pensa: ESP32, sensores e os reguladores que alimentam tudo.',
          'é pouca corrente, mas é a parte que reinicia. Ver como ela cresce quando a bateria cai explica os '
          'reinícios.',
          'some as correntes em 5 V (o ESP32 entra em 5 V e o regulador dele baixa para 3,3 V) e calcule a '
          'potência, P = V x I. O step-up MT3608 (~85%) tira da bateria essa potência dividida pela eficiência: '
          'I = P / (0,85 x Vbat). Vbat cai, I sobe.',
          extra=lambda yy: conta(c, xa, _tab(c, xa, col, [('Consumidor', 150), ('Tensão', 48), ('Média', 60), ('Pico', 0)], [
              ('ESP32 com Wi-Fi (13 dBm)', '3,3 V', '120 mA', '250 mA'),
              ('BMI160 + BMP280', '3,3 V', '2 mA', '2 mA'),
              ('Sonar HC-SR04 de baixo', '5 V', '15 mA', '15 mA'),
          ])(yy) - 10, ['média: 5 V x 0,137 A / 0,85 / 3,7 V = 0,22 A',
                        'pico:  5 V x 0,267 A / 0,85 / 3,0 V = 0,52 A'], col) + 14,
          peso='só 3% da corrente do voo, mas o pico de 0,52 A com a bateria afundada é o que derruba o ESP32. '
          'Por isso o rádio do drone ficou em 13 dBm em vez de 19,5 (pico menor). O regulador do DevKit queima '
          '34% da potência em calor: é normal ele ficar morno.')
    yb = secao(c, xb, y, col, 8, 'LER A BATERIA E ESQUECER LIGADA', 'BAIXO',
          'como o ESP32 lê a tensão da bateria e quanto o drone gasta parado, ligado.',
          'a leitura decide os avisos de bateria fraca e o pouso automático; e parado ligado o drone continua '
          'descarregando a LiPo.',
          'divisor de tensão: Vadc = Vbat x R10 / (R9 + R10), metade com 10k/10k. O ADC tem 4096 passos em '
          '~3,3 V. Parado, a capacidade dividida pela corrente dá as horas.',
          ['4,2 V / 2 = 2,1 V no GPIO 35 (cabe nos 3,3 V)',
           '1 passo = 3,3 V / 4096 x 2           = 1,6 mV',
           'corrente do divisor = 4,2 V / 20k   = 0,21 mA',
           'ligado parado ~0,2 A: 0,65 Ah / 0,2 = 3,2 h'],
          peso='BAIXO no voo, ALTO para a bateria: esquecida ligada, em umas 3 horas passa de 3 V e estraga. '
          'Desligue sempre ao terminar. O divisor sozinho levaria 4 meses para esvaziar: ele não é o problema.')
    fig_logica(c, min(ya, yb) - 8)


def enc_comunicacao_1(c):
    nova_pagina(c, 'Comunicação: enlace e alcance')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE COMUNICAÇÃO (1 de 4)  -  ENLACE E ALCANCE', 11)
    ya = secao(c, xa, y, col, 9, 'OS DADOS DO ENLACE', 'ALTO',
          'os números de partida do rádio: a potência que cada lado transmite, o ganho das antenas e o sinal '
          'mínimo que o receptor entende (sensibilidade).',
          'o alcance sai da diferença entre o que sai e o mínimo que precisa chegar. Sem esses números, '
          'alcance é chute.',
          'dBm é potência em escala de 10 em 10: 0 dBm = 1 mW e cada +10 dB multiplica por 10, então 8,5 dBm = '
          '7 mW e 13 dBm = 20 mW. A sensibilidade vem da folha de dados do ESP32 (a da rota L é estimada). '
          'Guarde 10 dB de folga para o sinal que oscila.',
          extra=_tab(c, xa, col, [('Item', 186), ('Terra -> drone', 84), ('Drone -> terra', 0)], [
              ('Leva', 'comando', 'telemetria'),
              ('Potência de transmissão', '8,5 dBm (7 mW)', '13 dBm (20 mW)'),
              ('Antena de placa', '0 dBi', '0 dBi'),
              ('Sensibilidade rota N, 1 Mbps', '-97 dBm', '-97 dBm'),
              ('Sensibilidade rota L, 250k', '~ -102 dBm', '~ -102 dBm'),
              ('Folga', '10 dB', '10 dB'),
          ]),
          peso='o comando sai da terra com só 8,5 dBm: é o lado fraco do enlace. A mão ou o corpo na frente da '
          'antena tira 5 a 10 dB, metade do alcance.')
    yb = secao(c, xb, y, col, 10, 'PERDA NO ESPAÇO LIVRE E ALCANCE', 'ALTO',
          'quanto o sinal enfraquece só pela distância, sem nada no caminho.',
          'dá a distância máxima teórica e mostra a regra de ouro: dobrar a distância custa 6 dB.',
          'a potência se espalha numa esfera, então cai com o quadrado da distância. Em dB, para d em metros e '
          'f em MHz: FSPL = 20 log d + 20 log f - 27,55. No canal 1 (2412 MHz) fica 20 log d + 40,1. Iguale à '
          'perda permitida e ache d.',
          ['permitida = Ptx + antenas - sensib. - folga',
           'rota N: 8,5 + 97 - 10  = 95,5 dB',
           'rota L: 8,5 + 102 - 10 = 100,5 dB',
           'd = 10 ^ ((perda - 40,1) / 20)',
           'rota N: 590 m        rota L: 1050 m'],
          peso='isso é no espaço livre. Perto do chão, com corpo, árvores e reflexos, conte 20 dB a mais: o '
          'alcance cai 10 vezes, ~60 m na rota N e ~100 m na rota L. É esse o número que vale, e só a medida da '
          'fase 11 confirma.')
    fig_enlace(c, min(ya, yb) - 8)


def enc_comunicacao_2(c):
    nova_pagina(c, 'Comunicação: Fresnel e sinal esperado')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE COMUNICAÇÃO (2 de 4)  -  ZONA DE FRESNEL E SINAL ESPERADO', 11)
    ya = secao(c, xa, y, col, 11, 'ZONA DE FRESNEL: A ALTURA DA TERRA', 'MÉDIO',
          'a região em forma de charuto entre as duas antenas por onde passa a maior parte do sinal.',
          'se o chão, uma mesa ou um carro entra no charuto, o sinal perde muito, mesmo com o drone à vista.',
          'o raio no meio do caminho é r = 8,66 x raiz(D / f), com D em km e f em GHz. Precisa ficar livre pelo '
          'menos 60% desse raio.',
          ['r = 8,66 x raiz( D(km) / 2,412 )',
           ' 50 m: r = 1,2 m   livre 60% = 0,7 m',
           '100 m: r = 1,8 m   livre 60% = 1,1 m',
           '200 m: r = 2,5 m   livre 60% = 1,5 m'],
          peso='terra em cima da mesa e drone a 100 m: metade do charuto fica no chão. Segurar a terra no alto '
          '(braço levantado, ~2 m) e voar acima de 1 m vale vários dB, e não custa nem um grama.')
    yb = secao(c, xb, y, col, 12, 'SINAL ESPERADO (RSSI): PREENCHA NA FASE 11', 'MÉDIO',
          'o sinal que deveria chegar a cada distância, para comparar com o que a tela mostra.',
          'medido muito abaixo do esperado é defeito: antena, solda, terra coberta pela mão ou interferência.',
          'RSSI = Ptx + antenas - FSPL. No drone entra a potência da terra (8,5 dBm); na terra, a do drone '
          '(13 dBm). Anote o medido na última coluna.',
          extra=_tab(c, xb, col, [('Distância', 56), ('Perda livre', 62), ('No drone', 62), ('Na terra', 62),
                                  ('Medido', 0)], [
              ('1 m', '40 dB', '-32 dBm', '-27 dBm', ''),
              ('10 m', '60 dB', '-52 dBm', '-47 dBm', ''),
              ('30 m', '70 dB', '-61 dBm', '-57 dBm', ''),
              ('50 m', '74 dB', '-66 dBm', '-61 dBm', ''),
              ('100 m', '80 dB', '-72 dBm', '-67 dBm', ''),
          ], pad=3.2),
          peso='é o teste que diz até onde voar. Medido 10 a 20 dB abaixo é normal perto do chão. Abaixo de '
          '-85 dBm, ou entrega menor que 80% na tela: volte.')
    fig_fresnel(c, min(ya, yb) - 8)


def enc_comunicacao_3(c):
    nova_pagina(c, 'Comunicação: pacote e tempo no ar')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE COMUNICAÇÃO (3 de 4)  -  TAMANHO DO PACOTE E TEMPO NO AR', 11)
    ya = secao(c, xa, y, col, 13, 'TAMANHO DO PACOTE DE COMANDO', 'BAIXO',
          'quantos bytes cada comando ocupa no ar.',
          'do tamanho sai o tempo no ar, e do tempo no ar sai quantos pacotes por segundo cabem no canal.',
          'conta-se o texto do comando (1 letra = 1 byte) e soma-se o cabeçalho fixo do ESP-NOW e do Wi-Fi '
          '(endereços, tipo, conferência de erro).',
          ['VS2:NS1234:C,0.000,-0.120,0.000,0.540,3',
           'texto do comando                    = 40 bytes',
           'cabeçalho ESP-NOW + MAC + CRC       ~ 45 bytes',
           'quadro inteiro ~ 85 bytes x 8       = 680 bits'],
          peso='40 bytes é pouco. Mandar em texto em vez de binário custa uns 20 bytes a mais, mas deixa ler o '
          'pacote direto no monitor serial, o que ajuda muito a achar defeito.')
    yb = secao(c, xb, y, col, 14, 'TEMPO NO AR E OCUPAÇÃO DO CANAL', 'MÉDIO',
          'quanto tempo cada pacote ocupa o canal 1 e que fração do tempo o drone usa.',
          'canal cheio é pacote esperando ou batendo com outro: atraso e perda.',
          'bits / taxa = tempo (680 bits a 1 Mbps = 680 us). Soma-se a espera antes de falar (DIFS + sorteio), '
          'o preâmbulo, a pausa (SIFS) e a confirmação de entrega (ACK).',
          extra=lambda yy: conta(c, xb, _tab(c, xb, col, [('Parte', 200), ('Tempo', 0)], [
              ('Espera (DIFS) + sorteio médio', '50 + 310 us'),
              ('Preâmbulo + quadro (192 + 680 us)', '872 us'),
              ('SIFS + confirmação (ACK)', '10 + 304 us'),
              ('Total por comando', '~1,55 ms'),
          ])(yy) - 10, ['50 comandos/s x 1,55 ms   = 78 ms/s =  8%',
                        '1 em 5 na rota L (~3,5 ms) = 35 ms/s =  4%',
                        'telemetria 10/s x ~2,2 ms = 22 ms/s =  2%',
                        'ocupação do canal 1       ~ 14% do tempo'], col) + 14,
          peso='14% deixa folga, mas os Wi-Fi vizinhos no canal 1 dividem o mesmo tempo. Com muito roteador '
          'por perto, a entrega cai: voe longe deles.')
    fig_tempo(c, min(ya, yb) - 8)


def enc_comunicacao_4(c):
    nova_pagina(c, 'Comunicação: atraso e failsafe')
    col, xa, xb = _cols()
    y = titulo(c, ML, H - MT, 'CÁLCULOS DE COMUNICAÇÃO (4 de 4)  -  ATRASO E FAILSAFE', 11)
    ya = secao(c, xa, y, col, 15, 'ATRASO: DO DEDO AO MOTOR', 'MÉDIO',
          'o tempo entre o dedo na tela e a hélice mudar de rotação.',
          'atraso grande faz o piloto corrigir demais e o drone "balança na mão".',
          'as etapas estão em série, então os tempos somam. A espera do próximo comando é, em média, metade '
          'do intervalo entre comandos (20 ms / 2 = 10 ms).',
          extra=_tab(c, xa, col, [('Etapa', 236), ('Típico', 0)], [
              ('Toque -> WebSocket do celular para a terra', '5 a 20 ms'),
              ('Espera do próximo comando (50 por segundo)', '0 a 20 ms'),
              ('Terra -> drone (ESP-NOW, com repetição)', '2 a 5 ms'),
              ('Laço de controle (400 Hz)', '0 a 2,5 ms'),
              ('Motor e hélice mudam de rotação', '~30 ms'),
              ('Total', '~50 a 80 ms'),
          ]),
          peso='50 a 80 ms é bom para pilotar. O que mais pesa é o próprio motor (~30 ms) e o Wi-Fi do celular, '
          'não o ESP-NOW. Hélice mais leve responde mais rápido.')
    yb = secao(c, xb, y, col, 16, 'FAILSAFE: POR QUE 0,4 s', 'ALTO',
          'quanto tempo sem comando o drone espera antes de pousar sozinho, e o que ele faz nesse tempo.',
          'curto demais: pousa à toa por um pacote perdido. Longo demais: o drone vai embora sem controle.',
          'pacote perdido ao acaso: a chance de perder N seguidos é p elevado a N. Movimento: inclinado, '
          'a = g x tan(ângulo); depois de t, v = a x t e a distância é ½ x a x t².',
          ['0,4 s / 20 ms = 20 comandos seguidos',
           'perdendo 30% de cada: 0,3^20 = 3 x 10^-11',
           'duas rotas: perda = pN x pL (menor ainda)',
           'pior caso, 25 graus: a = 9,8 x tan 25 = 4,6 m/s²',
           'em 0,4 s: v = 1,8 m/s e anda 0,37 m'],
          peso='é segurança. Com 0,4 s o drone anda no máximo ~0,4 m seguindo o último comando antes de começar '
          'a pousar, e um failsafe falso por azar é praticamente impossível. Disparou: o rádio caiu de verdade.')
    fig_failsafe(c, min(ya, yb) - 8)


def enc_resumo(c):
    nova_pagina(c, 'Resumo dos cálculos')
    y = titulo(c, ML, H - MT, 'RESUMO: O QUE CADA CONTA DECIDE', 11)
    larg = W - ML - MR
    y = tabela(c, ML, y, [('Nº', 24), ('Conta', 170), ('Resultado', 150), ('Peso', 50),
                          ('Se ignorar', larg - 394)], [
        ('1', 'Corrente dos motores', '12 A máx., 7 A pairando', 'ALTO', 'bateria, fio e conector errados'),
        ('2', 'Taxa C da bateria', '70C ou mais', 'ALTO', 'ESP32 reinicia no ar'),
        ('3', 'Queda de tensão', '3,06 V na placa (70C)', 'ALTO', 'empuxo some; com 30C, 2,34 V'),
        ('4', 'Tempo de voo', '4,5 min (650 mAh)', 'MÉDIO', 'LiPo descarregada demais'),
        ('5', 'Calor no MOSFET e diodo', 'menos de 0,3 W', 'BAIXO', 'nada; serve para achar curto'),
        ('6', 'Capacitor C1', '0,09 V de ondulação', 'MÉDIO', 'ruído nos sensores e no ESP32'),
        ('7', 'Lógica e step-up', '0,22 A média, 0,52 A pico', 'MÉDIO', 'reinício com bateria baixa'),
        ('8', 'Ler a bateria / esquecer ligada', '1,6 mV por passo; 3,2 h', 'BAIXO', 'LiPo estragada'),
        ('9', 'Dados do enlace', 'comando é o lado fraco', 'ALTO', 'alcance superestimado'),
        ('10', 'Espaço livre e alcance', '~60 m (N) / ~100 m (L) real', 'ALTO', 'voar além do rádio'),
        ('11', 'Zona de Fresnel', '1,1 m livres a 100 m', 'MÉDIO', 'sinal cai com o drone à vista'),
        ('12', 'Sinal esperado (RSSI)', 'tabela da fase 11', 'MÉDIO', 'defeito de antena passa batido'),
        ('13', 'Tamanho do pacote', '85 bytes', 'BAIXO', '-'),
        ('14', 'Tempo no ar', '~14% do canal', 'MÉDIO', 'perda perto de muito roteador'),
        ('15', 'Atraso', '~50 a 80 ms', 'MÉDIO', 'pilotagem "borrachuda"'),
        ('16', 'Failsafe', '0,4 s, anda até 0,37 m', 'ALTO', 'drone sem controle'),
    ], fs=7.6, fcab=6.9, entre=9.0, pad=2.3, cab_alt=15)
    y = titulo(c, ML, y - 16, 'MEÇA E ANOTE (o seu drone)', 10)
    meio = (larg - 20) / 2
    tabela(c, ML, y, [('Medida', 200), ('Valor', meio - 200)], [
        ('Peso total com bateria', '________ g'),
        ('Corrente de 1 motor no máximo', '________ A'),
        ('Pairar (% de throttle na tela)', '________ %'),
        ('Tensão na placa, 4 no máximo', '________ V'),
    ], fs=7.6, fcab=6.9, entre=9.2, pad=3.0, cab_alt=15)
    tabela(c, ML + meio + 20, y, [('Medida', 200), ('Valor', meio - 200)], [
        ('Tempo de voo até o aviso', '________ min'),
        ('Alcance com entrega acima de 80%', '________ m'),
        ('RSSI a 50 m (drone / terra)', '______ / ______ dBm'),
        ('Data e técnico', '____/____/______  ________'),
    ], fs=7.6, fcab=6.9, entre=9.2, pad=3.0, cab_alt=15)
    carimbo(c, W - 120, 56, ['DEPTO. TÉCNICO', 'CONFERIDO', '08 DEZ 2026'], size=9)


def gera_encarte(lang):
    """python3 manual_antigo.py --encarte [pt|en|es]  ->  folhas 70-A a 70-J, para grampear."""
    global LANG, TR, rnd
    LANG = lang
    TR = {}
    if lang != 'pt':
        with open(os.path.join(AQUI, 'traducoes', lang + '.json'), encoding='utf-8') as f:
            TR = {k: v for k, v in json.load(f).items() if v}
    TR_VALORES.clear()
    TR_VALORES.update(TR.values())
    nomes = {'pt': 'ENCARTE_CALCULOS_70A-70J.pdf', 'en': 'INSERT_CALCULATIONS_70A-70J_EN.pdf',
             'es': 'ENCARTE_CALCULOS_70A-70J_ES.pdf'}
    saida = os.path.join(AQUI, nomes[lang])
    for lst in (PAGINAS, INSERCOES, INDICE, LISTA_PAG, ROTULOS):
        lst.clear()
    ROTULOS.extend(ENC_ROTULOS)
    rnd = random.Random(1970)
    c = canvas.Canvas(saida, pagesize=(W, H))
    c.setTitle('VS-1 - ' + T('Cálculos de potência e comunicação'))
    c.setAuthor('VoaSul - Departamento Tecnico')
    for pagina in (enc_capa, enc_potencia_1, enc_potencia_2, enc_potencia_3, enc_potencia_4,
                   enc_comunicacao_1, enc_comunicacao_2, enc_comunicacao_3, enc_comunicacao_4, enc_resumo):
        pagina(c)
    c.save()
    ROTULOS.clear()
    print(f'{saida}: {len(PAGINAS)} paginas')


# =============================================================== montagem do PDF

def gera(lang):
    global LANG, TR, SAIDA, rnd
    LANG = lang
    TR = {}
    if lang != 'pt':
        with open(os.path.join(AQUI, 'traducoes', lang + '.json'), encoding='utf-8') as f:
            TR = {k: v for k, v in json.load(f).items() if v}
    TR_VALORES.clear()
    TR_VALORES.update(TR.values())
    SAIDA = os.path.join(AQUI, IDIOMAS[lang][0])
    for lst in (PAGINAS, INSERCOES, INDICE, LISTA_PAG):
        lst.clear()
    rnd = random.Random(1985)
    c = canvas.Canvas(SAIDA + '.tmp', pagesize=(W, H))
    c.setTitle(IDIOMAS[lang][1])
    c.setAuthor('VoaSul - Departamento Tecnico')
    capa(c)
    expediente(c)
    apresentacao(c)
    idx = indice_placeholder(c)
    parte(c, 'I', 'MANUAL DE USO', 'para quem vai pilotar', [
        'Como o conjunto funciona e o que ele precisa, gravar o programa e ligar pela primeira vez, a tela '
        'de pilotagem, voar passo a passo, testar os motores, o que o drone faz sozinho para se proteger, '
        'cuidados com a bateria e o painel do piloto no site.'])
    conheca(c)
    foto_prototipo(c)
    primeiro_uso(c)
    tela(c)
    operacao(c)
    teste_motores(c)
    modo_fonte(c)
    seguranca(c)
    painel_site(c)
    parte(c, 'II', 'MANUAL DE SERVIÇO', 'para o técnico e o montador', [
        'Especificações, diagrama em blocos e esquemas, peças e substitutos, formas de onda e tensões, '
        'pinagem e guia da placa, ajustes, montagem em fases, mensagens, pesquisa de defeitos, ensaios, '
        'todos os parâmetros do firmware, o protocolo de rádio e como compilar.'])
    caracteristicas(c)
    blocos(c)
    esquema(c, 0, 'Esquema: potência e motores')
    esquema(c, 1, 'Esquema: controle, rádio e sensores')
    equivalencia(c)
    formas_de_onda(c)
    pinagem(c)
    placa(c)
    ajustes(c)
    montagem(c)
    mensagens(c)
    defeitos(c)
    esquema(c, 2, 'Lista de materiais e ligações (netlist)')
    ensaios(c)
    parametros(c)
    protocolo(c)
    gravar_compilar(c)
    parte(c, 'III', 'LISTAGEM DO PROGRAMA', 'o código-fonte completo do drone e da estação terra', [
        'Impressa como saía da impressora matricial: formulário contínuo, número de cada linha à esquerda; '
        'linha longa continua embaixo com "+". Arquivos e folha onde começam:'])
    idx3 = len(PAGINAS) - 1
    listagem(c)
    anotacoes(c)
    contracapa(c)
    c.save()

    doc = fitz.open(SAIDA + '.tmp')
    for pagina, src, pno, (x, y, w, h), recorte in INSERCOES:
        s = fitz.open(src)
        alvo = fitz.Rect(x, H - y - h, x + w, H - y)
        clip = fitz.Rect(*recorte) if recorte else None
        doc[pagina].show_pdf_page(alvo, s, pno, clip=clip, keep_proportion=True)
    indice_desenha(doc, idx)
    parte3_sumario(doc, idx3)
    doc.save(SAIDA, garbage=4, deflate=True)
    os.remove(SAIDA + '.tmp')
    print(f'{SAIDA}: {len(doc)} paginas')


def main():
    """python3 manual_antigo.py [pt|en|es ...]   (sem argumento: os tres)
       python3 manual_antigo.py --encarte [pt|en|es]   (folhas 70-A a 70-J, calculos)
       python3 manual_antigo.py --coleta saida.json   (todos os textos traduziveis, para traduzir)"""
    global COLETA
    args = sys.argv[1:]
    if args[:1] == ['--coleta']:
        COLETA = {}
        gera('pt')
        with open(args[1], 'w', encoding='utf-8') as f:
            json.dump(list(COLETA), f, ensure_ascii=False, indent=0)
        print(f'{len(COLETA)} textos em {args[1]}')
        return
    if args[:1] == ['--encarte']:
        for lang in (args[1:] or ['pt']):
            FALTA.clear()
            gera_encarte(lang)
            if FALTA and lang != 'pt':
                print(f'  {lang}: {len(FALTA)} texto(s) sem traducao')
        return
    for lang in (args or ['pt', 'en', 'es']):
        FALTA.clear()
        gera(lang)
        if FALTA:
            print(f'  {lang}: {len(FALTA)} texto(s) sem traducao, sairam em portugues:')
            for t in sorted(FALTA):
                print('    ', t[:100])


if __name__ == '__main__':
    main()
