"""Motor geral de layout (docs/MOTOR_LAYOUT.md, seções 2 e 3).

Três peças, todas sem coordenadas fixas por PC:
- `rotear(pedidos, ...)`: roteia cabos ortogonais entre pontos de saída e conectores, escolhendo para cada cabo
  o traçado (formas com até 3 dobras e faixas numa grade) que minimiza cruzamentos, sobreposições, passagem
  sobre áreas proibidas (rótulos, marcadores) e comprimento. Busca gulosa + rodadas de "arrancar e refazer".
- `posicionar_numeros(...)`: põe o número de cada cabo numa posição livre perto do conector, fugindo de cabos,
  de outros números e de áreas proibidas.
- `largura_texto(...)` / `quebrar(...)`: medida aproximada de texto (Segoe UI/Helvetica) para dimensionar caixas.
  É só para o layout: o verificador mede de verdade no navegador.
"""
from geometria import cruzamentos

# ---------------------------------------------------------------- texto

# largura média por caractere, em "em" (fração do tamanho da fonte); conservador (arredondado para cima)
_LARGO = {**{c: .62 for c in "MW@%"}, **{c: .30 for c in "ilj.,;:!|'I1()[]tf"}, **{c: .66 for c in "ABCDEFGHKNOPQRSUVXYZ"},
          " ": .30, "→": .9, "←": .9, "·": .35, "›": .45}


def largura_texto(txt, fonte_mm, negrito=False):
    w = sum(_LARGO.get(c, .56) for c in txt) * fonte_mm
    return w * (1.07 if negrito else 1.0)


def quebrar(txt, largura_mm, fonte_mm, negrito=False):
    linhas, cur = [], ""
    for pal in txt.split():
        teste = (cur + " " + pal).strip()
        if cur and largura_texto(teste, fonte_mm, negrito) > largura_mm:
            linhas.append(cur)
            cur = pal
        else:
            cur = teste
    if cur:
        linhas.append(cur)
    return linhas


# ---------------------------------------------------------------- geometria de apoio

def _dist_ponto_seg(px, py, a, b):
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    qx, qy = ax + t * dx, ay + t * dy
    return ((px - qx) ** 2 + (py - qy) ** 2) ** .5


