"""Página HTML do mapa de fiação (tela + folhas A3 para imprimir). Substitui o antigo `fiacao/html_mapa.py`.

Um arquivo só, sem biblioteca nem rede: CSS inline, desenhos em SVG, um botão de imprimir. Todo texto vindo do JSON passa
por `html.escape`. Nada depende de relógio, de aleatoriedade ou da ordem de um `set`: a mesma entrada gera os mesmos bytes.

Fluxo: build -> `Cena` (modelo.py) -> chamadas e textos (conteudo.py) -> placa (placa.py) -> vista lateral por camada
(gabinete.py) -> folhas (folhas.py). Cada desenho passa pela camada rápida do verificador antes de entrar na página;
defeito -> outro arranjo -> formato de segurança (sem linhas). `gerar_com_info` devolve também o formato usado.
"""
from __future__ import annotations

import re
from html import escape
from urllib.parse import urlsplit

from .. import aceite as aceite_mod
from .. import checklist, regiao, report, rules, sugestoes
from ..i18n import idioma, portugues, tr, tr_dado
from ..util import canonicalizar
from . import abnt, conteudo, estilos, folhas, gabinete, placa
from . import verificador as V
from .desenho import marca
from .modelo import Cena, nome_curto, nome_maiusculo

RE_DATA = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
RE_DATA_HORA = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2})?(Z|[+-]\d{2}:\d{2})?$")
ROTULO_TIPO_FONTE = {
    "manual": "manual do fabricante", "pagina_fabricante": "página do fabricante",
    "pesquisa_fabricante": "pesquisa no site do fabricante", "referencia_loja": "referência de loja (não vale como dado elétrico)",
    "etiqueta_fisica": "etiqueta física", "observacao_usuario": "observação do usuário", "foto_usuario": "foto do usuário",
    "padrao_industria": "padrão de mercado", "teste_sintetico": "TESTE SINTÉTICO",
}
ROTULO_CONFIANCA = {"alta": "alta", "media": "média", "baixa": "baixa"}
CLASSE_SITUACAO = {"feito": "ok", "planejada": "ok", "pendente": "warn", "intencionalmente_desconectado": "info", "livre": "livre"}
CLASSE_SEVERIDADE = {"ERRO": "erro", "AVISO": "warn", "INDETERMINADO": "info"}
CAMADAS = (("energia", "e", "Energia e rotação"), ("led", "l", "LEDs, botões e painel frontal"))


# ---------------------------------------------------------------- utilidades

def e(txt) -> str:
    return escape(str(txt), quote=True)


def fmt_data(iso) -> str:
    m = RE_DATA.match(iso or "")
    if m and not portugues():                                   # fora do pt-BR: data ISO
        return m.group(0)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else str(iso)


def fmt_data_hora(iso: str) -> str:
    m = RE_DATA_HORA.match(iso)
    if not m:
        return iso
    ano, mes, dia, hh, mm, tz = m.groups()
    fuso = f" (UTC{'+00:00' if tz == 'Z' else tz})" if tz else ""
    if not portugues():
        return f"{ano}-{mes}-{dia} {hh}:{mm}{fuso}"
    return f"{dia}/{mes}/{ano} {hh}:{mm}{fuso}"


def _url_segura(url) -> str | None:
    """Só http/https viram link (nada de `javascript:`); devolve a url ou None."""
    if not url:
        return None
    partes = urlsplit(url.strip())
    return url.strip() if partes.scheme in ("http", "https") and partes.netloc else None


def _link(url, texto: str) -> str:
    seguro = _url_segura(url)
    if seguro is None:
        return e(texto)
    return f'<a href="{e(seguro)}" rel="noopener noreferrer" target="_blank">{e(texto)}</a>'


# ---------------------------------------------------------------- seções de texto (aceite, alertas, fontes...)

ROTULO_TIPO_PECA = {"placa_mae": "Placa-mãe", "controladora": "Controladora", "fonte": "Fonte", "fan": "Fan", "bomba": "Bomba",
                    "cooler_ar": "Cooler a ar", "botao": "Botão", "gabinete": "Gabinete", "placa_video": "Placa de vídeo",
                    "radiador": "Radiador", "outro": "Outro"}
FONTE_PROGRAMA = "elaborado pelo programa a partir das fontes listadas em Referências."


def _fonte_programa() -> str:
    return tr(FONTE_PROGRAMA)


def _faixa(estado: str) -> str:
    if estado == aceite_mod.ESTADO_AUSENTE:
        return ('<section class="faixa faixa-pendente" role="alert" aria-label="' + tr("Mapa sem aceite") + '">\n<strong>'
                + tr("NÃO CONFERIDO") + '</strong>\n'
                "<p>" + tr("Este mapa ainda não foi conferido pelo responsável. Não ligue o PC com base nele antes de conferir "
                           "cada item com as peças e com os manuais.") + "</p>\n</section>")
    if estado == aceite_mod.ESTADO_ALTERADO:
        return ('<section class="faixa faixa-erro" role="alert" aria-label="' + tr("Dados alterados") + '">\n<strong>'
                + tr("DADOS ALTERADOS APÓS O ACEITE") + '</strong>\n'
                "<p>" + tr("O código de verificação deste mapa não bate com o do termo de conferência. Algum dado mudou depois da "
                           "conferência. Não use este mapa: confira o que mudou e refaça o aceite.") + "</p>\n</section>")
    return ""


def _termo(build: dict, estado: str, fontes: dict) -> str:
    """Termo de conferência: no lugar da folha de aprovação (pré-textual, logo depois da folha de rosto)."""
    if estado == aceite_mod.ESTADO_AUSENTE:
        return ""
    a = build["aceite"]
    if estado == aceite_mod.ESTADO_ALTERADO:
        quando = tr("Termo registrado (os dados deste relatório NÃO são mais os que foram conferidos)")
    else:
        quando = tr("Dados confirmados por {resp} em {data}", resp=a['responsavel'], data=fmt_data(a['data_hora'][:10]))

    def item_fonte(sid: str) -> str:
        s = fontes.get(sid)
        if s is None:
            return f"<li><code>{e(sid)}</code></li>"
        extra = tr(" (confirmado em {data})", data=fmt_data(s['confirmado_em'])) if s.get("confirmado_em") else ""
        return f'<li><a class="cod" href="#ref-{e(sid)}"><code>{e(sid)}</code></a>: {_link(s.get("url"), s["descricao"])}{e(extra)}</li>'

    def lista(itens, vazio: str, cls: str = "plain") -> str:
        return f'<ul class="{cls}">' + "".join(itens) + "</ul>" if itens else f'<p class="vazio">{e(vazio)}</p>'

    paragrafos = "".join(f"<p>{e(l)}</p>" for l in a["texto_termo"].split("\n") if l.strip())
    nv = a["itens_nao_verificados"]
    return (
        '<section class="pre termo" id="termo" aria-labelledby="h-termo">\n'
        + f'<h2 class="centro" id="h-termo">{tr("Termo de conferência")}</h2>\n<p class="sub centro-t">{e(quando)}.</p>\n'
        + '<table class="ident"><tbody>'
        + f"<tr><th scope=\"row\">{tr('Responsável')}</th><td>{e(a['responsavel'])}</td></tr>"
        + f"<tr><th scope=\"row\">{tr('Papel')}</th><td>{e(aceite_mod.ROTULO_PAPEL[a['papel']])}</td></tr>"
        + f"<tr><th scope=\"row\">{tr('Data e hora')}</th><td>{e(fmt_data_hora(a['data_hora']))}</td></tr>"
        + f"<tr><th scope=\"row\">{tr('Código de verificação (SHA-256)')}</th><td><code>{e(a['sha256'])}</code></td></tr>"
        + "</tbody></table>\n"
        + f'<div class="texto-termo">{paragrafos}</div>\n' + "<h3>" + tr("Itens confirmados com fonte") + "</h3>\n"
        + lista([item_fonte(s) for s in a["itens_confirmados"]], tr("Nenhuma fonte foi confirmada item a item."), "plain fontes-termo")
        + "\n<h3>" + tr("Itens corrigidos pelo responsável") + "</h3>\n"
        + lista([f"<li><code>{e(s)}</code></li>" for s in a["itens_corrigidos"]], tr("Nenhum item corrigido."))
        + "\n<h3>" + tr("Itens não verificados ({n})", n=len(nv)) + "</h3>\n<p class=\"sub\">" + tr("Sem fonte: confira com as peças e os manuais.") + "</p>\n"
        + lista([f"<li><code>{e(s)}</code></li>" for s in nv], tr("Nenhum."), "plain colunas") + "\n</section>"
    )


