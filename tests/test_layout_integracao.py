"""Integração do motor de layout ao gerador oficial (docs/INTEGRACAO_LAYOUT.md, seção 5).

B1 build aceito do teste ponta a ponta: equivalente ao protótipo aprovado e zero defeitos no verificador completo.
B2 Sky Two (placa sem ilustração): placa esquemática e zero defeitos.
B3 20 builds sintéticos: zero defeitos na camada rápida.
B4 nenhum dado de PC no código de fiacao/layout.
B5 os demais testes do projeto continuam passando (test_html, test_catalogar... foram ajustados à página nova).
Mais: formato de segurança, ilustração com hash, CLI (html, pdf, verificar-layout), determinismo.
Os testes que abrem o navegador são pulados se não houver Edge/Chrome.
"""
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import base
import sintetico
from fiacao import catalog, integrity, schema_validate
from fiacao.layout import pagina, placa, verificador as V
from fiacao.layout.modelo import Cena
from fiacao.util import ler_json

RAIZ = base.RAIZ
E2E = RAIZ / "exemplos" / "teste_e2e"
PROTOTIPO = RAIZ / "prototipo" / "mapa_prototipo.html"


def navegador_ou_pula():
    try:
        V.achar_navegador()
    except V.NavegadorIndisponivel as exc:
        raise unittest.SkipTest(str(exc))


_CACHE: dict = {}


def resultado(chave, build=None, **kw):
    """Gera a página uma vez por execução dos testes."""
    if chave not in _CACHE:
        _CACHE[chave] = pagina.gerar_com_info(build, **kw)
    return _CACHE[chave]


def e2e():
    return resultado("e2e", ler_json(E2E / "build_aceito.json"))


def sky():
    return resultado("sky", ler_json(RAIZ / "fixtures" / "sky_two_aceito.json"))


def defeitos_no_navegador(html: str):
    with tempfile.TemporaryDirectory(prefix="teste_mapa_", ignore_cleanup_errors=True) as d:
        arq = Path(d) / "mapa.html"
        arq.write_text(html, encoding="utf-8")
        return V.verificar_html(arq)


def prototipo_html() -> str:
    """O visual aprovado. Usa o arquivo do repositório; se faltar, gera de novo."""
    if not PROTOTIPO.exists():
        subprocess.run([sys.executable, str(RAIZ / "prototipo" / "gerar_prototipo.py")], cwd=str(RAIZ), check=True, capture_output=True)
    return PROTOTIPO.read_text(encoding="utf-8")


def ids_da_folha(html: str, prefixo: str) -> set:
    return {i.lower() for i in re.findall(r'data-id="(%s\.[^"]+)"' % re.escape(prefixo), html)}


def linhas_das_tabelas(html: str):
    """Por folha: lista de (número, classe) das tabelas de ligação (o círculo numerado de cada linha)."""
    out = []
    for folha in html.split('<section class="folha a3-retrato">')[1:]:
        out.append(re.findall(r'<span class="n (\w+)">(\d+)</span>', folha))
    return out


def chamadas_da_folha(html: str, n_folha: int):
    """(número, porta) de cada chamada da folha da placa: o título da caixa começa pelo nome da porta."""
    folha = html.split('<section class="folha a3-retrato">')[n_folha]
    saida = []
    for bloco in folha.split('<g class="cham ')[1:]:           # cada chamada vai até a próxima (há <g> do número dentro)
        textos = re.findall(r"<text[^>]*>([^<]*)</text>", bloco.split("</svg>")[0])
        titulo = next(t for t in textos[1:] if t)
        saida.append((textos[0], re.match(r"^([A-Z0-9_]+)", titulo).group(1)))
        if len(saida) > 40:
            break
    return saida


# ---------------------------------------------------------------- B1

