"""Peças de desenho SVG comuns à vista lateral e à placa (marcação para o verificador, fios, números, ondas de ar).

Nada aqui sabe de um PC específico: só formas e a marcação `data-*` que o verificador lê
(docs/MOTOR_LAYOUT.md, seção 5.1). Sem `id`, nada é marcado.
"""
from __future__ import annotations

import re
from html import escape as _escape


def e(txt) -> str:
    return _escape(str(txt), quote=True)


__all__ = ["e", "marca", "rota", "fio", "badge", "ponta", "ondas_ar", "caminho_d"]


def marca(v, id_, dono=None, halo=False, cont=False):
    """Atributos de marcação para o verificador. Sem id, não marca nada."""
    if not id_:
        return ""
    s = f' data-v="{v}" data-id="{e(id_)}"'
    if dono:
        s += f' data-dono="{e(dono)}"'
    if halo:
        s += ' data-halo="1"'
    if cont:
        s += ' data-cont="1"'
    return s


def caminho_d(pts):
    """Pontos -> 'M x y H.. V..' (formato que `rota` arredonda)."""
    out = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for a, b in zip(pts, pts[1:]):
        out.append(f"H{b[0]:.1f}" if a[1] == b[1] else f"V{b[1]:.1f}")
    return " ".join(out)


def rota(d, r=4):
    """Caminho ortogonal (M x y, H x, V y) com cantos arredondados de raio r."""
    toks = re.findall(r"[MHV]|-?\d+\.?\d*", d)
    pts, i, cur = [], 0, None
    while i < len(toks):
        c = toks[i]
        if c == "M":
            cur = (float(toks[i + 1]), float(toks[i + 2]))
            i += 3
        elif c == "H":
            cur = (float(toks[i + 1]), cur[1])
            i += 2
        else:
            cur = (cur[0], float(toks[i + 1]))
            i += 2
        pts.append(cur)

    def recua(p, q, dist):
        dx, dy = q[0] - p[0], q[1] - p[1]
        comp = max(abs(dx), abs(dy)) or 1
        k = min(dist, comp / 2) / comp
        return (q[0] - dx * k, q[1] - dy * k)

    out = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        p1, p2 = recua(a, b, r), recua(c, b, r)
        out.append(f"L{p1[0]:.1f} {p1[1]:.1f} Q{b[0]:.1f} {b[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}")
    out.append(f"L{pts[-1][0]:.1f} {pts[-1][1]:.1f}")
    return " ".join(out)


def fio(d, cls, atras=False, id_="", dono=None, raio=4):
    return f'<path d="{rota(d, raio)}" class="w {cls}{" atras" if atras else ""}"{marca("linha", id_, dono or id_)}/>'


def badge(x, y, n, cls, id_="", dono=None, k=1.0):
    """Número dentro de um círculo. `k` escala o raio e a fonte (desenhos em escala menor que 1:2)."""
    dono = dono or id_
    r = 4.6 * k
    return (f'<g class="bd {cls}"><circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}"{marca("marcador", id_, dono)}/>'
            f'<text x="{x:.1f}" y="{y + 1.9 * k:.1f}" text-anchor="middle"{marca("texto", id_ + ".n" if id_ else "", dono)}>{e(n)}</text></g>')


def ponta(xy, n, cls, dx=7, dy=-7, id_="", dono=None, k=1.0):
    x, y = xy
    dono = dono or id_
    return (f'<circle cx="{x}" cy="{y}" r="1.8" class="pt {cls}"{marca("marcador", id_ + ".pt" if id_ else "", dono)}/>'
            + badge(x + dx * k, y + dy * k, n, cls, id_ + ".bd" if id_ else "", dono, k))


def ondas_ar(x, y, comprimento, eixo, cls, n=3, espaco=8.0, amp=2.4, marca_=""):
    """Símbolo de fluxo de ar (como no ar-condicionado): `n` linhas onduladas paralelas.

    eixo "h": ondas na horizontal a partir de (x, y), andando `comprimento` (negativo = para a esquerda);
    eixo "v": ondas na vertical, andando `comprimento` (negativo = para cima).
    `cls`: "frio" (entrada, azul) ou "quente" (saída, vermelho).
    """
    out = []
    sinal = 1 if comprimento >= 0 else -1
    L = abs(comprimento)
    passos = 4
    for k in range(n):
        off = (k - (n - 1) / 2) * espaco
        d = [f"M{x:.1f} {y + off:.1f}"] if eixo == "h" else [f"M{x + off:.1f} {y:.1f}"]
        for i in range(passos):
            a1 = (i + 1) * L / passos
            meio = (i + .5) * L / passos
            onda = amp if i % 2 == 0 else -amp
            if eixo == "h":
                d.append(f"Q{x + sinal * meio:.1f} {y + off + onda:.1f} {x + sinal * a1:.1f} {y + off:.1f}")
            else:
                d.append(f"Q{x + off + onda:.1f} {y + sinal * meio:.1f} {x + off:.1f} {y + sinal * a1:.1f}")
        m_k = re.sub(r'data-id="([^"]*)"', lambda mm_: f'data-id="{mm_.group(1)}{k + 1}"', marca_)   # id único por onda
        out.append(f'<path d="{" ".join(d)}" class="onda {cls}"{m_k}/>')
    return "".join(out)
