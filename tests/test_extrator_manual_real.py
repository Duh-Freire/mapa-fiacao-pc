"""Extrator de conectores no manual real da Gigabyte B550M AORUS ELITE (Rev. 1201, p. 4).

O PDF é do fabricante e fica em `dados_locais/` (fora do git): sem ele, os testes são pulados.
Critério: dos 14 conectores do gabarito (medido à mão, ~1 mm), >= 12 a até 3 mm e nenhum além de 6 mm.
"""

import json
import math
import sys
import unittest

import base
from tools import pdf_vetor_svg
from tools.extrator_pdf.extrator import extrair
from tools.extrator_pdf.leitor import Documento
from tools.extrator_pdf.texto import extrair_palavras

MANUAL = base.RAIZ / "dados_locais" / "manuais" / "gigabyte_b550m-aorus-elite_rev1201.pdf"
GABARITO = base.RAIZ / "tests" / "dados" / "gabarito_b550m_conectores.json"
PAGINA = 4


@unittest.skipUnless(MANUAL.exists(), "manual real não está em dados_locais/manuais (pulado)")
class TestManualReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = Documento.abrir(MANUAL)
        cls.gab = json.loads(GABARITO.read_text(encoding="utf-8"))["conectores"]
        cls.ex = extrair(cls.doc, PAGINA, (244, 244), list(cls.gab))

    def test_leitor_le_pdf_com_object_streams(self):
        self.assertEqual(len(self.doc.paginas()), 42)
        self.assertFalse(self.doc.reconstruido)
        self.assertIn("c", {e[0] for e in self.doc.xref.values()})   # há objetos em ObjStm

    def test_rotulos_verticais_e_horizontais(self):
        palavras, avisos = extrair_palavras(self.doc.pagina(PAGINA))
        por_texto = {w.texto: w for w in palavras}
        self.assertEqual(por_texto["CPU_FAN"].rotacao, 0)
        self.assertEqual(por_texto["D_LED2"].rotacao, 90)
        self.assertEqual(por_texto["LED_C2"].rotacao, 90)
        self.assertEqual([a for a in avisos if "ToUnicode" in a], [])

    def test_contorno_da_placa(self):
        x0, y0, x1, y1 = self.ex.contorno
        self.assertAlmostEqual((x1 - x0) / (y1 - y0), 1.0, delta=0.02)   # placa quadrada (244 x 244)
        self.assertGreater(x1 - x0, 250)

    def test_14_conectores_contra_o_gabarito(self):
        achados = {r.nome: r for r in self.ex.resultados if r.achado}
        self.assertEqual(sorted(achados), sorted(self.gab), "conectores não achados")
        linhas = []
        for nome in sorted(self.gab):
            r = achados[nome]
            x, y = (round(v, 1) for v in self._mm(r))
            gx, gy = self.gab[nome]
            linhas.append((nome, x, y, gx, gy, math.hypot(x - gx, y - gy), r.confianca))
        print("\n%-9s %7s %7s | %7s %7s | %6s  %s" % ("conector", "x_mm", "y_mm", "gab_x", "gab_y", "dist", "confiança"),
              file=sys.stderr)
        for l in linhas:
            print("%-9s %7.1f %7.1f | %7.1f %7.1f | %5.1f   %s" % l, file=sys.stderr)
        dists = [l[5] for l in linhas]
        dentro3 = sum(1 for d in dists if d <= 3.0)
        print("dentro de 3 mm: %d de %d; maior distância: %.1f mm" % (dentro3, len(dists), max(dists)), file=sys.stderr)
        self.assertGreaterEqual(dentro3, 12)
        self.assertLessEqual(max(dists), 6.0)

    def _mm(self, r):
        from tools.extrator_pdf import associacao as ass
        return ass.pt_para_mm(r.grupo.centro, self.ex.contorno, self.ex.placa_mm)

    def test_setas_levam_aos_conectores_da_borda_de_baixo(self):
        for nome in ("F_AUDIO", "F_USB1", "F_U32", "F_PANEL", "SYS_FAN2", "D_LED1", "LED_C1"):
            r = next(r for r in self.ex.resultados if r.nome == nome)
            self.assertEqual(r.metodo, "seta", nome)
            self.assertEqual(r.confianca, "alta", nome)

    def test_confianca_declarada_com_motivo(self):
        for r in self.ex.resultados:
            self.assertIn(r.confianca, ("alta", "media", "baixa"))
            self.assertTrue(r.motivo)

    def test_sem_nomes_acha_todos_os_rotulos_do_gabarito(self):
        ex = extrair(self.doc, PAGINA, (244, 244))
        achados = {r.nome for r in ex.resultados if r.achado}
        self.assertTrue(set(self.gab) <= achados, set(self.gab) - achados)

    def test_conversor_svg_le_a_pagina_do_manual(self):
        pg = self.doc.pagina(PAGINA)
        svg, n = pdf_vetor_svg.converter(pg.conteudo(), pg.mediabox, 1)
        self.assertGreater(n, 250)
        self.assertIn('viewBox="0 0 396.', svg)


if __name__ == "__main__":
    unittest.main()
