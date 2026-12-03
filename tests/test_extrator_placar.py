"""Placar do extrator nos manuais reais (dados_locais/, fora do git): nenhum conector conferido pode sair errado."""
import unittest

import base  # noqa: F401  (coloca a raiz do projeto no sys.path)
from tools import placar_extrator as P

LEGIVEIS = [p for p in P.disponiveis() if not p[0].startswith("asrock_")]   # ASRock: desenho sem texto (precisa de OCR)


@unittest.skipUnless(LEGIVEIS, "manuais dos fabricantes (dados_locais/) ficam fora do git: teste pulado")
class TestPlacar(unittest.TestCase):
    def test_nenhum_conector_errado(self):
        for ficha, manual, pagina, placa in LEGIVEIS:
            with self.subTest(ficha=ficha):
                r = P.rodar(ficha, manual, pagina, placa)
                self.assertNotIn("erro", r, r.get("erro"))
                ruins = {n: v for n, v in r["linhas"].items() if v[0] != "certo"}
                self.assertEqual(ruins, {}, "fora de 5 mm ou não achado")
                self.assertEqual(len(r["linhas"]), r["n"], "conector da ficha sem resultado")
