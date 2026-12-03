"""Níveis de confiança de uma peça do acervo (bloco `curadoria`, docs/ESTRATEGIA_GLOBAL.md 3.4).

Na ficha do acervo (catalog/*.json ou pecas/*.json do repositório do acervo):

    "curadoria": {
      "nivel": "pendente" | "confirmado" | "curado" | "divergente",
      "montagens": [{"aceite_sha256": "<64 hex>", "data": "AAAA-MM-DD"}],   # montagens que mandaram os mesmos fatos
      "divergencias": [{"aceite_sha256", "data", "conflitos": [...], "entrada": {...}}],
      "revisao": {"revisor": "...", "data": "AAAA-MM-DD"},                  # só em curado
      "historico": [{"data", "evento", "aceite_sha256"?, "detalhe"?}]
    }

Sem o bloco: semente do acervo, conferida pelo mantenedor contra o manual. Vale como `curado` (o mapa não muda).

No build, o componente leva só `{"nivel", "montagens": N}` e só quando o nível pede atenção ou dá crédito
(pendente, confirmado, divergente). Curado e semente não levam nada: um build de peça curada é igual ao de antes.
"""
from __future__ import annotations

import re

from .i18n import tr

NIVEIS = ("pendente", "confirmado", "curado", "divergente")
MIN_CONFIRMADO = 2  # montagens independentes com os mesmos fatos
EVENTOS = ("entrada", "confirmacao", "divergencia", "diferenca_sem_conflito", "revisao", "adotada_divergencia")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def nivel_no_build(entrada: dict | None) -> dict | None:
    """O que vai para o componente do build: `{"nivel", "montagens"}` ou None (semente, curado ou fora do acervo)."""
    if not entrada or "curadoria" not in entrada:
        return None
    c = entrada["curadoria"]
    if c["nivel"] == "curado":
        return None
    return {"nivel": c["nivel"], "montagens": len(c.get("montagens") or [])}


def validar(cur, arquivo: str) -> list[str]:
    """Erros de forma do bloco `curadoria` de uma ficha (lista vazia = ok)."""
    erros: list[str] = []

    def erro(msg, **kw):
        erros.append(f"{arquivo}: curadoria: " + tr(msg, **kw))

    if not isinstance(cur, dict):
        erro("deve ser um objeto")
        return erros
    extras = set(cur) - {"nivel", "montagens", "divergencias", "revisao", "historico"}
    if extras:
        erro("campos desconhecidos {campos}", campos=sorted(extras))
    if cur.get("nivel") not in NIVEIS:
        erro("nível '{nivel}' fora de {niveis}", nivel=cur.get("nivel"), niveis=list(NIVEIS))
    vistos: set[str] = set()
    for campo in ("montagens", "divergencias"):
        lista = cur.get(campo, [])
        if not isinstance(lista, list):
            erro("'{campo}' deve ser lista", campo=campo)
            continue
        for item in lista:
            sha = item.get("aceite_sha256") if isinstance(item, dict) else None
            if not isinstance(sha, str) or not _SHA.match(sha) or not _DATA.match(str(item.get("data", ""))):
                erro("item de '{campo}' sem aceite_sha256 (64 hex) e data AAAA-MM-DD", campo=campo)
                continue
            if sha in vistos:
                erro("a montagem {sha} aparece mais de uma vez", sha=sha[:12])
            vistos.add(sha)
            if campo == "divergencias" and not isinstance(item.get("entrada"), dict):
                erro("divergência {sha} sem a entrada enviada", sha=sha[:12])
    nivel = cur.get("nivel")
    n = len(cur.get("montagens") or []) if isinstance(cur.get("montagens"), list) else 0
    if nivel == "pendente" and n >= MIN_CONFIRMADO:
        erro("pendente com {n} montagens iguais: deveria ser confirmado", n=n)
    if nivel == "confirmado" and n < MIN_CONFIRMADO:
        erro("confirmado com {n} montagem(ns): precisa de {m}", n=n, m=MIN_CONFIRMADO)
    if nivel == "divergente" and not cur.get("divergencias"):
        erro("divergente sem divergências registradas")
    if "revisao" in cur and nivel == "curado":  # curado sem revisao = semente (conferida pelo mantenedor)
        rev = cur["revisao"]
        if not isinstance(rev, dict) or not str(rev.get("revisor", "")).strip() or not _DATA.match(str(rev.get("data", ""))):
            erro("revisao precisa de revisor e data AAAA-MM-DD")
    elif "revisao" in cur:
        erro("'revisao' só existe em peça curada")
    for h in cur.get("historico") or []:
        if not isinstance(h, dict) or h.get("evento") not in EVENTOS or not _DATA.match(str(h.get("data", ""))):
            erro("item do histórico inválido: {h}", h=h)
    return erros
