"""Percorredor de content streams: mantém a CTM (cm/q/Q), entra em Form XObjects (Do) e repassa cada
operador aos visitantes (texto, formas). Coordenadas finais: pontos da página exibida, origem no canto
superior esquerdo, y para baixo (a mesma convenção do SVG gerado por `tools/pdf_vetor_svg.py`).
"""
from .leitor import Fluxo, operadores

IDENTIDADE = (1, 0, 0, 1, 0, 0)


def mult(a, b):
    """Composição de matrizes PDF: ponto' = ponto x a x b."""
    a0, a1, a2, a3, a4, a5 = a
    b0, b1, b2, b3, b4, b5 = b
    return (a0 * b0 + a1 * b2, a0 * b1 + a1 * b3, a2 * b0 + a3 * b2, a2 * b1 + a3 * b3,
            a4 * b0 + a5 * b2 + b4, a4 * b1 + a5 * b3 + b5)


def aplicar(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _matriz(args):
    if len(args) >= 6 and all(isinstance(v, (int, float)) for v in args[-6:]):
        return tuple(float(v) for v in args[-6:])
    return None


class Percorredor:
    """Executa o conteúdo de uma página. `visitantes` recebem `operador(op, args, pc)`, onde `pc` é o
    próprio percorredor (use `pc.ctm`, `pc.recursos`, `pc.doc`). Os operadores q e Q chegam sempre
    balanceados (Q sobrando é descartado; q sem Q é fechado ao fim do conteúdo/form)."""

    MAX_PROFUNDIDADE = 8

    def __init__(self, pagina, visitantes, formularios=True):
        self.pagina = pagina
        self.doc = pagina.doc
        self.visitantes = list(visitantes)
        self.formularios = formularios
        self.ctm = pagina.matriz_base()
        self.recursos = pagina.recursos
        self.avisos = []

    def _enviar(self, op, args):
        for v in self.visitantes:
            v.operador(op, args, self)

    def executar(self):
        self._rodar(self.pagina.conteudo(), self.pagina.recursos, 0)

    def _rodar(self, conteudo, recursos, prof):
        self.recursos = recursos
        abertos = []   # CTMs salvos por q neste nível
        for op, args in operadores(conteudo):
            if op == b"q":
                abertos.append(self.ctm)
                self._enviar(op, args)
            elif op == b"Q":
                if abertos:
                    self.ctm = abertos.pop()
                    self._enviar(op, args)
            elif op == b"cm":
                m = _matriz(args)
                if m:
                    self.ctm = mult(m, self.ctm)
                self._enviar(op, args)
            elif op == b"Do":
                self._enviar(op, args)
                if self.formularios and args and prof < self.MAX_PROFUNDIDADE:
                    self._form(args[-1], prof)
            else:
                self._enviar(op, args)
        while abertos:
            self.ctm = abertos.pop()
            self._enviar(b"Q", [])
        self.recursos = recursos

    def _form(self, nome, prof):
        xo = self.doc.dic(self.recursos.get("XObject"))
        obj = self.doc.resolver(xo.get(str(nome)))
        if not isinstance(obj, Fluxo) or obj.dic.get("Subtype") != "Form":
            return
        try:
            dados = obj.dados()
        except Exception as e:  # noqa: BLE001 - filtro não suportado etc.: vira aviso
            self.avisos.append("form %s ilegível: %s" % (nome, e))
            return
        salvo_ctm, salvo_rec = self.ctm, self.recursos
        self._enviar(b"q", [])
        m = self.doc.resolver(obj.dic.get("Matrix"))
        if isinstance(m, list) and len(m) == 6:
            try:
                self.ctm = mult(tuple(float(self.doc.resolver(v)) for v in m), self.ctm)
            except (TypeError, ValueError):
                pass
        rec = self.doc.dic(obj.dic.get("Resources")) or salvo_rec
        self._rodar(dados, rec, prof + 1)
        self.ctm, self.recursos = salvo_ctm, salvo_rec
        self._enviar(b"Q", [])
