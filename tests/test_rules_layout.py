"""Regras novas do layout em escala (schema 1.2): GPU_COMPRIMENTO, FONTE_POTENCIA, ENERGIA_GPU e RADIADOR_MONTAGEM.

Cada regra tem caso que passa (sem alerta, linha 'atende' na tabela de verificações), caso que falha e caso sem dado
(INDETERMINADO: falta de dado nunca vira "ok"). Os dados são sintéticos (fonte `padrao_industria` de teste).
"""
import copy
import unittest

import base
from base import achar, alertas, componente, conexao, porta, verificado
from fiacao import rules

FM = {"id": "med", "tipo": "padrao_industria", "descricao": "Medida de teste", "url": None, "pagina": None, "data_acesso": "2026-11-27"}


def pcie(id_, papel):
    return porta(id_, papel=papel, tipo="pcie_8pin", protocolo="energia")


def build_layout():
    """Placa de vídeo de 269 mm num gabinete de até 305 mm, fonte de 650 W (placa pede 500 W) com 2 cabos PCIe, radiador de
    240 mm (2 fans de 120) no topo, que aceita radiador de 120/240."""
    b = base.build_base()
    b["schema_version"] = "1.2"
    b["sources"].append(copy.deepcopy(FM))
    gab = componente("gab", [], tipo="gabinete")
    gab.update({"nome": "Gabinete de teste", "nome_curto": "gabinete", "dimensoes_mm": {"largura": 210, "altura": 480, "profundidade": 370, "fonte": "med"},
                "gpu_max_mm": {"valor": 305, "fonte": "med"},
                "montagens": [{"id": "topo", "local": "topo", "quantidade": 2, "tamanhos_fan": [120, 140], "radiador": [120, 240], "fonte": "med"},
                              {"id": "frente", "local": "frente", "quantidade": 3, "tamanhos_fan": [120, 140], "radiador": [], "fonte": "med"}]})
    gpu = componente("gpu", [pcie("pwr", "header")], tipo="placa_video")
    gpu.update({"nome": "Placa de vídeo de teste", "nome_curto": "placa de vídeo", "dimensoes_mm": {"largura": 269, "altura": 132, "profundidade": 41, "fonte": "med"},
                "potencia_recomendada_w": {"valor": 500, "fonte": "med"}})
    psu = componente("psu", [pcie("pcie1", "plugue"), pcie("pcie2", "plugue")], tipo="fonte")
    psu.update({"nome": "Fonte de teste", "nome_curto": "fonte", "potencia_w": {"valor": 650, "fonte": "med"}})
    for i in (1, 2):
        fan = componente(f"rf{i}", [porta("motor", papel="plugue", tensao=verificado(12))], tipo="fan")
        fan.update({"tamanho_mm": 120, "dimensoes_mm": {"largura": 120, "altura": 120, "profundidade": 25, "fonte": "med"}})
        b["components"].append(fan)
    b["components"] += [gab, gpu, psu]
    b["connections"].append(conexao("lig-002", ("psu", "pcie1"), ("gpu", "pwr")))
    b["montagem"] = {"radiador": {"montagem": "topo", "aprovado_por": "Teste", "aprovado_em": "2026-11-27"},
                     "fans": [{"id": "m1", "componente": "rf1", "montagem": "topo", "sentido": "saida", "no_radiador": True},
                              {"id": "m2", "componente": "rf2", "montagem": "topo", "sentido": "saida", "no_radiador": True}]}
    return b


def verificacao(b, codigo):
    return next(v for v in rules.verificacoes(b) if v["codigo"] == codigo)


def comp(b, cid):
    return next(c for c in b["components"] if c["id"] == cid)


