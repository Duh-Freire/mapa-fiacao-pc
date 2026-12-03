"""Texto com posição: palavras com caixa (pontos da página, origem no canto superior esquerdo) e rotação."""
import math

from .conteudo import IDENTIDADE, Percorredor, mult, aplicar
from .fontes import Fonte


class Palavra:
    """Palavra do PDF. Caixa em pontos da página (y para baixo); rotação 0, 90 (lê de baixo para cima),
    180 ou 270 (lê de cima para baixo)."""
    __slots__ = ("texto", "x0", "y0", "x1", "y1", "rotacao", "tamanho", "fonte")

    def __init__(self, texto, x0, y0, x1, y1, rotacao, tamanho, fonte):
        self.texto, self.x0, self.y0, self.x1, self.y1 = texto, x0, y0, x1, y1
        self.rotacao, self.tamanho, self.fonte = rotacao, tamanho, fonte

    @property
    def centro(self):
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    @property
    def caixa(self):
        return (self.x0, self.y0, self.x1, self.y1)

    def como_dict(self, casas=2):
        return {"texto": self.texto, "caixa": [round(v, casas) for v in self.caixa],
                "rotacao": self.rotacao, "tamanho": round(self.tamanho, casas), "fonte": self.fonte}

    def __repr__(self):
        return "Palavra(%r, %s, rot=%d)" % (self.texto, tuple(round(v, 1) for v in self.caixa), self.rotacao)


class _Car:
    __slots__ = ("texto", "p0", "p1", "dx", "dy", "tamanho", "rot", "caixa", "fonte")


def _quantizar(ang):
    return int(round((ang % 360) / 90.0)) % 4 * 90


