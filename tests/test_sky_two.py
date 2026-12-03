"""A1 e A2: fixture ouro Sky Two (texto -> build -> relatório)."""

import unittest

import base
from base import achar
from fiacao import report
from fiacao.util import dumps_estavel


def _build():
    return base.carregar_fixture("sky_two.json")


class TestSkyTwoBuild(unittest.TestCase):
    def test_a1_build_valido_no_schema_e_na_integridade(self):
        base.checar_valido(self, _build())

    def test_json_commitado_e_o_que_o_montar_gera(self):
        gerado = dumps_estavel(base.montar_sky_two())
        commitado = (base.FIXTURES / "sky_two.json").read_bytes().decode("utf-8")
        self.assertEqual(gerado, commitado)

    def test_componentes_e_portas_vem_do_catalogo(self):
        b = _build()
        comps = {c["id"]: c for c in b["components"]}
        self.assertEqual(sorted(comps), ["bomba", "botao", "ctrl", "fonte", "g1", "g2", "g3", "g4", "mb", "r1", "r2"])
        self.assertTrue(all(c["catalogo"] == "encontrado" for c in comps.values()))
        self.assertEqual(comps["mb"]["firmware"], {"tipo": "bios", "versao": "2.D1"})
        self.assertEqual(len(comps["ctrl"]["portas"]), 16)

    def test_nenhum_valor_eletrico_inventado(self):
        b = _build()
        for c in b["components"]:
            for p in c["portas"]:
                for campo in ("corrente_max_a", "consumo_a"):
                    self.assertEqual(p[campo], {"valor": None, "status": "nao_verificado", "fonte": None})
                if p["tensao_v"]["status"] == "verificado":
                    self.assertIn(p["tensao_v"]["valor"], (5, 12))
                    self.assertIn(p["tensao_v"]["fonte"], ("intel-4pin-pwm", "argb-3pin-5v", "obs-seta-5v-controladora"))
        self.assertNotIn("teste_sintetico", {s["tipo"] for s in b["sources"]})

    def test_cadeia_da_out5(self):
        b = _build()
        self.assertEqual(b["chains"], [{"id": "ch-out5", "saida": {"componente": "ctrl", "porta": "out5"},
                                        "dispositivos": ["r1", "r2", "bomba"]}])

    def test_regra_de_bios_pendente(self):
        (r,) = _build()["bios_rules"]
        self.assertEqual((r["componente"], r["status"], r["bios_versoes"]), ("mb", "pendente", ["2.D1"]))
        self.assertEqual(r["caminho_menu"], ["Hardware Monitor", "SYS_FAN1"])
        self.assertEqual((r["configuracao"], r["valor"]), ("Modo", "PWM"))
        self.assertEqual(r["fonte"], "obs-mapa-sky-two")


