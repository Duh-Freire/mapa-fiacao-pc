"""CLI (códigos de saída 0/1/2) e A10 (só biblioteca padrão)."""

import ast
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import base
from fiacao.__main__ import main


def rodar(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            codigo = main(list(args))
        except SystemExit as exc:  # argparse
            codigo = exc.code
    return codigo, out.getvalue(), err.getvalue()


SKY_TXT = str(base.FIXTURES / "sky_two.txt")
SKY_JSON = str(base.FIXTURES / "sky_two.json")
SOBRECARGA = str(base.FIXTURES / "sobrecarga_led.json")


class TestCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def escrever(self, nome, conteudo):
        p = self.tmp / nome
        p.write_text(conteudo, encoding="utf-8", newline="\n")
        return str(p)

    def test_montar_ok_sai_0_e_grava_json(self):
        saida = self.tmp / "b.json"
        codigo, _, err = rodar("montar", SKY_TXT, "-o", str(saida))
        self.assertEqual(codigo, 0, err)
        self.assertEqual(saida.read_bytes(), (base.FIXTURES / "sky_two.json").read_bytes())
        self.assertIn("0 ERRO", err)

    def test_montar_sem_o_escreve_no_stdout(self):
        codigo, out, _ = rodar("montar", SKY_TXT)
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(out)["build"]["id"], "sky-two")

    def test_montar_com_erro_eletrico_sai_1(self):
        txt = self.escrever(
            "erro.txt",
            'build t "T" 2026-11-26\n'
            "componente ctrl = Montech | GYPCB-22065B-1 | rev=null\n"
            "componente g1 = Montech | Fan de gabinete genérico | rev=null\n"
            'ligar g1.argb -> ctrl.fan1 | cabo="errado" | feito\n',
        )
        saida = self.tmp / "b.json"
        codigo, _, err = rodar("montar", txt, "-o", str(saida))
        self.assertEqual(codigo, 1)
        self.assertTrue(saida.exists())  # o build é válido; só tem ERRO elétrico
        self.assertIn("2 ERRO", err)

    def test_montar_texto_invalido_sai_2(self):
        txt = self.escrever("ruim.txt", 'build t "T" 2026-11-26\ncoisa nenhuma\n')
        saida = self.tmp / "b.json"
        codigo, _, err = rodar("montar", txt, "-o", str(saida))
        self.assertEqual(codigo, 2)
        self.assertIn("linha 2", err)
        self.assertFalse(saida.exists())

    def test_montar_integridade_invalida_sai_2(self):
        txt = self.escrever(
            "ruim.txt",
            'build t "T" 2026-11-26\n'
            "componente mb = MSI | B560M PRO-E | rev=null\n"
            'ligar mb.nao_existe -> mb.cpu_fan1 | cabo="x" | feito\n',
        )
        codigo, _, err = rodar("montar", txt, "-o", str(self.tmp / "b.json"))
        self.assertEqual(codigo, 2)
        self.assertIn("[integridade]", err)
        self.assertIn("$.connections[0].origem.porta", err)

    def test_montar_arquivo_inexistente_sai_2(self):
        self.assertEqual(rodar("montar", str(self.tmp / "nao_existe.txt"))[0], 2)

    def test_validar_ok_sai_0(self):
        codigo, out, _ = rodar("validar", SKY_JSON)
        self.assertEqual(codigo, 0)
        self.assertIn("Schema: válido. Integridade: válida.", out)
        self.assertIn("PENDENTE", out)

    def test_validar_sobrecarga_sai_1(self):
        codigo, out, _ = rodar("validar", SOBRECARGA)
        self.assertEqual(codigo, 1)
        self.assertIn("SOBRECARGA", out)

    def test_validar_schema_invalido_sai_2_com_caminho(self):
        b = base.carregar_fixture("sky_two.json")
        b["components"][0]["portas"][0]["papel"] = "ventoinha"
        p = self.escrever("b.json", json.dumps(b))
        codigo, _, err = rodar("validar", p)
        self.assertEqual(codigo, 2)
        self.assertIn("[schema] $.components[0].portas[0].papel", err)

    def test_validar_integridade_invalida_sai_2(self):
        b = base.carregar_fixture("sky_two.json")
        b["components"][0]["portas"][0]["corrente_max_a"] = {"valor": 3, "status": "nao_verificado", "fonte": None}
        codigo, _, err = rodar("validar", self.escrever("b.json", json.dumps(b)))
        self.assertEqual(codigo, 2)
        self.assertIn("[integridade] [I3]", err)

    def test_validar_json_quebrado_ou_ausente_sai_2(self):
        self.assertEqual(rodar("validar", self.escrever("q.json", "{ nao é json"))[0], 2)
        self.assertEqual(rodar("validar", str(self.tmp / "nada.json"))[0], 2)

    def test_relatorio_sky_two_sai_0(self):
        md, js = self.tmp / "r.md", self.tmp / "r.json"
        codigo, _, err = rodar("relatorio", SKY_JSON, "-o", str(md), "--json", str(js))
        self.assertEqual(codigo, 0, err)
        self.assertEqual(md.read_bytes(), (base.RAIZ / "exemplos" / "sky_two" / "sky_two_relatorio.md").read_bytes())
        self.assertEqual(json.loads(js.read_text(encoding="utf-8"))["resumo"]["erros"], 0)

    def test_relatorio_com_erro_sai_1_mas_gera(self):
        md = self.tmp / "r.md"
        codigo, _, _ = rodar("relatorio", SOBRECARGA, "-o", str(md))
        self.assertEqual(codigo, 1)
        self.assertIn("DADO_SINTETICO", md.read_text(encoding="utf-8"))

    def test_relatorio_entrada_invalida_sai_2_sem_gerar(self):
        md = self.tmp / "r.md"
        codigo, _, _ = rodar("relatorio", self.escrever("q.json", "[]"), "-o", str(md))
        self.assertEqual(codigo, 2)
        self.assertFalse(md.exists())

    def test_sem_subcomando_sai_2(self):
        self.assertEqual(rodar()[0], 2)


