import copy
import unittest

import base
from fiacao import schema_validate as sv


def erros(instancia, schema):
    return [str(e) for e in sv.validar(instancia, schema)]


class TestValidadorMinimo(unittest.TestCase):
    def test_schema_real_e_aceito_e_fixtures_validam(self):
        sv.Validador(base.SCHEMA)  # não levanta
        for nome in ("sky_two.json", "sobrecarga_led.json"):
            self.assertEqual(erros(base.carregar_fixture(nome), base.SCHEMA), [], nome)

    def test_palavra_chave_desconhecida_e_erro(self):
        with self.assertRaises(sv.SchemaNaoSuportado) as cm:
            sv.Validador({"type": "object", "maxProperties": 2})
        self.assertIn("maxProperties", str(cm.exception))

    def test_palavra_chave_desconhecida_aninhada_e_erro(self):
        with self.assertRaises(sv.SchemaNaoSuportado):
            sv.Validador({"type": "object", "properties": {"a": {"type": "string", "format": "date"}}})
        with self.assertRaises(sv.SchemaNaoSuportado):
            sv.Validador({"$defs": {"X": {"oneOf": []}}, "type": "object"})

    def test_ref_fora_de_defs_e_erro(self):
        with self.assertRaises(sv.SchemaNaoSuportado):
            sv.Validador({"$ref": "http://exemplo.invalid/x.json"})
        with self.assertRaises(sv.SchemaNaoSuportado):
            sv.Validador({"$ref": "#/$defs/Inexistente", "$defs": {}})

    def test_type_inclusive_lista_e_bool_nao_e_numero(self):
        s = {"type": ["number", "null"]}
        self.assertEqual(erros(None, s), [])
        self.assertEqual(erros(3, s), [])
        self.assertEqual(erros(3.5, s), [])
        self.assertEqual(len(erros(True, s)), 1)
        self.assertEqual(len(erros("x", s)), 1)
        self.assertIn("number ou null", erros("x", s)[0])

    def test_required_e_additional_properties_com_caminho(self):
        s = {"type": "object", "additionalProperties": False, "required": ["a"], "properties": {"a": {"type": "string"}}}
        e = erros({"b": 1}, s)
        self.assertIn("$.a: propriedade obrigatória ausente", e)
        self.assertTrue(any(x.startswith("$.b: propriedade não permitida") for x in e))

    def test_enum_const_pattern_minimum_minitems(self):
        self.assertEqual(len(erros("c", {"enum": ["a", "b"]})), 1)
        self.assertEqual(erros("a", {"enum": ["a", "b"]}), [])
        self.assertEqual(len(erros(1, {"const": True})), 1)  # 1 != true
        self.assertEqual(erros("1.0", {"const": "1.0"}), [])
        self.assertEqual(len(erros("Abc", {"pattern": "^[a-z]+$"})), 1)
        self.assertEqual(len(erros(-1, {"minimum": 0})), 1)
        self.assertEqual(erros(0, {"minimum": 0}), [])
        self.assertEqual(len(erros([], {"minItems": 1})), 1)

    def test_anyof_e_ref(self):
        s = {"$defs": {"N": {"type": "number"}}, "anyOf": [{"type": "null"}, {"$ref": "#/$defs/N"}]}
        self.assertEqual(erros(None, s), [])
        self.assertEqual(erros(2, s), [])
        e = erros("x", s)
        self.assertEqual(len(e), 1)
        self.assertIn("nenhuma alternativa", e[0])

    def test_caminho_json_nos_erros_do_build(self):
        b = copy.deepcopy(base.carregar_fixture("sky_two.json"))
        i = [c["id"] for c in b["components"]].index("ctrl")
        b["components"][i]["portas"][0]["papel"] = "ventoinha"
        del b["components"][i]["portas"][1]["tensao_v"]
        e = erros(b, base.SCHEMA)
        self.assertTrue(any(x.startswith(f"$.components[{i}].portas[0].papel: ") for x in e), e)
        self.assertTrue(any(x.startswith(f"$.components[{i}].portas[1].tensao_v: propriedade obrigatória") for x in e), e)

    def test_tipo_errado_no_item(self):
        b = base.build_base()
        b["components"][0]["portas"][0] = "texto"
        e = erros(b, base.SCHEMA)
        self.assertEqual(e, ["$.components[0].portas[0]: esperado tipo object, recebido string"])

    def test_valor_negativo_e_firmware_invalido(self):
        b = base.build_base()
        b["components"][0]["portas"][0]["tensao_v"]["valor"] = -12
        b["components"][0]["firmware"] = {"tipo": "outro", "versao": "1"}
        e = erros(b, base.SCHEMA)
        self.assertTrue(any(x.startswith("$.components[0].portas[0].tensao_v.valor: ") for x in e), e)
        self.assertTrue(any(x.startswith("$.components[0].firmware: ") and "alternativa" in x for x in e), e)

    def test_schema_version_const_e_data_pattern(self):
        b = base.build_base()
        b["schema_version"] = "2.0"
        b["build"]["data"] = "26/11/2026"
        e = erros(b, base.SCHEMA)
        self.assertTrue(any(x.startswith("$.schema_version: ") for x in e), e)
        self.assertTrue(any(x.startswith("$.build.data: ") for x in e), e)

    def test_components_vazio(self):
        b = base.build_base()
        b["components"] = []
        self.assertTrue(any(x.startswith("$.components: esperado ao menos 1") for x in erros(b, base.SCHEMA)))


class TestJsonschemaOpcional(unittest.TestCase):
    def test_concorda_com_jsonschema_se_instalado(self):
        try:
            import jsonschema  # noqa: F401
        except ImportError:
            self.skipTest("jsonschema não está instalado (opcional)")
        validador = jsonschema.Draft202012Validator(base.SCHEMA)
        for nome in ("sky_two.json", "sobrecarga_led.json"):
            self.assertEqual(list(validador.iter_errors(base.carregar_fixture(nome))), [], nome)
        ruim = base.build_base()
        ruim["components"][0]["portas"][0]["papel"] = "ventoinha"
        self.assertTrue(list(validador.iter_errors(ruim)))
        self.assertTrue(erros(ruim, base.SCHEMA))


if __name__ == "__main__":
    unittest.main()
