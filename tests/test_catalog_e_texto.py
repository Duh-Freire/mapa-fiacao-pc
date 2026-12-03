"""Catálogo (procedência dos dados) e pipeline de texto."""

import json
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import catalog, text_pipeline

PERMITIDAS_TENSAO = {
    "intel-4pin-pwm": ("padrao_industria", 12),
    "argb-3pin-5v": ("padrao_industria", 5),
    "obs-seta-5v-controladora": ("observacao_usuario", 5),
}


# Modelos da Fase 1 (mapa Sky Two): sem corrente verificada, só as 3 tensões acima.
LEGADO = (
    "msi|b560m pro-e|",
    "montech|gypcb-22065b-1|",
    "rise mode|rm-wcb-04-argb bomba|",
    "rise mode|rm-wcb-04-argb fan|",
    "montech|fan de gabinete genérico|",
    "gamemax|gp 750|",
    "montech|botão led do gabinete|",
)
# Peças gravadas por `catalogar` a partir de exemplos/teste_e2e/build_aceito.json (confirmadas e assinadas pelo usuário).
CONFIRMADOS = (
    "gigabyte|b550m aorus elite|",
    "msi|mag a650bn|",
    "montech|x3 mesh (chicote de fans)|",
)
# Peças do layout em escala (schema 1.2): gabinete, placa de vídeo e radiador; medidas sempre com fonte.
NOVOS = (
    "asrock|rx 6600 challenger d|",
    "montech|x3 mesh|",
    "rise mode|rm-wcb-04-argb radiador|",
    "mancer|cv100 purple edition peb|",          # câmara dupla (2ª simulação)
    "mancer|fan rainbow 120 (cv100)|",
    "asus|tuf gaming b550m-plus|",               # estilo numerado do extrator (manual E17265)
    "corsair|cx650 cp-9020278|",
    "gigabyte|rx 7600 gaming oc 8g|",
    "deepcool|ak400|",                           # air cooler de torre (cooler_ar)
    # simulação com PC real (30/11/2026): fontes oficiais da Rise Mode; o legado rm-wcb-04-argb fica intacto
    "rise mode|water cooler black 240mm argb rm-wcb-04-argb fan|",
    "rise mode|water cooler black 240mm argb rm-wcb-04-argb bomba|",
    "rise mode|water cooler black 240mm argb rm-wcb-04-argb radiador|",
    "rise mode|magneto pro black argb rm-mapro-argb-b fan|",
    "rise mode|galaxy glass m mini black rm-ga-ggmn-fb|",   # câmara dupla, vagas lidas na foto oficial
    "msi|a520m-a pro|",                          # linhas guia sem seta (manual MSI); CPU de 4 pinos
    "asus|tuf gaming b650m-e wifi|",             # AM5; CPU 8 + 4 pinos (o de 4 é opcional)
    "msi|b550m pro-vdh wifi|",                   # SYS_FAN em modo DC de fábrica
    "msi|b550m-a pro|",                          # mesmo manual e desenho da A520M-A PRO
    "gigabyte|b650m gaming wifi|",
    "gigabyte|a520m ds3h v2|",                   # rev. 1.1 (manual 1101); manual sem corrente de fan
    "gigabyte|h610m k ddr4|",                    # LGA 1700; desenho sem setas (vizinho + medição)
    "asrock|b450m-hdv r4.0|",                    # medida à mão: rótulos do desenho são contorno, sem texto
    "asus|tuf gaming a520m-plus|",               # manual sem corrente de fan
    "msi|pro b760m-a wifi|",                     # LGA 1700; CPU 8 + 4 pinos
    # fontes e coolers (01/12/2026): páginas oficiais dos fabricantes
    "corsair|cx750 cp-9020279|",
    "gigabyte|gp-p650g pg5|",
    "msi|mag a600dn|",
    "msi|mag a850gl pcie5|",
    "xpg|core reactor ii 850|",
    "rise mode|elektra 650w black rm-psu-elk-650-b|",
    "rise mode|zeus 500w rm-psu-01-wt-500|",
    "rise mode|g800 black argb rm-acg8-argb-b|",
    "rise mode|storm 8 black rm-acst-b|",
    "rise mode|water cooler all black 360mm rm-wc-ab-360 bomba|",
    "rise mode|water cooler all black 360mm rm-wc-ab-360 fan|",
    "rise mode|water cooler all black 360mm rm-wc-ab-360 radiador|",
    "msi|mag coreliquid a12 bomba|",
    "msi|mag coreliquid a12 fan|",
    "msi|mag coreliquid a12 240 radiador|",
    "msi|mag coreliquid a12 360 radiador|",
    "cooler master|hyper 212 spectrum v3|",
    "gigabyte|gaming 360 bomba|",
    "gigabyte|gaming 360 fan|",
    "gigabyte|gaming 360 ice bomba|",
    "gigabyte|gaming 360 ice fan|",
    "gigabyte|gaming 360 ice radiador|",
    "gigabyte|gaming 360 radiador|",
    "husky|freezy bomba|",
    "husky|freezy fan|",
    "husky|freezy hwt100 radiador|",
    "husky|freezy hwt200 radiador|",
    "husky|freezy hwt300 radiador|",
    # gabinetes e placas de vídeo (02/12/2026)
    "acegeek|stratus mesh|",
    "asrock|rx 7600 challenger 8gb oc|",
    "asrock|rx 7600 challenger pro 8gb oc|",
    "asrock|rx 9060 xt challenger 16gb oc|",
    "gigabyte|rtx 3060 gaming oc 12g|",
    "husky|alpha rx 580 8gb hvg580|",
    "husky|dome 10 hgn10pt|",
    "inno3d|rtx 5060 twin x2|",
    "kalkan|asgard klk00040|",
    "kalkan|midgard klk00039|",
    "kalkan|midgard lite klk00090|",
    "msi|rtx 5060 8g ventus 2x oc|",
    "pcyes|rtx 3050 6gb pvpcr30506gb2f|",
    "redragon|wideload lite ca-604b|",
    "redragon|wideload pro ca-604b-pro|",
)
FONTES_PROIBIDAS_NO_CATALOGO = ("referencia_loja", "foto_usuario", "teste_sintetico")


