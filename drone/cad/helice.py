#!/usr/bin/env python3
"""
Gerador de helice para o coreless 1020.

    python3 helice.py                  # 80 mm, furo compensado para FDM (filamento)
    python3 helice.py --resina         # furo exato de 1,00 mm (impressora de resina)
    python3 helice.py --d 65 --p 26    # outro diametro e passo
    python3 helice.py --teste-furo     # pecinha com 5 furos para calibrar a sua impressora

ANTES DE IMPRIMIR, LEIA:

Helice impressa NAO e para voar. Ela sai desbalanceada -- e desbalanceamento a
30.000 rpm vira vibracao que o BMI160 le como movimento, o termo D do PID
amplifica, e o drone chia parado no ar. Alem disso, camada de FDM delamina sob
forca centrifuga, e o fragmento sai a 100 km/h. **Use oculos de protecao mesmo
para testar.**

Para o que ela serve:
  - conferir a folga da helice no frame antes das de verdade chegarem
  - verificar o encaixe de 1 mm no eixo
  - girar em rotacao baixa na bancada para checar sentido de giro e o mixer

Para voar, compre injetada. A especificacao esta no fim deste arquivo.

--------------------------------------------------------------------------

Geometria: pa torcida de verdade, nao chapa plana. O angulo em cada raio sai do
passo: theta(r) = atan(P / (2*pi*r)). Perto do cubo isso da 44 graus, na ponta
7 graus -- e essa torcao e o que faz a pa inteira trabalhar com o mesmo angulo
de ataque, em vez de so o meio dela empurrar ar.
"""

import argparse
import math
import struct

from frame import tube, volume, write_stl

P = dict(
    diam    = 80.0,   # diametro: o MAXIMO do frame de palito (ver DIAM_MAX abaixo)
    pitch   = 27.0,   # passo: avanco por volta. Era 30 com 75 mm; baixou para a
                      # helice maior nao pesar demais no motor e na bateria
    blades  = 2,      # duas pas: mais eficiente que tres no mesmo diametro
    hub_r   = 4.0,
    hub_h   = 5.0,
    bore    = 1.0,    # eixo do 1020: o furo que tem de SAIR na peca
    comp    = 0.15,   # FDM fecha furo pequeno ~0,1-0,2 mm: desenha 1,15 para sair 1,00
    root_r  = 3.0,    # a pa comeca dentro do cubo, para soldar as duas pecas
    c_root  = 5.0,    # corda na raiz
    c_max   = 9.0,    # corda maxima (em 0,6 do raio)
    c_tip   = 4.0,    # corda na ponta
    t_root  = 1.1,    # espessura na raiz
    t_tip   = 0.5,
    t_edge  = 0.5,    # espessura minima no bordo (senao nao imprime)
    camber  = 0.04,
    nsta    = 20,     # estacoes ao longo do raio
    npts    = 12,     # pontos por lado do perfil
)

# Limite do frame de palito (frame_palito.py): motor a 92 mm do centro, e os
# componentes altos (ESP32, MT3608 -- sobem ate 66 mm, ACIMA do plano da helice
# a 63 mm) ficam dentro do disco de 97 mm. A ponta da pa nao pode passar por
# cima deles: raio max = 92 - 48,5 - folga. Com 3,5 mm de folga -> 80 mm.
# (Entre motores vizinhos sao 130 mm: nao e isso que limita.)
R_MOTOR, R_DISCO, FOLGA = 92.0, 97.0 / 2, 3.5
DIAM_MAX = 2 * (R_MOTOR - R_DISCO - FOLGA)

# ---------------------------------------------------------------- perfil

def corda(x, p):
    """Distribuicao de corda: sobe da raiz ate 0,6R e afina ate a ponta."""
    if x < 0.6:
        u = x / 0.6
        return p['c_root'] + (p['c_max'] - p['c_root']) * (1 - (1 - u) ** 2)
    u = (x - 0.6) / 0.4
    return p['c_max'] + (p['c_tip'] - p['c_max']) * u ** 1.5


def secao(c, t, p):
    """Perfil: linha media parabolica com espessura eliptica. Devolve o
    contorno fechado no plano (corda, espessura)."""
    n = p['npts']
    up, lo = [], []
    for i in range(n + 1):
        s = i / n
        yc = 4 * p['camber'] * s * (1 - s) * c
        yt = 0.5 * (t * math.sqrt(max(0.0, 1 - (2 * s - 1) ** 2)) + p['t_edge'])
        u = s * c - c / 2                      # centrado na meia-corda
        up.append((u, yc + yt))
        lo.append((u, yc - yt))
    return up + lo[::-1]


