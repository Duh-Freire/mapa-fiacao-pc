"""Extrator no estilo "numerado" (ASUS): serigrafia colada ao conector, pinos em grade, círculos numerados com linha guia.

1. PDF sintético (sempre roda): headers de células e de contorno com pinos, conector de energia de passo maior, SATA sem
   pino, slot PCIe, a armadilha do rótulo "na diagonal" do corpo vizinho e a decoração preta sólida.
2. Manual real da ASUS TUF GAMING B550M-PLUS (E17265, AES-256), p. 11: 22 conectores contra o gabarito conferido na tela
   de revisão. Pulado se o PDF não estiver em dados_locais/ (o manual não é redistribuído).
"""
import json
import math
import unittest

import base
import gerador_pdf as g
from tools.extrator_pdf import numerado
from tools.extrator_pdf.extrator import extrair
from tools.extrator_pdf.leitor import Documento

RAIZ = base.RAIZ
MANUAL_ASUS = RAIZ / "dados_locais" / "manuais" / "asus_tuf-gaming-b550m-plus_E17265.pdf"
GABARITO_ASUS = RAIZ / "tests" / "dados" / "gabarito_asus_b550m_plus_conectores.json"

ALT = 300.0                      # altura da página sintética (o PDF tem y para cima; o extrator devolve y para baixo)
PLACA = (50.0, 50.0, 250.0, 250.0)   # contorno da placa na página exibida (200 pt = 244 mm)
VERDE = b"0.2136 0.89 0"


def _y(y):
    return ALT - y


def ret_arredondado(x0, y0, x1, y1, r=3.0):
    """Contorno da placa: retângulo de cantos arredondados (y da página exibida)."""
    k = 0.5523 * r
    a, b, c, d = x0, _y(y1), x1, _y(y0)          # no espaço do PDF
    return (b"0 0 0 RG 0.5 w %g %g m %g %g l %g %g %g %g %g %g c %g %g l %g %g %g %g %g %g c "
            b"%g %g l %g %g %g %g %g %g c %g %g l %g %g %g %g %g %g c h S\n"
            % (a + r, b, c - r, b, c - r + k, b, c, b + r - k, c, b + r,
               c, d - r, c, d - r + k, c - r + k, d, c - r, d,
               a + r, d, a + r - k, d, a, d - r + k, a, d - r,
               a, b + r, a, b + r - k, a + r - k, b, a + r, b))


def circulo_numerado(cx, cy, n, r=3.7):
    k = 0.5523 * r
    y = _y(cy)
    s = (VERDE + b" rg %g %g m %g %g %g %g %g %g c %g %g %g %g %g %g c %g %g %g %g %g %g c %g %g %g %g %g %g c f\n"
         % (cx + r, y, cx + r, y + k, cx + k, y + r, cx, y + r, cx - k, y + r, cx - r, y + k, cx - r, y,
            cx - r, y - k, cx - k, y - r, cx, y - r, cx + k, y - r, cx + r, y - k, cx + r, y))
    return s + b"0 0 0 rg BT /F1 3 Tf 1 0 0 1 %g %g Tm (%s) Tj ET\n" % (cx - 0.9 * len(str(n)), y - 1.0, str(n).encode())


def guia(x0, y0, x1, y1):
    return VERDE + b" RG 0.3 w %g %g m %g %g l S\n" % (x0, _y(y0), x1, _y(y1))


def rotulo(x, y_base, texto, tam=1.6, vertical=False):
    m = b"0 1 -1 0" if vertical else b"1 0 0 1"
    return b"0 0 0 rg BT /F1 %g Tf %s %g %g Tm (%s) Tj ET\n" % (tam, m, x, _y(y_base), texto.encode())


def header_contorno(x, y, w, h, pinos):
    """Header de contorno (fan): retângulo contornado com pinos pretos (x, y = canto superior esquerdo exibido)."""
    s = b"0 0 0 RG 0.3 w %g %g %g %g re S\n" % (x, _y(y + h), w, h)
    for px, py in pinos:
        s += b"0 0 0 rg %g %g 1.2 1.2 re f\n" % (px - 0.6, _y(py) - 0.6)
    return s


def header_celulas(x, y, n, passo):
    """Fileira de células contornadas (uma por pino), cada uma com o pino dentro."""
    s = b""
    for i in range(n):
        cx = x + i * passo
        s += b"0 0 0 RG 0.2 w %g %g %g %g re S\n" % (cx, _y(y + passo), passo, passo)
        s += b"0 0 0 rg %g %g 0.9 0.9 re f\n" % (cx + passo / 2 - 0.45, _y(y + passo / 2) - 0.45)
    return s


