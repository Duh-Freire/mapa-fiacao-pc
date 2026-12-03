"""Extrator de PDF: leitor (xref, object streams, filtros, páginas), operadores, fontes e conversor SVG."""

import re
import unittest
import zlib
from pathlib import Path

import base
import gerador_pdf as g
from tools import pdf_vetor_svg
from tools.extrator_pdf import fontes, leitor
from tools.extrator_pdf.leitor import Documento, ErroPdf, Nome, Ref

CONTEUDO = b"BT /F1 10 Tf 1 0 0 1 50 100 Tm (CPU_FAN) Tj ET\n0 0 10 10 re f\n"
VISTA_SUPERIOR = Path.home() / "Desktop" / "Vista superior.pdf"


class TestLeitor(unittest.TestCase):
    def test_xref_tabela_classica(self):
        d = Documento(g.pagina_simples(CONTEUDO))
        self.assertFalse(d.reconstruido)
        self.assertTrue(all(e[0] in ("n", "f") for e in d.xref.values()))
        ps = d.paginas()
        self.assertEqual(len(ps), 1)
        self.assertEqual(ps[0].mediabox, [0, 0, 300, 200])
        self.assertEqual(ps[0].conteudo(), CONTEUDO)

    def test_xref_stream_e_object_stream(self):
        pdf = g.pagina_simples(CONTEUDO, objstm=True)
        self.assertIn(b"/ObjStm", pdf)
        self.assertNotIn(b"\nxref\n", pdf)
        d = Documento(pdf)
        self.assertFalse(d.reconstruido)
        tipos = {e[0] for e in d.xref.values()}
        self.assertIn("c", tipos)  # há objetos comprimidos em ObjStm
        self.assertEqual(d.paginas()[0].conteudo(), CONTEUDO)
        # o catálogo e a árvore de páginas estão dentro do ObjStm
        raiz = d.dic(d.trailer["Root"])
        self.assertEqual(raiz["Type"], "Catalog")

    def test_mesmo_resultado_nas_duas_variantes(self):
        a = Documento(g.pagina_simples(CONTEUDO)).paginas()[0]
        b = Documento(g.pagina_simples(CONTEUDO, objstm=True)).paginas()[0]
        self.assertEqual(a.conteudo(), b.conteudo())
        self.assertEqual(sorted(a.recursos), sorted(b.recursos))

    def test_xref_quebrada_reconstroi(self):
        pdf = g.pagina_simples(CONTEUDO, xref_quebrada=True)
        d = Documento(pdf)
        self.assertTrue(d.reconstruido)
        self.assertEqual(d.paginas()[0].conteudo(), CONTEUDO)

    def test_xref_quebrada_com_object_stream_reconstroi(self):
        pdf = bytearray(g.pagina_simples(CONTEUDO, objstm=True))
        i = pdf.rindex(b"startxref\n") + 10
        pdf[i:i + 3] = b"999"  # offset da xref stream inválido
        d = Documento(bytes(pdf))
        self.assertTrue(d.reconstruido)
        self.assertEqual(d.paginas()[0].conteudo(), CONTEUDO)

    def test_atributos_herdados_e_conteudo_em_array(self):
        pdf = g.pagina_simples(CONTEUDO, largura=420, altura=300, conteudo_em_array=True)
        p = Documento(pdf).paginas()[0]
        self.assertEqual(p.mediabox, [0, 0, 420, 300])       # veio do nó /Pages
        self.assertIn("Font", p.recursos)                    # idem /Resources
        self.assertEqual(p.conteudo().replace(b"\n", b""), CONTEUDO.replace(b"\n", b""))
        self.assertEqual(len(p.dic["Contents"]), 2)

    def test_rotacao_troca_largura_e_altura(self):
        p = Documento(g.pagina_simples(CONTEUDO, rotate=90)).paginas()[0]
        self.assertEqual((p.largura, p.altura), (200, 300))
        self.assertEqual(p.rotacao, 90)

    def test_arvore_com_varias_paginas(self):
        c = g.Construtor()
        cat, raiz, no, p1, p2, p3 = (c.novo() for _ in range(6))
        c.obj("<< /Type /Catalog /Pages %d 0 R >>" % raiz, cat)
        c.obj("<< /Type /Pages /Kids [%d 0 R %d 0 R] /Count 3 /MediaBox [0 0 100 100] >>" % (p1, no), raiz)
        c.obj("<< /Type /Pages /Parent %d 0 R /Kids [%d 0 R %d 0 R] /Count 2 /MediaBox [0 0 200 50] >>" % (raiz, p2, p3), no)
        for n, txt in ((p1, b"1"), (p2, b"2"), (p3, b"3")):
            c.obj("<< /Type /Page /Parent %d 0 R /Contents %d 0 R >>" % (raiz, c.fluxo(txt)), n)
        d = Documento(c.gerar(cat))
        ps = d.paginas()
        self.assertEqual([p.conteudo() for p in ps], [b"1", b"2", b"3"])
        self.assertEqual([p.mediabox[2] for p in ps], [100, 200, 200])
        self.assertEqual(d.pagina(2).numero, 2)
        with self.assertRaises(ErroPdf):
            d.pagina(4)

    def test_filtros_hex_a85_e_flate(self):
        for filtro in ("hex", "a85", None):
            d = Documento(g.pagina_simples(CONTEUDO, filtro=filtro))
            self.assertEqual(d.paginas()[0].conteudo().strip(), CONTEUDO.strip(), filtro)

    def test_predictor_png_up(self):
        # linha 1: 1,2,3 ; linha 2 (Up): +1,+1,+1 => 2,3,4
        cru = bytes([2, 1, 2, 3, 2, 1, 1, 1])
        f = leitor.Fluxo({"Filter": Nome("FlateDecode"), "DecodeParms": {"Predictor": 12, "Columns": 3}}, zlib.compress(cru))
        self.assertEqual(f.dados(), bytes([1, 2, 3, 2, 3, 4]))

    def test_filtro_nao_suportado_avisa(self):
        f = leitor.Fluxo({"Filter": Nome("LZWDecode")}, b"x")
        with self.assertRaises(ErroPdf):
            f.dados()

    def test_nao_pdf_e_encrypt_invalido(self):
        with self.assertRaises(ErroPdf):
            Documento(b"isto nao e pdf")
        # /Encrypt apontando para um dicionário que não é do Standard Security Handler (aqui, o catálogo)
        pdf = g.pagina_simples(CONTEUDO).replace(b"/Root", b"/Encrypt 1 0 R /Root")
        with self.assertRaisesRegex(ErroPdf, "criptografia não suportada"):
            Documento(pdf)

    def test_analisador_de_objetos(self):
        a = leitor.Analisador(b"<< /A 1 /B [1 2.5 (x\\051\\n) <4142>] /C /N#41me /D 5 0 R /E true /F null >>")
        o = a.objeto()
        self.assertEqual(o["A"], 1)
        self.assertEqual(o["B"], [1, 2.5, b"x)\n", b"AB"])
        self.assertEqual(o["C"], Nome("NAme"))
        self.assertEqual(o["D"], Ref(5, 0))
        self.assertIs(o["E"], True)
        self.assertIsNone(o["F"])


