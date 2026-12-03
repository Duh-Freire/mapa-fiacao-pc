"""Fase 1b: sugestões de melhoria (cada uma dispara e não dispara), separadas dos alertas."""

import copy
import re
import unittest

import base
from base import componente, conexao, porta, verificado
from fiacao import rules, sugestoes

RE_NUMERO_ELETRICO = re.compile(r"(?<![\w.])\d+(?:,\d+)?\s?(?:V|A)(?![\w])")


def codigos(build):
    return [s["codigo"] for s in sugestoes.gerar(build)]


def achar(build, codigo):
    return [s for s in sugestoes.gerar(build) if s["codigo"] == codigo]


def led(id, passagem=True):
    ps = [porta("argb", papel="plugue", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5))]
    if passagem:
        ps.append(porta("pass", papel="passagem", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5)))
    return componente(id, ps)


def build_cadeia3(com_porta_livre=True, tipo_livre="argb_3pin_5v"):
    """ctrl.out1 -> led1 -> led2 -> led3; ctrl.out2 livre (ou de outro tipo, ou ausente)."""
    b = base.build_base()
    portas = [porta("out1", tipo="argb_3pin_5v", protocolo="argb", tensao=verificado(5))]
    if com_porta_livre:
        portas.append(porta("out2", tipo=tipo_livre, protocolo="argb", tensao=verificado(5)))
    b["components"] = [componente("ctrl", portas, tipo="controladora"), led("led1"), led("led2"), led("led3", passagem=False)]
    b["connections"] = [
        conexao("lig-001", ("led1", "argb"), ("ctrl", "out1")),
        conexao("lig-002", ("led2", "argb"), ("led1", "pass")),
        conexao("lig-003", ("led3", "argb"), ("led2", "pass")),
    ]
    b["chains"] = [{"id": "ch1", "saida": base.ref("ctrl", "out1"), "dispositivos": ["led1", "led2", "led3"]}]
    return b


def build_bomba(pump="livre", regra_bios=False, tipo_bomba="bomba"):
    """placa (SYS_FAN1, PUMP_FAN1) com uma bomba no SYS_FAN1. pump: 'livre', 'ocupado' ou 'ausente'."""
    ps = [porta("sys_fan1", tensao=verificado(12))]
    ps[0]["nome"] = "SYS_FAN1"
    if pump != "ausente":
        p = porta("pump_fan1", tensao=verificado(12))
        p["nome"] = "PUMP_FAN1"
        ps.append(p)
    comps = [
        componente("placa", ps, tipo="placa_mae", firmware={"tipo": "bios", "versao": "1.0"}),
        componente("bomba", [porta("motor", papel="plugue", tipo="fan_3pin_dc", protocolo="dc")], tipo=tipo_bomba),
    ]
    cxs = [conexao("lig-001", ("bomba", "motor"), ("placa", "sys_fan1"))]
    if pump == "ocupado":
        comps.append(componente("f1", [porta("motor", papel="plugue", tensao=verificado(12))], tipo="fan"))
        cxs.append(conexao("lig-002", ("f1", "motor"), ("placa", "pump_fan1")))
    b = base.build_base()
    b["components"], b["connections"] = comps, cxs
    if regra_bios:
        b["bios_rules"] = [{
            "id": "bios-001", "componente": "placa", "bios_versoes": ["1.0"], "caminho_menu": ["Hardware Monitor", "SYS_FAN1"],
            "configuracao": "Modo", "valor": "PWM", "status": "pendente", "fonte": None,
        }]
    return b


