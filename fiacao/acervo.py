"""Acervo que cresce com o uso (etapa 2 de docs/ESTRATEGIA_GLOBAL.md).

Três peças:

- `pacote` (comando `contribuir`): a partir de um build com aceite válido, monta um pacote só com os dados das
  peças pedidas (portas, valores, medidas, fontes) e o SHA-256 do aceite como prova de montagem conferida.
  Nunca vai: nome de quem assinou, build inteiro, foto do usuário, caminho de arquivo local. Nada é enviado: o pacote
  é um arquivo que a pessoa revisa e manda, se quiser, por pull request ao repositório do acervo.
- `validar_pacote` (CI do repositório do acervo): forma, schema e fontes de cada peça.
- `incorporar` e `curar` (mantenedor do acervo): aplicam os níveis de `fiacao/curadoria.py`.

Regras de incorporação:

| Situação | Resultado |
|---|---|
| peça nova | entra como `pendente` com 1 montagem |
| mesmos fatos de outra montagem | soma a montagem; `pendente` com 2 ou mais vira `confirmado` |
| fato presente nos dois lados com valor diferente | `divergente` (curado continua curado, com a divergência registrada para o revisor) |
| só um lado tem o dado (sem conflito) | nível não muda; fica no histórico para o revisor |
| mesmo aceite outra vez | ignorado (uma montagem conta uma vez) |

"Fatos" são os dados que não dependem de idioma nem de redação: tipos de porta, valores verificados, medidas,
coordenadas. Ficam de fora nomes, guias, notas, legendas e as fontes (cada montagem pode citar a sua).
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

from . import aceite, analise, catalog, catalogar, curadoria
from .i18n import tr
from .util import dumps_estavel, escrever_texto, ler_json

FORMATO = "mapa-fiacao-pc/contribuicao"
VERSAO = 1
SAIDA_OK, SAIDA_RECUSADO, SAIDA_INVALIDO = 0, 1, 2
_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")

# fora da comparação de fatos
_TOPO_FORA = {"curadoria", "sources", "nome", "nome_curto", "fotos", "ilustracao", "arquitetura_fonte", "revisao_candidatas"}
_CHAVES_TEXTO = {"fonte", "nota", "legenda", "guia", "nome", "descricao"}
# campos de arquivo local que nunca saem da máquina
_LOCAL_FONTE = ("arquivo",)
_LOCAL_FOTO = ("arquivo", "sha256")


class ErroAcervo(Exception):
    def __init__(self, mensagens, codigo: int = SAIDA_RECUSADO):
        self.mensagens = [mensagens] if isinstance(mensagens, str) else list(mensagens)
        self.codigo = codigo
        super().__init__("\n".join(self.mensagens))


# ---------------------------------------------------------------------------------------------------------- fatos

def _achatar(obj, caminho: str, out: dict) -> None:
    if isinstance(obj, dict):
        for k in sorted(obj):
            if k not in _CHAVES_TEXTO:
                _achatar(obj[k], f"{caminho}.{k}" if caminho else k, out)
    elif isinstance(obj, list):
        if obj and all(isinstance(x, dict) and "id" in x for x in obj):
            for x in obj:
                _achatar({k: v for k, v in x.items() if k != "id"}, f"{caminho}[{x['id']}]", out)
        else:
            for i, x in enumerate(obj):
                _achatar(x, f"{caminho}[{i}]", out)
    else:
        out[caminho] = obj


def fatos(entrada: dict) -> dict:
    """Caminho -> valor dos fatos de uma peça (valores elétricos só quando verificados)."""
    out: dict = {}
    for k in sorted(entrada):
        if k in _TOPO_FORA:
            continue
        if k == "portas":
            for p in entrada["portas"]:
                for campo, v in sorted(p.items()):
                    base = f"portas[{p['id']}].{campo}"
                    if campo in catalogar.CAMPOS_VALOR:
                        if v.get("status") == "verificado":
                            out[base] = v.get("valor")
                    elif campo not in _CHAVES_TEXTO and campo != "id":
                        _achatar(v, base, out)
        else:
            _achatar(entrada[k], k, out)
    return out


def comparar(base: dict, nova: dict) -> tuple[list[str], list[str]]:
    """(conflitos, só_num_lado): caminhos com valor diferente nos dois lados e caminhos que só um lado tem."""
    fa, fb = fatos(base), fatos(nova)
    conflitos = sorted(c for c in fa.keys() & fb.keys() if fa[c] != fb[c])
    so_um = sorted(fa.keys() ^ fb.keys())
    return conflitos, so_um


# ------------------------------------------------------------------------------------------------- contribuição

def _limpar(entrada: dict) -> dict:
    e = copy.deepcopy(entrada)
    for s in e.get("sources", []):
        for k in _LOCAL_FONTE:
            s.pop(k, None)
    for f in e.get("fotos", []) or []:
        for k in _LOCAL_FOTO:
            f.pop(k, None)
    return e


def pacote(build: dict, ids: list[str], data: str) -> dict:
    """Pacote de contribuição das peças `ids` de um build com aceite válido. Levanta `ErroAcervo`."""
    if not _DATA.match(data or ""):
        raise ErroAcervo(tr("Data inválida: use AAAA-MM-DD."), SAIDA_INVALIDO)
    estado = aceite.estado(build)
    if estado == aceite.ESTADO_AUSENTE:
        raise ErroAcervo(tr("O build não tem aceite. Só se contribui com o que um responsável conferiu e assinou: "
                            "rode python -m fiacao aceite antes."))
    if estado == aceite.ESTADO_ALTERADO:
        raise ErroAcervo(tr("O código de verificação (SHA-256) do aceite não bate: dados alterados após o aceite. "
                            "Refaça o aceite."))
    if not ids:
        raise ErroAcervo(tr("Informe ao menos um componente (--componente ID)."), SAIDA_INVALIDO)
    comps = {c["id"]: c for c in build["components"]}
    desconhecidos = [i for i in dict.fromkeys(ids) if i not in comps]
    if desconhecidos:
        raise ErroAcervo([tr("Componente inexistente no build: '{i}'.", i=i) for i in desconhecidos]
                         + [tr("Componentes do build: {lista}. Nada foi gravado.", lista=", ".join(sorted(comps)))],
                         SAIDA_INVALIDO)
    erros, pecas = [], []
    for cid in dict.fromkeys(ids):
        if comps[cid]["catalogo"] == "nao_encontrado" and not comps[cid]["portas"]:
            erros.append(tr("'{cid}': a peça não tem portas conferidas; não há o que contribuir.", cid=cid))
            continue
        try:
            entrada = catalogar.entrada_de_componente(build, comps[cid])
        except catalogar.ErroCatalogar as exc:
            erros.extend(exc.mensagens)
            continue
        pecas.append({"aceite_sha256": build["aceite"]["sha256"], "entrada": _limpar(entrada)})
    if erros:
        raise ErroAcervo(erros + [tr("Nenhum pacote foi gerado.")])
    pecas.sort(key=lambda p: catalog.chave(p["entrada"]["marca"], p["entrada"]["modelo"], p["entrada"]["revisao"]))
    return {"formato": FORMATO, "versao": VERSAO, "data": data, "pecas": pecas}


def resumo_pacote(pac: dict) -> list[str]:
    """O que vai no pacote, para a pessoa revisar antes de enviar."""
    linhas = [tr("Pacote de contribuição ({n} peça(s)), data {data}:", n=len(pac["pecas"]), data=pac["data"])]
    for p in pac["pecas"]:
        e = p["entrada"]
        rot = f"{e['marca']} {e['modelo']}" + (f" rev. {e['revisao']}" if e["revisao"] else "")
        linhas.append(tr("  {rot}: {np} porta(s), {nf} fonte(s), {nd} dado(s) conferido(s)", rot=rot, np=len(e["portas"]),
                         nf=len(e["sources"]), nd=len(fatos(e))))
    linhas.append(tr("Vai: só os dados das peças e o SHA-256 do aceite. Não vai: nome de quem assinou, o build, fotos "
                     "ou arquivos seus."))
    linhas.append(tr("Nada foi enviado. Para contribuir, revise o arquivo e abra um pull request no repositório do "
                     "acervo, na pasta contribuicoes/ (ver docs/CONTRIBUIR_ACERVO.md)."))
    return linhas


def validar_pacote(pac, schema: dict | None = None) -> list[str]:
    """Erros de um pacote de contribuição (lista vazia = ok). É o que a CI do repositório do acervo roda."""
    schema = schema or catalog.carregar_schema()
    if not isinstance(pac, dict):
        return [tr("O pacote deve ser um objeto JSON.")]
    erros = []
    if pac.get("formato") != FORMATO or pac.get("versao") != VERSAO:
        erros.append(tr("Formato desconhecido: esperado {formato} versão {versao}.", formato=FORMATO, versao=VERSAO))
    extras = set(pac) - {"formato", "versao", "data", "pecas"}
    if extras:
        erros.append(tr("Campos desconhecidos no pacote: {campos}.", campos=sorted(extras)))
    if not _DATA.match(str(pac.get("data", ""))):
        erros.append(tr("Data inválida: use AAAA-MM-DD."))
    pecas = pac.get("pecas")
    if not isinstance(pecas, list) or not pecas:
        return erros + [tr("O pacote não tem peças.")]
    if len(pecas) > analise.MAX_PECAS_POR_PACOTE:
        return erros + [tr("O pacote tem {n} peças; o limite é {m} por pacote.", n=len(pecas), m=analise.MAX_PECAS_POR_PACOTE)]
    chaves = set()
    for i, p in enumerate(pecas):
        rot = f"pecas[{i}]"
        if not isinstance(p, dict) or set(p) != {"aceite_sha256", "entrada"}:
            erros.append(tr("{rot}: cada peça tem só aceite_sha256 e entrada.", rot=rot))
            continue
        if not isinstance(p["aceite_sha256"], str) or not _SHA.match(p["aceite_sha256"]):
            erros.append(tr("{rot}: aceite_sha256 deve ter 64 caracteres hexadecimais.", rot=rot))
        e = p["entrada"]
        if not isinstance(e, dict):
            erros.append(tr("{rot}: entrada deve ser um objeto.", rot=rot))
            continue
        if "curadoria" in e:
            erros.append(tr("{rot}: a curadoria é do acervo; o pacote não a traz.", rot=rot))
            continue
        try:
            catalog._validar_entrada(e, rot, schema)
        except catalog.ErroCatalogo as exc:
            erros.extend(str(exc).splitlines())
            continue
        k = catalog.chave(e["marca"], e["modelo"], e["revisao"])
        if k in chaves:
            erros.append(tr("{rot}: peça repetida no pacote ({k}).", rot=rot, k=k))
        chaves.add(k)
        for s in e["sources"]:
            if s["tipo"] in catalogar.FONTES_RECUSADAS:
                erros.append(tr("{rot}: a fonte '{fonte}' ({tipo}) não pode sustentar dado do acervo.", rot=rot,
                                fonte=s["id"], tipo=tr(catalogar.FONTES_RECUSADAS[s["tipo"]])))
            elif s["tipo"] == "pesquisa_fabricante" and s.get("confirmado_por") != "usuario":
                erros.append(tr("{rot}: a fonte '{fonte}' é pesquisa do fabricante sem confirmação do usuário.", rot=rot,
                                fonte=s["id"]))
            if any(k in s for k in _LOCAL_FONTE):
                erros.append(tr("{rot}: a fonte '{fonte}' traz caminho de arquivo local.", rot=rot, fonte=s["id"]))
        for f in e.get("fotos") or []:
            if any(k in f for k in _LOCAL_FOTO):
                erros.append(tr("{rot}: foto com arquivo local; só o link oficial vai no pacote.", rot=rot))
    return erros


# ---------------------------------------------------------------------------------------------- incorporar/curar

def _ler_acervo(diretorio: Path) -> list[tuple[str, dict]]:
    if not diretorio.is_dir():
        raise ErroAcervo(tr("Pasta do acervo não encontrada: {d}", d=diretorio), SAIDA_INVALIDO)
    pares = [(a.name, ler_json(a)) for a in sorted(diretorio.glob("*.json"))]
    try:
        catalog.montar_catalogo(pares)
    except catalog.ErroCatalogo as exc:
        raise ErroAcervo(tr("Acervo inválido:\n{exc}", exc=exc), SAIDA_INVALIDO)
    return pares


def _rotulo(e: dict) -> str:
    return f"{e['marca']} {e['modelo']}" + (f" rev. {e['revisao']}" if e["revisao"] else "")


def _gravar(diretorio: Path, pares: list[tuple[str, dict]], mudados: dict[str, dict], simular: bool) -> None:
    final = [(n, mudados.get(n, e)) for n, e in pares] + sorted((n, e) for n, e in mudados.items()
                                                               if n not in {x for x, _ in pares})
    try:
        catalog.montar_catalogo(final)
    except catalog.ErroCatalogo as exc:
        raise ErroAcervo([tr("O acervo ficaria inconsistente:\n{exc}", exc=exc), tr("Nada foi gravado.")])
    if not simular:
        for nome, e in sorted(mudados.items()):
            escrever_texto(diretorio / nome, dumps_estavel(e))


def incorporar(diretorio, pac: dict, simular: bool = False) -> tuple[int, list[str], list[str]]:
    """Aplica um pacote validado ao acervo. Devolve (código, linhas, erros); com `simular`, não grava."""
    try:
        erros = validar_pacote(pac)
        if erros:
            raise ErroAcervo(erros + [tr("Nada foi gravado.")], SAIDA_INVALIDO)
        diretorio = Path(diretorio)
        pares = _ler_acervo(diretorio)
        por_chave = {catalog.chave(e["marca"], e["modelo"], e["revisao"]): (n, e) for n, e in pares}
        nomes = {n for n, _ in pares}
        data = pac["data"]
        faixas = analise.faixas_do_acervo(e for _, e in pares)
        recusas = []
        for p in pac["pecas"]:  # análise automática antes de tocar em qualquer arquivo
            erros_peca, _ = analise.checar(p["entrada"], faixas)
            recusas.extend(f"{_rotulo(p['entrada'])}: {x}" for x in erros_peca)
        if recusas:
            raise ErroAcervo(recusas + [tr("Pacote recusado pela análise automática. Nada foi gravado.")])
        mudados: dict[str, dict] = {}
        linhas = []
        for p in pac["pecas"]:
            nova, sha = p["entrada"], p["aceite_sha256"]
            k = catalog.chave(nova["marca"], nova["modelo"], nova["revisao"])
            rot = _rotulo(nova)
            for alerta in analise.checar(nova, faixas)[1]:
                linhas.append(tr("  alerta: {rot}: {alerta}", rot=rot, alerta=alerta))
            if k not in por_chave:
                nome = catalogar.nome_arquivo(nova["marca"], nova["modelo"], nova["revisao"])
                if nome in nomes or nome in mudados:
                    raise ErroAcervo([tr("{nome} ({rot}): já existe um arquivo com esse nome para outra peça.", nome=nome, rot=rot),
                                      tr("Nada foi gravado.")])
                e = copy.deepcopy(nova)
                e["curadoria"] = {"nivel": "pendente", "montagens": [{"aceite_sha256": sha, "data": data}],
                                  "historico": [{"data": data, "evento": "entrada", "aceite_sha256": sha}]}
                mudados[nome] = e
                linhas.append(tr("  nova: {nome} ({rot}) entra como pendente (1 montagem).", nome=nome, rot=rot))
                continue
            nome, atual = por_chave[k]
            atual = copy.deepcopy(mudados.get(nome, atual))
            cur = atual.setdefault("curadoria", {"nivel": "curado", "montagens": [], "historico": []})
            cur.setdefault("montagens", [])
            cur.setdefault("historico", [])
            vistos = {m["aceite_sha256"] for m in cur["montagens"] + cur.get("divergencias", [])}
            if sha in vistos:
                linhas.append(tr("  repetida: {nome} ({rot}): esta montagem já foi contada.", nome=nome, rot=rot))
                continue
            conflitos, so_um = comparar(atual, nova)
            if not conflitos and not so_um:
                cur["montagens"].append({"aceite_sha256": sha, "data": data})
                cur["historico"].append({"data": data, "evento": "confirmacao", "aceite_sha256": sha})
                n = len(cur["montagens"])
                if cur["nivel"] == "pendente" and n >= curadoria.MIN_CONFIRMADO:
                    cur["nivel"] = "confirmado"
                if analise.pode_curar_sozinha(atual, faixas):
                    cur["nivel"] = "curado"
                    cur["revisao"] = {"revisor": analise.REVISOR_AUTOMATICO, "data": data}
                    cur["historico"].append({"data": data, "evento": "revisao", "detalhe": analise.REVISOR_AUTOMATICO})
                linhas.append(tr("  confirmação: {nome} ({rot}) agora tem {n} montagem(ns) iguais; nível {nivel}.",
                                 nome=nome, rot=rot, n=n, nivel=cur["nivel"]))
            elif conflitos:
                cur.setdefault("divergencias", []).append(
                    {"aceite_sha256": sha, "data": data, "conflitos": conflitos, "entrada": copy.deepcopy(nova)})
                cur["historico"].append({"data": data, "evento": "divergencia", "aceite_sha256": sha,
                                         "detalhe": ", ".join(conflitos[:10])})
                if cur["nivel"] != "curado":
                    cur["nivel"] = "divergente"
                linhas.append(tr("  divergência: {nome} ({rot}) difere em {lista}; nível {nivel}.", nome=nome, rot=rot,
                                 lista=", ".join(conflitos[:5]), nivel=cur["nivel"]))
            else:
                cur["historico"].append({"data": data, "evento": "diferenca_sem_conflito", "aceite_sha256": sha,
                                         "detalhe": ", ".join(so_um[:10])})
                linhas.append(tr("  diferença sem conflito: {nome} ({rot}): só um lado tem {lista}; nível mantido, "
                                 "fica para o revisor.", nome=nome, rot=rot, lista=", ".join(so_um[:5])))
            mudados[nome] = atual
        _gravar(diretorio, pares, mudados, simular)
        fecho = (tr("Simulação: nada foi gravado.") if simular
                 else tr("Acervo atualizado: {n} arquivo(s) gravado(s).", n=len(mudados)))
        return SAIDA_OK, linhas + [fecho], []
    except ErroAcervo as exc:
        return exc.codigo, [], exc.mensagens


def curar(diretorio, arquivo: str, revisor: str, data: str, adotar: str | None = None) -> tuple[int, list[str], list[str]]:
    """Revisão do mantenedor: a peça vira `curado`. Com `adotar`, os dados passam a ser os da montagem divergente
    com esse SHA-256 (ou prefixo). Devolve (código, linhas, erros)."""
    try:
        if not revisor.strip():
            raise ErroAcervo(tr("Informe o revisor."), SAIDA_INVALIDO)
        if not _DATA.match(data or ""):
            raise ErroAcervo(tr("Data inválida: use AAAA-MM-DD."), SAIDA_INVALIDO)
        diretorio = Path(diretorio)
        pares = _ler_acervo(diretorio)
        atual = dict(pares).get(Path(arquivo).name)
        if atual is None:
            raise ErroAcervo(tr("Peça não encontrada no acervo: {arquivo}", arquivo=arquivo), SAIDA_INVALIDO)
        e = copy.deepcopy(atual)
        cur = e.setdefault("curadoria", {"nivel": "curado", "montagens": [], "historico": []})
        cur.setdefault("historico", [])
        if adotar:
            achadas = [d for d in cur.get("divergencias", []) if d["aceite_sha256"].startswith(adotar)]
            if len(achadas) != 1:
                raise ErroAcervo(tr("Nenhuma ou mais de uma divergência começa com {sha}.", sha=adotar), SAIDA_INVALIDO)
            d = achadas[0]
            base = {k: v for k, v in copy.deepcopy(d["entrada"]).items()}
            base["curadoria"] = cur
            e = base
            cur["montagens"] = [{"aceite_sha256": d["aceite_sha256"], "data": d["data"]}]
            cur["historico"].append({"data": data, "evento": "adotada_divergencia", "aceite_sha256": d["aceite_sha256"]})
        cur.pop("divergencias", None)
        cur["nivel"] = "curado"
        cur["revisao"] = {"revisor": revisor.strip(), "data": data}
        cur["historico"].append({"data": data, "evento": "revisao", "detalhe": revisor.strip()})
        nome = Path(arquivo).name
        _gravar(diretorio, pares, {nome: e}, False)
        return SAIDA_OK, [tr("{nome} ({rot}) curado por {revisor} em {data}.", nome=nome, rot=_rotulo(e),
                             revisor=revisor.strip(), data=data)], []
    except ErroAcervo as exc:
        return exc.codigo, [], exc.mensagens


def validar_acervo(diretorio) -> tuple[int, list[str], list[str]]:
    """Confere a pasta inteira do acervo (schema, fontes, chaves, curadoria)."""
    try:
        pares = _ler_acervo(Path(diretorio))
    except ErroAcervo as exc:
        return exc.codigo, [], exc.mensagens
    niveis: dict[str, int] = {}
    for _, e in pares:
        n = (e.get("curadoria") or {}).get("nivel", "semente")
        niveis[n] = niveis.get(n, 0) + 1
    partes = ", ".join(f"{k} {v}" for k, v in sorted(niveis.items()))
    return SAIDA_OK, [tr("Acervo válido: {n} peça(s) ({partes}).", n=len(pares), partes=partes)], []


def analisar(diretorio, pac) -> tuple[int, list[str], list[str]]:
    """Veredito automático de um pacote (o que a CI usa para aceitar ou recusar sozinha).

    Forma e fontes (`validar_pacote`), cruzamento com normas, física e acervo (`fiacao/analise.py`) e o efeito no
    acervo (`incorporar` simulado). Código 0 = ACEITO (a CI pode juntar e incorporar sem ninguém); 1 = RECUSADO;
    2 = pacote ilegível."""
    erros = validar_pacote(pac)
    if erros:
        return SAIDA_INVALIDO, [], erros + [tr("Veredito: RECUSADO (forma ou fontes).")]
    cod, linhas, erros = incorporar(diretorio, pac, simular=True)
    if cod:
        return cod, [], erros + [tr("Veredito: RECUSADO.")]
    return SAIDA_OK, linhas[:-1] + [tr("Veredito: ACEITO. A peça entra pelo nível de confiança mostrado acima.")], []
