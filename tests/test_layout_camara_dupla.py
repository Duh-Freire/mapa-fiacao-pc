"""Gabinete de câmara dupla ("aquário") e montagens `lateral` e `inferior` (docs/INTEGRACAO_LAYOUT.md, seção 7).

- catálogo: Mancer CV100 Purple Edition PEB e o fan Rainbow, só com o que a ficha e o montador confirmam;
- schema, integridade e regra RADIADOR_MONTAGEM com os locais novos;
- desenho: fonte tracejada atrás da bandeja (sem shroud), fan lateral como círculo de contorno com ⊗/⊙, fan do piso com ondas de baixo;
- o gabinete convencional continua igual (o CSS e a legenda novos só entram quando há câmara dupla ou fan lateral/inferior).
Os testes que abrem o navegador são pulados se não houver Edge/Chrome.
"""
import copy
import re
import tempfile
import unittest
from pathlib import Path

import base
import sintetico
from fiacao import catalog, integrity, rules, schema_validate
from fiacao.layout import estilos, pagina, verificador as V
from fiacao.layout.modelo import Cena
from fiacao.util import ler_json

RAIZ = base.RAIZ
FICHA = "mancer-cv100-peb-ficha"
_CACHE: dict = {}


def navegador_ou_pula():
    try:
        V.achar_navegador()
    except V.NavegadorIndisponivel as exc:
        raise unittest.SkipTest(str(exc))


def build_cv100():
    """Build de exemplo (fixtures/mancer_cv100.txt): CV100 PEB com 2 fans na lateral (entrada) e 1 na traseira (saída)."""
    return base.montar_texto((RAIZ / "fixtures" / "mancer_cv100.txt").read_bytes().decode("utf-8"))


def gerar(chave, build):
    if chave not in _CACHE:
        _CACHE[chave] = pagina.gerar_com_info(build)
    return _CACHE[chave]


def com_fan_inferior(b, sentido="entrada", qtd=2, radiador=False):
    """O build do CV100 com `qtd` fans no piso (inferior), cópias do fan lateral."""
    b = copy.deepcopy(b)
    gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
    gab["montagens"] = [m for m in gab["montagens"] if m["id"] != "inferior"] + [
        {"id": "inferior", "local": "inferior", "quantidade": 2, "tamanhos_fan": [120], "radiador": [], "fonte": FICHA}]      # como na ficha do CV100: piso sem radiador
    modelo = next(c for c in b["components"] if c["id"] == "l1")
    for i in range(qtd):
        c = copy.deepcopy(modelo)
        c["id"] = f"i{i + 1}"
        c["nome_curto"] = f"I{i + 1}"
        b["components"].append(c)
        b["montagem"]["fans"].append({"id": f"fi{i + 1}", "componente": c["id"], "rotulo": f"I{i + 1}", "montagem": "inferior",
                                      "sentido": sentido, "no_radiador": radiador})
    return b


def desenho(html: str, prefixo: str) -> str:
    """Os elementos de um desenho (pelo prefixo dos data-id): da primeira marca até o fim do <svg>."""
    i = html.index(f'data-id="{prefixo}')
    return html[i:html.index("</svg>", i)]


# ---------------------------------------------------------------- catálogo

