"""Aviso de doação: discreto, local, desligável, nunca no mapa; configuração, comando e preparo da publicação."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import base  # noqa: F401  (caminhos e FIACAO_SEM_DOACAO=1 para o resto da rodada)
from fiacao import doacao, pix

PIX = "123e4567-e89b-42d3-a456-426614174000"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="doacao_"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.config = self.dir / "config" / "doacao.json"
        self.contador = self.dir / "dados_locais" / "doacao.json"

    def gravar(self, pix="", sponsors="", repo=""):
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.config.write_text(json.dumps({"pix_chave_aleatoria": pix, "github_sponsors": sponsors, "repo_github": repo}),
                               encoding="utf-8")

    def avisos(self, n, **env):
        with mock.patch.dict(os.environ, {"FIACAO_SEM_DOACAO": "0", **env}):
            return [doacao.aviso(self.config, self.contador) for _ in range(n)]


class TestConfig(Base):
    def test_vazia_ou_ausente_nao_mostra_nem_grava_contador(self):
        self.assertEqual(self.avisos(3), [[], [], []])
        self.gravar()
        self.assertEqual(self.avisos(3), [[], [], []])
        self.assertFalse(self.contador.exists())

    def test_pix_so_chave_aleatoria(self):
        for ruim in ("123.456.789-09", "fulano@exemplo.com", "+5511999999999", "12345678909"):
            self.gravar(pix=ruim)
            canais, erros = doacao.ler_config(self.config)
            self.assertNotIn("pix", canais, ruim)
            self.assertTrue(erros, ruim)
        self.gravar(pix=PIX.upper())
        canais, erros = doacao.ler_config(self.config)
        self.assertEqual((canais["pix"], erros), (PIX, []))
        self.assertTrue(pix.valido(canais["pix_cc"]))
        self.assertEqual(pix.campos(pix.campos(canais["pix_cc"])["26"])["01"], PIX)

    def test_usuario_sponsors(self):
        self.gravar(sponsors="@fulano-dev")
        self.assertEqual(doacao.ler_config(self.config)[0], {"sponsors": "fulano-dev"})
        for ruim in ("-fulano", "ful--ano", "a" * 40, "https://github.com/x"):
            self.gravar(sponsors=ruim)
            self.assertNotIn("sponsors", doacao.ler_config(self.config)[0], ruim)

    def test_repo(self):
        self.gravar(pix=PIX, repo="fulano/mapa-fiacao-pc")
        self.assertEqual(doacao.ler_config(self.config)[0]["repo"], "fulano/mapa-fiacao-pc")
        for ruim in ("mapa-fiacao-pc", "https://github.com/a/b", "a/b/c"):
            self.gravar(pix=PIX, repo=ruim)
            self.assertTrue(doacao.ler_config(self.config)[1], ruim)


class TestAviso(Base):
    def test_primeira_vez_e_a_cada_dez(self):
        self.gravar(pix=PIX, sponsors="fulano")
        vezes = [i + 1 for i, linhas in enumerate(self.avisos(21)) if linhas]
        self.assertEqual(vezes, [1, 11, 21])
        self.assertEqual(json.loads(self.contador.read_text(encoding="utf-8")), {"mapas": 21})
        canais = doacao.ler_config(self.config)[0]
        linhas = doacao.linhas(canais)
        texto = "\n".join(linhas)
        self.assertIn(PIX, texto)
        self.assertIn(canais["pix_cc"], texto)
        self.assertIn("github.com/sponsors/fulano", texto)
        self.assertIn("FIACAO_SEM_DOACAO=1", linhas[-1])
        self.assertIn("python -m fiacao doacao", linhas[-1])

    def test_desligado_pela_variavel(self):
        self.gravar(pix=PIX)
        self.assertEqual(self.avisos(2, FIACAO_SEM_DOACAO="1"), [[], []])
        self.assertFalse(self.contador.exists())

    def test_contador_corrompido_recomeca(self):
        self.gravar(pix=PIX)
        self.contador.parent.mkdir(parents=True)
        self.contador.write_text("lixo", encoding="utf-8")
        self.assertTrue(self.avisos(1)[0])

    def test_nao_vai_para_o_mapa_nem_para_a_rede(self):
        for mod in ("doacao.py", "pix.py", "qr.py"):
            fonte = (base.RAIZ / "fiacao" / mod).read_text(encoding="utf-8")
            for proibido in ("urllib", "http.client", "socket", "requests"):
                self.assertNotIn(f"import {proibido}", fonte, mod)
        for mod in ("layout/pagina.py", "report.py"):
            self.assertNotIn("doacao", (base.RAIZ / "fiacao" / mod).read_text(encoding="utf-8"), mod)

    def test_cli_mostra_so_com_aceite_valido(self):
        self.gravar(pix=PIX)
        saida = self.dir / "m.html"
        with mock.patch.object(doacao, "CONFIG", self.config), mock.patch.object(doacao, "CONTADOR", self.contador), \
                mock.patch.dict(os.environ, {"FIACAO_SEM_DOACAO": "0"}):
            cod, _, err = base.rodar_cli("html", str(base.FIXTURES / "sky_two_aceito.json"), "-o", str(saida), "--rapido")
            self.assertEqual(cod, 0, err)
            self.assertIn(PIX, err)
            self.assertNotIn(PIX, saida.read_text(encoding="utf-8"))
            self.contador.unlink()
            cod, _, err = base.rodar_cli("html", str(base.FIXTURES / "sky_two.json"), "-o", str(saida), "--rapido")
            self.assertNotIn(PIX, err)  # sem aceite: nada de pedido
            self.assertFalse(self.contador.exists())


class TestComandoDoacao(Base):
    def test_mostra_canais_e_qr_sem_contar(self):
        self.gravar(pix=PIX)
        with mock.patch.object(doacao, "CONFIG", self.config), mock.patch.object(doacao, "CONTADOR", self.contador):
            cod, out, _ = base.rodar_cli("doacao")
            self.assertEqual(cod, 0)
            self.assertIn(PIX, out)
            self.assertIn("█", out)
            cod, out, _ = base.rodar_cli("doacao", "--sem-qr")
            self.assertNotIn("█", out)
        self.assertFalse(self.contador.exists())

    def test_sem_canal(self):
        with mock.patch.object(doacao, "CONFIG", self.config):
            self.assertEqual(base.rodar_cli("doacao")[0], 3)


class TestPreparar(Base):
    def carregar(self):
        spec = importlib.util.spec_from_file_location("preparar_doacao", base.RAIZ / "tools/preparar_doacao.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def raiz_falsa(self):
        for nome in ("README.pt-BR.md", "README.md", "SKILL.md"):
            shutil.copyfile(base.RAIZ / nome, self.dir / nome)

    def test_grava_tudo_e_volta_sem_canal(self):
        m = self.carregar()
        self.raiz_falsa()
        self.gravar(pix=PIX, sponsors="fulano")
        self.assertEqual(m.main([], raiz=self.dir), 0)
        self.assertEqual((self.dir / ".github/FUNDING.yml").read_text(encoding="utf-8"), "github: [fulano]\n")
        pt = (self.dir / "README.pt-BR.md").read_text(encoding="utf-8")
        self.assertIn("## Apoie o projeto", pt)
        self.assertIn(PIX, pt)
        self.assertLess(pt.index("(#apoie-o-projeto)"), pt.index("## Estrutura de pastas"))  # chamada no topo
        self.assertIn('<img src="docs/doacao/pix_qr.svg"', pt)
        self.assertTrue((self.dir / "docs/doacao/pix_qr.svg").read_text(encoding="utf-8").startswith("<svg"))
        en = (self.dir / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Support the project", en)
        self.assertIn("(#support-the-project)", en)
        self.assertIn("Sponsor", en)
        self.assertIn(PIX, (self.dir / "SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(m.main(["--conferir"], raiz=self.dir), 0)
        self.gravar()
        self.assertEqual(m.main(["--conferir"], raiz=self.dir), 1)
        self.assertEqual(m.main([], raiz=self.dir), 3)
        self.assertFalse((self.dir / ".github/FUNDING.yml").exists())
        self.assertFalse((self.dir / "docs/doacao/pix_qr.svg").exists())
        self.assertNotIn("Apoie", (self.dir / "README.pt-BR.md").read_text(encoding="utf-8"))
        self.assertNotIn(PIX, (self.dir / "SKILL.md").read_text(encoding="utf-8"))

    def test_botao_sponsor_leva_ao_pix_com_repo(self):
        m = self.carregar()
        self.raiz_falsa()
        self.gravar(pix=PIX, repo="fulano/mapa-fiacao-pc")
        self.assertEqual(m.main([], raiz=self.dir), 0)
        self.assertEqual((self.dir / ".github/FUNDING.yml").read_text(encoding="utf-8"),
                         'custom: ["https://github.com/fulano/mapa-fiacao-pc#support-the-project"]\n')

    def test_config_com_cpf_recusada(self):
        m = self.carregar()
        self.raiz_falsa()
        self.gravar(pix="123.456.789-09")
        self.assertEqual(m.main([], raiz=self.dir), 1)

    def test_skill_em_dia_com_a_config(self):
        """Avisa (pulado) enquanto config/doacao.json estiver vazio; preenchido, os arquivos publicados têm de bater."""
        canais, erros = doacao.ler_config()
        self.assertEqual(erros, [])
        if not doacao.tem_canal(canais):
            self.skipTest("Doação não configurada: preencha config/doacao.json e rode python tools/preparar_doacao.py")
        self.assertEqual(self.carregar().main(["--conferir"]), 0)


if __name__ == "__main__":
    unittest.main()
