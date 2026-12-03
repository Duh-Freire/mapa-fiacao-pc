"""Converte a arte vetorial de um PDF de uma página (ex.: vista superior da placa no manual) em SVG.

Só biblioteca padrão. Cobre o que esses desenhos usam: m l c v y re h, f f* S s B b n, q Q cm,
rg RG g G k K, w, W W*. Texto (BT/ET) e imagens (Do) são ignorados; em manuais o texto costuma vir
como contorno, então aparece mesmo assim.

O PDF é lido por `tools/extrator_pdf/leitor.py` (xref em tabela ou stream, object streams, árvore de páginas).

Uso: python tools/pdf_vetor_svg.py entrada.pdf saida.svg [--casas 1] [--pagina 1] [--sem-anotacoes]
"""
import sys
from pathlib import Path

if __name__ == "__main__":  # rodando como script: coloca a raiz do projeto no caminho de importação
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.extrator_pdf.leitor import Documento, operadores  # noqa: E402

# Quantos operandos numéricos cada operador usa (operador com menos que isso é ignorado, nunca quebra).
ARIDADE = {b"cm": 6, b"rg": 3, b"RG": 3, b"g": 1, b"G": 1, b"k": 4, b"K": 4, b"w": 1,
           b"m": 2, b"l": 2, b"c": 6, b"v": 4, b"y": 4, b"re": 4}


def ler_conteudo(pdf: bytes, pagina: int = 1):
    """Conteúdo (bytes) e MediaBox [x0, y0, x1, y1] da página `pagina` (1 = primeira)."""
    pg = Documento(pdf).pagina(pagina)
    return pg.conteudo(), list(pg.mediabox)


def mult(a, b):
    a0, a1, a2, a3, a4, a5 = a
    b0, b1, b2, b3, b4, b5 = b
    return (a0 * b0 + a1 * b2, a0 * b1 + a1 * b3, a2 * b0 + a3 * b2, a2 * b1 + a3 * b3,
            a4 * b0 + a5 * b2 + b4, a4 * b1 + a5 * b3 + b5)


def cor(vals, op):
    if op in (b"rg", b"RG"):
        r, g, b = vals
    elif op in (b"g", b"G"):
        r = g = b = vals[0]
    else:  # k / K
        c, m, y, k = vals
        r, g, b = (1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v * 255))) for v in (r, g, b))


def _colorida(hexa):
    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return max(r, g, b) - min(r, g, b) > 76          # 0,3 em 0..1: verde/vermelho das anotações do manual


