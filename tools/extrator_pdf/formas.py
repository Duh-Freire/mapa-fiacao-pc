"""Formas vetoriais da página: subcaminhos pintados com caixa e tipo simples.

Tipos: `retangulo` (pino/header), `triangulo` (ponta de seta), `linha` (reta de 2 pontos ou
retângulo muito fino), `polilinha` (aberta, com mais pontos), `poligono`, `curva` (tem Bézier) e
`ponto` (tamanho nulo). Coordenadas em pontos da página (origem no canto superior esquerdo, y para baixo).
"""
import math

from .conteudo import Percorredor, aplicar

MAX_PONTOS_GUARDADOS = 64
_EPS = 1e-3


class Forma:
    __slots__ = ("tipo", "x0", "y0", "x1", "y1", "preenchida", "tracada", "cor_preench", "cor_traco",
                 "largura_traco", "pontos", "n_pontos", "caminho", "ordem", "extremos", "ponta")

    def __init__(self):
        self.extremos = None   # linha: ((x, y), (x, y))
        self.ponta = None      # triangulo: ((xv, yv) do vértice agudo, (xb, yb) do meio da base)
        self.pontos = None
        self.caminho = 0

    @property
    def caixa(self):
        return (self.x0, self.y0, self.x1, self.y1)

    @property
    def largura(self):
        return self.x1 - self.x0

    @property
    def altura(self):
        return self.y1 - self.y0

    @property
    def centro(self):
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    def como_dict(self, casas=2):
        d = {"tipo": self.tipo, "caixa": [round(v, casas) for v in self.caixa]}
        if self.extremos:
            d["extremos"] = [[round(c, casas) for c in p] for p in self.extremos]
        return d

    def __repr__(self):
        return "Forma(%s, %s)" % (self.tipo, tuple(round(v, 1) for v in self.caixa))


def _distintos(pts):
    saida = []
    for p in pts:
        if not saida or abs(p[0] - saida[-1][0]) > _EPS or abs(p[1] - saida[-1][1]) > _EPS:
            saida.append(p)
    if len(saida) > 1 and abs(saida[0][0] - saida[-1][0]) <= _EPS and abs(saida[0][1] - saida[-1][1]) <= _EPS:
        saida.pop()
    return saida


def _eh_retangulo(p):
    """4 pontos formando retângulo (eixos ou girado)?"""
    if len(p) != 4:
        return False
    for i in range(4):
        a, b, c = p[i], p[(i + 1) % 4], p[(i + 2) % 4]
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        n1, n2 = math.hypot(*v1), math.hypot(*v2)
        if n1 < _EPS or n2 < _EPS:
            return False
        if abs(v1[0] * v2[0] + v1[1] * v2[1]) > 0.02 * n1 * n2:
            return False
    return True


