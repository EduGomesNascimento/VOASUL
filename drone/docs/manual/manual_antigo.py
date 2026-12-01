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
import random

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
SAIDA = os.path.join(AQUI, 'MANUAL_VS1_ESQUEMARIO.pdf')
ESQUEMA_PDF = os.path.join(DRONE, 'docs', 'esquema.pdf')
COMPONENTES_PDF = os.path.join(DRONE, 'kicad', 'saidas', 'componentes_pagina.pdf')
COBRE_PDF = os.path.join(DRONE, 'kicad', 'saidas', 'transferencia_B_Cu.pdf')
FOTO_3D = os.path.join(DRONE, 'kicad', 'saidas', 'drone3d_iso.png')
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


# =============================================================== papel e maquina

def papel(c, furos=True, fundo=PAPEL):
    c.setFillColor(fundo)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    r = random.Random(len(PAGINAS) * 7 + 3)
    # manchas de tempo, bem leves
    for _ in range(3):
        x, y, rr = r.uniform(0, W), r.uniform(0, H), r.uniform(50, 140)
        for k in range(6):   # borda irregular: varios circulos fracos sobrepostos
            c.setFillColor(Color(0.55, 0.45, 0.25, alpha=0.008))
            c.circle(x + r.uniform(-12, 12), y + r.uniform(-12, 12), rr * r.uniform(0.7, 1.0), stroke=0, fill=1)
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


def maquina(c, x, y, s, size=10.5, fonte='Maquina', cor=TINTA, sobe=0.28, alinha='esq'):
    """Texto batido a maquina: cada tipo cai um pouco fora da linha e com tinta diferente."""
    if alinha != 'esq':
        w = pdfmetrics.stringWidth(s, fonte, size)
        x -= w if alinha == 'dir' else w / 2
    for ch in s:
        if ch != ' ':
            k = rnd.uniform(0.0, 0.22)
            c.setFillColor(Color(cor.red + k * 0.5, cor.green + k * 0.5, cor.blue + k * 0.45,
                                 alpha=rnd.uniform(0.82, 1.0)))
            c.setFont(fonte, size)
            c.drawString(x + rnd.uniform(-0.12, 0.12), y + rnd.uniform(-sobe, sobe), ch)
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
    for i, ln in enumerate(quebra(s, largura - recuo, fonte, size)):
        maquina(c, x + (recuo if i else 0), y, ln, size, fonte)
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
    c.translate(x, y)
    c.rotate(ang)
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
    PAGINAS.append(titulo_indice)
    papel(c, furos)
    n = len(PAGINAS)
    if n > 1:
        maquina(c, W / 2, 22, f'- {n} -', 10, alinha='centro')
        maquina(c, ML, 22, 'VOASUL · VS-1 · ESQUEMÁRIO E MANUAL DE SERVIÇO', 6.8, 'Tipo')
        maquina(c, W - MR, 22, '1ª EDIÇÃO · DEZ 2026', 6.8, 'Tipo', alinha='dir')


# =============================================================== tabela "de tipografia"

