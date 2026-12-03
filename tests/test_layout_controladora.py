"""Controladora do gabinete (campo `controladora_posicao`): desenhada tracejada, só quando o gabinete diz onde ela fica."""
import copy
import unittest

import base
from fiacao import integrity, schema_validate
from fiacao.layout import conteudo, gabinete, pagina, placa
from fiacao.layout import verificador as V
from fiacao.layout.modelo import Cena

RAIZ = base.RAIZ


def navegador_ou_pula():
    try:
        V.achar_navegador()
    except V.NavegadorIndisponivel as exc:
        raise unittest.SkipTest(str(exc))

FONTE_OBS = {"id": "obs-controladora", "tipo": "observacao_usuario", "descricao": "Teste: a controladora fica atrás da bandeja, em cima.",
             "data_acesso": "2026-12-03", "url": None, "pagina": None}


def build_com_controladora(regiao="atras_da_bandeja_topo"):
    """O build do CV100 com a controladora Montech e o ARGB do T1 nela. Com `regiao`, o gabinete diz onde ela fica."""
    texto = (RAIZ / "fixtures" / "mancer_cv100.txt").read_bytes().decode("utf-8")
    texto = texto.replace('ligar t1.argb -> - | cabo="ARGB do fan T1 (sem porta livre)" | intencionalmente_desconectado',
                          'ligar t1.argb -> ctrl.out1 | cabo="ARGB do fan T1 (3 pinos, 5 V)" | pendente')
    texto = texto.replace("componente l1 ", "componente ctrl  = Montech | GYPCB-22065B-1 | rev=null | nome_curto=controladora\ncomponente l1 ", 1)
    b = base.montar_texto(texto)
    if regiao:
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        gab["controladora_posicao"] = {"regiao": regiao, "fonte": FONTE_OBS["id"]}
        b["sources"].append(copy.deepcopy(FONTE_OBS))
    return b


def geo_de(b):
    cena = Cena(b)
    placa.preparar(cena, len(conteudo.chamadas(cena)))
    return gabinete.montar_geo(cena, None)


class TestControladora(unittest.TestCase):
    def test_build_valido_com_a_posicao(self):
        b = build_com_controladora()
        self.assertEqual([str(x) for x in schema_validate.validar(b, base.SCHEMA)], [])
        self.assertEqual([str(p) for p in integrity.verificar(b)], [])

    def test_campo_so_vale_para_gabinete(self):
        b = build_com_controladora()
        mb = next(c for c in b["components"] if c["tipo"] == "placa_mae")
        mb["controladora_posicao"] = {"regiao": "frente", "fonte": FONTE_OBS["id"]}
        self.assertIn("I13", {p.regra for p in integrity.verificar(b)})

    def test_sem_posicao_nao_desenha(self):
        geo = geo_de(build_com_controladora(regiao=None))
        self.assertIsNone(geo.hub)
        self.assertNotIn("HUB_APROX", [a[0] for a in geo.avisos])

    def test_atras_da_bandeja_em_cima_fica_na_placa_e_avisa(self):
        geo = geo_de(build_com_controladora())
        h = geo.hub
        px, py, pw, ph = geo.placa
        self.assertIsNotNone(h)
        self.assertGreaterEqual(h["x"], px)
        self.assertLessEqual(h["x"] + h["w"], px + pw)
        self.assertLess(h["y"] + h["h"] / 2, py + ph / 2)                   # metade de cima da placa
        self.assertIn("HUB_APROX", [a[0] for a in geo.avisos])

    def test_mapa_desenha_a_controladora_e_o_cabo_sem_defeito(self):
        navegador_ou_pula()
        r = pagina.gerar_com_info(build_com_controladora())
        self.assertEqual(r.info["defeitos"], [])
        self.assertIn('data-id="f2.hub"', r.html)                          # vista dos LEDs: o ARGB do T1 vai na controladora
        self.assertIn('data-id="f2.hub.t1"', r.html)
        self.assertEqual({v["formato"] for k, v in r.info["formatos"].items() if k.startswith("gabinete")}, {"completo"})


if __name__ == "__main__":
    unittest.main()
