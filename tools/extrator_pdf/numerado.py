"""Estilo "numerado" (ex.: ASUS): rótulo de serigrafia colado ao conector + círculos coloridos numerados com linha guia.

Diferente do estilo com setas (Gigabyte), aqui o desenho é denso e as peças vizinhas se tocam, então "formas que se
tocam" fundem conectores. O que identifica um conector neste estilo:

1. **Pinos em grade**: quadradinhos pretos preenchidos ou células contornadas, no passo de 2,54 mm (convertido para pt
   pela escala da placa). Pinos a até 1,4 passo um do outro formam um corpo; o corpo cresce até a forma que o envolve
   justo (contorno do header/shroud).
2. **Corpos sem pino desenhado** (SATA, por exemplo): formas fechadas pequenas, fora dos corpos com pinos.
3. **Rótulo -> corpo**: distância da caixa do rótulo à caixa do corpo (rótulo na diagonal do corpo é penalizado:
   a serigrafia fica alinhada ao lado do conector); atribuição um-para-um, do par mais perto para o mais longe (dois
   rótulos nunca ficam com o mesmo corpo). Conectores de passo maior (energia) se juntam pelo contorno que os envolve.
4. **Confirmação independente**: as linhas guia coloridas terminam sobre a peça. Ponta de linha guia encostada no corpo
   escolhido -> confiança `alta`; sem ela, `media`; corpo disputado (segundo candidato quase tão perto) -> `baixa`.

As anotações coloridas (círculos, linhas guia, marcação dos furos) nunca entram nos corpos.
"""
import math

from . import associacao as ass

PASSO_MM = 2.54                    # passo dos headers de pinos
LIGA_PASSOS = 1.4                  # pinos a até isso (em passos) um do outro: mesmo corpo
DIST_MAX_ROTULO_PASSOS = 3.5       # rótulo a mais que isso (em passos) do corpo: não achado
TOL_GUIA_PASSOS = 0.8              # ponta da linha guia a até isso do corpo: confirma
AMBIGUO = 1.6                      # segundo corpo a menos de AMBIGUO x a distância do primeiro: ambíguo


def colorida(c):
    return c is not None and (max(c) - min(c)) > 0.3


def anotacao(f):
    """Forma de anotação (verde, vermelho...): não é desenho de peça."""
    return (f.preenchida and colorida(f.cor_preench)) or (f.tracada and colorida(f.cor_traco))


def _preto(c):
    return c is not None and max(c) < 0.25


def _branco(c):
    return c is not None and min(c) > 0.9


class Corpo:
    """Mesmo contrato de `associacao.Grupo` (caixa, centro, n_pinos) para o resto do extrator."""
    __slots__ = ("x0", "y0", "x1", "y1", "n_pinos", "indice", "formas", "pinos")

    def __init__(self, caixa, pinos, indice, formas=()):
        self.x0, self.y0, self.x1, self.y1 = caixa
        self.pinos = pinos
        self.n_pinos = len(pinos)
        self.indice = indice
        self.formas = list(formas)

    @property
    def caixa(self):
        return (self.x0, self.y0, self.x1, self.y1)

    @property
    def centro(self):
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    @property
    def area(self):
        return (self.x1 - self.x0) * (self.y1 - self.y0)


def passo_pt(contorno, placa_mm):
    return PASSO_MM * (contorno[2] - contorno[0]) / placa_mm[0]


def _dentro(c, contorno, folga=0.0):
    return contorno[0] - folga <= c[0] and contorno[1] - folga <= c[1] and c[2] <= contorno[2] + folga and c[3] <= contorno[3] + folga