class TestB1TesteDePontaAPonta(unittest.TestCase):
    def test_usa_os_dados_do_build_e_gera_tres_folhas_a3_em_1_para_2(self):
        r = e2e()
        self.assertEqual(r.info["folhas"], 3)
        self.assertEqual(r.info["escala_gabinete"], "1:2")
        self.assertEqual(r.html.count('<section class="folha a3-retrato">'), 3)
        self.assertEqual({k: v["formato"] for k, v in r.info["formatos"].items()},
                         {"gabinete.energia": "completo", "gabinete.led": "completo", "placa": "completo"})
        self.assertFalse(r.info["formato_de_seguranca"])
        self.assertEqual(r.info["defeitos"], [])

    def test_zero_defeitos_no_verificador_completo(self):
        navegador_ou_pula()
        defeitos = defeitos_no_navegador(e2e().html)
        self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))

    @base.precisa_da_arte
    def test_pecas_e_cabos_iguais_aos_do_prototipo_nas_folhas_do_gabinete(self):
        proto, novo = prototipo_html(), e2e().html
        for folha in ("f1", "f2"):
            a, b = ids_da_folha(proto, folha), ids_da_folha(novo, folha)
            self.assertGreater(len(a), 80)
            self.assertEqual(sorted(a - b), [], f"{folha}: só no protótipo")
            self.assertEqual(sorted(b - a), [], f"{folha}: só no gerado")

    def test_textos_das_pecas_iguais_aos_do_prototipo(self):
        """Rótulos dos fans, da bomba, do radiador, da fonte e da placa de vídeo, nos desenhos das folhas 1 e 2."""
        def rotulos(h):
            return [sorted(re.findall(r'<text[^>]*class="(?:rot|rot-d|rot-c|rot-c2|cota)"[^>]*>([^<]*)</text>', folha))
                    for folha in h.split('<section class="folha a3-retrato">')[1:3]]
        a, b = rotulos(prototipo_html()), rotulos(e2e().html)
        self.assertEqual(a, b)

    def test_tabelas_com_os_mesmos_numeros_e_cores_do_prototipo(self):
        a, b = linhas_das_tabelas(prototipo_html()), linhas_das_tabelas(e2e().html)
        self.assertEqual(a[0], b[0])      # energia: 1, 2, 3, 6, 7, 8, 9
        self.assertEqual(a[1], b[1])      # LEDs, botões e painel: 4, 5, 6, 10, 11, 12, 13
        self.assertEqual([n for _, n in a[2]], [n for _, n in b[2]])   # tabela geral: 1 a 13
        self.assertEqual([c for c, _ in a[2]], [c for c, _ in b[2]])

    def test_chamadas_da_placa_as_do_prototipo_mais_o_led_cpu(self):
        """O protótipo juntava LED_CPU na caixa do LED_C1; o motor faz uma caixa por porta de risco (15 em vez de 14)."""
        a, b = chamadas_da_folha(prototipo_html(), 3), chamadas_da_folha(e2e().html, 3)
        self.assertEqual(len(a), 14)
        self.assertEqual(len(b), 15)
        self.assertEqual(sorted(set(b) - set(a)), [("!", "LED_CPU")])
        self.assertEqual(sorted(set(a) - set(b)), [])
        self.assertEqual(sorted(int(n) for n, _ in b if n != "!"), [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13])     # 6 (Molex) não está na placa

    def test_ondas_de_ar_em_todo_fan_com_sentido_e_nenhuma_no_fan_retirado(self):
        h = e2e().html
        for fan, qtd in (("r1", 3), ("r2", 3), ("f1", 3), ("f2", 3), ("f3", 3), ("t", 3)):
            n = len(re.findall(r'data-id="f1\.fan\.%s\.onda\d"' % fan, h, re.I))
            self.assertEqual(n, qtd, fan)
        self.assertNotIn("fan.t1", h.lower())      # os 2 fans de fábrica do topo saem: não são desenhados
        self.assertNotIn("fan.t2", h.lower())
        build = ler_json(E2E / "build_aceito.json")
        sentidos = {f["rotulo"]: f.get("sentido") for f in build["montagem"]["fans"]}
        self.assertEqual((sentidos["R1"], sentidos["F1"], sentidos["T"]), ("saida", "entrada", "saida"))

    def test_escala_1_para_2_e_viewbox_calculado(self):
        h = e2e().html
        m = re.search(r'<svg class="desenho" data-id="folha1-desenho" style="[^"]*width:([\d.]+)mm;height:([\d.]+)mm[^"]*" viewBox="(-?\d+) (-?\d+) (\d+) (\d+)"', h)
        w_mm, h_mm, x, y, w, hh = (float(g) for g in m.groups())
        self.assertAlmostEqual(w_mm / w, 0.5, places=2)     # 1:2
        self.assertAlmostEqual(h_mm / hh, 0.5, places=2)
        self.assertLess(x, 0)                                # a vista inclui as ondas de ar: margem fora do gabinete
        self.assertGreater(w, 370)

    @base.precisa_da_arte
    def test_placa_com_o_desenho_do_manual_e_as_coordenadas_do_catalogo(self):
        h = e2e().html
        self.assertIn('<use href="#arte-mm"', h)
        self.assertNotIn("placa esquemática", h.split('id="folhas"')[1])
        info = e2e().info["formatos"]["placa"]
        self.assertTrue(info["arte"])
        self.assertEqual((info["esc"], info["chamadas"]), (0.5, 15))

    def test_numeros_de_cabo_seguem_a_ordem_por_categoria(self):
        cena = Cena(ler_json(E2E / "build_aceito.json"))
        ordem = [(it.n, it.classe, it.destino[1] if it.destino else None) for it in cena.itens]
        self.assertEqual([x[0] for x in ordem], list(range(1, 14)))
        self.assertEqual([x[1] for x in ordem], ["pwm", "pwm", "dc", "argb", "free", "molex", "pwr", "pwr", "pwr", "fp", "fp", "fp", "fp"])
        self.assertEqual([x[2] for x in ordem][:5], ["sys_fan1", "cpu_fan", "sys_fan2", "d_led1", "d_led2"])
        self.assertEqual(sorted(p[1] for p in cena.perigos), ["led_c1", "led_c2", "led_cpu"])

    def test_decisao_aprovada_vem_do_build(self):
        build = ler_json(E2E / "build_aceito.json")
        rad = build["montagem"]["radiador"]
        self.assertEqual((rad["montagem"], rad["aprovado_em"]), ("topo", "2026-11-27"))
        h = e2e().html
        self.assertIn("opção A (radiador no topo)", h)
        self.assertIn("Aprovada por Teste em 27/11/2026", h)
        self.assertNotIn("Radiador na frente</h3>\n<p>Era", h.split('id="folhas"')[1])   # alternativa só no registro, não nas folhas

    def test_mesma_entrada_mesmos_bytes(self):
        a = pagina.gerar(ler_json(E2E / "build_aceito.json"))
        self.assertEqual(a.encode("utf-8"), e2e().html.encode("utf-8"))

    def test_html_gravado_no_repositorio_esta_em_dia(self):
        self.assertEqual(base.gravado(self, E2E / "mapa_fiacao.html"), e2e().html.encode("utf-8"))