def pa(p, phi):
    """Uma pa, girada de phi ao redor do cubo."""
    R = p['diam'] / 2
    r0 = p['root_r']
    secs = []
    for i in range(p['nsta'] + 1):
        x = i / p['nsta']
        r = r0 + (R - r0) * x
        c = corda(x, p)
        t = p['t_root'] + (p['t_tip'] - p['t_root']) * x
        th = math.atan2(p['pitch'], 2 * math.pi * max(r, 1.0))
        co, si = math.cos(th), math.sin(th)
        cf, sf = math.cos(phi), math.sin(phi)
        pts = []
        for u, v in secao(c, t, p):
            y = u * co - v * si
            z = u * si + v * co
            pts.append((r * cf - y * sf, r * sf + y * cf, z))
        secs.append(pts)

    t = []
    m = len(secs[0])
    for i in range(len(secs) - 1):
        a, b = secs[i], secs[i + 1]
        for j in range(m):
            k = (j + 1) % m
            t.append([a[j], b[j], b[k]])
            t.append([a[j], b[k], a[k]])
    for s, inv in ((secs[0], False), (secs[-1], True)):   # tampa raiz e ponta
        for j in range(1, m - 1):
            tri = [s[0], s[j], s[j + 1]]
            t.append(tri[::-1] if inv else tri)
    return t


SEG_FURO = 96


def raio_desenho(p):
    """Raio do poligono do furo. Os vertices ficam FORA do circulo (poligono
    circunscrito), entao a parte mais estreita do furo -- o meio das facetas --
    mede exatamente bore + comp. Poligono inscrito sairia menor que o pedido."""
    return (p['bore'] + p.get('comp', 0.0)) / 2 / math.cos(math.pi / SEG_FURO)


def build(p, ccw=True):
    t = tube(0, 0, raio_desenho(p), p['hub_r'], -p['hub_h'] / 2, p['hub_h'] / 2, seg=SEG_FURO)
    for k in range(p['blades']):
        t += pa(p, 2 * math.pi * k / p['blades'])
    if not ccw:
        # espelha em Y e reinverte a ordem, senao as normais viram para dentro
        t = [[(v[0], -v[1], v[2]) for v in tri][::-1] for tri in t]
        # MARCA da CW: um anel em cima do cubo (simetrico: nao desbalanceia). Sem anel = CCW.
        t += tube(0, 0, 3.0, 3.7, p['hub_h'] / 2 - 0.01, p['hub_h'] / 2 + 0.5)
    return t


def une(tris):
    """Funde cubo e pas num solido so (alguns fatiadores imprimem pecas sobrepostas
    separadas). Precisa de trimesh + manifold3d; sem eles, devolve como esta."""
    try:
        import trimesh
        m = trimesh.Trimesh(vertices=[v for tri in tris for v in tri],
                            faces=[[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(tris))], process=True)
        partes = m.split(only_watertight=False)
        u = trimesh.boolean.union(partes, engine='manifold') if len(partes) > 1 else m
        return [[tuple(map(float, u.vertices[i])) for i in f] for f in u.faces], True
    except Exception:
        return tris, False

# ---------------------------------------------------------------- saida

def teste_furo(p, nome='teste_furo.stl'):
    """Cinco cubos iguais ao da helice, lado a lado, com furo desenhado de
    bore+comp-0,10 ate bore+comp+0,10. Imprima, teste no eixo (ou na broca de
    1,0) e veja qual entra apertado. O PINO marca a ponta do furo MENOR."""
    t, desl = [], [-0.10, -0.05, 0.0, 0.05, 0.10]
    for i, d in enumerate(desl):
        q = dict(p, comp=p.get('comp', 0.0) + d)
        x = (i - 2) * 10.0
        t += [[(v[0] + x, v[1], v[2] + p['hub_h'] / 2) for v in tri]
              for tri in tube(0, 0, raio_desenho(q), p['hub_r'], -p['hub_h'] / 2, p['hub_h'] / 2, seg=SEG_FURO)]
        if i < 4:                                   # ponte ate o proximo cubo
            t += box_(x + 3.5, -1.0, 0, x + 6.5, 1.0, 1.2)
    t += box_(-20 - 7.0, -1.0, 0, -20 - 3.5, 1.0, 3.0)   # pino na ponta do menor
    tris, _ = une(t)
    write_stl(tris, nome)
    return [p['bore'] + p.get('comp', 0.0) + d for d in desl]