class TestSkyTwoAlertas(unittest.TestCase):
    def setUp(self):
        self.al = base.alertas(_build())

    def test_a2_pendente_do_bios_do_sys_fan1(self):
        a = achar(self.al, "PENDENTE", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("SYS_FAN1", a[0]["mensagem"])
        self.assertIn("mb", a[0]["refs"])

    def test_a2_sobrecarga_indeterminada_na_out5(self):
        a = achar(self.al, "SOBRECARGA", ref_="ctrl.out5")
        self.assertEqual([x["severidade"] for x in a], ["INDETERMINADO"])
        for r in ("r1.argb", "r2.argb", "bomba.argb"):
            self.assertIn(r, a[0]["refs"])
        self.assertFalse([x for x in achar(self.al, "SOBRECARGA") if x["severidade"] != "INDETERMINADO"])

    def test_a2_nenhum_erro(self):
        self.assertEqual([a for a in self.al if a["severidade"] == "ERRO"], [])

    def test_a2_ocupacao_silenciosa(self):
        self.assertEqual(achar(self.al, "OCUPACAO"), [])

    def test_outros_alertas_esperados(self):
        self.assertEqual(len(achar(self.al, "PONTA_SOLTA", "AVISO")), 1)
        self.assertEqual(len(achar(self.al, "POLARIDADE", "AVISO")), 7)  # as 7 ligações ARGB
        self.assertEqual(achar(self.al, "CATALOGO_AUSENTE"), [])
        self.assertEqual(achar(self.al, "DADO_SINTETICO"), [])
        self.assertEqual(achar(self.al, "BIOS_VERSAO"), [])  # regra conferida na 2.D1, placa na 2.D1
        self.assertEqual(achar(self.al, "TIPO"), [])
        # ARGB: 5 V (plugue) em 5 V (saída): sem TENSAO; as demais ligações ficam INDETERMINADO
        self.assertFalse(achar(self.al, "TENSAO", "ERRO"))
        tensao_ref = {a["refs"][0] for a in achar(self.al, "TENSAO", "INDETERMINADO")}
        self.assertNotIn("lig-014", tensao_ref)  # r1.argb -> ctrl.out5


# Tabela "Ligação ponto a ponto" do mapa: linha -> [(origem, destino)] esperado no modelo
LINHAS_DO_MAPA = {
    1: [("ctrl.power_in", "fonte.sata1")],
    2: [("ctrl.pwm_in", "mb.cpu_fan1")],
    3: [("bomba.motor", "mb.sys_fan1")],
    4: [("r1.motor", "ctrl.fan6"), ("r2.motor", "ctrl.fan5")],
    5: [(f"g{n}.motor", f"ctrl.fan{n}") for n in range(1, 5)],
    6: [(f"g{n}.argb", f"ctrl.out{n}") for n in range(1, 5)],
    7: [("r1.argb", "ctrl.out5"), ("r2.argb", "r1.argb_passagem")],
    8: [("bomba.argb", "r2.argb_passagem")],
    10: [("botao.sw", "ctrl.fan_led_sw")],
    11: [("ctrl.argb_in", None)],
}


class TestSkyTwoRelatorio(unittest.TestCase):
    def setUp(self):
        self.dados = report.montar_dados(_build())
        self.md = report.para_markdown(self.dados)

    def test_a1_relatorio_cobre_as_11_linhas_do_mapa(self):
        pares = {(c["sai_de_ref"], c["vai_para_ref"]): c for c in self.dados["conexoes"]}
        for linha, esperado in LINHAS_DO_MAPA.items():
            for par in esperado:
                self.assertIn(par, pares, f"linha {linha} do mapa sem conexão {par}")
                c = pares[par]
                self.assertIn(f"Mapa linha {linha}", c["nota"])
                self.assertIn(c["sai_de"], self.md)
                # cada conexão aparece como uma linha da tabela, com rótulos legíveis
                linhas_md = [l for l in self.md.splitlines() if l.startswith(f"| {c['n']} | ")]
                self.assertEqual(len(linhas_md), 1)
                self.assertIn(c["situacao"], linhas_md[0])
        self.assertEqual(len(self.dados["conexoes"]), sum(len(v) for v in LINHAS_DO_MAPA.values()))

    def test_a1_situacoes(self):
        por_par = {(c["sai_de_ref"], c["vai_para_ref"]): c["status"] for c in self.dados["conexoes"]}
        self.assertEqual(por_par[("ctrl.argb_in", None)], "intencionalmente_desconectado")
        self.assertEqual(sum(1 for s in por_par.values() if s == "feito"), 17)

    def test_a1_out6_aparece_como_porta_livre(self):
        livres = {p["porta"] for p in self.dados["portas_livres"]}
        self.assertIn("ctrl.out6", livres)
        self.assertIn("`ctrl.out6` (Controladora Montech Sky Two · OUT6): livre", self.md)
        # OUT1 a OUT5 estão ocupadas
        for n in range(1, 6):
            self.assertNotIn(f"ctrl.out{n}", livres)

    def test_relatorio_mostra_pendente_e_indeterminado(self):
        self.assertIn("| AVISO | PENDENTE |", self.md)
        self.assertIn("| INDETERMINADO | SOBRECARGA |", self.md)
        self.assertIn("Carga somada: indeterminada: faltam", self.md)
        self.assertIn("aplicável: sim", self.md)

    def test_out_commitado_e_o_que_o_relatorio_gera(self):
        commitado = (base.RAIZ / "exemplos" / "sky_two" / "sky_two_relatorio.md").read_bytes().decode("utf-8")
        self.assertEqual(commitado, self.md)


if __name__ == "__main__":
    unittest.main()
