"""Pix copia e cola (BR Code) e QR Code: vetores de referência da norma e do Banco Central, e leitura de volta.

A leitura de volta é um decodificador mínimo (formato com BCH, desmascara, lê em zigue-zague, separa os blocos, confere
as síndromes de Reed-Solomon e o segmento em modo byte). A prova final é ler o QR com o app do banco.
"""
import unittest

import base  # noqa: F401
from fiacao import pix, qr

EXEMPLO_BCB = ("00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-4266554400005204000053039865802BR"
               "5913Fulano de Tal6008BRASILIA62070503***63041D3D")


class TestPix(unittest.TestCase):
    def test_crc_de_referencia(self):
        self.assertEqual(pix.crc16("123456789"), "29B1")  # CRC-16/CCITT-FALSE

    def test_exemplo_do_manual_do_banco_central(self):
        p = pix.copia_e_cola("123e4567-e12b-12d1-a456-426655440000", "Fulano de Tal", "BRASILIA")
        self.assertEqual(p, EXEMPLO_BCB)
        self.assertTrue(pix.valido(p))

    def test_campos_e_limites(self):
        p = pix.copia_e_cola("f71668dc-17bb-43cd-b728-947b10d94a25", "Ação Ñandú com nome bem comprido demais",
                             "São José dos Campos")
        c = pix.campos(p)
        self.assertEqual(c["00"], "01")
        self.assertEqual(pix.campos(c["26"]), {"00": "br.gov.bcb.pix", "01": "f71668dc-17bb-43cd-b728-947b10d94a25"})
        self.assertEqual((c["52"], c["53"], c["58"]), ("0000", "986", "BR"))
        self.assertNotIn("54", c)  # sem valor: quem paga escolhe
        self.assertLessEqual(len(c["59"]), 25)
        self.assertLessEqual(len(c["60"]), 15)
        self.assertTrue(c["59"].isascii() and c["60"].isascii())
        self.assertTrue(pix.valido(p))
        self.assertFalse(pix.valido(p[:-1] + ("0" if p[-1] != "0" else "1")))


def _decodificar(m: list[list[bool]]) -> str:
    n = len(m)
    v = (n - 17) // 4
    # formato (1ª cópia) e conferência BCH
    bits = 0
    for i in range(6):
        bits |= m[i][8] << i
    bits |= m[7][8] << 6 | m[8][8] << 7 | m[8][7] << 8
    for i in range(9, 15):
        bits |= m[8][14 - i] << i
    bruto = bits ^ 0x5412
    dado = bruto >> 10
    r = dado
    for _ in range(10):
        r = (r << 1) ^ ((r >> 9) * 0x537)
    assert (dado << 10 | r) == bruto, "formato com BCH errado"
    assert dado >> 3 == 0, "nível de correção não é M"
    mascara = dado & 7
    # 2ª cópia igual à 1ª
    b2 = 0
    for i in range(8):
        b2 |= m[8][n - 1 - i] << i
    for i in range(8, 15):
        b2 |= m[n - 15 + i][8] << i
    assert b2 == bits, "as duas cópias do formato diferem"
    ref = qr._Matriz(v)
    ref.funcoes()
    f = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
         lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
         lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
         lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)[mascara]
    lidos = []
    direita = n - 1
    while direita >= 1:
        if direita == 6:
            direita = 5
        for vert in range(n):
            for j in range(2):
                x = direita - j
                y = n - 1 - vert if ((direita + 1) & 2) == 0 else vert
                if not ref.fixo[y][x]:
                    lidos.append(m[y][x] ^ f(x, y))
        direita -= 2
    total, ecc, nblocos = qr._TABELA_M[v]
    cw = [int("".join("1" if b else "0" for b in lidos[i * 8:i * 8 + 8]), 2) for i in range(total)]
    curtos = nblocos - total % nblocos
    tam = total // nblocos
    blocos = [[] for _ in range(nblocos)]
    k = 0
    for i in range(tam + 1):
        for j in range(nblocos):
            if i == tam - ecc and j < curtos:  # posição vazia dos blocos curtos
                continue
            blocos[j].append(cw[k])
            k += 1
    dados = []
    for blk in blocos:
        alfa = 1
        for _ in range(ecc):  # síndromes: o bloco avaliado nas raízes do gerador tem de dar 0
            s = 0
            for c in blk:
                s = qr._mul(s, alfa) ^ c
            assert s == 0, "síndrome de Reed-Solomon diferente de zero"
            alfa = qr._mul(alfa, 2)
        dados += blk[:len(blk) - ecc]
    bs = "".join(format(c, "08b") for c in dados)
    assert bs[:4] == "0100", "não é modo byte"
    nc = 8 if v < 10 else 16
    tam_txt = int(bs[4:4 + nc], 2)
    corpo = bs[4 + nc:4 + nc + 8 * tam_txt]
    return bytes(int(corpo[i:i + 8], 2) for i in range(0, len(corpo), 8)).decode("utf-8")


class TestQR(unittest.TestCase):
    def test_referencias_da_norma(self):
        # Reed-Solomon do exemplo "HELLO WORLD" 1-M
        d = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
        self.assertEqual(qr._resto(d, qr._divisor(10)), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])

    def test_le_de_volta_em_todas_as_versoes(self):
        textos = ["HELLO", "https://github.com/x/mapa-fiacao-pc", "A" * 60, "B" * 100, EXEMPLO_BCB,
                  pix.copia_e_cola("f71668dc-17bb-43cd-b728-947b10d94a25", "MAPA FIACAO PC", "BRASIL"),
                  "C" * 150, "ç" * 100, "D" * 210]
        versoes = set()
        for t in textos:
            m = qr.matriz(t)
            versoes.add((len(m) - 17) // 4)
            self.assertEqual(_decodificar(m), t)
        self.assertGreaterEqual(len(versoes), 6)
        self.assertIn(8, versoes)  # a do Pix, que usa bloco de versão

    def test_bloco_de_versao(self):
        m = qr.matriz("C" * 150)
        n = len(m)
        v = (n - 17) // 4
        bits = sum(m[i // 3][n - 11 + i % 3] << i for i in range(18))
        self.assertEqual(bits >> 12, v)
        self.assertEqual(bits, sum(m[n - 11 + i % 3][i // 3] << i for i in range(18)))

    def test_svg_e_terminal(self):
        s = qr.svg("HELLO", titulo="QR")
        self.assertTrue(s.startswith("<svg") and "<title>QR</title>" in s)
        t = qr.texto_terminal("HELLO")
        self.assertEqual(len(t.splitlines()[0]), 21 + 4)

    def test_grande_demais(self):
        with self.assertRaises(ValueError):
            qr.matriz("x" * 300)


if __name__ == "__main__":
    unittest.main()