def _st(cls: str, rotulo: str) -> str:
    return f'<span class="st {cls}">{e(rotulo)}</span>'


def _secao_alertas(dados: dict, num) -> str:
    if not dados["alertas"]:
        return '<p class="vazio">' + tr("Nenhum alerta.") + '</p>'
    linhas = [f'<tr class="a-{CLASSE_SEVERIDADE[a["severidade"]]}"><td data-label="{tr("Severidade")}">{_st(CLASSE_SEVERIDADE[a["severidade"]], tr(a["severidade"]))}</td>'
              f'<td data-label="{tr("Código")}"><code>{e(a["codigo"])}</code></td><td data-label="{tr("Descrição")}">{e(a["mensagem"])}</td>'
              f'<td data-label="{tr("Refere-se a")}">{e(", ".join(a["refs"]))}</td></tr>' for a in dados["alertas"]]
    return ('<p>' + tr("ERRO impede ligar o PC; AVISO pede atenção antes de ligar; INDETERMINADO quer dizer que falta dado para concluir "
                       "e nunca deve ser lido como aprovado.") + '</p>\n'
            + abnt.quadro(num, tr("Alertas da verificação automática"), [tr("Severidade"), tr("Código"), tr("Descrição"), tr("Refere-se a")], linhas, _fonte_programa()))


def _secao_conferencias(dados: dict, num) -> str:
    """O que o programa cruzou e confirmou em cada ligação (encaixe, tensão, carga), com a base de cada conclusão."""
    if not dados["conferencias"]:
        return ""
    cls = {"atende": "ok", "erro": "erro", "aviso": "warn", "indeterminado": "info"}
    rot = {"atende": tr("Atende"), "erro": tr("ERRO"), "aviso": tr("Atenção"), "indeterminado": tr("Não dá para saber")}
    linhas = []
    for c in dados["conferencias"]:
        cel = "".join(f'<td data-label="{e(i["item"])}">{_st(cls[i["situacao"]], rot[i["situacao"]])} {e(i["texto"])}</td>'
                      for i in c["itens"])
        linhas.append(f'<tr><td data-label="{tr("Ligação")}"><strong>{e(c["cabo"])}</strong><br><span class="nota">{e(c["de"])} → {e(c["para"])}</span></td>{cel}</tr>')
    ok = dados["resumo"]["conferencias_ok"]
    total = sum(len(c["itens"]) for c in dados["conferencias"])
    return ('<p>' + tr("{ok} de {total} conferências atendem. Cada ligação foi cruzada em três pontos: o conector encaixa, a tensão "
                       "dos dois lados combina e a carga cabe no limite da porta. A base de cada conclusão está ao lado: manual da peça, "
                       "norma do conector ou conta feita com os números das fontes.", ok=ok, total=total) + '</p>\n'
            + abnt.quadro(num, tr("Conferência de encaixe, tensão e carga por ligação"), [tr("Ligação"), tr("Encaixe"), tr("Tensão"), tr("Carga")], linhas,
                          _fonte_programa(), classe="quadro conf"))


def _secao_cadeias(dados: dict, num) -> str:
    if not dados["cadeias"]:
        return '<p class="vazio">' + tr("Nenhuma cadeia.") + '</p>'
    linhas = [f'<tr><td data-label="{tr("Cadeia")}"><code>{e(c["id"])}</code></td>'
              f'<td data-label="{tr("Ordem")}">{e(c["saida_rotulo"])} → {" → ".join(e(r) for r in c["ordem_rotulos"])}</td>'
              f'<td data-label="{tr("Carga somada")}">{e(c.get("resumo", tr("saída não encontrada")))}</td></tr>' for c in dados["cadeias"]]
    return ('<p>' + tr("Peças ligadas em série numa mesma saída somam a carga; a soma é comparada com o limite da saída.") + '</p>\n'
            + abnt.quadro(num, tr("Cadeias de ligação e carga somada"), [tr("Cadeia"), tr("Ordem"), tr("Carga somada")], linhas, _fonte_programa()))


def _secao_sugestoes(lista: list[dict], num) -> str:
    intro = ("<p>" + tr("Sugestões não são erros: são ideias de melhoria geradas por regra fixa. "
                        "Decida com os manuais na mão.") + "</p>\n")
    if not lista:
        return intro + '<p class="vazio">' + tr("Nenhuma sugestão para este mapa.") + '</p>'
    linhas = [f'<tr><td data-label="{tr("Código")}"><code>{e(s["codigo"])}</code></td><td data-label="{tr("Sugestão")}">{e(s["texto"])}</td>'
              f'<td data-label="{tr("Motivo")}">{e(s["motivo"])}</td></tr>' for s in lista]
    return intro + abnt.quadro(num, tr("Sugestões de melhoria"), [tr("Código"), tr("Sugestão"), tr("Motivo")], linhas, _fonte_programa())


def _secao_checklist(itens: list[dict]) -> str:
    blocos = []
    for m in checklist.MOMENTOS:
        do_momento = [i for i in itens if i["momento"] == m]
        if not do_momento:
            continue
        lis = "".join(f'<li><label><input type="checkbox"> <span>{e(i["texto"])}</span></label></li>' for i in do_momento)
        blocos.append(f'<h4>{e(checklist.ROTULO_MOMENTO[m])}</h4>\n<ul class="check">{lis}</ul>')
    return "\n".join(blocos) if blocos else '<p class="vazio">' + tr("Nada a conferir.") + '</p>'


def _secao_nao_verificados(dados: dict) -> str:
    nv = "".join(f"<li><code>{e(n['porta'])}</code> ({e(n['rotulo'])}): {e(', '.join(n['campos']))}</li>" for n in dados["nao_verificados"])
    total = dados["resumo"]["valores_nao_verificados"]
    if not nv:
        return ("<p>" + tr("Nenhum valor ficou sem fonte: tudo o que este mapa usa veio de manual, página oficial ou norma do "
                           "conector (ver Referências).") + "</p>")
    return ("<p>" + tr("Dados não verificados ({total}): estes valores não têm fonte. Confira na peça ou no manual antes de ligar.", total=total) + "</p>\n"
            f'<ul class="plain">{nv}</ul>')


