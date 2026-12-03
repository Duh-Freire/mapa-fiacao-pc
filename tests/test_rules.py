"""Regras elétricas: A3 (sobrecarga), A4 (tensão/tipo), A7 (catálogo ausente), A8 (BIOS) e demais códigos."""

import copy
import unittest

import base
from base import achar, alertas, verificado


def sobrecarga(build):
    return [a for a in alertas(build) if a["codigo"] == "SOBRECARGA"]


def fixture_com_consumos(c1, c2, c3):
    b = base.carregar_fixture("sobrecarga_led.json")
    for comp_id, valor in (("led1", c1), ("led2", c2), ("led3", c3)):
        comp = next(c for c in b["components"] if c["id"] == comp_id)
        comp["portas"][0]["consumo_a"]["valor"] = valor
    return b


class TestA3Sobrecarga(unittest.TestCase):
    def test_fixture_acima_do_limite_e_erro(self):
        b = base.carregar_fixture("sobrecarga_led.json")
        base.checar_valido(self, b)
        s = sobrecarga(b)
        self.assertEqual([(a["severidade"], a["refs"][0]) for a in s], [("ERRO", "ctrl-teste.out1")])
        self.assertIn("12 A", s[0]["mensagem"])
        self.assertIn("10 A", s[0]["mensagem"])
        self.assertIn("teste-sintetico", s[0]["mensagem"])  # número sempre com a fonte

    def test_a_85_por_cento_e_aviso(self):
        s = sobrecarga(fixture_com_consumos(2.5, 3.0, 3.0))  # 8,5 A de 10 A
        self.assertEqual([a["severidade"] for a in s], ["AVISO"])

    def test_a_50_por_cento_sem_alerta(self):
        self.assertEqual(sobrecarga(fixture_com_consumos(1.5, 2.0, 1.5)), [])  # 5 A de 10 A

    def test_limites_exatos(self):
        # 80% exato: sem alerta; 10 A exato: aviso (não passa do limite); acima de 10 A: erro
        self.assertEqual(sobrecarga(fixture_com_consumos(2, 3, 3)), [])
        self.assertEqual([a["severidade"] for a in sobrecarga(fixture_com_consumos(3, 3, 4))], ["AVISO"])
        self.assertEqual([a["severidade"] for a in sobrecarga(fixture_com_consumos(3, 3, 4.1))], ["ERRO"])

    def test_soma_decimal_exata(self):
        # 0,1 + 0,2 em float binário dá 0,30000000000000004; aqui precisa dar exatamente 0,3
        b = fixture_com_consumos(0.1, 0.2, 0)
        b["components"][0]["portas"][0]["corrente_max_a"]["valor"] = 0.3
        s = sobrecarga(b)
        self.assertEqual([a["severidade"] for a in s], ["AVISO"])  # 0,3 não passa de 0,3

    def test_consumo_ou_limite_nao_verificado_e_indeterminado(self):
        b = base.carregar_fixture("sobrecarga_led.json")
        led2 = next(c for c in b["components"] if c["id"] == "led2")
        led2["portas"][0]["consumo_a"] = base.nv()
        s = sobrecarga(b)
        out1 = [a for a in s if a["refs"][0] == "ctrl-teste.out1"]
        self.assertEqual([a["severidade"] for a in out1], ["INDETERMINADO"])
        self.assertIn("led2.argb", out1[0]["refs"])
        self.assertIn("LED 2", out1[0]["mensagem"])
        # nunca vira ERRO por soma parcial
        b = base.carregar_fixture("sobrecarga_led.json")
        ctrl = next(c for c in b["components"] if c["id"] == "ctrl-teste")
        ctrl["portas"][0]["corrente_max_a"] = base.nv()
        out1 = [a for a in sobrecarga(b) if a["refs"][0] == "ctrl-teste.out1"]
        self.assertEqual([a["severidade"] for a in out1], ["INDETERMINADO"])
        self.assertIn("ctrl-teste.out1", out1[0]["refs"])

    def test_conta_cadeia_inteira_a_partir_da_saida(self):
        b = fixture_com_consumos(1, 1, 1)
        carga = base.rules.calcular_carga(base.rules.Indice(b), ("ctrl-teste", "out1"))
        self.assertEqual(len(carga.parcelas), 3)
        self.assertEqual(str(carga.total), "3")

    def test_porta_sem_nada_ligado_nao_gera_sobrecarga(self):
        b = base.build_base()  # placa.fan2 não tem ninguém ligado
        self.assertFalse(achar(alertas(b), "SOBRECARGA", ref_="placa.fan2"))


