"""Folhas A3 retrato para imprimir (NBR 10068: margem esquerda 25 mm, demais 10 mm, legenda no canto inferior direito;
NBR 8196: escala da série 1:1, 1:2, 1:5, 1:10 — a maior em que o desenho cabe).

O conteúdo entra por fluxo: desenho, depois tabelas e notas; o que não couber acima da legenda continua na folha
seguinte (folha n/N). Tabela e nota nunca invadem a legenda: a altura de cada bloco sai do texto medido
(`roteador.largura_texto`, conservador), e o verificador confere a medida real no navegador.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import regiao
from ..i18n import tr
from .desenho import e, marca
from .roteador import quebrar

ESC_SERIE = (1.0, 0.5, 0.2, 0.1)
MARGEM_ESQ, MARGEM = 25.0, 10.0         # margens da NBR 10068 (esquerda 25 mm, demais 10 mm), em qualquer papel
BORDA = 1.0                             # folga para a linha da moldura


def area_util() -> tuple[float, float]:
    """Área dentro da moldura no papel da região atual (margens da NBR 10068 e 1 mm da borda da moldura):
    A3 retrato 261 x 399 mm; Tabloid (11 x 17 in) 243,4 x 410,8 mm."""
    w, h = regiao.atual().papel.folha_mm
    return round(w - MARGEM_ESQ - MARGEM - BORDA, 1), round(h - 2 * MARGEM - BORDA, 1)


def __getattr__(nome):
    """`folhas.W_UTIL` / `folhas.H_UTIL`: lidos na hora da geração (o papel depende da região)."""
    if nome == "W_UTIL":
        return area_util()[0]
    if nome == "H_UTIL":
        return area_util()[1]
    raise AttributeError(nome)


def formato_folha() -> str:
    """Texto do campo "Formato" da legenda no papel da região atual."""
    return tr("A3 retrato") if regiao.atual().papel.nome_folha == "A3" else tr("Tabloide retrato")
LEGENDA_W = 178.0
FONTE_TAB, FONTE_COMP, FONTE_NOTA = 3.1, 2.8, 3.1
FATOR = 1.03                            # folga sobre a altura estimada


def escolher_escala(larg: float, alt: float, max_w: float, max_h: float) -> float:
    """A maior escala da série NBR 8196 em que o desenho (em mm reais) cabe na área."""
    for s in ESC_SERIE:
        if larg * s <= max_w and alt * s <= max_h:
            return s
    return ESC_SERIE[-1]


def rotulo_escala(s: float) -> str:
    return f"1:{round(1 / s):d}" if s <= 1 else f"{round(s):d}:1"


# ---------------------------------------------------------------- blocos de texto e sua altura

@dataclass
class Coluna:
    tipo: str                    # tabela | tabela_compacta | notas | passos
    x: float
    w: float
    elementos: list = field(default_factory=list)      # dicts: {"k": "h3"|"li"|"row"|"p", ...}
    id_: str = ""


def _alt_linha_tabela(cels, w, fonte, pad):
    """Altura de uma linha de tabela (colunas: número, depois texto). `cels` = lista de textos."""
    texto = [c for c in cels[1:]]
    larg_col = max(18.0, (w - 8.5) / max(1, len(texto))) - 3.0
    linhas = max((len(quebrar(t, larg_col, fonte)) for t in texto), default=1)
    return linhas * fonte * 1.35 + 2 * pad + 0.2


def _alt_item(el, col: Coluna) -> float:
    k = el["k"]
    if k == "row":
        fonte, pad = (FONTE_COMP, 0.45) if col.tipo == "tabela_compacta" else (FONTE_TAB, 0.8)
        piso = 5.2 if col.tipo == "tabela_compacta" else 6.8        # o número em círculo manda na altura da linha
        return max(_alt_linha_tabela(el["cels"], col.w, fonte, pad), piso) * FATOR
    if k == "h3":
        return (3.2 * 1.25 + (2.2 if col.tipo.startswith("tabela") else 1.5)) * FATOR
    largura = col.w - 5.0 if col.tipo != "passos" else (col.w - 8.0) / 2 - 5.0
    n = len(quebrar(el["txt"], largura, FONTE_NOTA))
    h = n * FONTE_NOTA * 1.45 + 1.0
    if el.get("fim_lista"):
        h += 3.0
    return h * FATOR


def altura_coluna(col: Coluna, elementos=None) -> float:
    els = col.elementos if elementos is None else elementos
    alturas = [_alt_item(el, col) for el in els]
    h = sum(alturas)
    if col.tipo == "passos":      # duas colunas de CSS: o conteúdo se reparte quase por igual, mas nunca abaixo do item mais alto
        return (h / 2 + max(alturas, default=0.0) / 2) * 0.93 + 3.0     # 0,93: calibrado com a medida real (texto estimado a mais em colunas estreitas)
    return h


def _dividir(col: Coluna, disponivel: float, forcar: bool = False):
    """(parte que cabe, resto): corta entre elementos; um título nunca fica sozinho no fim.
    Com `forcar`, ao menos um elemento entra (folha nova: não há para onde ir)."""
    cabe, soma = [], 0.0
    for el in col.elementos:
        h = _alt_item(el, col) * (0.5 if col.tipo == "passos" else 1)
        if soma + h > disponivel and (cabe or not forcar):
            break
        cabe.append(el)
        soma += h
    while len(cabe) > 1 and cabe[-1]["k"] == "h3":
        cabe.pop()
    if len(cabe) == 1 and cabe[0]["k"] == "h3" and len(col.elementos) > 1 and not forcar:
        cabe = []
    return cabe, col.elementos[len(cabe):]


# ---------------------------------------------------------------- legenda (NBR 10068)

def altura_legenda(dados: dict) -> float:
    """Altura estimada da legenda (4 linhas), com texto medido."""
    colw = LEGENDA_W / 3 - 3.2
    titulo = len(quebrar(dados["titulo"], LEGENDA_W - 3.2, 3.6, negrito=True)) * 3.6 * 1.3 + 2.0
    l2 = max(len(quebrar(t, colw, 2.5)) for t in (dados["montagem"], dados["escala"], dados["folha"])) * 2.6 * 1.3 + 2.0 + 3.4
    l3 = max(len(quebrar(t, colw, 2.5)) for t in (dados["responsavel"], dados["formato"], dados["data"])) * 2.6 * 1.3 + 2.0 + 3.4
    nota = len(quebrar(dados["nota"], LEGENDA_W - 3.2, 2.5)) * 2.5 * 1.3 + 2.0
    return (titulo + l2 + l3 + nota) * 1.0 + 1.0


def legenda_html(dados: dict, n: int) -> str:
    return (f'<table class="legenda"{marca("legenda", f"f{n}.legenda")}>'
            f'<tr><td colspan="3" class="lg-tit">{e(dados["titulo"])}</td></tr>'
            f'<tr><td><b>{e(tr("Montagem"))}</b><br>{e(dados["montagem"])}</td><td><b>{e(tr("Escala"))}</b><br>{e(dados["escala"])}</td>'
            f'<td><b>{e(tr("Folha"))}</b><br>{n}/{dados["total"]}</td></tr>'
            f'<tr><td><b>{e(tr("Responsável"))}</b><br>{e(dados["responsavel"])}</td><td><b>{e(tr("Formato"))}</b><br>{e(dados["formato"])}</td>'
            f'<td><b>{e(tr("Data"))}</b><br>{e(dados["data"])}</td></tr>'
            f'<tr><td colspan="3" class="lg-nota">{e(dados["nota"])}</td></tr></table>')


# ---------------------------------------------------------------- renderização dos blocos

def _tabela_html(col: Coluna, y: float, n_folha: int, parte: list, sufixo: str) -> str:
    cls = "tab-folha" + (" compacta" if col.tipo == "tabela_compacta" else "")
    linhas = []
    ncols = max((len(el["cels"]) for el in parte if el["k"] == "row"), default=3)
    for el in parte:
        if el["k"] == "h3":
            linhas.append(f'<tr><td colspan="{ncols}" class="tab-tit">{e(el["txt"])}</td></tr>')
            continue
        cels = el["cels"]
        num = f'<span class="n {e(el["classe"])}">{e(cels[0])}</span>'
        linhas.append("<tr><td>" + num + "</td>" + "".join(f"<td>{e(c)}</td>" for c in cels[1:]) + "</tr>")
    return (f'<table class="{cls}" style="left:{col.x:.1f}mm;top:{y:.1f}mm;width:{col.w:.1f}mm"'
            f'{marca("caixa", f"f{n_folha}.tabela{sufixo}")}><tbody>{"".join(linhas)}</tbody></table>')


def _lista_html(col: Coluna, y: float, n_folha: int, parte: list, sufixo: str) -> str:
    corpo, abertas = [], False
    for el in parte:
        if el["k"] == "h3":
            if abertas:
                corpo.append("</ol>" if col.tipo == "passos" else "</ul>")
                abertas = False
            corpo.append(f"<h3>{e(el['txt'])}</h3>")
        else:
            if not abertas:
                corpo.append("<ol>" if col.tipo == "passos" else "<ul>")
                abertas = True
            corpo.append(f"<li>{e(el['txt'])}</li>")
    if abertas:
        corpo.append("</ol>" if col.tipo == "passos" else "</ul>")
    nome = "passos" if col.tipo == "passos" else "notas"
    cls = "notas passos" if col.tipo == "passos" else "notas"
    return (f'<div class="{cls}" style="left:{col.x:.1f}mm;top:{y:.1f}mm;width:{col.w:.1f}mm"'
            f'{marca("caixa", f"f{n_folha}.{nome}{sufixo}")}>{"".join(corpo)}</div>')


def renderizar_coluna(col: Coluna, y: float, n_folha: int, parte: list, sufixo: str = "") -> str:
    if col.tipo in ("tabela", "tabela_compacta"):
        return _tabela_html(col, y, n_folha, parte, sufixo)
    return _lista_html(col, y, n_folha, parte, sufixo)


# ---------------------------------------------------------------- paginação por fluxo

@dataclass
class Folha:
    titulo: str
    escala: str
    desenho_html: str = ""
    cota_html: str = ""
    y_ini: float = 0.0
    blocos: list = field(default_factory=list)      # (coluna, y, parte, sufixo)
    formato: str | None = None                       # None = o do papel da região (formato_folha)


def paginar(folhas_base: list[Folha], linhas_por_folha: list[list[list[Coluna]]], y_max: float) -> list[Folha]:
    """Distribui as linhas de colunas (cada linha: colunas lado a lado) nas folhas; o que não cabe vai para a próxima."""
    out: list[Folha] = []
    for base, linhas in zip(folhas_base, linhas_por_folha):
        atual = base
        out.append(atual)
        y = base.y_ini
        pend = [[c for c in l if c.elementos] for l in linhas]
        pend = [l for l in pend if l]
        while pend:
            linha = pend.pop(0)
            fresca = not atual.blocos
            disp = y_max - y
            partes, restos, alt = [], [], 0.0
            for col in linha:
                cabe, resto = _dividir(col, disp, forcar=fresca)
                if cabe:
                    partes.append((col, cabe))
                    alt = max(alt, altura_coluna(col, cabe))
                if resto:
                    restos.append(Coluna(col.tipo, col.x, col.w, resto, col.id_))
            if not partes:                       # nada coube: folha de continuação, a linha volta inteira
                atual = Folha(base.titulo + tr(" (continuação)"), base.escala, y_ini=4.0, formato=base.formato)
                out.append(atual)
                y = atual.y_ini
                pend.insert(0, linha)
                continue
            for col, parte in partes:
                atual.blocos.append((col, y, parte))
            y += alt + 3.0
            if restos:
                atual = Folha(base.titulo + tr(" (continuação)"), base.escala, y_ini=4.0, formato=base.formato)
                out.append(atual)
                y = atual.y_ini
                pend.insert(0, restos)
    return out


def html_folha(f: Folha, n: int, dados_legenda: dict) -> str:
    miolo = []
    contagem: dict = {}
    for col, y, parte in f.blocos:
        chave = col.tipo
        contagem[chave] = contagem.get(chave, 0) + 1
        miolo.append(renderizar_coluna(col, y, n, parte, "" if contagem[chave] == 1 else f".{contagem[chave]}"))
    leg = dict(dados_legenda, titulo=f.titulo, escala=f.escala, formato=f.formato or formato_folha())
    w, h = regiao.atual().papel.folha_mm
    tam = "" if (w, h) == (297.0, 420.0) else f' style="width:{w:g}mm;height:{h:g}mm"'     # A3: a classe já dá o tamanho
    return (f'<section class="folha a3-retrato"{tam}>\n<div class="moldura">{f.desenho_html}{f.cota_html}{"".join(miolo)}'
            f'{legenda_html(leg, n)}</div></section>')