def _seg_na_caixa(a, b, cx):
    """Comprimento aproximado do segmento ortogonal (a, b) dentro da caixa cx = (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = cx
    if a[1] == b[1]:
        if not (y0 <= a[1] <= y1):
            return 0.0
        lo, hi = max(min(a[0], b[0]), x0), min(max(a[0], b[0]), x1)
        return max(0.0, hi - lo)
    if a[0] == b[0]:
        if not (x0 <= a[0] <= x1):
            return 0.0
        lo, hi = max(min(a[1], b[1]), y0), min(max(a[1], b[1]), y1)
        return max(0.0, hi - lo)
    return 0.0


def _proximo_paralelo(a, b, outros, folga):
    """Quanto o segmento (a, b) corre colado (< folga) a segmentos paralelos de outros cabos."""
    total = 0.0
    for c, d in outros:
        if a[1] == b[1] and c[1] == d[1] and abs(a[1] - c[1]) < folga:
            lo, hi = max(min(a[0], b[0]), min(c[0], d[0])), min(max(a[0], b[0]), max(c[0], d[0]))
            total += max(0.0, hi - lo)
        elif a[0] == b[0] and c[0] == d[0] and abs(a[0] - c[0]) < folga:
            lo, hi = max(min(a[1], b[1]), min(c[1], d[1])), min(max(a[1], b[1]), max(c[1], d[1]))
            total += max(0.0, hi - lo)
    return total


def _limpar(pts):
    """Tira pontos repetidos e vértices colineares."""
    out = []
    for p in pts:
        p = (round(p[0], 2), round(p[1], 2))
        if out and out[-1] == p:
            continue
        if len(out) >= 2 and ((out[-2][0] == out[-1][0] == p[0]) or (out[-2][1] == out[-1][1] == p[1])):
            out[-1] = p
            continue
        out.append(p)
    return out


_DIR = {"cima": (0, -1), "baixo": (0, 1), "esq": (-1, 0), "dir": (1, 0)}


def _cruz_contra(pts, segs_outros):
    """Cruzamentos/sobreposições do caminho `pts` contra uma lista de segmentos ortogonais de outros cabos."""
    n = 0
    for a1, a2 in zip(pts, pts[1:]):
        ah = a1[1] == a2[1]
        ax0, ax1 = min(a1[0], a2[0]), max(a1[0], a2[0])
        ay0, ay1 = min(a1[1], a2[1]), max(a1[1], a2[1])
        for b1, b2 in segs_outros:
            bh = b1[1] == b2[1]
            bx0, bx1 = min(b1[0], b2[0]), max(b1[0], b2[0])
            by0, by1 = min(b1[1], b2[1]), max(b1[1], b2[1])
            if ah and not bh:
                if ax0 + .2 < b1[0] < ax1 - .2 and by0 + .2 < a1[1] < by1 - .2:
                    n += 1
            elif bh and not ah:
                if bx0 + .2 < a1[0] < bx1 - .2 and ay0 + .2 < b1[1] < ay1 - .2:
                    n += 1
            elif ah and bh:
                if abs(a1[1] - b1[1]) < .6 and min(ax1, bx1) - max(ax0, bx0) > .2:
                    n += 1
            else:
                if abs(a1[0] - b1[0]) < .6 and min(ay1, by1) - max(ay0, by0) > .2:
                    n += 1
    return n


# ---------------------------------------------------------------- roteador

def candidatos(sai, sai_dir, chega, chega_dir, grade_x, grade_y, toco=6.0):
    """Traçados ortogonais de `sai` até `chega`.

    `sai_dir`: direção em que o cabo deixa a peça; `chega_dir`: de que lado o cabo encosta no conector
    (ex.: "baixo" = vem de baixo e sobe até o conector).
    """
    dx, dy = _DIR[sai_dir]
    s1 = (sai[0] + dx * toco, sai[1] + dy * toco)
    ex, ey = _DIR[chega_dir]
    c1 = (chega[0] + ex * toco, chega[1] + ey * toco)
    base_ini, base_fim = [sai, s1], [c1, chega]
    out = [
        base_ini + [(c1[0], s1[1])] + base_fim,                   # L: horizontal, depois vertical
        base_ini + [(s1[0], c1[1])] + base_fim,                   # L: vertical, depois horizontal
    ]
    for gx in grade_x:                                            # Z por uma faixa vertical
        out.append(base_ini + [(gx, s1[1]), (gx, c1[1])] + base_fim)
    for gy in grade_y:                                            # Z por uma faixa horizontal
        out.append(base_ini + [(s1[0], gy), (c1[0], gy)] + base_fim)
    for gx in grade_x[::4]:                                       # U com faixa vertical e horizontal
        for gy in grade_y[::4]:
            out.append(base_ini + [(s1[0], gy), (gx, gy), (gx, c1[1])] + base_fim)
            out.append(base_ini + [(gx, s1[1]), (gx, gy), (c1[0], gy)] + base_fim)
    validos = []
    for c in out:
        c = _limpar(c)
        if len(c) < 2:
            continue
        # o cabo tem de sair da peça na direção pedida e encostar no conector vindo do lado pedido
        d0 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
        d1 = (c[-1][0] - c[-2][0], c[-1][1] - c[-2][1])
        if (d0[0] * dx < 0 or d0[1] * dy < 0) or (dx and d0[0] == 0) or (dy and d0[1] == 0):
            continue
        if (d1[0] * ex > 0 or d1[1] * ey > 0) or (ex and d1[0] == 0) or (ey and d1[1] == 0):
            continue
        validos.append(c)
    return validos


def _distancia_caixa(a, b, cx):
    """Distância do ponto médio do segmento até a caixa cx (0 se dentro)."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx = max(cx[0] - mx, 0, mx - cx[2])
    dy = max(cx[1] - my, 0, my - cx[3])
    return (dx * dx + dy * dy) ** .5


def _custo(pts, outros_segs, proibidas, area, ja_cruzados=None, atrator=None):
    segs = list(zip(pts, pts[1:]))
    if any(not (s[0][0] == s[1][0] or s[0][1] == s[1][1]) for s in segs):
        return 1e12
    x0, y0, x1, y1 = area
    if any(not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1) for p in pts):
        return 1e11
    c = 0.0
    comprimento = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in segs)
    c += comprimento
    c += 6 * (len(segs) - 1)                                       # cada dobra custa um pouco
    for cx, peso in proibidas:
        for a, b in segs[1:-1]:                                  # os tocos de ponta podem encostar nas próprias peças
            c += peso * _seg_na_caixa(a, b, cx)
    if atrator:                                                    # cabo rente à placa: trecho longe dela custa mais
        caixa_a, peso_a = atrator
        for a, b in segs[1:-1]:
            comp = abs(a[0] - b[0]) + abs(a[1] - b[1])
            c += peso_a * comp * _distancia_caixa(a, b, caixa_a)
    return c


