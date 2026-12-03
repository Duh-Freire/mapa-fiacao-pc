"""Análise automática das contribuições (fiacao/analise.py): normas, física e acervo, sem revisor humano.

- As 77 peças atuais passam sem erro (as faixas valem para peças reais).
- Valor contra a norma, fora do possível ou coordenada fora da placa: pacote recusado, nada gravado.
- Valor que destoa do acervo: entra, com alerta, e não sobe sozinho para curado.
- 3 montagens iguais, sem alerta e com fonte do fabricante: curado automático (verificacao-automatica).
"""
import copy
import shutil
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import acervo, analise
from fiacao.util import ler_json

SHAS = [c * 64 for c in "abcdef"]


def pacote_de(entrada, sha, data="2026-12-03"):
    return {"formato": acervo.FORMATO, "versao": acervo.VERSAO, "data": data,
            "pecas": [{"aceite_sha256": sha, "entrada": copy.deepcopy(entrada)}]}


class TestSemente(unittest.TestCase):
    def test_o_acervo_atual_nao_tem_erro(self):
        es = [ler_json(a) for a in sorted((base.RAIZ / "catalog").glob("*.json"))]
        faixas = analise.faixas_do_acervo(es)
        erros = {e["modelo"]: analise.checar(e, faixas)[0] for e in es}
        self.assertEqual({k: v for k, v in erros.items() if v}, {})


class TestCruzamentos(unittest.TestCase):
    def setUp(self):
        self.ak = ler_json(base.RAIZ / "catalog/deepcool_ak400.json")
        self.mb = ler_json(base.RAIZ / "catalog/gigabyte_b550m-aorus-elite.json")

    def erros(self, e):
        return analise.checar(e)[0]

    def test_norma(self):
        e = copy.deepcopy(self.ak)
        e["portas"][0]["tensao_v"]["valor"] = 5
        self.assertTrue(any("norma" in x for x in self.erros(e)))

    def test_fisica(self):
        e = copy.deepcopy(self.ak)
        e["portas"][0]["consumo_a"]["valor"] = 40
        self.assertTrue(self.erros(e))
        e = copy.deepcopy(self.ak)
        e["dimensoes_mm"]["altura"] = 900
        self.assertTrue(any("altura" in x for x in self.erros(e)))

    def test_coordenada_fora_da_placa(self):
        e = copy.deepcopy(self.mb)
        p = next(p for p in e["portas"] if p.get("coordenadas"))
        p["coordenadas"]["x"] = 400
        self.assertTrue(any("fora da placa" in x for x in self.erros(e)))

    def test_destoa_do_acervo_e_alerta(self):
        es = [ler_json(a) for a in sorted((base.RAIZ / "catalog").glob("*.json"))]
        faixas = analise.faixas_do_acervo(es)
        e = copy.deepcopy(self.ak)
        e["portas"][0]["consumo_a"]["valor"] = 2.9           # possível, mas muito acima dos fans do acervo
        erros, alertas = analise.checar(e, faixas)
        self.assertEqual(erros, [])
        self.assertTrue(any("destoa" in x for x in alertas))


class TestFluxoAutomatico(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.ak = ler_json(base.RAIZ / "catalog/deepcool_ak400.json")

    def test_recusado_nao_grava(self):
        e = copy.deepcopy(self.ak)
        e["portas"][0]["tensao_v"]["valor"] = 5
        cod, _, erros = acervo.analisar(self.dir, pacote_de(e, SHAS[0]))
        self.assertEqual(cod, 1)
        self.assertIn("RECUSADO", erros[-1])
        cod, _, _ = acervo.incorporar(self.dir, pacote_de(e, SHAS[0]))
        self.assertEqual(cod, 1)
        self.assertEqual(list(self.dir.glob("*.json")), [])

    def test_tres_montagens_iguais_curam_sozinhas(self):
        niveis = []
        for sha in SHAS[:3]:
            cod, linhas, erros = acervo.analisar(self.dir, pacote_de(self.ak, sha))
            self.assertEqual((cod, erros), (0, []))
            self.assertIn("ACEITO", linhas[-1])
            self.assertEqual(acervo.incorporar(self.dir, pacote_de(self.ak, sha))[0], 0)
            niveis.append(ler_json(self.dir / "deepcool_ak400.json")["curadoria"]["nivel"])
        self.assertEqual(niveis, ["pendente", "confirmado", "curado"])
        cur = ler_json(self.dir / "deepcool_ak400.json")["curadoria"]
        self.assertEqual(cur["revisao"]["revisor"], analise.REVISOR_AUTOMATICO)

    def test_peca_com_alerta_nao_cura_sozinha(self):
        e = copy.deepcopy(self.ak)
        e["sources"][0]["tipo"] = "manual"
        e["sources"][0]["url"] = None                              # manual sem endereço: alerta
        for sha in SHAS[:4]:
            self.assertEqual(acervo.incorporar(self.dir, pacote_de(e, sha))[0], 0)
        self.assertEqual(ler_json(self.dir / "deepcool_ak400.json")["curadoria"]["nivel"], "confirmado")

    def test_limite_de_pecas_por_pacote(self):
        pac = pacote_de(self.ak, SHAS[0])
        pac["pecas"] = pac["pecas"] * (analise.MAX_PECAS_POR_PACOTE + 1)
        self.assertTrue(any("limite" in x for x in acervo.validar_pacote(pac)))


if __name__ == "__main__":
    unittest.main()