def _secao_componentes(cena: Cena, num) -> str:
    linhas = [f'<tr><td data-label="{tr("Peça")}">{e(nome_maiusculo(c))}</td><td data-label="{tr("Tipo")}">{e(tr(ROTULO_TIPO_PECA.get(c["tipo"], c["tipo"])))}</td>'
              f'<td data-label="{tr("Marca")}">{e(c.get("marca") or "—")}</td><td data-label="{tr("Modelo")}">{e(c.get("modelo") or "—")}</td></tr>'
              for c in cena.build["components"]]
    return abnt.quadro(num, tr("Peças da montagem"), [tr("Peça"), tr("Tipo"), tr("Marca"), tr("Modelo")], linhas, _fonte_programa())


# ---------------------------------------------------------------- seções do layout

VISTAS = (("isometrica", "Montado (vista isométrica)"), ("lateral_esquerda", "Lateral esquerda"),
          ("lateral_direita", "Lateral direita"), ("traseira", "Fundo (traseira)"), ("detalhe", "Detalhe"))
_ORDEM_VISTA = {v: i for i, (v, _) in enumerate(VISTAS)}
_ROTULO_VISTA = dict(VISTAS)
_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
_ASSINATURA = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG", "image/webp": b"RIFF"}


def _figura(num, titulo: str, corpo: str, fonte: str, nota: str = "", cls: str = "") -> str:
    n, anc = num.figura(titulo)
    return (f'<figure class="fig{(" " + cls) if cls else ""}" id="{anc}"><figcaption class="leg">{tr("Figura {n} – {titulo}", n=n, titulo=e(titulo))}</figcaption>\n{corpo}\n'
            f'<p class="fonte-leg">{tr("Fonte: {fonte}", fonte=fonte)}</p>' + (f'<p class="fonte-leg">{tr("Nota: {nota}", nota=nota)}</p>' if nota else "") + "</figure>")


def _secao_fotos(cena: Cena, num) -> str:
    """Fotos oficiais das peças (hoje: gabinete), embutidas no arquivo único. Sem a cópia local, só o link para a foto."""
    import base64
    import hashlib
    from .. import catalog
    itens = []
    faltam = []
    for comp in [c for c in cena.build.get("components", []) if c.get("fotos")]:
        tem = {f.get("vista") for f in comp["fotos"]}
        faltam += [tr("{vista} de {peca}", vista=tr(_ROTULO_VISTA[v]).lower(), peca=nome_curto(comp)) for v, _ in VISTAS[:4] if v not in tem]
        for f in sorted(comp["fotos"], key=lambda f: _ORDEM_VISTA.get(f.get("vista"), 99)):
            fonte = conteudo.citacao(cena, f.get("fonte"))
            img = ""
            arq = f.get("arquivo")
            if arq:
                caminho = catalog.RAIZ / arq
                mime = _MIME.get(caminho.suffix.lower())
                try:
                    bruto = caminho.read_bytes()
                except OSError:
                    bruto = None
                ok = (bruto is not None and mime and bruto.startswith(_ASSINATURA[mime])
                      and (not f.get("sha256") or hashlib.sha256(bruto).hexdigest() == f["sha256"]))
                if ok:
                    img = (f'<img alt="{e(f["legenda"])}" loading="lazy" '
                           f'src="data:{mime};base64,{base64.b64encode(bruto).decode("ascii")}">')
            if not img:
                img = '<p class="sub">' + tr("Foto não incluída neste arquivo: {link}.", link=_link(f["url"], tr("ver a foto no site do fabricante"))) + '</p>'
            titulo = f"{nome_curto(comp)}: {tr(_ROTULO_VISTA.get(f.get('vista'), 'foto')).lower()}"
            itens.append(_figura(num, titulo, img, f"{e(fonte or tr('fabricante'))}.", e(f["legenda"]), "foto"))
    if not itens:
        return ""
    return ('<p>' + tr("Fotos oficiais do produto, para reconhecer na peça as posições do desenho. São do fabricante e servem só "
                       "como referência para esta montagem; não redistribua. Padrão: montado (isométrica), lateral esquerda, lateral "
                       "direita e fundo.") + '</p>\n<div class="fotos">' + "".join(itens) + "</div>"
            + ('<p class="sub">' + tr("Falta a foto: {lista}.", lista=e("; ".join(faltam))) + '</p>' if faltam else ""))


def _secao_decisao(cena: Cena) -> str:
    rad = cena.decisao
    if not rad:
        return ""
    cards = []
    for op in rad.get("opcoes_avaliadas") or []:
        aprovada = op["montagem"] == rad["montagem"]
        tag = {"recomendada": '<span class="tag rec">' + tr("Recomendada") + '</span>', "nao_consta_na_ficha": '<span class="tag no">' + tr("Não consta na ficha") + '</span>',
               "consta_na_ficha": '<span class="tag rec">' + tr("Consta na ficha") + '</span>'}[op["situacao"]]
        if aprovada:
            tag += '<span class="tag ok">' + tr("Aprovada") + '</span>'
        pontos = "".join(f"<li>{e(p)}</li>" for p in op.get("pontos") or [])
        fonte = ""
        cit = conteudo.citacao(cena, op.get("fonte"))
        if op.get("fonte"):
            s = cena.fontes.get(op["fonte"], {})
            fonte = (f'<p class="src">{tr("Fonte: {fonte}", fonte=_link(s.get("url"), cit or op["fonte"]))}'
                     f'{". " + e(op["nota_fonte"]) if op.get("nota_fonte") else ""}</p>')
        cards.append(f'<div class="card{" aprovada" if aprovada else ""}"><h4>{e(op["titulo"])}</h4><p class="tags">{tag}</p>'
                     + (f'<p>{e(op["resumo"])}</p>' if op.get("resumo") else "") + (f"<ul>{pontos}</ul>" if pontos else "") + fonte + "</div>")
    escolhida = next((o["titulo"] for o in rad.get("opcoes_avaliadas") or [] if o["montagem"] == rad["montagem"]), rad["montagem"])
    return ('<p>' + tr("Opção aprovada: {opcao}. Aprovada por {quem} em {data}. ", opcao=f"<strong>{e(escolhida)}</strong>",
                       quem=e(rad["aprovado_por"]), data=e(fmt_data(rad["aprovado_em"])))
            + tr("O mapa mostra só esta opção; as outras estão listadas para registro.") + "</p>\n"
            f'<div class="opts">{"".join(cards)}</div>')


def _papel_folha() -> str:
    """Nome do papel das folhas de desenho para o leitor: A3 (pt-BR, INT) ou Tabloid (US)."""
    nome = regiao.atual().papel.nome_folha
    return {"11in 17in": "Tabloid"}.get(nome, nome)


def _usa_arquitetura(cena: Cena) -> bool:
    """Câmara dupla ou fan na lateral/no piso: a página ganha o CSS, a legenda e as notas dessas peças."""
    return cena.arquitetura == "camara_dupla" or any(f.local in ("lateral", "inferior") and not f.retirado for f in cena.fans)


def _nota_arquitetura(cena: Cena) -> str:
    notas = []
    if cena.arquitetura == "camara_dupla":
        notas.append(tr("Câmara dupla: a fonte fica atrás da bandeja (contorno tracejado, posição aproximada)."))
    if any(f.local == "lateral" and not f.retirado for f in cena.fans):
        notas.append(tr("Fans da lateral: círculos de contorno vistos de frente (⊗ ar entrando, ⊙ ar saindo), posição aproximada."))
    return " ".join(notas)