def converter(conteudo: bytes, caixa, casas=1, sem_anotacoes=False):
    """`sem_anotacoes`: descarta caminhos coloridos (círculos numerados, linhas guia, marcação dos furos), deixando só o
    desenho da placa em tons de cinza (e sem o contorno branco largo que acompanha as linhas guia)."""
    x0, y0, x1, y1 = caixa
    altura = y1 - y0
    f = "{:.%df}" % casas

    ctm = (1, 0, 0, 1, 0, 0)
    pilha = []
    preench, traco, larg = "#000000", "#000000", 1.0
    caminho, pend = [], []
    saida = []
    cur = (0, 0)

    def pt(x, y):
        a, b, c, d, e, ff = ctm
        X, Y = a * x + c * y + e, b * x + d * y + ff
        return f.format(X - x0), f.format(altura - (Y - y0))

    def emitir(fill=None, stroke=None, regra="nonzero"):
        if not caminho:
            return
        if sem_anotacoes and ((fill and _colorida(fill)) or (stroke and _colorida(stroke))):
            return
        if sem_anotacoes and not fill and stroke == "#ffffff" and larg >= 1.5:
            return      # contorno branco largo por baixo das linhas guia (ex.: MSI): some junto com elas
        d = "".join(caminho)
        attrs = [f'd="{d}"']
        attrs.append(f'fill="{fill}"' if fill else 'fill="none"')
        if fill and regra == "evenodd":
            attrs.append('fill-rule="evenodd"')
        if stroke:
            esc = (abs(ctm[0] * ctm[3] - ctm[1] * ctm[2])) ** 0.5 or 1
            attrs.append(f'stroke="{stroke}" stroke-width="{larg * esc:.2f}"')
        saida.append("<path " + " ".join(attrs) + "/>")

    # O tokenizador do leitor entende strings, nomes, arrays e imagens inline: um "cm" dentro de um texto
    # (ex.: "(30cm)") não é mais lido como operador.
    for op, args in operadores(conteudo):
        a = [float(v) for v in args if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(a) < ARIDADE.get(op, 0):
            continue
        if op == b"cm":
            ctm = mult(tuple(a[-6:]), ctm)
        elif op == b"q":
            pilha.append((ctm, preench, traco, larg))
        elif op == b"Q":
            if pilha:
                ctm, preench, traco, larg = pilha.pop()
        elif op in (b"rg", b"g", b"k"):
            n = {b"rg": 3, b"g": 1, b"k": 4}[op]
            preench = cor(a[-n:], op)
        elif op in (b"RG", b"G", b"K"):
            n = {b"RG": 3, b"G": 1, b"K": 4}[op]
            traco = cor(a[-n:], op)
        elif op == b"w":
            larg = a[-1]
        elif op == b"m":
            X, Y = pt(*a[-2:]); caminho.append(f"M{X} {Y}"); cur = a[-2:]
        elif op == b"l":
            X, Y = pt(*a[-2:]); caminho.append(f"L{X} {Y}"); cur = a[-2:]
        elif op == b"c":
            p = [pt(a[-6 + i * 2], a[-5 + i * 2]) for i in range(3)]
            caminho.append("C" + " ".join(f"{x} {y}" for x, y in p)); cur = a[-2:]
        elif op == b"v":
            p = [pt(*cur), pt(a[-4], a[-3]), pt(a[-2], a[-1])]
            caminho.append("C" + " ".join(f"{x} {y}" for x, y in p)); cur = a[-2:]
        elif op == b"y":
            p = [pt(a[-4], a[-3]), pt(a[-2], a[-1]), pt(a[-2], a[-1])]
            caminho.append("C" + " ".join(f"{x} {y}" for x, y in p)); cur = a[-2:]
        elif op == b"re":
            x, y, w, h = a[-4:]
            pts = [pt(x, y), pt(x + w, y), pt(x + w, y + h), pt(x, y + h)]
            caminho.append("M" + " L".join(f"{px} {py}" for px, py in pts) + "Z")
        elif op == b"h":
            caminho.append("Z")
        elif op in (b"f", b"F"):
            emitir(fill=preench); caminho = []
        elif op == b"f*":
            emitir(fill=preench, regra="evenodd"); caminho = []
        elif op in (b"S",):
            emitir(stroke=traco); caminho = []
        elif op == b"s":
            caminho.append("Z"); emitir(stroke=traco); caminho = []
        elif op in (b"B", b"b"):
            emitir(fill=preench, stroke=traco); caminho = []
        elif op in (b"B*", b"b*"):
            emitir(fill=preench, stroke=traco, regra="evenodd"); caminho = []
        elif op == b"n":
            caminho = []  # recorte (W/W* n): ignorado

    w, h = x1 - x0, altura
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}">'
            + "".join(saida) + "</svg>\n"), len(saida)


if __name__ == "__main__":
    entrada, saida = sys.argv[1], sys.argv[2]
    casas = int(sys.argv[sys.argv.index("--casas") + 1]) if "--casas" in sys.argv else 1
    pagina = int(sys.argv[sys.argv.index("--pagina") + 1]) if "--pagina" in sys.argv else 1
    conteudo, caixa = ler_conteudo(open(entrada, "rb").read(), pagina)
    svg, n = converter(conteudo, caixa, casas, "--sem-anotacoes" in sys.argv)
    open(saida, "w", encoding="utf-8").write(svg)
    print(f"{n} caminhos, {len(svg) // 1024} KB, caixa {caixa}")