def tabela(c, x, y, colunas, linhas, fs=8.2, fcab=7.4, pad=3.2, entre=None, cab_alt=17):
    """colunas = [(cabecalho, largura)]; celula com \\n ou texto longo quebra sozinha."""
    entre = entre or fs * 1.28
    larg = sum(w for _, w in colunas)
    c.setStrokeColor(TINTA)
    # cabecalho em serifa, caixa alta espacada (como nos impressos da epoca)
    alturas = []
    for row in linhas:
        n = max(len(quebra(str(cel), w - 2 * pad, 'Tipo', fs)) for (_, w), cel in zip(colunas, row))
        alturas.append(n * entre + 2 * pad + 1)
    total = cab_alt + sum(alturas)
    c.setLineWidth(0.9)
    c.rect(x, y - total, larg, total, stroke=1, fill=0)
    xx = x
    for cab, w in colunas:
        c.setFillColor(TINTA)
        c.setFont('SerifaN', fcab)
        cab_u = cab.upper()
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
            for ln in quebra(str(cel), w - 2 * pad, 'Tipo', fs):
                maquina(c, xx + pad, ly, ln, fs, 'Tipo', sobe=0.15)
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
    c.drawRightString(W - 64, H - 92, 'ESQUEMÁRIO')
    c.setFont('SerifaN', 21)
    c.drawRightString(W - 64, H - 120, 'QUADRICÓPTERO VS-1')
    c.setFont('Serifa', 12)
    c.drawRightString(W - 64, H - 142, 'e Manual de Montagem, Ajuste e Serviço')
    # faixa preta com a marca
    c.setFillColor(Color(0.06, 0.06, 0.06))
    c.rect(W * 0.40, H * 0.255, W * 0.60, H * 0.21, stroke=0, fill=1)
    c.drawImage(logo_branco(), W * 0.47, H * 0.315, height=H * 0.13, width=H * 0.13 * 901 / 354, mask='auto')
    c.setFillColor(Color(0.95, 0.95, 0.95))
    c.setFont('Grotesca', 13)
    c.drawRightString(W - 40, H * 0.272, 'Departamento Técnico Nacional')
    c.setFillColor(TINTA)
    c.setFont('Grotesca', 12)
    c.drawRightString(W - 40, H * 0.205, 'Seção de Treinamento e')
    c.drawRightString(W - 40, H * 0.175, 'Literatura Técnica')
    c.setFont('Tipo', 8)
    c.drawString(64, 52, 'ESP32 . BMI160 . BMP280 . HC-SR04 x2 . FC-51 x2 . PMW3901 (opc.) . ESP-NOW')
    c.drawString(64, 40, 'Esquema rev. B  .  Firmware de 01/12/2026  .  1a edicao')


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
    for l in ['1a EDIÇÃO', '1a IMPRESSÃO', 'DEZEMBRO - 2026', '(esquema rev. B)']:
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
              'O prefixo VS1: é o mesmo que viaja em cada pacote de rádio (ver pág. 10).']:
        y = texto(c, x + 10, y, l, lar - 10, 9.6)
    y -= 8
    y = titulo(c, x, y, 'APRESENTAÇÃO:', 10.5)
    y = texto(c, x, y, 'Neste esquemário reunimos o diagrama esquemático do VS-1, o guia da placa de '
              'circuito impresso, as formas de onda, a lista de peças com os substitutos aceitos, o '
              'roteiro de montagem em fases e o guia de pesquisa de defeitos. Tudo confere com o '
              'firmware de 01/12/2026, que passou por 630 ensaios de voo simulado sem nenhuma falha '
              '(pág. 20).', lar, 9.6)
    y -= 4
    y = texto(c, x, y, 'O seu manuseio é bastante simples:-', lar, 9.6)
    for l in ['1o) Identificar a peça ou o sintoma (pelo índice, na página seguinte).',
              '2o) Na tabela de equivalência, localizar a referência (por exemplo, Q2, R13, J4) e o '
              'substituto aceito.',
              '3o) Os esquemas são divididos por bloco: potência, controle e sensores. Localizado o '
              'bloco, fica fácil encontrar o ponto de medida e a tensão esperada (pág. 10).']:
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
    x, lar = ML + 60, W - ML - MR - 120
    y = titulo(c, x, H - MT - 10, 'ÍNDICE', 12)
    y -= 6
    for t, n in itens:
        x1 = maquina(c, x, y, t, 10)
        num = f'{n:>2}'
        wn = pdfmetrics.stringWidth(num, 'Maquina', 10)
        pontos = ''
        while pdfmetrics.stringWidth(pontos + ' .', 'Maquina', 10) < (x + lar - wn - 8) - x1 - 6:
            pontos += ' .'
        maquina(c, x1 + 4, y, pontos, 10, cor=Color(0.35, 0.33, 0.3))
        maquina(c, x + lar, y, num, 10, alinha='dir')
        y -= 19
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
        ('Motores', '4 coreless 1020, MOSFET AO3400A, PWM de 20 kHz com 10 bits'),
        ('Alimentação', 'LiPo 1S 3,7 V 500 a 600 mAh, 25C ou mais; step-up MT3608 ajustado em 5,0 V'),
        ('Rádio', 'ESP-NOW no canal 1 pela estação terra (ESP32-C3); 50 comandos/s, 10 telemetrias/s'),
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
    caixa(c, 80, 395, 120, 54, ['BATERIA', 'LiPo 1S 3,7 V', '500-600 mAh'], grossa=True)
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
        ('J1', 'Bateria LiPo 1S', '500-600 mAh, 25C, Molex 51005', '1S de mesma capacidade. NUNCA 2S'),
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
        ('2', 'LED', 'LED azul da placa', 'código de piscadas: pág. 14'),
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
         'entre as fileiras. Bateria 1S de 500 a 600 mAh. Disco de fenolite de face simples.'),
        ('FASE 1 - FIRMWARE NO USB', 'Grave pelo PlatformIO (pio run -e esp32dev -t upload) e a terra (-e terra). '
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
         'Teste um motor por vez a 10% e confira o sentido (pág. 13). Desligar o Wi-Fi do celular para os '
         'motores em menos de 1 s.'),
        ('FASE 7 - MECÂNICA E PESAGEM', 'Motores nos tubos sem cola, placa no degrau com fita espuma, seta do '
         'frame = frente = lado do MT3608. Bateria embaixo, no centro, com velcro. Até 126 g; centro de '
         'gravidade a +-3 mm do meio.'),
        ('FASE 8 - EMPUXO NA BALANÇA', 'De cabeça para baixo sobre um peso. Empuxo/peso 1,6: ótimo; 1,4 a 1,6: '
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
        y = texto(c, ML, y, f'{i}. {p}', 470, 8.9, recuo=14) - 3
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
    ]
    tabela(c, ML, y, [('Mensagem', 268), ('Significa', 250), ('O que fazer', W - ML - MR - 518)], linhas, fs=8.1)


