"""Catálogo local de modelos (catalog/*.json), buscado pela chave `marca|modelo|revisao`.

Um arquivo por modelo:

    {
      "marca": "MSI", "modelo": "B560M PRO-E", "revisao": null,
      "tipo": "placa_mae", "nome": "Placa-mãe MSI B560M PRO-E",
      "sources": [ ...Source... ],
      "portas":  [ ...Port... ]
    }

A chave é normalizada (minúsculas, espaços colapsados; revisão ausente = vazio).
Cada porta e cada fonte é conferida contra as definições `Port` e `Source` do schema.

Campos opcionais de layout (schema 1.2, ver `CAMPOS_LAYOUT`): `form_factor`, `ilustracao`, `dimensoes_mm`, `tamanho_mm`,
`iluminacao`, `montagens`, `arquitetura` (+ `arquitetura_fonte`), `controladora_posicao`, `gpu_max_mm`, `cooler_max_mm`, `painel_frontal`, `potencia_w`, `potencia_recomendada_w`,
`conectores_energia` (placa de vídeo: 0 = só o slot),
`modular`, `pontos_ref`, `nome_curto`. Toda medida cita uma fonte que existe em `sources` da própria entrada; sem fonte,
a medida fica ausente (o desenho mostra tracejado). Porta pode ter `coordenadas` (mm do canto superior esquerdo da
placa) e `guia` (dica de encaixe com fonte).

Campo opcional `curadoria`: nível de confiança da peça no acervo (ver `fiacao/curadoria.py`).

Campo opcional `revisao_candidatas` (lista de revisões): quando o usuário pede uma revisão que não tem
entrada própria, `Catalogo.buscar` aceita a entrada cujas candidatas contêm essa revisão. Casamento exato
sempre tem prioridade; duas entradas casando é erro (`ErroCatalogo`).
"""

from __future__ import annotations

from pathlib import Path

from . import curadoria, schema_validate
from .i18n import tr
from .util import ler_json

RAIZ = Path(__file__).resolve().parent.parent
DIR_CATALOGO = RAIZ / "catalog"
CAMINHO_SCHEMA = RAIZ / "schema" / "build.schema.json"

CAMPOS_ENTRADA = {"marca", "modelo", "revisao", "tipo", "nome", "sources", "portas"}
# Dados do desenho em escala (layout). O `montar` só os copia para o build quando o build usa o layout em escala
# (ver text_pipeline._usa_layout); assim um build antigo continua com os mesmos bytes.
CAMPOS_LAYOUT = (
    "nome_curto", "form_factor", "ilustracao", "dimensoes_mm", "tamanho_mm", "iluminacao", "montagens",
    "arquitetura", "arquitetura_fonte", "controladora_posicao", "gpu_max_mm", "cooler_max_mm", "painel_frontal", "potencia_w", "potencia_recomendada_w", "modular", "pontos_ref", "fotos",
    "conectores_energia",
)
CAMPOS_OPCIONAIS = {"revisao_candidatas", "curadoria", *CAMPOS_LAYOUT}


def fontes_do_layout(obj: dict) -> list[str]:
    """Ids de fonte citados pelos campos de layout de um componente/entrada (medidas, montagens, ilustração, guias)."""
    ids: set[str] = set()
    for campo in ("dimensoes_mm", "ilustracao", "gpu_max_mm", "cooler_max_mm", "painel_frontal", "controladora_posicao", "potencia_w", "potencia_recomendada_w",
                  "conectores_energia"):
        v = obj.get(campo)
        if isinstance(v, dict) and v.get("fonte"):
            ids.add(v["fonte"])
    for m in obj.get("montagens") or []:
        if m.get("fonte"):
            ids.add(m["fonte"])
        if isinstance(m.get("posicao"), dict) and m["posicao"].get("fonte"):
            ids.add(m["posicao"]["fonte"])
    for f in obj.get("fotos") or []:
        if isinstance(f, dict) and f.get("fonte"):
            ids.add(f["fonte"])
    if obj.get("arquitetura_fonte"):
        ids.add(obj["arquitetura_fonte"])
    for v in (obj.get("pontos_ref") or {}).values():
        if isinstance(v, dict) and v.get("fonte"):
            ids.add(v["fonte"])
    for p in obj.get("portas") or []:
        g = p.get("guia")
        if isinstance(g, dict) and g.get("fonte"):
            ids.add(g["fonte"])
    return sorted(ids)


class ErroCatalogo(Exception):
    pass


def normalizar(texto) -> str:
    if texto is None:
        return ""
    return " ".join(str(texto).lower().split())


def chave(marca, modelo, revisao) -> str:
    return "|".join((normalizar(marca), normalizar(modelo), normalizar(revisao)))


def carregar_schema() -> dict:
    return ler_json(CAMINHO_SCHEMA)


class Catalogo:
    def __init__(self, entradas: dict[str, dict], origem: dict[str, str] | None = None):
        self._entradas = entradas
        self._origem = origem or {}

    def buscar(self, marca, modelo, revisao=None) -> dict | None:
        """Entrada exata `marca|modelo|revisao`; senão, a que lista a revisão em `revisao_candidatas`.

        Levanta `ErroCatalogo` se mais de uma entrada casar por candidatas.
        """
        exata = self._entradas.get(chave(marca, modelo, revisao))
        if exata is not None:
            return exata
        rev = normalizar(revisao)
        if not rev:
            return None
        prefixo = f"{normalizar(marca)}|{normalizar(modelo)}|"
        achadas = [
            k
            for k in sorted(self._entradas)
            if k.startswith(prefixo)
            and "|" not in k[len(prefixo):]
            and rev in {normalizar(c) for c in self._entradas[k].get("revisao_candidatas", [])}
        ]
        if len(achadas) > 1:
            nomes = ", ".join(self._origem.get(k, k) for k in achadas)
            raise ErroCatalogo(tr(
                "Mais de uma entrada do catálogo casa com {marca} {modelo} rev. {revisao}: {nomes}. "
                "Informe a revisão exata ou corrija o catálogo.", marca=marca, modelo=modelo, revisao=revisao, nomes=nomes
            ))
        return self._entradas[achadas[0]] if achadas else None

    def chaves(self) -> list[str]:
        return sorted(self._entradas)

    def __len__(self) -> int:
        return len(self._entradas)


