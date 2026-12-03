"""Extrator de PDF: texto com posição, formas vetoriais, associação rótulo -> conector e CLI (PDFs sintéticos)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import base  # noqa: F401  (coloca a raiz do projeto no sys.path)
import gerador_pdf as g
from tools.extrator_pdf import associacao as ass
from tools.extrator_pdf import cli
from tools.extrator_pdf.extrator import comparar_gabarito, extrair
from tools.extrator_pdf.formas import extrair_formas
from tools.extrator_pdf.leitor import Documento, ErroPdf
from tools.extrator_pdf.texto import extrair_palavras

LARG, ALT = 300, 200


def pagina(conteudo, **kw):
    return Documento(g.pagina_simples(conteudo, largura=kw.pop("largura", LARG), altura=kw.pop("altura", ALT), **kw)).paginas()[0]


def palavras(conteudo, **kw):
    return extrair_palavras(pagina(conteudo, **kw))[0]


class TestTexto(unittest.TestCase):
    def assertCaixa(self, w, esperado, tol=0.05):
        for a, b in zip(w.caixa, esperado):
            self.assertAlmostEqual(a, b, delta=tol, msg="%s != %s" % (w.caixa, esperado))

    def test_caixa_de_palavra_horizontal(self):
        # Courier 10 pt, 0,6 em por glifo: 7 letras = 42 pt; altura de maiúscula = 0,72 em
        (w,) = palavras(b"BT /F1 10 Tf 1 0 0 1 50 100 Tm (CPU_FAN) Tj ET")
        self.assertEqual((w.texto, w.rotacao), ("CPU_FAN", 0))
        self.assertCaixa(w, (50, ALT - 100 - 7.2, 92, ALT - 100))
        self.assertAlmostEqual(w.tamanho, 10)

    def test_rotacao_90_e_270(self):
        (a,) = palavras(b"BT /F1 10 Tf 0 1 -1 0 50 100 Tm (ABC) Tj ET")
        self.assertEqual(a.rotacao, 90)       # lê de baixo para cima
        self.assertCaixa(a, (50 - 7.2, ALT - 100 - 18, 50, ALT - 100))
        (b,) = palavras(b"BT /F1 10 Tf 0 -1 1 0 50 100 Tm (ABC) Tj ET")
        self.assertEqual(b.rotacao, 270)      # lê de cima para baixo
        self.assertCaixa(b, (50, ALT - 100, 57.2, ALT - 100 + 18))

    def test_pagina_girada_gira_o_texto(self):
        (w,) = palavras(b"BT /F1 10 Tf 1 0 0 1 50 100 Tm (ABCDEFG) Tj ET", rotate=90)
        self.assertEqual(w.rotacao, 270)
        self.assertCaixa(w, (100, 50, 107.2, 92))

    def test_fonte_type0_com_tounicode(self):
        (w,) = palavras(b"BT /F2 10 Tf 1 0 0 1 50 100 Tm <" + g.codificar_cid("D_LED1").hex().encode() + b"> Tj ET")
        self.assertEqual(w.texto, "D_LED1")
        self.assertCaixa(w, (50, ALT - 107.2, 86, ALT - 100))

    def test_winansi_acentos(self):
        (w,) = palavras(b"BT /F1 10 Tf 1 0 0 1 10 10 Tm (A\xe7\xe3o) Tj ET")
        self.assertEqual(w.texto, "Ação")

    def test_palavras_separadas_por_espaco_e_por_ajuste_do_tj(self):
        ws = palavras(b"BT /F1 10 Tf 1 0 0 1 10 100 Tm (AB CD) Tj ET")
        self.assertEqual([w.texto for w in ws], ["AB", "CD"])
        ws = palavras(b"BT /F1 10 Tf 1 0 0 1 10 100 Tm [(AB) -1000 (CD)] TJ ET")
        self.assertEqual([w.texto for w in ws], ["AB", "CD"])      # +10 pt de folga
        ws = palavras(b"BT /F1 10 Tf 1 0 0 1 10 100 Tm [(AB) -100 (CD)] TJ ET")
        self.assertEqual([w.texto for w in ws], ["ABCD"])          # kerning pequeno junta
        self.assertCaixa(ws[0], (10, ALT - 107.2, 10 + 4 * 6 + 1, ALT - 100))

    def test_tc_tw_tz_ts(self):
        (w,) = palavras(b"BT /F1 10 Tf 2 Tc 1 0 0 1 10 100 Tm (ABC) Tj ET")
        self.assertAlmostEqual(w.x1 - w.x0, 2 * 8 + 6, delta=0.05)           # avanço 6+2
        (w,) = palavras(b"BT /F1 10 Tf 50 Tz 1 0 0 1 10 100 Tm (AB) Tj ET")
        self.assertAlmostEqual(w.x1 - w.x0, 6, delta=0.05)                   # escala horizontal 50%
        ws = palavras(b"BT /F1 10 Tf 20 Tw 1 0 0 1 10 100 Tm (A B) Tj ET")
        self.assertAlmostEqual(ws[1].x0, 10 + 6 + 6 + 20, delta=0.05)        # Tw só no espaço
        (w,) = palavras(b"BT /F1 10 Tf 5 Ts 1 0 0 1 10 100 Tm (A) Tj ET")
        self.assertAlmostEqual(w.y1, ALT - 105, delta=0.05)                  # elevação

    def test_td_tdmaiusculo_tstar_aspas(self):
        c = (b"BT /F1 10 Tf 10 TL 1 0 0 1 50 100 Tm (A) Tj T* (B) Tj 20 0 Td (C) Tj 0 -10 TD (D) Tj "
             b"(E) ' 2 1 (F) \" ET")
        ws = {w.texto: w for w in palavras(c)}
        base_y = lambda w: round(w.y1)  # noqa: E731 (baseline na página)
        self.assertEqual(base_y(ws["A"]), ALT - 100)
        self.assertEqual(base_y(ws["B"]), ALT - 90)
        self.assertAlmostEqual(ws["C"].x0, 70, delta=0.05)                   # Td acumula na linha de texto
        self.assertEqual(base_y(ws["C"]), ALT - 90)
        self.assertEqual(base_y(ws["D"]), ALT - 80)                          # TD desce 10 e fixa TL = 10
        self.assertEqual(base_y(ws["E"]), ALT - 70)                          # ' = T* + Tj
        self.assertEqual(base_y(ws["F"]), ALT - 60)                          # " = Tw, Tc, T*, Tj

    def test_cm_q_Q(self):
        c = (b"q 2 0 0 2 10 20 cm BT /F1 5 Tf 1 0 0 1 10 10 Tm (A) Tj ET Q "
             b"BT /F1 10 Tf 1 0 0 1 100 100 Tm (B) Tj ET")
        ws = {w.texto: w for w in palavras(c)}
        self.assertAlmostEqual(ws["A"].x0, 30, delta=0.05)
        self.assertAlmostEqual(ws["A"].y1, ALT - 40, delta=0.05)
        self.assertAlmostEqual(ws["A"].x1 - ws["A"].x0, 6, delta=0.05)       # 0,6 em x 5 pt x escala 2
        self.assertAlmostEqual(ws["B"].x0, 100, delta=0.05)                  # Q restaurou a CTM

    def test_form_xobject_e_object_stream(self):
        form = b"BT /F1 10 Tf 1 0 0 1 0 0 Tm (FORM) Tj ET"
        for obj in (False, True):
            ws = palavras(b"/Fm1 Do", formularios={"Fm1": (form, "1 0 0 1 100 50")}, objstm=obj)
            self.assertEqual([w.texto for w in ws], ["FORM"])
            self.assertAlmostEqual(ws[0].x0, 100, delta=0.05)
            self.assertAlmostEqual(ws[0].y1, ALT - 50, delta=0.05)

    def test_texto_invisivel_nao_conta(self):
        self.assertEqual(palavras(b"BT /F1 10 Tf 3 Tr 1 0 0 1 10 10 Tm (OCR) Tj ET"), [])

    def test_aviso_de_fonte_ausente(self):
        _, avisos = extrair_palavras(pagina(b"BT /Fx 10 Tf 1 0 0 1 10 10 Tm (A) Tj ET"))
        self.assertTrue(any("Fx" in a for a in avisos))


class TestFormas(unittest.TestCase):
    def formas(self, conteudo, **kw):
        return extrair_formas(pagina(conteudo, **kw))[0]

    def test_retangulo_triangulo_linha(self):
        fs = self.formas(b"10 10 20 5 re S\n100 50 m 105 60 l 95 60 l h f\n0 0 m 50 0 l S")
        r, t, ln = fs
        self.assertEqual((r.tipo, t.tipo, ln.tipo), ("retangulo", "triangulo", "linha"))
        self.assertEqual([round(v, 2) for v in r.caixa], [10, ALT - 15, 30, ALT - 10])
        ponta, meio = t.ponta
        self.assertEqual((round(ponta[0], 2), round(ponta[1], 2)), (100, ALT - 50))   # vértice agudo
        self.assertEqual((round(meio[0], 2), round(meio[1], 2)), (100, ALT - 60))
        self.assertEqual([[round(v, 2) for v in p] for p in ln.extremos], [[0, ALT], [50, ALT]])

    def test_subcaminhos_viram_formas_separadas(self):
        fs = self.formas(b"0 0 5 5 re 10 0 5 5 re 20 0 m 30 0 l S")
        self.assertEqual([f.tipo for f in fs], ["retangulo", "retangulo", "linha"])
        self.assertEqual(len({f.caminho for f in fs}), 1)

    def test_retangulo_girado_e_retangulo_fino(self):
        fs = self.formas(b"0.7071 0.7071 -0.7071 0.7071 50 50 cm 0 0 10 4 re S")
        self.assertEqual(fs[0].tipo, "retangulo")
        fs = self.formas(b"0 0 40 0.2 re f")
        self.assertEqual(fs[0].tipo, "linha")      # retângulo muito fino pintado = linha

    def test_curva_e_clip_ignorado(self):
        fs = self.formas(b"0 0 m 10 10 20 10 30 0 c S\n0 0 100 100 re W n\n5 5 4 4 re f")
        self.assertEqual([f.tipo for f in fs], ["curva", "retangulo"])  # o re W n (recorte) não é forma

    def test_cm_q_Q_e_form(self):
        fs = self.formas(b"q 2 0 0 2 0 0 cm 5 5 10 10 re f Q 1 1 3 3 re f")
        self.assertEqual([round(v, 2) for v in fs[0].caixa], [10, ALT - 30, 30, ALT - 10])
        self.assertEqual([round(v, 2) for v in fs[1].caixa], [1, ALT - 4, 4, ALT - 1])
        fs = self.formas(b"/Fm1 Do", formularios={"Fm1": (b"0 0 10 10 re f", "1 0 0 1 100 20")})
        self.assertEqual([round(v, 2) for v in fs[0].caixa], [100, ALT - 30, 110, ALT - 20])

    def test_cor(self):
        fs = self.formas(b"1 0 0 rg 0 0 5 5 re f 0.5 g 6 0 5 5 re f")
        self.assertEqual(fs[0].cor_preench, (1, 0, 0))
        self.assertEqual(fs[1].cor_preench, (0.5, 0.5, 0.5))


# ---------------------------------------------------------------------------- associação
# Placa 300 x 300 pt (de 50 a 350, PDF y para cima) em página 400 x 400; 150 x 150 mm => 2 pt/mm.

PLACA = (b"1 w 60 50 m 340 50 l 345 50 350 55 350 60 c 350 340 l 350 345 345 350 340 350 c 60 350 l "
         b"55 350 50 345 50 340 c 50 60 l 50 55 55 50 60 50 c h S\n")


def header(x, y, w, h, pinos):
    s = b"%g %g %g %g re S\n" % (x, y, w, h)
    for i in range(pinos):
        s += b"%g %g 3 3 re f\n" % (x + 3 + 9 * i, y + (h - 3) / 2)
    return s


def rotulo(texto, x, y, rot=0, fonte=b"F1", tam=5):
    m = {0: b"1 0 0 1", 90: b"0 1 -1 0", 270: b"0 -1 1 0"}[rot]
    return b"BT /%s %d Tf %s %g %g Tm (%s) Tj ET\n" % (fonte, tam, m, x, y, texto.encode())


def seta(x, y_cauda, y_ponta, meia_base=4, altura=6):
    """Haste vertical + cabeça triangular. Com meia_base=4 e altura=6 a base (8) é maior que os lados (7,2):
    a ponta só se acha pela haste."""
    yb = y_ponta - altura
    return (b"1 w %g %g m %g %g l S\n%g %g m %g %g l %g %g l h f\n"
            % (x, y_cauda, x, yb, x - meia_base, yb, x + meia_base, yb, x, y_ponta))


def cena():
    c = PLACA
    c += header(100, 300, 40, 10, 4) + rotulo("CPU_FAN", 100, 313)                  # vizinho acima do conector
    c += header(200, 60, 40, 10, 4) + seta(220, 36, 60) + rotulo("F_PANEL", 205, 30)  # seta vinda de baixo
    c += header(300, 200, 10, 40, 3)                                                 # vertical, rótulo à esquerda
    c += rotulo("ATX", 296, 215, rot=90)
    c += header(80, 60, 30, 10, 3) + seta(95, 36, 60, 2.5, 6) + rotulo("F_AUDIO", 80, 30)   # cabeça estreita
    c += header(150, 150, 20, 10, 2) + header(150, 189, 20, 10, 2) + rotulo("AMBIGUO", 145, 172.7)
    return c


def extrair_cena(nomes=None, **kw):
    pdf = g.pagina_simples(cena(), largura=400, altura=400, **kw)
    return extrair(pdf, 1, (150, 150), nomes)


def guia(*pts, halo=True):
    """Linha guia sem ponta (estilo MSI): traço vermelho, reta ou em L, com contorno branco largo por baixo."""
    caminho = b"%g %g m " % pts[0] + b"".join(b"%g %g l " % p for p in pts[1:]) + b"S\n"
    s = (b"q 1 1 1 RG 2 w " + caminho + b"Q\n") if halo else b""
    return s + b"q 1 0 0 RG 1 w " + caminho + b"Q\n"


def cena_guias():
    c = PLACA
    # SYS_FAN: rótulo acima da placa, linha em L até um header no meio; um header perto do rótulo engana o vizinho
    c += header(250, 250, 40, 10, 4) + header(60, 330, 20, 10, 2)
    c += rotulo("SYS_FAN", 60, 362) + guia((70, 360), (70, 255), (250, 255))
    # JFP1: rótulo abaixo da placa, linha reta subindo até o header
    c += header(150, 100, 40, 10, 4) + rotulo("JFP1", 150, 20) + guia((160, 28), (160, 100))
    # traço preto e traço vermelho todo dentro da placa não são linhas guia
    c += b"1 w 300 20 m 300 200 l S\n" + rotulo("PRETO", 295, 12) + header(290, 200, 20, 10, 2)
    c += b"q 1 0 0 RG 1 w 100 200 m 100 230 l S Q\n"
    return c


class TestLinhasGuia(unittest.TestCase):
    def setUp(self):
        pdf = g.pagina_simples(cena_guias(), largura=400, altura=400)
        self.ex = extrair(pdf, 1, (150, 150), ["SYS_FAN", "JFP1", "PRETO"])
        self.r = {r.nome: r for r in self.ex.resultados}

    def test_linha_em_l_leva_ao_conector_longe_do_rotulo(self):
        r = self.r["SYS_FAN"]
        self.assertEqual((r.metodo, r.confianca), ("seta", "alta"))
        self.assertIn("linha guia seguida", r.motivo)
        self.assertAlmostEqual(r.grupo.centro[0], 270, delta=0.1)      # header (250,250)-(290,260), não o de (60,330)
        self.assertAlmostEqual(r.grupo.y1 - r.grupo.y0, 10, delta=0.1)  # a linha não entra no grupo

    def test_linha_reta_com_contorno_branco(self):
        r = self.r["JFP1"]
        self.assertEqual((r.metodo, r.confianca), ("seta", "alta"))
        self.assertAlmostEqual(r.grupo.centro[0], 170, delta=0.1)
        self.assertEqual(r.grupo.n_pinos, 4)

    def test_traco_preto_nao_e_linha_guia(self):
        guias, _ = ass.achar_guias(self.ex.formas, self.ex.contorno)
        self.assertEqual(len(guias), 2)                                  # só as duas vermelhas que saem da placa
        self.assertNotEqual(self.r["PRETO"].metodo, "seta")             # o traço preto até o header não é seguido


def circulo(cx, cy, r):
    k = 0.5523 * r
    return (b"%g %g m %g %g %g %g %g %g c %g %g %g %g %g %g c %g %g %g %g %g %g c %g %g %g %g %g %g c h S\n"
            % (cx + r, cy, cx + r, cy + k, cx + k, cy + r, cx, cy + r, cx - k, cy + r, cx - r, cy + k, cx - r, cy,
               cx - r, cy - k, cx - k, cy - r, cx, cy - r, cx + k, cy - r, cx + r, cy - k, cx + r, cy))


def cena_slots_furos():
    c = PLACA
    # slot x16 desenhado como feixe de retas paralelas (Gigabyte); header pequeno colado ao rótulo tenta enganar
    c += b"1 w 80 200 m 230 200 l S 80 203 m 230 203 l S 80 206 m 230 206 l S\n"
    c += rotulo("PCIEX16", 80, 210) + header(60, 214, 18, 10, 2)
    # furo redondo colado ao rótulo; o header de verdade fica um pouco mais longe
    c += circulo(300, 104, 5) + rotulo("F_AUDIO", 270, 100) + header(268, 80, 20, 10, 2)
    # dois rótulos disputando o mesmo header: SYS_F fica entre A e B, mais perto de B, que é do CPU_P
    c += header(85, 300, 14, 10, 1) + rotulo("SYS_F", 100, 292) + header(116, 293, 24, 20, 2) + rotulo("CPU_P", 141.5, 300)
    return c


class TestSlotsFurosEUmPorGrupo(unittest.TestCase):
    def setUp(self):
        pdf = g.pagina_simples(cena_slots_furos(), largura=400, altura=400)
        self.ex = extrair(pdf, 1, (150, 150), ["PCIEX16", "F_AUDIO", "SYS_F", "CPU_P"])
        self.r = {r.nome: r for r in self.ex.resultados}

    def test_slot_em_feixe_de_retas(self):
        r = self.r["PCIEX16"]
        self.assertAlmostEqual(r.grupo.centro[0], 155, delta=0.5)            # meio do slot, não o header (60..78)
        self.assertAlmostEqual(r.grupo.centro[1], 400 - 203, delta=0.5)
        self.assertIn("slot", r.motivo)

    def test_furo_redondo_nao_e_conector(self):
        r = self.r["F_AUDIO"]
        self.assertAlmostEqual(r.grupo.centro[0], 278, delta=0.5)            # header (268..288), não o furo em 300

    def test_um_rotulo_por_conector(self):
        a, b = self.r["SYS_F"], self.r["CPU_P"]
        self.assertAlmostEqual(a.grupo.centro[0], 92, delta=0.5)             # header A (85..99)
        self.assertAlmostEqual(b.grupo.centro[0], 128, delta=0.5)            # header B (116..140)
        self.assertEqual(a.confianca, "media")
        self.assertIn("um rótulo por conector", a.motivo)


class TestAssociacao(unittest.TestCase):
    def setUp(self):
        self.ex = extrair_cena(["CPU_FAN", "F_PANEL", "F_AUDIO", "ATX", "AMBIGUO", "NAO_EXISTE"])
        self.r = {r.nome: r for r in self.ex.resultados}

    def xy(self, nome):
        return ass.pt_para_mm(self.r[nome].grupo.centro, self.ex.contorno, self.ex.placa_mm)

    def test_contorno_e_conversao_para_mm(self):
        x0, y0, x1, y1 = self.ex.contorno
        self.assertEqual([round(v, 1) for v in (x0, y0, x1, y1)], [50, 50, 350, 350])
        self.assertEqual(ass.pt_para_mm((50, 50), self.ex.contorno, (150, 150)), (0, 0))
        self.assertEqual(ass.pt_para_mm((350, 350), self.ex.contorno, (150, 150)), (150, 150))
        self.assertEqual(ass.pt_para_mm((200, 100), self.ex.contorno, (150, 300)), (75, 50))   # eixos independentes

    def test_vizinho_sem_seta(self):
        r = self.r["CPU_FAN"]
        self.assertEqual(r.metodo, "vizinho")
        self.assertEqual(r.confianca, "media")
        x, y = self.xy("CPU_FAN")                      # header (100,300)-(140,310) -> centro (120, 305) PDF
        self.assertAlmostEqual(x, (120 - 50) / 2, delta=0.1)
        self.assertAlmostEqual(y, (400 - 305 - 50) / 2, delta=0.1)
        self.assertIn("(abaixo)", r.motivo)           # o conector está abaixo do rótulo
        self.assertIn("sem seta", r.motivo)

    def test_seta_seguida_ate_o_conector(self):
        r = self.r["F_PANEL"]
        self.assertEqual((r.metodo, r.confianca), ("seta", "alta"))
        self.assertIn("seta seguida", r.motivo)
        self.assertIsNotNone(r.seta.cauda)
        x, y = self.xy("F_PANEL")                      # header (200,60)-(240,70): centro (220, 65)
        self.assertAlmostEqual(x, 85, delta=0.1)
        self.assertAlmostEqual(y, (400 - 65 - 50) / 2, delta=0.1)
        self.assertEqual(r.grupo.n_pinos, 4)

    def test_seta_de_cabeca_estreita(self):
        r = self.r["F_AUDIO"]
        self.assertEqual((r.metodo, r.confianca), ("seta", "alta"))
        self.assertAlmostEqual(r.grupo.centro[0], 95, delta=0.1)

    def test_seta_nao_entra_no_grupo(self):
        # a ponta toca o conector; se a seta entrasse no grupo, a caixa cresceria para baixo
        g_ = self.r["F_PANEL"].grupo
        self.assertAlmostEqual(g_.y1 - g_.y0, 10, delta=0.1)

    def test_rotulo_vertical(self):
        r = self.r["ATX"]
        self.assertEqual(r.rotacao, 90)
        self.assertTrue(r.achado)
        x, _ = self.xy("ATX")                          # header (300,200,10,40): centro x 305
        self.assertAlmostEqual(x, (305 - 50) / 2, delta=0.1)

    def test_vizinho_ambiguo_vira_baixa(self):
        r = self.r["AMBIGUO"]
        self.assertEqual(r.confianca, "baixa")
        self.assertIn("ambíguo", r.motivo)

    def test_rotulo_nao_achado(self):
        r = self.r["NAO_EXISTE"]
        self.assertFalse(r.achado)
        self.assertEqual(r.confianca, "baixa")
        self.assertIn("não achado", r.motivo)

    def test_sem_nomes_pega_padrao_de_conector(self):
        ex = extrair_cena()
        nomes = sorted({r.nome for r in ex.resultados})
        self.assertEqual(nomes, ["AMBIGUO", "ATX", "CPU_FAN", "F_AUDIO", "F_PANEL"])

    def test_nome_com_espaco_e_caixa(self):
        c = PLACA + header(100, 300, 40, 10, 4) + rotulo("Socket AM4", 100, 313)
        ex = extrair(g.pagina_simples(c, largura=400, altura=400), 1, (150, 150), ["Socket AM4", "socket am4"])
        self.assertTrue(all(r.achado for r in ex.resultados))
        self.assertEqual(len(ex.resultados), 2)

    def test_mesmo_resultado_em_object_stream(self):
        a = extrair_cena(["CPU_FAN", "F_PANEL"]).como_dict()
        b = extrair_cena(["CPU_FAN", "F_PANEL"], objstm=True).como_dict()
        self.assertEqual(a, b)

    def test_fonte_type0_nos_rotulos(self):
        c = PLACA + header(100, 300, 40, 10, 4)
        c += b"BT /F2 5 Tf 1 0 0 1 100 313 Tm <" + g.codificar_cid("CPU_FAN").hex().encode() + b"> Tj ET"
        ex = extrair(g.pagina_simples(c, largura=400, altura=400), 1, (150, 150), ["CPU_FAN"])
        self.assertTrue(ex.resultados[0].achado)

    def test_sem_contorno_da_placa(self):
        with self.assertRaises(ErroPdf):
            extrair(g.pagina_simples(header(10, 10, 20, 10, 2), largura=400, altura=400), 1, (150, 150))

    def test_gabarito(self):
        linhas = comparar_gabarito(self.ex, {"CPU_FAN": [35.0, 22.5], "FALTA": [1, 1]})
        self.assertAlmostEqual(linhas[0]["distancia_mm"], 0.0, delta=0.2)
        self.assertIsNone(linhas[1]["achado"])


class TestCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.pdf = self.tmp / "m.pdf"
        self.pdf.write_bytes(g.pagina_simples(cena(), largura=400, altura=400))

    def rodar(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            codigo = cli.main(list(args), saida=out)
        return codigo, out.getvalue(), err.getvalue()

    def test_json_e_html_de_revisao(self):
        gab = self.tmp / "gab.json"
        gab.write_text(json.dumps({"conectores": {"CPU_FAN": [35, 22.5]}}), encoding="utf-8")
        saida, html = self.tmp / "s.json", self.tmp / "s.html"
        codigo, out, _ = self.rodar(str(self.pdf), "--pagina", "1", "--placa-mm", "150x150",
                                    "--nomes", "CPU_FAN,F_PANEL", "-o", str(saida), "--revisao", str(html),
                                    "--gabarito", str(gab))
        self.assertEqual(codigo, 0, out)
        d = json.loads(saida.read_text(encoding="utf-8"))
        self.assertEqual(d["placa_mm"], [150.0, 150.0])
        self.assertEqual([c["nome"] for c in d["conectores"]], ["CPU_FAN", "F_PANEL"])
        c = d["conectores"][1]
        self.assertEqual(c["confianca"], "alta")
        self.assertAlmostEqual(c["coordenadas"]["x"], 85, delta=0.1)
        self.assertIn("referencia", c["coordenadas"])
        self.assertEqual(d["comparacao_gabarito"][0]["nome"], "CPU_FAN")
        h = html.read_text(encoding="utf-8")
        for trecho in ("<svg", "CPU_FAN", "F_PANEL", "alta", "media", "Distância ao gabarito", "7b3fbf"):
            self.assertIn(trecho, h)
        self.assertEqual(h.count("<svg"), 1)

    def test_deterministico(self):
        a, b = self.tmp / "a.json", self.tmp / "b.json"
        for destino in (a, b):
            self.rodar(str(self.pdf), "--pagina", "1", "--placa-mm", "150x150", "-o", str(destino))
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_sem_nomes_usa_padrao(self):
        s = self.tmp / "t.json"
        codigo, _, _ = self.rodar(str(self.pdf), "--pagina", "1", "--placa-mm", "150,5x150", "-o", str(s))
        self.assertEqual(codigo, 0)
        d = json.loads(s.read_text(encoding="utf-8"))
        self.assertEqual(d["placa_mm"], [150.5, 150.0])
        self.assertEqual(sorted({c["nome"] for c in d["conectores"]}), ["AMBIGUO", "ATX", "CPU_FAN", "F_AUDIO", "F_PANEL"])

    def test_nome_nao_achado_sai_com_1(self):
        s = self.tmp / "u.json"
        codigo, out, _ = self.rodar(str(self.pdf), "--pagina", "1", "--placa-mm", "150x150", "--nomes", "CPU_FAN,XYZ",
                                    "-o", str(s))
        self.assertEqual(codigo, 1)
        self.assertIn("XYZ", out)
        self.assertTrue(s.exists())

    def test_entradas_invalidas_saem_com_2(self):
        s = str(self.tmp / "v.json")
        self.assertEqual(self.rodar(str(self.pdf), "--pagina", "9", "--placa-mm", "150x150", "-o", s)[0], 2)
        self.assertEqual(self.rodar(str(self.tmp / "nada.pdf"), "--pagina", "1", "--placa-mm", "150x150", "-o", s)[0], 2)
        self.assertEqual(self.rodar(str(self.pdf), "--pagina", "1", "--placa-mm", "abc", "-o", s)[0], 2)
        (self.tmp / "ruim.pdf").write_bytes(b"nao e pdf")
        self.assertEqual(self.rodar(str(self.tmp / "ruim.pdf"), "--pagina", "1", "--placa-mm", "150x150", "-o", s)[0], 2)
        self.assertFalse(Path(s).exists())


if __name__ == "__main__":
    unittest.main()