class TestFormato(unittest.TestCase):
    def test_campos_e_separacao_dos_alertas(self):
        b = base.carregar_fixture("sky_two.json")
        for s in sugestoes.gerar(b):
            self.assertEqual(sorted(s), ["codigo", "motivo", "refs", "texto"])
            self.assertTrue(s["texto"] and s["motivo"] and s["refs"])
            self.assertIn(s["codigo"], sugestoes.ORDEM_CODIGOS)
        alertas_codigos = {a["codigo"] for a in rules.avaliar(b)}
        self.assertFalse(alertas_codigos & set(sugestoes.ORDEM_CODIGOS))  # sugestão nunca vira alerta

    def test_ordem_estavel_e_determinismo(self):
        b = base.carregar_fixture("sky_two.json")
        a, c = sugestoes.gerar(b), sugestoes.gerar(copy.deepcopy(b))
        self.assertEqual(a, c)
        self.assertEqual(codigos(b), ["DIVIDIR_CADEIA", "PORTA_DE_TESTE", "ENVIAR_MANUAIS"])
        b2 = copy.deepcopy(b)
        b2["components"].reverse()
        b2["connections"].reverse()
        self.assertEqual(sugestoes.gerar(b2), a)

    def test_nunca_numero_eletrico_no_texto(self):
        for nome in ("sky_two.json", "coleta_1b.json"):
            for s in sugestoes.gerar(base.carregar_fixture(nome)):
                self.assertIsNone(RE_NUMERO_ELETRICO.search(s["texto"]), s["texto"])

    def test_sky_two_aceito_tem_as_mesmas_sugestoes(self):
        self.assertEqual(sugestoes.gerar(base.carregar_fixture("sky_two_aceito.json")),
                         sugestoes.gerar(base.carregar_fixture("sky_two.json")))


class TestDividirCadeia(unittest.TestCase):
    def test_dispara_com_tres_dispositivos_e_header_livre_do_mesmo_tipo(self):
        (s,) = achar(build_cadeia3(), "DIVIDIR_CADEIA")
        self.assertIn("OUT2", s["texto"])
        self.assertIn("led1", s["texto"])
        self.assertEqual(s["refs"], ["ch1", "ctrl.out1", "ctrl.out2"])

    def test_no_sky_two_a_out6_e_a_porta_livre(self):
        (s,) = achar(base.carregar_fixture("sky_two.json"), "DIVIDIR_CADEIA")
        self.assertIn("OUT6", s["texto"])
        self.assertEqual(s["refs"], ["ch-out5", "ctrl.out5", "ctrl.out6"])

    def test_nao_dispara_com_dois_dispositivos(self):
        b = build_cadeia3()
        b["chains"][0]["dispositivos"] = ["led1", "led2"]
        self.assertEqual(achar(b, "DIVIDIR_CADEIA"), [])

    def test_nao_dispara_sem_header_livre(self):
        self.assertEqual(achar(build_cadeia3(com_porta_livre=False), "DIVIDIR_CADEIA"), [])
        b = build_cadeia3()
        b["components"].append(led("led4", passagem=False))
        b["connections"].append(conexao("lig-004", ("led4", "argb"), ("ctrl", "out2")))  # out2 agora ocupada
        self.assertEqual(achar(b, "DIVIDIR_CADEIA"), [])

    def test_nao_dispara_com_header_livre_de_outro_tipo_ou_de_outro_componente(self):
        self.assertEqual(achar(build_cadeia3(tipo_livre="fan_4pin_pwm"), "DIVIDIR_CADEIA"), [])
        b = build_cadeia3(com_porta_livre=False)
        b["components"].append(componente("outra", [porta("out1", tipo="argb_3pin_5v", protocolo="argb")], tipo="controladora"))
        self.assertEqual(achar(b, "DIVIDIR_CADEIA"), [])


class TestPortaDeTeste(unittest.TestCase):
    def test_dispara_para_header_argb_livre(self):
        (s,) = achar(build_cadeia3(), "PORTA_DE_TESTE")
        self.assertIn("porta de teste de uma peça sozinha", s["texto"])
        self.assertEqual(s["refs"], ["ctrl.out2"])

    def test_nao_dispara_se_ocupado_ou_se_nao_e_argb(self):
        self.assertEqual(achar(build_cadeia3(com_porta_livre=False), "PORTA_DE_TESTE"), [])
        self.assertEqual(achar(build_cadeia3(tipo_livre="fan_4pin_pwm"), "PORTA_DE_TESTE"), [])
        self.assertEqual(achar(base.build_base(), "PORTA_DE_TESTE"), [])  # fan2 livre, mas é fan

    def test_passagem_livre_nao_conta(self):
        b = build_cadeia3(com_porta_livre=False)  # o fim da cadeia tem passagem? led3 não; led2/led1 ocupadas
        b["components"][3]["portas"].append(porta("pass", papel="passagem", tipo="argb_3pin_5v", protocolo="argb"))
        self.assertEqual(achar(b, "PORTA_DE_TESTE"), [])