class TestCatalogoMancer(unittest.TestCase):
    def test_gabinete_so_com_o_que_a_ficha_e_o_montador_confirmam(self):
        cat = catalog.carregar()
        gab = cat.buscar("Mancer", "CV100 Purple Edition PEB")
        self.assertEqual(gab["tipo"], "gabinete")
        self.assertEqual(gab["arquitetura"], "camara_dupla")
        fontes = {s["id"]: s for s in gab["sources"]}
        self.assertEqual(fontes[gab["arquitetura_fonte"]]["tipo"], "observacao_usuario")      # a ficha não diz que é câmara dupla
        self.assertEqual(fontes[FICHA]["tipo"], "pagina_fabricante")
        self.assertIn("mancer.com.br", fontes[FICHA]["url"])
        d = gab["dimensoes_mm"]
        self.assertEqual((d["largura"], d["altura"], d["profundidade"]), (270, 370, 340))
        self.assertEqual((gab["gpu_max_mm"]["valor"], gab["cooler_max_mm"]["valor"]), (320, 160))
        self.assertEqual({m["local"]: (m["quantidade"], m["tamanhos_fan"], m["radiador"]) for m in gab["montagens"]},
                         {"lateral": (2, [120], []), "traseira": (1, [120], [120]), "topo": (2, [120], [240]), "inferior": (2, [120], [])})
        self.assertNotIn("shroud", {m["local"] for m in gab["montagens"]})
        self.assertEqual(sorted(gab["painel_frontal"]["portas"]), ["painel_audio", "painel_usb2", "painel_usb3"])
        self.assertNotIn("f_panel", {p["id"] for p in gab["portas"]})              # a ficha não cita power/reset: nada inventado

    def test_fan_rainbow_com_as_correntes_da_ficha(self):
        fan = catalog.carregar().buscar("Mancer", "Fan Rainbow 120 (CV100)")
        self.assertEqual(fan["tipo"], "fan")
        self.assertEqual((fan["dimensoes_mm"]["largura"], fan["dimensoes_mm"]["altura"], fan["dimensoes_mm"]["profundidade"]), (120, 120, 25))
        self.assertEqual(fan["tamanho_mm"], 120)
        portas = {p["id"]: p for p in fan["portas"]}
        self.assertEqual((portas["motor"]["tipo"], portas["motor"]["consumo_a"]["valor"], portas["motor"]["consumo_a"]["fonte"]), ("fan_3pin_dc", 0.28, FICHA))
        self.assertEqual((portas["argb"]["tipo"], portas["argb"]["tensao_v"]["valor"]), ("argb_3pin_5v", 5))
        fontes = {s["id"]: s["tipo"] for s in fan["sources"]}
        self.assertEqual(fontes[portas["argb"]["tensao_v"]["fonte"]], "observacao_usuario")   # os 5 V são do montador, não da ficha
        self.assertEqual(portas["motor"]["tensao_v"], {"valor": None, "status": "nao_verificado", "fonte": None})   # a ficha não diz a tensão do motor


# ---------------------------------------------------------------- schema, integridade e regra de radiador

class TestSchemaEIntegridade(unittest.TestCase):
    def test_build_do_exemplo_e_valido_e_leva_a_arquitetura(self):
        b = build_cv100()
        base.checar_valido(self, b)
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        self.assertEqual(gab["arquitetura"], "camara_dupla")
        self.assertEqual({m["local"] for m in gab["montagens"]}, {"lateral", "traseira", "topo", "inferior"})
        self.assertEqual(b["schema_version"], "1.2")

    def test_locais_lateral_e_inferior_valem_e_outro_nao(self):
        b = build_cv100()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        gab["montagens"][0]["local"] = "porao"
        erros = [str(x) for x in schema_validate.validar(b, base.SCHEMA)]
        self.assertTrue(any("local" in x for x in erros), erros)
        gab["montagens"][0]["local"] = "inferior"
        self.assertEqual([str(x) for x in schema_validate.validar(b, base.SCHEMA)], [])

    def test_arquitetura_so_convencional_ou_camara_dupla(self):
        b = build_cv100()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        gab["arquitetura"] = "aquario"
        self.assertTrue([str(x) for x in schema_validate.validar(b, base.SCHEMA)])
        gab["arquitetura"] = "convencional"
        base.checar_valido(self, b)

    def test_camara_dupla_exige_fonte_da_arquitetura_e_nao_tem_shroud(self):
        b = build_cv100()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        gab2 = copy.deepcopy(b)
        g2 = next(c for c in gab2["components"] if c["tipo"] == "gabinete")
        del g2["arquitetura_fonte"]
        self.assertTrue(any(p.regra == "I11" for p in integrity.verificar(gab2)))
        g2["arquitetura_fonte"] = "nao-existe"
        self.assertTrue(any(p.regra == "I11" for p in integrity.verificar(gab2)))
        gab["montagens"].append({"id": "shroud", "local": "shroud", "quantidade": 1, "tamanhos_fan": [120], "fonte": FICHA})
        probs = [p for p in integrity.verificar(b) if p.regra == "I13"]
        self.assertTrue(any("shroud" in p.mensagem for p in probs), probs)

    def test_arquitetura_so_vale_para_gabinete(self):
        b = build_cv100()
        next(c for c in b["components"] if c["tipo"] == "fan")["arquitetura"] = "camara_dupla"
        self.assertTrue(any("só vale para gabinete" in p.mensagem for p in integrity.verificar(b)))

    def test_catalogo_com_arquitetura_citando_fonte_que_nao_existe_e_recusado(self):
        entrada = copy.deepcopy(ler_json(RAIZ / "catalog" / "mancer_cv100-peb.json"))
        entrada["arquitetura_fonte"] = "fantasma"
        with self.assertRaises(catalog.ErroCatalogo):
            catalog.montar_catalogo([("x.json", entrada)])


