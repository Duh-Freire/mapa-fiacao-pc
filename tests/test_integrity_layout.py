"""Schema 1.2 e integridade I11 a I13 (medidas com fonte, coordenadas em mm da placa, montagem aprovada), o catálogo com
os campos de layout e as diretivas `montagem`, `opcao` e `fan` do formato de texto."""
import copy
import tempfile
import unittest
from pathlib import Path

import base
from base import ref
from fiacao import catalog, integrity, schema_validate, text_pipeline
from fiacao.util import dumps_estavel

import test_rules_layout as T


def problemas(b):
    return [str(p) for p in integrity.verificar(b)]


def tem(b, regra, trecho=""):
    return [p for p in problemas(b) if p.startswith(f"[{regra}]") and trecho in p]


def erros_schema(b):
    return [str(e) for e in schema_validate.validar(b, base.SCHEMA)]


class TestSchema12(unittest.TestCase):
    def test_build_do_layout_valida_e_aceita_as_tres_versoes(self):
        b = T.build_layout()
        self.assertEqual(erros_schema(b), [])
        self.assertEqual(problemas(b), [])
        for v in ("1.0", "1.1", "1.2"):
            b["schema_version"] = v
            self.assertEqual(erros_schema(b), [])
        b["schema_version"] = "1.3"
        self.assertTrue(erros_schema(b))

    def test_campos_do_layout_so_com_o_formato_certo(self):
        casos = [
            (lambda c: c.update(form_factor="E-ATX"), "form_factor"),
            (lambda c: c.update(iluminacao="rgb"), "iluminacao"),
            (lambda c: c.update(dimensoes_mm={"largura": 1, "altura": 2}), "fonte"),                 # medida sem fonte
            (lambda c: c.update(dimensoes_mm={"largura": -1, "altura": 2, "fonte": "med"}), "largura"),
            (lambda c: c.update(montagens=[{"id": "x", "local": "fundo", "fonte": "med"}]), "local"),
            (lambda c: c.update(gpu_max_mm={"valor": 300}), "fonte"),
            (lambda c: c.update(ilustracao={"arquivo": "catalog/arte/x.svg", "contorno": [1, 2, 3], "fonte": "med"}), "contorno"),
        ]
        for mexer, trecho in casos:
            b = T.build_layout()
            mexer(T.comp(b, "gab"))
            erros = erros_schema(b)
            self.assertTrue(any(trecho in e for e in erros), (trecho, erros))

    def test_tipos_novos_de_componente_e_de_porta(self):
        b = T.build_layout()
        self.assertEqual({c["tipo"] for c in b["components"]} >= {"gabinete", "placa_video"}, True)
        enum = base.SCHEMA["$defs"]["Component"]["properties"]["tipo"]["enum"]
        for t in ("gabinete", "placa_video", "radiador"):
            self.assertIn(t, enum)
        enum_p = base.SCHEMA["$defs"]["Port"]["properties"]["tipo"]["enum"]
        for t in ("atx_24pin", "eps_cpu_8pin", "atx12v_4pin", "pcie_8pin", "pcie_6pin", "pcie_slot_x16", "f_panel", "usb3_19pin", "usb2_9pin", "audio_hd"):
            self.assertIn(t, enum_p)

    def test_coordenadas_e_guia_na_porta(self):
        b = T.build_layout()
        p = T.comp(b, "gpu")["portas"][0]
        p["coordenadas"] = {"x": 10, "y": 20, "referencia": "centro"}
        p["guia"] = {"texto": "Encaixa de um jeito só.", "fonte": "med"}
        self.assertEqual(erros_schema(b), [])
        self.assertEqual(problemas(b), [])
        p["guia"] = {"fonte": "med"}
        self.assertTrue(any("texto" in e for e in erros_schema(b)))


