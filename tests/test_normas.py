"""Cruzamento com as normas dos conectores (fiacao/normas.py): o que a norma fixa não vira INDETERMINADO,
campo que não se aplica não conta como "não verificado", e o aceite continua cobrindo só os dados das peças."""

import copy
import unittest

import base
from base import achar, componente, conexao, porta, verificado

from fiacao import aceite, normas, report, rules
from fiacao.util import ler_json

E2E2 = base.RAIZ / "exemplos" / "teste_e2e_2"


def build_energia():
    """Fonte -> placa (24 pinos, EPS), fonte -> GPU (8 pinos), GPU no slot, painel USB/áudio, tudo planejado."""
    b = base.build_base()
    b["components"] = [
        componente("fonte", [porta("atx24", papel="plugue", tipo="atx_24pin", protocolo="energia"),
                             porta("eps", papel="plugue", tipo="eps_cpu_8pin", protocolo="energia"),
                             porta("pcie", papel="plugue", tipo="pcie_8pin", protocolo="energia"),
                             porta("molex", papel="header", tipo="molex_4pin", protocolo="energia")], tipo="fonte"),
        componente("mb", [porta("atx", tipo="atx_24pin", protocolo="energia", obrigatorio_ocupado=True),
                          porta("eps", tipo="eps_cpu_8pin", protocolo="energia", obrigatorio_ocupado=True),
                          porta("slot", tipo="pcie_slot_x16", protocolo="energia"),
                          porta("usb3", tipo="usb3_19pin", protocolo="usb"),
                          porta("aafp", tipo="audio_hd", protocolo="audio"),
                          porta("fan", tensao=verificado(12), limite=verificado(1))],
                   tipo="placa_mae", firmware={"tipo": "bios", "versao": "1.0"}),
        componente("gpu", [porta("pcie", tipo="pcie_8pin", protocolo="energia", obrigatorio_ocupado=True),
                           porta("x16", papel="plugue", tipo="pcie_slot_x16", protocolo="energia")], tipo="placa_video"),
        componente("gab", [porta("usb3", papel="plugue", tipo="usb3_19pin", protocolo="usb"),
                           porta("audio", papel="plugue", tipo="audio_hd", protocolo="audio")], tipo="gabinete"),
        componente("f1", [porta("motor", papel="plugue", tipo="fan_3pin_dc", protocolo="dc", consumo=verificado(0.2))], tipo="fan"),
    ]
    b["connections"] = [
        conexao("lig-001", ("fonte", "atx24"), ("mb", "atx"), status="planejada"),
        conexao("lig-002", ("fonte", "eps"), ("mb", "eps"), status="planejada"),
        conexao("lig-003", ("fonte", "pcie"), ("gpu", "pcie"), status="planejada"),
        conexao("lig-004", ("gpu", "x16"), ("mb", "slot"), status="planejada"),
        conexao("lig-005", ("gab", "usb3"), ("mb", "usb3"), status="planejada"),
        conexao("lig-006", ("gab", "audio"), ("mb", "aafp"), status="planejada"),
        conexao("lig-007", ("f1", "motor"), ("mb", "fan"), status="planejada"),
    ]
    return b


