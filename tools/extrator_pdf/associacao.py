"""Associação rótulo -> conector.

1. Contorno da placa: o maior retângulo arredondado da página (conversão pt -> mm).
2. Grupos de conector: subcaminhos pequenos que se tocam (caixas com folga <= `tol`) formam um grupo
   (corpo + pinos); o centro do conector é o centro da caixa do grupo.
3. Setas: triângulo (ponta) + reta(s) ligadas à base. A cauda da seta fica perto do rótulo; a ponta, no conector.
   Linhas guia sem ponta (ex.: MSI): reta ou polilinha colorida com uma extremidade fora da placa. A extremidade
   perto do rótulo é a cauda; a outra, a ponta.
4. Para cada rótulo: (a) seta ou linha guia cuja cauda está perto do rótulo -> grupo na ponta; (b) senão, o grupo
   mais próximo.

Confiança: `alta` (seta seguida e um só grupo na ponta), `media` (vizinho mais próximo sem ambiguidade, ou seta com
ressalva) e `baixa` (vizinho ambíguo, longe, ou rótulo/conector não achado).
"""
import itertools
import math
import re
from collections import defaultdict

from .formas import _distintos

PADRAO_NOME = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")

TOL_JUNCAO = 0.8          # pt: folga entre caixas para juntar formas no mesmo grupo
DIM_MAX_FORMA = 70.0      # pt: formas maiores que isso (slots, contorno) não entram em grupos
DIM_MAX_GRUPO = 75.0      # pt
DIM_MIN_GRUPO = 3.0       # pt
MIN_FORMAS_GRUPO = 3
TOL_PONTA = 2.5           # pt: distância máxima entre a ponta da seta e a caixa do grupo
DIST_MAX_CAUDA = 9.0      # pt: cauda da seta a no máximo isso da caixa do rótulo
DIST_MAX_VIZINHO = 40.0   # pt: sem seta, rótulo a mais que isso do grupo = não achado


class Grupo:
    __slots__ = ("formas", "x0", "y0", "x1", "y1", "n_pinos", "indice")

    def __init__(self, formas, indice):
        self.formas = formas
        self.indice = indice
        self.x0 = min(f.x0 for f in formas)
        self.y0 = min(f.y0 for f in formas)
        self.x1 = max(f.x1 for f in formas)
        self.y1 = max(f.y1 for f in formas)
        self.n_pinos = sum(1 for f in formas if f.tipo == "retangulo" and max(f.largura, f.altura) <= 6.0)

    @property
    def caixa(self):
        return (self.x0, self.y0, self.x1, self.y1)

    @property
    def centro(self):
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    @property
    def area(self):
        return (self.x1 - self.x0) * (self.y1 - self.y0)


class Seta:
    __slots__ = ("ponta", "cauda", "formas", "triangulo")

    def __init__(self, ponta, cauda, formas, triangulo):
        self.ponta, self.cauda, self.formas, self.triangulo = ponta, cauda, formas, triangulo


# ---------------------------------------------------------------- geometria

def dist_ponto_caixa(p, c):
    dx = max(c[0] - p[0], 0.0, p[0] - c[2])
    dy = max(c[1] - p[1], 0.0, p[1] - c[3])
    return math.hypot(dx, dy)


def dist_caixas(a, b):
    dx = max(a[0] - b[2], 0.0, b[0] - a[2])
    dy = max(a[1] - b[3], 0.0, b[1] - a[3])
    return math.hypot(dx, dy)


