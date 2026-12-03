"""Testes do verificador automático de layout (prototipo/verificador.py, docs/MOTOR_LAYOUT.md seções 5 e 5.1).

Três grupos:
- cada regra tem um caso que passa e um que falha, em HTML sintético mínimo (precisa de Edge/Chrome; sem
  navegador o teste é pulado);
- os defeitos reais já vistos no protótipo, reconstruídos em HTML pequeno: todos têm de reprovar;
- o protótipo atual (gera mapa_prototipo.html e roda o verificador completo).
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROTO = RAIZ / "prototipo"
if str(PROTO) not in sys.path:
    sys.path.insert(0, str(PROTO))

import escala  # noqa: E402
import geometria  # noqa: E402
import verificador as V  # noqa: E402

_CACHE: dict = {}


def medir(html: str) -> dict:
    """Mede um HTML sintético no navegador (pula o teste se não houver navegador)."""
    if html not in _CACHE:
        try:
            V.achar_navegador()
        except V.NavegadorIndisponivel as exc:
            raise unittest.SkipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="teste_layout_", ignore_cleanup_errors=True) as d:
            arq = Path(d) / "caso.html"
            arq.write_text(html, encoding="utf-8")
            _CACHE[html] = V.medir_no_navegador(arq)
    return _CACHE[html]


def regras_em(defeitos, folha=None):
    return sorted({d.regra for d in defeitos if folha is None or d.folha == folha})


# ---------------------------------------------------------------- HTML sintético

CSS = """*{box-sizing:border-box}body{margin:0;font:4mm Arial,sans-serif}
.folha{position:relative;width:297mm;height:420mm;overflow:hidden}
.moldura{position:absolute;left:25mm;top:10mm;right:10mm;bottom:10mm;border:.5mm solid #000}
.desenho{position:absolute}.bloco{position:absolute}
path,line{fill:none;stroke:#000;stroke-width:.4px}text{font:4px Arial,sans-serif}
.folha .legenda{position:absolute;right:0;bottom:0;width:100mm;height:30mm;border:.3mm solid #000;font-size:3mm}"""


def pagina(*folhas: str, css: str = "") -> str:
    secoes = "".join(f'<section class="folha"><div class="moldura">{f}</div></section>' for f in folhas)
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>caso</title>'
            f'<style>{CSS}{css}</style></head><body>{secoes}</body></html>')


def svg(conteudo: str, vb="0 0 100 100", estilo="left:10mm;top:10mm;width:100mm;height:100mm", ident="s") -> str:
    """Desenho 1:1 (1 unidade = 1 mm de papel) dentro da moldura."""
    return f'<svg class="desenho" data-id="{ident}" style="{estilo}" viewBox="{vb}">{conteudo}</svg>'


def texto(ident, x, y, conteudo, dono=None, halo=False, fonte=4, extra=""):
    d = f' data-dono="{dono}"' if dono else ""
    h = ' data-halo="1"' if halo else ""
    return (f'<text x="{x}" y="{y}" style="font:{fonte}px Arial,sans-serif" data-v="texto" data-id="{ident}"{d}{h}{extra}>'
            f'{conteudo}</text>')


def linha(ident, d, dono=None):
    do = f' data-dono="{dono}"' if dono else ""
    return f'<path d="{d}" data-v="linha" data-id="{ident}"{do}/>'


def seta(ident, d, dono=None):
    do = f' data-dono="{dono}"' if dono else ""
    return f'<path d="{d}" data-v="seta" data-id="{ident}"{do}/>'


def retangulo(v, ident, x, y, w, h, dono=None, extra=""):
    do = f' data-dono="{dono}"' if dono else ""
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" style="fill:none;stroke:#000;stroke-width:.4px" '
            f'data-v="{v}" data-id="{ident}"{do}{extra}/>')


def circulo(ident, cx, cy, r, dono=None):
    do = f' data-dono="{dono}"' if dono else ""
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" style="fill:none;stroke:#000;stroke-width:.4px" data-v="marcador" data-id="{ident}"{do}/>'


def bloco(v, ident, x, y, w, h, dono=None, interno=""):
    do = f' data-dono="{dono}"' if dono else ""
    return (f'<div class="bloco" style="left:{x}mm;top:{y}mm;width:{w}mm;height:{h}mm;border:.2mm solid #000" '
            f'data-v="{v}" data-id="{ident}"{do}>{interno}</div>')


class Lote:
    """Reúne as folhas sintéticas de vários testes numa só página, medida uma única vez.

    Cada abertura do navegador custa cerca de 1 s; assim os casos de todas as regras saem de uma só medição.
    As folhas são registradas ao importar o módulo (antes de qualquer teste rodar) e numeradas na ordem.
    """

    def __init__(self):
        self.folhas: list = []
        self._defeitos = None

    def add(self, html: str) -> str:
        assert self._defeitos is None, "folha registrada depois da medição"
        self.folhas.append(html)
        return str(len(self.folhas))

    def par(self, bom: str, ruim: str) -> tuple:
        return self.add(bom), self.add(ruim)

    def defeitos(self) -> list:
        if self._defeitos is None:
            self._defeitos = V.verificar(medir(pagina(*self.folhas)))
        return self._defeitos


LOTE = Lote()


class CasosBase(unittest.TestCase):
    def ok(self, folha, regra):
        d = LOTE.defeitos()
        self.assertNotIn(regra, regras_em(d, folha), [str(x) for x in d if x.folha == folha])

    def falha(self, folha, regra):
        d = LOTE.defeitos()
        self.assertIn(regra, regras_em(d, folha), [str(x) for x in d if x.folha == folha])


# ---------------------------------------------------------------- 1. uma regra por vez (com navegador)

TSS = LOTE.par(svg(texto("a", 10, 20, "Alfa") + texto("b", 10, 40, "Beta")),
               svg(texto("a", 10, 20, "Alfabeto comprido") + texto("b", 12, 21, "Outro")))
TSET = LOTE.par(svg(seta("ar", "M50 60 l10 10 l10 -10") + texto("t", 10, 20, "Rótulo")),
                svg(seta("ar", "M50 60 l10 10 l10 -10") + texto("t", 52, 66, "Rótulo")))
TSM = LOTE.par(svg(circulo("mk", 50, 50, 4, "cabo1") + texto("t", 47, 52, "1", dono="cabo1") + texto("longe", 10, 20, "x")),
               svg(circulo("mk", 50, 50, 4, "cabo1") + texto("t", 47, 52, "9", dono="outro")))
TSP = LOTE.par(svg(retangulo("peca", "fan", 20, 20, 40, 20) + texto("r", 25, 32, "R1", dono="fan")),
               svg(retangulo("peca", "fan", 20, 20, 40, 20) + texto("r", 25, 32, "R1", dono="outra")))
_CONT = retangulo("peca", "gab", 5, 5, 90, 90, "gab", ' data-cont="1"')
TCONT = LOTE.par(svg(_CONT + texto("t", 20, 30, "dentro", dono="x")),
                 svg(_CONT + texto("t", 85, 30, "cruzando a borda", dono="x")))
TSH = LOTE.par(svg(linha("l", "M10 50 H90") + texto("t", 30, 52, "Cota", halo=True)),
               svg(linha("l", "M10 50 H90") + texto("t", 30, 52, "Cota")))
LSC = LOTE.par(svg(retangulo("caixa", "cx", 30, 30, 30, 20, "ch1") + linha("l", "M10 80 H90", "ch2")
                   + linha("propria", "M10 40 H90", "ch1")),
               svg(retangulo("caixa", "cx", 30, 30, 30, 20, "ch1") + linha("l", "M10 40 H90", "ch2")))
CSC = LOTE.par(svg(retangulo("caixa", "a", 10, 10, 30, 20, "ca") + retangulo("caixa", "b", 50, 10, 30, 20, "cb")),
               svg(retangulo("caixa", "a", 10, 10, 30, 20, "ca") + retangulo("caixa", "b", 30, 15, 30, 20, "cb")))
_CH = retangulo("caixa", "ch", 10, 10, 40, 14, "ch")
TFC = LOTE.par(svg(_CH + texto("t", 12, 18, "cabe", dono="ch")),
               svg(_CH + texto("t", 12, 18, "texto bem mais comprido que a caixa", dono="ch")))
FM = LOTE.par(bloco("caixa", "tab", 100, 10, 30, 10),
              bloco("caixa", "tab", 245, 10, 30, 10))          # a moldura tem 261 mm de largura útil
_LEG = '<div class="legenda" data-v="legenda" data-id="lg"></div>'
IL = LOTE.par(_LEG + bloco("caixa", "tab", 150, 300, 80, 50),
              _LEG + bloco("caixa", "tab", 150, 330, 80, 60))   # a legenda ocupa de 370 a 400 mm (na moldura)
TP = LOTE.par(svg(texto("t", 10, 20, "Texto de 3 mm", fonte=3)), svg(texto("t", 10, 20, "Texto de 2 mm", fonte=2)))
TP_BLOCO = LOTE.add(bloco("caixa", "nota", 10, 10, 100, 20, interno='<span style="font-size:2mm">nota miúda</span>'))
CV = LOTE.par(svg(seta("ar", "M60 50 l12 10 l-12 10")), svg(seta("ar", "M95 50 l12 10 l-12 10")))
CV_TEXTO = LOTE.add(svg(texto("t", 80, 50, "Texto que passa do desenho")))
# defeitos já vistos no protótipo (ver TestDefeitosJaVistos)
_VB, _EST = "-28 -3 414 486", "left:27.5mm;top:5mm;width:207mm;height:243mm"
_FAN = retangulo("peca", "fan.F1", 337, 22, 25, 140, "fan.F1")
R_SETA = LOTE.par(svg(_FAN + seta("fan.F1.ar", "M362 82 l-12 10 l12 10", "fan.F1"), _VB, _EST),
                  svg(_FAN + seta("fan.F1.ar", "M392 82 l-12 10 l12 10", "fan.F1"), _VB, _EST))   # passa de 386
_FAN_R1 = retangulo("peca", "fan.R1", 40, 20, 25, 60, "fan.R1")
_ROT_R1 = texto("fan.R1.t", 52, 52, "R1 · 140", dono="fan.R1", halo=True)
R_TEXTO_SETA = LOTE.par(svg(_FAN_R1 + _ROT_R1 + seta("fan.R1.ar", "M80 40 l12 10 l-12 10", "fan.R1")),
                        svg(_FAN_R1 + _ROT_R1 + seta("fan.R1.ar", "M52 44 l14 8 l-14 8", "fan.R1")))
_CX_B = retangulo("caixa", "ch.B", 40, 30, 30, 14, "ch.B")
R_BORDA = LOTE.par(svg(_CX_B + linha("ch.A.lider", "M10 26 H90", "ch.A")),
                   svg(_CX_B + linha("ch.A.lider", "M10 30 H90", "ch.A")))     # corre sobre a borda de cima


class TestRegrasNoNavegador(CasosBase):
    def test_texto_sobre_texto(self):
        self.ok(TSS[0], "texto_sobre_texto")
        self.falha(TSS[1], "texto_sobre_texto")

    def test_texto_sobre_seta(self):
        self.ok(TSET[0], "texto_sobre_seta")
        self.falha(TSET[1], "texto_sobre_seta")

    def test_texto_sobre_marcador(self):
        self.ok(TSM[0], "texto_sobre_marcador")        # o número de dentro do marcador é do mesmo dono
        self.falha(TSM[1], "texto_sobre_marcador")

    def test_texto_sobre_peca(self):
        self.ok(TSP[0], "texto_sobre_peca")            # rótulo do próprio fan
        self.falha(TSP[1], "texto_sobre_peca")

    def test_peca_recipiente_aceita_texto_dentro_mas_nao_na_borda(self):
        self.ok(TCONT[0], "texto_sobre_peca")
        self.falha(TCONT[1], "texto_sobre_peca")

    def test_linha_sobre_texto_sem_contorno(self):
        self.ok(TSH[0], "texto_sem_halo_sobre_linha")  # com data-halo
        self.falha(TSH[1], "texto_sem_halo_sobre_linha")

    def test_linha_sobre_caixa_de_outro_dono(self):
        self.ok(LSC[0], "linha_sobre_caixa")           # inclui a linha da própria caixa atravessando-a
        self.falha(LSC[1], "linha_sobre_caixa")

    def test_caixa_sobre_caixa(self):
        self.ok(CSC[0], "caixa_sobre_caixa")
        self.falha(CSC[1], "caixa_sobre_caixa")

    def test_texto_fora_da_propria_caixa(self):
        self.ok(TFC[0], "texto_fora_da_caixa")
        self.falha(TFC[1], "texto_fora_da_caixa")

    def test_fora_da_moldura(self):
        self.ok(FM[0], "fora_da_moldura")
        self.falha(FM[1], "fora_da_moldura")

    def test_invasao_da_legenda(self):
        self.ok(IL[0], "invade_legenda")
        self.falha(IL[1], "invade_legenda")
        # a própria legenda não conta como invasora
        self.assertNotIn("lg", [x.ids[0] for x in LOTE.defeitos() if x.regra == "invade_legenda"])

    def test_texto_pequeno(self):
        self.ok(TP[0], "texto_pequeno")
        self.falha(TP[1], "texto_pequeno")
        self.falha(TP_BLOCO, "texto_pequeno")          # texto miúdo dentro de um bloco HTML

    def test_elemento_cortado_pelo_viewbox(self):
        self.ok(CV[0], "cortado_pelo_viewbox")
        self.falha(CV[1], "cortado_pelo_viewbox")

    def test_texto_cortado_pelo_viewbox(self):
        self.falha(CV_TEXTO, "cortado_pelo_viewbox")   # só a medição no navegador sabe a largura do texto

    def test_texto_pequeno_nao_se_aplica_fora_das_folhas(self):
        html = ('<!doctype html><meta charset="utf-8"><title>t</title><style>*{box-sizing:border-box}</style><body>'
                '<svg data-id="tela" width="200" height="100" viewBox="0 0 100 50">'
                + texto("t", 10, 20, "pequeno", fonte=2) + '</svg></body>')
        self.assertNotIn("texto_pequeno", regras_em(V.verificar(medir(html))))


class TestMedicao(unittest.TestCase):
    def test_mede_em_milimetros_e_com_zoom_1(self):
        css = ".folha{zoom:.4}"           # como a página faz em tela: a medição tem de desfazer isso
        html = pagina(svg(retangulo("caixa", "cx", 10, 20, 30, 10)), css=css)
        m = medir(html)
        cx = next(e for e in m["elementos"] if e["id"] == "cx")
        # o desenho está em (10, 10) mm da moldura, a moldura em (25, 10) mm da folha; o retângulo em (10, 20) do desenho
        x0, y0, x1, y1 = cx["caixa"]
        self.assertAlmostEqual(x0, 25 + 0.265 + 10 + 10, delta=0.6)
        self.assertAlmostEqual(y0, 10 + 0.265 + 10 + 20, delta=0.6)
        self.assertAlmostEqual(x1 - x0, 30, delta=0.1)
        self.assertAlmostEqual(y1 - y0, 10, delta=0.1)
        self.assertAlmostEqual(m["folhas"][0]["caixa"][2], 297, delta=0.1)

    def test_texto_e_medido_nao_estimado(self):
        curto = medir(pagina(svg(texto("t", 10, 20, "i"))))
        longo = medir(pagina(svg(texto("t", 10, 20, "i" * 5 + "W" * 5))))
        larg = lambda m: next(e for e in m["elementos"] if e["id"] == "t")["caixa"]
        a, b = larg(curto), larg(longo)
        self.assertGreater(b[2] - b[0], (a[2] - a[0]) * 5)

    def test_navegador_ausente_levanta_erro_claro(self):
        import os
        antigo = os.environ.get("NAVEGADOR")
        os.environ["NAVEGADOR"] = str(RAIZ / "nao_existe" / "navegador.exe")
        try:
            with self.assertRaises(V.NavegadorIndisponivel) as ctx:
                V.medir_no_navegador(RAIZ / "README.md")
            self.assertIn("NAVEGADOR", str(ctx.exception))
        finally:
            if antigo is None:
                os.environ.pop("NAVEGADOR", None)
            else:
                os.environ["NAVEGADOR"] = antigo


# ---------------------------------------------------------------- 2. camada rápida (sem navegador)

def _pagina_com(*folhas):
    return pagina(*folhas)


class TestGeometriaRapida(unittest.TestCase):
    def regras(self, html):
        return regras_em(V.geometria_rapida(html))

    def test_linhas_que_nao_se_tocam_passam(self):
        h = _pagina_com(svg(linha("a", "M10 10 H50", "ca") + linha("b", "M10 20 H50", "cb")))
        self.assertEqual(self.regras(h), [])

    def test_linhas_que_se_cruzam_reprovam(self):
        h = _pagina_com(svg(linha("a", "M10 30 H60", "ca") + linha("b", "M30 10 V60", "cb")))
        d = V.geometria_rapida(h)
        self.assertEqual(regras_em(d), ["cruzamento_linhas"])
        self.assertEqual(sorted(d[0].ids), ["a", "b"])

    def test_linhas_sobrepostas_reprovam(self):
        h = _pagina_com(svg(linha("a", "M10 30 H60", "ca") + linha("b", "M20 30.2 H50", "cb")))
        self.assertEqual(self.regras(h), ["cruzamento_linhas"])

    def test_partes_do_mesmo_cabo_podem_se_cruzar(self):
        h = _pagina_com(svg(linha("a", "M10 30 H60", "cabo") + linha("b", "M30 10 V60", "cabo")))
        self.assertEqual(self.regras(h), [])

    def test_linha_inclinada_que_cruza(self):
        h = _pagina_com(svg(linha("a", "M10 10 L60 60", "ca") + linha("b", "M10 60 L60 10", "cb")))
        self.assertEqual(self.regras(h), ["cruzamento_linhas"])

    def test_linha_sobre_caixa_de_outro_dono(self):
        caixa = retangulo("caixa", "cx", 30, 30, 30, 20, "ch1")
        self.assertEqual(self.regras(_pagina_com(svg(caixa + linha("l", "M10 40 H90", "ch2")))), ["linha_sobre_caixa"])
        self.assertEqual(self.regras(_pagina_com(svg(caixa + linha("l", "M10 40 H90", "ch1")))), [])
        self.assertEqual(self.regras(_pagina_com(svg(caixa + linha("l", "M10 80 H90", "ch2")))), [])

    def test_elemento_fora_do_viewbox(self):
        self.assertEqual(self.regras(_pagina_com(svg(seta("ar", "M95 50 l12 10 l-12 10")))), ["cortado_pelo_viewbox"])
        self.assertEqual(self.regras(_pagina_com(svg(seta("ar", "M60 50 l12 10 l-12 10")))), [])
        self.assertEqual(self.regras(_pagina_com(svg(circulo("c", 98, 50, 4)))), ["cortado_pelo_viewbox"])

    def test_posicao_sai_em_mm_da_folha(self):
        h = _pagina_com(svg(linha("a", "M10 30 H60", "ca") + linha("b", "M30 10 V60", "cb")))
        x, y = V.geometria_rapida(h)[0].onde_mm
        self.assertAlmostEqual(x, 25.5 + 10 + 30, delta=1.0)      # moldura + desenho + posição no desenho
        self.assertAlmostEqual(y, 10.5 + 10 + 30, delta=1.0)

    def test_e_rapida(self):
        import time
        h = _pagina_com(svg("".join(linha(f"l{i}", f"M{i} 0 V100", f"c{i}") for i in range(40))))
        t = time.perf_counter()
        for _ in range(5):
            V.geometria_rapida(h)
        self.assertLess((time.perf_counter() - t) / 5, 0.25)

    def test_cruzamentos_do_gerador_e_do_verificador_sao_a_mesma_regra(self):
        a, b = [(0, 0), (10, 0)], [(5, -5), (5, 5)]
        self.assertEqual(escala._cruzamentos([a, b]), geometria.cruzamentos([a, b]))
        self.assertEqual(geometria.cruzamentos([a, b]), 1)
        self.assertEqual(geometria.cruzamentos([a, [(0, 3), (10, 3)]]), 0)


# ---------------------------------------------------------------- 3. defeitos reais já vistos, reconstruídos

class TestDefeitosJaVistos(CasosBase):
    """Os cinco defeitos corrigidos à mão no protótipo, reconstruídos em HTML pequeno: todos têm de reprovar."""

    def test_seta_de_ar_alem_do_viewbox(self):
        ok, corta = R_SETA
        self.assertEqual(regras_em(V.geometria_rapida(pagina(LOTE.folhas[int(ok) - 1]))), [])
        self.assertEqual(regras_em(V.geometria_rapida(pagina(LOTE.folhas[int(corta) - 1]))), ["cortado_pelo_viewbox"])
        self.ok(ok, "cortado_pelo_viewbox")
        self.falha(corta, "cortado_pelo_viewbox")

    def test_texto_sob_a_seta(self):
        self.ok(R_TEXTO_SETA[0], "texto_sobre_seta")
        self.falha(R_TEXTO_SETA[1], "texto_sobre_seta")

    def test_duas_linhas_de_chamada_cruzando(self):
        # duas chamadas à esquerda da placa com as faixas na ordem trocada: as linhas se cruzam
        caixa_a = retangulo("caixa", "ch.A", 2, 10, 30, 14, "ch.A")
        caixa_b = retangulo("caixa", "ch.B", 2, 40, 30, 14, "ch.B")
        a = linha("ch.A.lider", "M32 17 H44 V70 H60", "ch.A")
        b = linha("ch.B.lider", "M32 47 H40 V30 H60", "ch.B")
        d = V.geometria_rapida(pagina(svg(caixa_a + caixa_b + a + b)))
        self.assertEqual(regras_em(d), ["cruzamento_linhas"])
        self.assertEqual(sorted(d[0].ids), ["ch.A.lider", "ch.B.lider"])
        # ordem certa das faixas: sem cruzamento
        b_ok = linha("ch.B.lider", "M32 47 H40 V90 H60", "ch.B")
        self.assertEqual(V.geometria_rapida(pagina(svg(caixa_a + caixa_b + a + b_ok))), [])

    def test_linha_correndo_sobre_a_borda_de_outra_caixa(self):
        folgada, sobre_a_borda = R_BORDA
        self.assertEqual(V.geometria_rapida(pagina(LOTE.folhas[int(folgada) - 1])), [])
        self.assertEqual(regras_em(V.geometria_rapida(pagina(LOTE.folhas[int(sobre_a_borda) - 1]))), ["linha_sobre_caixa"])
        self.ok(folgada, "linha_sobre_caixa")
        self.falha(sobre_a_borda, "linha_sobre_caixa")

    def test_tabela_entrando_na_legenda(self):
        # folha com o CSS e a legenda do gerador; a tabela compacta começa em 289 mm e cresce até a legenda
        def folha(n_linhas, topo):
            linhas = "".join(f"<tr><td>{i}</td><td>Cabo {i}</td><td>Fonte</td><td>Placa</td></tr>" for i in range(n_linhas))
            return (f'<section class="folha a3-retrato"><div class="moldura">'
                    f'<table class="tab-folha compacta" style="left:4mm;top:{topo}mm;width:254mm" data-v="caixa" data-id="tabela">'
                    f'<tbody>{linhas}</tbody></table>{escala.legenda("Placa-mãe", 1, 1, "1:2", "A3 retrato")}</div></section>')
        css = "*{box-sizing:border-box}body{margin:0;--font:Arial,sans-serif}" + escala.CSS_FOLHAS
        html = f'<!doctype html><meta charset="utf-8"><title>t</title><style>{css}</style><body>{folha(13, 289)}{folha(30, 289)}</body>'
        d = V.verificar(medir(html))
        self.assertNotIn("invade_legenda", regras_em(d, "1"))
        self.assertIn("invade_legenda", regras_em(d, "2"))


# ---------------------------------------------------------------- 4. marcação do gerador e protótipo atual

_PROTOTIPO: list = []


def _gerar_prototipo() -> Path:
    """Gera mapa_prototipo.html (uma vez por execução dos testes)."""
    if not _PROTOTIPO:
        r = subprocess.run([sys.executable, str(PROTO / "gerar_prototipo.py")], capture_output=True, text=True, cwd=str(RAIZ))
        if r.returncode != 0:
            raise AssertionError("gerar_prototipo.py falhou:\n" + r.stderr[-800:])
        _PROTOTIPO.append(PROTO / "mapa_prototipo.html")
    return _PROTOTIPO[0]


class TestMarcacaoDoGerador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = _gerar_prototipo().read_text(encoding="utf-8")

    def tags(self, filtro):
        return [t for t in re.findall(r"<(?:text|path|circle|rect|use|table|div)\b[^>]*>", self.html) if filtro(t)]

    def test_ids_unicos_e_valores_validos(self):
        ids = re.findall(r'data-id="([^"]+)"', self.html)
        self.assertGreater(len(ids), 300)
        repetidos = {i for i in ids if ids.count(i) > 1 and not i.endswith(".desenho")}
        self.assertEqual(repetidos, set())
        valores = set(re.findall(r'data-v="([^"]+)"', self.html))
        self.assertLessEqual(valores, {"texto", "caixa", "linha", "seta", "marcador", "peca", "legenda", "arte", "salto"})
        self.assertGreaterEqual(valores, {"texto", "caixa", "linha", "seta", "marcador", "peca", "legenda", "arte", "salto"})

    def test_cada_tipo_de_elemento_do_desenho_esta_marcado(self):
        def sem(tag, v):
            return [t for t in tag if f'data-v="{v}"' not in t]
        # cabos, linhas de chamada, setas de ar e marcadores
        self.assertEqual(sem(self.tags(lambda t: re.search(r'class="w ', t) and 'salto' not in t), "linha"), [])
        self.assertEqual(sem(self.tags(lambda t: re.search(r'class="lider ', t)), "linha"), [])
        self.assertEqual(sem(self.tags(lambda t: re.search(r'class="leader ', t)), "linha"), [])
        self.assertEqual(sem(self.tags(lambda t: re.search(r'class="ar ', t)), "seta"), [])
        self.assertEqual(sem(self.tags(lambda t: re.search(r'class="(?:pt|mk) ', t)), "marcador"), [])
        # textos do gabinete e das chamadas
        cls_texto = r'class="(?:cota|rot|rot-d|rot-c|rot-c2|aviso|ch-t|ch-d|c-tit|c-det)"'
        self.assertEqual(sem(self.tags(lambda t: t.startswith("<text") and re.search(cls_texto, t)), "texto"), [])
        # peças, caixas de chamada, legenda, tabelas e notas das folhas
        for cls, v in (("fp-mold", "peca"), ("fonte", "peca"), ("gpu-p", "peca"), ("gpu-b", "peca"), ("mang", "peca"),
                       ("desconhecido", "peca"), ("gab", "peca"), ("placa-fundo", "arte"), ("legenda", "legenda")):
            achadas = [t for t in self.tags(lambda t: True) if re.search(rf'class="(?:[\w-]+ )*{cls}(?: [\w-]+)*"', t)]
            self.assertTrue(achadas, cls)
            self.assertEqual(sem(achadas, v), [], cls)
        self.assertEqual(len(re.findall(r'<table class="tab-folha', self.html)), len(re.findall(r'<table class="tab-folha[^>]*data-v="caixa"', self.html)))
        self.assertEqual(len(re.findall(r'<div class="notas', self.html)), len(re.findall(r'<div class="notas[^>]*data-v="caixa"', self.html)))

    def test_marcar_nao_muda_a_aparencia(self):
        """Com ou sem prefixo (marcação), o desenho é o mesmo depois de tirar os atributos data-*."""
        tira = lambda h: re.sub(r' data-(?:v|id|dono|halo|cont)="[^"]*"', "", h)
        for op in "AB":
            for cam in ("energia", "led"):
                self.assertEqual(tira(escala.gabinete(op, cam, "x.")), escala.gabinete(op, cam))
                self.assertNotIn("data-", escala.gabinete(op, cam))


class TestPrototipoAtual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = _gerar_prototipo()

    def test_camada_rapida_roda_em_poucos_ms_no_prototipo(self):
        import time
        texto_html = self.html.read_text(encoding="utf-8")
        V.geometria_rapida(texto_html)            # aquece
        planos = V.planos_do_html(texto_html)
        # melhor de 5 medidas: com 8 processos de teste (ou numa CI lenta) uma medida isolada oscila de 0,05 a 0,2 s;
        # o limite pega regressão de ordem de grandeza, não ruído da máquina
        tempos = []
        for _ in range(5):
            t = time.perf_counter()
            V.geometria_rapida(planos)
            tempos.append(time.perf_counter() - t)
        self.assertLess(min(tempos), 0.25, tempos)

    # Hoje o protótipo ainda tem defeitos que não são deste trabalho (ver o relatório): cruzamentos de cabos na
    # opção B e nas chamadas da placa ampliada da tela, linha sobre número de marcador, texto abaixo de 2,5 mm nas
    # folhas. O motor de layout geral (prototipo/roteador.py) zerou os defeitos: o teste agora é obrigatório.
    def test_prototipo_sem_defeitos(self):
        try:
            V.achar_navegador()
        except V.NavegadorIndisponivel as exc:
            self.skipTest(str(exc))
        defeitos = V.verificar_html(self.html)
        self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))


if __name__ == "__main__":
    unittest.main()
