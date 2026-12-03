"""Apoio dos testes: caminhos, builders mínimos e atalhos. (Não é um teste: o nome não casa com test*.py.)"""

import contextlib
import copy
import io
import os
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# a rodada não depende do acervo que a pessoa baixou (dados_locais/acervo): o montar usa só catalog/
os.environ["FIACAO_SEM_ACERVO"] = "1"
# nem o aviso de doação (config/doacao.json preenchido mudaria o stderr da CLI e o contador em dados_locais)
os.environ["FIACAO_SEM_DOACAO"] = "1"
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from fiacao import catalog, integrity, rules, schema_validate, text_pipeline  # noqa: E402
from fiacao.__main__ import main  # noqa: E402
from fiacao.util import ler_json  # noqa: E402

FIXTURES = RAIZ / "fixtures"
SCHEMA = catalog.carregar_schema()

NV = {"valor": None, "status": "nao_verificado", "fonte": None}


# ---- rodada rápida (tools/testar.py --rapido): os sorteios usam 5 sementes baratas que cobrem as duas arquiteturas de
# gabinete e os fans na lateral e no piso, com 6 a 11 conectores na placa. As placas de 13 e 14 conectores (até 26 s
# cada no roteador do protótipo) ficam para a rodada completa.
RAPIDO = os.environ.get("FIACAO_TESTES_RAPIDOS") == "1"
SEMENTES_RAPIDAS = (1, 2, 9, 12, 13)


def sementes(n):
    """As sementes de um teste de sorteio: todas as n na rodada completa, as rápidas que couberem na rodada rápida."""
    return [s for s in SEMENTES_RAPIDAS if s < n] if RAPIDO else list(range(n))


# ---- material de terceiros que fica fora do git (veja .gitignore e docs/PUBLICAR.md)
ARTE = RAIZ / "catalog" / "arte"
TEM_ARTE = ARTE.is_dir() and any(ARTE.glob("*.svg"))
precisa_da_arte = unittest.skipUnless(TEM_ARTE, "desenho da placa (catalog/arte/) fica fora do git: teste pulado")


def gravado(testcase, caminho):
    """Bytes de um mapa gravado em exemplos/. Os que embutem arte ou fotos ficam fora do git: sem eles, pula o teste."""
    if not caminho.exists():
        testcase.skipTest(f"{caminho.relative_to(RAIZ).as_posix()} fica fora do git (embute arte ou fotos): teste pulado")
    return caminho.read_bytes()


def verificado(valor, fonte="src-a"):
    return {"valor": valor, "status": "verificado", "fonte": fonte}


def nv():
    return copy.deepcopy(NV)


def porta(id, papel="header", tipo="fan_4pin_pwm", protocolo="pwm", tensao=None, limite=None, consumo=None,
          chaveado=True, **extra):
    p = {
        "id": id,
        "nome": id.upper(),
        "papel": papel,
        "tipo": tipo,
        "protocolo": protocolo,
        "tensao_v": tensao if tensao is not None else nv(),
        "corrente_max_a": limite if limite is not None else nv(),
        "consumo_a": consumo if consumo is not None else nv(),
        "chaveado": chaveado,
    }
    p.update(extra)
    return p


def componente(id, portas, tipo="outro", firmware=None, catalogo="manual", nome=None):
    return {
        "id": id,
        "tipo": tipo,
        "nome": nome or id,
        "marca": "Teste",
        "modelo": f"Modelo {id}",
        "revisao": None,
        "firmware": firmware,
        "catalogo": catalogo,
        "portas": portas,
    }


def ref(componente_id, porta_id):
    return {"componente": componente_id, "porta": porta_id}


def conexao(id, origem, destino, status="feito", cabo="cabo", **extra):
    c = {"id": id, "origem": ref(*origem), "destino": ref(*destino) if destino else None, "cabo": cabo, "status": status}
    c.update(extra)
    return c


FONTE_PADRAO = {
    "id": "src-a",
    "tipo": "padrao_industria",
    "descricao": "Fonte de teste (padrão de mercado)",
    "url": None,
    "pagina": None,
    "data_acesso": "2026-11-26",
}


def build_base():
    """Build mínimo válido: placa (fan1 12 V) <- ventoinha f1; sem alertas de ERRO."""
    return {
        "schema_version": "1.0",
        "build": {"id": "teste", "nome": "Teste", "data": "2026-11-26"},
        "sources": [copy.deepcopy(FONTE_PADRAO)],
        "components": [
            componente("placa", [porta("fan1", tensao=verificado(12)), porta("fan2", tensao=verificado(12))],
                       tipo="placa_mae", firmware={"tipo": "bios", "versao": "1.0"}),
            componente("f1", [porta("motor", papel="plugue", tensao=verificado(12))], tipo="fan"),
        ],
        "connections": [conexao("lig-001", ("f1", "motor"), ("placa", "fan1"))],
        "chains": [],
        "bios_rules": [],
    }


def build_cadeia():
    """Controladora com out1 (ARGB 5 V) e cadeia led1 -> led2 pela passagem."""
    def led(id, passagem=True):
        ps = [porta("argb", papel="plugue", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5), chaveado=True)]
        if passagem:
            ps.append(porta("pass", papel="passagem", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5)))
        return componente(id, ps)

    b = build_base()
    b["components"] = [
        componente("ctrl", [porta("out1", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5))], tipo="controladora"),
        led("led1"),
        led("led2", passagem=False),
    ]
    b["connections"] = [
        conexao("lig-001", ("led1", "argb"), ("ctrl", "out1")),
        conexao("lig-002", ("led2", "argb"), ("led1", "pass")),
    ]
    b["chains"] = [{"id": "ch1", "saida": ref("ctrl", "out1"), "dispositivos": ["led1", "led2"]}]
    return b


def carregar_fixture(nome):
    return ler_json(FIXTURES / nome)


def montar_texto(texto, diretorio_catalogo=None):
    cat = catalog.carregar(diretorio_catalogo)
    return text_pipeline.texto_para_build(texto, cat)


def montar_sky_two():
    return montar_texto((FIXTURES / "sky_two.txt").read_bytes().decode("utf-8"))


def alertas(build):
    return rules.avaliar(build)


def achar(lista, codigo, severidade=None, ref_=None):
    return [
        a for a in lista
        if a["codigo"] == codigo
        and (severidade is None or a["severidade"] == severidade)
        and (ref_ is None or ref_ in a["refs"])
    ]


def checar_valido(testcase, build):
    """Schema e integridade sem problemas."""
    testcase.assertEqual([str(e) for e in schema_validate.validar(build, SCHEMA)], [])
    testcase.assertEqual([str(p) for p in integrity.verificar(build)], [])


def fonte(id, tipo, **extra):
    """Fonte mínima válida; `extra` sobrescreve campos (url, pagina, arquivo, confianca, confirmado_por...)."""
    f = {"id": id, "tipo": tipo, "descricao": f"Fonte de teste {id}", "url": None, "pagina": None, "data_acesso": "2026-11-26"}
    f.update(extra)
    return f


def build_com_fonte(f, campo_valor=12):
    """build_base com a fonte `f` extra, sustentando a tensão (verificada) da porta placa.fan1."""
    b = build_base()
    b["sources"].append(f)
    b["components"][0]["portas"][0]["tensao_v"] = verificado(campo_valor, f["id"])
    return b


def rodar_cli(*args):
    """Roda a CLI em processo. Devolve (código, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            codigo = main(list(args))
        except SystemExit as exc:  # argparse
            codigo = exc.code
    return codigo, out.getvalue(), err.getvalue()