def _legenda(cena: Cena | None = None) -> str:
    itens = [("pwm", "Motor de fan (PWM)"), ("dc", "Motor de 3 pinos (fan ou bomba)"), ("argb", "LED ARGB (3 pinos)"), ("rgb", "LED RGB (4 pinos)"), ("molex", "Molex da fonte"),
             ("pwr", "Energia da fonte (24 pinos, CPU, PCIe)"), ("fp", "Painel frontal"), ("behind", "Por trás da bandeja"),
             ("in", "Entrada de ar frio"), ("out", "Saída de ar quente"), ("free", "Livre"), ("danger", "Porta RGB: não ligue ARGB")]
    extra = ""
    if cena is not None and any(f.local == "lateral" and not f.retirado for f in cena.fans):
        extra = ('<li><span class="sw-sim entra">⊗</span>' + tr("Ar entrando (fan da lateral, visto de frente)") + '</li>'
                 '<li><span class="sw-sim sai">⊙</span>' + tr("Ar saindo (fan da lateral, visto de frente)") + '</li>')
    return ('<p>' + tr("As cores dos cabos e os símbolos abaixo valem para todas as figuras e para as folhas {papel}. O número de cada cabo "
                       "é o mesmo nos desenhos, nos quadros e nas folhas.", papel=_papel_folha()) + '</p>\n'
            '<ul class="legend">' + "".join(f'<li><span class="sw {c}"></span>{e(tr(t))}</li>' for c, t in itens) + extra + "</ul>")


def _tabela_ligacao(cena: Cena, dados: dict, num) -> str:
    linhas = []
    for it in cena.itens:
        if it.tipo == "solto":
            continue
        notas = " ".join(c["nota"] for c in it.conexoes if c.get("nota"))
        sit = "livre" if it.tipo == "livre" else it.status
        rot_sit = tr({"feito": "feito", "planejada": "a ligar", "pendente": "pendente", "livre": "livre", "intencionalmente_desconectado": "solto de propósito"}.get(sit, sit))
        linhas.append("<tr>"
                      f'<td class="num" data-label="#"><span class="n {e(it.classe)}">{e(it.n)}</span></td>'
                      f'<td data-label="{tr("Cabo")}">{e(it.cabo)}</td><td data-label="{tr("Sai de")}">{e(it.de)}</td><td data-label="{tr("Vai para")}">{e(it.para)}</td>'
                      f'<td data-label="{tr("Situação")}">{_st(CLASSE_SITUACAO.get(sit, "info"), rot_sit)}</td>'
                      f'<td data-label="{tr("Nota")}">{e(notas)}</td></tr>')
    for it in cena.itens:
        if it.tipo == "solto":
            cx = it.conexoes[0]
            linhas.append(f'<tr><td class="num" data-label="#"><span class="n outro">{e(it.n)}</span></td><td data-label="{tr("Cabo")}">{e(cx["cabo"])}</td>'
                          f'<td data-label="{tr("Sai de")}">{e(tr_dado(cena.comps[cx["origem"]["componente"]].get("nome") or cx["origem"]["componente"]))}</td>'
                          f'<td data-label="{tr("Vai para")}">{tr("— (solto de propósito)")}</td><td data-label="{tr("Situação")}"><span class="st info">{tr("solto de propósito")}</span></td>'
                          f'<td data-label="{tr("Nota")}">{e(cx.get("nota", ""))}</td></tr>')
    livres = "".join(f"<li><code>{e(p['porta'])}</code> ({e(p['rotulo'])})</li>" for p in dados["portas_livres"])
    livres_html = f'<h4>{tr("Portas livres")}</h4>\n<ul class="plain">{livres}</ul>' if livres else '<p class="vazio">' + tr("Nenhuma porta livre.") + '</p>'
    encaixes = ""
    if cena.encaixes:
        itens = "".join("<li>" + tr("{peca}: {marca} {modelo} no {slot} (encaixe no slot, sem cabo).", peca=e(conteudo.nome_curto(cena.comps[x.comp])),
                                    marca=e(cena.comps[x.comp]['marca']), modelo=e(cena.comps[x.comp]['modelo']), slot=e(tr_dado(cena.portas[x.slot]['nome'])))
                        + "</li>" for x in cena.encaixes)
        encaixes = f'<h4>{tr("Encaixes sem cabo")}</h4>\n<ul class="plain">{itens}</ul>'
    return (abnt.quadro(num, tr("Ligação ponto a ponto"), ["#", tr("Cabo"), tr("Sai de"), tr("Vai para"), tr("Situação"), tr("Nota")], linhas, _fonte_programa(),
                        tr("Sai de é o plugue do cabo; vai para é a porta que o recebe. O número é o mesmo dos desenhos e das folhas."),
                        classe="quadro ligacao")
            + "\n" + encaixes + livres_html)


def _tabela_verificacoes(cena: Cena, num) -> str:
    verifs = conteudo.verificacoes_tabela(cena)
    if not verifs:
        return ""
    cls = {"atende": "ok", "erro": "erro", "aviso": "warn", "indeterminado": "info"}
    linhas = [f'<tr><td data-label="{tr("Item")}">{e(v["titulo"])}</td><td data-label="{tr("Exigência")}">{e(v["exigencia"])}</td>'
              f'<td data-label="{tr("Esta montagem")}">{e(v["medida"])}</td>'
              f'<td data-label="{tr("Situação")}">{_st(cls[v["situacao"]], v["rotulo"])} {e(v["resultado"])}</td></tr>' for v in verifs]
    return abnt.quadro(num, tr("Verificações de compatibilidade"), [tr("Item"), tr("Exigência"), tr("Esta montagem"), tr("Situação")], linhas, _fonte_programa(),
                       tr('cada número vem com a fonte. Falta de dado nunca vira "atende": vira "não dá para saber".'))


def _avisos_desenho(cena: Cena, extras: list[str]) -> str:
    itens = [f"<li><code>{e(a['codigo'])}</code> {e(a['mensagem'])}</li>" for a in cena.avisos] + [f"<li>{e(x)}</li>" for x in extras]
    if not itens:
        return ""
    return f'<ul class="plain">{"".join(itens)}</ul>'


# ---------------------------------------------------------------- folhas

def _dados_legenda(cena: Cena, build: dict, estado: str) -> dict:
    partes = [c["modelo"] for tipo in ("placa_mae", "gabinete", "radiador") for c in cena.build["components"] if c["tipo"] == tipo][:3]
    if estado == aceite_mod.ESTADO_AUSENTE:
        resp, data = tr("sem aceite (NÃO CONFERIDO)"), fmt_data(build["build"]["data"])
    else:
        a = build["aceite"]
        resp = tr("{resp} ({papel}) · aceite {data}", resp=a['responsavel'], papel=aceite_mod.ROTULO_PAPEL[a['papel']], data=fmt_data(a['data_hora'][:10]))
        data = fmt_data(a["data_hora"][:10])
        if estado == aceite_mod.ESTADO_ALTERADO:
            resp += tr(" · DADOS ALTERADOS")
    return {"montagem": " + ".join(partes) or build["build"]["nome"], "responsavel": resp, "data": data, "total": 1,
            "nota": tr("Medidas das peças pelos fabricantes; posições internas aproximadas. Confira com os manuais antes de ligar o PC.")}