class TestI11FontesDasMedidas(unittest.TestCase):
    def test_fonte_inexistente(self):
        b = T.build_layout()
        T.comp(b, "gab")["dimensoes_mm"]["fonte"] = "nao-existe"
        self.assertTrue(tem(b, "I11", "dimensoes_mm.fonte"))
        b = T.build_layout()
        T.comp(b, "psu")["potencia_w"]["fonte"] = "nao-existe"
        self.assertTrue(tem(b, "I11", "potencia_w.fonte"))
        b = T.build_layout()
        T.comp(b, "gab")["montagens"][0]["fonte"] = "nao-existe"
        self.assertTrue(tem(b, "I11", "montagens[0].fonte"))

    def test_loja_e_foto_nunca_sustentam_medida(self):
        for tipo, extra in (("referencia_loja", {}), ("foto_usuario", {"arquivo": "f.jpg", "confianca": "alta"})):
            b = T.build_layout()
            b["sources"].append(base.fonte("loja", tipo, **extra))
            T.comp(b, "gab")["gpu_max_mm"]["fonte"] = "loja"
            self.assertTrue(tem(b, "I11", "nunca sustenta uma medida"), tipo)

    def test_pesquisa_do_fabricante_so_com_confirmacao_do_usuario(self):
        b = T.build_layout()
        b["sources"].append(base.fonte("pesq", "pesquisa_fabricante", url="https://x.invalid/a", pagina="1"))
        T.comp(b, "gab")["gpu_max_mm"]["fonte"] = "pesq"
        self.assertTrue(tem(b, "I11", "confirmado_por"))
        b["sources"][-1].update(confirmado_por="usuario", confirmado_em="2026-11-27")
        self.assertEqual(tem(b, "I11"), [])

    def test_pagina_do_fabricante_e_padrao_de_mercado_sustentam(self):
        b = T.build_layout()
        b["sources"].append(base.fonte("pag", "pagina_fabricante", url="https://x.invalid/p"))
        T.comp(b, "gab")["gpu_max_mm"]["fonte"] = "pag"
        self.assertEqual(problemas(b), [])

    def test_ilustracao_e_guia_citam_fonte_que_existe(self):
        b = T.build_layout()
        T.comp(b, "gpu")["ilustracao"] = {"arquivo": "catalog/arte/x.svg", "contorno": [0, 0, 10, 10], "fonte": "nao-existe"}
        self.assertTrue(tem(b, "I11", "ilustracao.fonte"))
        b = T.build_layout()
        T.comp(b, "gpu")["portas"][0]["guia"] = {"texto": "t", "fonte": "nao-existe"}
        self.assertTrue(tem(b, "I11", "guia.fonte"))

    def test_fan_com_tamanho_exige_fonte_existente(self):
        b = T.build_layout()
        b["montagem"]["fans"][0].update(tamanho_mm=140)
        self.assertTrue(tem(b, "I13", "tamanho_mm exige fonte"))
        b["montagem"]["fans"][0]["fonte"] = "nao-existe"
        self.assertTrue(tem(b, "I11", "montagem.fans[0].fonte"))
        b["montagem"]["fans"][0]["fonte"] = "med"
        self.assertEqual(problemas(b), [])