def pagina_numerada():
    passo = 2.54 * 200 / 244
    c = ret_arredondado(*PLACA)
    # CPU_FAN: header de contorno 8,4 x 5 com 4 pinos, rótulo à esquerda
    c += header_contorno(180, 70, 8.4, 5.0, [(181.2 + i * passo, 72.5) for i in range(4)])
    c += rotulo(168.0, 73.2, "CPU_FAN")
    # a armadilha da ASUS: RGB_HEADER2 (células) com o rótulo encostando na quina do corpo do CHA_FAN2 (contorno)
    c += header_celulas(100.0, 232.9, 4, passo)
    c += rotulo(95.3, 231.9, "RGB_HEADER2", 1.4)                     # termina em ~109,1: a 0,4 pt da quina do CHA_FAN2
    c += header_contorno(109.5, 231.5, 8.2, 4.8, [(110.7 + i * passo, 233.9) for i in range(4)])
    c += rotulo(110.0, 229.6, "CHA_FAN2", 1.5)
    # EATX12V: conector de energia de passo 4,2 mm (células soltas no agrupamento por 2,54 mm), dentro de um contorno
    c += b"0 0 0 RG 0.3 w 60 %g 13.5 7.5 re S\n" % _y(62.5)
    for i, (px, py) in enumerate([(61, 56), (64.2, 56), (67.4, 56), (70.6, 56), (61, 59.2), (64.2, 59.2), (67.4, 59.2), (70.6, 59.2)]):
        c += b"0 0 0 RG 0.2 w %g %g 2.5 2.5 re S\n" % (px, _y(py + 2.5))
    c += rotulo(60.5, 54.0, "EATX12V")
    # SATA6G_1: sem pino desenhado (preenchimento branco + contorno), rótulo acima; ao lado, decoração preta sólida
    c += b"1 1 1 rg 200 %g 12 5 re f 0 0 0 RG 0.3 w 200 %g 12 5 re S\n" % (_y(236), _y(236))
    c += rotulo(200.5, 229.5, "SATA6G_1")
    c += b"0 0 0 rg 212.5 %g 4.5 5 re f\n" % _y(234)
    # slot PCIe com o rótulo dentro
    c += b"1 1 1 rg 70 %g 68 6 re f 0 0 0 RG 0.3 w 70 %g 68 6 re S\n" % (_y(166), _y(166))
    c += rotulo(95.0, 163.6, "PCIEX16_1", 2.0)
    # círculos numerados com linha guia (fora da placa) até o conector
    c += circulo_numerado(184.0, 40.0, 1) + guia(184.0, 43.7, 184.0, 70.0)
    c += circulo_numerado(104.0, 265.0, 2) + guia(104.0, 261.3, 104.0, 237.0)
    c += circulo_numerado(113.0, 275.0, 3) + guia(113.0, 271.3, 113.0, 236.3)
    c += circulo_numerado(66.0, 30.0, 4) + guia(66.0, 33.7, 66.0, 55.0)
    c += circulo_numerado(206.0, 265.0, 5) + guia(206.0, 261.3, 206.0, 236.0)
    return g.pagina_simples(c, largura=300, altura=int(ALT))


NOMES = ["CPU_FAN", "RGB_HEADER2", "CHA_FAN2", "EATX12V", "SATA6G_1", "PCIEX16_1"]
ESPERADO_PT = {                       # centro do corpo (pt, página exibida)
    "CPU_FAN": (184.2, 72.5),
    "RGB_HEADER2": (100.0 + 2 * 2.54 * 200 / 244, 232.9 + 2.54 * 200 / 244 / 2),
    "CHA_FAN2": (113.6, 233.9),
    "EATX12V": (66.75, 58.75),
    "SATA6G_1": (206.0, 233.5),
    "PCIEX16_1": (104.0, 163.0),
}


def mm(p):
    return ((p[0] - PLACA[0]) * 244 / 200, (p[1] - PLACA[1]) * 244 / 200)


