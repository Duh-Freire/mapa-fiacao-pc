"""Validador mínimo de JSON Schema (só biblioteca padrão).

Cobre apenas o subconjunto usado em schema/build.schema.json:
`type` (inclusive lista), `properties`, `required`, `additionalProperties`, `enum`, `const`,
`items`, `minItems`, `pattern`, `minimum`, `anyOf` e `$ref` para `#/$defs/...`.

Palavras de anotação (`$schema`, `$id`, `title`, `description`) são aceitas e ignoradas;
`$defs` só guarda definições. Qualquer outra palavra-chave no schema é um ERRO
(`SchemaNaoSuportado`): nunca é ignorada em silêncio.

Os erros trazem o caminho JSON da instância, por exemplo `$.components[2].portas[0]`.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from .i18n import tr

ANOTACOES = frozenset({"$schema", "$id", "title", "description"})
VALIDACAO = frozenset(
    {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "enum",
        "const",
        "items",
        "minItems",
        "pattern",
        "minimum",
        "anyOf",
        "$ref",
    }
)
CONHECIDAS = ANOTACOES | VALIDACAO | {"$defs"}
TIPOS = frozenset({"object", "array", "string", "number", "integer", "boolean", "null"})


class SchemaNaoSuportado(Exception):
    """O schema usa algo fora do subconjunto implementado (ou está malformado)."""


class Erro(NamedTuple):
    caminho: str
    mensagem: str

    def __str__(self) -> str:
        return f"{self.caminho}: {self.mensagem}"


def _tipo_ok(valor: Any, tipo: str) -> bool:
    if tipo == "object":
        return isinstance(valor, dict)
    if tipo == "array":
        return isinstance(valor, list)
    if tipo == "string":
        return isinstance(valor, str)
    if tipo == "boolean":
        return isinstance(valor, bool)
    if tipo == "null":
        return valor is None
    if tipo == "number":
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    if tipo == "integer":
        if isinstance(valor, bool):
            return False
        return isinstance(valor, int) or (isinstance(valor, float) and valor.is_integer())
    raise SchemaNaoSuportado(f"tipo desconhecido: {tipo!r}")


def _nome_tipo(valor: Any) -> str:
    if valor is None:
        return "null"
    if isinstance(valor, bool):
        return "boolean"
    if isinstance(valor, dict):
        return "object"
    if isinstance(valor, list):
        return "array"
    if isinstance(valor, str):
        return "string"
    if isinstance(valor, (int, float)):
        return "number"
    return type(valor).__name__


def _igual(a: Any, b: Any) -> bool:
    """Igualdade estrita de JSON: True != 1, 1 == 1.0."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_igual(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_igual(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def _repr(valor: Any) -> str:
    if isinstance(valor, str):
        return repr(valor)
    if valor is None:
        return "null"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return str(valor)


