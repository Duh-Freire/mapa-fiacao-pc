"""Fase 1b: checklist do primeiro boot."""

import copy
import unittest

import base
from fiacao import checklist, rules


def textos(build, momento=None):
    return [i["texto"] for i in checklist.gerar(build) if momento is None or i["momento"] == momento]


class TestChecklist(unittest.TestCase):
    def setUp(self):
        self.coleta = base.carregar_fixture("coleta_1b.json")
        self.sky = base.carregar_fixture("sky_two.json")

    def test_firmware_desconhecida_pede_para_ver_a_versao(self):
        t = textos(self.coleta, checklist.BOOT)
        achados = [x for x in t if "versão da BIOS" in x]
        self.assertEqual(len(achados), 1)
        self.assertIn("tela inicial", achados[0])
        self.assertIn("aba principal", achados[0])
        self.assertIn("anote", achados[0])

    def test_firmware_ausente_na_placa_mae_tambem(self):
        b = base.build_base()
        b["components"][0]["firmware"] = None
        self.assertTrue(any("versão da BIOS" in x for x in textos(b)))

    def test_versao_conhecida_nao_gera_o_item(self):
        self.assertFalse(any("versão da BIOS" in x for x in textos(self.sky)))
        self.assertFalse(any("versão da BIOS" in x for x in textos(base.build_base())))

    def test_firmware_ausente_em_peca_sem_regra_de_bios_nao_gera_o_item(self):
        # a controladora do Sky Two não tem firmware informado, mas nenhuma regra de BIOS depende dela
        self.assertEqual(sum("versão da BIOS" in x for x in textos(self.sky)), 0)
        b = copy.deepcopy(self.sky)
        b["bios_rules"][0]["componente"] = "ctrl"
        self.assertEqual(sum("versão da BIOS" in x for x in textos(b)), 1)

    def test_regra_conferir_no_primeiro_boot_traz_o_caminho_do_menu(self):
        (t,) = [x for x in textos(self.coleta, checklist.BOOT) if "Hardware Monitor > SYS_FAN1" in x]
        self.assertIn("confira se 'Modo' está em 'PWM'", t)

    def test_regra_pendente_pede_ajuste(self):
        (t,) = [x for x in textos(self.sky, checklist.BOOT) if "SYS_FAN1" in x]
        self.assertIn("ajuste 'Modo' para 'PWM'", t)
        self.assertIn("Hardware Monitor > SYS_FAN1", t)

    def test_regra_aplicada_nao_entra(self):
        b = copy.deepcopy(self.sky)
        b["bios_rules"][0]["status"] = "aplicado"
        self.assertFalse(any("SYS_FAN1" in x for x in textos(b, checklist.BOOT)))

    def test_itens_fixos(self):
        for b in (self.sky, self.coleta, base.build_base()):
            self.assertTrue(any("Hardware Monitor" in x and "rotação" in x for x in textos(b, checklist.BOOT)))

    def test_testar_cada_led_e_o_botao(self):
        t = textos(self.sky, checklist.DEPOIS)
        for nome in ("Fan de gabinete 1", "Fan de gabinete 4", "Fan R1 do radiador", "Fan R2 do radiador", "Bomba Rise Mode"):
            self.assertTrue(any(nome in x for x in t), nome)
        self.assertTrue(any("Botão LED" in x for x in t))
        self.assertEqual(len(t), 8)  # 7 LEDs e 1 botão
        self.assertEqual(textos(base.build_base(), checklist.DEPOIS), [])  # sem LED, sem item

    def test_argb_confere_a_seta_antes_de_ligar(self):
        (t,) = textos(self.sky, checklist.ANTES)
        self.assertIn("seta de 5 V (fonte: argb-3pin-5v)", t)  # o número vem sempre com a fonte
        (t,) = textos(self.coleta, checklist.ANTES)
        self.assertIn("seta de polaridade", t)  # sem tensão verificada, sem número
        self.assertNotIn(" V", t)
        self.assertEqual(textos(base.build_base(), checklist.ANTES), [])

    def test_ordem_dos_momentos_e_determinismo(self):
        for b in (self.sky, self.coleta):
            itens = checklist.gerar(b)
            ordem = [checklist.MOMENTOS.index(i["momento"]) for i in itens]
            self.assertEqual(ordem, sorted(ordem))
            self.assertEqual(itens, checklist.gerar(copy.deepcopy(b)))
            for i in itens:
                self.assertEqual(sorted(i), ["momento", "refs", "texto"])

    def test_vale_tambem_para_o_build_aceito(self):
        self.assertEqual(checklist.gerar(base.carregar_fixture("sky_two_aceito.json")), checklist.gerar(self.sky))
        self.assertEqual(rules.VERSAO_DESCONHECIDA, "desconhecida")


class TestRegraBiosDesconhecida(unittest.TestCase):
    def test_versao_desconhecida_vira_indeterminado_e_nao_aviso_de_outra_versao(self):
        al = [a for a in rules.avaliar(base.carregar_fixture("coleta_1b.json")) if a["codigo"] == "BIOS_VERSAO"]
        self.assertEqual([a["severidade"] for a in al], ["INDETERMINADO"])
        self.assertIn("desconhecida", al[0]["mensagem"])


if __name__ == "__main__":
    unittest.main()
