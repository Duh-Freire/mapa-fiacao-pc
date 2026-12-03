"""Slots de expansão (PCIe): rótulo de slot vai para a forma comprida do slot, não para um grupo de pinos.

As formas de slot passam de `DIM_MAX_FORMA` e ficam fora dos grupos de conector; sem este passo o rótulo PCIEX16 cai
na bateria, num furo ou num header vizinho. Vale para os dois estilos (setas/linhas guia e numerado):

1. Slots: retângulo ou polígono comprido (lado maior >= 45 pt, menor entre 3 e 14 pt, razão >= 6) dentro da placa,
   ou feixe de 2+ retas longas paralelas com as mesmas pontas (Gigabyte desenha o slot assim). Ranhuras internas
   (contidas em outro slot) ficam de fora.
2. Rótulo de slot (PCIE..., PCI_E..., PCIEX...) cujo grupo atual não está dentro de um slot:
   (a) ponta da seta ou da linha guia sobre um slot -> esse slot (`alta`);
   (b) senão, o slot mais perto do rótulo (`media`);
   (c) nenhum slot achado -> o resultado fica `baixa`, com o motivo.
   Grupo atual dentro de um slot (ex.: a trava na ponta do slot) -> o slot inteiro, mesma confiança.
"""
import re

from . import associacao as ass

PADRAO_SLOT = re.compile(r"^PCI[_ ]?E", re.IGNORECASE)
LADO_MIN, CURTO_MIN, CURTO_MAX, RAZAO_MIN = 45.0, 3.0, 14.0, 6.0
TOL_PONTA_SLOT = 3.0      # pt: ponta da seta/linha guia até a caixa do slot
DIST_MAX_ROTULO = 40.0    # pt: rótulo sem seta a mais que isso do slot = não achado


def eh_slot(nome):
    return bool(nome) and bool(PADRAO_SLOT.match(nome))


class _Feixe:
    """Caixa de um feixe de retas paralelas, com a interface de Forma que Grupo usa."""
    tipo = "retangulo"

    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1

    caixa = property(lambda s: (s.x0, s.y0, s.x1, s.y1))
    largura = property(lambda s: s.x1 - s.x0)
    altura = property(lambda s: s.y1 - s.y0)


def _feixes(formas):
    """Retas longas paralelas, com as mesmas pontas (±3 pt) e vão <= 6 pt entre vizinhas: um slot desenhado em linhas."""
    saida = []
    for horiz in (True, False):
        ls = []
        for f in formas:
            if f.tipo != "linha" or f.extremos is None:
                continue
            (ax, ay), (bx, by) = f.extremos
            if horiz and abs(ay - by) < 0.5 and abs(ax - bx) >= LADO_MIN:
                ls.append((ay, min(ax, bx), max(ax, bx)))
            elif not horiz and abs(ax - bx) < 0.5 and abs(ay - by) >= LADO_MIN:
                ls.append((ax, min(ay, by), max(ay, by)))
        ls.sort()
        usados = [False] * len(ls)
        for i, (c, a0, a1) in enumerate(ls):
            if usados[i]:
                continue
            grupo, ultimo = [(c, a0, a1)], c
            for j in range(i + 1, len(ls)):
                cj, b0, b1 = ls[j]
                if cj - ultimo > 6:
                    break
                if not usados[j] and abs(b0 - a0) <= 3 and abs(b1 - a1) <= 3:
                    grupo.append(ls[j]); usados[j] = True; ultimo = cj
            espessura = grupo[-1][0] - grupo[0][0]
            if len(grupo) >= 2 and CURTO_MIN <= espessura <= CURTO_MAX:
                p0, p1 = min(g[1] for g in grupo), max(g[2] for g in grupo)
                saida.append(_Feixe(p0, grupo[0][0], p1, grupo[-1][0]) if horiz else _Feixe(grupo[0][0], p0, grupo[-1][0], p1))
    return saida


def achar_slots(formas, contorno):
    x0, y0, x1, y1 = contorno
    cands, vistos = [], set()
    for f in formas:
        if f.tipo not in ("retangulo", "poligono", "curva"):
            continue
        longo, curto = max(f.largura, f.altura), min(f.largura, f.altura)
        if longo < LADO_MIN or not (CURTO_MIN <= curto <= CURTO_MAX) or longo / curto < RAZAO_MIN:
            continue
        if f.x0 < x0 - 2 or f.x1 > x1 + 2 or f.y0 < y0 - 2 or f.y1 > y1 + 2:
            continue
        chave = tuple(round(v, 1) for v in f.caixa)
        if chave in vistos:
            continue
        vistos.add(chave)
        cands.append(f)
    for f in _feixes(formas):
        if f.x0 >= x0 - 2 and f.x1 <= x1 + 2 and f.y0 >= y0 - 2 and f.y1 <= y1 + 2:
            cands.append(f)
    return [f for f in cands if not any(g is not f and ass._contido(f.caixa, g.caixa) for g in cands)]


def _dentro(ponto, caixa, folga=1.0):
    return caixa[0] - folga <= ponto[0] <= caixa[2] + folga and caixa[1] - folga <= ponto[1] <= caixa[3] + folga


def resolver(resultados, formas, contorno):
    """Corrige, no lugar, os resultados de rótulos de slot."""
    if contorno is None:
        return
    alvo = [r for r in resultados if eh_slot(r.nome) and r.rotulo_caixa]
    if not alvo:
        return
    slots = achar_slots(formas, contorno)
    for r in alvo:
        dentro = [s for s in slots if r.grupo is not None and _dentro(r.grupo.centro, s.caixa)]
        if dentro:                                       # já está num slot (ou na trava dele): usa o slot inteiro
            r.grupo = ass.Grupo([max(dentro, key=lambda s: s.largura * s.altura)], -1)
            continue
        escolhido, conf, motivo = None, None, None
        seta = getattr(r, "seta", None)
        ponta = getattr(seta, "ponta", None) if seta is not None else None
        if ponta is not None:
            perto = sorted((ass.dist_ponto_caixa(ponta, s.caixa), s) for s in slots)
            perto = [(d, s) for d, s in perto if d <= TOL_PONTA_SLOT]
            if perto:
                escolhido = perto[0][1]
                conf = "alta" if len(perto) == 1 else "media"
                motivo = "seta/linha guia seguida até o slot"
        if escolhido is None and slots:
            d, s = min(((ass.dist_caixas(r.rotulo_caixa, s.caixa), s) for s in slots), key=lambda t: t[0])
            if d <= DIST_MAX_ROTULO:
                escolhido, conf, motivo = s, "media", "slot mais perto do rótulo (%.1f pt)" % d
        if escolhido is None:
            r.confianca = "baixa"
            r.motivo = (r.motivo + "; " if r.motivo else "") + "rótulo de slot, mas nenhum slot achado perto"
            continue
        r.grupo = ass.Grupo([escolhido], -1)
        r.metodo = r.metodo or "vizinho"
        r.confianca = conf
        r.motivo = motivo