def _cota_gabinete(cena: Cena, esc: float, geo) -> str:
    rad = cena.decisao
    op = ""
    if rad:
        o = next((x for x in rad.get("opcoes_avaliadas") or [] if x["montagem"] == rad["montagem"]), None)
        m = re.match(r"^([A-Za-z0-9]+)\.\s*(.*)$", (o or {}).get("titulo", ""))
        op = (tr(" · opção {letra} ({titulo})", letra=m.group(1), titulo=m.group(2)[:1].lower() + m.group(2)[1:]) if m
              else tr(" · radiador: {montagem}", montagem=rad['montagem']))
    aprox = "" if geo.caixa_conhecida else tr(" · gabinete sem medida: tamanho mínimo, tracejado")
    arq = ""
    if cena.arquitetura == "camara_dupla":
        arq += tr(" · câmara dupla: fonte atrás da bandeja (aproximada)")
    if any(f.local == "lateral" and not f.retirado for f in cena.fans):
        arq += tr(" · fan da lateral: ⊗ ar entra, ⊙ ar sai")
    return tr("Escala {escala}{op} · tracejado = cabo por trás da bandeja, ou peça sem medida oficial{aprox}{arq}",
              escala=folhas.rotulo_escala(esc), op=op, aprox=aprox, arq=arq)


def _elementos_notas(blocos) -> list[dict]:
    out = []
    for titulo, itens in blocos:
        out.append({"k": "h3", "txt": titulo})
        for i, t in enumerate(itens):
            out.append({"k": "li", "txt": t, "fim_lista": i == len(itens) - 1})
    return out


def _montar_folhas(cena: Cena, build: dict, estado: str, desenhos: dict, vb: tuple, k: float, esc: float, geo,
                   placa_info, svg_placa: str, linhas_tab: dict, passos_txt: list[str], tabela_geral: list[tuple]) -> tuple[str, int]:
    dados = _dados_legenda(cena, build, estado)
    titulos = [tr("Vista lateral · ") + tr(t) for _, _, t in CAMADAS]
    titulo_placa = tr("Placa-mãe {marca} {modelo} · onde encaixar cada cabo", marca=cena.placa['marca'], modelo=cena.placa['modelo']) if cena.placa else ""
    longest = max(titulos + [titulo_placa, titulos[0] + tr(" (continuação)")], key=len)
    h_leg = folhas.altura_legenda(dict(dados, titulo=longest, escala="1:2", formato=folhas.formato_folha(), folha="10/10"))
    y_max = folhas.H_UTIL - h_leg - 1.0
    bases, linhas = [], []
    w_mm, h_mm = vb[2] * esc, vb[3] * esc
    left = (folhas.W_UTIL + 1 - w_mm) / 2
    for i, (camada, _suf, titulo) in enumerate(CAMADAS, 1):
        conteudo_svg, _vb, _info = desenhos[camada].renderizar(f"f{i}.")
        svg = (f'<svg class="desenho" data-id="folha{i}-desenho" style="left:{left:.1f}mm;top:2mm;width:{w_mm:.1f}mm;height:{h_mm:.1f}mm;--k:{k:g}" '
               f'viewBox="{vb[0]} {vb[1]} {vb[2]} {vb[3]}">{conteudo_svg}</svg>')
        cota_txt = _cota_gabinete(cena, esc, geo)
        cota_w = min(folhas.W_UTIL - 8, max(w_mm, 150.0))
        cota_h = len(folhas.quebrar(cota_txt, cota_w, 3.0)) * 3.0 * 1.3 + 1.0
        cota = (f'<div class="cota-escala" style="left:{left:.1f}mm;top:{2 + h_mm + 3:.1f}mm;width:{cota_w:.1f}mm"'
                f'{marca("texto", f"f{i}.cota")}>{e(cota_txt)}</div>')
        base = folhas.Folha(titulos[i - 1], folhas.rotulo_escala(esc), svg, cota, y_ini=2 + h_mm + 3 + cota_h + 3.0)
        bases.append(base)
        rows = [{"k": "row", "cels": [str(n), cabo, para], "classe": cls} for n, cls, cabo, _de, para in linhas_tab[camada]]
        notas = _elementos_notas(conteudo.notas(cena, camada))
        util = folhas.W_UTIL - 7                  # largura útil das colunas: 254 mm no A3
        w_notas = (util - 6) / 2                  # 124 no A3
        w_tab = util - w_notas - 4                # 126 no A3; notas em x = 4 + 126 + 4 = 134
        linhas.append([[folhas.Coluna("tabela", 4.0, w_tab, rows), folhas.Coluna("notas", 4.0 + w_tab + 4.0, w_notas, notas)]])
    if cena.placa is not None:
        n = len(CAMADAS) + 1
        pe = placa_info
        H_p = pe["H"]
        pw, ph, conh = cena.placa_dims
        d = cena.placa.get("dimensoes_mm") or {}
        il = cena.placa.get("ilustracao") or {}
        if pe["arte"]:
            cota_txt = tr("Placa {w} × {h} mm ({fonte_med}) desenhada em {escala} · desenho do fabricante ({fonte_arte})",
                          w=conteudo.fmt_mm(pw), h=conteudo.fmt_mm(ph), fonte_med=conteudo.citacao(cena, d.get('fonte')),
                          escala=folhas.rotulo_escala(pe['esc']), fonte_arte=conteudo.citacao(cena, il.get('fonte')))
        elif conh:
            cota_txt = tr("Placa {w} × {h} mm ({fonte_med}) desenhada em {escala} · placa esquemática: sem desenho do fabricante, posições dos conectores aproximadas",
                          w=conteudo.fmt_mm(pw), h=conteudo.fmt_mm(ph), fonte_med=conteudo.citacao(cena, d.get('fonte')), escala=folhas.rotulo_escala(pe['esc']))
        else:
            cota_txt = tr("Placa esquemática, medida não informada (tracejada), desenhada em {escala} · posições dos conectores aproximadas",
                          escala=folhas.rotulo_escala(pe['esc']))
        util = folhas.W_UTIL - 7                  # 254 mm no A3
        cota_h = len(folhas.quebrar(cota_txt, util, 3.0)) * 3.0 * 1.3 + 1.0
        cota = (f'<div class="cota-escala" style="left:4.0mm;top:{3 + H_p + 2:.1f}mm;width:{util:.1f}mm;text-align:center"{marca("texto", "f3.cota")}>{e(cota_txt)}</div>')
        base = folhas.Folha(titulo_placa, folhas.rotulo_escala(pe["esc"]), svg_placa, cota, y_ini=3 + H_p + 2 + cota_h + 3.0)
        bases.append(base)
        passos_el = [{"k": "h3", "txt": tr("Passo a passo da montagem") + conteudo._opcao_letra(cena)}] + [
            {"k": "li", "txt": t, "fim_lista": i == len(passos_txt) - 1} for i, t in enumerate(passos_txt)]
        tab = [{"k": "h3", "txt": tr("Ligação ponto a ponto")}] + [{"k": "row", "cels": [str(n_), cabo, de, para], "classe": cls} for n_, cls, cabo, de, para in tabela_geral]
        util = folhas.W_UTIL - 7
        linhas.append([[folhas.Coluna("passos", 4.0, util, passos_el)], [folhas.Coluna("tabela_compacta", 4.0, util, tab)]])
    pag = folhas.paginar(bases, linhas, y_max)
    dados["total"] = len(pag)
    html = "\n".join(folhas.html_folha(f, i, dados) for i, f in enumerate(pag, 1))
    return html, len(pag)


# ---------------------------------------------------------------- página

class Resultado:
    def __init__(self, html: str, info: dict):
        self.html, self.info = html, info


def gerar(build: dict) -> str:
    """HTML completo (str) de um build válido. Mesmo build, mesmos bytes."""
    return gerar_com_info(build).html