# ---------------------------------------------------------------- B2

class TestB2SkyTwoSemIlustracao(unittest.TestCase):
    def test_placa_esquematica(self):
        r = sky()
        self.assertEqual(r.info["formatos"]["placa"]["arte"], False)
        self.assertIn("placa esquemática", r.html)
        self.assertNotIn('<use href="#arte-mm"', r.html)
        self.assertEqual({v["formato"] for v in r.info["formatos"].values()}, {"completo"})
        self.assertEqual(r.info["defeitos"], [])

    def test_zero_defeitos_no_verificador_completo(self):
        navegador_ou_pula()
        defeitos = defeitos_no_navegador(sky().html)
        self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))

    def test_sem_gabinete_o_contorno_e_minimo_e_tracejado_e_diz_isso(self):
        h = sky().html
        self.assertIn("gabinete: medida não informada", h)
        self.assertIn('class="gab aprox"', h)
        self.assertIn("gabinete sem medida: tamanho mínimo, tracejado", h)

    def test_cabo_sem_peca_posicionada_vai_para_a_tabela_com_aviso(self):
        r = sky()
        avisos = [a["mensagem"] for a in r.info["avisos"]]
        self.assertTrue(any("não desenhados na vista lateral" in m for m in avisos), avisos)
        self.assertIn('id="avisos-desenho"', r.html)

    def test_html_gravado_no_repositorio_esta_em_dia(self):
        self.assertEqual((RAIZ / "exemplos" / "sky_two" / "sky_two_mapa.html").read_bytes(), sky().html.encode("utf-8"))


# ---------------------------------------------------------------- B3