class TestBaseValida(unittest.TestCase):
    def test_build_de_teste_e_valido_e_sem_alerta_das_regras_novas(self):
        b = build_layout()
        base.checar_valido(self, b)
        novos = [a for a in alertas(b) if a["codigo"] in ("GPU_COMPRIMENTO", "FONTE_POTENCIA", "ENERGIA_GPU", "RADIADOR_MONTAGEM")]
        self.assertEqual(novos, [])
        self.assertEqual({v["situacao"] for v in rules.verificacoes(b)}, {"atende"})
        self.assertEqual(len(rules.verificacoes(b)), 4)

    def test_sem_placa_de_video_e_sem_radiador_nao_ha_verificacao(self):
        self.assertEqual(rules.verificacoes(base.build_base()), [])
        self.assertEqual([a for a in alertas(base.build_base()) if a["codigo"] in ("GPU_COMPRIMENTO", "RADIADOR_MONTAGEM")], [])


class TestGpuComprimento(unittest.TestCase):
    def test_cabe_com_folga(self):
        v = verificacao(build_layout(), "GPU_COMPRIMENTO")
        self.assertEqual(v["situacao"], "atende")
        self.assertEqual(v["resultado"], "Cabe, com 36 mm de folga.")
        self.assertIn("(fonte: med)", v["medida"])
        self.assertIn("(fonte: med)", v["exigencia"])

    def test_no_limite_exato_ainda_cabe(self):
        b = build_layout()
        comp(b, "gpu")["dimensoes_mm"]["largura"] = 305
        self.assertEqual(verificacao(b, "GPU_COMPRIMENTO")["situacao"], "atende")
        self.assertFalse(achar(alertas(b), "GPU_COMPRIMENTO"))

    def test_mais_comprida_que_o_limite_e_erro(self):
        b = build_layout()
        comp(b, "gpu")["dimensoes_mm"]["largura"] = 306
        base.checar_valido(self, b)
        e = achar(alertas(b), "GPU_COMPRIMENTO", "ERRO")
        self.assertEqual(len(e), 1)
        self.assertIn("passa 1 mm", e[0]["mensagem"])
        self.assertEqual(sorted(e[0]["refs"]), ["gab", "gpu"])
        self.assertEqual(rules.contar(alertas(b))["ERRO"], 1)

    def test_sem_limite_do_gabinete_ou_sem_medida_da_placa_e_indeterminado(self):
        b = build_layout()
        del comp(b, "gab")["gpu_max_mm"]
        self.assertEqual(len(achar(alertas(b), "GPU_COMPRIMENTO", "INDETERMINADO")), 1)
        b = build_layout()
        del comp(b, "gpu")["dimensoes_mm"]
        al = alertas(b)
        self.assertEqual(len(achar(al, "GPU_COMPRIMENTO", "INDETERMINADO")), 1)
        self.assertFalse(achar(al, "GPU_COMPRIMENTO", "ERRO"))
        self.assertIn("comprimento da placa de vídeo", achar(al, "GPU_COMPRIMENTO")[0]["mensagem"])

    def test_sem_gabinete_no_build_e_indeterminado(self):
        b = build_layout()
        b["components"] = [c for c in b["components"] if c["id"] != "gab"]
        b["montagem"] = {"fans": []}
        base.checar_valido(self, b)
        a = achar(alertas(b), "GPU_COMPRIMENTO", "INDETERMINADO")
        self.assertEqual(len(a), 1)
        self.assertIn("o gabinete do build", a[0]["mensagem"])


