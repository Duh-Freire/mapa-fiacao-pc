"""Relatório: aviso fixo, procedência (número sempre com fonte), nada de "OK" para carga indeterminada."""

import json
import re
import unittest

import base
from fiacao import report

# número seguido de V ou A (tensão/corrente): "12 V", "8,5 A"
RE_NUMERO_ELETRICO = re.compile(r"(?<![\w.])\d+(?:,\d+)?\s?(?:V|A)(?![\w])")


def md_de(build):
    return report.para_markdown(report.montar_dados(build))


class TestRelatorio(unittest.TestCase):
    def setUp(self):
        self.sky = md_de(base.carregar_fixture("sky_two.json"))
        self.sobrecarga_build = base.carregar_fixture("sobrecarga_led.json")
        self.sobrecarga = md_de(self.sobrecarga_build)

    def test_aviso_fixo_no_topo(self):
        for md in (self.sky, self.sobrecarga):
            topo = md.split("## Resumo")[0]
            self.assertIn(
                "Confira este mapa com os manuais antes de ligar o PC. Itens 'não verificado' não têm fonte.", topo
            )

    def test_secoes_na_ordem_do_design(self):
        titulos = [l for l in self.sky.splitlines() if l.startswith("## ")]
        self.assertEqual(
            titulos,
            ["## Resumo", "## Ligação ponto a ponto", "## Cadeias", "## O que foi conferido", "## Alertas", "## Regras de BIOS",
             "## Fontes e dados não verificados"],
        )
        self.assertIn("| # | Cabo | Sai de | Vai para | Situação | Nota |", self.sky)

    def test_resumo_conta_severidades_e_nao_verificados(self):
        d = report.montar_dados(base.carregar_fixture("sky_two.json"))
        r = d["resumo"]
        self.assertEqual(r["erros"], 0)
        self.assertEqual(r["avisos"] + r["indeterminados"], len(d["alertas"]))
        self.assertEqual(r["valores_nao_verificados"], sum(len(n["campos"]) for n in d["nao_verificados"]))
        self.assertGreater(r["valores_nao_verificados"], 0)
        self.assertIn(f"- INDETERMINADO: {r['indeterminados']}", self.sky)

    def test_numero_eletrico_nunca_aparece_sem_fonte(self):
        for nome, md in (("sky_two", self.sky), ("sobrecarga", self.sobrecarga)):
            for linha in md.splitlines():
                if RE_NUMERO_ELETRICO.search(linha):
                    self.assertIn("fonte", linha.lower(), f"{nome}: número sem fonte: {linha}")

    def test_nunca_escreve_ok(self):
        for md in (self.sky, self.sobrecarga):
            self.assertIsNone(re.search(r"\bOK\b", md))
            self.assertIsNone(re.search(r"\bok\b", md, re.I))

    def test_carga_indeterminada_nao_e_apresentada_como_boa(self):
        secao = self.sky.split("## Cadeias")[1].split("## Alertas")[0]
        self.assertIn("indeterminada: faltam", secao)
        self.assertNotIn("dentro do limite", secao)

    def test_dado_sintetico_no_topo(self):
        topo = self.sobrecarga.split("## Resumo")[0]
        self.assertIn("DADO_SINTETICO", topo)
        self.assertNotIn("DADO_SINTETICO", self.sky.split("## Alertas")[0])

    def test_cadeia_determinada_mostra_carga_limite_e_fonte(self):
        secao = self.sobrecarga.split("## Cadeias")[1].split("## Alertas")[0]
        self.assertIn("12 A somados contra limite de 10 A", secao)
        self.assertIn("fonte: teste-sintetico", secao)
        self.assertIn("ERRO: carga acima do limite", secao)

    def test_cadeia_baixa_e_aviso_dentro_do_limite(self):
        b = base.carregar_fixture("sobrecarga_led.json")
        for comp in b["components"]:
            if comp["id"].startswith("led"):
                comp["portas"][0]["consumo_a"]["valor"] = 1.5
        self.assertIn("carga dentro do limite (até 80%)", md_de(b))

    def test_json_do_relatorio(self):
        d = report.montar_dados(base.carregar_fixture("sky_two.json"))
        j = json.loads(report.para_json(d))
        self.assertEqual(
            sorted(j),
            ["alertas", "aviso_fixo", "build", "cadeias", "conexoes", "conferencias", "dado_sintetico", "fontes",
             "nao_verificados", "portas_livres", "regras_bios", "resumo"],
        )
        self.assertEqual(len(j["conexoes"]), 18)
        self.assertTrue(report.para_json(d).endswith("}\n"))

    def test_barra_na_celula_e_escapada(self):
        b = base.carregar_fixture("sky_two.json")
        b["connections"][0]["cabo"] = "a|b"
        self.assertIn("a\\|b", md_de(b))


if __name__ == "__main__":
    unittest.main()