class TestA10SoBibliotecaPadrao(unittest.TestCase):
    def test_pacote_e_testes_importam_so_stdlib(self):
        stdlib = set(sys.stdlib_module_names)
        # módulos do próprio projeto; "escala", "geometria" e "verificador" são de prototipo/ (stdlib pura);
        # "sintetico" e "test_rules_layout" são apoio dos testes do layout; "gerador_pdf" gera PDFs sintéticos e
        # "tools" é o pacote do extrator de conectores (tools/extrator_pdf, stdlib pura)
        proprios = {"fiacao", "base", "escala", "geometria", "roteador", "verificador", "sintetico", "test_rules_layout",
                    "gerador_pdf", "tools"}
        for pasta in (base.RAIZ / "fiacao", base.RAIZ / "fiacao" / "layout", base.RAIZ / "tests", base.RAIZ / "tools",
                      base.RAIZ / "tools" / "extrator_pdf"):
            for arq in sorted(pasta.glob("*.py")):
                arvore = ast.parse(arq.read_text(encoding="utf-8"))
                for no in ast.walk(arvore):
                    nomes = []
                    if isinstance(no, ast.Import):
                        nomes = [a.name.split(".")[0] for a in no.names]
                    elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
                        nomes = [no.module.split(".")[0]]
                    for n in nomes:
                        if n == "jsonschema":
                            # só aceito dentro de um try/except no teste opcional
                            self.assertEqual(arq.name, "test_schema_validate.py")
                            continue
                        self.assertTrue(n in stdlib or n in proprios, f"{arq.name}: import fora da stdlib: {n}")


if __name__ == "__main__":
    unittest.main()