def achar_pinos(formas, contorno, passo):
    """Centros de pinos: quadradinho preto preenchido (0,15–0,7 passo) ou célula contornada (0,6–1,4 passo, quase
    quadrada). Células com pino dentro contam uma vez só."""
    pts = []
    for f in formas:
        if f.tipo not in ("retangulo", "poligono", "curva") or anotacao(f) or not _dentro(f.caixa, contorno):
            continue
        w, h = f.largura, f.altura
        lado, menor = max(w, h), min(w, h)
        if f.preenchida and _preto(f.cor_preench) and 0.15 * passo <= lado <= 0.7 * passo and menor >= 0.5 * lado:
            pts.append(f.centro)
        elif f.tracada and not f.preenchida and 0.6 * passo <= lado <= 1.4 * passo and menor >= 0.45 * passo:
            # célula: um pino por passo no lado maior (célula 1x2 = dois pinos)
            n = max(1, round(lado / passo))
            for i in range(n):
                t = (i + 0.5) / n
                pts.append((f.x0 + w * t, f.centro[1]) if w >= h else (f.centro[0], f.y0 + h * t))
    unicos = []
    for p in sorted(pts):
        if not any(abs(p[0] - q[0]) < 0.3 * passo and abs(p[1] - q[1]) < 0.3 * passo for q in unicos[-12:]):
            unicos.append(p)
    return unicos