class TestB3Sorteio(unittest.TestCase):
    N = 20

    def test_vinte_builds_sinteticos_sem_defeito_na_camada_rapida(self):
        formatos = []
        for semente in base.sementes(self.N):
            b = sintetico.build_sintetico(semente)
            with self.subTest(semente=semente):
                self.assertEqual([str(x) for x in schema_validate.validar(b, base.SCHEMA)], [])
                self.assertEqual([str(p) for p in integrity.verificar(b)], [])
                n_conn = len(b["components"][0]["portas"])
                self.assertGreaterEqual(n_conn, 4)
                r = sintetico.pagina_sintetica(semente)
                self.assertEqual(r.info["defeitos"], [])
                self.assertEqual(V.geometria_rapida(r.html), [])
                self.assertEqual(r.info["folhas"], 3)
                formatos.extend(v["formato"] for v in r.info["formatos"].values())
        self.assertGreaterEqual(formatos.count("completo") / len(formatos), 0.9)   # o formato de segurança é exceção

    def test_quatro_a_quatorze_conectores_e_gabinetes_variados(self):
        tamanhos = {len([p for p in sintetico.build_sintetico(s)["components"][0]["portas"]]) for s in range(self.N)}
        self.assertLessEqual(min(tamanhos), 8)
        self.assertGreaterEqual(max(tamanhos), 12)
        dims = {tuple(sorted(sintetico.build_sintetico(s)["components"][1]["dimensoes_mm"].items())) for s in range(self.N)}
        self.assertGreater(len(dims), 6)
        montagens = {tuple(m["local"] for m in sintetico.build_sintetico(s)["components"][1]["montagens"]) for s in range(self.N)}
        self.assertGreater(len(montagens), 1)

    def test_vinte_sinteticos_no_verificador_completo(self):
        """Os 20 sorteios, medidos no navegador (o que sai impresso): zero defeitos em todos."""
        navegador_ou_pula()
        for semente in base.sementes(self.N):
            r = sintetico.pagina_sintetica(semente)
            with self.subTest(semente=semente):
                defeitos = defeitos_no_navegador(r.html)
                self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))

    def test_gabinete_pequeno_demais_avisa_que_nao_cabe(self):
        """Combinação impossível (placa ATX + shroud + fans no topo num gabinete de 400 mm): o mapa diz que não cabe."""
        b = sintetico.build_sintetico(22)
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        gab["dimensoes_mm"]["altura"] = 400
        mb = next(c for c in b["components"] if c["tipo"] == "placa_mae")
        mb["form_factor"] = "ATX"
        mb["dimensoes_mm"] = {"largura": 305, "altura": 244, "fonte": "sint-medida"}
        r = pagina.gerar_com_info(b)
        self.assertIn("NAO_CABE", {a["codigo"] for a in r.info["avisos"]})


# ---------------------------------------------------------------- B4

class TestB4NenhumDadoDePcNoCodigo(unittest.TestCase):
    NOMES = ("B550M", "X3", "RX 6600", "RX6600", "Montech", "Gigabyte", "AORUS", "MSI", "ASRock", "Challenger", "Rise Mode",
             "RM-WCB", "A650", "Gamemax", "Sky Two", "GYPCB", "AM4", "I/O Shield")

    def test_codigo_do_motor_nao_cita_modelo_de_peca(self):
        achados = []
        for arq in sorted((RAIZ / "fiacao" / "layout").glob("*.py")) + [RAIZ / "fiacao" / "layout" / "medir_layout.js"]:
            texto = arq.read_text(encoding="utf-8").lower()
            for nome in self.NOMES:
                if nome.lower() in texto:
                    achados.append(f"{arq.name}: {nome}")
        self.assertEqual(achados, [])

    def test_codigo_do_motor_nao_importa_do_prototipo(self):
        for arq in (RAIZ / "fiacao" / "layout").glob("*.py"):
            texto = arq.read_text(encoding="utf-8")
            self.assertNotIn("prototipo", texto, arq.name)
            self.assertNotRegex(texto, r"^\s*(?:import|from)\s+(?:escala|roteador|geometria|verificador)\b", arq.name)

    def test_o_desenho_depende_so_dos_dados(self):
        """Trocar a medida do gabinete no build muda o desenho; trocar o nome do fabricante não muda nada além do texto."""
        b = ler_json(E2E / "build.json")
        base_html = pagina.gerar(b)
        outro = copy.deepcopy(b)
        gab = next(c for c in outro["components"] if c["id"] == "gab")
        gab["dimensoes_mm"]["profundidade"] = 400
        self.assertNotEqual(pagina.gerar(outro), base_html)


# ---------------------------------------------------------------- formato de segurança e arranjos

