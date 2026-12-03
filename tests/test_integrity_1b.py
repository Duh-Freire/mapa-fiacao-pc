"""Fase 1b: integridade I8, I9, I10 (positivo e negativo) e o schema 1.1 no validador mínimo."""

import copy
import unittest

import base
from base import fonte
from fiacao import integrity, schema_validate


def problemas(build, regra=None):
    return [p for p in integrity.verificar(build) if regra is None or p.regra == regra]


CAMINHO_VALOR = "$.components[0].portas[0].tensao_v.fonte"


class TestI8LojaEFotoNaoSustentamNumero(unittest.TestCase):
    def test_referencia_loja_verificada_e_invalida(self):
        b = base.build_com_fonte(fonte("loja", "referencia_loja", url="https://example.invalid/loja"))
        ps = problemas(b, "I8")
        self.assertEqual([p.caminho for p in ps], [CAMINHO_VALOR])
        self.assertIn("loja", ps[0].mensagem)

    def test_foto_usuario_verificada_e_invalida(self):
        b = base.build_com_fonte(fonte("foto", "foto_usuario", arquivo="a.jpg", confianca="alta"))
        ps = problemas(b, "I8")
        self.assertEqual([p.caminho for p in ps], [CAMINHO_VALOR])
        self.assertIn("foto", ps[0].mensagem)
        self.assertEqual(problemas(b, "I10"), [])  # a fonte em si está completa

    def test_vale_para_corrente_e_consumo_tambem(self):
        b = base.build_com_fonte(fonte("loja", "referencia_loja"))
        b["components"][0]["portas"][0]["tensao_v"] = base.nv()
        b["components"][1]["portas"][0]["consumo_a"] = base.verificado(1, "loja")
        self.assertEqual([p.caminho for p in problemas(b, "I8")], ["$.components[1].portas[0].consumo_a.fonte"])

    def test_negativo_loja_e_foto_so_como_fonte_sem_valor_verificado(self):
        b = base.build_base()
        b["sources"] += [fonte("loja", "referencia_loja"), fonte("foto", "foto_usuario", arquivo="a.jpg", confianca="media")]
        self.assertEqual(problemas(b), [])
        base.checar_valido(self, b)

    def test_negativo_observacao_do_usuario_sustenta_numero(self):
        b = base.build_com_fonte(fonte("obs", "observacao_usuario"))
        self.assertEqual(problemas(b), [])


class TestI9PesquisaDoFabricante(unittest.TestCase):
    URL = "https://example.invalid/manual.pdf"

    def test_exige_url(self):
        b = base.build_base()
        b["sources"].append(fonte("pesq", "pesquisa_fabricante"))
        self.assertEqual([p.caminho for p in problemas(b, "I9")], ["$.sources[1].url"])
        b["sources"][1]["url"] = "  "
        self.assertEqual([p.caminho for p in problemas(b, "I9")], ["$.sources[1].url"])

    def test_verificado_exige_confirmacao_do_usuario(self):
        b = base.build_com_fonte(fonte("pesq", "pesquisa_fabricante", url=self.URL, pagina="3"))
        ps = problemas(b, "I9")
        self.assertEqual([p.caminho for p in ps], [CAMINHO_VALOR])
        self.assertIn("confirmado_por", ps[0].mensagem)

    def test_confirmado_por_sem_data_continua_invalido(self):
        b = base.build_com_fonte(fonte("pesq", "pesquisa_fabricante", url=self.URL, confirmado_por="usuario"))
        self.assertEqual([p.caminho for p in problemas(b, "I9")], [CAMINHO_VALOR])
        b["sources"][1]["confirmado_em"] = "2026-11-26"
        self.assertEqual(problemas(b, "I9"), [])

    def test_confirmado_pelo_usuario_e_valido(self):
        f = fonte("pesq", "pesquisa_fabricante", url=self.URL, pagina="3", confirmado_por="usuario", confirmado_em="2026-11-26")
        b = base.build_com_fonte(f)
        self.assertEqual(problemas(b), [])
        base.checar_valido(self, b)

    def test_negativo_pesquisa_nao_confirmada_sem_uso_em_valor_verificado_e_valida(self):
        b = base.build_base()
        b["sources"].append(fonte("pesq", "pesquisa_fabricante", url=self.URL, confirmado_por=None, confirmado_em=None))
        self.assertEqual(problemas(b), [])


