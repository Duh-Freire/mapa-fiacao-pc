"""Etapa 2 (docs/ESTRATEGIA_GLOBAL.md 3.4): níveis de confiança, pacote de contribuição e incorporação no acervo.

- O pacote leva só dados da peça e o SHA-256 do aceite: nunca o nome de quem assinou nem arquivo local.
- Incorporar: peça nova entra pendente; 2 montagens iguais confirmam; conflito deixa divergente (curado continua
  curado, com a divergência registrada); a mesma montagem não conta duas vezes.
- No mapa: pendente e divergente dão aviso; divergente não usa as portas do acervo; curado e semente não mudam nada.
"""
import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import acervo, catalog, curadoria, rules, text_pipeline
from fiacao.util import dumps_estavel, ler_json

BUILD = base.RAIZ / "exemplos/pc_real/build_aceito.json"
SHA_A, SHA_B, SHA_C = "a" * 64, "b" * 64, "c" * 64
TEXTO_AK400 = 'build t "T" 2026-12-02\ncomponente cooler = DeepCool | AK400 | rev=null\n'


def pacote_de(entrada, sha, data="2026-12-02"):
    return {"formato": acervo.FORMATO, "versao": acervo.VERSAO, "data": data,
            "pecas": [{"aceite_sha256": sha, "entrada": copy.deepcopy(entrada)}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.ak = ler_json(base.RAIZ / "catalog/deepcool_ak400.json")

    def gravar(self, nome, entrada):
        (self.dir / nome).write_text(dumps_estavel(entrada), encoding="utf-8")

    def ler(self, nome):
        return ler_json(self.dir / nome)


class TestFatos(Base):
    def test_texto_e_fontes_nao_contam_mas_valor_conta(self):
        outro = copy.deepcopy(self.ak)
        outro["nome"] = "Cooler qualquer"
        outro["portas"][0]["nome"] = "Fan"
        outro["sources"][0]["descricao"] = "outra redação"
        self.assertEqual(acervo.comparar(self.ak, outro), ([], []))
        outro["portas"][0]["consumo_a"]["valor"] = 0.2
        self.assertEqual(acervo.comparar(self.ak, outro)[0], ["portas[fan].consumo_a"])

    def test_valor_nao_verificado_nao_e_conflito(self):
        outro = copy.deepcopy(self.ak)
        outro["portas"][0]["consumo_a"] = dict(base.NV)
        conflitos, so_um = acervo.comparar(self.ak, outro)
        self.assertEqual((conflitos, so_um), ([], ["portas[fan].consumo_a"]))


class TestPacote(Base):
    def setUp(self):
        super().setUp()
        self.build = ler_json(BUILD)

    def test_leva_so_dados_da_peca(self):
        pac = acervo.pacote(self.build, ["mb", "fonte"], "2026-12-02")
        self.assertEqual(acervo.validar_pacote(pac), [])
        texto = json.dumps(pac, ensure_ascii=False)
        self.assertNotIn(self.build["aceite"]["responsavel"], texto)
        self.assertNotIn("dados_locais", texto)
        self.assertEqual({p["aceite_sha256"] for p in pac["pecas"]}, {self.build["aceite"]["sha256"]})
        self.assertEqual([p["entrada"]["modelo"] for p in pac["pecas"]], ["B550M AORUS ELITE", "MAG A650BN"])

    def test_recusa_sem_aceite_alterado_e_fonte_de_loja(self):
        sem = copy.deepcopy(self.build)
        del sem["aceite"]
        with self.assertRaises(acervo.ErroAcervo):
            acervo.pacote(sem, ["mb"], "2026-12-02")
        alterado = copy.deepcopy(self.build)
        alterado["components"][0]["nome"] += " x"
        with self.assertRaises(acervo.ErroAcervo):
            acervo.pacote(alterado, ["mb"], "2026-12-02")
        with self.assertRaises(acervo.ErroAcervo) as ctx:
            acervo.pacote(self.build, ["gab"], "2026-12-02")
        self.assertTrue(any("kabum" in m for m in ctx.exception.mensagens))
        with self.assertRaises(acervo.ErroAcervo) as ctx:
            acervo.pacote(self.build, ["nao_existe"], "2026-12-02")
        self.assertEqual(ctx.exception.codigo, acervo.SAIDA_INVALIDO)

    def test_validar_pacote_recusa(self):
        bom = pacote_de(self.ak, SHA_A)
        self.assertEqual(acervo.validar_pacote(bom), [])
        casos = {
            "formato": lambda p: p.update(formato="x"),
            "sha": lambda p: p["pecas"][0].update(aceite_sha256="123"),
            "curadoria": lambda p: p["pecas"][0]["entrada"].update(curadoria={"nivel": "curado"}),
            "loja": lambda p: p["pecas"][0]["entrada"]["sources"][0].update(tipo="referencia_loja"),
            "nao_confirmada": lambda p: p["pecas"][0]["entrada"]["sources"][0].pop("confirmado_por"),
            "arquivo_local": lambda p: p["pecas"][0]["entrada"]["sources"][0].update(arquivo="dados_locais/x.pdf"),
            "campo_extra": lambda p: p.update(nome="Fulano"),
        }
        for nome, mexer in casos.items():
            with self.subTest(nome):
                p = copy.deepcopy(bom)
                mexer(p)
                self.assertNotEqual(acervo.validar_pacote(p), [])

    def test_cli_contribuir(self):
        saida = self.dir / "p.json"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = base.main(["contribuir", "--de-build", str(BUILD), "--componente", "fonte", "-o", str(saida),
                             "--data", "2026-12-02"])
        out = buf.getvalue()
        self.assertEqual(cod, 0)
        self.assertIn("Nada foi enviado", out)
        self.assertEqual(acervo.validar_pacote(ler_json(saida)), [])


class TestIncorporar(Base):
    def incorporar(self, pac, **kw):
        cod, linhas, erros = acervo.incorporar(self.dir, pac, **kw)
        self.assertEqual((cod, erros), (0, []), linhas)
        return linhas

    def test_pendente_confirmado_repetida(self):
        self.incorporar(pacote_de(self.ak, SHA_A))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual((e["curadoria"]["nivel"], len(e["curadoria"]["montagens"])), ("pendente", 1))
        self.incorporar(pacote_de(self.ak, SHA_A))                      # mesma montagem: não conta de novo
        self.assertEqual(len(self.ler("deepcool_ak400.json")["curadoria"]["montagens"]), 1)
        outro_texto = copy.deepcopy(self.ak)
        outro_texto["nome"] = "AK400 (outra redação)"
        self.incorporar(pacote_de(outro_texto, SHA_B))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual((e["curadoria"]["nivel"], len(e["curadoria"]["montagens"])), ("confirmado", 2))
        self.assertEqual(e["nome"], self.ak["nome"])                     # o texto da primeira fica
        self.assertEqual(len(catalog.carregar(self.dir)), 1)

    def test_conflito_deixa_divergente_e_curar_resolve(self):
        self.incorporar(pacote_de(self.ak, SHA_A))
        errado = copy.deepcopy(self.ak)
        errado["portas"][0]["consumo_a"]["valor"] = 0.25           # plausível, mas diferente: divergência
        self.incorporar(pacote_de(errado, SHA_B))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual(e["curadoria"]["nivel"], "divergente")
        self.assertEqual(e["curadoria"]["divergencias"][0]["conflitos"], ["portas[fan].consumo_a"])
        cod, _, erros = acervo.curar(self.dir, "deepcool_ak400.json", "mantenedor", "2026-12-03")
        self.assertEqual((cod, erros), (0, []))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual(e["curadoria"]["nivel"], "curado")
        self.assertNotIn("divergencias", e["curadoria"])
        self.assertEqual(e["portas"][0]["consumo_a"]["valor"], 0.13)

    def test_curar_adotando_a_divergencia(self):
        self.incorporar(pacote_de(self.ak, SHA_A))
        outro = copy.deepcopy(self.ak)
        outro["portas"][0]["consumo_a"]["valor"] = 0.15
        self.incorporar(pacote_de(outro, SHA_B))
        cod, _, erros = acervo.curar(self.dir, "deepcool_ak400.json", "mantenedor", "2026-12-03", adotar="bbbb")
        self.assertEqual((cod, erros), (0, []))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual(e["portas"][0]["consumo_a"]["valor"], 0.15)
        self.assertEqual([m["aceite_sha256"] for m in e["curadoria"]["montagens"]], [SHA_B])

    def test_semente_continua_valendo_e_registra_divergencia(self):
        self.gravar("deepcool_ak400.json", self.ak)
        self.incorporar(pacote_de(self.ak, SHA_A))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual((e["curadoria"]["nivel"], len(e["curadoria"]["montagens"])), ("curado", 1))
        errado = copy.deepcopy(self.ak)
        errado["dimensoes_mm"]["altura"] = 160
        self.incorporar(pacote_de(errado, SHA_B))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual(e["curadoria"]["nivel"], "curado")
        self.assertEqual(e["curadoria"]["divergencias"][0]["conflitos"], ["dimensoes_mm.altura"])

    def test_diferenca_sem_conflito_nao_muda_nivel(self):
        self.incorporar(pacote_de(self.ak, SHA_A))
        menos = copy.deepcopy(self.ak)
        menos["portas"][0]["consumo_a"] = dict(base.NV)
        self.incorporar(pacote_de(menos, SHA_B))
        e = self.ler("deepcool_ak400.json")
        self.assertEqual((e["curadoria"]["nivel"], len(e["curadoria"]["montagens"])), ("pendente", 1))
        self.assertEqual(e["curadoria"]["historico"][-1]["evento"], "diferenca_sem_conflito")

    def test_simular_nao_grava_e_pacote_invalido_nao_grava(self):
        self.incorporar(pacote_de(self.ak, SHA_A), simular=True)
        self.assertEqual(list(self.dir.glob("*.json")), [])
        ruim = pacote_de(self.ak, "x")
        cod, _, erros = acervo.incorporar(self.dir, ruim)
        self.assertEqual(cod, acervo.SAIDA_INVALIDO)
        self.assertEqual(list(self.dir.glob("*.json")), [])

    def test_acervo_do_repositorio_e_valido(self):
        cod, linhas, erros = acervo.validar_acervo(base.RAIZ / "catalog")
        self.assertEqual((cod, erros), (0, []))


class TestNivelNoMapa(Base):
    def montar(self, nivel=None, montagens=1):
        e = copy.deepcopy(self.ak)
        if nivel:
            ms = [{"aceite_sha256": s, "data": "2026-12-02"} for s in (SHA_A, SHA_B, SHA_C)[:montagens]]
            e["curadoria"] = {"nivel": nivel, "montagens": ms}
            if nivel == "divergente":
                e["curadoria"]["divergencias"] = [{"aceite_sha256": "d" * 64, "data": "2026-12-02", "conflitos": [],
                                                   "entrada": copy.deepcopy(self.ak)}]
        self.gravar("deepcool_ak400.json", e)
        b = text_pipeline.texto_para_build(TEXTO_AK400, catalog.carregar(self.dir))
        self.assertEqual(base.schema_validate.validar(b, base.SCHEMA), [])
        return b, {a["codigo"] for a in rules.avaliar(b)}

    def test_semente_e_curado_saem_iguais(self):
        semente, _ = self.montar()
        curado, _ = self.montar("curado")
        self.assertEqual(semente, curado)
        self.assertNotIn("curadoria", semente["components"][0])

    def test_pendente_avisa_e_confirmado_nao(self):
        b, codigos = self.montar("pendente")
        self.assertEqual(b["components"][0]["curadoria"], {"nivel": "pendente", "montagens": 1})
        self.assertIn("CATALOGO_PENDENTE", codigos)
        b, codigos = self.montar("confirmado", 2)
        self.assertEqual(b["components"][0]["curadoria"], {"nivel": "confirmado", "montagens": 2})
        self.assertFalse(codigos & {"CATALOGO_PENDENTE", "CATALOGO_DIVERGENTE"})

    def test_divergente_nao_usa_as_portas(self):
        b, codigos = self.montar("divergente")
        c = b["components"][0]
        self.assertEqual((c["catalogo"], c["portas"]), ("nao_encontrado", []))
        self.assertIn("CATALOGO_DIVERGENTE", codigos)
        self.assertNotIn("CATALOGO_AUSENTE", codigos)


class TestCatalogarComCuradoria(Base):
    def test_curadoria_nao_conta_como_diferenca(self):
        from fiacao import catalogar
        e = ler_json(base.RAIZ / "catalog/msi_mag-a650bn.json")
        e["curadoria"] = {"nivel": "pendente", "montagens": [{"aceite_sha256": SHA_A, "data": "2026-12-02"}]}
        self.gravar("msi_mag-a650bn.json", e)
        cod, saida, erros = catalogar.catalogar(ler_json(BUILD), ["fonte"], self.dir)
        self.assertEqual((cod, erros), (0, []))
        self.assertIn("sem mudança", " ".join(saida))
        self.assertEqual(self.ler("msi_mag-a650bn.json")["curadoria"]["nivel"], "pendente")


class TestRepoDoAcervo(Base):
    def test_monta_so_dados_e_sem_licenca_avisa(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("montar_repo_acervo", base.RAIZ / "tools/montar_repo_acervo.py")
        montar_repo_acervo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(montar_repo_acervo)
        destino = self.dir / "repo"
        linhas = montar_repo_acervo.montar(destino, None, "DONO/mapa-fiacao-pc")
        self.assertTrue(any("LICENCA_PENDENTE" in x for x in linhas))
        self.assertTrue((destino / ".github/workflows/validar.yml").is_file())
        self.assertEqual(len(list((destino / "pecas").glob("*.json"))), len(list((base.RAIZ / "catalog").glob("*.json"))))
        arquivos = [p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file()]
        # só o QR Code do Pix (doacao/) pode ser imagem; arte de fabricante e dados_locais nunca
        self.assertFalse([a for a in arquivos if "arte" in a or "dados_locais" in a
                          or (a.endswith((".svg", ".pdf")) and a != "doacao/pix_qr.svg")])
        destino2 = self.dir / "repo2"
        montar_repo_acervo.montar(destino2, "cc-by-4.0", "x/y")
        self.assertIn("CC BY 4.0", (destino2 / "LICENSE.md").read_text(encoding="utf-8"))
        self.assertIn("repository: x/y", (destino2 / ".github/workflows/validar.yml").read_text(encoding="utf-8"))
        for wf in ("juntar.yml", "incorporar.yml"):
            self.assertTrue((destino2 / ".github/workflows" / wf).is_file(), wf)
        self.assertTrue((destino2 / "contribuicoes/recusadas").is_dir())
        # documentos jurídicos copiados inteiros, nos dois idiomas, e citados no CONTRIBUTING
        legal = {p.name for p in (destino2 / "legal").glob("*.md")}
        self.assertEqual(legal, {p.name for p in (base.RAIZ / "docs/legal").glob("*.md")})
        self.assertIn("legal/TERMO_DE_CONTRIBUICAO.md", (destino2 / "CONTRIBUTING.md").read_text(encoding="utf-8"))
        # contato só pelo GitHub: o gerador lembra de ligar o relato privado, e nenhum texto ficou com marcador
        self.assertTrue(any("Private vulnerability reporting" in x for x in linhas))
        for n in legal:
            texto = (destino2 / "legal" / n).read_text(encoding="utf-8")
            self.assertNotIn("CONTATO A DEFINIR", texto, n)
            self.assertNotIn("@", texto, n)  # nenhum e-mail nos textos


class TestCuradoriaValidar(unittest.TestCase):
    def test_formas_invalidas(self):
        m = lambda *s: [{"aceite_sha256": x, "data": "2026-12-02"} for x in s]  # noqa: E731
        ruins = [
            {"nivel": "talvez"},
            {"nivel": "pendente", "montagens": m(SHA_A, SHA_B)},
            {"nivel": "confirmado", "montagens": m(SHA_A)},
            {"nivel": "divergente", "montagens": m(SHA_A)},
            {"nivel": "pendente", "montagens": m(SHA_A, SHA_A)},
            {"nivel": "pendente", "montagens": m(SHA_A), "revisao": {"revisor": "x", "data": "2026-12-02"}},
            {"nivel": "curado", "revisao": {"revisor": "", "data": "2026-12-02"}},
        ]
        for c in ruins:
            with self.subTest(c=c):
                self.assertNotEqual(curadoria.validar(c, "x.json"), [])
        self.assertEqual(curadoria.validar({"nivel": "confirmado", "montagens": m(SHA_A, SHA_B)}, "x.json"), [])


if __name__ == "__main__":
    unittest.main()