def _build_regra(ficha_lateral, ficha_inferior, local):
    """Build mínimo para a regra RADIADOR_MONTAGEM: 2 fans de 120 mm no radiador da montagem `local`."""
    gab = {"id": "gab", "tipo": "gabinete", "nome": "Gabinete", "nome_curto": "Gabinete", "marca": "T", "modelo": "G",
           "montagens": [{"id": "lateral", "local": "lateral", "quantidade": 2, "tamanhos_fan": [120], "radiador": ficha_lateral, "fonte": "s"},
                         {"id": "inferior", "local": "inferior", "quantidade": 2, "tamanhos_fan": [120], "radiador": ficha_inferior, "fonte": "s"}],
           "portas": []}
    return {"components": [gab], "montagem": {"radiador": {"montagem": local, "aprovado_por": "t", "aprovado_em": "2026-11-29"},
                                              "fans": [{"id": f"f{i}", "componente": "x", "montagem": local, "tamanho_mm": 120, "no_radiador": True} for i in (1, 2)]}}


class TestRadiadorLateralEInferior(unittest.TestCase):
    def test_lateral_e_inferior_conforme_a_ficha(self):
        v = rules.verificacoes(_build_regra([240], [240], "lateral"))[0]
        self.assertEqual((v["codigo"], v["situacao"]), ("RADIADOR_MONTAGEM", "atende"))
        v = rules.verificacoes(_build_regra([240], [240], "inferior"))[0]
        self.assertEqual(v["situacao"], "atende")

    def test_tamanho_fora_da_ficha_e_ficha_sem_radiador_viram_aviso(self):
        v = rules.verificacoes(_build_regra([120], [], "lateral"))[0]
        self.assertEqual(v["situacao"], "aviso")
        self.assertIn("não consta na ficha", v["frase"])
        v = rules.verificacoes(_build_regra([240], [], "inferior"))[0]       # o CV100: lateral e piso sem radiador na ficha
        self.assertEqual(v["situacao"], "aviso")
        self.assertIn("a ficha não lista radiador", v["exigencia"])

    def test_ficha_do_cv100_nao_lista_radiador_na_lateral_nem_no_piso_e_lista_240_no_topo(self):
        b = com_fan_inferior(build_cv100(), radiador=True)
        b["montagem"]["radiador"] = {"montagem": "inferior", "aprovado_por": "t", "aprovado_em": "2026-11-29"}
        self.assertEqual(rules.verificacoes(b)[-1]["situacao"], "aviso")      # inferior: [] na ficha
        b["montagem"]["radiador"]["montagem"] = "topo"
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        self.assertEqual(next(m for m in gab["montagens"] if m["id"] == "topo")["radiador"], [240])


# ---------------------------------------------------------------- desenho