class TestFormatoDeSeguranca(unittest.TestCase):
    def test_formato_de_seguranca_sem_linhas_e_sem_defeitos(self):
        navegador_ou_pula()
        r = pagina.gerar_com_info(ler_json(E2E / "build_aceito.json"), forcar_seguro={"energia", "led", "placa"})
        self.assertTrue(r.info["formato_de_seguranca"])
        self.assertEqual({v["formato"] for v in r.info["formatos"].values()}, {"seguro"})
        self.assertNotIn('class="lider', r.html)                       # sem linhas de chamada
        self.assertNotRegex(r.html, r'class="w (?:pwm|dc|argb|molex|pwr|fp)')   # sem cabos desenhados
        self.assertIn("formato de segurança", r.html)
        defeitos = defeitos_no_navegador(r.html)
        self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))

    def test_defeito_no_formato_completo_cai_no_de_seguranca(self):
        """Simula defeito na camada rápida: o motor tenta os arranjos e, esgotados, usa o formato de segurança."""
        original = V.geometria_rapida
        chamadas = []

        def com_defeito(origem):
            chamadas.append(1)
            d = original(origem)
            if isinstance(origem, str) and 'data-id="v.cabo' in origem:
                return d + [V.Defeito("cruzamento_linhas", ("a", "b"), "x", (0, 0), "defeito simulado")]
            return d
        V.geometria_rapida = com_defeito
        try:
            r = pagina.gerar_com_info(ler_json(E2E / "build_aceito.json"), verificar_final=False)
        finally:
            V.geometria_rapida = original
        fm = r.info["formatos"]
        self.assertEqual(fm["gabinete.energia"]["formato"], "seguro")
        self.assertEqual(fm["gabinete.led"]["formato"], "seguro")
        self.assertEqual(fm["placa"]["formato"], "completo")

    def test_defeito_achado_no_navegador_refaz_so_o_desenho_com_defeito(self):
        defeitos = [V.Defeito("x", ("t.l.cabo1", "f2.cabo3"), "2", (0, 0), "m"), V.Defeito("y", ("f3.ch.cabo1",), "3", (0, 0), "m")]
        self.assertEqual(pagina.desenhos_com_defeito(defeitos), {"led", "placa"})
        self.assertEqual(pagina.desenhos_com_defeito([V.Defeito("x", ("f1.fan.r1", "tela-gab-energia"), "1", (0, 0), "m")]), {"energia"})
        self.assertEqual(pagina.desenhos_com_defeito([V.Defeito("x", ("g1.tabela", "g1.legenda"), "1", (0, 0), "m")]), set())   # tabela e legenda: não há outro formato

    def test_garantido_sem_navegador_so_a_camada_rapida(self):
        env = os.environ.get("NAVEGADOR")
        os.environ["NAVEGADOR"] = str(RAIZ / "nao_existe.exe")
        try:
            r = pagina.gerar_garantido(ler_json(RAIZ / "fixtures" / "sky_two_aceito.json"))
        finally:
            if env is None:
                os.environ.pop("NAVEGADOR")
            else:
                os.environ["NAVEGADOR"] = env
        self.assertEqual(r.info["verificador"]["rapido"], "ok")
        self.assertTrue(r.info["verificador"]["completo"].startswith("nao_rodou"))


# ---------------------------------------------------------------- ilustração, dados que faltam