def desenhos_com_defeito(defeitos) -> set:
    """Quais desenhos ('energia', 'led', 'placa') têm elemento citado nos defeitos do verificador (pelo prefixo do data-id)."""
    prefixos = {"energia": ("t.e.", "f1.", "tela-gab-energia", "folha1-"), "led": ("t.l.", "f2.", "tela-gab-led", "folha2-"),
                "placa": ("t.placa.", "f3.")}
    achados = set()
    for d in defeitos:
        for ident in d.ids:
            for nome, pref in prefixos.items():
                if ident.startswith(pref):
                    achados.add(nome)
    return achados


def gerar_com_info(build: dict, verificar_final: bool = True, forcar_seguro=()) -> Resultado:
    """`forcar_seguro`: nomes de desenhos ('energia', 'led', 'placa') que saem direto no formato de segurança."""
    forcar_seguro = set(forcar_seguro)
    build = canonicalizar(build)
    dados = report.montar_dados(build)
    estado = aceite_mod.estado(build)
    fontes = {s["id"]: s for s in build["sources"]}
    cena = Cena(build)

    # --- placa (primeiro: ela define a escala e as posições esquemáticas que a vista lateral usa)
    cham = conteudo.chamadas(cena)
    if cena.placa is not None:
        placa.preparar(cena, len(cham))
        cena.conferir_posicoes()
    else:
        cena.placa_dims, cena.placa_esc = (244.0, 244.0, False), 0.5
    arte = placa.carregar_arte(cena)
    svg_placa, placa_info, svg_placa_tela = "", {"formato": "nenhuma"}, ""
    if cena.placa is not None:
        svg_placa, placa_info = placa.gerar_verificado(cena, cham, "f3.", tela=False, forcar_seguro="placa" in forcar_seguro)
        svg_placa_tela, _ = placa.desenhar(cena, cham, "t.placa.", tela=True, forcar_seguro=placa_info["formato"] == "seguro")

    # --- vista lateral por camada (escala da folha escolhida pelo tamanho do desenho)
    geo = gabinete.montar_geo(cena, arte)
    desenhos = {c: gabinete.Desenho(cena, geo, c, 1.0, c in forcar_seguro) for c, _, _ in CAMADAS}
    vb = _unir([d.renderizar("x.")[1] for d in desenhos.values()])
    dados_leg = _dados_legenda(cena, build, estado)
    h_leg = folhas.altura_legenda(dict(dados_leg, titulo=tr("Vista lateral · ") + tr(CAMADAS[1][2]) + tr(" (continuação)"), escala="1:2", formato=folhas.formato_folha(), folha="10/10"))
    esc = folhas.escolher_escala(vb[2], vb[3], folhas.W_UTIL - 3, folhas.H_UTIL - h_leg - 75)
    k = 0.5 / esc if esc < 0.5 else 1.0
    if k != 1.0:
        geo = gabinete.montar_geo(cena, arte, k)
        desenhos = {c: gabinete.Desenho(cena, geo, c, k, c in forcar_seguro) for c, _, _ in CAMADAS}
        vb = _unir([d.renderizar("x.")[1] for d in desenhos.values()])
    for cod, msg in geo.avisos:                                   # avisos do desenho (ex.: NAO_CABE) vão para o relatório
        cena.avisar(cod, msg)
    linhas_tab = {c: conteudo.linhas_camada(cena, c) for c, _, _ in CAMADAS}
    tabela_geral = conteudo.linhas_tabela(cena)
    passos_txt = conteudo.passos(cena)

    r = dados["resumo"]
    b = dados["build"]
    num = abnt.Numeracao()
    n_lig = len(build["connections"])
    n_comp = len(build["components"])

    # --- pré-textuais: folha de rosto (identificação + indicadores), faixa, aviso
    if estado == aceite_mod.ESTADO_AUSENTE:
        situacao = tr("Não conferido (sem termo de aceite)")
    elif estado == aceite_mod.ESTADO_ALTERADO:
        situacao = tr("Dados alterados após o aceite: refazer a conferência")
    else:
        a_ = build["aceite"]
        situacao = tr("Conferido por {resp} ({papel}) em {data}", resp=a_['responsavel'], papel=aceite_mod.ROTULO_PAPEL[a_['papel']],
                      data=fmt_data(a_['data_hora'][:10]))
    ind = [("ok", r["conferencias_ok"], tr("conferências atendem")), ("erro" if r["erros"] else "neutro", r["erros"], tr("ERRO")),
           ("warn" if r["avisos"] else "neutro", r["avisos"], tr("AVISO")), ("info" if r["indeterminados"] else "neutro", r["indeterminados"], tr("INDETERMINADO")),
           ("info" if r["valores_nao_verificados"] else "neutro", r["valores_nao_verificados"], tr("valores não verificados"))]
    sintetico = ""
    if dados["dado_sintetico"]:
        sintetico = ('<p><strong>DADO_SINTETICO:</strong> ' + tr("este mapa usa dados de teste sintético. Os números não são de nenhuma "
                                                                 "peça real: não use para ligar um PC.") + "</p>")
    rosto = (
        '<header class="rosto" id="rosto">\n'
        '<div class="rosto-topo"><span>' + tr("Relatório técnico") + '</span><span>' + tr("Mapa de fiação interna do computador") + '</span></div>\n'
        "<h1>" + tr("Mapa de fiação {nome}", nome=e(b['nome'])) + "</h1>\n"
        '<p class="subtit">' + tr("Ligação dos cabos internos: posição de cada conector, ordem de montagem e conferência elétrica") + '</p>\n'
        '<table class="ident"><tbody>'
        f'<tr><th scope="row">{tr("Documento")}</th><td><code>{e(b["id"])}</code></td><th scope="row">{tr("Data")}</th><td>{e(fmt_data(b["data"]))}</td></tr>'
        f'<tr><th scope="row">{tr("Situação")}</th><td colspan="3">{e(situacao)}</td></tr>'
        f'<tr><th scope="row">{tr("Escopo")}</th><td colspan="3">{tr("{n_comp} peças, {n_lig} ligações", n_comp=n_comp, n_lig=n_lig)}</td></tr>'
        "</tbody></table>\n"
        '<table class="ind" aria-label="' + tr("Resultado da verificação automática") + '"><tbody><tr>'
        + "".join(f'<td class="i-{c}"><b>{v}</b> {e(t)}</td>' for c, v, t in ind) + "</tr></tbody></table>\n"
        '<div class="acoes"><button class="botao-imprimir" type="button" onclick="window.print()">' + tr("Imprimir ou salvar em PDF") + '</button></div>\n'
        "</header>"
    )
    aviso = ('<section class="aviso-seg" aria-label="' + tr("Aviso de segurança") + '">\n<h2>' + tr("Aviso de segurança") + '</h2>\n'
             f"<p><strong>{e(tr(report.AVISO_FIXO))}</strong></p>\n{sintetico}</section>")

    # --- resumo (NBR 6028: um parágrafo, palavras-chave no fim)
    pecas_chave = [f"{c['marca']} {c['modelo']}" for tipo in ("placa_mae", "gabinete") for c in build["components"] if c["tipo"] == tipo][:2]
    if estado == aceite_mod.ESTADO_VALIDO:
        frase_aceite = tr("Os dados foram conferidos pelo responsável em {data}.", data=fmt_data(build['aceite']['data_hora'][:10]))
    elif estado == aceite_mod.ESTADO_ALTERADO:
        frase_aceite = tr("Os dados mudaram depois do termo de conferência: o mapa precisa ser conferido de novo.")
    else:
        frase_aceite = tr("O mapa ainda não tem termo de conferência do responsável.")
    total_conf = sum(len(c["itens"]) for c in dados["conferencias"])
    resumo = (
        '<section class="pre resumo" id="resumo" aria-labelledby="h-resumo"><h2 class="centro" id="h-resumo">' + tr("Resumo") + '</h2>\n'
        "<p>" + tr("Este relatório apresenta o mapa de fiação interna da montagem {nome}, com {n_lig} ligações entre {n_comp} peças: "
                   "onde fica cada conector, por onde passa cada cabo, a ordem de montagem e a conferência elétrica de cada ligação. "
                   "O programa cruzou os dados das peças com os manuais dos fabricantes e com as normas dos conectores: {ok} de "
                   "{total} conferências atendem. A verificação automática registrou {erros} erro(s), {avisos} aviso(s) e "
                   "{indet} item(ns) indeterminado(s); {nv} valor(es) seguem sem fonte. {frase}",
                   nome=e(b['nome']), n_lig=n_lig, n_comp=n_comp, ok=r['conferencias_ok'], total=total_conf, erros=r['erros'],
                   avisos=r['avisos'], indet=r['indeterminados'], nv=r['valores_nao_verificados'], frase=e(frase_aceite)) + "</p>\n"
        '<p class="chaves"><strong>' + tr("Palavras-chave:") + '</strong> ' + tr("mapa de fiação; montagem de computador")
        + "".join(f"; {e(p)}" for p in pecas_chave) + ".</p></section>"
    )

    # --- 1 Introdução
    obs = f"<p>{e(b['observacoes'])}</p>" if b.get("observacoes") else ""
    s_intro = abnt.Secao("introducao", tr("Introdução"),
                         "<p>" + tr("O objetivo deste relatório é guiar a ligação dos cabos internos do computador descrito abaixo e registrar a "
                                    "conferência de cada ligação. Os números elétricos vêm dos manuais e das páginas oficiais dos fabricantes, ou da "
                                    "norma do conector; cada um cita a sua fonte, listada em Referências. As posições internas são aproximadas: "
                                    "confira na peça antes de ligar.") + "</p>",
                         [("componentes", tr("Peças da montagem"), _secao_componentes(cena, num)),
                          ("observacoes", tr("Observações do montador"), obs)])

    # --- 2 Decisões e compatibilidade
    s_dec = abnt.Secao("compatibilidade", tr("Decisões de montagem e compatibilidade"), "",
                       [("decisao", tr("Decisão de montagem: onde vai o radiador"), _secao_decisao(cena)),
                        ("verificacoes", tr("Verificações de compatibilidade"), _tabela_verificacoes(cena, num)),
                        ("fotos", tr("Como fica montado: fotos do fabricante"), _secao_fotos(cena, num))])

    # --- 3 Mapa de ligação: figuras da vista lateral e da placa
    figuras = []
    formatos = {}
    fonte_fig = tr("elaborado pelo programa com as medidas dos fabricantes (ver Referências).")
    for camada, suf, titulo in CAMADAS:
        conteudo_svg, _vb, info = desenhos[camada].renderizar(f"t.{suf}.")
        formatos[f"gabinete.{camada}"] = {"formato": info["formato"], "arranjo": info["arranjo"], "tentativas": info["tentativas"],
                                          "cabos": info["cabos"], "cruzamentos_com_salto": info["sobra"]}
        titulo = tr(titulo)
        nota = (((tr("Fonte de energia, motores dos fans e bomba e cabos de energia da fonte. ") if cena.bombas
                  else tr("Fonte de energia, motores dos fans e cabos de energia da fonte. "))
                 if camada == "energia" else tr("Vermelho = conectores RGB onde ARGB não pode ir; verde tracejado = porta livre. "))
                + tr("Peças em escala real; posições internas aproximadas. Tracejado = por trás da bandeja, ou peça sem medida oficial.")
                + (" " + _nota_arquitetura(cena) if _usa_arquitetura(cena) else ""))
        corpo_fig = ('<p class="hint">' + tr("Arraste para o lado para ver o desenho inteiro.") + '</p><div class="scroll">'
                     f'<svg class="gab-svg" data-id="tela-gab-{camada}" viewBox="{vb[0]} {vb[1]} {vb[2]} {vb[3]}" style="--k:{k:g}" role="img" '
                     f'aria-label="{tr("Gabinete pela lateral, {vista}", vista=e(titulo.lower()))}">{conteudo_svg}</svg></div>')
        figuras.append(_figura(num, tr("Gabinete pela lateral: {vista}", vista=titulo[:1].lower() + titulo[1:]), corpo_fig, fonte_fig, e(nota), f"view v-{suf}"))
    formatos["placa"] = {k_: v for k_, v in placa_info.items() if k_ in ("formato", "esc", "arte", "aprox", "chamadas", "motivo")}
    secao_placa = ""
    if cena.placa is not None:
        d = cena.placa.get("dimensoes_mm") or {}
        il = cena.placa.get("ilustracao") or {}
        fonte_placa = (tr("desenho do manual do fabricante ({fonte_arte}); medida da placa: {fonte_med}.",
                          fonte_arte=e(conteudo.citacao(cena, il.get('fonte'))), fonte_med=e(conteudo.citacao(cena, d.get('fonte'))))
                       if placa_info["arte"] else fonte_fig)
        nota_placa = ("" if placa_info["arte"] else
                      tr("Placa esquemática: o catálogo não tem o desenho desta placa. Os blocos são os conectores usados, em posições aproximadas."))
        secao_placa = _figura(num, tr("Placa-mãe {marca} {modelo}: onde encaixar cada cabo", marca=cena.placa['marca'], modelo=cena.placa['modelo']),
                              '<p class="hint">' + tr("Arraste para o lado para ver o desenho inteiro.") + f'</p><div class="scroll">{svg_placa_tela}</div>',
                              fonte_placa, e(nota_placa), "placa-fig")
    s_mapa = abnt.Secao("mapa", tr("Mapa de ligação"), "",
                        [("convencoes", tr("Convenções do desenho"), _legenda(cena)),
                         ("vista", tr("Gabinete pela lateral: por onde passa cada cabo"), "\n".join(figuras)),
                         ("placa", tr("Placa-mãe ampliada: onde encaixar cada cabo"), secao_placa),
                         ("tabela", tr("Ligação ponto a ponto"), _tabela_ligacao(cena, dados, num))])

    # --- 4 Procedimento
    s_proc = abnt.Secao("procedimento", tr("Procedimento de montagem"), "",
                        [("passos", tr("Passo a passo da montagem") + conteudo._opcao_letra(cena),
                          '<ol class="passos">' + "".join(f"<li>{e(p)}</li>" for p in passos_txt) + "</ol>"),
                         ("checklist", tr("Checklist do primeiro boot"), _secao_checklist(checklist.gerar(build)))])

    folhas_html, n_folhas = _montar_folhas(cena, build, estado, desenhos, vb, k, esc, geo, placa_info, svg_placa, linhas_tab, passos_txt, tabela_geral)
    por_motivo: dict = {}
    for camada, _, _ in CAMADAS:
        for n_, motivo in desenhos[camada].renderizar("y.")[2]["nao_desenhados"]:
            por_motivo.setdefault(motivo, set()).add(n_)
    extras = []
    for motivo in sorted(por_motivo):
        nums = sorted(por_motivo[motivo])
        lista_n = ', '.join(str(n_) for n_ in nums)
        extras.append(tr("Cabo {nums}: não desenhado na vista lateral ({motivo}); está na tabela de ligação.", nums=lista_n, motivo=motivo)
                      if len(nums) == 1 else
                      tr("Cabos {nums}: não desenhados na vista lateral ({motivo}); estão na tabela de ligação.", nums=lista_n, motivo=motivo))
    for camada, _, _ in CAMADAS:
        if formatos[f"gabinete.{camada}"]["formato"] == "seguro":
            extras.append(tr("Vista lateral ({camada}) no formato de segurança: sem traçado dos cabos, só o número junto de cada conector (o arranjo completo teve defeito).",
                             camada=tr(camada)))
    if formatos["placa"]["formato"] == "seguro":
        extras.append(tr("Placa no formato de segurança: sem linhas de chamada, só o número junto de cada conector (o arranjo completo teve defeito)."))

    # --- 5 Verificação elétrica
    s_verif = abnt.Secao("verificacao", tr("Verificação elétrica"), "",
                         [("conferido", tr("O que foi conferido"), _secao_conferencias(dados, num)),
                          ("cadeias", tr("Cadeias e carga"), _secao_cadeias(dados, num)),
                          ("alertas", tr("Alertas"), _secao_alertas(dados, num)),
                          ("avisos-desenho", tr("Avisos do desenho"), _avisos_desenho(cena, extras))])

    # --- 6 Folhas A3
    s_folhas = abnt.Secao("folhas", tr("Folhas para imprimir ({papel})", papel=_papel_folha()),
                          '<p>' + tr('{n} folha(s) {papel} retrato, com margens e legenda da NBR 10068 e escalas da NBR 8196: gabinete em '
                                     '{esc_gab} (as duas camadas) e placa-mãe em {esc_placa} com as chamadas. '
                                     'Na impressão, cada folha sai numa página {papel}; imprima em "tamanho real" (sem ajustar à página).',
                                     n=n_folhas, papel=_papel_folha(), esc_gab=folhas.rotulo_escala(esc),
                                     esc_placa=folhas.rotulo_escala(cena.placa_esc) if cena.placa is not None else "—") + '</p>\n'
                          f'<div class="folhas">{folhas_html}</div>')

    # --- 7 Considerações finais
    if r["erros"]:
        conclusao = tr("Há {n} erro(s) na verificação automática: não ligue o PC antes de resolver o que está em Alertas.", n=r['erros'])
    else:
        conclusao = tr("A verificação automática não encontrou erro.")
    if r["avisos"] or r["indeterminados"]:
        conclusao += tr(" Restam {avisos} aviso(s) e {indet} item(ns) indeterminado(s), detalhados em Alertas: "
                        "resolva ou confirme cada um com o manual antes de ligar.", avisos=r['avisos'], indet=r['indeterminados'])
    conclusao += " " + frase_aceite
    s_final = abnt.Secao("consideracoes", tr("Considerações finais"), f"<p>{e(conclusao)}</p>",
                         [("sugestoes", tr("Sugestões de melhoria"), _secao_sugestoes(sugestoes.gerar(build), num)),
                          ("nao-verificados", tr("Dados ainda sem fonte"), _secao_nao_verificados(dados))])

    texto, entradas = abnt.montar_texto([s_intro, s_dec, s_mapa, s_proc, s_verif, s_folhas, s_final])
    entradas.append(("", tr("Referências"), "fontes", 1))
    pre = [rosto, _faixa(estado), aviso, _termo(build, estado, fontes), resumo,
           abnt.lista_html("lista-figuras", tr("Lista de figuras"), tr("Figura"), num.figuras),
           abnt.lista_html("lista-quadros", tr("Lista de quadros"), tr("Quadro"), num.quadros),
           abnt.sumario_html(entradas)]
    corpo = pre + [texto, abnt.referencias_html(dados["fontes"]),
                   '<footer>' + tr("Gerado pelo assistente de fiação. O programa não substitui os manuais: confira antes de ligar.") + '</footer>']
    html = ('<!DOCTYPE html>\n<html lang="' + idioma() + '">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="color-scheme" content="light dark">\n'
            "<title>" + tr("Mapa de fiação {nome}", nome=e(b['nome'])) + f"</title>\n<style>\n{estilos.css(_usa_arquitetura(cena))}\n</style>\n</head>\n<body>\n"
            + estilos.defs(arte.corpo if arte else "") + "\n<main>\n" + "\n".join(x for x in corpo if x) + "\n</main>\n</body>\n</html>\n")
    defeitos = [str(d) for d in V.geometria_rapida(html)] if verificar_final else []
    info = {"formatos": formatos, "avisos": [dict(a) for a in cena.avisos] + [{"codigo": "DESENHO", "mensagem": x, "refs": []} for x in extras],
            "folhas": n_folhas, "escala_gabinete": folhas.rotulo_escala(esc), "defeitos": defeitos,
            "formato_de_seguranca": any(v["formato"] == "seguro" for v in formatos.values())}
    return Resultado(html, info)