class TestI10FotoDoUsuario(unittest.TestCase):
    def test_exige_arquivo_e_confianca(self):
        b = base.build_base()
        b["sources"].append(fonte("foto", "foto_usuario"))
        self.assertEqual([p.caminho for p in problemas(b, "I10")], ["$.sources[1].arquivo", "$.sources[1].confianca"])
        b["sources"][1].update(arquivo="a.jpg")
        self.assertEqual([p.caminho for p in problemas(b, "I10")], ["$.sources[1].confianca"])
        b["sources"][1].update(arquivo="", confianca="baixa")
        self.assertEqual([p.caminho for p in problemas(b, "I10")], ["$.sources[1].arquivo"])

    def test_completa_e_valida(self):
        b = base.build_base()
        b["sources"].append(fonte("foto", "foto_usuario", arquivo="a.jpg", confianca="alta"))
        self.assertEqual(problemas(b), [])
        base.checar_valido(self, b)

    def test_confianca_fora_da_lista_e_erro_de_schema(self):
        b = base.build_base()
        b["sources"].append(fonte("foto", "foto_usuario", arquivo="a.jpg", confianca="altissima"))
        erros = [str(e) for e in schema_validate.validar(b, base.SCHEMA)]
        self.assertTrue(any(e.startswith("$.sources[1].confianca") for e in erros), erros)


class TestSchema11NoValidadorMinimo(unittest.TestCase):
    def test_enum_com_null(self):
        s = {"enum": ["usuario", None]}
        self.assertEqual(schema_validate.validar(None, s), [])
        self.assertEqual(schema_validate.validar("usuario", s), [])
        self.assertEqual(len(schema_validate.validar("outro", s)), 1)
        self.assertEqual(len(schema_validate.validar(0, {"enum": [None]})), 1)  # 0 não é null

    def test_fixture_coleta_valida_no_schema_e_na_integridade(self):
        b = base.carregar_fixture("coleta_1b.json")
        self.assertEqual(b["schema_version"], "1.1")
        base.checar_valido(self, b)

    def test_fixture_coleta_exercita_os_recursos_novos(self):
        b = base.carregar_fixture("coleta_1b.json")
        tipos = {s["tipo"] for s in b["sources"]}
        self.assertTrue({"pesquisa_fabricante", "referencia_loja", "foto_usuario"} <= tipos)
        pesq = [s for s in b["sources"] if s["tipo"] == "pesquisa_fabricante"]
        self.assertTrue(any(s["confirmado_por"] == "usuario" for s in pesq))
        self.assertTrue(all(s["url"].startswith("https://example.invalid/") for s in pesq))
        self.assertTrue(all("fixture de teste" in s["descricao"] for s in b["sources"]))
        foto = next(s for s in b["sources"] if s["tipo"] == "foto_usuario")
        self.assertEqual((foto["arquivo"], foto["confianca"]), ("conector_fan_teste.jpg", "media"))
        placa = next(c for c in b["components"] if c["id"] == "placa")
        self.assertEqual(placa["firmware"]["versao"], "desconhecida")
        self.assertEqual(placa["revisao_candidatas"], ["A", "B"])
        self.assertEqual([r["status"] for r in b["bios_rules"]], ["conferir_no_primeiro_boot"])
        self.assertTrue(any("PUMP" in p["nome"] for p in placa["portas"]))

    def test_status_de_bios_novo_aceito_e_desconhecido_recusado(self):
        b = base.carregar_fixture("coleta_1b.json")
        b["bios_rules"][0]["status"] = "talvez"
        erros = [str(e) for e in schema_validate.validar(b, base.SCHEMA)]
        self.assertTrue(any(e.startswith("$.bios_rules[0].status") for e in erros), erros)

    def test_bloco_aceite_conforme_o_schema(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        self.assertEqual(schema_validate.validar(b, base.SCHEMA), [])
        ruim = copy.deepcopy(b)
        ruim["aceite"]["sha256"] = "XYZ"
        ruim["aceite"]["data_hora"] = "ontem"
        ruim["aceite"]["papel"] = "chefe"
        del ruim["aceite"]["texto_termo"]
        erros = [str(e) for e in schema_validate.validar(ruim, base.SCHEMA)]
        for caminho in ("$.aceite.sha256", "$.aceite.data_hora", "$.aceite.papel", "$.aceite.texto_termo"):
            self.assertTrue(any(e.startswith(caminho) for e in erros), f"{caminho}: {erros}")


if __name__ == "__main__":
    unittest.main()