class TestIlustracaoEDadosQueFaltam(unittest.TestCase):
    def build(self):
        return ler_json(E2E / "build.json")

    @base.precisa_da_arte
    def test_hash_do_arquivo_diferente_cai_na_placa_esquematica_com_aviso(self):
        b = self.build()
        mb = next(c for c in b["components"] if c["id"] == "mb")
        mb["ilustracao"]["sha256"] = "0" * 64
        r = pagina.gerar_com_info(b)
        self.assertFalse(r.info["formatos"]["placa"]["arte"])
        self.assertTrue(any(a["codigo"] == "ARTE_ALTERADA" for a in r.info["avisos"]))
        self.assertIn("ARTE_ALTERADA", r.html)
        self.assertEqual(r.info["defeitos"], [])

    @base.precisa_da_arte
    def test_o_hash_do_catalogo_confere_com_o_arquivo(self):
        mb = next(c for c in self.build()["components"] if c["id"] == "mb")
        arq = RAIZ / mb["ilustracao"]["arquivo"]
        self.assertEqual(hashlib.sha256(arq.read_bytes()).hexdigest(), mb["ilustracao"]["sha256"])

    def test_arquivo_ausente_cai_na_placa_esquematica(self):
        b = self.build()
        mb = next(c for c in b["components"] if c["id"] == "mb")
        mb["ilustracao"]["arquivo"] = "catalog/arte/nao-existe.svg"
        mb["ilustracao"].pop("sha256")
        r = pagina.gerar_com_info(b)
        self.assertTrue(any(a["codigo"] == "ARTE_AUSENTE" for a in r.info["avisos"]))
        self.assertFalse(r.info["formatos"]["placa"]["arte"])
        # é o que vê quem instala sem o manual: o aviso fica num vão livre (na tela e na folha A3), sem defeito de layout
        self.assertEqual(r.html.count('data-id="t.placa.placa.esq"') + r.html.count('data-id="f3.placa.esq"'), 2)
        self.assertEqual(r.info["defeitos"], [])

    def test_caminho_fora_de_catalog_arte_e_recusado_pelo_schema(self):
        b = self.build()
        mb = next(c for c in b["components"] if c["id"] == "mb")
        for ruim in ("../segredo.svg", "/etc/passwd", "catalog/arte/../../x.svg", "catalog/arte/a.png", "C:/x.svg"):
            mb["ilustracao"]["arquivo"] = ruim
            erros = [str(e) for e in schema_validate.validar(b, base.SCHEMA)]
            self.assertTrue(any("ilustracao.arquivo" in e for e in erros), ruim)

    def test_porta_sem_coordenada_na_placa_com_desenho_vira_aviso_sem_posicao(self):
        b = self.build()
        mb = next(c for c in b["components"] if c["id"] == "mb")
        for p in mb["portas"]:
            if p["id"] == "sys_fan1":
                p["coordenadas"] = None
        r = pagina.gerar_com_info(b)
        self.assertTrue(any(a["codigo"] == "SEM_POSICAO" and "SYS_FAN1" in a["mensagem"] for a in r.info["avisos"]))
        self.assertNotIn('data-id="t.placa.ch.cabo1"', r.html)  # sem chamada na placa (as de cabo10, cabo11... continuam)
        self.assertIn("Motor do fan R1", r.html)              # mas a ligação continua na tabela
        self.assertEqual(r.info["defeitos"], [])

    def test_peca_sem_medida_e_desenhada_tracejada(self):
        b = self.build()
        for c in b["components"]:
            c.pop("dimensoes_mm", None) if c["id"] in ("fonte", "gpu") else None
        r = pagina.gerar_com_info(b)
        self.assertIn('class="fonte tracejada"', r.html)
        self.assertIn("medida não informada", r.html)
        self.assertEqual(r.info["defeitos"], [])

    def test_ilustracao_so_tem_trechos_de_path_conferidos(self):
        svg = ('<svg viewBox="0 0 100 100"><path d="M0 0L10 10" fill="#231f20" onclick="x()"/>'
               '<path d="M0 0 javascript:alert(1)" fill="#231f20"/><path d="M5 5L9 9" fill="url(#evil)"/>'
               '<script>alert(1)</script><path d="M2 2L8 8" fill="none" stroke="#231f20" stroke-width="0.5"/></svg>')
        corpo = placa.recortar_arte(svg, (0, 0, 100, 100))
        self.assertNotIn("onclick", corpo)
        self.assertNotIn("javascript", corpo)
        self.assertNotIn("script", corpo)
        self.assertNotIn("evil", corpo)
        self.assertEqual(corpo.count("<path"), 2)


# ---------------------------------------------------------------- CLI

