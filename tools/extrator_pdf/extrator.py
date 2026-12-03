"""Extrator de posição de conectores: junta leitor, texto, formas e associação num resultado em mm."""
import math

from . import associacao as ass
from . import numerado, slots
from .formas import extrair_formas
from .leitor import Documento, ErroPdf
from .texto import extrair_palavras


class Extracao:
    """Resultado de `extrair`: dados brutos (palavras, formas, grupos, setas) e a lista de conectores."""

    def __init__(self):
        self.pagina = None
        self.placa_mm = None
        self.contorno = None
        self.palavras = []
        self.formas = []
        self.grupos = []
        self.setas = []
        self.resultados = []
        self.avisos = []
        self.estilo = None          # "setas" (Gigabyte) | "numerado" (ASUS)
        self.pontas_guia = []

    def conectores(self, casas=2):
        saida = []
        for r in sorted(self.resultados, key=lambda r: (r.nome, r.rotulo_caixa or (0, 0, 0, 0))):
            item = {"nome": r.nome, "achado": r.achado, "confianca": r.confianca, "motivo": r.motivo,
                    "metodo": r.metodo}
            if r.rotulo_caixa:
                item["rotulo"] = {"caixa_pt": [round(v, casas) for v in r.rotulo_caixa], "rotacao": r.rotacao}
            if r.grupo is not None and self.contorno:
                cx, cy = ass.pt_para_mm(r.grupo.centro, self.contorno, self.placa_mm)
                item["coordenadas"] = {"x": round(cx, casas), "y": round(cy, casas),
                                       "referencia": "centro do conector no desenho do manual, p. %d "
                                                     "(mm do canto superior esquerdo da placa)" % self.pagina}
                item["grupo_pt"] = [round(v, casas) for v in r.grupo.caixa]
                item["pinos"] = r.grupo.n_pinos
            if r.seta is not None:
                item["seta_pt"] = {"ponta": [round(v, casas) for v in r.seta.ponta],
                                   "cauda": [round(v, casas) for v in r.seta.cauda] if r.seta.cauda else None}
            saida.append(item)
        return saida

    def como_dict(self, nome_manual=None):
        cons = self.conectores()
        d = {"manual": nome_manual, "pagina": self.pagina, "placa_mm": list(self.placa_mm), "estilo": self.estilo,
             "contorno_pt": [round(v, 2) for v in self.contorno] if self.contorno else None,
             "conectores": cons,
             "nao_achados": sorted({c["nome"] for c in cons if not c["achado"]}),
             "avisos": list(self.avisos)}
        return d


ESTILOS = ("auto", "setas", "numerado")


def extrair(doc, pagina: int, placa_mm, nomes=None, estilo="auto") -> Extracao:
    """Extrai a posição dos conectores da página `pagina` (1 = primeira) de `doc` (Documento ou caminho/bytes).

    `estilo`: "setas" (rótulo fora da placa com seta até o conector, ex.: Gigabyte), "numerado" (rótulo de serigrafia
    colado ao conector e círculos coloridos numerados com linha guia, ex.: ASUS; ver `numerado.py`) ou "auto"
    (numerado quando a página tem >= 5 círculos coloridos com número)."""
    if estilo not in ESTILOS:
        raise ValueError("estilo deve ser um de %s" % ", ".join(ESTILOS))
    if isinstance(doc, (bytes, bytearray)):
        doc = Documento(bytes(doc))
    elif not isinstance(doc, Documento):
        doc = Documento.abrir(doc)
    pg = doc.pagina(pagina)
    ex = Extracao()
    ex.pagina = pagina
    ex.placa_mm = (float(placa_mm[0]), float(placa_mm[1]))
    ex.palavras, av1 = extrair_palavras(pg)
    ex.formas, av2 = extrair_formas(pg)
    ex.avisos = sorted(set(av1 + av2))
    if estilo == "auto":
        estilo = "numerado" if numerado.parece_numerado(ex.palavras, ex.formas) else "setas"
    ex.estilo = estilo
    if estilo == "numerado":
        ex.contorno = ass.achar_contorno([f for f in ex.formas if not numerado.anotacao(f)])
    else:
        ex.contorno = ass.achar_contorno(ex.formas)
    if ex.contorno is None:
        ex.avisos.append("contorno da placa não achado (nenhum retângulo arredondado grande): sem conversão para mm")
        raise ErroPdf("contorno da placa não achado na página %d" % pagina)
    if estilo == "numerado":
        ex.resultados, ex.grupos, ex.pontas_guia = numerado.associar(ex.palavras, ex.formas, nomes, ex.contorno, ex.placa_mm)
        slots.resolver(ex.resultados, ex.formas, ex.contorno)
        return ex
    ex.resultados, _info, ex.grupos, ex.setas = ass.associar(ex.palavras, ex.formas, nomes, ex.contorno)
    slots.resolver(ex.resultados, ex.formas, ex.contorno)
    if nomes is None:
        # sem lista de nomes: só rótulos dentro da placa ou logo abaixo dela (setas)
        x0, y0, x1, y1 = ex.contorno
        margem = 45.0
        ex.resultados = [r for r in ex.resultados
                         if r.rotulo_caixa and x0 - 5 <= (r.rotulo_caixa[0] + r.rotulo_caixa[2]) / 2 <= x1 + 5
                         and y0 - 5 <= (r.rotulo_caixa[1] + r.rotulo_caixa[3]) / 2 <= y1 + margem]
    return ex


def comparar_gabarito(ex: Extracao, gabarito: dict):
    """Distância (mm) de cada conector achado ao gabarito. `gabarito`: nome -> [x, y]."""
    linhas = []
    por_nome = {}
    for r in ex.resultados:
        if r.achado and r.nome not in por_nome:
            por_nome[r.nome] = r
    for nome in sorted(gabarito):
        gx, gy = gabarito[nome]
        r = por_nome.get(nome)
        if r is None:
            linhas.append({"nome": nome, "gabarito": [gx, gy], "achado": None, "distancia_mm": None, "confianca": None})
            continue
        cx, cy = ass.pt_para_mm(r.grupo.centro, ex.contorno, ex.placa_mm)
        linhas.append({"nome": nome, "gabarito": [gx, gy], "achado": [round(cx, 2), round(cy, 2)],
                       "distancia_mm": round(math.hypot(cx - gx, cy - gy), 2), "confianca": r.confianca})
    return linhas
