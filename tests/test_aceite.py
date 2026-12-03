"""Fase 1b: hash do aceite, regra ACEITE e CLI `aceite`."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import base
from base import achar, alertas, rodar_cli
from fiacao import aceite, rules

SKY = str(base.FIXTURES / "sky_two.json")
SKY_ACEITO = str(base.FIXTURES / "sky_two_aceito.json")
COLETA = str(base.FIXTURES / "coleta_1b.json")
SOBRECARGA = str(base.FIXTURES / "sobrecarga_led.json")
DATA_HORA = "2026-11-26T10:00:00-03:00"


def receita_do_design(build):
    """O hash como o schema o descreve, escrito de forma independente do código."""
    sem = {k: v for k, v in build.items() if k != "aceite"}
    texto = json.dumps(sem, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def aceito(build=None, **kw):
    build = build if build is not None else base.carregar_fixture("sky_two.json")
    return aceite.criar(build, kw.get("responsavel", "Fulana"), kw.get("papel", "montador"), kw.get("data_hora", DATA_HORA),
                        kw.get("corrigidos"))


class TestHash(unittest.TestCase):
    def test_hash_da_fixture_e_o_da_receita(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        self.assertEqual(b["aceite"]["sha256"], receita_do_design(b))
        self.assertEqual(aceite.calcular_sha256(b), b["aceite"]["sha256"])

    def test_hash_estavel(self):
        b = base.carregar_fixture("sky_two.json")
        self.assertEqual(aceite.calcular_sha256(b), aceite.calcular_sha256(copy.deepcopy(b)))
        self.assertRegex(aceite.calcular_sha256(b), r"^[0-9a-f]{64}$")

    def test_hash_nao_depende_do_proprio_bloco_aceite(self):
        b = base.carregar_fixture("sky_two.json")
        h = aceite.calcular_sha256(b)
        b2 = aceito(b)
        self.assertEqual(aceite.calcular_sha256(b2), receita_do_design(aceite.sem_aceite(b2)))
        b2["aceite"]["responsavel"] = "Outra pessoa"
        self.assertEqual(aceite.calcular_sha256(b2), aceite.calcular_sha256(aceite.sem_aceite(b2)))
        self.assertNotEqual(h, aceite.calcular_sha256(b2))  # a versão 1.1 faz parte do hash

    def test_hash_nao_depende_da_ordem_das_chaves_nem_das_listas(self):
        b = aceito()
        embaralhado = json.loads(json.dumps(b, sort_keys=True))
        embaralhado["components"].reverse()
        embaralhado["connections"].reverse()
        for c in embaralhado["components"]:
            c["portas"].reverse()
        self.assertEqual(aceite.estado(embaralhado), aceite.ESTADO_VALIDO)

    def test_mudar_um_dado_muda_o_hash(self):
        b = aceito()
        h = b["aceite"]["sha256"]
        b["components"][0]["portas"][0]["tensao_v"]["valor"] = 99
        self.assertNotEqual(aceite.calcular_sha256(b), h)


class TestCriar(unittest.TestCase):
    def test_bloco_completo_e_valido(self):
        b = aceito(base.carregar_fixture("coleta_1b.json"), corrigidos=["obs-b", "obs-a", "obs-a"])
        base.checar_valido(self, b)
        a = b["aceite"]
        self.assertEqual(b["schema_version"], "1.1")
        self.assertEqual((a["responsavel"], a["papel"], a["data_hora"]), ("Fulana", "montador", DATA_HORA))
        self.assertEqual(a["itens_confirmados"], ["pesq-fan-teste", "pesq-placa-teste"])
        self.assertEqual(a["itens_corrigidos"], ["obs-a", "obs-b"])
        nv = a["itens_nao_verificados"]
        self.assertEqual(nv, sorted(nv))
        self.assertIn("placa.argb1.corrente_max_a", nv)
        self.assertNotIn("placa.cpu_fan1.tensao_v", nv)  # verificado
        self.assertEqual(a["texto_termo"], aceite.TEXTO_TERMO)

    def test_termo_tem_o_conteudo_pedido_e_nao_a_nota_de_advogado(self):
        t = aceite.TEXTO_TERMO.lower()
        for trecho in ("conferi", "manuais", "não verificados", "revisado antes de ligar o pc"):
            self.assertIn(trecho, t)
        self.assertNotIn("advogado", t)

    def test_nota_do_advogado_so_no_readme(self):
        readme = (base.RAIZ / "README.pt-BR.md").read_text(encoding="utf-8")
        self.assertIn("sem revisão de advogado inscrito na OAB", readme)
        self.assertIn("docs/legal/", readme)
        self.assertNotIn("advogado", aceite.TEXTO_TERMO.lower())

    def test_documentos_juridicos_em_dois_idiomas(self):
        pasta = base.RAIZ / "docs" / "legal"
        pares = [("TERMOS_DE_USO.md", "TERMS_OF_USE.md"),
                 ("AVISO_DE_SEGURANCA_E_RESPONSABILIDADE.md", "SAFETY_AND_LIABILITY_NOTICE.md"),
                 ("POLITICA_DE_PRIVACIDADE.md", "PRIVACY_POLICY.md"),
                 ("TERMO_DE_CONTRIBUICAO.md", "CONTRIBUTION_TERMS.md"),
                 ("AVISO_DE_MARCAS_E_DIREITOS.md", "TRADEMARK_AND_COPYRIGHT_NOTICE.md"),
                 ("TERMO_DE_CONFERENCIA.md", "SIGN_OFF_STATEMENT.md")]
        indice = (pasta / "README.md").read_text(encoding="utf-8")
        for pt, en in pares:
            tpt = (pasta / pt).read_text(encoding="utf-8")
            ten = (pasta / en).read_text(encoding="utf-8")
            self.assertRegex(tpt, r"Versão 1\.\d+, vigente", pt)
            self.assertRegex(ten, r"Version 1\.\d+, effective", en)
            self.assertIn("sem revisão de advogado", tpt, pt)
            self.assertIn("without review by a lawyer", ten, en)
            self.assertIn(pt, indice)
            self.assertIn(en, indice)
        # o termo gravado no aceite aponta para o documento que explica o que ele vale
        self.assertIn("docs/legal/TERMO_DE_CONFERENCIA.md", aceite.TEXTO_TERMO)

    def test_papel_invalido(self):
        with self.assertRaises(ValueError):
            aceite.criar(base.carregar_fixture("sky_two.json"), "x", "chefe", DATA_HORA)

    def test_reaceitar_substitui_o_bloco_anterior(self):
        b = aceito()
        b["components"][0]["nome"] = "Mudou"
        self.assertEqual(aceite.estado(b), aceite.ESTADO_ALTERADO)
        novo = aceite.criar(b, "Outra", "usuario_final", DATA_HORA)
        self.assertEqual(aceite.estado(novo), aceite.ESTADO_VALIDO)
        self.assertEqual(novo["aceite"]["responsavel"], "Outra")


class TestRegraAceite(unittest.TestCase):
    def test_sem_aceite_e_aviso(self):
        a = achar(alertas(base.carregar_fixture("sky_two.json")), "ACEITE")
        self.assertEqual([x["severidade"] for x in a], ["AVISO"])
        self.assertIn("mapa ainda não conferido pelo responsável", a[0]["mensagem"])

    def test_com_aceite_valido_sem_alerta(self):
        self.assertEqual(achar(alertas(base.carregar_fixture("sky_two_aceito.json")), "ACEITE"), [])
        base.checar_valido(self, base.carregar_fixture("sky_two_aceito.json"))

    def test_alterar_um_valor_depois_do_aceite_e_erro(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["components"][0]["portas"][0]["corrente_max_a"] = base.verificado(2, "argb-3pin-5v")
        base.checar_valido(self, b)  # continua íntegro: só o aceite acusa
        a = achar(alertas(b), "ACEITE")
        self.assertEqual([x["severidade"] for x in a], ["ERRO"])
        self.assertIn("dados alterados após o aceite", a[0]["mensagem"])
        self.assertEqual(rules.contar(alertas(b))["ERRO"], 1)

    def test_alterar_texto_ou_incluir_fonte_tambem_e_erro(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["build"]["nome"] = "Outro nome"
        self.assertEqual([x["severidade"] for x in achar(alertas(b), "ACEITE")], ["ERRO"])
        b = base.carregar_fixture("sky_two_aceito.json")
        b["sources"].append(base.fonte("nova", "observacao_usuario"))
        self.assertEqual([x["severidade"] for x in achar(alertas(b), "ACEITE")], ["ERRO"])

    def test_adulterar_o_proprio_hash_e_erro(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["aceite"]["sha256"] = "0" * 64
        self.assertEqual([x["severidade"] for x in achar(alertas(b), "ACEITE")], ["ERRO"])

    def test_mudar_so_o_texto_do_termo_nao_muda_o_hash_dos_dados(self):
        # o termo não faz parte do hash: o que ele protege são os dados
        b = base.carregar_fixture("sky_two_aceito.json")
        b["aceite"]["responsavel"] = "Outro"
        self.assertEqual(achar(alertas(b), "ACEITE"), [])


class TestCliAceite(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def args(self, build=SKY, *extra, saida="saida.json"):
        return ["aceite", build, "--responsavel", "Montador Teste", "--papel", "montador", "--data-hora", DATA_HORA,
                *extra, "-o", str(self.tmp / saida)]

    def test_sem_concordo_mostra_o_termo_e_sai_3_sem_gravar(self):
        codigo, out, err = rodar_cli(*self.args())
        self.assertEqual(codigo, 3)
        self.assertEqual(out.rstrip("\n"), aceite.TEXTO_TERMO)
        self.assertFalse((self.tmp / "saida.json").exists())
        self.assertIn("--concordo", err)

    def test_com_concordo_grava_e_sai_0(self):
        codigo, out, err = rodar_cli(*self.args(SKY, "--concordo"))
        self.assertEqual(codigo, 0, err)
        b = json.loads((self.tmp / "saida.json").read_text(encoding="utf-8"))
        base.checar_valido(self, b)
        self.assertEqual(b["schema_version"], "1.1")
        self.assertEqual(b["aceite"]["data_hora"], DATA_HORA)
        self.assertEqual(b["aceite"]["sha256"], receita_do_design(b))
        # igual à fixture commitada (gerada pelo mesmo comando)
        self.assertEqual((self.tmp / "saida.json").read_bytes(), (base.FIXTURES / "sky_two_aceito.json").read_bytes())

    def test_corrigido_e_papel(self):
        codigo, _, err = rodar_cli(
            "aceite", COLETA, "--responsavel", "Cliente", "--papel", "usuario_final", "--data-hora", DATA_HORA,
            "--corrigido", "placa.cpu_fan1", "pesq-fan-teste", "--concordo", "-o", str(self.tmp / "c.json"),
        )
        self.assertEqual(codigo, 0, err)
        a = json.loads((self.tmp / "c.json").read_text(encoding="utf-8"))["aceite"]
        self.assertEqual(a["papel"], "usuario_final")
        self.assertEqual(a["itens_corrigidos"], ["pesq-fan-teste", "placa.cpu_fan1"])
        self.assertEqual(a["itens_confirmados"], ["pesq-fan-teste", "pesq-placa-teste"])

    def test_corrigido_desconhecido_gera_aviso_mas_grava(self):
        codigo, _, err = rodar_cli(*self.args(SKY, "--corrigido", "nao-existe", "--concordo"))
        self.assertEqual(codigo, 0)
        self.assertIn("nao-existe", err)

    def test_build_com_erro_sai_1_e_nao_grava(self):
        for extra in (("--concordo",), ()):
            codigo, _, err = rodar_cli(*self.args(SOBRECARGA, *extra, saida="erro.json"))
            self.assertEqual(codigo, 1)
            self.assertIn("SOBRECARGA", err)
            self.assertFalse((self.tmp / "erro.json").exists())

    def test_reaceitar_build_alterado_depois_do_aceite_funciona(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["build"]["nome"] = "Sky Two revisado"
        alterado = self.tmp / "alterado.json"
        alterado.write_text(json.dumps(b), encoding="utf-8")
        codigo, _, _ = rodar_cli("validar", str(alterado))
        self.assertEqual(codigo, 1)  # ERRO de ACEITE
        codigo, _, err = rodar_cli(*self.args(str(alterado), "--concordo"))
        self.assertEqual(codigo, 0, err)
        codigo, out, _ = rodar_cli("validar", str(self.tmp / "saida.json"))
        self.assertEqual(codigo, 0)
        self.assertNotIn("ACEITE", out)

    def test_validar_acusa_erro_de_aceite_com_codigo_1(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["components"][0]["portas"][0]["corrente_max_a"] = base.verificado(2, "argb-3pin-5v")
        p = self.tmp / "b.json"
        p.write_text(json.dumps(b), encoding="utf-8")
        codigo, out, _ = rodar_cli("validar", str(p))
        self.assertEqual(codigo, 1)
        self.assertIn("dados alterados após o aceite", out)

    def test_entradas_invalidas_sai_2(self):
        self.assertEqual(rodar_cli(*self.args(str(self.tmp / "nada.json"), "--concordo"))[0], 2)
        codigo, _, err = rodar_cli(*self.args(SKY, "--concordo")[:-2], "--data-hora", "ontem", "-o", str(self.tmp / "x.json"))
        self.assertEqual(codigo, 2)
        self.assertFalse((self.tmp / "x.json").exists())
        self.assertEqual(rodar_cli("aceite", SKY, "--responsavel", "X", "--papel", "chefe")[0], 2)  # argparse
        self.assertEqual(rodar_cli("aceite", SKY, "--papel", "montador")[0], 2)  # falta o responsável
        self.assertEqual(rodar_cli(*self.args(SKY, "--concordo")[:3], "  ", *self.args(SKY, "--concordo")[4:])[0], 2)


if __name__ == "__main__":
    unittest.main()