class TestI12Medidas(unittest.TestCase):
    def test_medida_deve_ser_maior_que_zero(self):
        b = T.build_layout()
        T.comp(b, "gab")["dimensoes_mm"]["altura"] = 0
        self.assertTrue(tem(b, "I12", "dimensoes_mm.altura"))
        b = T.build_layout()
        T.comp(b, "gab")["gpu_max_mm"]["valor"] = 0
        self.assertTrue(tem(b, "I12", "gpu_max_mm"))
        b = T.build_layout()
        T.comp(b, "gab")["montagens"][0]["tamanhos_fan"] = [0]
        self.assertTrue(tem(b, "I12", "tamanhos_fan"))

    def test_tamanho_do_fan_confere_com_a_largura(self):
        b = T.build_layout()
        T.comp(b, "rf1")["tamanho_mm"] = 140
        self.assertTrue(tem(b, "I12", "difere de dimensoes_mm.largura"))
        b = T.build_layout()
        del T.comp(b, "rf1")["dimensoes_mm"]
        self.assertTrue(tem(b, "I12", "exige dimensoes_mm"))

    def test_montagens_com_ids_repetidos(self):
        b = T.build_layout()
        T.comp(b, "gab")["montagens"][1]["id"] = "topo"
        self.assertTrue(tem(b, "I12", "ids de montagem repetidos"))

    def test_coordenadas_dentro_da_placa(self):
        b = T.build_layout()
        gpu = T.comp(b, "gpu")
        gpu["portas"][0]["coordenadas"] = {"x": 270, "y": 10}      # a placa de vídeo tem 269 mm
        self.assertTrue(tem(b, "I12", "fora da placa"))
        gpu["portas"][0]["coordenadas"] = {"x": 269, "y": 132}
        self.assertEqual(tem(b, "I12"), [])
        gpu["portas"][0]["coordenadas"] = {"x": -1, "y": 10}
        self.assertTrue(tem(b, "I12", "fora da placa"))

    def test_contorno_e_escala_da_ilustracao(self):
        b = T.build_layout()
        gpu = T.comp(b, "gpu")
        gpu["ilustracao"] = {"arquivo": "catalog/arte/x.svg", "contorno": [10, 10, 5, 50], "fonte": "med"}
        self.assertTrue(tem(b, "I12", "contorno"))
        gpu["ilustracao"]["contorno"] = [0, 0, 10, 10]
        del gpu["dimensoes_mm"]
        self.assertTrue(tem(b, "I12", "exige dimensoes_mm"))

    def test_ponto_de_referencia_e_painel_frontal(self):
        b = T.build_layout()
        T.comp(b, "gab")["pontos_ref"] = {"socket_cpu": {"x": -3, "y": 1}}
        self.assertTrue(tem(b, "I12", "pontos_ref.socket_cpu"))
        b = T.build_layout()
        T.comp(b, "gab")["painel_frontal"] = {"portas": ["nao_existe"], "fonte": "med"}
        self.assertTrue(tem(b, "I12", "nao_existe"))


class TestI13Montagem(unittest.TestCase):
    def test_radiador_em_montagem_que_o_gabinete_nao_tem(self):
        b = T.build_layout()
        b["montagem"]["radiador"]["montagem"] = "fundo"
        self.assertTrue(tem(b, "I13", "radiador.montagem"))

    def test_opcao_aprovada_tem_de_estar_entre_as_avaliadas(self):
        b = T.build_layout()
        b["montagem"]["radiador"]["opcoes_avaliadas"] = [{"montagem": "frente", "titulo": "B", "situacao": "nao_consta_na_ficha"}]
        self.assertTrue(tem(b, "I13", "opção aprovada"))
        b["montagem"]["radiador"]["opcoes_avaliadas"].append({"montagem": "topo", "titulo": "A", "situacao": "recomendada"})
        self.assertEqual(problemas(b), [])
        b["montagem"]["radiador"]["opcoes_avaliadas"][0]["montagem"] = "fundo"
        self.assertTrue(tem(b, "I13", "opcoes_avaliadas[0].montagem"))

    def test_fan_referencias(self):
        b = T.build_layout()
        b["montagem"]["fans"][0]["componente"] = "fantasma"
        self.assertTrue(tem(b, "I13", "fantasma"))
        b = T.build_layout()
        b["montagem"]["fans"][0]["montagem"] = "fundo"
        self.assertTrue(tem(b, "I13", "fundo"))
        b = T.build_layout()
        b["montagem"]["fans"][1]["id"] = "m1"
        self.assertTrue(tem(b, "I13", "id de fan repetido"))
        b = T.build_layout()
        b["montagem"]["radiador"]["componente"] = "fantasma"
        self.assertTrue(tem(b, "I13", "radiador.componente"))

    def test_fan_instalado_exige_sentido_mas_o_retirado_nao(self):
        b = T.build_layout()
        del b["montagem"]["fans"][0]["sentido"]
        self.assertTrue(tem(b, "I13", "exige sentido"))
        b["montagem"]["fans"][0]["retirado"] = True
        self.assertEqual(problemas(b), [])

    def test_so_um_gabinete(self):
        b = T.build_layout()
        outro = copy.deepcopy(T.comp(b, "gab"))
        outro["id"] = "gab2"
        b["components"].append(outro)
        self.assertTrue(tem(b, "I13", "mais de um gabinete"))

    def test_sem_gabinete_no_build_a_montagem_nao_tem_onde_apontar(self):
        b = T.build_layout()
        b["components"] = [c for c in b["components"] if c["id"] != "gab"]
        self.assertTrue(tem(b, "I13", "radiador.montagem"))


