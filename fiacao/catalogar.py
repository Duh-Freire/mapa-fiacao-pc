"""Grava peças de um build aceito no catálogo local (`python -m fiacao catalogar`).

Só entra no catálogo o que um responsável assinou: o build precisa ter `aceite` com SHA-256 que confere.
A entrada de cada componente leva exatamente o que está no build (portas e valores como estão), sem `id`,
`firmware` nem `catalogo`, e só as fontes citadas pelos `Valor` das portas dele e pelos dados de layout (medidas,
ilustração, montagens, guias). Nenhum valor elétrico novo.

Nada é gravado se qualquer peça der erro (primeiro se planeja tudo, depois se grava).
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata
from pathlib import Path

from . import aceite, catalog
from .i18n import tr
from .util import dumps_estavel, escrever_texto, ler_json

SAIDA_OK = 0
SAIDA_RECUSADO = 1  # sem aceite, conflito, fonte não confirmada...
SAIDA_INVALIDO = 2  # build ou catálogo inválido, id de componente inexistente

CAMPOS_VALOR = ("tensao_v", "corrente_max_a", "consumo_a")
# dados de layout que entram no catálogo (o rótulo curto `nome_curto` é escolha do build, não fato da peça)
CAMPOS_LAYOUT = tuple(c for c in catalog.CAMPOS_LAYOUT if c != "nome_curto")
# tipos de fonte que nunca sustentam um Valor verificado no catálogo
FONTES_RECUSADAS = {
    "referencia_loja": "referência de loja",
    "foto_usuario": "leitura de foto",
    "teste_sintetico": "dado sintético de teste",
}


class ErroCatalogar(Exception):
    """Recusa com mensagem pt-BR; `codigo` é o código de saída."""

    def __init__(self, mensagens, codigo: int = SAIDA_RECUSADO):
        self.mensagens = [mensagens] if isinstance(mensagens, str) else list(mensagens)
        self.codigo = codigo
        super().__init__("\n".join(self.mensagens))


def _slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9.]+", "-", sem_acento.lower()).strip("-.")


def nome_arquivo(marca, modelo, revisao=None) -> str:
    """`marca_modelo[_rev-<revisao>].json`, minúsculo, sem acento, separadores viram '-'."""
    partes = [_slug(marca), _slug(modelo)]
    if catalog.normalizar(revisao):
        partes.append("rev-" + _slug(revisao))
    return "_".join(partes) + ".json"


def _fontes_citadas(portas: list[dict]) -> list[str]:
    ids = {p[campo]["fonte"] for p in portas for campo in CAMPOS_VALOR if p[campo]["fonte"] is not None}
    return sorted(ids)


def _fontes_da_entrada(comp: dict, portas: list[dict]) -> list[str]:
    return sorted(set(_fontes_citadas(portas)) | set(catalog.fontes_do_layout({**comp, "portas": portas})))


def entrada_de_componente(build: dict, comp: dict) -> dict:
    """Entrada de catálogo de um componente do build. Levanta `ErroCatalogar` se não puder entrar."""
    cid = comp["id"]
    if not comp["portas"] and not any(k in comp for k in CAMPOS_LAYOUT):
        raise ErroCatalogar(tr("'{cid}': o componente não tem portas nem dados de layout; não há o que gravar no catálogo.", cid=cid))
    fontes = {s["id"]: s for s in build["sources"]}
    problemas = []
    for p in comp["portas"]:
        for campo in CAMPOS_VALOR:
            v = p[campo]
            if v["status"] != "verificado":
                continue
            f = fontes.get(v["fonte"])
            if f is None:
                problemas.append(tr("'{ref}': a fonte '{fonte}' não existe no build.", ref=f"{cid}.{p['id']}.{campo}", fonte=v['fonte']))
            elif f["tipo"] == "pesquisa_fabricante" and f.get("confirmado_por") != "usuario":
                problemas.append(tr("'{ref}': a fonte '{fonte}' é pesquisa do fabricante que o usuário não confirmou "
                                    "(falta confirmado_por: usuario).", ref=f"{cid}.{p['id']}.{campo}", fonte=f['id']))
            elif f["tipo"] in FONTES_RECUSADAS:
                problemas.append(tr("'{ref}': a fonte '{fonte}' ({tipo}) não pode sustentar valor verificado no catálogo.",
                                    ref=f"{cid}.{p['id']}.{campo}", fonte=f['id'], tipo=tr(FONTES_RECUSADAS[f['tipo']])))
    if problemas:
        raise ErroCatalogar(problemas)
    portas = sorted(copy.deepcopy(comp["portas"]), key=lambda x: x["id"])
    ids_fonte = _fontes_da_entrada(comp, portas)
    faltam = [i for i in ids_fonte if i not in fontes]
    if faltam:
        raise ErroCatalogar([tr("'{cid}': a fonte '{i}' (de um dado de layout) não existe no build.", cid=cid, i=i) for i in faltam])
    for i in ids_fonte:  # medida só entra com fonte que a sustenta (mesma regra dos valores elétricos)
        f = fontes[i]
        if f["tipo"] == "pesquisa_fabricante" and f.get("confirmado_por") != "usuario":
            raise ErroCatalogar(tr("'{cid}': a fonte '{i}' é pesquisa do fabricante que o usuário não confirmou (falta confirmado_por: usuario).", cid=cid, i=i))
        if f["tipo"] in FONTES_RECUSADAS:
            raise ErroCatalogar(tr("'{cid}': a fonte '{i}' ({tipo}) não pode sustentar dado do catálogo.", cid=cid, i=i, tipo=tr(FONTES_RECUSADAS[f['tipo']])))
    entrada = {
        "marca": comp["marca"],
        "modelo": comp["modelo"],
        "nome": comp["nome"],
        "tipo": comp["tipo"],
        "revisao": comp["revisao"],
        "portas": portas,
        "sources": [copy.deepcopy(fontes[i]) for i in ids_fonte],
    }
    for campo in CAMPOS_LAYOUT:
        if campo in comp:
            entrada[campo] = copy.deepcopy(comp[campo])
    if comp.get("revisao_candidatas"):
        entrada["revisao_candidatas"] = list(comp["revisao_candidatas"])
    return entrada


def _mostra(x) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def _item(rotulo: str, i: str) -> str:
    """"porta 'x'" ou "fonte 'x'" (fonte de dado), no idioma atual."""
    return tr("porta '{i}'", i=i) if rotulo == "porta" else tr("fonte '{i}'", i=i)


def diferencas(atual: dict, novo: dict) -> list[str]:
    """Resumo, em pt-BR, do que muda do arquivo do catálogo (atual) para o build (novo)."""
    linhas = []
    for campo in ("marca", "modelo", "nome", "tipo", "revisao", "revisao_candidatas", *CAMPOS_LAYOUT):
        a, n = atual.get(campo), novo.get(campo)
        if a != n:
            linhas.append(tr("{campo}: catálogo {a}, build {n}", campo=campo, a=_mostra(a), n=_mostra(n)))
    for rotulo, chave_lista in (("porta", "portas"), ("fonte", "sources")):
        a = {x["id"]: x for x in atual.get(chave_lista, [])}
        n = {x["id"]: x for x in novo.get(chave_lista, [])}
        for i in sorted(a.keys() - n.keys()):
            linhas.append(tr("{item}: só existe no catálogo", item=_item(rotulo, i)))
        for i in sorted(n.keys() - a.keys()):
            linhas.append(tr("{item}: só existe no build", item=_item(rotulo, i)))
        for i in sorted(a.keys() & n.keys()):
            if a[i] == n[i]:
                continue
            for campo in sorted(a[i].keys() | n[i].keys()):
                if a[i].get(campo) != n[i].get(campo):
                    linhas.append(tr("{item}: {campo} catálogo {a}, build {n}", item=_item(rotulo, i), campo=campo,
                                     a=_mostra(a[i].get(campo)), n=_mostra(n[i].get(campo))))
    return linhas


def _ler_catalogo(diretorio: Path, schema: dict):
    pares = []
    for arq in sorted(diretorio.glob("*.json")):
        try:
            pares.append((arq.name, ler_json(arq)))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ErroCatalogar(tr("Catálogo inválido: {arq}: JSON inválido ({exc})", arq=arq.name, exc=exc), SAIDA_INVALIDO)
    try:
        catalog.montar_catalogo(pares, schema)
    except catalog.ErroCatalogo as exc:
        raise ErroCatalogar(tr("Catálogo inválido:\n{exc}", exc=exc), SAIDA_INVALIDO)
    return pares


def catalogar(build: dict, ids: list[str], diretorio=None, substituir: bool = False, schema: dict | None = None):
    """Valida e grava. Devolve `(codigo, linhas_saida, linhas_erro)`.

    O build já deve ter passado por schema e integridade (quem chama confere).
    """
    schema = schema or catalog.carregar_schema()
    diretorio = Path(diretorio) if diretorio is not None else catalog.DIR_CATALOGO
    try:
        return _catalogar(build, ids, diretorio, substituir, schema)
    except ErroCatalogar as exc:
        return exc.codigo, [], exc.mensagens


def _catalogar(build, ids, diretorio: Path, substituir: bool, schema: dict):
    estado = aceite.estado(build)
    if estado == aceite.ESTADO_AUSENTE:
        raise ErroCatalogar(tr(
            "O build não tem aceite. Só entra no catálogo o que um responsável assinou: "
            "rode python -m fiacao aceite antes. Nada foi gravado."
        ))
    if estado == aceite.ESTADO_ALTERADO:
        raise ErroCatalogar(tr(
            "O código de verificação (SHA-256) do aceite não bate: dados alterados após o aceite. "
            "Refaça o aceite. Nada foi gravado."
        ))
    if not ids:
        raise ErroCatalogar(tr("Informe ao menos um componente (--componente ID)."), SAIDA_INVALIDO)
    comps = {c["id"]: c for c in build["components"]}
    desconhecidos = [i for i in dict.fromkeys(ids) if i not in comps]
    if desconhecidos:
        raise ErroCatalogar(
            [tr("Componente inexistente no build: '{i}'.", i=i) for i in desconhecidos]
            + [tr("Componentes do build: {lista}. Nada foi gravado.", lista=", ".join(sorted(comps)))],
            SAIDA_INVALIDO,
        )

    existentes = _ler_catalogo(diretorio, schema)
    arquivo_da_chave = {
        catalog.chave(e["marca"], e["modelo"], e["revisao"]): (nome, e) for nome, e in existentes
    }
    nomes_existentes = {nome for nome, _ in existentes}

    erros: list[str] = []
    novas: dict[str, dict] = {}  # chave -> entrada
    for cid in dict.fromkeys(ids):
        try:
            entrada = entrada_de_componente(build, comps[cid])
        except ErroCatalogar as exc:
            erros.extend(exc.mensagens)
            continue
        k = catalog.chave(entrada["marca"], entrada["modelo"], entrada["revisao"])
        if k in novas and novas[k] != entrada:
            erros.append(tr("'{cid}' e outro componente pedido têm a mesma chave ({k}) mas portas ou dados diferentes; "
                            "cataloge só um deles.", cid=cid, k=k))
            continue
        novas.setdefault(k, entrada)
    if erros:
        raise ErroCatalogar(erros + [tr("Nada foi gravado.")])

    gravar: dict[str, dict] = {}  # nome do arquivo -> entrada
    saida: list[str] = []
    for k in sorted(novas):
        entrada = novas[k]
        rotulo = f"{entrada['marca']} {entrada['modelo']}" + (f" rev. {entrada['revisao']}" if entrada["revisao"] else "")
        if k in arquivo_da_chave:
            nome, atual = arquivo_da_chave[k]
            if {k: v for k, v in atual.items() if k != "curadoria"} == entrada:  # curadoria é do acervo, não da peça
                saida.append(tr("  sem mudança: {nome} ({rotulo}) já está no catálogo com o mesmo conteúdo.", nome=nome, rotulo=rotulo))
                continue
            if not substituir:
                erros.append(tr("{nome} ({rotulo}) já existe no catálogo com conteúdo diferente:", nome=nome, rotulo=rotulo))
                erros.extend(f"    {d}" for d in diferencas(atual, entrada))
                erros.append(tr("    Use --substituir para trocar pelo conteúdo do build."))
                continue
            gravar[nome] = entrada
            saida.append(tr("  substituído: {nome} ({rotulo})", nome=nome, rotulo=rotulo))
        else:
            nome = nome_arquivo(entrada["marca"], entrada["modelo"], entrada["revisao"])
            if nome in nomes_existentes or nome in gravar:
                erros.append(tr("{nome} ({rotulo}): já existe um arquivo com esse nome para outra peça do catálogo.", nome=nome, rotulo=rotulo))
                continue
            gravar[nome] = entrada
            saida.append(tr("  gravado: {nome} ({rotulo})", nome=nome, rotulo=rotulo))
    if erros:
        raise ErroCatalogar(erros + [tr("Nada foi gravado.")])

    # o catálogo final tem de continuar consistente (chaves e fontes de mesmo id)
    final = [(n, e) for n, e in existentes if n not in gravar] + sorted(gravar.items())
    try:
        catalog.montar_catalogo(final, schema)
    except catalog.ErroCatalogo as exc:
        raise ErroCatalogar([tr("O catálogo ficaria inconsistente:\n{exc}", exc=exc), tr("Nada foi gravado.")])

    for nome, entrada in sorted(gravar.items()):
        escrever_texto(diretorio / nome, dumps_estavel(entrada))

    a = build["aceite"]
    cabecalho = tr("Aceite de {resp} ({papel}) em {data}.", resp=a['responsavel'], papel=aceite.ROTULO_PAPEL[a['papel']], data=a['data_hora'])
    if gravar:
        fecho = tr("Catálogo atualizado: {n} arquivo(s) gravado(s). As peças entram no catálogo assinadas por {resp}.",
                   n=len(gravar), resp=a['responsavel'])
    else:
        fecho = tr("Nada a fazer: o catálogo já tem essas peças com o mesmo conteúdo.")
    return SAIDA_OK, [cabecalho] + saida + [fecho], []