def _unir(vbs: list[tuple]) -> tuple:
    x0 = min(v[0] for v in vbs)
    y0 = min(v[1] for v in vbs)
    x1 = max(v[0] + v[2] for v in vbs)
    y1 = max(v[1] + v[3] for v in vbs)
    return (x0, y0, x1 - x0, y1 - y0)


# ---------------------------------------------------------------- geração com garantia (rápido + navegador)

def _verificar_completo(html: str) -> list:
    """Camada rápida + medição no navegador (Edge/Chrome) sobre uma cópia temporária da página."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory(prefix="mapa_", ignore_cleanup_errors=True) as tmp:
        caminho = Path(tmp) / "mapa.html"
        caminho.write_text(html, encoding="utf-8")
        return V.verificar_html(caminho)


def gerar_garantido(build: dict, completo: bool = True) -> Resultado:
    """Gera a página e a confere: camada rápida sempre; se `completo` e houver navegador, a medição real também.

    Defeito -> outro arranjo (já tentado dentro de cada desenho) -> formato de segurança (sem linhas) nos desenhos
    com defeito. `info['verificador']` diz o que rodou; `info['defeitos']` lista o que sobrou (vazio = sem defeitos).
    """
    res = gerar_com_info(build)
    info = res.info
    info["verificador"] = {"rapido": "defeitos" if info["defeitos"] else "ok", "completo": "nao_pedido"}
    if not completo:
        return res
    try:
        defeitos = _verificar_completo(res.html)
    except V.NavegadorIndisponivel as exc:
        info["verificador"]["completo"] = f"nao_rodou: {exc}"
        return res
    except V.MedicaoFalhou as exc:
        info["verificador"]["completo"] = f"nao_rodou: {exc}"
        return res
    if defeitos:
        forcar = desenhos_com_defeito(defeitos)
        if forcar:
            res2 = gerar_com_info(build, forcar_seguro=forcar)
            for nome in forcar:
                chave = "placa" if nome == "placa" else f"gabinete.{nome}"
                if chave in res2.info["formatos"]:
                    res2.info["formatos"][chave]["motivo"] = "a medição no navegador achou defeito no formato completo"
            try:
                defeitos = _verificar_completo(res2.html)
            except (V.NavegadorIndisponivel, V.MedicaoFalhou):
                pass
            res, info = res2, res2.info
            info["verificador"] = {"rapido": "ok", "completo": "ok"}
    info["verificador"]["completo"] = "defeitos" if defeitos else "ok"
    info["defeitos"] = [str(d) for d in defeitos]
    return res