class TestCatalogoComLayout(unittest.TestCase):
    def entrada(self, **extra):
        e = {"marca": "Acme", "modelo": "Caixa", "revisao": None, "tipo": "gabinete", "nome": "Caixa", "portas": [],
             "sources": [base.fonte("med", "padrao_industria")]}
        e.update(extra)
        return e

    def test_entrada_com_layout_valido(self):
        e = self.entrada(dimensoes_mm={"largura": 1, "altura": 2, "profundidade": 3, "fonte": "med"}, nome_curto="x")
        self.assertEqual(len(catalog.montar_catalogo([("a.json", e)])), 1)

    def test_medida_sem_fonte_no_arquivo_e_erro(self):
        e = self.entrada(dimensoes_mm={"largura": 1, "altura": 2, "fonte": "outra"})
        with self.assertRaises(catalog.ErroCatalogo) as cm:
            catalog.montar_catalogo([("a.json", e)])
        self.assertIn("'outra'", str(cm.exception))

    def test_campo_de_layout_com_tipo_errado_e_erro(self):
        with self.assertRaises(catalog.ErroCatalogo) as cm:
            catalog.montar_catalogo([("a.json", self.entrada(form_factor="XL-ATX"))])
        self.assertIn("form_factor", str(cm.exception))

    def test_catalogo_do_repositorio_cita_so_fontes_dos_proprios_arquivos(self):
        cat = catalog.carregar()
        for chave in cat.chaves():
            e = cat.buscar(*chave.split("|"))
            ids = {s["id"] for s in e["sources"]}
            self.assertLessEqual(set(catalog.fontes_do_layout(e)), ids, chave)


