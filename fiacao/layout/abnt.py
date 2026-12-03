"""Estrutura do relatório no padrão ABNT (relatório técnico).

- NBR 10719 (relatório técnico): pré-textuais (folha de rosto, termo/aprovação, resumo, listas, sumário), textuais
  (introdução, desenvolvimento, considerações finais) e pós-textuais (referências, por último).
- NBR 6024 (numeração progressiva): seção primária "1 TÍTULO" (maiúsculas, negrito), secundária "1.1 Título";
  sem ponto nem hífen depois do número. Títulos sem número (RESUMO, SUMÁRIO, REFERÊNCIAS) centralizados.
- NBR 6027 (sumário): seções na mesma ordem e grafia do texto.
- NBR 14724 / IBGE: figura e quadro com o título em cima ("Figura 1 – ...") e a fonte embaixo ("Fonte: ...").
- NBR 6023 (referências): AUTOR. **Título**. Disponível em: URL. Acesso em: 28 nov. 2026. Ordem alfabética.

Tudo determinístico: a numeração sai da ordem em que as peças são montadas, nunca de relógio ou de `set`.
"""
from __future__ import annotations

import re
import unicodedata
from html import escape
from urllib.parse import urlsplit

from ..i18n import portugues, tr

MESES = ("jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez.")

# Autor (entidade) das normas citadas sem URL: a norma é publicada por quem a mantém.
AUTOR_FONTE = {
    "norma-atx": "INTEL CORPORATION",
    "intel-4pin-pwm": "INTEL CORPORATION",
    "norma-pcie-cem": "PCI-SIG",
    "norma-usb": "USB IMPLEMENTERS FORUM",
}
_SLD_BR = {"com", "net", "org", "gov", "edu", "ind"}


def e(txt) -> str:
    return escape(str(txt), quote=True)


def data_abnt(iso) -> str:
    """'2026-11-28' -> '28 nov. 2026' (NBR 6023: mês abreviado)."""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", iso or "")
    if not m:
        return str(iso)
    if not portugues():                                           # fora do pt-BR: data ISO
        return m.group(0)
    return f"{int(m.group(3))} {MESES[int(m.group(2)) - 1]} {m.group(1)}"


class Numeracao:
    """Figuras e quadros numerados em sequência, para as listas pré-textuais."""

    def __init__(self):
        self.figuras: list[tuple[int, str, str]] = []
        self.quadros: list[tuple[int, str, str]] = []

    def figura(self, titulo: str) -> tuple[int, str]:
        n = len(self.figuras) + 1
        ancora = f"fig-{n}"
        self.figuras.append((n, titulo, ancora))
        return n, ancora

    def quadro(self, titulo: str) -> tuple[int, str]:
        n = len(self.quadros) + 1
        ancora = f"qd-{n}"
        self.quadros.append((n, titulo, ancora))
        return n, ancora


def legenda_figura(num: Numeracao, titulo: str) -> tuple[str, str]:
    """(html do título da figura, âncora)."""
    n, anc = num.figura(titulo)
    return f'<p class="leg" id="{anc}">{tr("Figura {n} – {titulo}", n=n, titulo=e(titulo))}</p>', anc


def quadro(num: Numeracao, titulo: str, cabecalho: list[str], linhas: list[str], fonte: str, nota: str = "",
           classe: str = "quadro") -> str:
    """Quadro (texto, bordas fechadas): título em cima, fonte embaixo. `linhas` já são <tr> em HTML."""
    n, anc = num.quadro(titulo)
    th = "".join(f"<th scope=\"col\">{e(c)}</th>" for c in cabecalho)
    return (f'<div class="qd" id="{anc}"><p class="leg">{tr("Quadro {n} – {titulo}", n=n, titulo=e(titulo))}</p>'
            f'<div class="table-wrap"><table class="tabela {classe}"><thead><tr>{th}</tr></thead><tbody>'
            + "\n".join(linhas) + "</tbody></table></div>"
            + f'<p class="fonte-leg">{tr("Fonte: {fonte}", fonte=fonte)}</p>' + (f'<p class="fonte-leg">{tr("Nota: {nota}", nota=nota)}</p>' if nota else "") + "</div>")