class TestCatalogo(unittest.TestCase):
    def setUp(self):
        self.cat = catalog.carregar()
        self.legado = [k for k in self.cat.chaves() if k in LEGADO]

    def test_modelos_da_fase_1_mais_os_confirmados(self):
        chaves = self.cat.chaves()
        self.assertEqual(len(chaves), len(LEGADO) + len(CONFIRMADOS) + len(NOVOS))
        for k in LEGADO + CONFIRMADOS + NOVOS:
            self.assertIn(k, chaves)

    def test_pecas_confirmadas_so_com_fonte_do_proprio_arquivo_e_confirmada(self):
        """Peça nova no catálogo: todo Valor verificado tem fonte no arquivo; pesquisa_fabricante só confirmada."""
        for k in CONFIRMADOS:
            e = self.cat.buscar(*k.split("|"))
            fontes = {s["id"]: s for s in e["sources"]}
            citadas = set()
            for p in e["portas"]:
                for campo in ("tensao_v", "corrente_max_a", "consumo_a"):
                    v = p[campo]
                    if v["status"] == "nao_verificado":
                        self.assertEqual((v["valor"], v["fonte"]), (None, None), (k, p["id"], campo))
                        continue
                    self.assertIn(v["fonte"], fontes, (k, p["id"], campo))
                    citadas.add(v["fonte"])
            citadas |= set(catalog.fontes_do_layout(e))             # medidas, ilustração, montagens e guias também citam fonte
            self.assertEqual(citadas, set(fontes), k)  # só as fontes usadas
            for f in fontes.values():
                self.assertNotIn(f["tipo"], FONTES_PROIBIDAS_NO_CATALOGO)
                if f["tipo"] == "pesquisa_fabricante":
                    self.assertEqual(f["confirmado_por"], "usuario")
                    self.assertTrue(f["confirmado_em"] and f["url"])

    def test_loja_no_catalogo_so_como_origem_de_foto(self):
        """Fonte de loja nunca sustenta número; no catálogo ela só pode ser a origem de uma foto de vista."""
        for k in self.cat.chaves():
            e = self.cat.buscar(*k.split("|"))
            lojas = {s["id"] for s in e["sources"] if s["tipo"] == "referencia_loja"}
            if not lojas:
                continue
            citadas_fora_de_foto = set(catalog.fontes_do_layout({kk: vv for kk, vv in e.items() if kk != "fotos"}))
            for p in e["portas"]:
                citadas_fora_de_foto |= {p[c]["fonte"] for c in ("tensao_v", "corrente_max_a", "consumo_a")}
            self.assertFalse(lojas & citadas_fora_de_foto, k)
            self.assertTrue(lojas <= {f["fonte"] for f in e.get("fotos") or []}, k)

    def test_chave_normalizada(self):
        self.assertEqual(catalog.chave("  MSI ", "B560M   PRO-E", None), "msi|b560m pro-e|")
        self.assertIsNotNone(self.cat.buscar("msi", "b560m  pro-e", None))
        self.assertIsNone(self.cat.buscar("MSI", "B560M PRO-E", "1.0"))  # revisão faz parte da chave

    def test_nenhuma_corrente_e_verificada(self):
        """Regra de procedência: toda corrente (limite e consumo) é null / nao_verificado."""
        for k in self.legado:
            e = self.cat.buscar(*k.split("|"))
            for p in e["portas"]:
                for campo in ("corrente_max_a", "consumo_a"):
                    self.assertEqual(p[campo], {"valor": None, "status": "nao_verificado", "fonte": None}, (k, p["id"], campo))

    def test_tensoes_so_as_do_design_com_fonte_real(self):
        usadas = set()
        for k in self.legado:
            e = self.cat.buscar(*k.split("|"))
            fontes = {s["id"]: s for s in e["sources"]}
            for p in e["portas"]:
                t = p["tensao_v"]
                if t["status"] == "nao_verificado":
                    self.assertEqual((t["valor"], t["fonte"]), (None, None))
                    continue
                self.assertIn(t["fonte"], PERMITIDAS_TENSAO, (k, p["id"]))
                tipo, valor = PERMITIDAS_TENSAO[t["fonte"]]
                self.assertEqual(t["valor"], valor)
                self.assertEqual(fontes[t["fonte"]]["tipo"], tipo)
                usadas.add(t["fonte"])
        self.assertEqual(usadas, set(PERMITIDAS_TENSAO))

    def test_fontes_sem_url_ou_pagina_inventadas(self):
        for k in self.legado:
            for s in self.cat.buscar(*k.split("|"))["sources"]:
                if s["id"] == "risemode-site":      # medida do fan (layout em escala): página do fabricante, sem página de manual
                    self.assertEqual((s["tipo"], s["url"], s["pagina"], s["data_acesso"]), ("pagina_fabricante", "https://www.risemode.com", None, "2026-11-27"))
                    continue
                self.assertIn(s["tipo"], ("padrao_industria", "observacao_usuario"))
                self.assertIsNone(s["url"])
                self.assertIsNone(s["pagina"])
                self.assertIn(s["data_acesso"], ("2026-11-22", "2026-11-26"))

    def test_cada_fonte_de_cada_arquivo_e_usada_ou_citada(self):
        # 12 V da spec Intel só em fan de 4 pinos (header ou plugue do motor); 5 V de plugue só em ARGB 3 pinos
        for k in self.cat.chaves():
            for p in self.cat.buscar(*k.split("|"))["portas"]:
                if p["tensao_v"]["fonte"] == "intel-4pin-pwm":
                    self.assertIn(p["papel"], ("header", "plugue"))
                    self.assertEqual(p["tipo"], "fan_4pin_pwm")
                if p["tensao_v"]["fonte"] == "argb-3pin-5v":
                    self.assertEqual(p["tipo"], "argb_3pin_5v")
                if p["tensao_v"]["fonte"] == "obs-seta-5v-controladora":
                    self.assertEqual((p["papel"], p["tipo"]), ("header", "argb_3pin_5v"))

    def test_portas_do_mapa(self):
        ctrl = self.cat.buscar("Montech", "GYPCB-22065B-1", None)
        ids = {p["id"] for p in ctrl["portas"]}
        self.assertEqual(
            ids,
            {f"out{n}" for n in range(1, 7)} | {f"fan{n}" for n in range(1, 7)}
            | {"fan_led_sw", "pwm_in", "power_in", "argb_in"},
        )
        fan1 = next(p for p in ctrl["portas"] if p["id"] == "fan1")
        self.assertTrue(fan1["obrigatorio_ocupado"])
        self.assertEqual(sum(1 for p in ctrl["portas"] if p.get("obrigatorio_ocupado")), 1)
        mb = self.cat.buscar("MSI", "B560M PRO-E", None)
        self.assertEqual({p["id"] for p in mb["portas"]}, {"cpu_fan1", "sys_fan1"})

    def test_chave_repetida_e_erro(self):
        with tempfile.TemporaryDirectory() as d:
            e = self.cat.buscar("MSI", "B560M PRO-E", None)
            for nome in ("a.json", "b.json"):
                Path(d, nome).write_text(json.dumps(e), encoding="utf-8")
            with self.assertRaises(catalog.ErroCatalogo) as cm:
                catalog.carregar(d)
            self.assertIn("repetida", str(cm.exception))

    def test_porta_invalida_no_catalogo_e_erro_com_caminho(self):
        with tempfile.TemporaryDirectory() as d:
            e = json.loads(json.dumps(self.cat.buscar("MSI", "B560M PRO-E", None)))
            e["portas"][0]["papel"] = "ventoinha"
            Path(d, "x.json").write_text(json.dumps(e), encoding="utf-8")
            with self.assertRaises(catalog.ErroCatalogo) as cm:
                catalog.carregar(d)
            self.assertIn("$.portas[0].papel", str(cm.exception))


