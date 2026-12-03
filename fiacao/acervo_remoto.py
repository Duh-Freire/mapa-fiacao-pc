"""Atualização do acervo na instalação do usuário (etapa 3 de docs/ESTRATEGIA_GLOBAL.md).

O repositório do acervo publica `indice.json` ao lado de `pecas/`:

    {"formato": "mapa-fiacao-pc/acervo", "versao": "2026.12.02",
     "pecas": {"deepcool_ak400.json": {"sha256": "...", "bytes": 1234}, ...},
     "sha256_total": "<sha256 do JSON canônico de {nome: sha256}>"}

`python -m fiacao acervo atualizar --fonte URL_OU_PASTA`:
- sem `--confirmar`: baixa só o índice e mostra o plano (versão, peças novas, mudadas e removidas, tamanho). Código 3.
- com `--confirmar`: baixa só os arquivos que mudaram, confere o SHA-256 de cada um e o total, valida o acervo inteiro
  e só então troca a cópia local (`dados_locais/acervo/atual/`). Qualquer falha deixa a versão anterior intacta.
- sem rede: o mapa continua usando a última versão baixada.

Fonte aceita: `https://...` (base onde estão indice.json e pecas/) ou uma pasta local. `http://` é recusado.
O que vem da rede é só dado: JSON lido com o validador do catálogo; nomes de arquivo presos a `[a-z0-9_.-]+.json`.

Mescla com a cópia local (`carregar_efetivo`, usada pelo `montar` quando não há `--catalogo`):
- peça que o próprio usuário gravou com `catalogar` (registro em `dados_locais/acervo/locais.json`): vale a dele;
- peça que está nos dois lados e o usuário não gravou: vale a do acervo baixado (mais nova, com o nível de confiança);
- peça de um lado só: vale a que existe.
Se a mescla ficar inconsistente (fonte de mesmo id com textos diferentes), o `montar` usa só o catálogo local e avisa.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.request
from pathlib import Path

from . import catalog
from .i18n import tr
from .util import dumps_estavel, escrever_texto, ler_json, carregar_json_texto

FORMATO = "mapa-fiacao-pc/acervo"
FONTE_PADRAO = None  # endereço do repositório do acervo quando ele for publicado
DIR_PADRAO = catalog.RAIZ / "dados_locais" / "acervo"
SAIDA_OK, SAIDA_RECUSADO, SAIDA_INVALIDO, SAIDA_SEM_CONFIRMAR = 0, 1, 2, 3
MAX_BYTES = 2_000_000
_NOME = re.compile(r"^[a-z0-9][a-z0-9_.-]*\.json$")
_SHA = re.compile(r"^[0-9a-f]{64}$")


class ErroRemoto(Exception):
    def __init__(self, mensagens, codigo: int = SAIDA_RECUSADO):
        self.mensagens = [mensagens] if isinstance(mensagens, str) else list(mensagens)
        self.codigo = codigo
        super().__init__("\n".join(self.mensagens))


def _sha(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def sha_total(pecas: dict) -> str:
    mapa = {n: pecas[n]["sha256"] for n in sorted(pecas)}
    return _sha(json.dumps(mapa, sort_keys=True, separators=(",", ":")).encode("utf-8"))


# ------------------------------------------------------------------------------------------- índice (mantenedor)

def indice(pasta_pecas, versao: str) -> dict:
    pasta = Path(pasta_pecas)
    pecas = {}
    for arq in sorted(pasta.glob("*.json")):
        dados = arq.read_bytes()
        pecas[arq.name] = {"sha256": _sha(dados), "bytes": len(dados)}
    return {"formato": FORMATO, "versao": versao, "pecas": pecas, "sha256_total": sha_total(pecas)}


def comando_indice(pasta_pecas, versao: str | None, conferir: bool) -> tuple[int, list[str], list[str]]:
    """Grava (ou confere) `indice.json` na pasta-mãe de `pecas/`."""
    pasta = Path(pasta_pecas)
    destino = pasta.parent / "indice.json"
    if conferir:
        if not destino.is_file():
            return SAIDA_RECUSADO, [], [tr("Falta o indice.json: rode acervo indice PASTA --versao V.")]
        atual = ler_json(destino)
        novo = indice(pasta, atual.get("versao", ""))
        if atual != novo:
            return SAIDA_RECUSADO, [], [tr("O indice.json não corresponde às peças: rode acervo indice PASTA --versao V "
                                           "com uma versão nova.")]
        return SAIDA_OK, [tr("Índice em dia: versão {v}, {n} peça(s).", v=atual["versao"], n=len(novo["pecas"]))], []
    if not versao or not re.match(r"^[0-9A-Za-z][0-9A-Za-z._-]*$", versao):
        return SAIDA_INVALIDO, [], [tr("Informe a versão (--versao), por exemplo 2026.12.02.")]
    idx = indice(pasta, versao)
    escrever_texto(destino, dumps_estavel(idx))
    return SAIDA_OK, [tr("Índice gravado: versão {v}, {n} peça(s), total {sha}.", v=versao, n=len(idx["pecas"]),
                         sha=idx["sha256_total"][:12])], []


# ---------------------------------------------------------------------------------------------------- leitura

def _ler(fonte: str, rel: str) -> bytes:
    if fonte.startswith("http://"):
        raise ErroRemoto(tr("Fonte recusada: use https:// ou uma pasta local."), SAIDA_INVALIDO)
    if fonte.startswith("https://"):
        url = fonte.rstrip("/") + "/" + rel
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "mapa-fiacao-pc"})
            with urllib.request.urlopen(req, timeout=30) as r:
                dados = r.read(MAX_BYTES + 1)
        except OSError as exc:
            raise ErroRemoto(tr("Não foi possível baixar {url}: {exc}", url=url, exc=exc))
    else:
        caminho = Path(fonte) / rel
        if not caminho.is_file():
            raise ErroRemoto(tr("Arquivo não encontrado: {caminho}", caminho=caminho))
        dados = caminho.read_bytes()
    if len(dados) > MAX_BYTES:
        raise ErroRemoto(tr("{rel}: arquivo grande demais para uma peça do acervo.", rel=rel))
    return dados


def _validar_indice(idx) -> list[str]:
    if not isinstance(idx, dict) or idx.get("formato") != FORMATO:
        return [tr("Índice inválido: formato desconhecido.")]
    erros = []
    pecas = idx.get("pecas")
    if not isinstance(pecas, dict) or not pecas:
        return [tr("Índice inválido: sem peças.")]
    for nome, info in pecas.items():
        if not _NOME.match(nome) or not isinstance(info, dict) or not _SHA.match(str(info.get("sha256", ""))) \
                or not isinstance(info.get("bytes"), int) or not 0 < info["bytes"] <= MAX_BYTES:
            erros.append(tr("Índice inválido: entrada {nome}.", nome=nome))
    if not erros and idx.get("sha256_total") != sha_total(pecas):
        erros.append(tr("Índice inválido: o SHA-256 total não confere."))
    if not re.match(r"^[0-9A-Za-z][0-9A-Za-z._-]*$", str(idx.get("versao", ""))):
        erros.append(tr("Índice inválido: versão."))
    return erros


def estado(base=None) -> dict | None:
    arq = Path(base or DIR_PADRAO) / "estado.json"
    return ler_json(arq) if arq.is_file() else None


def _atual_indice(base: Path) -> dict:
    arq = base / "atual" / "indice.json"
    return ler_json(arq)["pecas"] if arq.is_file() else {}


# ------------------------------------------------------------------------------------------------- atualizar

def atualizar(fonte: str | None, confirmar: bool, data: str, base=None) -> tuple[int, list[str], list[str]]:
    base = Path(base or DIR_PADRAO)
    try:
        est = estado(base)
        fonte = fonte or (est or {}).get("fonte") or FONTE_PADRAO
        if not fonte:
            raise ErroRemoto(tr("Informe a fonte do acervo (--fonte https://... ou pasta)."), SAIDA_INVALIDO)
        try:
            idx = carregar_json_texto(_ler(fonte, "indice.json").decode("utf-8"))
        except ValueError as exc:
            raise ErroRemoto(tr("Índice inválido: {exc}", exc=exc))
        erros = _validar_indice(idx)
        if erros:
            raise ErroRemoto(erros + [tr("Nada foi alterado.")])
        antigos = _atual_indice(base)
        novos = idx["pecas"]
        baixar = sorted(n for n in novos if antigos.get(n, {}).get("sha256") != novos[n]["sha256"])
        removidas = sorted(set(antigos) - set(novos))
        tamanho = sum(novos[n]["bytes"] for n in baixar)
        versao_atual = (est or {}).get("versao")
        linhas = [tr("Acervo em {fonte}: versão {v} ({n} peça(s)). Versão local: {atual}.", fonte=fonte, v=idx["versao"],
                     n=len(novos), atual=versao_atual or tr("nenhuma"))]
        if not baixar and not removidas and est and est.get("sha256_total") == idx["sha256_total"]:
            return SAIDA_OK, linhas + [tr("Nada a atualizar.")], []
        novas_n = sum(1 for n in baixar if n not in antigos)
        linhas.append(tr("Plano: {a} peça(s) nova(s), {b} mudada(s), {c} removida(s); baixar {k} arquivo(s), {kb} KB.",
                         a=novas_n, b=len(baixar) - novas_n, c=len(removidas), k=len(baixar),
                         kb=round(tamanho / 1024, 1)))
        if not confirmar:
            return SAIDA_SEM_CONFIRMAR, linhas + [tr("Nada foi baixado. Para baixar, repita com --confirmar.")], []
        temp = base / ".novo"
        shutil.rmtree(temp, ignore_errors=True)
        (temp / "pecas").mkdir(parents=True)
        try:
            for nome in sorted(novos):
                if nome in baixar:
                    dados = _ler(fonte, "pecas/" + nome)
                    if _sha(dados) != novos[nome]["sha256"]:
                        raise ErroRemoto(tr("{nome}: o SHA-256 baixado não confere com o índice.", nome=nome))
                else:
                    dados = (base / "atual" / "pecas" / nome).read_bytes()
                (temp / "pecas" / nome).write_bytes(dados)
            try:
                catalog.carregar(temp / "pecas")
            except (catalog.ErroCatalogo, ValueError) as exc:
                raise ErroRemoto(tr("O acervo baixado é inválido:\n{exc}", exc=exc))
            escrever_texto(temp / "indice.json", dumps_estavel(idx))
        except ErroRemoto as exc:
            shutil.rmtree(temp, ignore_errors=True)
            raise ErroRemoto(exc.mensagens + [tr("A versão local não mudou.")], exc.codigo)
        anterior = base / "anterior"
        shutil.rmtree(anterior, ignore_errors=True)
        if (base / "atual").exists():
            (base / "atual").rename(anterior)
        temp.rename(base / "atual")
        escrever_texto(base / "estado.json", dumps_estavel(
            {"versao": idx["versao"], "sha256_total": idx["sha256_total"], "fonte": fonte, "atualizado_em": data}))
        return SAIDA_OK, linhas + [tr("Acervo atualizado para a versão {v}.", v=idx["versao"])], []
    except ErroRemoto as exc:
        return exc.codigo, [], exc.mensagens


# ------------------------------------------------------------------------------------------------- mescla

def _desligado(base) -> bool:
    """Testes (tests/base.py) desligam o acervo baixado da instalação: a rodada não depende do que a pessoa baixou."""
    return base is None and os.environ.get("FIACAO_SEM_ACERVO") == "1"


def _registro(base: Path) -> set[str]:
    arq = base / "locais.json"
    return set(ler_json(arq)) if arq.is_file() else set()


def registrar_locais(chaves, base=None) -> None:
    """Anota as peças que o usuário gravou com `catalogar`: na mescla, a cópia dele vale sobre o acervo."""
    if _desligado(base):
        return
    base = Path(base or DIR_PADRAO)
    atuais = _registro(base) | set(chaves)
    escrever_texto(base / "locais.json", dumps_estavel(sorted(atuais)))


def carregar_efetivo(base=None, dir_local=None, schema=None) -> tuple[catalog.Catalogo, list[str]]:
    """Catálogo do `montar`: o local mesclado com o acervo baixado (se houver). Devolve (catálogo, avisos)."""
    desligado = _desligado(base)
    base = Path(base or DIR_PADRAO)
    dir_local = Path(dir_local or catalog.DIR_CATALOGO)
    baixado = base / "atual" / "pecas"
    if desligado or not baixado.is_dir():
        return catalog.carregar(dir_local, schema), []
    locais = [(a.name, ler_json(a)) for a in sorted(dir_local.glob("*.json"))]
    remotas = [(a.name, ler_json(a)) for a in sorted(baixado.glob("*.json"))]
    chave = lambda e: catalog.chave(e["marca"], e["modelo"], e["revisao"])  # noqa: E731
    meus = _registro(base)
    por_chave = {chave(e): ("acervo/" + n, e) for n, e in remotas}
    n_meus = 0
    for n, e in locais:
        k = chave(e)
        if k not in por_chave or k in meus:
            n_meus += k in meus and k in por_chave
            por_chave[k] = (n, e)
    est = estado(base) or {}
    try:
        cat = catalog.montar_catalogo([por_chave[k] for k in sorted(por_chave)], schema)
    except catalog.ErroCatalogo as exc:
        return catalog.carregar(dir_local, schema), [
            tr("O acervo baixado (versão {v}) não combina com o catálogo local; usei só o local:\n{exc}",
               v=est.get("versao", "?"), exc=exc)]
    return cat, [tr("Acervo versão {v} ({n} peça(s)); {m} peça(s) suas têm prioridade.", v=est.get("versao", "?"),
                    n=len(remotas), m=n_meus)]


def status(base=None) -> tuple[int, list[str], list[str]]:
    base = Path(base or DIR_PADRAO)
    est = estado(base)
    if not est or not (base / "atual" / "pecas").is_dir():
        return SAIDA_OK, [tr("Nenhum acervo baixado: o mapa usa só o catálogo que veio com a skill (catalog/).")], []
    niveis: dict[str, int] = {}
    for a in sorted((base / "atual" / "pecas").glob("*.json")):
        n = (ler_json(a).get("curadoria") or {}).get("nivel", "semente")
        niveis[n] = niveis.get(n, 0) + 1
    partes = ", ".join(f"{k} {v}" for k, v in sorted(niveis.items()))
    return SAIDA_OK, [tr("Acervo versão {v}, baixado em {d} de {fonte}.", v=est["versao"], d=est["atualizado_em"],
                         fonte=est["fonte"]),
                      tr("Peças: {partes}. Suas com prioridade: {m}.", partes=partes, m=len(_registro(base)))], []
