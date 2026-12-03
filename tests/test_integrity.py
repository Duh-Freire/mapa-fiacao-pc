"""A5: um teste por regra de integridade I1 a I7 (entrada inválida falha com mensagem e caminho). A6: I3."""

import copy
import unittest

import base
from fiacao import integrity


def problemas(build, regra=None):
    ps = integrity.verificar(build)
    return [p for p in ps if regra is None or p.regra == regra]


class TestIntegridade(unittest.TestCase):
    def assertProblema(self, build, regra, caminho, trecho=""):
        ps = problemas(build, regra)
        self.assertTrue(ps, f"esperava problema {regra}")
        achou = [p for p in ps if p.caminho == caminho and trecho in p.mensagem]
        self.assertTrue(achou, f"nenhum {regra} em {caminho} com {trecho!r}; veio: {[str(p) for p in ps]}")
        self.assertTrue(achou[0].mensagem.strip())

    def test_base_e_fixtures_sao_integros(self):
        base.checar_valido(self, base.build_base())
        base.checar_valido(self, base.build_cadeia())
        base.checar_valido(self, base.carregar_fixture("sky_two.json"))
        base.checar_valido(self, base.carregar_fixture("sobrecarga_led.json"))

    # I1
    def test_i1_ids_unicos(self):
        b = base.build_base()
        b["components"].append(copy.deepcopy(b["components"][1]))
        self.assertProblema(b, "I1", "$.components[2].id", "duplicado")

        b = base.build_base()
        b["components"][0]["portas"].append(base.porta("fan1"))
        self.assertProblema(b, "I1", "$.components[0].portas[2].id", "duplicado")

        b = base.build_base()
        b["connections"].append(copy.deepcopy(b["connections"][0]))
        self.assertProblema(b, "I1", "$.connections[1].id", "duplicado")

        b = base.build_cadeia()
        b["chains"].append(copy.deepcopy(b["chains"][0]))
        self.assertProblema(b, "I1", "$.chains[1].id", "duplicado")

        b = base.build_base()
        regra = {"id": "r", "componente": "placa", "bios_versoes": ["1.0"], "caminho_menu": ["A"],
                 "configuracao": "x", "valor": "y", "status": "aplicado", "fonte": None}
        b["bios_rules"] = [regra, copy.deepcopy(regra)]
        self.assertProblema(b, "I1", "$.bios_rules[1].id", "duplicado")

        b = base.build_base()
        b["sources"].append(copy.deepcopy(b["sources"][0]))
        self.assertProblema(b, "I1", "$.sources[1].id", "duplicado")

    # I2
    def test_i2_referencias_existem(self):
        b = base.build_base()
        b["connections"][0]["origem"]["componente"] = "fantasma"
        self.assertProblema(b, "I2", "$.connections[0].origem.componente", "fantasma")

        b = base.build_base()
        b["connections"][0]["destino"]["porta"] = "fan99"
        self.assertProblema(b, "I2", "$.connections[0].destino.porta", "fan99")

        b = base.build_cadeia()
        b["chains"][0]["saida"]["porta"] = "out9"
        self.assertProblema(b, "I2", "$.chains[0].saida.porta", "out9")

        b = base.build_cadeia()
        b["chains"][0]["dispositivos"][1] = "fantasma"
        self.assertProblema(b, "I2", "$.chains[0].dispositivos[1]", "fantasma")

        b = base.build_base()
        b["bios_rules"] = [{"id": "r", "componente": "fantasma", "bios_versoes": ["1.0"], "caminho_menu": ["A"],
                            "configuracao": "x", "valor": "y", "status": "aplicado", "fonte": None}]
        self.assertProblema(b, "I2", "$.bios_rules[0].componente", "fantasma")

        b = base.build_base()
        b["components"][0]["portas"][0]["tensao_v"]["fonte"] = "src-inexistente"
        self.assertProblema(b, "I2", "$.components[0].portas[0].tensao_v.fonte", "src-inexistente")

    # I3 (e A6)
    def test_i3_verificado_exige_valor_e_fonte(self):
        b = base.build_base()
        b["components"][0]["portas"][0]["tensao_v"] = {"valor": None, "status": "verificado", "fonte": "src-a"}
        self.assertProblema(b, "I3", "$.components[0].portas[0].tensao_v.valor", "verificado")
        b = base.build_base()
        b["components"][0]["portas"][0]["tensao_v"] = {"valor": 12, "status": "verificado", "fonte": None}
        self.assertProblema(b, "I3", "$.components[0].portas[0].tensao_v.fonte", "verificado")

    def test_a6_nao_verificado_com_valor_e_rejeitado(self):
        b = base.build_base()
        b["components"][0]["portas"][0]["corrente_max_a"] = {"valor": 3, "status": "nao_verificado", "fonte": None}
        # passa no schema (a regra é de integridade) e falha na integridade
        self.assertEqual([str(e) for e in base.schema_validate.validar(b, base.SCHEMA)], [])
        self.assertProblema(b, "I3", "$.components[0].portas[0].corrente_max_a.valor", "nao_verificado")

    # I4
    def test_i4_fontes(self):
        b = base.build_base()
        b["sources"].append({"id": "man", "tipo": "manual", "descricao": "d", "url": None, "pagina": None, "data_acesso": "2026-11-26"})
        b["sources"].append({"id": "pf", "tipo": "pagina_fabricante", "descricao": "d", "url": None, "pagina": None, "data_acesso": "2026-11-26"})
        self.assertProblema(b, "I4", "$.sources[1].url", "manual")
        self.assertProblema(b, "I4", "$.sources[1].pagina", "manual")
        self.assertProblema(b, "I4", "$.sources[2].url", "pagina_fabricante")
        self.assertFalse(any(p.caminho == "$.sources[2].pagina" for p in problemas(b, "I4")))
        b["sources"][1].update(url="https://exemplo.invalid/manual.pdf", pagina="12")
        b["sources"][2].update(url="https://exemplo.invalid")
        self.assertEqual(problemas(b, "I4"), [])

    # I5
    def test_i5_destino_null_se_e_somente_se_desconectado(self):
        b = base.build_base()
        b["connections"][0]["destino"] = None
        self.assertProblema(b, "I5", "$.connections[0].destino", "intencionalmente_desconectado")
        b = base.build_base()
        b["connections"][0]["status"] = "intencionalmente_desconectado"
        self.assertProblema(b, "I5", "$.connections[0].status", "destino null")

    def test_i5_papeis(self):
        b = base.build_base()
        b["connections"][0]["origem"] = base.ref("placa", "fan2")  # header como origem
        self.assertProblema(b, "I5", "$.connections[0].origem", "plugue")
        b = base.build_base()
        b["components"][1]["portas"].append(base.porta("motor2", papel="plugue"))
        b["connections"][0]["destino"] = base.ref("f1", "motor2")  # plugue como destino
        self.assertProblema(b, "I5", "$.connections[0].destino", "header")

    # I6
    def test_i6_uma_conexao_por_header(self):
        b = base.build_base()
        b["components"].append(base.componente("f2", [base.porta("motor", papel="plugue")], tipo="fan"))
        b["connections"].append(base.conexao("lig-002", ("f2", "motor"), ("placa", "fan1")))
        self.assertProblema(b, "I6", "$.connections[1].destino", "placa.fan1")

    # I7
    def test_i7_primeiro_dispositivo_liga_na_saida(self):
        b = base.build_cadeia()
        b["components"][0]["portas"].append(base.porta("out2", tipo="argb_3pin_5v", protocolo="argb"))
        b["connections"][0]["destino"] = base.ref("ctrl", "out2")
        self.assertProblema(b, "I7", "$.chains[0].dispositivos[0]", "ctrl.out1")

    def test_i7_segundo_liga_na_passagem_do_anterior(self):
        b = base.build_cadeia()
        # led2 ligado direto numa saída em vez da passagem do led1 (outra saída para não violar I6)
        b["components"][0]["portas"].append(base.porta("out2", tipo="argb_3pin_5v", protocolo="argb", tensao=base.verificado(5)))
        b["connections"][1]["destino"] = base.ref("ctrl", "out2")
        self.assertProblema(b, "I7", "$.chains[0].dispositivos[1]", "led1")

    def test_i7_passagem_de_tipo_diferente_da_saida(self):
        b = base.build_cadeia()
        b["components"][1]["portas"][1]["tipo"] = "rgb_4pin_12v"
        self.assertProblema(b, "I7", "$.chains[0].dispositivos[1]", "argb_3pin_5v")


if __name__ == "__main__":
    unittest.main()
