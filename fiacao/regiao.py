"""Perfil de região: idioma, papel e estrutura do relatório.

| Perfil | Idioma | Papel (relatório / folhas) | Relatório |
| --- | --- | --- | --- |
| BR (padrão) | pt-BR | A4 / A3 | estrutura ABNT |
| US | en | Letter / Tabloid (Ledger) | neutro |
| INT | en | A4 / A3 | neutro |

O idioma é aplicado com `fiacao.i18n.usar`; o papel e a estrutura são lidos por quem desenha as folhas. Todas as
medidas continuam em mm.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager
from dataclasses import dataclass

from . import i18n


@dataclass(frozen=True)
class Papel:
    nome_texto: str          # papel do relatório (CSS @page size)
    nome_folha: str          # papel das folhas de desenho
    folha_mm: tuple          # (largura, altura) da folha de desenho, retrato


@dataclass(frozen=True)
class Perfil:
    codigo: str
    idioma: str
    papel: Papel
    abnt: bool


A4_A3 = Papel("A4", "A3", (297.0, 420.0))
LETTER_TABLOID = Papel("letter", "11in 17in", (279.4, 431.8))

PERFIS = {
    "BR": Perfil("BR", "pt-BR", A4_A3, True),
    "US": Perfil("US", "en", LETTER_TABLOID, False),
    "INT": Perfil("INT", "en", A4_A3, False),
}
PADRAO = "BR"

_perfil: contextvars.ContextVar[Perfil] = contextvars.ContextVar("perfil", default=PERFIS[PADRAO])


def atual() -> Perfil:
    return _perfil.get()


@contextmanager
def usar(codigo: str | None):
    """Perfil (e o idioma dele) dentro do bloco `with`."""
    codigo = (codigo or PADRAO).upper()
    if codigo not in PERFIS:
        raise ValueError(f"região desconhecida: {codigo} (conhecidas: {', '.join(PERFIS)})")
    p = PERFIS[codigo]
    token = _perfil.set(p)
    try:
        with i18n.usar(p.idioma):
            yield p
    finally:
        _perfil.reset(token)