class TestNumeradoSintetico(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ex = extrair(pagina_numerada(), 1, (244, 244), NOMES)
        cls.por_nome = {r.nome: r for r in cls.ex.resultados}

    def test_estilo_detectado_automaticamente(self):
        self.assertEqual(self.ex.estilo, "numerado")
        self.assertEqual(tuple(round(v) for v in self.ex.contorno), PLACA)

    def test_cada_rotulo_no_seu_conector(self):
        for nome, esperado in ESPERADO_PT.items():
            r = self.por_nome[nome]
            with self.subTest(nome=nome):
                self.assertTrue(r.achado, r.motivo)
                ex, ey = mm(esperado)
                ax, ay = mm(r.grupo.centro)
                self.assertLess(math.hypot(ax - ex, ay - ey), 1.5, (nome, (ax, ay), (ex, ey)))

    def test_rotulo_na_quina_do_vizinho_nao_rouba_o_corpo(self):
        rgb, cha = self.por_nome["RGB_HEADER2"].grupo, self.por_nome["CHA_FAN2"].grupo
        self.assertEqual(rgb.n_pinos, 4)
        self.assertLess(rgb.x1, 109.5)                                  # as células, não o header do fan
        self.assertGreaterEqual(cha.x0, 109.0)

    def test_energia_de_passo_maior_vira_um_corpo_so(self):
        self.assertEqual(self.por_nome["EATX12V"].grupo.n_pinos, 8)

    def test_decoracao_preta_nao_e_conector_e_linha_guia_confirma(self):
        sata = self.por_nome["SATA6G_1"]
        self.assertLess(sata.grupo.x1, 212.4)
        self.assertEqual(sata.confianca, "alta")
        self.assertIn("linha guia", sata.motivo)

    def test_estilo_setas_forcado_continua_disponivel(self):
        ex = extrair(pagina_numerada(), 1, (244, 244), NOMES, estilo="setas")
        self.assertEqual(ex.estilo, "setas")
        with self.assertRaises(ValueError):
            extrair(pagina_numerada(), 1, (244, 244), NOMES, estilo="outro")

    def test_pagina_sem_circulos_numerados_nao_e_numerada(self):
        from tools.extrator_pdf.formas import extrair_formas
        from tools.extrator_pdf.texto import extrair_palavras
        pg = Documento(g.pagina_simples(ret_arredondado(*PLACA) + rotulo(100, 100, "CPU_FAN"), 300, 300)).pagina(1)
        self.assertFalse(numerado.parece_numerado(extrair_palavras(pg)[0], extrair_formas(pg)[0]))


class TestConversorSvg(unittest.TestCase):
    def test_cm_dentro_de_texto_nao_e_operador(self):
        """Regressão (ASUS p. 11): a cota "24.4cm(9.6in)" fazia o conversor ler "cm" como operador e quebrar."""
        from tools import pdf_vetor_svg
        conteudo = rb"BT /F1 3 Tf 1 0 0 1 10 10 Tm (24.4cm\(9.6in\)) Tj ET 0 0 0 RG 10 10 m 50 50 l S 1 0 0 1 5 5 cm 0 0 m 10 0 l S"
        svg, n = pdf_vetor_svg.converter(conteudo, [0, 0, 100, 100], 1)
        self.assertEqual(n, 2)
        self.assertIn('d="M5.0 95.0L15.0 95.0"', svg)              # o "cm" de verdade (depois do texto) foi aplicado


@unittest.skipUnless(MANUAL_ASUS.exists(), "manual da ASUS não está em dados_locais/ (não é redistribuído)")
class TestManualAsus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gab = json.loads(GABARITO_ASUS.read_text(encoding="utf-8"))
        cls.ex = extrair(Documento.abrir(MANUAL_ASUS), cls.gab["pagina"], cls.gab["placa_mm"], list(cls.gab["conectores"]))

    def test_estilo_numerado_e_contorno_igual_a_cota_de_24_4_cm(self):
        self.assertEqual(self.ex.estilo, "numerado")
        x0, y0, x1, y1 = self.ex.contorno
        self.assertAlmostEqual(x1 - x0, 184.7, delta=0.5)              # cota 24,4 cm de ponta de seta a ponta de seta

    def test_conectores_contra_o_gabarito(self):
        por_nome = {r.nome: r for r in self.ex.resultados}
        piores = []
        for nome, (gx, gy) in self.gab["conectores"].items():
            r = por_nome[nome]
            with self.subTest(nome=nome):
                self.assertTrue(r.achado, r.motivo)
                from tools.extrator_pdf import associacao as ass
                x, y = ass.pt_para_mm(r.grupo.centro, self.ex.contorno, self.ex.placa_mm)
                d = math.hypot(x - gx, y - gy)
                piores.append(d)
                self.assertLess(d, 3.0, (nome, round(x, 1), round(y, 1)))
                self.assertIn(r.confianca, ("alta", "media"))
        self.assertEqual(len(piores), len(self.gab["conectores"]))

    def test_conferencias_fisicas_independentes(self):
        """Medidas que não dependem do algoritmo: passo dos SATA (~16,9 mm) e conector de 24 pinos na borda direita."""
        por_nome = {r.nome: r for r in self.ex.resultados}
        from tools.extrator_pdf import associacao as ass

        def xy(n):
            return ass.pt_para_mm(por_nome[n].grupo.centro, self.ex.contorno, self.ex.placa_mm)
        xs = [xy(f"SATA6G_{i}")[0] for i in (4, 3, 2, 1)]
        for a, b in zip(xs, xs[1:]):
            self.assertAlmostEqual(b - a, 16.9, delta=0.6)
        self.assertGreater(xy("EATXPWR")[0], 230)


if __name__ == "__main__":
    unittest.main()