def _validar_entrada(entrada: dict, arquivo: str, schema: dict) -> None:
    if not isinstance(entrada, dict):
        raise ErroCatalogo(tr("{arquivo}: o catálogo deve ser um objeto JSON", arquivo=arquivo))
    faltam = CAMPOS_ENTRADA - set(entrada)
    extras = set(entrada) - CAMPOS_ENTRADA - CAMPOS_OPCIONAIS
    if faltam:
        raise ErroCatalogo(tr("{arquivo}: faltam campos {campos}", arquivo=arquivo, campos=sorted(faltam)))
    if extras:
        raise ErroCatalogo(tr("{arquivo}: campos desconhecidos {campos}", arquivo=arquivo, campos=sorted(extras)))
    erros = []
    defs = {"$defs": schema["$defs"]}
    for nome_def, lista, base in (("Port", entrada["portas"], "$.portas"), ("Source", entrada["sources"], "$.sources")):
        if not isinstance(lista, list):
            raise ErroCatalogo(tr("{arquivo}: '{campo}' deve ser lista", arquivo=arquivo, campo=base[2:]))
        validador = schema_validate.Validador({**defs, "$ref": f"#/$defs/{nome_def}"})
        for i, item in enumerate(lista):
            for e in validador.validar(item):
                erros.append(f"{arquivo}: {base}[{i}]{e.caminho[1:]}: {e.mensagem}")
    tipos = schema["$defs"]["Component"]["properties"]["tipo"]["enum"]
    if entrada["tipo"] not in tipos:
        erros.append(tr("{arquivo}: tipo '{tipo}' fora de {tipos}", arquivo=arquivo, tipo=entrada['tipo'], tipos=tipos))
    extras_layout = {k: entrada[k] for k in CAMPOS_LAYOUT if k in entrada}
    if extras_layout:
        validador = schema_validate.Validador({**defs, "$ref": "#/$defs/Component"})
        falso = {"id": "catalogo", "tipo": entrada["tipo"], "marca": "m", "modelo": "m", "revisao": None, "firmware": None,
                 "catalogo": "encontrado", "portas": [], **extras_layout}
        for e in validador.validar(falso):
            erros.append(f"{arquivo}: {e.caminho[2:] or '$'}: {e.mensagem}")
    ids_fonte = {x["id"] for x in entrada["sources"] if isinstance(x, dict) and "id" in x}
    for f in fontes_do_layout(entrada):
        if f not in ids_fonte:
            erros.append(tr("{arquivo}: a fonte '{f}' citada por um dado de layout não existe em 'sources'", arquivo=arquivo, f=f))
    ids = [p["id"] for p in entrada["portas"] if isinstance(p, dict) and "id" in p]
    if len(ids) != len(set(ids)):
        erros.append(tr("{arquivo}: ids de porta repetidos", arquivo=arquivo))
    if "revisao_candidatas" in entrada:
        cands = entrada["revisao_candidatas"]
        if not isinstance(cands, list) or not all(isinstance(c, str) and c.strip() for c in cands):
            erros.append(tr("{arquivo}: 'revisao_candidatas' deve ser lista de textos não vazios", arquivo=arquivo))
    if "curadoria" in entrada:
        erros.extend(curadoria.validar(entrada["curadoria"], arquivo))
    if erros:
        raise ErroCatalogo("\n".join(erros))


def montar_catalogo(pares, schema: dict | None = None) -> Catalogo:
    """Valida uma lista de (nome_do_arquivo, entrada) e devolve o catálogo. Chave repetida e fonte
    de mesmo id com conteúdo diferente são erro (`ErroCatalogo`)."""
    schema = schema or carregar_schema()
    entradas: dict[str, dict] = {}
    origem: dict[str, str] = {}
    fontes: dict[str, tuple[dict, str]] = {}
    for nome, entrada in pares:
        _validar_entrada(entrada, nome, schema)
        k = chave(entrada["marca"], entrada["modelo"], entrada["revisao"])
        if k in entradas:
            raise ErroCatalogo(tr("{nome}: chave '{k}' repetida (já em {origem})", nome=nome, k=k, origem=origem[k]))
        for s in entrada["sources"]:
            if s["id"] in fontes and fontes[s["id"]][0] != s:
                raise ErroCatalogo(tr("{nome}: a fonte '{id}' difere da definição em {outro}", nome=nome, id=s['id'],
                                      outro=fontes[s['id']][1]))
            fontes.setdefault(s["id"], (s, nome))
        entradas[k] = entrada
        origem[k] = nome
    return Catalogo(entradas, origem)


def carregar(diretorio=None, schema: dict | None = None) -> Catalogo:
    """Lê todos os `*.json` do diretório (ordem alfabética). Chave repetida é erro."""
    diretorio = Path(diretorio) if diretorio is not None else DIR_CATALOGO
    pares = [(arq.name, ler_json(arq)) for arq in sorted(diretorio.glob("*.json"))]
    return montar_catalogo(pares, schema)
