"""Criptografia do leitor de PDF: AES/RC4 contra vetores conhecidos, PDFs sintéticos cifrados (RC4-40 R2, RC4-128 R3,
AES-128 R4, AES-256 R6; com e sem object stream) e o manual real da ASUS (AES-256 R6, senha de usuário vazia).

Os PDFs sintéticos são cifrados por `gerador_pdf` com um AES/RC4 independente do leitor.
"""

import sys
import time
import unittest

import base
import gerador_pdf as g
from tools.extrator_pdf import cripto
from tools.extrator_pdf import associacao as ass
from tools.extrator_pdf.erros import ErroCriptografia, ErroPdf, PdfComSenha
from tools.extrator_pdf.extrator import extrair
from tools.extrator_pdf.formas import extrair_formas
from tools.extrator_pdf.leitor import Documento
from tools.extrator_pdf.texto import extrair_palavras

H = bytes.fromhex

MANUAL_ASUS = base.RAIZ / "dados_locais" / "manuais" / "asus_tuf-gaming-b550m-plus_E17265.pdf"

CONTEUDO = (b"BT /F1 10 Tf 1 0 0 1 50 100 Tm (CPU_FAN) Tj ET\n"
            b"BT /F2 10 Tf 1 0 0 1 50 60 Tm <" + g.codificar_cid("F_PANEL").hex().encode() + b"> Tj ET\n"
            b"0 0 10 10 re f\n20 20 m 80 20 l S\n100 100 m 110 100 l 105 90 l h f\n")


# ---------------------------------------------------------------------------- primitivas