def _agrupar_pinos(pinos, passo):
    pai = list(range(len(pinos)))

    def achar(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i
    lim = LIGA_PASSOS * passo
    ordem = sorted(range(len(pinos)), key=lambda i: pinos[i][0])
    for a_i, i in enumerate(ordem):
        xi, yi = pinos[i]
        for j in ordem[a_i + 1:]:
            xj, yj = pinos[j]
            if xj - xi > lim:
                break
            if abs(yj - yi) <= lim and math.hypot(xj - xi, yj - yi) <= lim:
                pai[achar(i)] = achar(j)
    grupos = {}
    for i in range(len(pinos)):
        grupos.setdefault(achar(i), []).append(pinos[i])
    return list(grupos.values())


def _formas_fechadas(formas, contorno, passo):
    """Formas que podem ser o contorno de uma peça: fechadas, pretas ou brancas com traço, nem minúsculas nem enormes."""
    out = []
    for f in formas:
        if anotacao(f) or f.tipo not in ("retangulo", "poligono", "curva", "polilinha") or not _dentro(f.caixa, contorno):
            continue
        if not (f.tracada or (f.preenchida and _preto(f.cor_preench))):
            if not (f.preenchida and _branco(f.cor_preench)):
                continue
        if f.caixa == contorno or max(f.largura, f.altura) > 40 * passo or min(f.largura, f.altura) < 0.6 * passo:
            continue
        out.append(f)
    return out


def _caixa_pinos(grupo, m):
    return (min(p[0] for p in grupo) - m, min(p[1] for p in grupo) - m, max(p[0] for p in grupo) + m, max(p[1] for p in grupo) + m)


def _juntar_por_contorno(grupos, fechadas, passo):
    """Conectores de passo maior (energia: 4,2 mm) ficam com cada pino solto no agrupamento por passo de 2,54 mm.
    Grupos dentro da mesma forma justa (o contorno do conector) viram um só."""
    grupos = [list(g) for g in grupos]
    for f in sorted(fechadas, key=lambda f: f.largura * f.altura):
        dentro = [i for i, g in enumerate(grupos) if g and ass._contido(_caixa_pinos(g, 0.0), f.caixa)]
        if len(dentro) < 2:
            continue
        uniao = [p for i in dentro for p in grupos[i]]
        u = _caixa_pinos(uniao, 0.5 * passo)
        if f.largura * f.altura > 3.0 * (u[2] - u[0]) * (u[3] - u[1]) + 6 * passo * passo:
            continue                                   # forma grande demais (dissipador, área da placa): não é o conector
        grupos[dentro[0]] = uniao
        for i in dentro[1:]:
            grupos[i] = []
    return [g for g in grupos if g]


def distancia_rotulo(rot, corpo, passo):
    """Distância rótulo -> corpo. O rótulo da serigrafia fica ao lado do conector, alinhado com ele: sem sobreposição
    de pelo menos metade em x ou em y (rótulo "na diagonal"), soma meio passo."""
    gx = max(0.0, corpo[0] - rot[2], rot[0] - corpo[2])
    gy = max(0.0, corpo[1] - rot[3], rot[1] - corpo[3])
    d = math.hypot(gx, gy)

    def sobrepoe(a0, a1, b0, b1):
        menor = min(a1 - a0, b1 - b0)
        return menor > 0 and (min(a1, b1) - max(a0, b0)) >= 0.5 * menor
    if not (sobrepoe(rot[0], rot[2], corpo[0], corpo[2]) or sobrepoe(rot[1], rot[3], corpo[1], corpo[3])):
        d += 0.5 * passo
    return d


def corpos(formas, contorno, placa_mm):
    """Corpos de conector: pinos agrupados (com a forma que os envolve justo) + formas pequenas sem pino."""
    passo = passo_pt(contorno, placa_mm)
    pinos = achar_pinos(formas, contorno, passo)
    fechadas = _formas_fechadas(formas, contorno, passo)
    lista = []
    for grupo in _juntar_por_contorno(_agrupar_pinos(pinos, passo), fechadas, passo):
        m = 0.5 * passo
        cx0 = min(p[0] for p in grupo) - m
        cy0 = min(p[1] for p in grupo) - m
        cx1 = max(p[0] for p in grupo) + m
        cy1 = max(p[1] for p in grupo) + m
        area = (cx1 - cx0) * (cy1 - cy0)
        # a menor forma que contém todos os pinos e não é muito maior que eles (contorno do header ou do shroud)
        envolve = [f for f in fechadas if f.x0 <= cx0 + 0.3 * passo and f.y0 <= cy0 + 0.3 * passo
                   and f.x1 >= cx1 - 0.3 * passo and f.y1 >= cy1 - 0.3 * passo
                   and f.largura * f.altura <= 4.0 * area + 6 * passo * passo]
        if envolve:
            f = min(envolve, key=lambda f: f.largura * f.altura)
            if ass.redondo(f):
                continue                                   # "pinos" desenhados dentro de um furo de fixação
            caixa = (min(cx0, f.x0), min(cy0, f.y0), max(cx1, f.x1), max(cy1, f.y1))
            lista.append(Corpo(caixa, grupo, len(lista), [f]))
        else:
            lista.append(Corpo((cx0, cy0, cx1, cy1), grupo, len(lista)))
    # formas sem pino desenhado (SATA etc.): fechadas, de 2 a 8 passos, fora dos corpos com pinos; fica a mais externa
    # (forma preta sólida sem pino é chip ou decoração, não conector)
    def slot(f):                                          # slot PCIe: retângulo comprido e fino (pode ter pinos perto)
        lado, menor = max(f.largura, f.altura), min(f.largura, f.altura)
        return f.tipo == "retangulo" and 20 * passo <= lado <= 40 * passo and 2 * passo <= menor <= 5 * passo

    def peca_solta(f):
        lado, menor = max(f.largura, f.altura), min(f.largura, f.altura)
        return (2 * passo <= lado <= 8 * passo and menor >= 1.2 * passo) or slot(f)   # SATA, M.2 curto, jumpers; slots
    soltas = [f for f in fechadas if f.tipo != "polilinha" and not (f.preenchida and _preto(f.cor_preench)) and peca_solta(f)
              and not ass.redondo(f)                      # furo de fixação ou bateria: redondo, nunca conector
              and (slot(f) or not any(ass.dist_caixas(f.caixa, c.caixa) <= 0 for c in lista))]
    def arred(c):
        return tuple(round(v, 1) for v in c)
    # fica a mais externa; a mesma forma desenhada duas vezes (preenchimento + contorno) não elimina a si mesma
    externas = [f for f in soltas if not any(ass._contido(f.caixa, g.caixa) and arred(g.caixa) != arred(f.caixa) for g in soltas)]
    vistos = {arred(c.caixa) for c in lista}              # forma que já é o contorno de um corpo com pinos não repete
    for f in externas:
        chave = arred(f.caixa)
        if chave in vistos:
            continue
        vistos.add(chave)
        lista.append(Corpo(f.caixa, [], len(lista), [f]))
    return lista, passo


def pontas_de_guia(formas):
    """Pontas das linhas guia coloridas que não estão dentro de um círculo colorido (a outra ponta é o círculo)."""
    circulos = [f.caixa for f in formas if f.tipo == "curva" and anotacao(f) and f.preenchida]
    pontas = []
    for f in formas:
        if not (f.tracada and colorida(f.cor_traco)) or f.tipo not in ("linha", "polilinha"):
            continue
        ext = list(f.extremos) if f.extremos else ([f.pontos[0], f.pontos[-1]] if f.pontos else [])
        for p in ext:
            if not any(ass.dist_ponto_caixa(p, c) <= 0.5 for c in circulos):
                pontas.append(tuple(p))
    return pontas


def associar(palavras, formas, nomes, contorno, placa_mm):
    """Rótulo -> corpo no estilo numerado. Devolve (resultados, corpos, pontas_de_guia)."""
    lista, passo = corpos(formas, contorno, placa_mm)
    pontas = pontas_de_guia(formas)
    achados = ass.achar_rotulos(palavras, nomes)
    rotulos = []
    for nome, ocorrencias in achados.items():
        for oc in ocorrencias:
            cx = ass.caixa_de(oc)
            if nomes is None and not _dentro(cx, contorno, 2.0):
                continue
            rotulos.append((nome, oc, cx))
    pedidos = len(rotulos)
    if nomes is not None:
        # os outros rótulos da serigrafia (não pedidos) também disputam os corpos: o corpo do vizinho não fica livre
        usadas = {id(w) for _n, oc, _c in rotulos for w in oc}
        for w in palavras:
            if id(w) not in usadas and ass.PADRAO_NOME.match(w.texto) and _dentro(w.caixa, contorno, 2.0):
                rotulos.append((None, [w], w.caixa))
    lim = DIST_MAX_ROTULO_PASSOS * passo
    pares = []
    for ri, (_n, _oc, cx) in enumerate(rotulos):
        for c in lista:
            d = distancia_rotulo(cx, c.caixa, passo)
            if d <= lim:
                pares.append((d, ri, c.indice))
    pares.sort()
    dono_rot, dono_corpo = {}, {}
    for d, ri, ci in pares:
        if ri in dono_rot or ci in dono_corpo:
            continue
        dono_rot[ri], dono_corpo[ci] = (ci, d), ri
    resultados = []
    for ri, (nome, oc, cx) in enumerate(rotulos[:pedidos]):
        r = ass.Resultado(nome, cx, oc[0].rotacao)
        if ri not in dono_rot:
            r.motivo = "nenhum corpo de conector (pinos ou contorno) a até %.1f pt do rótulo" % lim
            resultados.append(r)
            continue
        ci, d = dono_rot[ri]
        corpo = lista[ci]
        r.grupo, r.metodo = corpo, "vizinho"
        # concorrente: outro corpo que nenhum rótulo levou (o de outro rótulo mais perto dele não conta)
        outros = sorted(distancia_rotulo(cx, c.caixa, passo) for c in lista if c.indice != ci and c.indice not in dono_corpo)
        segundo = outros[0] if outros else math.inf
        guia = any(ass.dist_ponto_caixa(p, corpo.caixa) <= TOL_GUIA_PASSOS * passo for p in pontas)
        lado = ass._lado(oc[0].rotacao, cx, corpo.caixa)
        if segundo < max(AMBIGUO * d, d + 0.25 * passo):
            r.confianca = "baixa"
            r.motivo = "corpo a %.1f pt (%s), mas outro a %.1f pt" % (d, lado, segundo)
        elif guia:
            r.confianca = "alta"
            r.metodo = "vizinho+guia"
            r.motivo = "corpo a %.1f pt (%s), %d pino(s); a linha guia do desenho termina nele" % (d, lado, corpo.n_pinos)
        else:
            r.confianca = "media"
            r.motivo = "corpo a %.1f pt (%s), %d pino(s); sem linha guia confirmando" % (d, lado, corpo.n_pinos)
        resultados.append(r)
    if nomes:
        vistos = {r.nome for r in resultados}
        for n in nomes:
            if n not in vistos:
                r = ass.Resultado(n, None, 0)
                r.motivo = "rótulo não achado no texto da página"
                resultados.append(r)
    return resultados, lista, pontas


def parece_numerado(palavras, formas):
    """O desenho usa círculos coloridos numerados? (>= 5 círculos preenchidos de cor com um número dentro)"""
    circulos = [f for f in formas if f.tipo == "curva" and f.preenchida and colorida(f.cor_preench)
                and 3 <= f.largura <= 15 and abs(f.largura - f.altura) < 1.0]
    n = 0
    for c in circulos:
        if any(w.texto.isdigit() and ass.dist_ponto_caixa(w.centro, c.caixa) <= 0.1 for w in palavras):
            n += 1
    return n >= 5
