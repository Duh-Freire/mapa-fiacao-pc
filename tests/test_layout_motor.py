"""Motor de layout geral (docs/MOTOR_LAYOUT.md): configurações sorteadas têm de sair sem defeito.

Não usa navegador (camada rápida do verificador). Determinístico: sementes fixas.
"""
import random
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "prototipo"))

import base  # noqa: E402
import escala  # noqa: E402
import roteador  # noqa: E402
import verificador as V  # noqa: E402
from geometria import cruzamentos  # noqa: E402


def _chamadas_sorteadas(rng, n):
    """n conectores em posições sorteadas na placa (coordenadas da arte), com textos de tamanhos variados."""
    x0, y0, x1, y1 = escala.PLACA_ART
    conns, chamadas = {}, []
    palavras = "conector cabo fonte placa fan bomba LED ARGB 5 V 12 V manual página BIOS modo PWM pinos guia painel".split()
    usados = []
    while len(conns) < n:
        x, y = rng.uniform(x0 + 10, x1 - 10), rng.uniform(y0 + 10, y1 - 10)
        if any(abs(x - a) < 14 and abs(y - b) < 14 for a, b in usados):      # conectores reais não se sobrepõem
            continue
        usados.append((x, y))
        nome = f"C{len(conns)+1}"
        conns[nome] = (x, y)
        tit = f"{nome} ← " + " ".join(rng.choice(palavras) for _ in range(rng.randint(1, 5)))
        det = " ".join(rng.choice(palavras) for _ in range(rng.randint(4, 22)))
        chamadas.append((len(conns), nome, "esq", rng.choice(["pwm", "dc", "argb", "pwr", "fp"]), tit, det))
    return conns, chamadas


class TestChamadasAleatorias(unittest.TestCase):
    """A folha da placa com 4 a 14 chamadas em posições sorteadas: zero cruzamentos e zero linha sobre caixa."""

    def test_sorteios(self):
        original = dict(escala.CONN_ART)
        try:
            for semente in base.sementes(12):
                rng = random.Random(semente)
                n = rng.randint(4, 14)
                conns, chamadas = _chamadas_sorteadas(rng, n)
                escala.CONN_ART.clear()
                escala.CONN_ART.update(conns)
                svg = escala.placa_meia(chamadas, H=260, p="z.")
                html = f"<html><body>{svg}</body></html>"
                defeitos = V.geometria_rapida(html)
                with self.subTest(semente=semente, n=n):
                    self.assertEqual([], [str(d) for d in defeitos])
        finally:
            escala.CONN_ART.clear()
            escala.CONN_ART.update(original)


class TestRoteadorAleatorio(unittest.TestCase):
    """Feixes de cabos sorteados saindo de um canto para conectores espalhados: o roteador não pode cruzar."""

    def test_feixes(self):
        for semente in range(8):
            rng = random.Random(100 + semente)
            area = (8, 8, 362, 472)
            n = rng.randint(3, 7)
            alvos = sorted((rng.uniform(40, 330), rng.uniform(200, 320)) for _ in range(n))
            pedidos = []
            for k, (ax, ay) in enumerate(alvos):              # feixe ordenado pelo destino (regra do gerador)
                pedidos.append({"id": f"c{k}", "sai": (300 + 4 * k, 20), "sai_dir": "baixo",
                                "chega": (ax, ay), "chega_dir": "baixo", "toco": 6 + 4 * k})
            rotas, sobra = roteador.rotear(pedidos, area)
            with self.subTest(semente=semente, n=n):
                self.assertEqual(0, sobra)
                self.assertEqual(0, cruzamentos(list(rotas.values())))
                for p in pedidos:                              # começa e termina nos pontos pedidos, só trechos retos
                    pts = rotas[p["id"]]
                    self.assertEqual(tuple(p["sai"]), tuple(pts[0]))
                    self.assertAlmostEqual(p["chega"][0], pts[-1][0], places=1)
                    self.assertAlmostEqual(p["chega"][1], pts[-1][1], places=1)
                    for a, b in zip(pts, pts[1:]):
                        self.assertTrue(a[0] == b[0] or a[1] == b[1])

    def test_numeros_nao_se_sobrepoem(self):
        rng = random.Random(5)
        alvos = [(f"n{i}", (rng.uniform(50, 300), rng.uniform(50, 400)), set()) for i in range(15)]
        pos = roteador.posicionar_numeros(alvos, [], area=(0, 0, 370, 480))
        pts = list(pos.values())
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                d = ((pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2) ** .5
                self.assertGreater(d, 2 * 4.6, f"números {i} e {j} encostados")


class TestTextoMedido(unittest.TestCase):
    def test_quebra_respeita_largura(self):
        txt = "Slot de cima. 1 conector de 8 pinos: um cabo PCIe 6+2 da fonte, com as duas partes juntas (asrock.com)."
        for linha in roteador.quebrar(txt, 45, 2.5):
            self.assertLessEqual(roteador.largura_texto(linha, 2.5), 45 + 1e-6)


if __name__ == "__main__":
    unittest.main()