def defeitos(c):
    nova_pagina(c, 'Guia de pesquisa de defeitos')
    y = titulo(c, ML, H - MT, 'GUIA DE PESQUISA DE DEFEITOS', 11)
    linhas = [
        ('A rede VOASUL-TERRA não aparece', 'terra sem energia; firmware da terra', 'ligar o OTG ou usar power bank; regravar (-e terra)'),
        ('"SEM SINAL DO DRONE"', 'drone desligado, longe ou em outro canal', 'ligar; os dois no canal 1 (WIFI_CHANNEL)'),
        ('LED a 40 ms e não arma', 'falha fatal (IMU)', 'Serial; solda de IO16/IO18; BMI160 com SAO e CS no 3V3'),
        ('Um motor não gira', 'MOSFET, R de porta ou solda', 'medir PWM na porta (onda 1, pág. 10)'),
        ('Motor gira desarmado', 'MOSFET em curto ou sem pull-down', 'medir R5-R8 (10 k) e trocar Q'),
        ('Gira no próprio eixo ao decolar', 'hélice ou sentido trocado', 'conferir a pág. 13'),
        ('Capota assim que sai do chão', 'motor no canal errado ou BMI160 girado', 'teste de inclinação da fase 2'),
        ('Oscila rápido (zumbido)', 'ganho P ou D alto', 'baixar PID_RATE_*_KP / KD'),
        ('Balança devagar e cresce', 'P baixo ou I alto', 'subir KP ou baixar KI'),
        ('Altura sobe e desce em ALT HOLD', 'vento da hélice no BMP280; sonar solto', 'espuma no BMP280; firmar o sonar'),
        ('Pousa sozinho logo depois de decolar', 'bateria fraca ou drone pesado (paira acima de 65%)', 'carregar; tirar peso; fios mais grossos'),
        ('ESP32 reinicia ao acelerar', '5 V afundando', 'C2 colado no pino 5V; reajustar o MT3608; fio da bateria'),
        ('Sonar sem leitura', 'sem 5 V, divisor aberto, ou rente ao chão (< 3 cm)', 'medir 5 V no J2 e o divisor 1k/2k'),
        ('IR sempre acusando', 'trimpot sensível demais ou FC-51 no 5 V', 'girar o trimpot; alimentar no 3V3'),
        ('Fluxo óptico "sem leitura"', 'chão liso ou fora de 8 cm a 2,5 m', 'piso com textura; voar na faixa'),
        ('Gravação não começa', 'cabo só de carga', 'cabo de dados; segurar BOOT (no C3: BOOT + RESET)'),
    ]
    tabela(c, ML, y, [('Sintoma', 205), ('Causa provável', 245), ('Correção', W - ML - MR - 450)], linhas, fs=7.9)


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
    ]
    yb = tabela(c, ML, y, [('Ensaio', 150), ('Condição', 215), ('Critério', 230), ('Resultado', 80)], linhas, fs=8.0)
    texto(c, ML, yb - 18, 'Em toda rodada: motor nunca acima de 95%, nunca ligado desarmado; telemetria válida; '
          'laço a 400 Hz. 21 cenários x 30 sorteios de peso, motores, sensores e bateria = 630 rodadas, '
          'nenhuma falha. Repetir: cd drone/test && make sim.', 680, 8.4)
    carimbo(c, W - 120, 120, ['APROVADO', '630 / 630'], ang=-14, size=15)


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


# =============================================================== montagem do PDF

def main():
    c = canvas.Canvas(SAIDA + '.tmp', pagesize=(W, H))
    c.setTitle('VS-1 - Esquemario e Manual de Servico')
    c.setAuthor('VoaSul - Departamento Tecnico')
    capa(c)
    expediente(c)
    apresentacao(c)
    idx = indice_placeholder(c)
    caracteristicas(c)
    blocos(c)
    esquema(c, 0, 'Esquema: potência e motores')
    esquema(c, 1, 'Esquema: controle, rádio e sensores')
    equivalencia(c)
    formas_de_onda(c)
    pinagem(c)
    placa(c)
    ajustes(c)
    operacao(c)
    montagem(c)
    mensagens(c)
    defeitos(c)
    esquema(c, 2, 'Lista de materiais e ligações (netlist)')
    ensaios(c)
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
    doc.save(SAIDA, garbage=4, deflate=True)
    os.remove(SAIDA + '.tmp')
    print(f'{SAIDA}: {len(doc)} paginas')


if __name__ == '__main__':
    main()
