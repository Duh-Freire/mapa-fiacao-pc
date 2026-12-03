"""2ª simulação (29/11/2026): ASUS TUF GAMING B550M-PLUS + Mancer CV100 PEB + DeepCool AK400 + Corsair CX650 + RX 7600.

- air cooler de torre (`cooler_ar`): desenhado sobre o socket (posição do manual), regra COOLER_ALTURA;
- a placa ASUS do catálogo (coordenadas do extrator no estilo numerado) gera a vista com o desenho do manual;
- o mapa sai no formato completo e sem defeito (camada rápida sempre; navegador se houver Edge/Chrome).
"""
import copy
import re
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import rules
from fiacao.layout import pagina, verificador as V
from fiacao.util import ler_json

RAIZ = base.RAIZ
SIM2 = RAIZ / "exemplos" / "teste_e2e_2"
_CACHE = {}


def build():
    return base.montar_texto((SIM2 / "entrada.txt").read_bytes().decode("utf-8"))


def gerado(chave="sim2", b=None):
    if chave not in _CACHE:
        _CACHE[chave] = pagina.gerar_com_info(b or build())
    return _CACHE[chave]


def verif(b, codigo):
    return next(v for v in rules.verificacoes(b) if v["codigo"] == codigo)


class TestRegraAlturaDoCooler(unittest.TestCase):
    def test_ak400_cabe_no_cv100_com_5_mm(self):
        v = verif(build(), "COOLER_ALTURA")
        self.assertEqual(v["situacao"], "atende")
        self.assertIn("5 mm de folga", v["resultado"])
        self.assertIn("(fonte: deepcool-ak400)", v["frase"])
        self.assertIn("(fonte: mancer-cv100-peb-ficha)", v["frase"])

    def test_cooler_alto_demais_e_erro(self):
        b = build()
        c = next(c for c in b["components"] if c["tipo"] == "cooler_ar")
        c["dimensoes_mm"]["altura"] = 165
        v = verif(b, "COOLER_ALTURA")
        self.assertEqual(v["situacao"], "erro")
        self.assertIn("passa 5 mm", v["resultado"])

    def test_sem_limite_do_gabinete_e_indeterminado(self):
        b = build()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        del gab["cooler_max_mm"]
        self.assertEqual(verif(b, "COOLER_ALTURA")["situacao"], "indeterminado")

    def test_as_outras_verificacoes_da_simulacao(self):
        b = build()
        self.assertEqual({v["codigo"]: v["situacao"] for v in rules.verificacoes(b)},
                         {"GPU_COMPRIMENTO": "atende", "FONTE_POTENCIA": "atende", "ENERGIA_GPU": "atende", "COOLER_ALTURA": "atende"})


class TestDesenhoDoAirCooler(unittest.TestCase):
    def test_formato_completo_sem_defeito(self):
        r = gerado()
        self.assertEqual(r.info["defeitos"], [])
        self.assertEqual({v["formato"] for v in r.info["formatos"].values()}, {"completo"})
        self.assertEqual(V.geometria_rapida(r.html), [])

    def test_torre_sobre_o_socket_com_o_fan_na_frente(self):
        f1 = gerado().html
        i = f1.index('data-id="f1.')
        f1 = f1[i:f1.index("</svg>", i)]
        m = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" rx="3" class="torre" data-v="peca" data-id="f1\.bomba"', f1)
        self.assertIsNotNone(m)
        x, y, w, h = map(float, m.groups())
        self.assertAlmostEqual(w + 25, 97, delta=0.01)                 # aletas + fan de 25 mm = profundidade do AK400
        self.assertAlmostEqual(h, 127, delta=0.01)                     # largura do fan
        self.assertIn('data-id="f1.bomba.fan"', f1)
        self.assertIn(">AK400</text>", f1)
        self.assertNotIn('class="bomba', f1)                           # nem bomba nem mangueira
        self.assertNotIn('class="mang"', f1)

    def test_cabo_do_fan_do_cooler_vai_no_cpu_fan(self):
        h = gerado().html
        self.assertIn("CPU_FAN", h)
        self.assertIn("Fan do AK400", h)

    def test_legenda_sem_bomba_quando_nao_ha_bomba(self):
        h = gerado().html
        self.assertNotIn("motores dos fans e bomba", h)
        self.assertIn("Motor de 3 pinos (fan ou bomba)", h)

    def test_passo_a_passo_diz_onde_vai_o_cooler(self):
        self.assertIn("AK400 sobre o processador, com pasta térmica; o fan do cooler sopra para a traseira", gerado().html)

    def test_cooler_sem_medida_sai_tracejado(self):
        b = build()
        c = next(c for c in b["components"] if c["tipo"] == "cooler_ar")
        del c["dimensoes_mm"]
        r = gerado("sim2-sem-medida", b)
        self.assertIn('class="torre desconhecido"', r.html)
        self.assertEqual(r.info["defeitos"], [])

    def test_zero_defeitos_no_navegador(self):
        try:
            V.achar_navegador()
        except V.NavegadorIndisponivel as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="teste_sim2_", ignore_cleanup_errors=True) as d:
            arq = Path(d) / "mapa.html"
            arq.write_text(gerado().html, encoding="utf-8")
            defeitos = V.verificar_html(arq)
        self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))


class TestArquivosDaSimulacao(unittest.TestCase):
    def test_html_gravado_esta_em_dia_e_o_aceite_vale(self):
        b = ler_json(SIM2 / "build_aceito.json")
        from fiacao import aceite
        self.assertEqual(aceite.estado(b), "valido")                   # o SHA-256 do aceite ainda bate com os dados
        r = pagina.gerar_com_info(b)
        self.assertEqual(base.gravado(self, SIM2 / "mapa_fiacao.html"), r.html.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