# ---------------------------------------------------------------- seções e sumário

class Secao:
    """Seção primária com subseções; a numeração é dada na montagem (seção vazia não ganha número)."""

    def __init__(self, id_: str, titulo: str, intro: str = "", subs=None):
        self.id, self.titulo, self.intro = id_, titulo, intro
        self.subs = [s for s in (subs or []) if s and s[2]]          # (id, título, html)

    def vazia(self) -> bool:
        return not self.intro and not self.subs


def montar_texto(secoes: list[Secao]) -> tuple[str, list[tuple[str, str, str, int]]]:
    """HTML das seções numeradas (NBR 6024) e as entradas do sumário (número, título, âncora, nível)."""
    html, sumario = [], []
    n = 0
    for s in secoes:
        if s.vazia():
            continue
        n += 1
        sumario.append((str(n), s.titulo, s.id, 1))
        partes = [f'<section class="s1" id="{e(s.id)}" aria-labelledby="h-{e(s.id)}">',
                  f'<h2 id="h-{e(s.id)}"><span class="num">{n}</span> {e(s.titulo)}</h2>']
        if s.intro:
            partes.append(s.intro)
        for i, (sid, tit, corpo) in enumerate(s.subs, 1):
            num = f"{n}.{i}"
            sumario.append((num, tit, sid, 2))
            partes.append(f'<section class="s2" id="{e(sid)}" aria-labelledby="h-{e(sid)}">'
                          f'<h3 id="h-{e(sid)}"><span class="num">{num}</span> {e(tit)}</h3>\n{corpo}</section>')
        partes.append("</section>")
        html.append("\n".join(partes))
    return "\n".join(html), sumario


def sumario_html(entradas: list[tuple[str, str, str, int]]) -> str:
    itens = "".join(f'<li class="n{nivel}"><a href="#{e(anc)}"><span class="num">{e(num)}</span>'
                    f'<span class="tit">{e(tit)}</span></a></li>' for num, tit, anc, nivel in entradas)
    return ('<nav class="pre sumario" id="sumario" aria-labelledby="h-sumario"><h2 class="centro" id="h-sumario">' + tr("Sumário") + '</h2>'
            f'<ol class="sum">{itens}</ol></nav>')


def lista_html(id_: str, titulo: str, rotulo: str, itens: list[tuple[int, str, str]]) -> str:
    if not itens:
        return ""
    lis = "".join(f'<li><a href="#{e(anc)}"><span class="num">{rotulo} {n}</span><span class="tit">{e(t)}</span></a></li>'
                  for n, t, anc in itens)
    return (f'<nav class="pre lista-il" id="{e(id_)}" aria-labelledby="h-{e(id_)}"><h2 class="centro" id="h-{e(id_)}">{e(titulo)}</h2>'
            f'<ol class="sum">{lis}</ol></nav>')


# ---------------------------------------------------------------- referências (NBR 6023)

def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def autor(s: dict) -> str | None:
    if s["id"] in AUTOR_FONTE:
        return AUTOR_FONTE[s["id"]]
    if s["tipo"] in ("observacao_usuario", "foto_usuario", "etiqueta_fisica"):
        return tr("MONTADOR")
    if s["tipo"] == "teste_sintetico":
        return tr("TESTE SINTÉTICO")
    url = s.get("url")
    if url:
        host = urlsplit(url).netloc.lower().split(":")[0].removeprefix("www.")
        partes = host.split(".")
        if len(partes) >= 3 and partes[-1] == "br" and partes[-2] in _SLD_BR:
            nome = partes[-3]
        elif len(partes) >= 2:
            nome = partes[-2]
        else:
            nome = host
        return nome.upper() if nome else None
    return None


def _fora_de_parenteses(d: str, alvo) -> int:
    """Posição do primeiro caractere de `alvo` fora de parênteses (seguido de espaço ou fim), ou -1."""
    nivel = 0
    for i, c in enumerate(d):
        if c == "(":
            nivel += 1
        elif c == ")":
            nivel = max(0, nivel - 1)
        elif nivel == 0 and c in alvo and (i + 1 == len(d) or d[i + 1].isspace()) and i >= 3:
            return i
    return -1