class TestA4TensaoETipo(unittest.TestCase):
    def build_argb_em_fan(self):
        b = base.build_base()
        b["components"][1]["portas"][0] = base.porta(
            "argb", papel="plugue", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5), chaveado=True
        )
        b["connections"][0]["origem"] = base.ref("f1", "argb")
        return b

    def test_plugue_argb_5v_em_header_de_fan_12v(self):
        b = self.build_argb_em_fan()
        base.checar_valido(self, b)
        al = alertas(b)
        tensao = achar(al, "TENSAO", "ERRO")
        tipo = achar(al, "TIPO", "ERRO")
        self.assertEqual(len(tensao), 1)
        self.assertEqual(len(tipo), 1)
        self.assertIn("queima", tensao[0]["mensagem"])
        self.assertIn("queima os LEDs", tensao[0]["mensagem"])
        self.assertIn("lig-001", tensao[0]["refs"])
        # ERRO vem antes de qualquer AVISO/INDETERMINADO
        self.assertEqual(al[0]["severidade"], "ERRO")

    def test_a4_via_catalogo_e_texto(self):
        texto = (
            'build t "T" 2026-11-26\n'
            "componente ctrl = Montech | GYPCB-22065B-1 | rev=null\n"
            "componente g1 = Montech | Fan de gabinete genérico | rev=null\n"
            'ligar g1.argb -> ctrl.fan1 | cabo="ARGB no lugar errado" | feito\n'
        )
        b = base.montar_texto(texto)
        base.checar_valido(self, b)
        al = alertas(b)
        self.assertTrue(achar(al, "TENSAO", "ERRO"))
        self.assertTrue(achar(al, "TIPO", "ERRO"))

    def test_tensoes_iguais_sem_alerta(self):
        al = alertas(base.build_base())
        self.assertFalse(achar(al, "TENSAO"))

    def test_tensao_diferente_generica_e_erro(self):
        b = base.build_base()
        b["components"][1]["portas"][0]["tensao_v"] = verificado(5)
        e = achar(alertas(b), "TENSAO", "ERRO")
        self.assertEqual(len(e), 1)
        self.assertNotIn("queima os LEDs", e[0]["mensagem"])

    def test_tensao_nao_verificada_e_indeterminada(self):
        b = base.build_base()
        b["components"][1]["portas"][0]["tensao_v"] = base.nv()
        b["components"][1]["tipo"] = "bomba"          # bomba não herda os 12 V da norma de fan (docs/DESIGN.md)
        al = alertas(b)
        self.assertEqual(len(achar(al, "TENSAO", "INDETERMINADO")), 1)
        self.assertFalse(achar(al, "TENSAO", "ERRO"))

    def test_tabela_de_tipos(self):
        T = base.rules.COMPATIBILIDADE_TIPO
        self.assertEqual(
            sorted(T),
            sorted([
                ("fan_4pin_pwm", "fan_4pin_pwm"), ("fan_3pin_dc", "fan_4pin_pwm"), ("fan_3pin_dc", "fan_3pin_dc"),
                ("fan_4pin_pwm", "fan_3pin_dc"), ("argb_3pin_5v", "argb_3pin_5v"), ("rgb_4pin_12v", "rgb_4pin_12v"),
                ("sata_power", "sata_power"), ("botao_2pin", "botao_2pin"), ("molex_4pin", "molex_4pin"),
                # schema 1.2: cabos de energia e painel frontal só encaixam com o mesmo tipo
                ("atx_24pin", "atx_24pin"), ("eps_cpu_8pin", "eps_cpu_8pin"), ("pcie_8pin", "pcie_8pin"),
                ("pcie_slot_x16", "pcie_slot_x16"), ("f_panel", "f_panel"), ("usb3_19pin", "usb3_19pin"),
                ("usb2_9pin", "usb2_9pin"), ("audio_hd", "audio_hd"),
                ("atx12v_4pin", "atx12v_4pin"), ("eps_cpu_8pin", "atx12v_4pin"),
                ("pcie_6pin", "pcie_6pin"), ("pcie_8pin", "pcie_6pin"),
            ]),
        )

    def casal(self, tipo_plugue, tipo_header):
        b = base.build_base()
        b["components"][1]["portas"][0]["tipo"] = tipo_plugue
        b["components"][0]["portas"][0]["tipo"] = tipo_header
        return achar(alertas(b), "TIPO")

    def test_tipo_compativeis_sem_alerta_e_fora_da_tabela_erro(self):
        self.assertEqual(self.casal("fan_3pin_dc", "fan_4pin_pwm"), [])
        self.assertEqual(self.casal("fan_3pin_dc", "fan_3pin_dc"), [])
        self.assertEqual(self.casal("fan_4pin_pwm", "fan_4pin_pwm"), [])
        # placa com CPU de 4 pinos recebe metade do plugue 4+4; o contrário (4 pinos num header de 8) não encaixa
        self.assertEqual(self.casal("eps_cpu_8pin", "atx12v_4pin"), [])
        self.assertEqual([a["severidade"] for a in self.casal("atx12v_4pin", "eps_cpu_8pin")], ["ERRO"])
        for plug, hdr in (("sata_power", "fan_4pin_pwm"), ("rgb_4pin_12v", "argb_3pin_5v"), ("outro", "outro"),
                          ("fan_3pin_dc", "sata_power"), ("botao_2pin", "fan_3pin_dc")):
            r = self.casal(plug, hdr)
            self.assertEqual([a["severidade"] for a in r], ["ERRO"], (plug, hdr))

    def test_fan_4_pinos_em_header_3_pinos_e_aviso_sem_pwm(self):
        r = self.casal("fan_4pin_pwm", "fan_3pin_dc")
        self.assertEqual([a["severidade"] for a in r], ["AVISO"])
        self.assertIn("sem controle PWM", r[0]["mensagem"])