class TestTextoParaBuild(unittest.TestCase):
    CAB = 'build t "Teste" 2026-11-26\n'

    def erros(self, texto):
        with self.assertRaises(text_pipeline.ErroEntrada) as cm:
            base.montar_texto(texto)
        return cm.exception.erros

    def test_formato_do_design(self):
        b = base.montar_texto(
            self.CAB
            + "componente mb = MSI | B560M PRO-E | rev=null | bios=2.D1\n"
            + "componente r1 = Rise Mode | RM-WCB-04-ARGB fan | rev=null\n"
            + "componente ctrl = Montech | GYPCB-22065B-1 | rev=null\n"
            + 'ligar r1.argb -> ctrl.out5 | cabo="ARGB 3 pinos" | feito\n'
            + 'ligar ctrl.argb_in -> - | cabo="ARGB IN" | intencionalmente_desconectado\n'
            + "cadeia ch-out5 = ctrl.out5 : r1\n"
            + "bios mb | versoes=2.D1 | menu=Hardware Monitor > SYS_FAN1 | config=Modo | valor=PWM | pendente\n"
        )
        base.checar_valido(self, b)
        mb = next(c for c in b["components"] if c["id"] == "mb")
        self.assertEqual(mb["firmware"], {"tipo": "bios", "versao": "2.D1"})
        self.assertEqual(mb["catalogo"], "encontrado")
        self.assertEqual(b["bios_rules"][0]["caminho_menu"], ["Hardware Monitor", "SYS_FAN1"])
        self.assertEqual(b["bios_rules"][0]["fonte"], None)
        self.assertEqual([c["destino"] for c in b["connections"]], [{"componente": "ctrl", "porta": "out5"}, None])
        self.assertEqual(b["chains"][0]["dispositivos"], ["r1"])

    def test_catalogo_traz_portas_e_fontes_usadas(self):
        b = base.montar_texto(self.CAB + "componente mb = MSI | B560M PRO-E | rev=null\n")
        self.assertEqual([p["id"] for p in b["components"][0]["portas"]], ["cpu_fan1", "sys_fan1"])
        self.assertEqual([s["id"] for s in b["sources"]], ["intel-4pin-pwm", "obs-mapa-sky-two"])

    def test_diretiva_fonte_do_texto(self):
        b = base.montar_texto(
            self.CAB
            + "fonte minha = observacao_usuario | descricao=\"Anotei na placa\" | data=2026-11-26\n"
            + "componente mb = MSI | B560M PRO-E | rev=null | bios=2.D1\n"
            + "bios mb | versoes=2.D1 | menu=A > B | config=C | valor=D | aplicado | fonte=minha | id=regra-x\n"
        )
        base.checar_valido(self, b)
        self.assertIn("minha", [s["id"] for s in b["sources"]])
        self.assertEqual(b["bios_rules"][0]["id"], "regra-x")

    def test_erros_de_sintaxe_trazem_numero_da_linha(self):
        e = self.erros(
            self.CAB
            + "componente mb = MSI\n"  # linha 2: falta modelo
            + "coisa nenhuma\n"  # linha 3
            + "ligar a.b -> c.d | cabo=x\n"  # linha 4: sem status
            + 'ligar a.b | cabo="x" | feito\n'  # linha 5
        )
        self.assertTrue(any(x.startswith("linha 2:") for x in e), e)
        self.assertTrue(any(x.startswith("linha 3:") and "desconhecida" in x for x in e), e)
        self.assertTrue(any(x.startswith("linha 4:") and "status" in x for x in e), e)
        self.assertTrue(any(x.startswith("linha 5:") for x in e), e)

    def test_falta_build(self):
        e = self.erros("componente mb = MSI | B560M PRO-E | rev=null\n")
        self.assertTrue(any("build" in x for x in e))

    def test_aspas_nao_fechadas(self):
        e = self.erros(self.CAB + 'ligar a.b -> c.d | cabo="x | feito\n')
        self.assertTrue(any(x.startswith("linha 2:") and "aspas" in x for x in e), e)

    def test_comentarios_e_linhas_em_branco(self):
        b = base.montar_texto("# oi\n\n" + self.CAB + "   # outro\n")
        self.assertEqual(b["build"]["id"], "t")

    def test_ids_automaticos_ordenados(self):
        linhas = "".join(f'ligar ctrl.argb_in -> - | cabo="c{i}" | intencionalmente_desconectado\n' for i in range(12))
        b = base.montar_texto(self.CAB + "componente ctrl = Montech | GYPCB-22065B-1 | rev=null\n" + linhas)
        ids = [c["id"] for c in b["connections"]]
        self.assertEqual(ids[0], "lig-001")
        self.assertEqual(ids, sorted(ids))
        self.assertEqual([c["cabo"] for c in b["connections"]], [f"c{i}" for i in range(12)])

    def test_ligacao_para_porta_inexistente_falha_na_integridade_nao_inventa_porta(self):
        texto = (
            self.CAB
            + "componente x = Marca Qualquer | Modelo Inexistente | rev=null\n"
            + "componente mb = MSI | B560M PRO-E | rev=null\n"
            + 'ligar x.motor -> mb.cpu_fan1 | cabo="c" | feito\n'
        )
        b = base.montar_texto(texto)
        self.assertEqual(b["components"][1]["portas"], [])
        probs = base.integrity.verificar(b)
        self.assertTrue(any(p.regra == "I2" and p.caminho == "$.connections[0].origem.porta" for p in probs), probs)

    def test_ordem_das_linhas_de_componente_nao_muda_o_resultado(self):
        a = "componente mb = MSI | B560M PRO-E | rev=null\ncomponente fonte = Gamemax | GP 750 | rev=null\n"
        b = "componente fonte = Gamemax | GP 750 | rev=null\ncomponente mb = MSI | B560M PRO-E | rev=null\n"
        self.assertEqual(base.montar_texto(self.CAB + a), base.montar_texto(self.CAB + b))


if __name__ == "__main__":
    unittest.main()