def _titulo_e_nota(descricao: str) -> tuple[str, str]:
    """Título = trecho antes do primeiro ':' fora de parênteses (ou a primeira frase); o resto vira nota complementar."""
    d = descricao.strip()
    i = _fora_de_parenteses(d, ":")
    if i < 0 or i > 200:
        i = _fora_de_parenteses(d, ".!?")
    tit, resto = (d[:i], d[i + 1:]) if i >= 0 else (d, "")
    tit = re.sub(r",\s*p\.\s*[\w–-]+$", "", tit.strip().rstrip("."))
    resto = resto.strip()
    return tit, resto[:1].upper() + resto[1:]


def referencia(s: dict) -> dict:
    """{'chave': para ordenar, 'html': entrada NBR 6023, 'id': id da fonte}."""
    from .pagina import _link, _url_segura                       # mesmo critério de link seguro da página
    aut = autor(s)
    tit, nota = _titulo_e_nota(s["descricao"])         # descrição da fonte: fica no idioma em que foi escrita
    if aut:
        cabeca = f"{e(aut)}. <strong>{e(tit)}</strong>."
        chave = aut + " " + tit
    else:                                                       # sem autor: entra pela primeira palavra do título
        primeira, _, resto = tit.partition(" ")
        cabeca = f"{e(primeira.upper())} {e(resto)}." if resto else f"{e(primeira.upper())}."
        chave = tit
    partes = [cabeca]
    if s.get("pagina"):
        partes.append(f"p. {e(s['pagina'])}.")
    if s["tipo"] in ("observacao_usuario", "foto_usuario", "etiqueta_fisica"):
        partes.append(tr("Informação fornecida pelo montador em {data}.", data=e(data_abnt(s['data_acesso']))))
    url = _url_segura(s.get("url"))
    if url:
        partes.append(tr("Disponível em: {url}.", url=_link(url, url)))
    if s["tipo"] not in ("observacao_usuario", "foto_usuario", "etiqueta_fisica"):
        partes.append(tr("Acesso em: {data}.", data=e(data_abnt(s['data_acesso']))))
    if s["tipo"] == "pesquisa_fabricante":
        if s.get("confirmado_por") == "usuario":
            partes.append(tr("Conferido pelo usuário em {data}.", data=e(data_abnt(s.get('confirmado_em')))))
        else:
            partes.append(tr("Achado na pesquisa, ainda não conferido pelo usuário."))
    if s["tipo"] == "referencia_loja":
        partes.append(tr("Referência de loja: não sustenta dado elétrico."))
    if s.get("arquivo"):
        partes.append(tr("Arquivo: {arquivo}.", arquivo=e(s['arquivo'])))
    if s.get("confianca"):
        partes.append(tr("Confiança da leitura: {nivel}.", nivel=e(tr({'alta': 'alta', 'media': 'média', 'baixa': 'baixa'}[s['confianca']]))))
    html = " ".join(partes)
    if nota:
        html += f'<span class="ref-nota">{e(nota)}</span>'
    html += '<span class="ref-id">' + tr("Código no mapa: {codigo}", codigo=f'<code>{e(s["id"])}</code>') + '</span>'
    return {"chave": _sem_acento(chave).lower() + " " + s["id"], "html": html, "id": s["id"]}


def referencias_html(fontes: list[dict]) -> str:
    refs = sorted((referencia(s) for s in fontes), key=lambda r: r["chave"])
    itens = "\n".join(f'<li id="ref-{e(r["id"])}">{r["html"]}</li>' for r in refs)
    return ('<section class="pos" id="fontes" aria-labelledby="h-fontes"><h2 class="centro" id="h-fontes">' + tr("Referências") + '</h2>\n'
            '<p class="sub">' + tr("Fontes de cada número do mapa, em ordem alfabética (NBR 6023). O código ao fim de cada "
                                   "entrada é o que aparece no termo e nos dados das peças.") + '</p>\n'
            f'<ol class="refs-abnt">{itens}</ol></section>')
