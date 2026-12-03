"""Simulação com PC real (30/11/2026): B550M AORUS ELITE + Galaxy Glass M Mini + RM-WCB-04-ARGB + 2 Magneto Pro.

Cobre o que a simulação trouxe de novo: duas ligações entre o mesmo par de peças (motor pelo cabo Y e ARGB), fans
que encaixam entre si na lateral, e o alerta de carga que não se repete no meio de uma cadeia."""

import unittest

import base
from base import achar

from fiacao import aceite, report, rules
from fiacao.layout import pagina
from fiacao.layout.modelo import Cena
from fiacao.util import canonicalizar, ler_json

PC = base.RAIZ / "exemplos" / "pc_real"


def build():
    return ler_json(PC / "build_preliminar.json")


class TestPcReal(unittest.TestCase):
    def test_build_valido(self):
        base.checar_valido(self, build())

    def test_build_gravado_e_o_que_o_montar_gera(self):
        codigo, out, err = base.rodar_cli("montar", str(PC / "entrada.txt"))
        self.assertEqual(codigo, 0, err)
        self.assertEqual(out, (PC / "build_preliminar.json").read_text(encoding="utf-8"))

    def test_alertas_so_as_faltas_reais(self):
        d = report.montar_dados(build())
        self.assertEqual(d["resumo"]["erros"], 0)
        self.assertEqual(sorted({a["codigo"] for a in d["alertas"] if a["severidade"] == "AVISO"}),
                         ["ACEITE", "PONTA_SOLTA", "RADIADOR_MONTAGEM"])
        indet = [a for a in d["alertas"] if a["severidade"] == "INDETERMINADO"]
        self.assertEqual(len(indet), 6)                                   # BIOS + 5 portas da placa (consumo não publicado)
        self.assertTrue(all(a["codigo"] == "BIOS_VERSAO" or a["refs"][0].startswith("mb.") for a in indet))
        self.assertEqual(d["resumo"]["valores_nao_verificados"], 13)

    def test_cadeia_argb_nao_pega_o_cabo_y_do_motor(self):
        cena = Cena(canonicalizar(build()))
        cadeia = next(it for it in cena.itens if it.cadeia)
        self.assertEqual([cx["origem"]["porta"] for cx in cadeia.conexoes], ["argb", "argb", "argb"])

    def test_desenho_completo_sem_defeito(self):
        r = pagina.gerar_com_info(build())
        self.assertEqual({k: v["formato"] for k, v in r.info["formatos"].items()},
                         {"gabinete.energia": "completo", "gabinete.led": "completo", "placa": "completo"})
        self.assertEqual(r.info["defeitos"], [])

    def test_meio_de_cadeia_nao_repete_o_alerta(self):
        idx = rules.Indice(build())
        self.assertTrue(rules.alimentada_pela_cadeia(idx, ("l1", "argb_passagem")))
        self.assertTrue(rules.alimentada_pela_cadeia(idx, ("r1", "motor_passagem")))
        self.assertFalse(rules.alimentada_pela_cadeia(idx, ("mb", "sys_fan2")))
        al = rules.avaliar(build())
        self.assertEqual([a for a in achar(al, "SOBRECARGA") if not a["refs"][0].startswith("mb.")], [])

    def test_mapa_gravado_em_dia(self):
        self.assertEqual(base.gravado(self, PC / "mapa_preliminar.html"), pagina.gerar_com_info(build()).html.encode("utf-8"))

    def test_aceite_valido_e_mapa_final_em_dia(self):
        b = ler_json(PC / "build_aceito.json")
        self.assertEqual(aceite.estado(b), "valido")
        self.assertEqual(b["aceite"]["papel"], "usuario_final")
        d = report.montar_dados(b)
        self.assertEqual((d["resumo"]["erros"], len([a for a in d["alertas"] if a["severidade"] == "AVISO"])), (0, 2))
        self.assertEqual(base.gravado(self, PC / "mapa_fiacao.html"), pagina.gerar_com_info(b).html.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