class Validador:
    def __init__(self, schema: dict):
        if not isinstance(schema, dict):
            raise SchemaNaoSuportado("o schema deve ser um objeto JSON")
        self.raiz = schema
        self._verificar_schema(schema, "#")

    # ---------- checagem do próprio schema ----------
    def _resolver(self, ref: str, onde: str) -> dict:
        prefixo = "#/$defs/"
        if not (isinstance(ref, str) and ref.startswith(prefixo)):
            raise SchemaNaoSuportado(f"$ref não suportado em {onde}: {ref!r} (só '#/$defs/...')")
        nome = ref[len(prefixo):]
        defs = self.raiz.get("$defs")
        if not isinstance(defs, dict) or nome not in defs:
            raise SchemaNaoSuportado(f"$ref sem definição em {onde}: {ref!r}")
        return defs[nome]

    def _verificar_schema(self, s: Any, onde: str) -> None:
        if isinstance(s, bool):
            return
        if not isinstance(s, dict):
            raise SchemaNaoSuportado(f"subschema inválido em {onde}: esperado objeto")
        for k in s:
            if k not in CONHECIDAS:
                raise SchemaNaoSuportado(f"palavra-chave não suportada '{k}' em {onde}")
        if "type" in s:
            t = s["type"]
            lista = t if isinstance(t, list) else [t]
            if not lista or not all(isinstance(x, str) and x in TIPOS for x in lista):
                raise SchemaNaoSuportado(f"'type' inválido em {onde}: {t!r}")
        if "properties" in s:
            if not isinstance(s["properties"], dict):
                raise SchemaNaoSuportado(f"'properties' deve ser objeto em {onde}")
            for nome, sub in s["properties"].items():
                self._verificar_schema(sub, f"{onde}/properties/{nome}")
        if "required" in s:
            r = s["required"]
            if not (isinstance(r, list) and all(isinstance(x, str) for x in r)):
                raise SchemaNaoSuportado(f"'required' deve ser lista de strings em {onde}")
        if "additionalProperties" in s:
            self._verificar_schema(s["additionalProperties"], f"{onde}/additionalProperties")
        if "enum" in s and not isinstance(s["enum"], list):
            raise SchemaNaoSuportado(f"'enum' deve ser lista em {onde}")
        if "items" in s:
            self._verificar_schema(s["items"], f"{onde}/items")
        if "minItems" in s:
            m = s["minItems"]
            if not (isinstance(m, int) and not isinstance(m, bool) and m >= 0):
                raise SchemaNaoSuportado(f"'minItems' inválido em {onde}")
        if "pattern" in s:
            try:
                re.compile(s["pattern"])
            except (re.error, TypeError) as exc:
                raise SchemaNaoSuportado(f"'pattern' inválido em {onde}: {exc}") from exc
        if "minimum" in s:
            m = s["minimum"]
            if not (isinstance(m, (int, float)) and not isinstance(m, bool)):
                raise SchemaNaoSuportado(f"'minimum' inválido em {onde}")
        if "anyOf" in s:
            a = s["anyOf"]
            if not (isinstance(a, list) and a):
                raise SchemaNaoSuportado(f"'anyOf' deve ser lista não vazia em {onde}")
            for i, sub in enumerate(a):
                self._verificar_schema(sub, f"{onde}/anyOf/{i}")
        if "$ref" in s:
            self._resolver(s["$ref"], onde)
        if "$defs" in s:
            if not isinstance(s["$defs"], dict):
                raise SchemaNaoSuportado(f"'$defs' deve ser objeto em {onde}")
            for nome, sub in s["$defs"].items():
                self._verificar_schema(sub, f"{onde}/$defs/{nome}")

    # ---------- validação ----------
    def validar(self, instancia: Any) -> list[Erro]:
        erros: list[Erro] = []
        self._validar(instancia, self.raiz, "$", erros)
        return erros

    def _validar(self, v: Any, s: Any, caminho: str, erros: list[Erro]) -> None:
        if s is True:
            return
        if s is False:
            erros.append(Erro(caminho, tr('valor não permitido')))
            return

        if "$ref" in s:
            self._validar(v, self._resolver(s["$ref"], caminho), caminho, erros)

        if "type" in s:
            t = s["type"]
            lista = t if isinstance(t, list) else [t]
            if not any(_tipo_ok(v, x) for x in lista):
                esperado = " ou ".join(lista)
                erros.append(Erro(caminho, tr('esperado tipo {esperado}, recebido {p1}', esperado=esperado, p1=_nome_tipo(v))))
                return  # o resto depende do tipo

        if "const" in s and not _igual(v, s["const"]):
            erros.append(Erro(caminho, tr('esperado o valor constante {p1}, recebido {p2}', p1=_repr(s['const']), p2=_repr(v))))

        if "enum" in s and not any(_igual(v, x) for x in s["enum"]):
            opcoes = ", ".join(_repr(x) for x in s["enum"])
            erros.append(Erro(caminho, tr('valor {p1} fora da lista permitida: {opcoes}', p1=_repr(v), opcoes=opcoes)))

        if "anyOf" in s:
            primeiros = []
            for sub in s["anyOf"]:
                sub_erros: list[Erro] = []
                self._validar(v, sub, caminho, sub_erros)
                if not sub_erros:
                    break
                primeiros.append(str(sub_erros[0]))
            else:
                detalhe = "; ".join(f"({i}) {m}" for i, m in enumerate(primeiros, 1))
                erros.append(Erro(caminho, tr('não satisfaz nenhuma alternativa: {detalhe}', detalhe=detalhe)))

        if isinstance(v, str) and "pattern" in s and re.search(s["pattern"], v) is None:
            erros.append(Erro(caminho, tr('texto {p1} não casa com o padrão {p2}', p1=_repr(v), p2=s['pattern'])))

        if isinstance(v, (int, float)) and not isinstance(v, bool) and "minimum" in s and v < s["minimum"]:
            erros.append(Erro(caminho, tr('valor {v} menor que o mínimo {p1}', v=v, p1=s['minimum'])))

        if isinstance(v, list):
            if "minItems" in s and len(v) < s["minItems"]:
                erros.append(Erro(caminho, tr('esperado ao menos {p1} item(ns), recebido {p2}', p1=s['minItems'], p2=len(v))))
            if "items" in s:
                for i, item in enumerate(v):
                    self._validar(item, s["items"], f"{caminho}[{i}]", erros)

        if isinstance(v, dict):
            props = s.get("properties", {})
            for nome in s.get("required", []):
                if nome not in v:
                    erros.append(Erro(f"{caminho}.{nome}", tr('propriedade obrigatória ausente')))
            for nome, sub in props.items():
                if nome in v:
                    self._validar(v[nome], sub, f"{caminho}.{nome}", erros)
            if "additionalProperties" in s:
                extra = s["additionalProperties"]
                for nome in sorted(k for k in v if k not in props):
                    if extra is False:
                        erros.append(Erro(f"{caminho}.{nome}", tr("propriedade não permitida '{nome}'", nome=nome)))
                    elif extra is not True:
                        self._validar(v[nome], extra, f"{caminho}.{nome}", erros)


def validar(instancia: Any, schema: dict) -> list[Erro]:
    """Valida `instancia` contra `schema`. Lista vazia = válido."""
    return Validador(schema).validar(instancia)