class TestOutrasRegras(unittest.TestCase):
    def test_polaridade(self):
        b = base.build_base()
        b["components"][1]["portas"][0]["chaveado"] = False
        a = achar(alertas(b), "POLARIDADE", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("confira a seta", a[0]["mensagem"])
        b["connections"][0]["polaridade_conferida"] = True
        self.assertFalse(achar(alertas(b), "POLARIDADE"))
        b["connections"][0]["polaridade_conferida"] = False
        self.assertTrue(achar(alertas(b), "POLARIDADE"))
        b["connections"][0].pop("polaridade_conferida")
        b["connections"][0]["status"] = "pendente"  # só conexão feita
        self.assertFalse(achar(alertas(b), "POLARIDADE"))

    def test_polaridade_de_argb_cita_5v_com_fonte(self):
        b = base.carregar_fixture("sky_two.json")
        a = achar(alertas(b), "POLARIDADE", ref_="ctrl.out5")
        self.assertEqual(len(a), 1)
        self.assertIn("5 V (fonte: argb-3pin-5v)", a[0]["mensagem"])

    def test_ocupacao(self):
        b = base.build_base()
        b["components"][0]["portas"][1]["obrigatorio_ocupado"] = True  # fan2, sem ligação
        a = achar(alertas(b), "OCUPACAO", "AVISO")
        self.assertEqual([x["refs"] for x in a], [["placa.fan2"]])
        b["components"][0]["portas"][0]["obrigatorio_ocupado"] = True  # fan1, ligada e feita
        self.assertEqual(len(achar(alertas(b), "OCUPACAO")), 1)
        b["connections"][0]["status"] = "pendente"  # não "feito"
        self.assertEqual(len(achar(alertas(b), "OCUPACAO")), 2)

    def test_ponta_solta(self):
        b = base.build_cadeia()
        self.assertFalse(achar(alertas(b), "PONTA_SOLTA"))  # último não tem passagem
        b["components"][2]["portas"].append(
            base.porta("pass", papel="passagem", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5))
        )
        a = achar(alertas(b), "PONTA_SOLTA", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("isolar", a[0]["mensagem"])
        self.assertIn("led2.pass", a[0]["refs"])

    def test_pendente_conexao_e_bios(self):
        b = base.build_base()
        b["connections"][0]["status"] = "pendente"
        b["bios_rules"] = [{"id": "r1", "componente": "placa", "bios_versoes": ["1.0"], "caminho_menu": ["A", "B"],
                            "configuracao": "Modo", "valor": "PWM", "status": "pendente", "fonte": None}]
        a = achar(alertas(b), "PENDENTE", "AVISO")
        self.assertEqual(sorted(x["refs"][0] for x in a), ["lig-001", "r1"])
        b["bios_rules"][0]["status"] = "aplicado"
        self.assertEqual(len(achar(alertas(b), "PENDENTE")), 1)

    def test_a7_componente_fora_do_catalogo(self):
        texto = (
            'build t "T" 2026-11-26\n'
            "componente x = Marca Qualquer | Modelo Inexistente 9000 | rev=null\n"
        )
        b = base.montar_texto(texto)
        x = b["components"][0]
        self.assertEqual(x["catalogo"], "nao_encontrado")
        self.assertEqual(x["portas"], [])
        base.checar_valido(self, b)
        a = achar(alertas(b), "CATALOGO_AUSENTE", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("sem manual: mapa incompleto", a[0]["mensagem"])
        self.assertEqual(a[0]["refs"], ["x"])

    def test_a8_bios_com_versao_diferente(self):
        b = base.build_base()
        b["bios_rules"] = [{"id": "r1", "componente": "placa", "bios_versoes": ["2.D1"], "caminho_menu": ["A"],
                            "configuracao": "Modo", "valor": "PWM", "status": "aplicado", "fonte": None}]
        a = achar(alertas(b), "BIOS_VERSAO")
        self.assertEqual([x["severidade"] for x in a], ["AVISO"])  # placa está na 1.0
        self.assertIn("outra versão de BIOS", a[0]["mensagem"])
        b["components"][0]["firmware"]["versao"] = "2.D1"
        self.assertFalse(achar(alertas(b), "BIOS_VERSAO"))

    def test_bios_componente_sem_firmware_e_indeterminado(self):
        b = base.build_base()
        b["components"][0]["firmware"] = None
        b["bios_rules"] = [{"id": "r1", "componente": "placa", "bios_versoes": ["2.D1"], "caminho_menu": ["A"],
                            "configuracao": "Modo", "valor": "PWM", "status": "aplicado", "fonte": None}]
        a = achar(alertas(b), "BIOS_VERSAO")
        self.assertEqual([x["severidade"] for x in a], ["INDETERMINADO"])

    def test_dado_sintetico(self):
        a = achar(alertas(base.carregar_fixture("sobrecarga_led.json")), "DADO_SINTETICO", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["refs"], ["teste-sintetico"])
        self.assertFalse(achar(alertas(base.build_base()), "DADO_SINTETICO"))

    def test_ordem_estavel_severidade_codigo_id(self):
        al = alertas(base.carregar_fixture("sky_two.json"))
        ordem = {"ERRO": 0, "AVISO": 1, "INDETERMINADO": 2}
        chaves = [(ordem[a["severidade"]], a["codigo"], a["refs"]) for a in al]
        self.assertEqual(chaves, sorted(chaves))
        for a in al:
            self.assertEqual(set(a), {"codigo", "severidade", "mensagem", "refs"})
            self.assertTrue(a["mensagem"] and a["refs"])

    def test_avaliar_nao_altera_o_build(self):
        b = base.carregar_fixture("sky_two.json")
        antes = copy.deepcopy(b)
        alertas(b)
        self.assertEqual(b, antes)


if __name__ == "__main__":
    unittest.main()
