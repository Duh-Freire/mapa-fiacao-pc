"""`catalogar` (build aceito -> catálogo), busca por revisão candidata e regressão do teste de ponta a ponta."""

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import aceite, catalog, catalogar, text_pipeline
from fiacao.util import canonicalizar, dumps_estavel, ler_json

E2E = base.RAIZ / "exemplos" / "teste_e2e"
ACEITO = E2E / "build_aceito.json"
CONFIRMADOS = {"mb": "gigabyte_b550m-aorus-elite.json", "fonte": "msi_mag-a650bn.json", "x3fans": "montech_x3-mesh-chicote-de-fans.json"}
HORA = "2026-11-26T10:00:00-03:00"


def reaceitar(build):
    """Build com o aceite refeito (hash novo): para testar mudanças legítimas e assinadas."""
    return aceite.criar(build, "Teste", "usuario_final", HORA)


class BaseCatalogar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.cat = self.tmp / "catalog"
        self.cat.mkdir()
        # catálogo do repositório sem as 3 peças confirmadas: elas é que são gravadas pelos testes
        for arq in (base.RAIZ / "catalog").glob("*.json"):
            if arq.name not in CONFIRMADOS.values():
                shutil.copy(arq, self.cat / arq.name)
        self.aceito = ler_json(ACEITO)

    def escrever_build(self, build, nome="b.json"):
        p = self.tmp / nome
        p.write_bytes(dumps_estavel(build).encode("utf-8"))
        return str(p)

    def cli(self, build, *ids, extra=()):
        args = ["catalogar", "--de-build", self.escrever_build(build), "--catalogo", str(self.cat)]
        for i in ids:
            args += ["--componente", i]
        return base.rodar_cli(*args, *extra)

    def estado_do_catalogo(self):
        return {a.name: a.read_bytes() for a in sorted(self.cat.glob("*.json"))}