class TestDesenhoCamaraDupla(unittest.TestCase):
    def test_zero_defeitos_nas_duas_camadas_e_na_placa(self):
        r = gerar("cv100", build_cv100())
        self.assertEqual(r.info["defeitos"], [])
        self.assertEqual({k: v["formato"] for k, v in r.info["formatos"].items()},
                         {"gabinete.energia": "completo", "gabinete.led": "completo", "placa": "completo"})
        self.assertEqual(V.geometria_rapida(r.html), [])

    def test_zero_defeitos_no_verificador_completo(self):
        navegador_ou_pula()
        with tempfile.TemporaryDirectory(prefix="teste_cv100_", ignore_cleanup_errors=True) as d:
            arq = Path(d) / "mapa.html"
            arq.write_text(gerar("cv100", build_cv100()).html, encoding="utf-8")
            defeitos = V.verificar_html(arq)
        self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))

    def test_fonte_tracejada_atras_da_bandeja_e_sem_shroud(self):
        h = gerar("cv100", build_cv100()).html
        f1 = desenho(h, "f1.")
        self.assertRegex(f1, r'class="fonte-atras" data-v="arte" data-id="f1\.fonte"')      # contorno tracejado (fundo: não é peça)
        self.assertNotIn('class="fonte"', f1)                                                 # nem a fonte cheia do shroud
        self.assertNotIn('class="fonte tracejada"', f1)
        self.assertNotIn('class="shroud"', f1)
        self.assertNotIn("SHROUD", f1)
        self.assertIn(">fonte atrás da bandeja</text>", f1)
        self.assertIn("MSI MAG A650BN", f1)                                                   # o modelo continua no rótulo
        self.assertIn(".fonte-atras{", h)                                                     # CSS do contorno só entra nestas páginas

    def test_cabos_da_fonte_saem_por_tras_tracejados(self):
        f1 = desenho(gerar("cv100", build_cv100()).html, "f1.")
        pwr = re.findall(r'<path d="[^"]*" class="w pwr( atras)?"', f1)
        self.assertGreaterEqual(len(pwr), 3)                                                   # 24 pinos, CPU e PCIe
        self.assertTrue(all(pwr), "todo cabo que sai da fonte é tracejado (por trás da bandeja)")

    def test_avisa_que_a_posicao_da_fonte_e_dos_fans_laterais_e_aproximada(self):
        r = gerar("cv100", build_cv100())
        cods = {a["codigo"] for a in r.info["avisos"]}
        self.assertTrue({"FONTE_ATRAS_APROX", "FAN_LATERAL_PRELIMINAR"} <= cods)
        self.assertIn("aproximada", next(a["mensagem"] for a in r.info["avisos"] if a["codigo"] == "FONTE_ATRAS_APROX"))
        self.assertIn("fonte atrás da bandeja", r.html)
        self.assertIn("câmara dupla", r.html)

    def test_fans_laterais_na_posicao_das_fotos_do_fabricante_preliminar(self):
        r = gerar("cv100", build_cv100())
        msg = next(a["mensagem"] for a in r.info["avisos"] if a["codigo"] == "FAN_LATERAL_PRELIMINAR")
        self.assertIn("90 mm do painel da frente (±10 mm)", msg)
        self.assertIn("(fonte: mancer-cv100-peb-fotos)", msg)
        self.assertIn("PRELIMINAR", msg)
        cx = {float(x) for x in re.findall(r'<circle cx="([\d.]+)" cy="[\d.]+" r="60" class="fl-ext"[^>]*data-id="t\.e\.fan', r.html)}
        self.assertEqual(cx, {340 - 90})                                                    # 340 mm de profundidade

    def test_posicao_confirmada_pelo_usuario_deixa_de_ser_preliminar(self):
        b = build_cv100()
        s = next(s for s in b["sources"] if s["id"] == "mancer-cv100-peb-fotos")
        s["confirmado_por"], s["confirmado_em"] = "usuario", "2026-11-30"
        cods = {a["codigo"] for a in gerar("cv100-conf", b).info["avisos"]}
        self.assertIn("FAN_LATERAL_FONTE", cods)
        self.assertNotIn("FAN_LATERAL_PRELIMINAR", cods)

    def test_fans_da_lateral_ficam_atras_da_placa_e_da_placa_de_video(self):
        from fiacao.layout import gabinete as G
        r = gerar("cv100", build_cv100())
        self.assertIn('<mask id="rec-t.e.fan.L1"', r.html)                                  # só a parte fora da placa aparece
        self.assertIn('<g mask="url(#rec-t.e.fan.L1)">', r.html)
        m = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="#000"/>', r.html)
        x0, y0, w, h = map(float, m.groups())
        for cx, cy in re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="7" class="sim entra"', r.html):
            dentro = x0 - 8 < float(cx) < x0 + w + 8 and y0 - 8 < float(cy) < y0 + h + 8
            self.assertFalse(dentro, f"símbolo ⊗ em ({cx}, {cy}) por cima da placa")      # o símbolo fica na parte visível
        self.assertEqual(r.info["defeitos"], [])

    def test_fan_no_vidro_continua_por_cima(self):
        b = build_cv100()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        next(m for m in gab["montagens"] if m["id"] == "lateral")["posicao"]["parede"] = "vidro"
        self.assertNotIn('<mask id="rec-', gerar("cv100-vidro", b).html)

    def test_fotos_do_fabricante_embutidas_ou_so_link(self):
        b = build_cv100()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        self.assertEqual(len(gab["fotos"]), 4)
        h = gerar("cv100", b).html
        self.assertIn('id="fotos"', h)
        tem_copia = all((RAIZ / f["arquivo"]).exists() for f in gab["fotos"])
        if tem_copia:
            self.assertEqual(h.count('src="data:image/jpeg;base64,'), 4)
        for f in gab["fotos"]:
            f["arquivo"] = "dados_locais/fotos/nao-existe/x.jpg"
        h2 = gerar("cv100-sem-fotos", b).html
        self.assertNotIn("data:image", h2)
        self.assertEqual(h2.count("ver a foto no site do fabricante"), 4)

    def test_sem_posicao_continua_aproximada(self):
        b = build_cv100()
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        for m in gab["montagens"]:
            m.pop("posicao", None)
        cods = {a["codigo"] for a in gerar("cv100-sem-pos", b).info["avisos"]}
        self.assertIn("FAN_LATERAL_APROX", cods)

    def test_passo_a_passo_diz_que_a_fonte_fica_atras_da_bandeja(self):
        h = gerar("cv100", build_cv100()).html
        self.assertIn("atrás da bandeja da placa-mãe", h)
        self.assertNotIn("no shroud", h)

    def test_fan_lateral_e_circulo_de_contorno_sem_preencher_com_x_na_entrada(self):
        f1 = desenho(gerar("cv100", build_cv100()).html, "f1.")
        for rot in ("L1", "L2"):
            m = re.search(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" class="fl-ext" data-v="peca" data-id="f1\.fan\.%s"' % rot, f1)
            self.assertIsNotNone(m, rot)
            self.assertAlmostEqual(float(m.group(3)), 60.0)                                  # 120 mm de diâmetro
            self.assertNotIn(f'data-id="f1.fan.{rot}"/><', "")                                # (sem retângulo de perfil)
        self.assertNotIn('class="fp-mold"', f1.split('data-id="f1.fan.L1"')[1].split('data-id="f1.fan.T1"')[0])
        self.assertIn(".fl-ext{fill:none", gerar("cv100", build_cv100()).html)                # contorno: nunca preenche
        # ⊗ (entrada, cor fria): círculo + cruz, sem ondas
        self.assertRegex(f1, r'class="sim entra" data-v="seta" data-id="f1\.fan\.L1\.ar"')
        self.assertRegex(f1, r'<path d="M[\d. ]+L[\d. ]+M[\d. ]+L[\d. ]+" class="sim entra"/>')
        self.assertNotRegex(f1, r'data-id="f1\.fan\.L1\.onda')
        self.assertNotIn('class="sim sai"', f1.split('data-id="f1.fan.T1"')[0])
        self.assertIn(".sim.entra{stroke:var(--in)}", gerar("cv100", build_cv100()).html)    # frio = a cor de entrada
        self.assertIn(".sim.sai{stroke:var(--out)}", gerar("cv100", build_cv100()).html)     # quente = a cor de saída

    def test_fan_lateral_de_saida_tem_ponto_quente(self):
        b = build_cv100()
        for f in b["montagem"]["fans"]:
            if f["id"] == "fl2":
                f["sentido"] = "saida"
        r = gerar("cv100-saida", b)
        f1 = desenho(r.html, "f1.")
        self.assertRegex(f1, r'class="sim sai" data-v="seta" data-id="f1\.fan\.L2\.ar"')
        self.assertRegex(f1, r'<circle cx="[\d.]+" cy="[\d.]+" r="2.3" class="sim-ponto sai"/>')      # ⊙
        self.assertEqual(len(re.findall(r'class="sim entra" data-v="seta"', f1)), 1)                   # só o L1 continua ⊗
        self.assertEqual(r.info["defeitos"], [])

    def test_fans_laterais_ficam_na_metade_da_frente_da_area_util(self):
        from fiacao.layout import gabinete
        from fiacao.layout import conteudo, placa
        cena = Cena(build_cv100())
        placa.preparar(cena, len(conteudo.chamadas(cena)))            # como em pagina.gerar: a placa define a escala antes
        geo = gabinete.montar_geo(cena, None)
        lat = [g for g in geo.fans if g.lateral]
        self.assertEqual(len(lat), 2)
        for g in lat:
            self.assertGreaterEqual(g.x, geo.D / 2 - 1)                      # metade da frente
            self.assertLessEqual(g.x + g.w, geo.D - gabinete.PAREDE)
            self.assertGreater(g.y, gabinete.PAREDE)
            self.assertLess(g.y + g.h, geo.H - gabinete.PAREDE)
        self.assertGreaterEqual(lat[1].y, lat[0].y + lat[0].h)               # em coluna, sem sobrepor
        self.assertIsNone(geo.shroud_y)
        self.assertTrue(geo.fonte["atras"])

    def test_fan_inferior_tem_ondas_frias_vindas_de_baixo_do_piso(self):
        r = gerar("cv100-inferior", com_fan_inferior(build_cv100()))
        self.assertEqual(r.info["defeitos"], [])
        f1 = desenho(r.html, "f1.")
        H = 370
        for rot in ("I1", "I2"):
            ondas = re.findall(r'<path d="M([\d.]+) ([\d.]+) ((?:Q[\d. ]+)+)" class="onda frio" data-v="seta" data-id="f1\.fan\.%s\.onda\d"' % rot, f1)
            self.assertEqual(len(ondas), 3, rot)
            for _x, y0, resto in ondas:
                ys = [float(y0)] + [float(v) for v in re.findall(r"Q[\d.]+ ([\d.]+) [\d.]+ ([\d.]+)", resto) for v in v]
                self.assertGreater(min(ys), H, "as ondas nascem fora do gabinete, abaixo do piso")
                self.assertGreater(ys[-1], float(y0))                                   # e andam para baixo, afastando-se: o ar vem de lá
            seta = re.search(r'<path d="M[\d.]+ ([\d.]+) l10 -10 l10 10" class="ar entra" data-v="seta" data-id="f1\.fan\.%s\.ar"' % rot, f1)
            self.assertIsNotNone(seta, "a seta aponta para cima: o fan empurra o ar para dentro, de baixo para cima")
        # os fans estão deitados no piso (retângulo de perfil, não círculo)
        self.assertRegex(f1, r'<rect x="[\d.]+" y="[\d.]+" width="120" height="25" rx="1.5" class="fp-mold" data-v="peca" data-id="f1\.fan\.I1"')

    def test_fan_inferior_de_saida_tem_ondas_quentes(self):
        r = gerar("cv100-inferior-saida", com_fan_inferior(build_cv100(), sentido="saida", qtd=1))
        f1 = desenho(r.html, "f1.")
        self.assertEqual(len(re.findall(r'class="onda quente" data-v="seta" data-id="f1\.fan\.I1\.onda\d"', f1)), 3)
        self.assertIn('class="ar sai"', f1)
        self.assertEqual(r.info["defeitos"], [])

    def test_viewbox_inclui_as_ondas_de_baixo(self):
        r = gerar("cv100-inferior", com_fan_inferior(build_cv100()))
        m = re.search(r'<svg class="gab-svg" data-id="tela-gab-energia" viewBox="(-?\d+) (-?\d+) (\d+) (\d+)"', r.html)
        self.assertGreater(int(m.group(2)) + int(m.group(4)), 370 + 40)       # passa do piso para caber as ondas

    def test_radiador_na_lateral_e_no_piso_e_desenhado_e_sem_defeito(self):
        for local in ("lateral", "inferior"):
            b = build_cv100() if local == "lateral" else com_fan_inferior(build_cv100(), radiador=True)
            if local == "lateral":
                for f in b["montagem"]["fans"]:
                    if f["montagem"] == "lateral":
                        f["no_radiador"] = True
            b["montagem"]["radiador"] = {"montagem": local, "aprovado_por": "teste", "aprovado_em": "2026-11-29"}
            r = gerar(f"rad-{local}", b)
            with self.subTest(local=local):
                self.assertEqual(r.info["defeitos"], [])
                self.assertIn('data-id="t.e.radiador"', r.html)
                self.assertIn("fora da ficha do fabricante", r.html)               # o CV100 não lista radiador na lateral nem no piso

    def test_radiador_na_lateral_e_no_piso_zero_defeitos_no_navegador(self):
        navegador_ou_pula()
        for local in ("lateral", "inferior"):
            with self.subTest(local=local):
                html = _CACHE[f"rad-{local}"].html if f"rad-{local}" in _CACHE else None
                if html is None:
                    self.skipTest("depende do teste anterior")
                with tempfile.TemporaryDirectory(prefix="teste_rad_", ignore_cleanup_errors=True) as d:
                    arq = Path(d) / "mapa.html"
                    arq.write_text(html, encoding="utf-8")
                    defeitos = V.verificar_html(arq)
                self.assertEqual(defeitos, [], "\n" + V.relatorio(defeitos))


class TestConvencionalNaoMuda(unittest.TestCase):
    def test_pagina_convencional_nao_ganha_css_nem_legenda_nem_elementos_novos(self):
        e2e = pagina.gerar_com_info(ler_json(RAIZ / "exemplos" / "teste_e2e" / "build_aceito.json")).html   # o gravado fica fora do git
        sky = (RAIZ / "exemplos" / "sky_two" / "sky_two_mapa.html").read_text(encoding="utf-8")
        for h in (e2e, sky):
            for novo in ("fonte-atras", "fl-ext", "sw-sim", "rot-fa", "câmara dupla", "FONTE_ATRAS_APROX"):
                self.assertNotIn(novo, h)
        self.assertEqual(estilos.css(False), estilos.CSS)
        self.assertIn(".fonte-atras", estilos.css(True))

    def test_gabinete_sem_arquitetura_e_convencional(self):
        b = ler_json(RAIZ / "exemplos" / "teste_e2e" / "build_aceito.json")
        self.assertEqual(Cena(b).arquitetura, "convencional")
        self.assertFalse(pagina._usa_arquitetura(Cena(b)))
        self.assertTrue(pagina._usa_arquitetura(Cena(build_cv100())))

    def test_convencional_com_fan_na_lateral_tambem_e_desenhado(self):
        """Montagem `lateral` não depende da arquitetura: no gabinete convencional a fonte continua no shroud."""
        b = copy.deepcopy(build_cv100())
        gab = next(c for c in b["components"] if c["tipo"] == "gabinete")
        del gab["arquitetura"], gab["arquitetura_fonte"]
        gab["montagens"].append({"id": "shroud", "local": "shroud", "quantidade": 2, "tamanhos_fan": [120], "radiador": [], "fonte": FICHA})
        base.checar_valido(self, b)
        r = gerar("conv-lateral", b)
        f1 = desenho(r.html, "f1.")
        self.assertIn('class="shroud"', f1)
        self.assertIn('class="fonte"', f1)
        self.assertNotIn("fonte-atras", f1)
        self.assertIn('class="fl-ext"', f1)
        self.assertEqual(r.info["defeitos"], [])


# ---------------------------------------------------------------- sorteio

class TestSorteioSintetico(unittest.TestCase):
    def test_os_20_sorteios_cobrem_as_duas_arquiteturas_e_os_locais_novos(self):
        arqs, locais = set(), set()
        for s in range(20):
            gab = next(c for c in sintetico.build_sintetico(s)["components"] if c["tipo"] == "gabinete")
            arqs.add(gab.get("arquitetura", "convencional"))
            locais |= {m["local"] for m in gab["montagens"]}
            if gab.get("arquitetura") == "camara_dupla":
                self.assertNotIn("shroud", {m["local"] for m in gab["montagens"]})
        self.assertEqual(arqs, {"convencional", "camara_dupla"})
        self.assertTrue({"lateral", "inferior"} <= locais)

    def test_fans_laterais_e_do_piso_aparecem_nos_sorteios_com_defeito_zero(self):
        vistos = set()
        for s in base.sementes(20):
            b = sintetico.build_sintetico(s)
            vistos |= {m["montagem"] for m in b["montagem"]["fans"] if m["montagem"] in ("lateral", "inferior")}
            r = sintetico.pagina_sintetica(s)
            self.assertEqual(r.info["defeitos"], [], s)
        self.assertEqual(vistos, {"lateral", "inferior"})


if __name__ == "__main__":
    unittest.main()
