"""Radiador de 360 mm (3 fans) no topo: o texto do radiador sai do centro (a seta do fan do meio fica ali) e, fora da
ficha do fabricante, o aviso foge da bomba e das mangueiras. Os dois mapas saem no formato completo, sem defeito."""
import re
import unittest

import base
from fiacao.layout import pagina, verificador as V

FIX = base.RAIZ / "fixtures"
_CACHE = {}


def gerado(nome):
    if nome not in _CACHE:
        texto = (FIX / f"radiador_360_{nome}.txt").read_bytes().decode("utf-8")
        _CACHE[nome] = pagina.gerar_com_info(base.montar_texto(texto))
    return _CACHE[nome]


def x_de(html, data_id):
    m = re.search(r'<text x="([\d.]+)"[^>]*data-id="' + re.escape(data_id) + '"', html)
    return float(m.group(1)) if m else None


class TestRadiador360(unittest.TestCase):
    def checar(self, nome):
        r = gerado(nome)
        self.assertEqual(r.info["defeitos"], [])
        self.assertEqual({v["formato"] for v in r.info["formatos"].values()}, {"completo"})
        self.assertEqual(V.geometria_rapida(r.html), [])
        return r

    def test_na_ficha_texto_no_vao_entre_fans(self):
        r = self.checar("na_ficha")
        rad = re.search(r'<rect x="([\d.]+)" y="[\d.]+" width="([\d.]+)"[^>]*data-id="t.e.radiador"', r.html)
        centro = float(rad.group(1)) + float(rad.group(2)) / 2
        self.assertNotAlmostEqual(x_de(r.html, "t.e.radiador.t"), centro, delta=10)

    def test_fora_da_ficha_aviso_longe_da_bomba(self):
        r = self.checar("fora_da_ficha")
        self.assertIsNotNone(x_de(r.html, "t.e.radiador.aviso"))