class TestCatalogarRecusas(BaseCatalogar):
    def test_sem_aceite_sai_1_e_nao_grava(self):
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(ler_json(E2E / "build.json"), "mb")
        self.assertEqual(codigo, 1)
        self.assertIn("não tem aceite", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_hash_alterado_sai_1_e_nao_grava(self):
        b = copy.deepcopy(self.aceito)
        b["build"]["nome"] += " (editado)"
        self.assertEqual(aceite.estado(b), aceite.ESTADO_ALTERADO)
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(b, "mb")
        self.assertEqual(codigo, 1)
        self.assertIn("não bate", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_build_invalido_sai_2(self):
        b = copy.deepcopy(self.aceito)
        b["connections"][0]["origem"]["porta"] = "nao_existe"
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(b, "mb")
        self.assertEqual(codigo, 2)
        self.assertIn("[integridade]", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_arquivo_inexistente_sai_2(self):
        codigo, _, _ = base.rodar_cli("catalogar", "--de-build", str(self.tmp / "nada.json"), "--componente", "mb")
        self.assertEqual(codigo, 2)

    def test_componente_inexistente_sai_2_e_nao_grava_nem_os_validos(self):
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(self.aceito, "mb", "nao_existe")
        self.assertEqual(codigo, 2)
        self.assertIn("'nao_existe'", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_componente_sem_portas_sai_1(self):
        b = copy.deepcopy(self.aceito)
        b["components"] = [c for c in b["components"] if c["id"] != "x3fans"] + [
            base.componente("vazio", [], tipo="outro", catalogo="nao_encontrado")
        ]
        b["connections"] = [c for c in b["connections"] if c["origem"]["componente"] != "x3fans"]
        b["montagem"]["fans"] = [f for f in b["montagem"]["fans"] if f["componente"] != "x3fans"]
        codigo, _, err = self.cli(reaceitar(b), "mb", "vazio")
        self.assertEqual(codigo, 1)
        self.assertIn("não tem portas", err)
        self.assertEqual(sorted(self.estado_do_catalogo()), sorted(a.name for a in self.cat.glob("*.json")))
        self.assertFalse((self.cat / CONFIRMADOS["mb"]).exists())

    def test_sem_componente_e_erro_de_uso(self):
        codigo, _, _ = base.rodar_cli("catalogar", "--de-build", ACEITO.as_posix(), "--catalogo", str(self.cat))
        self.assertEqual(codigo, 2)

    def test_recusa_pesquisa_fabricante_nao_confirmada(self):
        b = copy.deepcopy(self.aceito)
        for s in b["sources"]:
            if s["id"] == "gb-1201-p15":
                s["confirmado_por"] = None
        # defesa extra, direto na função (a integridade I9 já barra o build inteiro)
        comp = next(c for c in b["components"] if c["id"] == "mb")
        with self.assertRaises(catalogar.ErroCatalogar) as cm:
            catalogar.entrada_de_componente(b, comp)
        self.assertIn("não confirmou", str(cm.exception))
        self.assertIn("mb.d_led1.tensao_v", str(cm.exception))
        # e pela CLI: build inválido (I9), nada gravado
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(reaceitar(b), "mb")
        self.assertEqual(codigo, 2)
        self.assertIn("I9", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_recusa_fonte_sintetica_em_valor_verificado(self):
        b = base.build_com_fonte(base.fonte("sint", "teste_sintetico"))
        comp = b["components"][0]
        with self.assertRaises(catalogar.ErroCatalogar) as cm:
            catalogar.entrada_de_componente(b, comp)
        self.assertIn("dado sintético", str(cm.exception))


class TestCatalogarSucesso(BaseCatalogar):
    def rodar_3(self, **kw):
        return self.cli(self.aceito, "mb", "fonte", "x3fans", **kw)

    def test_grava_as_tres_pecas(self):
        codigo, out, err = self.rodar_3()
        self.assertEqual(codigo, 0, err)
        for nome in CONFIRMADOS.values():
            self.assertTrue((self.cat / nome).exists(), nome)
        self.assertIn("assinadas por Teste", out)
        self.assertEqual(len(catalog.carregar(self.cat)), len(list(self.cat.glob("*.json"))))

    def test_entrada_do_mb_so_com_fontes_usadas_e_sem_campos_do_build(self):
        self.rodar_3()
        e = ler_json(self.cat / CONFIRMADOS["mb"])
        self.assertEqual(
            sorted(e),
            ["dimensoes_mm", "form_factor", "ilustracao", "marca", "modelo", "nome", "pontos_ref", "portas", "revisao",
             "revisao_candidatas", "sources", "tipo"],
        )
        self.assertNotIn("nome_curto", e)      # rótulo curto é escolha do build, não dado da peça
        self.assertNotIn("id", e)
        self.assertNotIn("firmware", e)
        self.assertNotIn("catalogo", e)
        self.assertEqual(e["revisao"], None)
        self.assertEqual(e["revisao_candidatas"], ["1.0", "1.1", "1.2"])
        # só as fontes citadas por Valor de porta ou por dado de layout (medida, ilustração, guia); p32 (BIOS) fica de fora
        self.assertEqual([s["id"] for s in e["sources"]],
                         ["gb-1201-p14", "gb-1201-p15", "gb-1201-p16", "gb-1201-p17", "gb-1201-p18", "gb-1201-p19",
                          "gb-1201-p4", "gb-1201-p9", "intel-4pin-pwm"])
        no_build = {s["id"]: s for s in self.aceito["sources"]}
        for s in e["sources"]:
            self.assertEqual(s, no_build[s["id"]])  # como estão, inclusive confirmado_por/confirmado_em
        gb = next(s for s in e["sources"] if s["id"] == "gb-1201-p15")
        self.assertEqual((gb["confirmado_por"], gb["confirmado_em"]), ("usuario", "2026-11-26"))
        self.assertEqual(e["dimensoes_mm"]["fonte"], "gb-1201-p9")
        self.assertEqual(e["ilustracao"]["fonte"], "gb-1201-p4")
        comp = next(c for c in self.aceito["components"] if c["id"] == "mb")
        self.assertEqual(e["portas"], sorted(comp["portas"], key=lambda p: p["id"]))  # nenhum valor novo

    def test_pecas_sem_valor_verificado_so_levam_as_fontes_do_layout(self):
        self.rodar_3()
        self.assertEqual(ler_json(self.cat / CONFIRMADOS["x3fans"])["sources"], [])
        # a fonte (PSU): datasheet (potência e cabos PCIe) e a medida padrão ATX; nenhuma fonte de valor elétrico
        self.assertEqual([s["id"] for s in ler_json(self.cat / CONFIRMADOS["fonte"])["sources"]], ["msi-a650bn-datasheet", "padrao-atx-fonte"])

    def test_arquivo_no_estilo_dos_atuais(self):
        self.rodar_3()
        for nome in CONFIRMADOS.values():
            arq = self.cat / nome
            self.assertEqual(arq.read_bytes(), dumps_estavel(ler_json(arq)).encode("utf-8"))

    def test_saida_deterministica(self):
        self.rodar_3()
        a = {n: (self.cat / n).read_bytes() for n in CONFIRMADOS.values()}
        shutil.rmtree(self.cat)
        self.cat.mkdir()
        for arq in (base.RAIZ / "catalog").glob("*.json"):
            if arq.name not in CONFIRMADOS.values():
                shutil.copy(arq, self.cat / arq.name)
        self.cli(self.aceito, "x3fans", "mb", "fonte")  # outra ordem dos ids
        self.assertEqual({n: (self.cat / n).read_bytes() for n in CONFIRMADOS.values()}, a)

    def test_o_catalogo_do_repositorio_e_o_que_o_comando_gera(self):
        self.rodar_3()
        for nome in CONFIRMADOS.values():
            self.assertEqual((self.cat / nome).read_bytes(), (base.RAIZ / "catalog" / nome).read_bytes(), nome)

    def test_idempotente(self):
        self.rodar_3()
        antes = self.estado_do_catalogo()
        codigo, out, _ = self.rodar_3()
        self.assertEqual(codigo, 0)
        self.assertIn("Nada a fazer", out)
        self.assertEqual(out.count("sem mudança"), 3)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_instancias_da_mesma_peca_com_nomes_diferentes_nao_viram_uma_entrada(self):
        codigo, out, err = self.cli(self.aceito, "r1", "r2")
        self.assertEqual(codigo, 1, out)  # r1 e r2 têm nomes de instância diferentes: mesma chave, dados diferentes
        self.assertIn("mesma chave", err)

    def test_arquivo_existente_com_outro_estilo_de_nome_e_reconhecido_pela_chave(self):
        # o catálogo atual tem 'rise-mode_rm-wcb-04-argb_fan.json'; o slug novo seria '..-argb-fan.json'
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(self.aceito, "r1")
        self.assertEqual(codigo, 1)
        self.assertIn("rise-mode_rm-wcb-04-argb_fan.json", err)
        self.assertIn("fonte 'obs-mapa-sky-two': só existe no catálogo", err)  # o build não cita essa fonte
        self.assertEqual(self.estado_do_catalogo(), antes)
        self.assertFalse((self.cat / "rise-mode_rm-wcb-04-argb-fan.json").exists())


class TestCatalogarConflito(BaseCatalogar):
    def alterado(self):
        b = copy.deepcopy(self.aceito)
        mb = next(c for c in b["components"] if c["id"] == "mb")
        next(p for p in mb["portas"] if p["id"] == "cpu_fan")["nome"] = "CPU_FAN1"
        return reaceitar(b)

    def test_conteudo_diferente_sem_substituir_sai_1_com_resumo(self):
        self.cli(self.aceito, "mb")
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(self.alterado(), "mb")
        self.assertEqual(codigo, 1)
        self.assertIn("já existe no catálogo com conteúdo diferente", err)
        self.assertIn("porta 'cpu_fan': nome", err)
        self.assertIn('"CPU_FAN1"', err)
        self.assertIn("--substituir", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_substituir_grava(self):
        self.cli(self.aceito, "mb")
        codigo, out, err = self.cli(self.alterado(), "mb", extra=["--substituir"])
        self.assertEqual(codigo, 0, err)
        self.assertIn("substituído", out)
        e = ler_json(self.cat / CONFIRMADOS["mb"])
        self.assertEqual(next(p for p in e["portas"] if p["id"] == "cpu_fan")["nome"], "CPU_FAN1")

    def test_substituir_com_conteudo_igual_nao_mexe(self):
        self.cli(self.aceito, "mb")
        antes = self.estado_do_catalogo()
        codigo, out, _ = self.cli(self.aceito, "mb", extra=["--substituir"])
        self.assertEqual(codigo, 0)
        self.assertIn("sem mudança", out)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_conflito_em_uma_peca_nao_grava_as_outras(self):
        self.cli(self.aceito, "mb")
        antes = self.estado_do_catalogo()
        b = self.alterado()
        codigo, _, _ = self.cli(b, "mb", "fonte", "x3fans")
        self.assertEqual(codigo, 1)
        self.assertEqual(self.estado_do_catalogo(), antes)  # fonte e x3fans (novas) também não foram gravadas

    def test_fonte_com_mesmo_id_e_conteudo_diferente_em_outro_arquivo_sai_1(self):
        b = copy.deepcopy(self.aceito)
        for s in b["sources"]:
            if s["id"] == "intel-4pin-pwm":
                s["descricao"] += " (texto diferente do catálogo)"
        antes = self.estado_do_catalogo()
        codigo, _, err = self.cli(reaceitar(b), "mb")
        self.assertEqual(codigo, 1)
        self.assertIn("a fonte 'intel-4pin-pwm' difere da definição em", err)
        self.assertEqual(self.estado_do_catalogo(), antes)

    def test_fonte_de_mesmo_id_igual_em_outro_arquivo_e_aceita(self):
        codigo, _, err = self.cli(self.aceito, "mb")  # intel-4pin-pwm já está em outros arquivos, idêntica
        self.assertEqual(codigo, 0, err)


class TestNomeDoArquivo(unittest.TestCase):
    def test_slug(self):
        f = catalogar.nome_arquivo
        self.assertEqual(f("Gigabyte", "B550M AORUS ELITE"), "gigabyte_b550m-aorus-elite.json")
        self.assertEqual(f("Gigabyte", "B550M AORUS ELITE", "1.1"), "gigabyte_b550m-aorus-elite_rev-1.1.json")
        self.assertEqual(f("Montech", "Botão LED do gabinete", None), "montech_botao-led-do-gabinete.json")
        self.assertEqual(f("Montech", "X3 MESH (chicote de fans)"), "montech_x3-mesh-chicote-de-fans.json")
        self.assertEqual(f("MSI", "MAG A650BN", "  "), "msi_mag-a650bn.json")


class TestBuscaPorRevisao(unittest.TestCase):
    def setUp(self):
        self.cat = catalog.carregar()

    def entrada(self, rev=None, candidatas=None, nome="x"):
        e = copy.deepcopy(self.cat.buscar("MSI", "B560M PRO-E", None))
        e.update({"marca": "Acme", "modelo": "Placa", "revisao": rev, "nome": nome})
        if candidatas is not None:
            e["revisao_candidatas"] = candidatas
        return e

    def test_revisao_candidata_casa_entrada_sem_revisao(self):
        e = self.cat.buscar("Gigabyte", "B550M AORUS ELITE", "1.1")
        self.assertIsNotNone(e)
        self.assertIsNone(e["revisao"])
        self.assertEqual(self.cat.buscar("gigabyte", "b550m  aorus elite", " 1.2 "), e)

    def test_revisao_fora_das_candidatas_nao_casa(self):
        self.assertIsNone(self.cat.buscar("Gigabyte", "B550M AORUS ELITE", "1.3"))

    def test_casamento_exato_tem_prioridade(self):
        geral = self.entrada(None, ["1.0", "1.1"], nome="geral")
        exata = self.entrada("1.1", None, nome="exata")
        c = catalog.montar_catalogo([("a.json", geral), ("b.json", exata)])
        self.assertEqual(c.buscar("Acme", "Placa", "1.1")["nome"], "exata")
        self.assertEqual(c.buscar("Acme", "Placa", "1.0")["nome"], "geral")

    def test_ambiguidade_e_erro_claro(self):
        a = self.entrada(None, ["1.1"], nome="a")
        b = self.entrada("2.0", ["1.1", "2.0"], nome="b")
        c = catalog.montar_catalogo([("a.json", a), ("b.json", b)])
        with self.assertRaises(catalog.ErroCatalogo) as cm:
            c.buscar("Acme", "Placa", "1.1")
        msg = str(cm.exception)
        self.assertIn("Mais de uma entrada", msg)
        self.assertIn("a.json", msg)
        self.assertIn("b.json", msg)

    def test_ambiguidade_no_texto_vira_erro_de_linha(self):
        a = self.entrada(None, ["1.1"], nome="a")
        b = self.entrada("2.0", ["1.1"], nome="b")
        c = catalog.montar_catalogo([("a.json", a), ("b.json", b)])
        with self.assertRaises(text_pipeline.ErroEntrada) as cm:
            text_pipeline.texto_para_build(
                'build t "T" 2026-11-26\ncomponente p = Acme | Placa | rev=1.1\n', c
            )
        self.assertTrue(cm.exception.erros[0].startswith("linha 2: Mais de uma entrada"))

    def test_revisao_candidatas_invalida_no_catalogo_e_erro(self):
        e = self.entrada(None, "1.0")
        with self.assertRaises(catalog.ErroCatalogo) as cm:
            catalog.montar_catalogo([("a.json", e)])
        self.assertIn("revisao_candidatas", str(cm.exception))

    def test_texto_com_revisao_candidata_usa_a_revisao_informada(self):
        b = base.montar_texto('build t "T" 2026-11-26\ncomponente mb = Gigabyte | B550M AORUS ELITE | rev=1.1\n')
        mb = b["components"][0]
        self.assertEqual(mb["catalogo"], "encontrado")
        self.assertEqual(mb["revisao"], "1.1")
        self.assertNotIn("revisao_candidatas", mb)
        self.assertEqual(len(mb["portas"]), 15)     # 8 da Fase 1 + ATX, ATX_12V, PCIEX16 e o painel frontal

    def test_texto_sem_revisao_leva_as_candidatas(self):
        b = base.montar_texto('build t "T" 2026-11-26\ncomponente mb = Gigabyte | B550M AORUS ELITE | rev=null\n')
        mb = b["components"][0]
        self.assertIsNone(mb["revisao"])
        self.assertEqual(mb["revisao_candidatas"], ["1.0", "1.1", "1.2"])

    def test_texto_com_revisao_fora_das_candidatas_nao_inventa_porta(self):
        b = base.montar_texto('build t "T" 2026-11-26\ncomponente mb = Gigabyte | B550M AORUS ELITE | rev=1.3\n')
        self.assertEqual(b["components"][0]["catalogo"], "nao_encontrado")
        self.assertEqual(b["components"][0]["portas"], [])


class TestFormatoDeTexto(unittest.TestCase):
    CAB = 'build t "T" 2026-11-26\n'

    def test_bios_conferir_no_primeiro_boot_com_versoes_livres(self):
        b = base.montar_texto(
            self.CAB
            + "componente mb = Gigabyte | B550M AORUS ELITE | rev=null | bios=desconhecida\n"
            + "bios mb | versoes=manual Rev. 1201 | menu=A > B | config=C | valor=D | conferir_no_primeiro_boot\n"
        )
        base.checar_valido(self, b)
        self.assertEqual(b["components"][0]["firmware"], {"tipo": "bios", "versao": "desconhecida"})
        self.assertEqual(b["bios_rules"][0]["status"], "conferir_no_primeiro_boot")
        self.assertEqual(b["bios_rules"][0]["bios_versoes"], ["manual Rev. 1201"])
        self.assertEqual(b["schema_version"], "1.2")   # a B550M do catálogo tem ilustração: o build usa o layout em escala

    def test_fonte_pesquisa_fabricante_confirmada_no_texto(self):
        b = base.montar_texto(
            self.CAB
            + 'fonte f1 = pesquisa_fabricante | descricao="d" | url=https://x.invalid/m.pdf | pagina=3 | data=2026-11-26'
            + " | confirmado_por=usuario | confirmado_em=2026-11-26\n"
            + "componente mb = MSI | B560M PRO-E | rev=null\n"
        )
        base.checar_valido(self, b)
        f = next(x for x in b["sources"] if x["id"] == "f1")
        self.assertEqual((f["confirmado_por"], f["confirmado_em"], f["pagina"]), ("usuario", "2026-11-26", "3"))

    def test_confirmacao_exige_os_dois_campos_e_so_usuario(self):
        for extra, trecho in (
            (" | confirmado_por=usuario", "vão juntos"),
            (" | confirmado_em=2026-11-26", "vão juntos"),
            (" | confirmado_por=robo | confirmado_em=2026-11-26", "só aceita"),
        ):
            with self.assertRaises(text_pipeline.ErroEntrada) as cm:
                base.montar_texto(self.CAB + 'fonte f1 = pesquisa_fabricante | descricao="d" | url=u | data=2026-11-26' + extra + "\n")
            self.assertIn(trecho, cm.exception.erros[0])

    def test_fonte_do_texto_nunca_cria_valor_eletrico(self):
        b = base.montar_texto(
            self.CAB
            + 'fonte f1 = pesquisa_fabricante | descricao="d" | url=u | data=2026-11-26 | confirmado_por=usuario | confirmado_em=2026-11-26\n'
            + "componente x = Marca Qualquer | Modelo Inexistente | rev=null\n"
        )
        self.assertEqual(b["components"][0]["portas"], [])

    def test_build_sem_recurso_da_fase_1b_continua_1_0(self):
        self.assertEqual(base.montar_sky_two()["schema_version"], "1.0")


class TestRegressaoE2E(unittest.TestCase):
    """teste_e2e/entrada.txt + catálogo reproduz exemplos/teste_e2e/build.json (e o aceite assinado confere com ele)."""

    def setUp(self):
        texto = (E2E / "entrada.txt").read_bytes().decode("utf-8")
        self.de_texto = base.montar_texto(texto)
        self.original = ler_json(E2E / "build.json")

    def test_valido_e_sem_erro(self):
        base.checar_valido(self, self.de_texto)
        self.assertEqual(base.rules.contar(base.rules.avaliar(self.de_texto))["ERRO"], 0)

    def test_build_gravado_e_o_que_o_montar_gera(self):
        self.assertEqual(canonicalizar(self.original), canonicalizar(self.de_texto))
        self.assertEqual((E2E / "build.json").read_bytes(), dumps_estavel(self.de_texto).encode("utf-8"))

    def test_usa_o_layout_em_escala_e_a_troca_de_portas_do_prototipo(self):
        self.assertEqual(self.de_texto["schema_version"], "1.2")
        lig = {(c["origem"]["componente"], c["origem"]["porta"]): c["destino"]["porta"] for c in self.de_texto["connections"] if c["destino"]}
        self.assertEqual(lig[("r1", "motor")], "sys_fan1")     # R1 -> SYS_FAN1 e R2 -> CPU_FAN, como no protótipo aprovado
        self.assertEqual(lig[("r2", "motor")], "cpu_fan")
        rad = self.de_texto["montagem"]["radiador"]
        self.assertEqual((rad["montagem"], rad["aprovado_por"], rad["aprovado_em"]), ("topo", "Teste", "2026-11-27"))
        self.assertEqual({o["montagem"] for o in rad["opcoes_avaliadas"]}, {"topo", "frente"})   # a opção B foi avaliada

    def test_aceite_assinado_confere_com_o_build(self):
        com_aceite = copy.deepcopy(self.de_texto)
        com_aceite["aceite"] = ler_json(ACEITO)["aceite"]
        self.assertEqual(aceite.estado(com_aceite), aceite.ESTADO_VALIDO)
        self.assertEqual(com_aceite["aceite"]["data_hora"], "2026-11-28T21:00:00-03:00")
        self.assertEqual((com_aceite["aceite"]["responsavel"], com_aceite["aceite"]["papel"]), ("Teste", "usuario_final"))

    def test_cli_montar_gera_o_mesmo_json_do_montar_em_processo(self):
        with tempfile.TemporaryDirectory() as d:
            saida = Path(d) / "b.json"
            codigo, _, err = base.rodar_cli("montar", str(E2E / "entrada.txt"), "-o", str(saida))
            self.assertEqual(codigo, 0, err)
            self.assertEqual(saida.read_bytes(), dumps_estavel(self.de_texto).encode("utf-8"))

    def test_build_de_texto_gravado_no_repositorio_esta_em_dia(self):
        self.assertEqual(
            (E2E / "build_de_texto.json").read_bytes(), dumps_estavel(self.de_texto).encode("utf-8")
        )


if __name__ == "__main__":
    unittest.main()