class TestOperadores(unittest.TestCase):
    def test_operandos_strings_arrays_e_comentarios(self):
        c = b"1 0 0 rg % comentario\n(a\\(b\\)) Tj [(x) -5 <41>] TJ /F1 2 Tf <</MCID 3 /K [1]>> BDC EMC"
        ops = list(leitor.operadores(c))
        self.assertEqual([o for o, _ in ops], [b"rg", b"Tj", b"TJ", b"Tf", b"BDC", b"EMC"])
        self.assertEqual(ops[1][1], [b"a(b)"])
        self.assertEqual(ops[2][1], [[b"x", -5, b"A"]])
        self.assertEqual(ops[3][1], [Nome("F1"), 2])
        self.assertEqual(ops[4][1], [{"MCID": 3, "K": [1]}])

    def test_imagem_inline_e_pulada(self):
        c = b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00\x01EI\x02 EI Q 5 w"
        self.assertEqual([o for o, _ in leitor.operadores(c)], [b"q", b"Q", b"w"])

    def test_numeros_colados(self):
        ops = list(leitor.operadores(b"-.5 .25 +3 4. m"))
        self.assertEqual(ops, [(b"m", [-0.5, 0.25, 3, 4.0])])


class TestFontes(unittest.TestCase):
    def setUp(self):
        self.doc = Documento(g.pagina_simples(CONTEUDO))
        self.fontes = self.doc.dic(self.doc.paginas()[0].recursos["Font"])

    def fonte(self, nome):
        return fontes.Fonte(self.doc, self.doc.dic(self.fontes[nome]), nome)

    def test_winansi_e_larguras(self):
        f = self.fonte("F1")
        gl = f.decodificar("é–A ".encode("cp1252"))
        self.assertEqual("".join(x.texto for x in gl), "é–A ")
        self.assertTrue(all(x.largura == 600 for x in gl))
        self.assertEqual([x.espaco for x in gl], [False, False, False, True])

    def test_differences(self):
        f = self.fonte("F3")
        self.assertEqual("".join(x.texto for x in f.decodificar(b"ABCDE")), "Éçã•E")

    def test_type0_com_tounicode_bfrange_e_bfchar(self):
        f = self.fonte("F2")
        self.assertEqual(f.comprimento, 2)
        gl = f.decodificar(g.codificar_cid("F_PANEL 12"))
        self.assertEqual("".join(x.texto for x in gl), "F_PANEL 12")
        self.assertEqual(gl[0].largura, 600)
        self.assertFalse(any(x.espaco for x in gl))  # fonte de 2 bytes: Tw não vale

    def test_cmap_bfrange_com_lista_e_destino_multiplo(self):
        cm = fontes.CMap("1 begincodespacerange <00> <FF> endcodespacerange\n"
                         "1 beginbfchar <05> <00660069> endbfchar\n"
                         "2 beginbfrange <10> <12> <0041> <20> <21> [<0058> <0059>] endbfrange")
        self.assertEqual(cm.comprimentos, {1})
        self.assertEqual(cm.mapa[5], "fi")
        self.assertEqual([cm.mapa[c] for c in (0x10, 0x11, 0x12)], ["A", "B", "C"])
        self.assertEqual([cm.mapa[0x20], cm.mapa[0x21]], ["X", "Y"])

    def test_nomes_de_glifo(self):
        self.assertEqual(fontes.glifo_para_unicode("Eacute"), "É")
        self.assertEqual(fontes.glifo_para_unicode("uni00E3"), "ã")
        self.assertEqual(fontes.glifo_para_unicode("underscore"), "_")
        self.assertEqual(fontes.glifo_para_unicode("xyzzy"), "�")