def rotear(pedidos, area, proibidas=(), grade=4.0, rodadas=3, atrator=None):
    """Roteia todos os pedidos. Cada pedido: dict com `id`, `sai`, `sai_dir`, `chega`, `chega_dir`.

    `area` = (x0, y0, x1, y1) onde os cabos podem passar; `proibidas` = [(caixa, peso)] que os cabos devem evitar.
    Devolve {id: pontos} e o total de cruzamentos que sobrou (0 é o esperado).
    """
    x0, y0, x1, y1 = area
    gx = [x0 + 3 + i * grade for i in range(int((x1 - x0 - 6) / grade) + 1)]
    gy = [y0 + 3 + i * grade for i in range(int((y1 - y0 - 6) / grade) + 1)]
    cands = {p["id"]: candidatos(p["sai"], p["sai_dir"], p["chega"], p["chega_dir"], gx, gy, p.get("toco", 6.0)) for p in pedidos}
    # ordem inicial: os mais curtos primeiro (eles têm menos alternativas boas)
    ordem = sorted(pedidos, key=lambda p: abs(p["sai"][0] - p["chega"][0]) + abs(p["sai"][1] - p["chega"][1]))

    def melhor_para(pid, outros):
        outros_pts = [outros[k] for k in outros if k != pid]
        segs_outros = [s for pts in outros_pts for s in zip(pts, pts[1:])]
        melhor, mc = None, None
        for pts in cands[pid]:
            base = _custo(pts, None, proibidas, area, atrator=atrator)
            if base >= 1e10:
                continue
            cr = _cruz_contra(pts, segs_outros)
            colado = sum(_proximo_paralelo(a, b, segs_outros, 2.2) for a, b in zip(pts, pts[1:]))
            custo = cr * 100000 + colado * 400 + base
            if mc is None or custo < mc:
                melhor, mc = pts, custo
        return melhor

    def custo_total(r):
        tot = 0.0
        for pid, pts in r.items():
            tot += _custo(pts, None, proibidas, area, atrator=atrator)
        return cruzamentos(list(r.values())) * 100000 + tot

    def resolver(ordem_local):
        r = {}
        for p in ordem_local:
            r[p["id"]] = melhor_para(p["id"], r)
        for _ in range(rodadas):                                   # arrancar e refazer
            mudou = False
            for p in ordem_local:
                novo = melhor_para(p["id"], r)
                if novo != r[p["id"]]:
                    r[p["id"]] = novo
                    mudou = True
            if not mudou:
                break
        return r

    # várias ordens de partida (a gulosa depende da ordem); fica a de menor custo total
    import random
    sorteio = random.Random(7)                                     # determinístico: mesma entrada, mesmo desenho
    ordens = [ordem, ordem[::-1], sorted(pedidos, key=lambda p: (p["sai"][0], p["sai"][1])),
              sorted(pedidos, key=lambda p: (-p["sai"][0], p["sai"][1])), sorted(pedidos, key=lambda p: p["chega"][0])]
    for _ in range(4):
        o = list(pedidos)
        sorteio.shuffle(o)
        ordens.append(o)
    melhor_r, melhor_c = None, None
    for o in ordens:
        r = resolver(o)
        c = custo_total(r)
        if melhor_c is None or c < melhor_c:
            melhor_r, melhor_c = r, c
        if cruzamentos(list(melhor_r.values())) == 0:          # achou um traçado sem cruzamento: basta
            break
    return melhor_r, cruzamentos(list(melhor_r.values()))


# ---------------------------------------------------------------- números (badges)

def posicionar_numeros(alvos, segs, proibidas=(), raio=4.6, area=None):
    """Escolhe a posição de cada número perto do seu ponto, fugindo de cabos, outros números e áreas proibidas.

    `alvos`: lista de (id, (x, y), segmentos_do_proprio_cabo). Devolve {id: (x, y)}.
    """
    direcoes = [(1, -1), (-1, -1), (1, 1), (-1, 1), (1, 0), (-1, 0), (0, -1), (0, 1)]
    colocados, saida = [], {}
    for aid, (x, y), proprios in alvos:
        melhor, mc = None, None
        for dist in (8, 11, 15, 20):
            for dx, dy in direcoes:
                n = (dx * dx + dy * dy) ** .5
                cx, cy = x + dx / n * dist, y + dy / n * dist
                if area and not (area[0] + raio <= cx <= area[2] - raio and area[1] + raio <= cy <= area[3] - raio):
                    continue
                custo = dist
                for a, b in segs:
                    d = _dist_ponto_seg(cx, cy, a, b)
                    if d < raio + 0.9:
                        custo += 1000 if (a, b) not in proprios else 300
                for (ox, oy) in colocados:
                    if ((cx - ox) ** 2 + (cy - oy) ** 2) ** .5 < 2 * raio + 1.2:
                        custo += 5000
                for cxa, peso in proibidas:
                    if cxa[0] - raio < cx < cxa[2] + raio and cxa[1] - raio < cy < cxa[3] + raio:
                        custo += peso
                if mc is None or custo < mc:
                    melhor, mc = (cx, cy), custo
            if mc is not None and mc < 100:
                break
        saida[aid] = melhor
        colocados.append(melhor)
    return saida


def caminho_d(pts):
    """Pontos -> 'M x y H.. V..' (formato que escala.rota arredonda)."""
    out = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for a, b in zip(pts, pts[1:]):
        out.append(f"H{b[0]:.1f}" if a[1] == b[1] else f"V{b[1]:.1f}")
    return " ".join(out)