def _ponta_triangulo(p):
    """Vértice 'ponta' do triângulo (oposto ao menor lado) e ponto médio da base."""
    lados = []
    for i in range(3):
        a, b = p[(i + 1) % 3], p[(i + 2) % 3]
        lados.append((math.hypot(a[0] - b[0], a[1] - b[1]), i))
    menor = min(lados)[1]
    ponta = p[menor]
    a, b = p[(menor + 1) % 3], p[(menor + 2) % 3]
    return ponta, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def classificar(forma: Forma, pts, curvas: bool, fechado: bool):
    """Preenche `tipo` (e `extremos`/`ponta`) a partir dos pontos de um subcaminho."""
    w, h = forma.largura, forma.altura
    p = _distintos(pts)
    if curvas:
        forma.tipo = "curva"
        return
    if len(p) == 1 or (w < _EPS and h < _EPS):
        forma.tipo = "ponto"
        return
    if len(p) == 2:
        forma.tipo = "linha"
        forma.extremos = (p[0], p[1])
        return
    fechado_efetivo = fechado or forma.preenchida
    if len(p) == 3 and fechado_efetivo:
        forma.tipo = "triangulo"
        forma.ponta = _ponta_triangulo(p)
        return
    if len(p) == 4 and fechado_efetivo and _eh_retangulo(p):
        lado1 = math.hypot(p[1][0] - p[0][0], p[1][1] - p[0][1])
        lado2 = math.hypot(p[2][0] - p[1][0], p[2][1] - p[1][1])
        if min(lado1, lado2) < 0.5 and max(lado1, lado2) > 4 * min(lado1, lado2):
            # retângulo muito fino pintado: é uma linha grossa
            if lado1 >= lado2:
                a = ((p[0][0] + p[3][0]) / 2, (p[0][1] + p[3][1]) / 2)
                b = ((p[1][0] + p[2][0]) / 2, (p[1][1] + p[2][1]) / 2)
            else:
                a = ((p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2)
                b = ((p[3][0] + p[2][0]) / 2, (p[3][1] + p[2][1]) / 2)
            forma.tipo = "linha"
            forma.extremos = (a, b)
            return
        forma.tipo = "retangulo"
        return
    if not fechado_efetivo:
        forma.tipo = "polilinha"
        return
    forma.tipo = "poligono"


class ExtratorFormas:
    """Visitante do `Percorredor` que registra cada subcaminho pintado como `Forma`.

    Os desenhos de manual costumam juntar milhares de subcaminhos num único caminho pintado; por isso
    a unidade aqui é o subcaminho (`m ... h`), com o índice do caminho em `caminho`."""

    def __init__(self):
        self.formas = []
        self._subs = []      # [pontos, fechado, curvas]
        self._atual = None
        self._pilha = []
        self._cur_pdf = (0.0, 0.0)
        self._ncaminho = 0
        self.preench = None
        self.traco = None
        self.larg = 1.0

    # -- estado gráfico e construção do caminho
    def operador(self, op, a, pc):
        if op == b"q":
            self._pilha.append((self.preench, self.traco, self.larg))
        elif op == b"Q":
            if self._pilha:
                self.preench, self.traco, self.larg = self._pilha.pop()
        elif op in (b"rg", b"g", b"k", b"sc", b"scn"):
            c = self._cor(a)
            if c is not None:
                self.preench = c
        elif op in (b"RG", b"G", b"K", b"SC", b"SCN"):
            c = self._cor(a)
            if c is not None:
                self.traco = c
        elif op == b"w" and a:
            self.larg = float(a[-1])
        elif op == b"m" and len(a) >= 2:
            self._novo_sub()
            self._ponto(pc, a[-2], a[-1])
        elif op == b"l" and len(a) >= 2:
            self._ponto(pc, a[-2], a[-1])
        elif op == b"c" and len(a) >= 6:
            self._bezier(pc, a[-6:])
        elif op == b"v" and len(a) >= 4:
            self._bezier(pc, [self._cur_pdf[0], self._cur_pdf[1]] + list(a[-4:]))
        elif op == b"y" and len(a) >= 4:
            self._bezier(pc, list(a[-4:]) + [a[-2], a[-1]])
        elif op == b"re" and len(a) >= 4:
            x, y, w, h = a[-4:]
            self._novo_sub()
            for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
                self._ponto(pc, px, py)
            self._atual[1] = True
        elif op == b"h":
            if self._atual is not None:
                self._atual[1] = True
        elif op in (b"f", b"F", b"f*"):
            self._pintar(pc, True, False)
        elif op == b"S":
            self._pintar(pc, False, True)
        elif op == b"s":
            if self._atual is not None:
                self._atual[1] = True
            self._pintar(pc, False, True)
        elif op in (b"B", b"B*"):
            self._pintar(pc, True, True)
        elif op in (b"b", b"b*"):
            if self._atual is not None:
                self._atual[1] = True
            self._pintar(pc, True, True)
        elif op == b"n":
            self._descartar()

    @staticmethod
    def _cor(a):
        v = [x for x in a if isinstance(x, (int, float))]
        if len(v) == 1:
            return (v[0],) * 3
        if len(v) == 3:
            return tuple(v)
        if len(v) == 4:
            c, m, y, k = v
            return ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
        return None

    def _novo_sub(self):
        self._atual = [[], False, False]
        self._subs.append(self._atual)

    def _ponto(self, pc, x, y):
        if self._atual is None:
            self._novo_sub()
        self._atual[0].append(aplicar(pc.ctm, x, y))
        self._cur_pdf = (x, y)

    def _bezier(self, pc, v):
        x0, y0 = self._cur_pdf
        x1, y1, x2, y2, x3, y3 = v
        if self._atual is None:
            self._novo_sub()
        self._atual[2] = True
        for k in (1, 2, 3, 4):
            t = k / 4.0
            u = 1 - t
            x = u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3
            y = u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3
            self._atual[0].append(aplicar(pc.ctm, x, y))
        self._cur_pdf = (x3, y3)

    def _descartar(self):
        self._subs, self._atual = [], None

    def _pintar(self, pc, preencher, tracar):
        esc = abs(pc.ctm[0] * pc.ctm[3] - pc.ctm[1] * pc.ctm[2]) ** 0.5 or 1.0
        for pts, fechado, curvas in self._subs:
            if not pts:
                continue
            f = Forma()
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            f.x0, f.y0, f.x1, f.y1 = min(xs), min(ys), max(xs), max(ys)
            f.preenchida, f.tracada = preencher, tracar
            f.cor_preench, f.cor_traco = self.preench, self.traco
            f.largura_traco = self.larg * esc
            f.n_pontos = len(pts)
            f.caminho = self._ncaminho
            f.ordem = len(self.formas)
            if f.n_pontos <= MAX_PONTOS_GUARDADOS:
                f.pontos = list(pts)
            classificar(f, pts, curvas, fechado)
            self.formas.append(f)
        self._ncaminho += 1
        self._descartar()


def extrair_formas(pagina, formularios=True):
    """Todos os subcaminhos pintados da página (lista de `Forma`) e avisos."""
    ex = ExtratorFormas()
    pc = Percorredor(pagina, [ex], formularios=formularios)
    pc.executar()
    return ex.formas, pc.avisos
