"""Utilidades compartilhadas: JSON estável, leitura/escrita em UTF-8, ordenação canônica."""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path


def dumps_estavel(obj) -> str:
    """JSON determinístico: chaves ordenadas, indent=2, sem escapar acentos, newline final."""
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def escrever_texto(caminho, texto: str) -> None:
    """Grava em UTF-8 com quebras LF (bytes iguais em qualquer sistema)."""
    p = Path(caminho)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(texto.encode("utf-8"))


def _rejeita_constante(nome):
    raise ValueError(f"constante JSON não permitida: {nome}")


def carregar_json_texto(texto: str):
    return json.loads(texto, parse_constant=_rejeita_constante)


def ler_json(caminho):
    dados = Path(caminho).read_bytes().decode("utf-8-sig")
    return carregar_json_texto(dados)


def canonicalizar(build: dict) -> dict:
    """Cópia do build com listas ordenadas por id (menos as que têm ordem semântica).

    `chains[].dispositivos` e `bios_rules[].caminho_menu` mantêm a ordem original.
    """
    b = copy.deepcopy(build)
    for chave in ("sources", "components", "connections", "chains", "bios_rules"):
        if isinstance(b.get(chave), list):
            b[chave] = sorted(b[chave], key=lambda x: x.get("id", ""))
    for comp in b.get("components", []):
        if isinstance(comp.get("portas"), list):
            comp["portas"] = sorted(comp["portas"], key=lambda x: x.get("id", ""))
    fans = (b.get("montagem") or {}).get("fans")
    if isinstance(fans, list):
        b["montagem"]["fans"] = sorted(fans, key=lambda x: x.get("id", ""))
    for regra in b.get("bios_rules", []):
        if isinstance(regra.get("bios_versoes"), list):
            regra["bios_versoes"] = sorted(set(regra["bios_versoes"]))
    return b


def para_decimal(x) -> Decimal:
    """Converte int/float JSON em Decimal exato (via repr), para somas sem erro binário."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, int):
        return Decimal(x)
    return Decimal(repr(x))


def fmt_decimal(d: Decimal) -> str:
    """Número no idioma atual (vírgula decimal em pt-BR, ponto em inglês), sem zeros à direita."""
    from .i18n import decimal_sep
    s = format(d.normalize(), "f")
    return s.replace(".", decimal_sep())