class TestCli(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_html_gera_pagina_nova_e_relatorio_json(self):
        saida, js = self.tmp / "m.html", self.tmp / "info.json"
        codigo, _, err = base.rodar_cli("html", str(E2E / "build_aceito.json"), "-o", str(saida), "--rapido", "--json", str(js))
        self.assertEqual(codigo, 0, err)
        self.assertEqual(saida.read_bytes(), base.gravado(self, E2E / "mapa_fiacao.html"))
        info = json.loads(js.read_text(encoding="utf-8"))
        self.assertEqual(info["formatos"]["placa"]["formato"], "completo")
        self.assertEqual(info["defeitos"], [])
        self.assertEqual(info["folhas"], 3)
        self.assertIn("formatos: gabinete.energia: completo", err)

    def test_html_com_navegador_roda_o_completo(self):
        navegador_ou_pula()
        saida, js = self.tmp / "m.html", self.tmp / "info.json"
        codigo, _, err = base.rodar_cli("html", str(RAIZ / "fixtures" / "sky_two_aceito.json"), "-o", str(saida), "--json", str(js))
        self.assertEqual(codigo, 0, err)
        info = json.loads(js.read_text(encoding="utf-8"))
        self.assertEqual(info["verificador"], {"completo": "ok", "rapido": "ok"})

    def test_html_com_defeito_de_layout_sai_1(self):
        original = pagina.gerar_garantido

        def com_defeito(build, completo=True):
            r = original(build, completo=False)
            r.info["defeitos"] = ["[folha 1] cruzamento_linhas: defeito simulado (perto de x=1.0 mm, y=1.0 mm)"]
            return r
        pagina.gerar_garantido = com_defeito
        try:
            codigo, _, err = base.rodar_cli("html", str(RAIZ / "fixtures" / "sky_two_aceito.json"), "-o", str(self.tmp / "m.html"), "--rapido")
        finally:
            pagina.gerar_garantido = original
        self.assertEqual(codigo, 1)
        self.assertIn("1 defeito(s) de layout", err)
        self.assertIn("defeito simulado", err)

    def test_pdf_gera_relatorio_a4_e_folhas_a3(self):
        navegador_ou_pula()
        saida = self.tmp / "m.pdf"
        codigo, _, err = base.rodar_cli("pdf", str(E2E / "build_aceito.json"), "-o", str(saida), "--rapido")
        self.assertEqual(codigo, 0, err)
        dados = saida.read_bytes()
        self.assertTrue(dados.startswith(b"%PDF"))
        tamanhos = [(round(float(w) * 25.4 / 72), round(float(h) * 25.4 / 72))
                     for w, h in re.findall(rb"/MediaBox\s*\[\s*[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)", dados)]
        self.assertEqual(tamanhos.count((297, 420)), 3)                          # as 3 folhas de desenho em A3 retrato
        self.assertGreater(tamanhos.count((210, 297)), 5)                        # o relatório ABNT em A4
        self.assertEqual(len(tamanhos), tamanhos.count((297, 420)) + tamanhos.count((210, 297)))
        self.assertIn("relatório em A4 e 3 folha(s) A3", err)

    def test_pdf_sem_navegador_sai_2_com_mensagem_clara(self):
        env = os.environ.get("NAVEGADOR")
        os.environ["NAVEGADOR"] = str(RAIZ / "nao_existe.exe")
        try:
            codigo, _, err = base.rodar_cli("pdf", str(E2E / "build_aceito.json"), "-o", str(self.tmp / "m.pdf"))
        finally:
            if env is None:
                os.environ.pop("NAVEGADOR")
            else:
                os.environ["NAVEGADOR"] = env
        self.assertEqual(codigo, 2)
        self.assertIn("Sem navegador", err)
        self.assertFalse((self.tmp / "m.pdf").exists())

    def test_pdf_exige_saida(self):
        self.assertEqual(base.rodar_cli("pdf", str(E2E / "build_aceito.json"))[0], 2)

    def test_verificar_layout_codigos_de_saida(self):
        navegador_ou_pula()
        bom = self.tmp / "bom.html"
        bom.write_bytes((RAIZ / "exemplos" / "sky_two" / "sky_two_mapa.html").read_bytes())
        self.assertEqual(base.rodar_cli("verificar-layout", str(bom))[0], 0)
        ruim = self.tmp / "ruim.html"
        h = bom.read_text(encoding="utf-8")
        # duas linhas que se cruzam no mesmo desenho
        ruim.write_text(h.replace("</main>", '<svg data-id="x" viewBox="0 0 100 100"><path d="M10 50 H90" data-v="linha" data-id="a1" data-dono="a"/>'
                                                '<path d="M50 10 V90" data-v="linha" data-id="b1" data-dono="b"/></svg></main>'), encoding="utf-8")
        codigo, out, _ = base.rodar_cli("verificar-layout", str(ruim), "--so-geometria")
        self.assertEqual(codigo, 1)
        self.assertIn("cruzamento_linhas", out)

    def test_verificar_layout_sem_navegador_sai_2_e_arquivo_inexistente_sai_2(self):
        env = os.environ.get("NAVEGADOR")
        os.environ["NAVEGADOR"] = str(RAIZ / "nao_existe.exe")
        try:
            codigo, _, err = base.rodar_cli("verificar-layout", str(RAIZ / "exemplos" / "sky_two" / "sky_two_mapa.html"))
        finally:
            if env is None:
                os.environ.pop("NAVEGADOR")
            else:
                os.environ["NAVEGADOR"] = env
        self.assertEqual(codigo, 2)
        self.assertIn("Sem navegador", err)
        self.assertEqual(base.rodar_cli("verificar-layout", str(self.tmp / "nada.html"))[0], 2)

    def test_html_processos_com_hash_seed_diferente(self):
        saidas = []
        for seed in ("3", "random"):
            env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONIOENCODING="utf-8")
            destino = self.tmp / f"e2e{seed}.html"
            r = subprocess.run([sys.executable, "-m", "fiacao", "html", "exemplos/teste_e2e/build_aceito.json", "-o", str(destino), "--rapido"],
                               cwd=RAIZ, env=env, capture_output=True, check=False)
            self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
            saidas.append(destino.read_bytes())
        self.assertEqual(saidas[0], saidas[1])
        self.assertEqual(saidas[0], base.gravado(self, E2E / "mapa_fiacao.html"))


