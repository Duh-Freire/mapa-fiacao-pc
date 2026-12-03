"""Idiomas e regiões (etapa 1 de docs/ESTRATEGIA_GLOBAL.md).

- pt-BR é o texto-fonte: `tr` devolve o texto como está (a saída em português não muda; `tools/hash_saida.py` confere
  byte a byte os mapas de exemplo).
- Inglês: as traduções carregam sem conflito, os campos {...} batem com o português e os mapas de exemplo saem sem
  nenhum texto faltando e sem defeito de layout.
"""
import json
import re
import unittest

import base  # noqa: F401
from fiacao import i18n, regiao
from fiacao.layout import folhas, pagina
from fiacao.util import fmt_decimal, ler_json, para_decimal

EXEMPLOS = ["exemplos/teste_e2e/build_aceito.json", "exemplos/teste_e2e_2/build_aceito.json",
            "exemplos/pc_real/build_aceito.json", "fixtures/sky_two_aceito.json"]
CAMPO = re.compile(r"\{([a-z_0-9]+)\}")


class TestMecanismo(unittest.TestCase):
    def test_portugues_e_o_texto_fonte(self):
        self.assertEqual(i18n.tr("Faltam {n} cabo(s) PCIe na fonte.", n=2), "Faltam 2 cabo(s) PCIe na fonte.")
        self.assertEqual(i18n.tr("a{b}c"), "a{b}c")                    # sem parâmetros, chave literal não é formatada

    def test_traducoes_carregam_sem_conflito_e_com_os_mesmos_campos(self):
        cat = i18n.catalogo("en")
        self.assertGreater(len(cat), 500)
        ruins = [k for k, v in cat.items() if set(CAMPO.findall(k)) != set(CAMPO.findall(v)) or not v.strip()]
        self.assertEqual(ruins, [])

    def test_numero_e_regiao(self):
        self.assertEqual(fmt_decimal(para_decimal(1.8)), "1,8")
        with regiao.usar("US"):
            self.assertEqual(i18n.idioma(), "en")
            self.assertEqual(fmt_decimal(para_decimal(1.8)), "1.8")
            self.assertAlmostEqual(folhas.W_UTIL, 243.4, delta=0.01)
        with regiao.usar("BR"):
            self.assertEqual((folhas.W_UTIL, folhas.H_UTIL), (261.0, 399.0))

    def test_regiao_desconhecida(self):
        with self.assertRaises(ValueError):
            with regiao.usar("XX"):
                pass


class TestMapasEmIngles(unittest.TestCase):
    def test_exemplos_sem_texto_faltando_e_sem_defeito(self):
        for cod in ("INT", "US"):
            i18n.faltando.clear()
            with regiao.usar(cod):
                for f in EXEMPLOS:
                    with self.subTest(regiao=cod, build=f):
                        r = pagina.gerar_com_info(ler_json(base.RAIZ / f))
                        self.assertIn('lang="en"', r.html[:200])
                        self.assertEqual(r.info["defeitos"], [])
            self.assertEqual(sorted(i18n.faltando), [], cod)

    def test_a3_em_ingles_sai_completo(self):
        with regiao.usar("INT"):
            r = pagina.gerar_com_info(ler_json(base.RAIZ / "exemplos/teste_e2e/build_aceito.json"))
        self.assertEqual({v["formato"] for v in r.info["formatos"].values()}, {"completo"})


if __name__ == "__main__":
    unittest.main()