class TestPrimitivas(unittest.TestCase):
    def test_aes_fips197_apendice_c(self):
        pt = H("00112233445566778899aabbccddeeff")
        casos = [("000102030405060708090a0b0c0d0e0f", "69c4e0d86a7b0430d8cdb78070b4c55a"),
                 ("000102030405060708090a0b0c0d0e0f1011121314151617", "dda97ca4864cdfe06eaf70a0ec0d7191"),
                 ("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f",
                  "8ea2b7ca516745bfeafc49904b496089")]
        for chave, ct in casos:
            k = H(chave)
            with self.subTest(bits=len(k) * 8):
                self.assertEqual(cripto.aes_cbc_cifrar(k, bytes(16), pt), H(ct))
                self.assertEqual(cripto.aes_cbc_decifrar(k, bytes(16), H(ct)), pt)     # IV zero: um bloco = ECB
                self.assertEqual(g.aes_cifrar_bloco(k, pt), H(ct))                      # o AES do gerador também

    def test_aes_cbc_sp800_38a(self):
        pt = H("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e51"
               "30c81c46a35ce411e5fbc1191a0a52eff69f2445df4f9b17ad2b417be66c3710")
        iv = H("000102030405060708090a0b0c0d0e0f")
        casos = [("2b7e151628aed2a6abf7158809cf4f3c",
                  "7649abac8119b246cee98e9b12e9197d5086cb9b507219ee95db113a917678b2"
                  "73bed6b8e3c1743b7116e69e222295163ff1caa1681fac09120eca307586e1a7"),
                 ("8e73b0f7da0e6452c810f32b809079e562f8ead2522c6b7b",
                  "4f021db243bc633d7178183a9fa071e8b4d9ada9ad7dedf4e5e738763f69145a"
                  "571b242012fb7ae07fa9baac3df102e008b0e27988598881d920a9e64f5615cd"),
                 ("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4",
                  "f58c4c04d6e5f1ba779eabfb5f7bfbd69cfc4e967edb808d679f777bc6702c7d"
                  "39f23369a9d9bacfa530e26304231461b2eb05e2c39be9fcda6c19078c6a9d1b")]
        for chave, ct in casos:
            k = H(chave)
            with self.subTest(bits=len(k) * 8):
                self.assertEqual(cripto.aes_cbc_cifrar(k, iv, pt), H(ct))
                self.assertEqual(cripto.aes_cbc_decifrar(k, iv, H(ct)), pt)
                self.assertEqual(g.aes_cbc_cifrar_didatico(k, iv, pt), H(ct))

    def test_aes_cbc_muitos_blocos_e_roundtrip(self):
        k = bytes(range(32))
        dados = bytes((i * 7 + 3) & 255 for i in range(16 * 257))
        iv = H("f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff")
        self.assertEqual(cripto.aes_cbc_decifrar(k, iv, cripto.aes_cbc_cifrar(k, iv, dados)), dados)
        with self.assertRaises(ErroCriptografia):
            cripto.aes_cbc_decifrar(k, iv, dados[:-1])
        with self.assertRaises(ErroCriptografia):
            cripto.aes_cbc_decifrar(b"curta", iv, dados)

    def test_aes_pdf_iv_e_preenchimento(self):
        k = bytes(range(16))
        for tam in (0, 1, 15, 16, 17, 100):
            claro = bytes(range(tam))
            self.assertEqual(cripto.aes_pdf_decifrar(k, self._pdf_aes(k, claro)), claro, tam)
        self.assertEqual(cripto.aes_pdf_decifrar(k, b""), b"")
        self.assertEqual(cripto.aes_pdf_decifrar(k, bytes(16)), b"")            # só o IV
        # dados truncados fora de múltiplo de 16 não derrubam
        cifrado = self._pdf_aes(k, b"abcdefghijklmnopqrstuvwxyz")
        self.assertEqual(cripto.aes_pdf_decifrar(k, cifrado + b"\x01\x02\x03"), b"abcdefghijklmnopqrstuvwxyz")

    @staticmethod
    def _pdf_aes(chave, claro):
        iv = bytes(range(100, 116))
        pad = 16 - len(claro) % 16
        return iv + cripto.aes_cbc_cifrar(chave, iv, claro + bytes([pad]) * pad)

    def test_rc4_vetores_conhecidos(self):
        self.assertEqual(cripto.rc4(b"Key", b"Plaintext"), H("BBF316E8D940AF0AD3"))
        self.assertEqual(cripto.rc4(b"Wiki", b"pedia"), H("1021BF0420"))
        self.assertEqual(cripto.rc4(b"Secret", b"Attack at dawn"), H("45A01F645FC35B383552544B9BF5"))
        # RFC 6229, chave de 40 bits: primeiros bytes do fluxo de chave
        self.assertEqual(cripto.rc4(H("0102030405"), bytes(16)), H("b2396305f03dc027ccc3524a0a1118a8"))
        self.assertEqual(g.rc4_didatico(b"Key", b"Plaintext"), H("BBF316E8D940AF0AD3"))
        self.assertEqual(cripto.rc4(b"Key", cripto.rc4(b"Key", b"ida e volta")), b"ida e volta")

    def test_hash_r6_e_deterministico_e_depende_da_senha(self):
        a = cripto.hash_r6(b"", b"12345678")
        self.assertEqual(len(a), 32)
        self.assertEqual(a, cripto.hash_r6(b"", b"12345678"))
        self.assertNotEqual(a, cripto.hash_r6(b"x", b"12345678"))
        self.assertNotEqual(a, cripto.hash_r6(b"", b"12345679"))


# ---------------------------------------------------------------------------- PDFs sintéticos

def _lido(pdf):
    doc = Documento(pdf)
    pg = doc.paginas()[0]
    palavras, _ = extrair_palavras(pg)
    formas, _ = extrair_formas(pg)
    return doc, pg.conteudo(), [p.como_dict() for p in palavras], [f.como_dict() for f in formas]