class TestBombaHeader(unittest.TestCase):
    def test_sugere_trocar_para_pump_livre(self):
        (s,) = achar(build_bomba("livre"), "BOMBA_HEADER")
        self.assertIn("PUMP_FAN1", s["texto"])
        self.assertIn("troque", s["texto"])
        self.assertIn("placa.pump_fan1", s["refs"])

    def test_sem_pump_e_sem_regra_sugere_pwm_no_bios(self):
        (s,) = achar(build_bomba("ausente"), "BOMBA_HEADER")
        self.assertIn("PWM", s["texto"])
        self.assertIn("SYS_FAN1", s["texto"])
        self.assertNotIn("troque", s["texto"])

    def test_pump_ocupado_cai_no_pwm(self):
        (s,) = achar(build_bomba("ocupado"), "BOMBA_HEADER")
        self.assertIn("PWM", s["texto"])

    def test_com_regra_de_bios_para_o_header_nao_sugere(self):
        self.assertEqual(achar(build_bomba("ausente", regra_bios=True), "BOMBA_HEADER"), [])
        # com PUMP livre, a troca ainda vale mesmo havendo regra
        self.assertEqual(len(achar(build_bomba("livre", regra_bios=True), "BOMBA_HEADER")), 1)

    def test_sky_two_ja_tem_regra_de_bios_para_o_sys_fan1(self):
        self.assertEqual(achar(base.carregar_fixture("sky_two.json"), "BOMBA_HEADER"), [])

    def test_bomba_no_header_pump_nao_sugere(self):
        b = build_bomba("livre")
        b["connections"][0]["destino"]["porta"] = "pump_fan1"
        self.assertEqual(achar(b, "BOMBA_HEADER"), [])

    def test_so_vale_para_componente_tipo_bomba(self):
        self.assertEqual(achar(build_bomba("livre", tipo_bomba="fan"), "BOMBA_HEADER"), [])


class TestEnviarManuais(unittest.TestCase):
    def test_dispara_com_corrente_nao_verificada(self):
        (s,) = achar(base.build_base(), "ENVIAR_MANUAIS")
        self.assertIn("Teste Modelo placa", s["texto"])
        self.assertIn("limite de corrente", s["texto"])
        self.assertIn("Teste Modelo f1", s["texto"])
        self.assertIn("consumo", s["texto"])
        self.assertEqual(s["refs"], ["f1", "placa"])

    def test_nao_dispara_com_tudo_verificado(self):
        b = base.build_base()
        b["components"][0]["portas"][0]["corrente_max_a"] = verificado(2)
        b["components"][1]["portas"][0]["consumo_a"] = verificado(1)
        self.assertEqual(achar(b, "ENVIAR_MANUAIS"), [])

    def test_so_lista_a_peca_que_falta(self):
        b = base.build_base()
        b["components"][1]["portas"][0]["consumo_a"] = verificado(1)  # consumo do fan conhecido; limite da placa não
        (s,) = achar(b, "ENVIAR_MANUAIS")
        self.assertEqual(s["refs"], ["placa"])
        self.assertNotIn("f1", s["texto"])

    def test_nao_dispara_sem_ligacoes(self):
        b = base.build_base()
        b["connections"] = []
        self.assertEqual(achar(b, "ENVIAR_MANUAIS"), [])

    def test_agrupa_pecas_do_mesmo_modelo(self):
        (s,) = achar(base.carregar_fixture("sky_two.json"), "ENVIAR_MANUAIS")
        self.assertEqual(s["texto"].count("Fan de gabinete genérico"), 1)
        for g in ("g1", "g2", "g3", "g4"):
            self.assertIn(g, s["refs"])


if __name__ == "__main__":
    unittest.main()