class TestFontePotencia(unittest.TestCase):
    def test_fonte_acima_do_recomendado(self):
        self.assertEqual(verificacao(build_layout(), "FONTE_POTENCIA")["situacao"], "atende")

    def test_igual_ao_recomendado_atende(self):
        b = build_layout()
        comp(b, "psu")["potencia_w"]["valor"] = 500
        self.assertEqual(verificacao(b, "FONTE_POTENCIA")["situacao"], "atende")

    def test_abaixo_do_recomendado_e_aviso_nao_erro(self):
        b = build_layout()
        comp(b, "psu")["potencia_w"]["valor"] = 450
        al = alertas(b)
        a = achar(al, "FONTE_POTENCIA", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("faltam 50 W", a[0]["mensagem"])
        self.assertFalse(achar(al, "FONTE_POTENCIA", "ERRO"))

    def test_sem_potencia_da_fonte_ou_da_placa_e_indeterminado(self):
        b = build_layout()
        del comp(b, "psu")["potencia_w"]
        self.assertEqual(len(achar(alertas(b), "FONTE_POTENCIA", "INDETERMINADO")), 1)
        b = build_layout()
        del comp(b, "gpu")["potencia_recomendada_w"]
        self.assertEqual(len(achar(alertas(b), "FONTE_POTENCIA", "INDETERMINADO")), 1)
        b = build_layout()
        b["components"] = [c for c in b["components"] if c["id"] != "psu"]
        b["connections"] = [c for c in b["connections"] if c["origem"]["componente"] != "psu"]
        self.assertEqual(len(achar(alertas(b), "FONTE_POTENCIA", "INDETERMINADO")), 1)


class TestEnergiaGpu(unittest.TestCase):
    def test_cabos_suficientes_com_sobra(self):
        v = verificacao(build_layout(), "ENERGIA_GPU")
        self.assertEqual(v["situacao"], "atende")
        self.assertIn("sobra 1 cabo", v["resultado"])

    def test_placa_com_dois_conectores_e_fonte_com_um_cabo_e_erro(self):
        b = build_layout()
        comp(b, "gpu")["portas"].append(pcie("pwr2", "header"))
        comp(b, "psu")["portas"] = [p for p in comp(b, "psu")["portas"] if p["id"] != "pcie2"]
        base.checar_valido(self, b)
        e = achar(alertas(b), "ENERGIA_GPU", "ERRO")
        self.assertEqual(len(e), 1)
        self.assertIn("Faltam 1 cabo", e[0]["mensagem"])

    def test_dois_conectores_dois_cabos_atende_sem_sobra(self):
        b = build_layout()
        comp(b, "gpu")["portas"].append(pcie("pwr2", "header"))
        v = verificacao(b, "ENERGIA_GPU")
        self.assertEqual((v["situacao"], v["resultado"]), ("atende", "Atende."))

    def test_placa_so_pelo_slot_com_contagem_zero_atende(self):
        b = build_layout()
        comp(b, "gpu")["portas"] = []
        comp(b, "gpu")["conectores_energia"] = {"valor": 0, "fonte": "med"}
        b["connections"] = [c for c in b["connections"] if c["id"] != "lig-002"]
        base.checar_valido(self, b)
        v = verificacao(b, "ENERGIA_GPU")
        self.assertEqual(v["situacao"], "atende")
        self.assertIn("slot PCIe x16", v["resultado"])

    def test_contagem_fracionada_e_invalida(self):
        b = build_layout()
        comp(b, "gpu")["conectores_energia"] = {"valor": 1.5, "fonte": "med"}
        probs = [str(p) for p in base.integrity.verificar(b)]
        self.assertTrue(any("contagem" in p for p in probs), probs)

    def test_conector_de_6_pinos_recebe_o_6_mais_2(self):
        b = build_layout()
        comp(b, "gpu")["portas"] = [porta("pwr", papel="header", tipo="pcie_6pin", protocolo="energia")]
        base.checar_valido(self, b)
        v = verificacao(b, "ENERGIA_GPU")
        self.assertEqual(v["situacao"], "atende")
        self.assertIn("1 × 6 pinos", v["exigido"] if "exigido" in v else str(v))
        self.assertEqual(achar(alertas(b), "TIPO"), [])

    def test_sem_porta_de_energia_declarada_e_indeterminado(self):
        b = build_layout()
        comp(b, "gpu")["portas"] = []
        b["connections"] = [c for c in b["connections"] if c["id"] != "lig-002"]
        self.assertEqual(len(achar(alertas(b), "ENERGIA_GPU", "INDETERMINADO")), 1)
        b = build_layout()
        comp(b, "psu")["portas"] = []
        b["connections"] = [c for c in b["connections"] if c["id"] != "lig-002"]
        self.assertEqual(len(achar(alertas(b), "ENERGIA_GPU", "INDETERMINADO")), 1)

    def test_porta_da_gpu_sem_ligacao_dispara_ocupacao_quando_obrigatoria(self):
        b = build_layout()
        comp(b, "gpu")["portas"][0]["obrigatorio_ocupado"] = True
        b["connections"] = [c for c in b["connections"] if c["id"] != "lig-002"]
        self.assertEqual(len(achar(alertas(b), "OCUPACAO", "AVISO")), 1)


class TestRadiadorMontagem(unittest.TestCase):
    def test_240_no_topo_consta_na_ficha(self):
        v = verificacao(build_layout(), "RADIADOR_MONTAGEM")
        self.assertEqual(v["situacao"], "atende")
        self.assertIn("240", v["medida"])
        self.assertIn("120 ou 240", v["exigencia"])

    def test_na_frente_a_ficha_nao_lista_radiador(self):
        b = build_layout()
        b["montagem"]["radiador"]["montagem"] = "frente"
        for f in b["montagem"]["fans"]:
            f["montagem"] = "frente"
        base.checar_valido(self, b)
        a = achar(alertas(b), "RADIADOR_MONTAGEM", "AVISO")
        self.assertEqual(len(a), 1)
        self.assertIn("Não consta na ficha", a[0]["mensagem"])
        self.assertFalse(achar(alertas(b), "RADIADOR_MONTAGEM", "ERRO"))

    def test_tamanho_que_nao_esta_na_lista_e_aviso(self):
        b = build_layout()
        comp(b, "gab")["montagens"][0]["radiador"] = [120, 360]
        self.assertEqual(len(achar(alertas(b), "RADIADOR_MONTAGEM", "AVISO")), 1)

    def test_tres_fans_de_120_viram_radiador_de_360(self):
        b = build_layout()
        extra = componente("rf3", [], tipo="fan")
        extra.update({"tamanho_mm": 120, "dimensoes_mm": {"largura": 120, "altura": 120, "profundidade": 25, "fonte": "med"}})
        b["components"].append(extra)
        b["montagem"]["fans"].append({"id": "m3", "componente": "rf3", "montagem": "topo", "sentido": "saida", "no_radiador": True})
        v = verificacao(b, "RADIADOR_MONTAGEM")
        self.assertEqual(v["situacao"], "aviso")
        self.assertIn("360", v["medida"])

    def test_fan_retirado_nao_conta_e_fan_sem_tamanho_e_indeterminado(self):
        b = build_layout()
        b["montagem"]["fans"][1]["retirado"] = True
        self.assertIn("120 mm", verificacao(b, "RADIADOR_MONTAGEM")["medida"])
        b = build_layout()
        del comp(b, "rf1")["tamanho_mm"]
        del comp(b, "rf1")["dimensoes_mm"]
        self.assertEqual(len(achar(alertas(b), "RADIADOR_MONTAGEM", "INDETERMINADO")), 1)

    def test_sem_nenhum_fan_no_radiador_e_indeterminado(self):
        b = build_layout()
        for f in b["montagem"]["fans"]:
            f["no_radiador"] = False
        self.assertEqual(len(achar(alertas(b), "RADIADOR_MONTAGEM", "INDETERMINADO")), 1)


class TestOrdemEDeterminismo(unittest.TestCase):
    def test_alertas_em_ordem_estavel(self):
        b = build_layout()
        comp(b, "gpu")["dimensoes_mm"]["largura"] = 400
        comp(b, "psu")["potencia_w"]["valor"] = 300
        a1 = alertas(b)
        b2 = copy.deepcopy(b)
        b2["components"].reverse()
        self.assertEqual(a1, alertas(b2))

    def test_frase_curta_cita_a_fonte_de_cada_numero(self):
        for v in rules.verificacoes(build_layout()):
            if v["codigo"] != "ENERGIA_GPU":                      # a conta de cabos não tem medida: só contagem
                self.assertIn("(fonte: med)", v["frase"], v["codigo"])


if __name__ == "__main__":
    unittest.main()
