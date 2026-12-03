"""Idioma da saída (mapa, alertas, relatório, terminal).

O texto-fonte é o português do Brasil, escrito no próprio código: `tr("Faltam {n} cabo(s) PCIe na fonte.", n=2)`.
- Em pt-BR, `tr` devolve o texto como está (com `.format` só quando há parâmetros): a saída em português não muda
  um byte.
- Em outro idioma, procura a tradução em `fiacao/i18n/<idioma>/*.json` (todos os arquivos da pasta, juntos; chave =
  texto em português, valor = tradução). Sem tradução, usa o português e anota em `faltando` (os testes exigem zero
  faltas nos mapas de exemplo).

Textos que vêm do catálogo (guias de porta, nomes) passam pelo mesmo `tr`: a tradução de uma frase vale para todas
as fichas que a usam. O idioma vale para o contexto atual (`usar`), não para o processo inteiro.
"""
from __future__ import annotations

import contextvars
import json
from contextlib import contextmanager
from pathlib import Path

PADRAO = "pt-BR"
IDIOMAS = ("pt-BR", "en")
PASTA = Path(__file__).resolve().parent

_idioma: contextvars.ContextVar[str] = contextvars.ContextVar("idioma", default=PADRAO)
_CATALOGOS: dict[str, dict[str, str]] = {}
faltando: set[str] = set()


def idioma() -> str:
    return _idioma.get()


def portugues() -> bool:
    return _idioma.get() == PADRAO


@contextmanager
def usar(codigo: str | None):
    """Muda o idioma dentro do bloco `with`."""
    codigo = codigo or PADRAO
    if codigo not in IDIOMAS:
        raise ValueError(f"idioma desconhecido: {codigo} (conhecidos: {', '.join(IDIOMAS)})")
    token = _idioma.set(codigo)
    try:
        yield
    finally:
        _idioma.reset(token)


def catalogo(codigo: str) -> dict[str, str]:
    if codigo not in _CATALOGOS:
        tab: dict[str, str] = {}
        pasta = PASTA / codigo
        for arq in sorted(pasta.glob("*.json")) if pasta.is_dir() else []:
            dados = json.loads(arq.read_text(encoding="utf-8"))
            for k, v in dados.items():
                if k in tab and tab[k] != v:
                    raise ValueError(f"{arq.name}: tradução diferente para o mesmo texto: {k!r}")
                tab[k] = v
        _CATALOGOS[codigo] = tab
    return _CATALOGOS[codigo]


def tr(texto: str, **params) -> str:
    """Texto no idioma atual. `params` preenchem os campos `{nome}` (só quando há parâmetros, para que chaves
    literais, como CSS, não precisem de escape)."""
    cod = _idioma.get()
    if cod != PADRAO:
        t = catalogo(cod).get(texto)
        if t is None:
            faltando.add(texto)
        else:
            texto = t
    return texto.format(**params) if params else texto


def tr_dado(v):
    """Texto que vem dos dados (catálogo ou build: nome, nome curto, guia, legenda): traduz se houver tradução no
    catálogo do idioma; senão fica como está, sem entrar em `faltando` (o usuário escreve no idioma dele)."""
    if not isinstance(v, str) or not v or _idioma.get() == PADRAO:
        return v
    return catalogo(_idioma.get()).get(v, v)


def decimal_sep() -> str:
    """Separador decimal do idioma atual: vírgula em pt-BR, ponto em inglês."""
    return "," if _idioma.get() == PADRAO else "."
