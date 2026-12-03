"""Geometria comum ao gerador (escala.py) e ao verificador (verificador.py).

Só biblioteca padrão. Caminhos são listas de pontos (x, y); os caminhos de chamada e de cabo são ortogonais
(segmentos horizontais ou verticais), mas as funções de caixa e de saída da área aceitam qualquer segmento.
"""
import re


def segmentos(pts):
    return list(zip(pts, pts[1:]))


def _ortogonal(p, q):
    return p[0] == q[0] or p[1] == q[1]


def _cruza_inclinado(a1, a2, b1, b2):
    """Cruzamento próprio (fora das pontas) de dois segmentos quaisquer; devolve o ponto ou None."""
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = a1, a2, b1, b2
    den = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(den) < 1e-9:
        return None                       # paralelos (sobreposição inclinada não é tratada)
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / den
    u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / den
    if .01 < t < .99 and .01 < u < .99:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None


def cruzamentos_detalhe(caminhos_pts):
    """Cruzamentos e sobreposições entre caminhos ortogonais.

    Devolve uma lista de (i, j, (x, y)): os caminhos i e j se cruzam (ou correm um sobre o outro) perto de (x, y).
    É a mesma regra que o gerador usa para escolher a ordem das caixas (escala.organizar_chamadas).
    """
    segs = [segmentos(c) for c in caminhos_pts]
    achados = []
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            for (a1, a2) in segs[i]:
                for (b1, b2) in segs[j]:
                    if not (_ortogonal(a1, a2) and _ortogonal(b1, b2)):   # segmento inclinado: teste geral
                        pt = _cruza_inclinado(a1, a2, b1, b2)
                        if pt:
                            achados.append((i, j, pt))
                        continue
                    ah, bh_ = a1[1] == a2[1], b1[1] == b2[1]
                    if ah and not bh_:
                        y, xa, xb = a1[1], min(a1[0], a2[0]), max(a1[0], a2[0])
                        x, ya, yb = b1[0], min(b1[1], b2[1]), max(b1[1], b2[1])
                        if xa + .2 < x < xb - .2 and ya + .2 < y < yb - .2:
                            achados.append((i, j, (x, y)))
                    elif bh_ and not ah:
                        y, xa, xb = b1[1], min(b1[0], b2[0]), max(b1[0], b2[0])
                        x, ya, yb = a1[0], min(a1[1], a2[1]), max(a1[1], a2[1])
                        if xa + .2 < x < xb - .2 and ya + .2 < y < yb - .2:
                            achados.append((i, j, (x, y)))
                    elif ah and bh_ and abs(a1[1] - b1[1]) < .6:
                        lo = max(min(a1[0], a2[0]), min(b1[0], b2[0]))
                        hi = min(max(a1[0], a2[0]), max(b1[0], b2[0]))
                        if hi - lo > .2:
                            achados.append((i, j, ((lo + hi) / 2, (a1[1] + b1[1]) / 2)))
                    elif not ah and not bh_ and abs(a1[0] - b1[0]) < .6:
                        lo = max(min(a1[1], a2[1]), min(b1[1], b2[1]))
                        hi = min(max(a1[1], a2[1]), max(b1[1], b2[1]))
                        if hi - lo > .2:
                            achados.append((i, j, ((a1[0] + b1[0]) / 2, (lo + hi) / 2)))
    return achados


def cruzamentos(caminhos_pts):
    """Quantidade de cruzamentos e sobreposições entre caminhos ortogonais (listas de pontos)."""
    return len(cruzamentos_detalhe(caminhos_pts))


def comprimento_dentro(pts, caixa, folga=0.0):
    """Comprimento da poligonal `pts` que fica dentro da caixa (x0, y0, x1, y1), alargada por `folga`."""
    x0, y0, x1, y1 = caixa
    x0, y0, x1, y1 = x0 - folga, y0 - folga, x1 + folga, y1 + folga
    total = 0.0
    for (ax, ay), (bx, by) in segmentos(pts):
        t0, t1 = 0.0, 1.0
        dx, dy = bx - ax, by - ay
        ok = True
        for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
            if p == 0:
                if q < 0:
                    ok = False
                    break
            else:
                r = q / p
                if p < 0:
                    t0 = max(t0, r)
                else:
                    t1 = min(t1, r)
                if t0 > t1:
                    ok = False
                    break
        if ok and t1 >= t0:
            total += (t1 - t0) * (dx * dx + dy * dy) ** .5
    return total


def primeiro_ponto_dentro(pts, caixa, folga=0.0):
    """Um ponto da poligonal dentro da caixa (o do meio do trecho de dentro); None se não entra."""
    x0, y0, x1, y1 = caixa
    x0, y0, x1, y1 = x0 - folga, y0 - folga, x1 + folga, y1 + folga
    for (ax, ay), (bx, by) in segmentos(pts):
        t0, t1 = 0.0, 1.0
        dx, dy = bx - ax, by - ay
        ok = True
        for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
            if p == 0:
                if q < 0:
                    ok = False
                    break
            else:
                r = q / p
                if p < 0:
                    t0 = max(t0, r)
                else:
                    t1 = min(t1, r)
                if t0 > t1:
                    ok = False
                    break
        if ok and t1 >= t0:
            tm = (t0 + t1) / 2
            return (ax + dx * tm, ay + dy * tm)
    return None


def caixa_de_pontos(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def intersecao(a, b):
    """Retângulo de interseção de duas caixas (x0, y0, x1, y1); None se não se tocam."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 < x0 or y1 < y0:
        return None
    return (x0, y0, x1, y1)


_NUM = r"-?\d+\.?\d*(?:e-?\d+)?|-?\.\d+"


def pontos_de_caminho(d):
    """Vértices de um `d` com M, L, H, V, Q, C, A, Z (maiúsculos ou minúsculos).

    Curvas entram pelos pontos de controle: para os cantos arredondados do gerador (Q) isso devolve o canto original,
    ou seja, o caminho ortogonal de antes do arredondamento. Para Bézier (mangueiras) é só uma aproximação grossa.
    """
    toks = re.findall(r"[MmLlHhVvQqCcAaZz]|" + _NUM, d)
    pts, cur, ini, i, cmd = [], (0.0, 0.0), None, 0, None

    def num():
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if ini is not None:
                    pts.append(ini)
                    cur = ini
                continue
        rel = cmd.islower()
        c = cmd.upper()
        bx, by = cur if rel else (0.0, 0.0)
        if c == "M":
            cur = (bx + num(), by + num())
            ini = cur
            cmd = "l" if rel else "L"
            pts.append(cur)
        elif c == "L":
            cur = (bx + num(), by + num())
            pts.append(cur)
        elif c == "H":
            cur = ((bx if rel else 0.0) + num(), cur[1])
            pts.append(cur)
        elif c == "V":
            cur = (cur[0], (by if rel else 0.0) + num())
            pts.append(cur)
        elif c == "Q":
            ctrl = (bx + num(), by + num())
            cur = (bx + num(), by + num())
            pts.extend([ctrl, cur])
        elif c == "C":
            c1 = (bx + num(), by + num())
            c2 = (bx + num(), by + num())
            cur = (bx + num(), by + num())
            pts.extend([c1, c2, cur])
        elif c == "A":                                   # arco (salto): raios, rotação, flags e ponto final
            for _ in range(5):
                num()
            cur = (bx + num(), by + num())
            pts.append(cur)
        else:
            break
    return pts