# ---------------------------------------------------------------------------- conversor SVG

def _ler_conteudo_antigo(pdf: bytes):
    """Cópia do leitor que o conversor usava antes (PDF sem object streams), como referência."""
    objs = {}
    for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", pdf, re.S):
        objs[int(m.group(1))] = m.group(2)

    def dados(n):
        o = objs[n]
        s = re.search(rb"stream\r?\n(.*)endstream", o, re.S).group(1)
        return zlib.decompress(s) if b"FlateDecode" in o else s

    pagina = next(o for o in objs.values() if re.search(rb"/Type\s*/Page[^s]", o))
    cont = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+ 0 R)", pagina).group(1)
    refs = [int(x) for x in re.findall(rb"(\d+) 0 R", cont)]
    mb = re.search(rb"/MediaBox\s*\[([^\]]*)\]", pagina)
    caixa = [float(x) for x in mb.group(1).split()] if mb else [0, 0, 612, 792]
    return b"\n".join(dados(r) for r in refs), caixa


class TestConversorSvg(unittest.TestCase):
    ARTE = (b"0.5 w 1 0 0 rg 10 10 50 30 re f\n0 0 1 RG 5 5 m 100 5 l 100 60 100 80 60 90 c S\n"
            b"q 2 0 0 2 20 20 cm 0 g 0 0 m 10 0 l 5 8 l h f Q\n(texto) Tj\n")

    def pdf_antigo_compativel(self):
        c = g.Construtor()
        cat, pages, pag = c.novo(), c.novo(), c.novo()
        c.obj("<< /Type /Catalog /Pages %d 0 R >>" % pages, cat)
        c.obj("<< /Type /Pages /Kids [%d 0 R] /Count 1 >>" % pag, pages)
        cont = c.fluxo(self.ARTE)
        c.obj("<< /Type /Page /Parent %d 0 R /MediaBox [0 0 200 150] /Contents %d 0 R >>" % (pages, cont), pag)
        return c.gerar(cat)

    def test_saida_identica_a_do_leitor_antigo(self):
        pdf = self.pdf_antigo_compativel()
        novo = pdf_vetor_svg.ler_conteudo(pdf)
        antigo = _ler_conteudo_antigo(pdf)
        self.assertEqual(novo[1], antigo[1])
        self.assertEqual(novo[0].strip(), antigo[0].strip())
        self.assertEqual(pdf_vetor_svg.converter(*novo, 1), pdf_vetor_svg.converter(*antigo, 1))

    def test_le_pdf_com_object_stream(self):
        svg, n = pdf_vetor_svg.converter(*pdf_vetor_svg.ler_conteudo(g.pagina_simples(self.ARTE, objstm=True)))
        self.assertEqual(n, 3)
        self.assertTrue(svg.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300.0 200.0">'))

    @unittest.skipUnless(VISTA_SUPERIOR.exists(), "Vista superior.pdf não está na área de trabalho")
    def test_vista_superior_igual_ao_svg_do_prototipo(self):
        conteudo, caixa = pdf_vetor_svg.ler_conteudo(VISTA_SUPERIOR.read_bytes())
        svg, _ = pdf_vetor_svg.converter(conteudo, caixa, 1)
        esperado = (base.RAIZ / "prototipo" / "vista_superior.svg").read_text(encoding="utf-8")
        self.assertEqual(svg, esperado)


if __name__ == "__main__":
    unittest.main()