class TestPdfSinteticoCifrado(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claro = {obj: _lido(g.pagina_simples(CONTEUDO, objstm=obj))[1:] for obj in (False, True)}
        cls.cifras = {m: g.Cifra(m) for m in g.Cifra.MODOS}

    def test_recupera_texto_e_formas_em_todos_os_modos(self):
        for modo, cifra in self.cifras.items():
            for objstm in (False, True):
                with self.subTest(modo=modo, objstm=objstm):
                    pdf = g.pagina_simples(CONTEUDO, objstm=objstm, cifra=cifra)
                    self.assertNotIn(b"CPU_FAN", pdf)                         # o conteúdo está mesmo cifrado
                    doc, conteudo, palavras, formas = _lido(pdf)
                    self.assertFalse(doc.reconstruido)
                    self.assertIsNotNone(doc.cripto)
                    self.assertEqual((conteudo, palavras, formas), self.claro[objstm])
                    self.assertEqual(sorted(p["texto"] for p in palavras), ["CPU_FAN", "F_PANEL"])
                    self.assertGreaterEqual(len(formas), 3)

    def test_parametros_lidos_do_dicionario_encrypt(self):
        esperado = {"rc4-40": (1, 2, "rc4", 5), "rc4-128": (2, 3, "rc4", 16), "aes-128": (4, 4, "aesv2", 16),
                    "aes-256": (5, 6, "aesv3", 32)}
        for modo, (v, r, metodo, n) in esperado.items():
            doc = Documento(g.pagina_simples(CONTEUDO, cifra=self.cifras[modo]))
            c = doc.cripto
            self.assertEqual((c.v, c.r, c.metodo_stm, c.metodo_str, len(c.chave)), (v, r, metodo, metodo, n), modo)
            self.assertEqual(c.chave, self.cifras[modo].chave, modo)

    def test_strings_de_objetos_sao_decifradas_dentro_e_fora_de_objstm(self):
        for modo, cifra in self.cifras.items():
            for objstm in (False, True):
                doc = Documento(g.pagina_simples(CONTEUDO, objstm=objstm, cifra=cifra))
                f2 = doc.dic(doc.dic(doc.paginas()[0].recursos["Font"])["F2"])
                cid = doc.dic(f2["DescendantFonts"][0])
                self.assertEqual(cid["CIDSystemInfo"]["Registry"], b"Adobe", (modo, objstm))
                self.assertEqual(cid["CIDSystemInfo"]["Ordering"], b"Identity", (modo, objstm))

    def test_dicionario_encrypt_nao_e_decifrado(self):
        for modo, cifra in self.cifras.items():
            doc = Documento(g.pagina_simples(CONTEUDO, cifra=cifra))
            enc = doc.dic(doc.trailer["Encrypt"])
            self.assertEqual(enc["U"], cifra.u, modo)
            self.assertEqual(enc["O"], cifra.o, modo)

    def test_decifragem_preguicosa_de_fluxos(self):
        doc = Documento(g.pagina_simples(CONTEUDO, cifra=self.cifras["aes-128"]))
        chamadas = []
        original = doc.decifrar_fluxo
        doc.decifrar_fluxo = lambda f: (chamadas.append(f.ident), original(f))[1]
        pg = doc.paginas()[0]
        self.assertEqual(chamadas, [])                 # árvore de páginas: nenhum fluxo decifrado
        pg.conteudo()
        self.assertEqual(len(chamadas), 1)             # só o conteúdo da página
        pg.conteudo()
        self.assertEqual(len(chamadas), 1)             # e uma vez só

    def test_metadados_sem_cifra_quando_encrypt_metadata_false(self):
        xml = b"<x:xmpmeta>metadados de teste</x:xmpmeta>"
        for modo in ("aes-128", "aes-256"):
            for objstm in (False, True):
                with self.subTest(modo=modo, objstm=objstm):
                    cifra = g.Cifra(modo, cifrar_metadados=False)
                    pdf = g.pagina_simples(CONTEUDO, objstm=objstm, cifra=cifra, metadados=xml)
                    self.assertIn(xml, pdf)            # o fluxo /Metadata ficou em claro
                    doc = Documento(pdf)
                    self.assertFalse(doc.cripto.cripta_metadados)
                    meta = doc.resolver(doc.dic(doc.trailer["Root"])["Metadata"])
                    self.assertEqual(meta.dados(), xml)
                    self.assertEqual(doc.paginas()[0].conteudo(), CONTEUDO)
        # com os metadados cifrados (padrão), o mesmo fluxo é decifrado
        cifra = g.Cifra("aes-128")
        pdf = g.pagina_simples(CONTEUDO, cifra=cifra, metadados=xml)
        self.assertNotIn(xml, pdf)
        doc = Documento(pdf)
        self.assertEqual(doc.resolver(doc.dic(doc.trailer["Root"])["Metadata"]).dados(), xml)

    def test_filtro_crypt_identity(self):
        for modo in ("aes-128", "aes-256"):
            pdf = g.pagina_simples(CONTEUDO, cifra=self.cifras[modo], filtro="crypt_identity")
            doc = Documento(pdf)
            self.assertEqual(doc.paginas()[0].conteudo(), CONTEUDO, modo)

    def test_xref_quebrada_com_pdf_cifrado_reconstroi_e_decifra(self):
        for modo, cifra in self.cifras.items():
            with self.subTest(modo=modo, objstm=False):
                doc = Documento(g.pagina_simples(CONTEUDO, xref_quebrada=True, cifra=cifra))
                self.assertTrue(doc.reconstruido)
                self.assertEqual(doc.paginas()[0].conteudo(), CONTEUDO)
            with self.subTest(modo=modo, objstm=True):
                pdf = bytearray(g.pagina_simples(CONTEUDO, objstm=True, cifra=cifra))
                i = pdf.rindex(b"startxref\n") + 10
                pdf[i:i + 3] = b"999"
                doc = Documento(bytes(pdf))
                self.assertTrue(doc.reconstruido)
                self.assertEqual(doc.paginas()[0].conteudo(), CONTEUDO)
                f2 = doc.dic(doc.dic(doc.paginas()[0].recursos["Font"])["F2"])
                self.assertEqual(doc.dic(f2["DescendantFonts"][0])["CIDSystemInfo"]["Registry"], b"Adobe")

    def test_senha_exigida_levanta_pdf_com_senha(self):
        for modo, cifra in self.cifras.items():
            pdf = g.pagina_simples(CONTEUDO, cifra=cifra)
            ruim = pdf.replace(cifra.u.hex().encode(), (bytes([cifra.u[0] ^ 1]) + cifra.u[1:]).hex().encode())
            self.assertNotEqual(ruim, pdf)
            with self.assertRaises(PdfComSenha) as ctx:
                Documento(ruim)
            self.assertIsInstance(ctx.exception, ErroPdf)
            self.assertIn("senha", str(ctx.exception), modo)

    def test_manipulador_nao_standard_e_erro_claro(self):
        pdf = g.pagina_simples(CONTEUDO, cifra=self.cifras["rc4-128"])
        self.assertIn(b"/Standard", pdf)
        outro = pdf.replace(b"/Standard", b"/PubSecur")         # mesmo tamanho: a xref continua valendo
        with self.assertRaisesRegex(ErroCriptografia, "Standard Security Handler"):
            Documento(outro)

    def test_versao_nao_suportada_e_erro_claro(self):
        pdf = g.pagina_simples(CONTEUDO, cifra=self.cifras["rc4-128"])
        self.assertIn(b"/V 2 /R 3", pdf)
        with self.assertRaisesRegex(ErroCriptografia, "/V 3"):
            Documento(pdf.replace(b"/V 2 /R 3", b"/V 3 /R 3"))

    def test_pdf_nao_criptografado_continua_igual(self):
        doc = Documento(g.pagina_simples(CONTEUDO))
        self.assertIsNone(doc.cripto)
        self.assertEqual(doc.paginas()[0].conteudo(), CONTEUDO)


# ---------------------------------------------------------------------------- manual real da ASUS

@unittest.skipUnless(MANUAL_ASUS.exists(), "manual da ASUS não está em dados_locais/manuais (pulado)")
class TestManualAsus(unittest.TestCase):
    PLACA_MM = (244, 244)        # mATX: 24,4 cm x 24,4 cm (o próprio desenho traz essa cota)

    @classmethod
    def setUpClass(cls):
        t = time.perf_counter()
        cls.doc = Documento.abrir(MANUAL_ASUS)
        cls.t_abrir = time.perf_counter() - t
        cls.pagina_layout, cls.t_busca = cls._achar_layout(cls.doc)
        t = time.perf_counter()
        cls.ex = extrair(cls.doc, cls.pagina_layout, cls.PLACA_MM)
        cls.t_extrair = time.perf_counter() - t

    @staticmethod
    def _achar_layout(doc):
        """Página do layout: tem os rótulos CPU_FAN e CHA_FAN1/CHA_FAN e o contorno da placa desenhado."""
        t = time.perf_counter()
        for pg in doc.paginas():
            palavras, _ = extrair_palavras(pg)
            textos = {p.texto for p in palavras}
            if "CPU_FAN" in textos and any(x.startswith("CHA_FAN") for x in textos):
                formas, _ = extrair_formas(pg)
                if ass.achar_contorno(formas) is not None:
                    return pg.numero, time.perf_counter() - t
        raise AssertionError("página de layout não achada")

    def test_leitor_abre_o_pdf_cifrado(self):
        self.assertFalse(self.doc.reconstruido)
        self.assertEqual(len(self.doc.paginas()), 32)
        c = self.doc.cripto
        self.assertEqual((c.v, c.r, c.metodo_stm, c.metodo_str), (5, 6, "aesv3", "aesv3"))
        self.assertEqual(len(c.chave), 32)
        self.assertIn("c", {e[0] for e in self.doc.xref.values()})            # há objetos em ObjStm
        self.assertEqual(self.doc.dic(self.doc.trailer["Root"])["Type"], "Catalog")
        self.assertIn(b"TUF GAMING", b"".join(p.texto.encode() + b" " for p in extrair_palavras(self.doc.pagina(1))[0]))

    def test_pagina_de_layout_e_achada(self):
        self.assertEqual(self.pagina_layout, 11)                               # "1.2 Motherboard overview"
        x0, y0, x1, y1 = self.ex.contorno
        self.assertAlmostEqual((x1 - x0) / (y1 - y0), 1.0, delta=0.02)         # placa quadrada

    def test_rotulos_e_conectores_associados(self):
        ex = self.ex
        nomes = {r.nome for r in ex.resultados}
        for esperado in ("CPU_FAN", "CHA_FAN1", "CHA_FAN2", "F_PANEL", "SATA6G_1", "EATXPWR"):
            self.assertIn(esperado, nomes)
        achados = [r for r in ex.resultados if r.achado]
        self.assertTrue(achados)
        for r in ex.resultados:
            self.assertIn(r.confianca, ("alta", "media", "baixa"))
            self.assertTrue(r.motivo)
        por_conf = {k: sum(1 for r in achados if r.confianca == k) for k in ("alta", "media", "baixa")}
        print("\n[ASUS p. %d] abrir %.2fs; achar a página (decifra e lê as páginas até ela) %.2fs; extrair %.2fs"
              % (self.pagina_layout, self.t_abrir, self.t_busca, self.t_extrair), file=sys.stderr)
        print("[ASUS] %d rótulos candidatos, %d conectores associados (alta=%d media=%d baixa=%d); sem gabarito: "
              "só se relata, não se exige precisão" % (len(ex.resultados), len(achados), por_conf["alta"],
                                                       por_conf["media"], por_conf["baixa"]), file=sys.stderr)
        for r in sorted(achados, key=lambda r: r.nome):
            x, y = ass.pt_para_mm(r.grupo.centro, ex.contorno, ex.placa_mm)
            print("  %-12s %6.1f %6.1f mm  %-5s %s" % (r.nome, x, y, r.confianca, r.metodo), file=sys.stderr)

    def test_tempo_de_abrir_e_extrair_e_razoavel(self):
        # AES em Python puro: a decifragem é preguiçosa, então abrir + extrair a página leva segundos, não minutos
        self.assertLess(self.t_abrir, 10.0)
        self.assertLess(self.t_extrair, 30.0)


if __name__ == "__main__":
    unittest.main()
