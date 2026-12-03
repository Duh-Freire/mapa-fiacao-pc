"""Etapa 3 (docs/ESTRATEGIA_GLOBAL.md): atualizar o acervo na instalação do usuário.

- Sem --confirmar só mostra o plano (código 3) e não grava nada.
- Baixa só o que mudou, confere o SHA-256 de cada peça e o total; qualquer falha deixa a versão anterior intacta.
- Nomes de arquivo do índice presos a [a-z0-9_.-].json; http:// recusado.
- Mescla: a peça que o usuário gravou vale sobre o acervo; o resto vem do acervo (mais novo, com o nível).
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import acervo, acervo_remoto as r
from fiacao.util import dumps_estavel, ler_json

DATA = "2026-12-02"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        self.pecas = self.repo / "pecas"
        self.pecas.mkdir(parents=True)
        self.inst = self.tmp / "inst"
        self.local = self.tmp / "local"
        self.local.mkdir()
        for nome in ("deepcool_ak400.json", "msi_mag-a650bn.json"):
            shutil.copyfile(base.RAIZ / "catalog" / nome, self.pecas / nome)
            shutil.copyfile(base.RAIZ / "catalog" / nome, self.local / nome)
        self.publicar("2026.12.02")

    def publicar(self, versao):
        cod, _, erros = r.comando_indice(self.pecas, versao, False)
        self.assertEqual((cod, erros), (0, []))

    def atualizar(self, confirmar=True, fonte=None):
        return r.atualizar(fonte or str(self.repo), confirmar, DATA, base=self.inst)

    def pendente_no_repo(self):
        pac = {"formato": acervo.FORMATO, "versao": acervo.VERSAO, "data": DATA,
               "pecas": [{"aceite_sha256": "a" * 64, "entrada": ler_json(self.pecas / "deepcool_ak400.json")}]}
        (self.pecas / "deepcool_ak400.json").unlink()
        cod, _, erros = acervo.incorporar(self.pecas, pac)
        self.assertEqual((cod, erros), (0, []))


class TestIndice(Base):
    def test_conferir_acusa_peca_mudada(self):
        self.assertEqual(r.comando_indice(self.pecas, None, True)[0], 0)
        e = ler_json(self.pecas / "deepcool_ak400.json")
        e["nome"] += " x"
        (self.pecas / "deepcool_ak400.json").write_text(dumps_estavel(e), encoding="utf-8")
        self.assertEqual(r.comando_indice(self.pecas, None, True)[0], 1)


class TestAtualizar(Base):
    def test_plano_nao_grava_e_confirmar_grava(self):
        cod, linhas, _ = self.atualizar(confirmar=False)
        self.assertEqual(cod, 3)
        self.assertIn("2 peça(s) nova(s)", " ".join(linhas))
        self.assertFalse(self.inst.exists())
        cod, linhas, erros = self.atualizar()
        self.assertEqual((cod, erros), (0, []))
        self.assertEqual(r.estado(self.inst)["versao"], "2026.12.02")
        self.assertEqual(len(list((self.inst / "atual/pecas").glob("*.json"))), 2)
        cod, linhas, _ = r.atualizar(None, True, DATA, base=self.inst)   # a fonte fica gravada no estado
        self.assertEqual(cod, 0)
        self.assertIn("Nada a atualizar", " ".join(linhas))

    def test_baixa_so_o_que_mudou(self):
        self.atualizar()
        self.pendente_no_repo()
        self.publicar("2026.12.03")
        cod, linhas, _ = self.atualizar(confirmar=False)
        self.assertEqual(cod, 3)
        self.assertIn("1 mudada(s)", " ".join(linhas))
        self.assertIn("baixar 1 arquivo(s)", " ".join(linhas))
        self.assertEqual(self.atualizar()[0], 0)
        self.assertEqual(ler_json(self.inst / "atual/pecas/deepcool_ak400.json")["curadoria"]["nivel"], "pendente")
        self.assertTrue((self.inst / "anterior/pecas/deepcool_ak400.json").is_file())

    def test_sha_errado_nao_troca_a_versao(self):
        self.atualizar()
        antes = (self.inst / "atual/pecas/msi_mag-a650bn.json").read_bytes()
        # índice anuncia um SHA que o arquivo do repositório não tem (arquivo adulterado no caminho)
        idx = ler_json(self.repo / "indice.json")
        idx["pecas"]["msi_mag-a650bn.json"]["sha256"] = "0" * 64
        idx["sha256_total"] = r.sha_total(idx["pecas"])
        idx["versao"] = "2026.12.04"
        (self.repo / "indice.json").write_text(json.dumps(idx), encoding="utf-8")
        cod, _, erros = self.atualizar()
        self.assertEqual(cod, 1)
        self.assertTrue(any("SHA-256" in x for x in erros))
        self.assertEqual((self.inst / "atual/pecas/msi_mag-a650bn.json").read_bytes(), antes)
        self.assertEqual(r.estado(self.inst)["versao"], "2026.12.02")
        self.assertFalse((self.inst / ".novo").exists())

    def test_indice_malicioso_e_fonte_http(self):
        idx = ler_json(self.repo / "indice.json")
        idx["pecas"]["../fora.json"] = idx["pecas"].pop("msi_mag-a650bn.json")
        idx["sha256_total"] = r.sha_total(idx["pecas"])
        (self.repo / "indice.json").write_text(json.dumps(idx), encoding="utf-8")
        cod, _, erros = self.atualizar()
        self.assertEqual(cod, 1)
        self.assertFalse(self.inst.exists())
        self.assertEqual(self.atualizar(fonte="http://exemplo.invalido")[0], 2)
        self.assertEqual(r.atualizar(None, True, DATA, base=self.tmp / "vazio")[0], 2)  # sem fonte


class TestMescla(Base):
    def test_acervo_vale_sobre_a_semente_e_a_peca_do_usuario_vale_sobre_o_acervo(self):
        cat, avisos = r.carregar_efetivo(base=self.inst, dir_local=self.local)
        self.assertEqual(avisos, [])                                        # nada baixado: só o local
        self.pendente_no_repo()
        self.publicar("2026.12.03")
        self.atualizar()
        cat, avisos = r.carregar_efetivo(base=self.inst, dir_local=self.local)
        self.assertEqual(cat.buscar("DeepCool", "AK400")["curadoria"]["nivel"], "pendente")
        self.assertIn("2026.12.03", avisos[0])
        r.registrar_locais(["deepcool|ak400|"], base=self.inst)
        cat, _ = r.carregar_efetivo(base=self.inst, dir_local=self.local)
        self.assertNotIn("curadoria", cat.buscar("DeepCool", "AK400"))

    def test_peca_so_local_continua_e_conflito_volta_para_o_local(self):
        self.atualizar()
        extra = ler_json(base.RAIZ / "catalog/corsair_cx650-cp-9020278.json")
        (self.local / "corsair_cx650-cp-9020278.json").write_text(dumps_estavel(extra), encoding="utf-8")
        cat, _ = r.carregar_efetivo(base=self.inst, dir_local=self.local)
        self.assertEqual(len(cat), 3)
        # o acervo baixado reescreve o texto de uma fonte que uma peça só local também usa: usa só o local e avisa
        outra = ler_json(self.local / "msi_mag-a650bn.json")
        outra["modelo"] = "MAG A650BN (cópia local)"
        (self.local / "msi_outra.json").write_text(dumps_estavel(outra), encoding="utf-8")
        remota = ler_json(self.inst / "atual/pecas/msi_mag-a650bn.json")
        remota["sources"][0]["descricao"] += " (texto revisto)"
        (self.inst / "atual/pecas/msi_mag-a650bn.json").write_text(dumps_estavel(remota), encoding="utf-8")
        cat, avisos = r.carregar_efetivo(base=self.inst, dir_local=self.local)
        self.assertTrue(avisos and "usei só o local" in avisos[0], avisos)
        self.assertEqual(len(cat), 4)

    def test_testes_nao_usam_o_acervo_da_instalacao(self):
        cat, avisos = r.carregar_efetivo()
        self.assertEqual(avisos, [])


if __name__ == "__main__":
    unittest.main()