class TestTextoDeMontagem(unittest.TestCase):
    CAB = 'build t "T" 2026-11-27\n'

    def montar(self, extra):
        return base.montar_texto(self.CAB + extra)

    def test_build_sem_layout_continua_1_0_e_sem_bloco_montagem(self):
        b = self.montar("componente mb = MSI | B560M PRO-E | rev=null\n")
        self.assertEqual(b["schema_version"], "1.0")
        self.assertNotIn("montagem", b)
        self.assertNotIn("dimensoes_mm", b["components"][0])

    def test_so_o_layout_copia_os_dados_novos_do_catalogo(self):
        sem = self.montar("componente r = Rise Mode | RM-WCB-04-ARGB fan | rev=null\n")
        self.assertNotIn("dimensoes_mm", sem["components"][0])
        self.assertEqual([s["id"] for s in sem["sources"]], ["argb-3pin-5v", "intel-4pin-pwm", "obs-mapa-sky-two"])   # sem a fonte da medida
        com = self.montar("componente g = Montech | X3 MESH | rev=null\ncomponente r = Rise Mode | RM-WCB-04-ARGB fan | rev=null\n")
        self.assertEqual(com["schema_version"], "1.2")
        self.assertEqual(next(c for c in com["components"] if c["id"] == "r")["dimensoes_mm"]["profundidade"], 25)
        self.assertIn("risemode-site", {s["id"] for s in com["sources"]})
        base.checar_valido(self, com)

    def test_diretivas_montagem_opcao_e_fan(self):
        b = self.montar(
            "componente gab = Montech | X3 MESH | rev=null | nome_curto=caixa\n"
            "componente x = Montech | X3 MESH (chicote de fans) | rev=null\n"
            "montagem radiador = topo | aprovado_por=Ana | aprovado_em=2026-11-27\n"
            'opcao topo | titulo="A. Topo" | situacao=recomendada | resumo="r" | ponto="p1" | ponto="p2" | fonte=montech-x3-mesh-ficha | nota_fonte="n"\n'
            'opcao frente | titulo="B. Frente" | situacao=nao_consta_na_ficha\n'
            "fan f1 = x | rotulo=F1 | montagem=frente | sentido=entrada | tamanho=140 | fonte=montech-x3-mesh-ficha\n"
            "fan f2 = x | rotulo=F2 | montagem=topo | tamanho=120.5 | fonte=montech-x3-mesh-ficha | retirado | no_radiador\n"
        )
        base.checar_valido(self, b)
        rad = b["montagem"]["radiador"]
        self.assertEqual((rad["montagem"], rad["aprovado_por"], rad["aprovado_em"]), ("topo", "Ana", "2026-11-27"))
        self.assertEqual([o["montagem"] for o in rad["opcoes_avaliadas"]], ["topo", "frente"])
        self.assertEqual(rad["opcoes_avaliadas"][0]["pontos"], ["p1", "p2"])
        f1, f2 = b["montagem"]["fans"]
        self.assertEqual((f1["id"], f1["tamanho_mm"], f1["sentido"]), ("f1", 140, "entrada"))
        self.assertEqual((f2["tamanho_mm"], f2["retirado"], f2["no_radiador"]), (120.5, True, True))
        self.assertEqual(next(c for c in b["components"] if c["id"] == "gab")["nome_curto"], "caixa")

    def test_erros_do_texto(self):
        casos = [
            ("montagem radiador | aprovado_por=A | aprovado_em=2026-11-27\n", "esperado: montagem radiador"),
            ("montagem radiador = topo | aprovado_por=A\n", "faltam aprovado_em"),
            ("montagem radiador = topo | aprovado_por=A | aprovado_em=2026-11-27\nmontagem radiador = frente | aprovado_por=A | aprovado_em=2026-11-27\n", "repetida"),
            ("opcao topo | titulo=A | situacao=recomendada\n", "falta: montagem radiador"),
            ("montagem radiador = topo | aprovado_por=A | aprovado_em=2026-11-27\nopcao topo | titulo=A\n", "faltam situacao"),
            ("fan f1 = x | rotulo=F1\n", "fan sem montagem"),
            ("fan f1 = x | montagem=topo | tamanho=grande\n", "tamanho inválido"),
            ("fan f1 = x | montagem=topo | cor=azul\n", "campo inválido em fan"),
            ("fan = x | montagem=topo\n", "esperado: fan ID"),
        ]
        for texto, trecho in casos:
            with self.assertRaises(text_pipeline.ErroEntrada) as cm:
                self.montar(texto)
            self.assertTrue(any(trecho in e for e in cm.exception.erros), (texto, cm.exception.erros))

    def test_nome_curto_do_texto_vale_mesmo_sem_layout(self):
        b = self.montar("componente mb = MSI | B560M PRO-E | rev=null | nome_curto=placa\n")
        self.assertEqual(b["components"][0]["nome_curto"], "placa")
        self.assertEqual(b["schema_version"], "1.0")

    def test_catalogar_nao_grava_rotulo_curto_e_grava_medidas_com_fonte(self):
        from fiacao import catalogar
        b = T.build_layout()
        gpu = T.comp(b, "gpu")
        gpu["nome_curto"] = "rótulo do build"
        entrada = catalogar.entrada_de_componente(b, gpu)
        self.assertNotIn("nome_curto", entrada)
        self.assertEqual(entrada["dimensoes_mm"]["fonte"], "med")
        self.assertEqual([s["id"] for s in entrada["sources"]], ["med"])
        self.assertEqual(entrada["potencia_recomendada_w"], {"valor": 500, "fonte": "med"})
        # componente sem porta mas com layout (radiador) pode ser catalogado
        rad = componente = T.comp(b, "rf1")
        rad["portas"] = []
        self.assertEqual(catalogar.entrada_de_componente(b, rad)["dimensoes_mm"]["largura"], 120)

    def test_aceite_mantem_a_versao_1_2(self):
        from fiacao import aceite
        b = T.build_layout()
        self.assertEqual(aceite.criar(b, "Ana", "usuario_final", "2026-11-27T12:00:00-03:00")["schema_version"], "1.2")
        outro = base.build_base()
        self.assertEqual(aceite.criar(outro, "Ana", "usuario_final", "2026-11-27T12:00:00-03:00")["schema_version"], "1.1")


if __name__ == "__main__":
    unittest.main()