def dist_ponto_segmento(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    n2 = dx * dx + dy * dy
    t = 0.0 if n2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / n2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


# ---------------------------------------------------------------- contorno da placa

def achar_contorno(formas):
    """Maior retângulo arredondado: forma com curvas, caixa grande e vários pontos sobre as bordas da caixa."""
    melhor = None
    for f in formas:
        if f.tipo != "curva" or f.n_pontos > 64 or f.pontos is None:
            continue
        w, h = f.largura, f.altura
        if w < 50 or h < 50:
            continue
        lados = [0, 0, 0, 0]   # pontos sobre cada borda da caixa (retângulo arredondado: >= 2 por lado)
        for x, y in f.pontos:
            for k, d in enumerate((abs(x - f.x0), abs(x - f.x1), abs(y - f.y0), abs(y - f.y1))):
                if d < 0.6:
                    lados[k] += 1
        if min(lados) < 2:
            continue
        if melhor is None or w * h > melhor.largura * melhor.altura:
            melhor = f
    return melhor.caixa if melhor else None


# ---------------------------------------------------------------- grupos de conector

def agrupar(formas, contorno=None, excluir=(), tol=TOL_JUNCAO):
    """Agrupa subcaminhos pequenos que se tocam. `excluir`: ids (id(forma)) a ignorar (setas)."""
    excl = set(excluir)
    cand = []
    for f in formas:
        if id(f) in excl or f.tipo == "ponto":
            continue
        if max(f.largura, f.altura) > DIM_MAX_FORMA:
            continue
        if contorno is not None and f.caixa == contorno:
            continue
        cand.append(f)
    pai = list(range(len(cand)))

    def achar(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    cel = 6.0
    grade = defaultdict(list)
    for i, f in enumerate(cand):
        for cx in range(int((f.x0 - tol) // cel), int((f.x1 + tol) // cel) + 1):
            for cy in range(int((f.y0 - tol) // cel), int((f.y1 + tol) // cel) + 1):
                grade[(cx, cy)].append(i)
    for lista in grade.values():
        for k, i in enumerate(lista):
            fi = cand[i]
            for j in lista[k + 1:]:
                fj = cand[j]
                if fi.x0 - tol <= fj.x1 and fj.x0 - tol <= fi.x1 and fi.y0 - tol <= fj.y1 and fj.y0 - tol <= fi.y1:
                    ri, rj = achar(i), achar(j)
                    if ri != rj:
                        pai[rj] = ri
    comps = defaultdict(list)
    for i, f in enumerate(cand):
        comps[achar(i)].append(f)
    grupos = []
    for raiz in sorted(comps):
        fs = comps[raiz]
        g = Grupo(fs, len(grupos))
        grupos.append(g)
    return grupos


def redondo(f):
    """Círculo (furo de fixação, bateria, capacitor): curva de caixa quase quadrada. Conector nunca é redondo."""
    return f.tipo == "curva" and max(f.largura, f.altura) > 0 and abs(f.largura - f.altura) <= 0.15 * max(f.largura, f.altura)


def grupos_de_conector(grupos):
    """Filtra os grupos com cara de conector (tamanho plausível e formas suficientes). Grupo só de círculos (furo,
    bateria) fica de fora: o rótulo vizinho iria para ele."""
    saida = []
    for g in grupos:
        if all(redondo(f) for f in g.formas):
            continue
        w, h = g.x1 - g.x0, g.y1 - g.y0
        if max(w, h) > DIM_MAX_GRUPO or max(w, h) < DIM_MIN_GRUPO:
            continue
        if len(g.formas) < MIN_FORMAS_GRUPO and not any(f.tipo in ("retangulo", "poligono", "curva") and max(f.largura, f.altura) >= DIM_MIN_GRUPO for f in g.formas):
            continue
        saida.append(g)
    return saida


# ---------------------------------------------------------------- setas

def _escolher_ponta(tri, linhas):
    """Vértice que é a ponta da seta. Preferência: o vértice cuja haste (reta alinhada, passando pelo meio do
    lado oposto) existe; senão, o vértice oposto ao menor lado. Devolve (ponta, meio_da_base, reta ou None)."""
    verts = _distintos(tri.pontos) if tri.pontos else []
    melhor = None
    if len(verts) == 3:
        for i, v in enumerate(verts):
            a, b = verts[(i + 1) % 3], verts[(i + 2) % 3]
            meio = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            ex, ey = v[0] - meio[0], v[1] - meio[1]
            ne = math.hypot(ex, ey)
            if ne < 1e-6:
                continue
            ux, uy = ex / ne, ey / ne
            raio = max(1.5, 0.4 * ne)
            for ln in linhas:
                p, q = ln.extremos
                dx, dy = q[0] - p[0], q[1] - p[1]
                n = math.hypot(dx, dy)
                if abs((dx * ux + dy * uy) / n) < 0.9:
                    continue
                d = dist_ponto_segmento(meio, p, q)
                if d <= raio and (melhor is None or d < melhor[0]):
                    melhor = (d, v, meio, ln)
    if melhor is not None:
        return melhor[1], melhor[2], melhor[3]
    ponta, meio = tri.ponta
    return ponta, meio, None


def achar_setas(formas):
    """Setas = triângulo + reta(s) ligadas à base. Devolve (setas, ids das formas usadas)."""
    tris = []
    vistos = set()
    for f in formas:
        if f.tipo == "triangulo" and f.ponta is not None:
            chave = tuple(round(v, 1) for v in f.caixa)
            if chave in vistos:
                continue
            vistos.add(chave)
            tris.append(f)
    linhas = [f for f in formas if f.tipo == "linha" and f.extremos is not None
              and math.hypot(f.extremos[0][0] - f.extremos[1][0], f.extremos[0][1] - f.extremos[1][1]) >= 2.0]
    setas = []
    usados = set()
    for t in tris:
        ponta, meio, inicial = _escolher_ponta(t, linhas)
        eixo = (ponta[0] - meio[0], ponta[1] - meio[1])
        ne = math.hypot(*eixo)
        if ne < 1e-6:
            continue
        ux, uy = eixo[0] / ne, eixo[1] / ne
        usados_seta = [t]
        cauda = None
        if inicial is not None:
            ln = inicial
            a, b = ln.extremos
            # extremidade oposta à ponta
            ca = (a[0] - ponta[0]) * ux + (a[1] - ponta[1]) * uy
            cb = (b[0] - ponta[0]) * ux + (b[1] - ponta[1]) * uy
            cauda = a if ca < cb else b
            usados_seta.append(ln)
            for _ in range(8):
                prox = None
                for l2 in linhas:
                    if l2 in usados_seta:
                        continue
                    for k in (0, 1):
                        if math.hypot(l2.extremos[k][0] - cauda[0], l2.extremos[k][1] - cauda[1]) <= 0.8:
                            prox = (l2, l2.extremos[1 - k])
                            break
                    if prox:
                        break
                if not prox:
                    break
                usados_seta.append(prox[0])
                cauda = prox[1]
        setas.append(Seta(ponta, cauda, usados_seta, t))
        usados.update(id(f) for f in usados_seta)
    # triângulos duplicados (preenchimento + traço) também saem dos grupos
    for f in formas:
        if f.tipo == "triangulo":
            usados.add(id(f))
    return setas, usados


def _colorida(cor):
    return cor is not None and len(cor) == 3 and max(cor) - min(cor) >= 0.3


def _extremidades(f):
    if f.tipo == "linha" and f.extremos is not None:
        return f.extremos
    if f.tipo == "polilinha" and f.pontos:
        pts = _distintos(f.pontos)
        if len(pts) >= 2:
            return pts[0], pts[-1]
    return None


def achar_guias(formas, contorno, usados=()):
    """Linhas guia sem ponta de seta: reta ou polilinha de traço colorido, com pelo menos 8 pt, que não faz parte de
    seta e tem uma extremidade fora do contorno da placa (onde fica o rótulo). Devolve (lista de (forma, (p, q))),
    ids das formas usadas). As cópias do mesmo traço (ex.: contorno branco por baixo) também saem dos grupos."""
    if contorno is None:
        return [], set()
    x0, y0, x1, y1 = contorno

    def fora(p):
        return p[0] < x0 - 1 or p[0] > x1 + 1 or p[1] < y0 - 1 or p[1] > y1 + 1

    guias, chaves = [], set()
    for f in formas:
        if id(f) in usados or not f.tracada or not _colorida(f.cor_traco):
            continue
        ext = _extremidades(f)
        if ext is None:
            continue
        p, q = ext
        if math.hypot(q[0] - p[0], q[1] - p[1]) < 8.0 and f.tipo == "linha":
            continue
        if not (fora(p) or fora(q)):
            continue
        chave = tuple(round(v, 1) for v in f.caixa)
        if chave in chaves:
            continue
        chaves.add(chave)
        guias.append((f, (p, q)))
    ids = {id(f) for f in formas if f.tipo in ("linha", "polilinha") and tuple(round(v, 1) for v in f.caixa) in chaves}
    return guias, ids


# ---------------------------------------------------------------- rótulos

def achar_rotulos(palavras, nomes=None):
    """Rótulos candidatos. `nomes` None: toda palavra que casa com PADRAO_NOME.
    Com `nomes`: casa a palavra (ou sequência de palavras seguidas, para nomes com espaço); ignora caixa
    alta/baixa só se não houver casamento exato. Devolve dict nome -> lista de (Palavra ou lista de Palavra)."""
    achados = defaultdict(list)
    if nomes is None:
        for w in palavras:
            if PADRAO_NOME.match(w.texto):
                achados[w.texto].append([w])
        return achados
    for nome in nomes:
        alvo = nome.split()
        for exato in (True, False):
            for i, w in enumerate(palavras):
                seq = palavras[i:i + len(alvo)]
                if len(seq) < len(alvo):
                    continue
                if all((s.texto == t) if exato else (s.texto.casefold() == t.casefold()) for s, t in zip(seq, alvo)):
                    if len(seq) == 1 or all(s.rotacao == seq[0].rotacao for s in seq):
                        achados[nome].append(list(seq))
            if achados[nome]:
                break
    return achados


def caixa_de(palavras_rotulo):
    return (min(w.x0 for w in palavras_rotulo), min(w.y0 for w in palavras_rotulo),
            max(w.x1 for w in palavras_rotulo), max(w.y1 for w in palavras_rotulo))


def _lado(rot, rotulo_caixa, alvo_caixa):
    cx, cy = (rotulo_caixa[0] + rotulo_caixa[2]) / 2, (rotulo_caixa[1] + rotulo_caixa[3]) / 2
    ax, ay = (alvo_caixa[0] + alvo_caixa[2]) / 2, (alvo_caixa[1] + alvo_caixa[3]) / 2
    dx, dy = ax - cx, ay - cy
    if abs(dx) > abs(dy):
        return "à direita" if dx > 0 else "à esquerda"
    return "abaixo" if dy > 0 else "acima"


# ---------------------------------------------------------------- associação

class Resultado:
    def __init__(self, nome, rotulo_caixa, rotacao):
        self.nome = nome
        self.rotulo_caixa = rotulo_caixa
        self.rotacao = rotacao
        self.grupo = None
        self.seta = None
        self.confianca = "baixa"
        self.motivo = ""
        self.metodo = None          # "seta" | "vizinho" | None

    @property
    def achado(self):
        return self.grupo is not None


def associar(palavras, formas, nomes=None, contorno=None):
    """Associa cada rótulo a um grupo de conector. Devolve (lista de Resultado, info dict)."""
    setas, usados = achar_setas(formas)
    guias, ids_guias = achar_guias(formas, contorno, usados)
    usados = usados | ids_guias
    grupos = grupos_de_conector(agrupar(formas, contorno, usados))
    achados = achar_rotulos(palavras, nomes)
    todos_rotulos = []
    for nome, ocorrencias in achados.items():
        for oc in ocorrencias:
            todos_rotulos.append((nome, oc))
    # rótulos que o usuário não pediu também "disputam" as setas: o dono da seta é o rótulo mais perto da cauda
    caixas_palavras = [(w, (w.x0, w.y0, w.x1, w.y1)) for w in palavras if w.texto.strip()]

    def dono_da_seta(seta):
        if seta.cauda is None:
            return None
        melhor = None
        for w, c in caixas_palavras:
            d = dist_ponto_caixa(seta.cauda, c)
            if melhor is None or d < melhor[0]:
                melhor = (d, w)
        return melhor

    donos = {id(s): dono_da_seta(s) for s in setas}
    resultados = []
    for nome, oc in sorted(todos_rotulos, key=lambda t: (t[0], t[1][0].y0, t[1][0].x0)):
        caixa = caixa_de(oc)
        r = Resultado(nome, caixa, oc[0].rotacao)
        if nomes is not None and len([1 for n, _ in todos_rotulos if n == nome]) > 1:
            r.motivo = "rótulo aparece mais de uma vez na página; "
        # (a) seta
        cands = []
        for s in setas:
            if s.cauda is None:
                continue
            d = dist_ponto_caixa(s.cauda, caixa)
            if d <= DIST_MAX_CAUDA:
                dono = donos[id(s)]
                if dono is not None and dono[1] not in oc and dono[0] + 0.5 < d:
                    continue  # a seta é de outro rótulo mais perto
                cands.append((d, s))
        if not cands:
            # linhas guia sem ponta: a extremidade perto do rótulo é a cauda
            for f, (p, q) in guias:
                dp, dq = dist_ponto_caixa(p, caixa), dist_ponto_caixa(q, caixa)
                cauda, ponta, d = (p, q, dp) if dp <= dq else (q, p, dq)
                if d > DIST_MAX_CAUDA:
                    continue
                s = Seta(ponta, cauda, [f], None)
                dono = dono_da_seta(s)
                if dono is not None and dono[1] not in oc and dono[0] + 0.5 < d:
                    continue
                cands.append((d, s))
        if cands:
            cands.sort(key=lambda t: t[0])
            d, s = cands[0]
            r.seta = s
            # grupos na ponta
            perto = [(dist_ponto_caixa(s.ponta, g.caixa), g) for g in grupos]
            perto = [(dd, g) for dd, g in perto if dd <= TOL_PONTA]
            if perto:
                dentro = [(dd, g) for dd, g in perto if dd == 0.0]
                pool = dentro or perto
                pool.sort(key=lambda t: (t[0], t[1].area))
                dd, g = pool[0]
                r.grupo, r.metodo = g, "seta"
                outros = [x for x in pool[1:] if not _contido(g.caixa, x[1].caixa) and not _contido(x[1].caixa, g.caixa)]
                if outros:
                    r.confianca = "media"
                    r.motivo += "seta seguida, mas há %d grupo(s) concorrente(s) na ponta" % len(outros)
                elif len(cands) > 1 and cands[1][0] - cands[0][0] < 2.0:
                    r.confianca = "media"
                    r.motivo += "seta seguida; outra seta também está perto do rótulo"
                else:
                    r.confianca = "alta"
                    r.motivo += "%s seguida (cauda a %.1f pt do rótulo) até o grupo de %d forma(s), %d pino(s)" % (
                        "seta" if s.triangulo is not None else "linha guia", d, len(g.formas), g.n_pinos)
                resultados.append(r)
                continue
            r.motivo += "seta sem conector na ponta; "
        # (b) vizinho mais próximo
        ordenados = sorted(((dist_caixas(caixa, g.caixa), g) for g in grupos), key=lambda t: (t[0], t[1].area))
        if not ordenados or ordenados[0][0] > DIST_MAX_VIZINHO:
            r.motivo += "nenhum grupo de conector perto do rótulo"
            resultados.append(r)
            continue
        d1, g1 = ordenados[0]
        d2 = ordenados[1][0] if len(ordenados) > 1 else None
        r.grupo, r.metodo = g1, "vizinho"
        lado = _lado(r.rotacao, caixa, g1.caixa)
        if d2 is not None and d2 < max(1.6 * d1, d1 + 3.0):
            r.confianca = "baixa"
            r.motivo += "vizinho ambíguo: grupo a %.1f pt (%s) e outro a %.1f pt" % (d1, lado, d2)
        elif d1 > 12.0:
            r.confianca = "baixa"
            r.motivo += "vizinho mais próximo está longe (%.1f pt, %s)" % (d1, lado)
        else:
            r.confianca = "media"
            r.motivo += "sem seta; grupo mais próximo a %.1f pt (%s)%s" % (d1, lado, "; cuidado: a seta achada não levou a conector" if r.seta else "")
        resultados.append(r)
    _um_rotulo_por_grupo(resultados, grupos)
    # nomes pedidos e não achados
    if nomes is not None:
        achados_nomes = {r.nome for r in resultados}
        for n in nomes:
            if n not in achados_nomes:
                r = Resultado(n, None, 0)
                r.motivo = "rótulo não achado no texto da página"
                resultados.append(r)
    info = {"setas": len(setas), "grupos": len(grupos)}
    return resultados, info, grupos, setas


def _um_rotulo_por_grupo(resultados, grupos):
    """Dois rótulos no mesmo grupo: quem chegou por seta fica; os que vieram por vizinho são redistribuídos juntos,
    um grupo para cada, pela combinação de menor distância somada (cada um entre os 4 grupos mais perto dele que não
    são de outro rótulo). Quem mudou de grupo fica com confiança `media`; quem ficou sem grupo, `baixa`."""
    por_grupo = defaultdict(list)
    for r in resultados:
        if r.grupo is not None and r.rotulo_caixa is not None:
            por_grupo[id(r.grupo)].append(r)
    for lista in list(por_grupo.values()):
        if len({tuple(round(v, 2) for v in r.rotulo_caixa) for r in lista}) < 2:
            continue                                     # o mesmo rótulo pedido com dois nomes não é disputa
        fixos = [r for r in lista if r.metodo == "seta"]
        moveis = [r for r in lista if r.metodo != "seta"]
        if not moveis or (not fixos and len(moveis) < 2):
            continue
        compartilhado = lista[0].grupo
        ocupados = {id(r.grupo) for r in resultados if r.grupo is not None and r not in moveis}
        cands = []
        for r in moveis:
            perto = sorted(((dist_caixas(r.rotulo_caixa, g.caixa), g) for g in grupos if id(g) not in ocupados),
                           key=lambda t: (t[0], t[1].area))
            cands.append([(d, g) for d, g in perto[:4] if d <= DIST_MAX_VIZINHO] + [(None, None)])
        melhor = None
        for combo in itertools.product(*cands):
            gs = [id(g) for _, g in combo if g is not None]
            if len(gs) != len(set(gs)):
                continue
            custo = sum(d if d is not None else 1e3 for d, _ in combo)
            if melhor is None or custo < melhor[0]:
                melhor = (custo, combo)
        dono = fixos[0].nome if fixos else None
        for r, (d, g) in zip(moveis, melhor[1]):
            if g is None:
                r.grupo, r.metodo, r.confianca = None, None, "baixa"
                r.motivo += "; o grupo mais próximo ficou com outro rótulo e não há outro livre perto"
            elif g is not r.grupo or g is compartilhado:
                outros = [x.nome for x in lista if x is not r]
                mudou = g is not r.grupo
                r.grupo = g
                r.confianca = "media" if (mudou or r.confianca == "baixa") else r.confianca
                r.motivo = "grupo disputado com %s: um rótulo por conector, combinação mais curta; grupo a %.1f pt (%s)" % (
                    ", ".join(outros if dono is None else [dono]), d, _lado(r.rotacao, r.rotulo_caixa, g.caixa))


def _contido(a, b):
    """a dentro de b?"""
    return b[0] - 0.01 <= a[0] and b[1] - 0.01 <= a[1] and a[2] <= b[2] + 0.01 and a[3] <= b[3] + 0.01


def pt_para_mm(p, contorno, placa_mm):
    x0, y0, x1, y1 = contorno
    return ((p[0] - x0) * placa_mm[0] / (x1 - x0), (p[1] - y0) * placa_mm[1] / (y1 - y0))