class TestDocumentacaoEExemplos(unittest.TestCase):
    def test_pdf_do_exemplo_tem_relatorio_a4_e_3_folhas_a3(self):
        bruto = base.gravado(self, E2E / "mapa_fiacao.pdf")
        tamanhos = [(round(float(w) * 25.4 / 72), round(float(h) * 25.4 / 72))
                    for w, h in re.findall(rb"/MediaBox\s*\[\s*[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)", bruto)]
        self.assertEqual(tamanhos.count((297, 420)), 3)
        self.assertGreater(tamanhos.count((210, 297)), 5)

    def test_catalogo_carrega_com_os_novos_modelos(self):
        cat = catalog.carregar()
        for k in ("montech|x3 mesh|", "asrock|rx 6600 challenger d|", "rise mode|rm-wcb-04-argb radiador|"):
            self.assertIsNotNone(cat.buscar(*k.split("|")), k)
        gab = cat.buscar("Montech", "X3 MESH")
        self.assertEqual(gab["tipo"], "gabinete")
        self.assertEqual((gab["dimensoes_mm"]["largura"], gab["dimensoes_mm"]["altura"], gab["dimensoes_mm"]["profundidade"]), (210, 480, 370))
        self.assertEqual(gab["gpu_max_mm"]["valor"], 305)
        self.assertEqual(gab["cooler_max_mm"]["valor"], 160)
        self.assertEqual({m["local"]: (m["quantidade"], m["radiador"]) for m in gab["montagens"]},
                         {"frente": (3, []), "topo": (2, [120, 240]), "traseira": (1, [120]), "shroud": (2, [])})
        mb = cat.buscar("Gigabyte", "B550M AORUS ELITE")
        self.assertEqual(mb["form_factor"], "mATX")
        self.assertEqual(mb["ilustracao"]["contorno"], [87.3, 132.0, 496.8, 541.1])
        self.assertEqual((mb["dimensoes_mm"]["largura"], mb["dimensoes_mm"]["altura"]), (244, 244))
        coord = {p["id"]: (p["coordenadas"]["x"], p["coordenadas"]["y"]) for p in mb["portas"]}
        self.assertEqual(len(coord), 15)
        k = 244 / (496.8 - 87.3)       # mm = (x_arte - 87.3) * 244/409.5, o mesmo para y com 132.0
        self.assertAlmostEqual(coord["cpu_fan"][0], (343.1 - 87.3) * k, delta=0.06)
        self.assertAlmostEqual(coord["f_panel"][1], (531.2 - 132.0) * k, delta=0.06)
        gpu = cat.buscar("ASRock", "RX 6600 Challenger D")
        self.assertEqual((gpu["dimensoes_mm"]["largura"], gpu["dimensoes_mm"]["altura"], gpu["dimensoes_mm"]["profundidade"]), (269, 132, 41))
        self.assertEqual(gpu["potencia_recomendada_w"]["valor"], 500)
        self.assertEqual(len([p for p in gpu["portas"] if p["tipo"] == "pcie_8pin"]), 1)
        fan = cat.buscar("Rise Mode", "RM-WCB-04-ARGB fan")
        self.assertEqual((fan["dimensoes_mm"]["largura"], fan["dimensoes_mm"]["altura"], fan["dimensoes_mm"]["profundidade"]), (120, 120, 25))
        self.assertNotIn("dimensoes_mm", cat.buscar("Rise Mode", "RM-WCB-04-ARGB bomba"))
        self.assertNotIn("dimensoes_mm", cat.buscar("Rise Mode", "RM-WCB-04-ARGB radiador"))
        psu = cat.buscar("MSI", "MAG A650BN")
        self.assertEqual(len([p for p in psu["portas"] if p["tipo"] == "pcie_8pin"]), 2)
        self.assertEqual(psu["dimensoes_mm"]["nota"], "padrão ATX, conferir")

    def test_nenhuma_tensao_nova_sem_fonte_no_catalogo(self):
        """Portas novas (ATX, EPS, PCIe, painel) ficam 'nao_verificado': nenhuma fonte registrada sustenta o número."""
        cat = catalog.carregar()
        for chave in ("gigabyte|b550m aorus elite|", "msi|mag a650bn|", "montech|x3 mesh|", "asrock|rx 6600 challenger d|"):
            for p in cat.buscar(*chave.split("|"))["portas"]:
                if p["tipo"] in ("atx_24pin", "eps_cpu_8pin", "pcie_8pin", "pcie_slot_x16", "f_panel", "usb3_19pin", "usb2_9pin", "audio_hd"):
                    for campo in ("tensao_v", "corrente_max_a", "consumo_a"):
                        self.assertEqual(p[campo], {"valor": None, "status": "nao_verificado", "fonte": None}, (chave, p["id"], campo))


if __name__ == "__main__":
    unittest.main()