def box_(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [[v[a], v[b], v[c]] for a, b, c in f]


def mede_furo(tris, z=0.0):
    """Menor distancia do eixo ate a parede do furo, cortando a malha em z."""
    best = 9e9
    for tri in tris:
        for i in range(3):
            a, b = tri[i], tri[(i + 1) % 3]
            if (a[2] - z) * (b[2] - z) < 0:
                u = (z - a[2]) / (b[2] - a[2])
                x, y = a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1])
                best = min(best, math.hypot(x, y))
        # aresta inteira no plano nao acontece em z=0.0 com este cubo (vai de -h/2 a h/2)
    # o corte pega os vertices das facetas; o meio da faceta e o ponto mais perto
    return 2 * best * math.cos(math.pi / SEG_FURO)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--d', type=float, help='diametro, mm')
    ap.add_argument('--p', type=float, help='passo, mm')
    ap.add_argument('--pas', type=int, help='numero de pas')
    ap.add_argument('--furo', type=float, help='furo que tem de sair na peca, mm (padrao 1,0)')
    ap.add_argument('--comp', type=float, help='compensacao do furo para FDM, mm (padrao 0,15)')
    ap.add_argument('--resina', action='store_true', help='furo exato, sem compensacao')
    ap.add_argument('--teste-furo', action='store_true', help='so gera teste_furo.stl')
    args = ap.parse_args()

    p = dict(P)
    if args.d:    p['diam'] = args.d
    if args.p:    p['pitch'] = args.p
    if args.pas:  p['blades'] = args.pas
    if args.furo: p['bore'] = args.furo
    if args.comp is not None: p['comp'] = args.comp
    if args.resina: p['comp'] = 0.0

    if args.teste_furo:
        ds = teste_furo(p)
        print("  teste_furo.stl  furos desenhados: " + "  ".join(f"{d:.2f}" for d in ds) + " mm")
        print("  (o pino fica do lado do menor; o do meio e o da helice)")
        return

    if p['diam'] > DIAM_MAX + 0.01:
        print(f"  ATENCAO: {p['diam']:.0f} mm passa do maximo do frame de palito "
              f"({DIAM_MAX:.0f} mm): a ponta vai bater no ESP32/MT3608.")

    jogo = []
    for nome, ccw in (('helice_ccw.stl', True), ('helice_cw.stl', False)):
        tris, unido = une(build(p, ccw))
        write_stl(tris, nome)
        g = abs(volume(tris)) / 1000.0 * 1.24
        print(f"  {nome:<18} {len(tris):5d} triangulos   {g:.2f} g{'   (solido unico)' if unido else ''}"
              f"   furo no STL {mede_furo(tris):.2f} mm")
        for k in range(2):                       # jogo: 2 de cada, uma embaixo da outra
            dy = (0 if ccw else 2 * 16) + k * 16
            jogo += [[(v[0], v[1] + dy, v[2]) for v in tri] for tri in tris]
    write_stl(jogo, 'helices_jogo4.stl')
    print("  helices_jogo4.stl  2 CCW + 2 CW numa impressao so")
    teste_furo(p)
    print("  teste_furo.stl     5 furos para calibrar (imprima ANTES)")

    R = p['diam'] / 2
    print(f"\n  diametro {p['diam']:.0f} mm (max do frame {DIAM_MAX:.0f}), passo {p['pitch']:.0f} mm, "
          f"{p['blades']} pas")
    print(f"  furo: sai {p['bore']:.2f} mm; desenhado {p['bore'] + p['comp']:.2f} mm "
          f"({'compensado para FDM' if p['comp'] else 'exato, para resina'})")
    for r in (5, 10, 20, R):
        th = math.degrees(math.atan2(p['pitch'], 2 * math.pi * r))
        print(f"    r = {r:4.1f} mm  ->  {th:4.1f} graus")
    print("\n  Imprima 2 de cada sentido. E hélice de bancada -- para voar,"
          "\n  compre injetada (ver o cabecalho deste arquivo).")


if __name__ == '__main__':
    main()