class TestNormas(unittest.TestCase):
    def test_build_valido(self):
        base.checar_valido(self, build_energia())

    def test_norma_tira_indeterminado_e_pendente(self):
        al = base.alertas(build_energia())
        eletricos = [a for a in al if a["codigo"] in ("TENSAO", "SOBRECARGA", "TIPO")]   # potência/medidas: fora deste teste
        self.assertEqual(eletricos, [])
        self.assertEqual(achar(al, "PENDENTE"), [])
        self.assertEqual(achar(al, "OCUPACAO"), [])          # ligação planejada ocupa a porta obrigatória

    def test_valores_da_norma_com_fonte(self):
        ef = normas.efetivo(build_energia())
        portas = {(c["id"], p["id"]): p for c in ef["components"] for p in c["portas"]}
        self.assertEqual(portas[("mb", "eps")]["tensao_v"], verificado(12, "norma-atx"))
        self.assertEqual(portas[("gpu", "pcie")]["tensao_v"], verificado(12, "norma-atx"))
        self.assertEqual(portas[("mb", "usb3")]["tensao_v"], verificado(5, "norma-usb"))
        self.assertEqual(portas[("mb", "usb3")]["corrente_max_a"], verificado(1.8, "norma-usb"))
        self.assertEqual(portas[("mb", "slot")]["corrente_max_a"], verificado(5.5, "norma-pcie-cem"))
        self.assertEqual(portas[("f1", "motor")]["tensao_v"], verificado(12, "intel-4pin-pwm"))
        self.assertTrue({"norma-atx", "norma-usb", "norma-pcie-cem", "intel-4pin-pwm"} <= {s["id"] for s in ef["sources"]})
        base.checar_valido(self, ef)

    def test_valor_da_peca_vence_a_norma(self):
        b = build_energia()
        b["components"][1]["portas"][3]["tensao_v"] = verificado(5)     # mb.usb3 com fonte própria
        ef = normas.efetivo(b)
        self.assertEqual(ef["components"][1]["portas"][3]["tensao_v"], verificado(5))

    def test_tensao_diferente_continua_erro(self):
        b = build_energia()
        b["components"][1]["portas"][1]["tensao_v"] = verificado(5)     # EPS da placa com 5 V (dado errado)
        self.assertTrue(achar(base.alertas(b), "TENSAO", "ERRO"))

    def test_bomba_nao_herda_12v(self):
        b = build_energia()
        b["components"][4]["tipo"] = "bomba"
        ef = normas.efetivo(b)
        self.assertEqual(ef["components"][4]["portas"][0]["tensao_v"]["status"], "nao_verificado")
        self.assertTrue(achar(base.alertas(b), "TENSAO", "INDETERMINADO"))

    def test_nao_verificados_so_o_que_faz_falta(self):
        d = report.montar_dados(build_energia())
        self.assertEqual(d["resumo"]["valores_nao_verificados"], 0)
        self.assertEqual([a for a in d["alertas"] if a["codigo"] in ("TENSAO", "SOBRECARGA")], [])
        self.assertNotIn("fonte.molex", [n["porta"] for n in d["nao_verificados"]])   # porta livre não conta

    def test_aplicavel(self):
        self.assertFalse(normas.aplicavel(porta("h"), "consumo_a"))                          # header não consome
        self.assertFalse(normas.aplicavel(porta("p", papel="plugue"), "corrente_max_a"))     # plugue não tem limite
        self.assertFalse(normas.aplicavel(porta("a", tipo="audio_hd", protocolo="audio"), "tensao_v"))
        self.assertFalse(normas.aplicavel(porta("x", tipo="atx_24pin", protocolo="energia"), "tensao_v"))
        self.assertTrue(normas.aplicavel(porta("p", papel="plugue"), "consumo_a"))
        self.assertTrue(normas.aplicavel(porta("h"), "corrente_max_a"))

    def test_conferencias_com_base(self):
        d = report.montar_dados(build_energia())
        self.assertEqual(len(d["conferencias"]), 7)
        sits = {i["situacao"] for c in d["conferencias"] for i in c["itens"]}
        self.assertEqual(sits, {"atende"})
        self.assertEqual(d["resumo"]["conferencias_ok"], 21)
        fan = next(c for c in d["conferencias"] if c["id"] == "lig-007")
        self.assertIn("0,2 A de 1 A", fan["itens"][2]["texto"])
        slot = next(c for c in d["conferencias"] if c["id"] == "lig-004")
        self.assertIn("norma-pcie-cem", slot["itens"][2]["texto"])

    def test_conferencia_indeterminada_quando_falta(self):
        b = build_energia()
        b["components"][4]["portas"][0]["consumo_a"] = base.nv()
        d = report.montar_dados(b)
        fan = next(c for c in d["conferencias"] if c["id"] == "lig-007")
        self.assertEqual(fan["itens"][2]["situacao"], "indeterminado")

    def test_aceite_nao_muda_com_a_norma(self):
        b = build_energia()
        assinado = aceite.criar(b, "Teste", "montador", "2026-11-30T10:00:00")
        self.assertEqual(aceite.estado(assinado), aceite.ESTADO_VALIDO)
        self.assertEqual(achar(base.alertas(assinado), "ACEITE"), [])
        self.assertEqual(assinado["aceite"]["itens_nao_verificados"], [])

    def test_pendente_continua_alerta(self):
        b = build_energia()
        b["connections"][6]["status"] = "pendente"
        self.assertEqual(len(achar(base.alertas(b), "PENDENTE")), 1)

    def test_segunda_simulacao_sem_indeterminado(self):
        b = ler_json(E2E2 / "build_preliminar.json")
        d = report.montar_dados(b)
        self.assertEqual(d["resumo"]["erros"], 0)
        self.assertEqual(d["resumo"]["indeterminados"], 0)
        self.assertEqual(d["resumo"]["valores_nao_verificados"], 0)
        self.assertEqual([a["codigo"] for a in d["alertas"]], ["ACEITE"])
        self.assertEqual(d["resumo"]["conferencias_ok"], 36)


if __name__ == "__main__":
    unittest.main()