class ExtratorTexto:
    """Visitante do `Percorredor` que reúne os glifos desenhados e os junta em palavras."""

    def __init__(self):
        self.cars = []
        self.avisos = []
        self._fontes = {}
        self._pilha = []
        self._reset_estado()
        self.tm = self.tlm = IDENTIDADE

    def _reset_estado(self):
        self.tc = 0.0
        self.tw = 0.0
        self.tz = 1.0
        self.tl = 0.0
        self.fonte = None
        self.tam = 1.0
        self.rise = 0.0
        self.render = 0

    # -- visitante
    def operador(self, op, a, pc):
        if op == b"q":
            self._pilha.append((self.tc, self.tw, self.tz, self.tl, self.fonte, self.tam, self.rise, self.render))
        elif op == b"Q":
            if self._pilha:
                (self.tc, self.tw, self.tz, self.tl, self.fonte, self.tam, self.rise, self.render) = self._pilha.pop()
        elif op == b"BT":
            self.tm = self.tlm = IDENTIDADE
        elif op == b"Tc" and a:
            self.tc = float(a[-1])
        elif op == b"Tw" and a:
            self.tw = float(a[-1])
        elif op == b"Tz" and a:
            self.tz = float(a[-1]) / 100.0
        elif op == b"TL" and a:
            self.tl = float(a[-1])
        elif op == b"Ts" and a:
            self.rise = float(a[-1])
        elif op == b"Tr" and a:
            self.render = int(a[-1])
        elif op == b"Tf" and len(a) >= 2:
            self.fonte = self._achar_fonte(a[-2], pc)
            self.tam = float(a[-1])
        elif op == b"Tm" and len(a) >= 6:
            self.tm = self.tlm = tuple(float(v) for v in a[-6:])
        elif op in (b"Td", b"TD") and len(a) >= 2:
            if op == b"TD":
                self.tl = -float(a[-1])
            self._mover(float(a[-2]), float(a[-1]))
        elif op == b"T*":
            self._mover(0.0, -self.tl)
        elif op == b"Tj" and a:
            self._mostrar(a[-1], pc)
        elif op == b"TJ" and a and isinstance(a[-1], list):
            for item in a[-1]:
                if isinstance(item, (int, float)):
                    self._avancar(-float(item) / 1000.0 * self.tam * self.tz)
                elif isinstance(item, bytes):
                    self._mostrar(item, pc)
        elif op == b"'" and a:
            self._mover(0.0, -self.tl)
            self._mostrar(a[-1], pc)
        elif op == b'"' and len(a) >= 3:
            self.tw, self.tc = float(a[-3]), float(a[-2])
            self._mover(0.0, -self.tl)
            self._mostrar(a[-1], pc)

    def _achar_fonte(self, nome, pc):
        fontes = pc.doc.dic(pc.recursos.get("Font"))
        bruto = fontes.get(str(nome))
        if bruto is None:
            self.avisos.append("fonte %s não encontrada nos recursos" % nome)
            return None
        chave = ("r", bruto.num) if hasattr(bruto, "num") else ("d", id(bruto))
        f = self._fontes.get(chave)
        if f is None:
            f = Fonte(pc.doc, pc.doc.dic(bruto), str(nome))
            self._fontes[chave] = f
            for av in f.avisos:
                self.avisos.append("fonte %s (%s): %s" % (nome, f.base, av))
        return f

    def _mover(self, tx, ty):
        self.tlm = mult((1, 0, 0, 1, tx, ty), self.tlm)
        self.tm = self.tlm

    def _avancar(self, tx):
        self.tm = mult((1, 0, 0, 1, tx, 0), self.tm)

    def _mostrar(self, dados, pc):
        f = self.fonte
        if f is None or not isinstance(dados, bytes):
            return
        tam, th = self.tam, self.tz
        asc = (f.altura_caps or 720.0) / 1000.0
        asc = min(max(asc, 0.55), 1.0)
        for g in f.decodificar(dados):
            w0 = g.largura / 1000.0
            trm = mult((tam * th, 0, 0, tam, 0, self.rise), mult(self.tm, pc.ctm))
            if self.render != 3 and g.texto not in ("", "\u0000"):
                c = _Car()
                c.texto = g.texto
                c.p0 = aplicar(trm, 0, 0)
                c.p1 = aplicar(trm, w0, 0)
                pts = [c.p0, c.p1, aplicar(trm, w0, asc), aplicar(trm, 0, asc)]
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                c.caixa = (min(xs), min(ys), max(xs), max(ys))
                c.dx, c.dy = trm[0], trm[1]
                c.tamanho = math.hypot(trm[2], trm[3])
                c.rot = _quantizar(math.degrees(math.atan2(-trm[1], trm[0])))
                c.fonte = f.base or f.nome
                self.cars.append(c)
            tx = (w0 * tam + self.tc + (self.tw if g.espaco else 0.0)) * th
            self._avancar(tx)

    # -- palavras
    def palavras(self):
        saida = []
        atual = []

        def fechar():
            if not atual:
                return
            texto = "".join(c.texto for c in atual)
            if texto.strip():
                x0 = min(c.caixa[0] for c in atual)
                y0 = min(c.caixa[1] for c in atual)
                x1 = max(c.caixa[2] for c in atual)
                y1 = max(c.caixa[3] for c in atual)
                tam = max(c.tamanho for c in atual)
                saida.append(Palavra(texto.strip(), x0, y0, x1, y1, atual[0].rot, tam, atual[0].fonte))
            atual.clear()

        for c in self.cars:
            if not c.texto.strip():
                fechar()
                continue
            if atual:
                u = atual[-1]
                n = math.hypot(u.dx, u.dy) or 1.0
                ux, uy = u.dx / n, u.dy / n
                vx, vy = c.p0[0] - u.p1[0], c.p0[1] - u.p1[1]
                gap = vx * ux + vy * uy
                perp = -vx * uy + vy * ux
                tam = max(u.tamanho, 1e-6)
                if not (c.rot == u.rot and abs(perp) <= 0.35 * tam and -0.5 * tam <= gap <= 0.3 * tam):
                    fechar()
            atual.append(c)
        fechar()
        return saida


def extrair_palavras(pagina, formularios=True):
    """Palavras da página (lista de `Palavra`) e avisos de fonte/codificação."""
    ex = ExtratorTexto()
    pc = Percorredor(pagina, [ex], formularios=formularios)
    pc.executar()
    return ex.palavras(), ex.avisos + pc.avisos
