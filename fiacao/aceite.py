"""Termo de conferência (aceite): hash do build, itens do termo e verificação.

O `sha256` é a impressão digital do JSON canônico do build SEM o bloco `aceite`:
`json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`, em UTF-8. "Canônico" inclui
a ordem das listas por id (`util.canonicalizar`): os arquivos gerados pelo `montar` já saem assim, então para
eles o hash é exatamente o da receita acima; reordenar listas de um arquivo à mão não muda o hash,
mudar qualquer dado muda.

Nada aqui depende de relógio: a data e a hora do aceite são sempre informadas por quem chama.
"""

from __future__ import annotations

import copy
import hashlib
import json

from .i18n import tr
from .util import canonicalizar

SCHEMA_VERSAO_ACEITE = "1.1"
PAPEIS = ("montador", "usuario_final")
class _RotuloPapel(dict):
    """Rótulo do papel no idioma atual a cada leitura."""

    def __getitem__(self, k):
        return tr(super().__getitem__(k))


ROTULO_PAPEL = _RotuloPapel({"montador": "montador", "usuario_final": "usuário final"})

ESTADO_AUSENTE = "ausente"
ESTADO_VALIDO = "valido"
ESTADO_ALTERADO = "alterado"

CAMPOS_VALOR = ("tensao_v", "corrente_max_a", "consumo_a")

# Modelo fixo do termo (pt-BR simples). Não traz nome nem data: eles ficam nos campos do bloco `aceite`.
TEXTO_TERMO = (
    "TERMO DE CONFERÊNCIA DO MAPA DE FIAÇÃO\n"
    "\n"
    "Eu, o responsável identificado neste termo, declaro que:\n"
    "1. Conferi os dados deste mapa com as peças que tenho em mãos e com os manuais e páginas citados nas fontes.\n"
    "2. Entendo que os itens listados como \"não verificados\" não têm fonte e devem ser conferidos por mim antes de ligar o PC.\n"
    "3. Os dados que corrigi estão listados como corrigidos e passam a valer como observação minha.\n"
    "4. Entendo que este mapa precisa ser revisado antes de ligar o PC e que ele não substitui os manuais da placa, da fonte e das demais peças.\n"
    "5. Sei que, se qualquer dado for alterado depois deste termo, o código de verificação (SHA-256) deixa de bater "
    "e o mapa passa a mostrar \"dados alterados após o aceite\".\n"
    "6. Entendo que este mapa é um auxílio de conferência: não é laudo técnico, certificação nem garantia do fabricante, "
    "e não muda a responsabilidade do fabricante pelas peças nem a de quem prestou o serviço de montagem.\n"
    "7. Sei que o nome que informei fica só neste arquivo e que o programa não o envia ao acervo nem a ninguém.\n"
    "\n"
    "Termo versão 2 (03/12/2026). Natureza e limites: docs/legal/TERMO_DE_CONFERENCIA.md."
)


def termo() -> str:
    """Texto do termo no idioma atual (é esse texto que fica gravado no aceite: quem assina leu esse)."""
    return tr(TEXTO_TERMO)


def sem_aceite(build: dict) -> dict:
    """Cópia do build sem o bloco `aceite`."""
    b = copy.deepcopy(build)
    b.pop("aceite", None)
    return b


def json_canonico(build: dict) -> str:
    """O texto que entra no SHA-256 (build sem `aceite`, canônico)."""
    return json.dumps(canonicalizar(sem_aceite(build)), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def calcular_sha256(build: dict) -> str:
    return hashlib.sha256(json_canonico(build).encode("utf-8")).hexdigest()


def estado(build: dict) -> str:
    """'ausente' (sem aceite), 'valido' (hash confere) ou 'alterado' (hash diferente)."""
    aceite = build.get("aceite")
    if aceite is None:
        return ESTADO_AUSENTE
    return ESTADO_VALIDO if aceite["sha256"] == calcular_sha256(build) else ESTADO_ALTERADO


def itens_confirmados(build: dict) -> list[str]:
    """Ids das fontes confirmadas pelo usuário (`confirmado_por: usuario`), em ordem."""
    return sorted({s["id"] for s in build["sources"] if s.get("confirmado_por") == "usuario"})


def itens_nao_verificados(build: dict) -> list[str]:
    """Caminhos `componente.porta.campo` dos Valores `nao_verificado` que fazem falta, em ordem.

    Contam só as portas em uso e os campos que se aplicam (normas.aplicavel), depois do cruzamento com as normas."""
    from . import report, rules
    idx = rules.Indice(build)
    ef = idx.build
    em_uso = report.portas_em_uso(ef)
    caminhos = []
    for c in ef["components"]:
        for p in c["portas"]:
            if (c["id"], p["id"]) not in em_uso:
                continue
            for campo in CAMPOS_VALOR:
                if report.faz_falta(idx, c, p, campo):
                    caminhos.append(f"{c['id']}.{p['id']}.{campo}")
    return sorted(caminhos)


def criar(build: dict, responsavel: str, papel: str, data_hora: str, corrigidos: list[str] | None = None) -> dict:
    """Devolve uma cópia do build com `schema_version` 1.1 (1.2 se já for 1.2) e o bloco `aceite` preenchido.

    Um aceite anterior é substituído. O hash é calculado depois do bump de versão, sobre o build final.
    """
    if papel not in PAPEIS:
        raise ValueError(f"papel inválido: {papel!r} (use {' ou '.join(PAPEIS)})")
    novo = sem_aceite(build)
    if novo.get("schema_version") != "1.2":      # build do layout em escala (1.2) fica 1.2; o resto sobe para 1.1
        novo["schema_version"] = SCHEMA_VERSAO_ACEITE
    novo["aceite"] = {
        "responsavel": responsavel,
        "papel": papel,
        "data_hora": data_hora,
        "sha256": calcular_sha256(novo),
        "texto_termo": termo(),
        "itens_confirmados": itens_confirmados(novo),
        "itens_corrigidos": sorted(set(corrigidos or [])),
        "itens_nao_verificados": itens_nao_verificados(novo),
    }
    return novo
