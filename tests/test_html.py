"""Mapa em HTML único (autocontido, escapado, determinístico, com as seções). Página nova: motor de layout
(`fiacao/layout/pagina.py`); os desenhos em escala são testados em test_layout_integracao.py."""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import base
from base import rodar_cli
from fiacao import aceite, html_mapa

SOMENTE_HREF = re.compile(r'<a href="[^"]*"[^>]*>[^<]*</a>')   # referência NBR 6023: a URL aparece no texto do link


def pagina(nome="sky_two.json", mexer=None):
    b = base.carregar_fixture(nome)
    if mexer:
        mexer(b)
    return html_mapa.gerar(b)


class Coletor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.links, self.ids, self.atributos = [], [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        d = dict(attrs)
        self.atributos.extend((tag, k, v) for k, v in attrs)
        if tag == "a" and not (d.get("href") or "").startswith("#"):     # âncora interna (sumário, listas) não é link externo
            self.links.append(d.get("href"))
        if "id" in d:
            self.ids.append(d["id"])


def analisar(html):
    c = Coletor()
    c.feed(html)
    c.close()
    return c


class TestArquivoUnico(unittest.TestCase):
    def setUp(self):
        self.paginas = {n: pagina(n) for n in ("sky_two.json", "sky_two_aceito.json", "coleta_1b.json", "sobrecarga_led.json")}

    def test_sem_biblioteca_sem_recursos_externos_sem_rede(self):
        for nome, h in self.paginas.items():
            c = analisar(h)
            self.assertNotIn("script", c.tags, nome)
            self.assertNotIn("<script", h.lower(), nome)
            for tag in ("link", "img", "iframe", "object", "embed", "video", "audio", "source", "form"):
                self.assertNotIn(tag, c.tags, f"{nome}: <{tag}>")
            for proibido in ("@import", "src=", "xmlns", "onload"):
                self.assertNotIn(proibido, h, f"{nome}: {proibido}")
            # único manipulador de evento: o botão de imprimir da seção das folhas
            manipuladores = [(t, k, v) for t, k, v in c.atributos if k.startswith("on")]
            self.assertEqual(manipuladores, [("button", "onclick", "window.print()")], nome)
            # url() só aponta para definições da própria página (gradientes e padrões)
            self.assertEqual([u for u in re.findall(r"url\(([^)]*)\)", h) if not u.startswith("#")], [], nome)

    def test_http_so_dentro_de_links_de_fonte(self):
        for nome, h in self.paginas.items():
            resto = SOMENTE_HREF.sub("", h)
            self.assertNotIn("http", resto, nome)
        self.assertEqual(analisar(self.paginas["sky_two.json"]).links, [])
        links = analisar(self.paginas["coleta_1b.json"]).links
        self.assertTrue(links)
        self.assertTrue(all(u.startswith("https://example.invalid/") for u in links), links)

    def test_cada_url_nao_nula_vira_link_e_so_ela(self):
        b = base.carregar_fixture("coleta_1b.json")
        esperadas = sorted(s["url"] for s in b["sources"] if s["url"])
        links = sorted(set(analisar(self.paginas["coleta_1b.json"]).links))
        self.assertEqual(links, esperadas)
        self.assertEqual(self.paginas["coleta_1b.json"].count('rel="noopener noreferrer"'),
                         len([u for u in analisar(self.paginas["coleta_1b.json"]).links]))

    def test_documento_pt_br_responsivo_e_com_tema(self):
        for h in self.paginas.values():
            self.assertTrue(h.startswith("<!DOCTYPE html>\n<html lang=\"pt-BR\">"))
            self.assertIn('<meta charset="utf-8">', h)
            self.assertIn('name="viewport" content="width=device-width, initial-scale=1"', h)
            self.assertIn("prefers-color-scheme:dark", h)
            self.assertIn("overflow-x:auto", h)  # só o desenho rola, dentro do contêiner
            self.assertNotIn("\r", h)
            self.assertTrue(h.endswith("</html>\n"))

    def test_estrutura_das_tags_fecha(self):
        for nome, h in self.paginas.items():
            for tag in ("section", "figure", "ul", "ol", "details", "table", "svg", "main", "g", "div"):
                self.assertEqual(len(re.findall(rf"<{tag}[\s>]", h)), h.count(f"</{tag}>"), f"{nome}: <{tag}>")

    def test_tamanho_razoavel(self):
        for h in self.paginas.values():
            self.assertLess(len(h.encode("utf-8")), 400_000)   # sem ilustração de placa a página é pequena


class TestSecoes(unittest.TestCase):
    def test_contem_todas_as_secoes(self):
        h = pagina("sky_two_aceito.json")
        ids = analisar(h).ids
        for secao in ("termo", "vista", "placa", "tabela", "passos", "cadeias", "alertas", "sugestoes", "checklist", "fontes", "folhas"):
            self.assertIn(secao, ids)
        for titulo in ("Termo de conferência", "Aviso de segurança", "Sugestões de melhoria", "Checklist do primeiro boot",
                       "Cadeias e carga", "Alertas", "Fontes", "Sai de", "Vai para", "Situação", "Passo a passo da montagem",
                       "Folhas para imprimir (A3)"):
            self.assertIn(titulo, h)
        self.assertIn(escape("Confira este mapa com os manuais antes de ligar o PC. Itens 'não verificado' não têm fonte."), h)
        self.assertIn("<title>Mapa de fiação Sky Two</title>", h)
        self.assertEqual(h.count('<section class="folha a3-retrato">'), 3)

    def test_resumo_de_alertas_e_alertas(self):
        h = pagina("sky_two_aceito.json")
        self.assertIn("<b>0</b> ERRO", h)
        self.assertIn("<b>9</b> AVISO", h)
        self.assertIn("<b>16</b> INDETERMINADO", h)      # meio de cadeia não repete o alerta da porta-raiz
        self.assertIn("PONTA_SOLTA", h)
        self.assertIn("SOBRECARGA", h)

    def test_sugestoes_e_checklist_aparecem(self):
        h = pagina("sky_two_aceito.json")
        for codigo in ("DIVIDIR_CADEIA", "PORTA_DE_TESTE", "ENVIAR_MANUAIS"):
            self.assertIn(codigo, h)
        self.assertIn("Hardware Monitor &gt; SYS_FAN1", h)  # item de BIOS do checklist, com escape
        self.assertEqual(h.count('type="checkbox"'), 1 + 1 + 1 + 8)  # seta, BIOS, rotação, LEDs e botão

    def test_cadeia_com_carga_indeterminada_nunca_parece_boa(self):
        h = pagina("sky_two.json")
        self.assertIn("indeterminada: faltam", h)
        self.assertNotIn("dentro do limite", h)
        h = pagina("sobrecarga_led.json")
        self.assertIn("ERRO: carga acima do limite", h)
        self.assertIn("fonte: teste-sintetico", h)
        self.assertIn("DADO_SINTETICO", h)

    def test_numero_eletrico_do_texto_sempre_com_fonte(self):
        """Todo trecho de texto da tela com número de V ou A cita a fonte (palavra 'fonte', 'manual p.', padrão de mercado...)."""
        re_num = re.compile(r"(?<![\w.])\d+(?:,\d+)?\s?(?:V|A)(?![\w])")
        cita = re.compile(r"fonte|manual p\.|padrão de mercado|observação do usuário|\(\w[\w.-]*\.(?:com|net|br)\)")
        for nome in ("sky_two.json", "coleta_1b.json", "sobrecarga_led.json"):
            h = pagina(nome)
            corpo = re.sub(r"<svg.*?</svg>", "", h.split("</style>")[1], flags=re.S)        # desenhos: textos curtos, conferidos à parte
            corpo = corpo.split('id="fontes"')[0]                                          # a lista de fontes é a própria fonte
            for trecho in re.split(r"<li|<p|<td|<dd", corpo):
                texto = re.sub(r"<[^>]+>", "", trecho)
                if re_num.search(texto):
                    self.assertRegex(texto.lower(), cita, f"{nome}: {texto[:200]}")

    def test_nao_escreve_ok(self):
        for h in (pagina("sky_two.json"), pagina("coleta_1b.json")):
            texto = re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", h, flags=re.S))
            self.assertIsNone(re.search(r"\bOK\b", texto))

    def test_porta_livre_aparece_no_texto(self):
        h = pagina("sky_two.json")
        self.assertIn("Portas livres", h)
        self.assertIn("OUT6", h)

    def test_camada_vazia_nao_quebra(self):
        def so_fan(b):
            b["connections"] = [c for c in b["connections"] if c["origem"]["porta"] == "motor"]
            b["chains"] = []
        h = pagina("sky_two.json", so_fan)
        self.assertIn('id="vista"', h)
        self.assertIn("Nenhuma cadeia.", h)

    def test_build_minimo_sem_nenhuma_ligacao(self):
        b = base.build_base()
        b["connections"] = []
        h = html_mapa.gerar(b)
        self.assertIn("Nenhuma cadeia.", h)
        self.assertIn('id="vista"', h)

    def test_build_minimo_com_uma_ligacao(self):
        h = html_mapa.gerar(base.build_base())
        self.assertIn("<title>Mapa de fiação Teste</title>", h)
        self.assertIn('class="folha a3-retrato"', h)

    def test_layout_em_escala_mostra_a_decisao_e_as_opcoes(self):
        h = html_mapa.gerar(base.carregar_fixture("coleta_1b.json"))     # sem montagem: nada de decisão
        self.assertNotIn('id="decisao"', h)
        e2e = base.ler_json(base.RAIZ / "exemplos" / "teste_e2e" / "build_aceito.json")
        h = html_mapa.gerar(e2e)
        self.assertIn('id="decisao"', h)
        self.assertIn("A. Radiador no topo", h)
        self.assertIn("B. Radiador na frente", h)
        self.assertIn("Aprovada por Teste em 27/11/2026", h)
        self.assertEqual(h.count('class="card aprovada"'), 1)


class TestAceiteNaPagina(unittest.TestCase):
    def test_sem_aceite_faixa_nao_conferido_bem_visivel(self):
        h = pagina("sky_two.json")
        self.assertIn("NÃO CONFERIDO", h)
        self.assertIn("faixa-pendente", h)
        self.assertNotIn("faixa-erro", h.split("</style>")[1])
        self.assertNotIn('id="termo"', h)
        # logo depois do cabeçalho, antes do aviso de segurança e dos desenhos
        self.assertLess(h.index("NÃO CONFERIDO"), h.index("Aviso de segurança"))
        self.assertLess(h.index("NÃO CONFERIDO"), h.index('id="vista"'))

    def test_com_aceite_mostra_o_termo(self):
        h = pagina("sky_two_aceito.json")
        b = base.carregar_fixture("sky_two_aceito.json")
        self.assertNotIn("NÃO CONFERIDO", h.split("<main>")[1].split('id="folhas"')[0])
        self.assertNotIn("DADOS ALTERADOS", h)
        self.assertIn('id="termo"', h)
        self.assertIn("Montador Teste", h)
        self.assertIn("26/11/2026 10:00 (UTC-03:00)", h)
        self.assertIn("Dados confirmados por Montador Teste em 26/11/2026", h)
        self.assertIn(b["aceite"]["sha256"], h)
        self.assertIn("TERMO DE CONFERÊNCIA DO MAPA DE FIAÇÃO", h)
        self.assertIn("Itens não verificados (31)", h)
        self.assertLess(h.index('id="termo"'), h.index('id="vista"'))

    def test_legenda_das_folhas_traz_o_aceite(self):
        h = pagina("sky_two_aceito.json")
        self.assertIn("Montador Teste (montador) · aceite 26/11/2026", h)
        h = pagina("sky_two.json")
        self.assertIn("sem aceite (NÃO CONFERIDO)", h.split('id="folhas"')[1])

    def test_aceite_com_itens_confirmados_mostra_fonte_e_link(self):
        b = aceite.criar(base.carregar_fixture("coleta_1b.json"), "Cliente", "usuario_final", "2026-11-26T11:30:00Z", ["placa.cpu_fan1"])
        h = html_mapa.gerar(b)
        self.assertIn("usuário final", h)
        self.assertIn("26/11/2026 11:30 (UTC+00:00)", h)
        self.assertIn("<code>pesq-placa-teste</code>", h)
        self.assertIn('<a href="https://example.invalid/placa-teste/manual.pdf"', h)
        self.assertIn("<code>placa.cpu_fan1</code>", h)
        self.assertNotIn("NÃO CONFERIDO", h.split("<main>")[1].split('id="folhas"')[0])

    def test_hash_diferente_mostra_faixa_vermelha(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["components"][0]["portas"][0]["corrente_max_a"] = base.verificado(2, "argb-3pin-5v")
        h = html_mapa.gerar(b)
        corpo = h.split("</style>")[1]
        self.assertIn("DADOS ALTERADOS APÓS O ACEITE", corpo)
        self.assertIn("faixa-erro", corpo)
        self.assertNotIn("NÃO CONFERIDO", corpo.split("<main>")[1].split('id="folhas"')[0])
        self.assertIn("<b>1</b> ERRO", h)
        self.assertIn("ACEITE", h)
        self.assertLess(corpo.index("DADOS ALTERADOS"), corpo.index('id="vista"'))


class TestEscape(unittest.TestCase):
    XSS = '<script>alert("x")</script>'

    def test_script_injetado_em_nomes_e_textos_e_escapado(self):
        for nome in ("sky_two.json", "coleta_1b.json"):
            b = base.carregar_fixture(nome)
            b["build"]["nome"] = self.XSS
            b["build"]["observacoes"] = self.XSS
            b["components"][0]["nome"] = self.XSS
            b["components"][0]["portas"][0]["nome"] = self.XSS
            b["connections"][0]["cabo"] = self.XSS
            b["connections"][0]["nota"] = self.XSS
            b["sources"][0]["descricao"] = self.XSS
            b["bios_rules"][0]["configuracao"] = self.XSS
            b["bios_rules"][0]["motivo"] = self.XSS
            h = html_mapa.gerar(b)
            self.assertNotIn("<script", h.lower(), nome)
            self.assertNotIn("alert(\"x\")", h)
            self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", h, nome)
            self.assertNotIn("script", analisar(h).tags)

    def test_script_no_termo_e_no_responsavel(self):
        b = aceite.criar(base.carregar_fixture("sky_two.json"), self.XSS, "montador", "2026-11-26T10:00:00-03:00", [self.XSS])
        b["aceite"]["texto_termo"] += "\n" + self.XSS
        h = html_mapa.gerar(b)
        self.assertNotIn("<script", h.lower())
        self.assertIn("&lt;script&gt;", h)

    def test_aspas_no_atributo_e_url_perigosa(self):
        b = base.carregar_fixture("coleta_1b.json")
        b["sources"][0]["url"] = 'https://example.invalid/a"onmouseover="x'
        b["sources"][1]["url"] = "javascript:alert(1)"
        b["sources"][2]["url"] = "  data:text/html,<b>x</b>"
        h = html_mapa.gerar(b)
        self.assertNotIn('"onmouseover="', h)
        self.assertIn("&quot;onmouseover=&quot;", h)
        self.assertNotIn('href="javascript', h)
        self.assertNotIn('href="data', h)
        for link in analisar(h).links:
            self.assertTrue(link.startswith("https://example.invalid/"), link)

    def test_nome_nos_desenhos_e_escapado(self):
        b = base.carregar_fixture("sky_two.json")
        b["components"][1]["nome"] = "</text><script>1</script>"
        h = html_mapa.gerar(b)
        self.assertNotIn("<script", h.lower())

    def test_texto_malicioso_no_layout_em_escala(self):
        """Nome, rótulo e texto de montagem com HTML nos desenhos e nas folhas do build do layout em escala."""
        b = base.ler_json(base.RAIZ / "exemplos" / "teste_e2e" / "build.json")
        b["components"][1]["nome_curto"] = self.XSS
        b["montagem"]["fans"][0]["rotulo"] = self.XSS
        b["montagem"]["radiador"]["aprovado_por"] = self.XSS
        b["montagem"]["radiador"]["opcoes_avaliadas"][0]["titulo"] = self.XSS
        b["montagem"]["radiador"]["opcoes_avaliadas"][0]["pontos"] = [self.XSS]
        b["connections"][0]["cabo"] = self.XSS
        h = html_mapa.gerar(b)
        self.assertNotIn("<script", h.lower())
        self.assertNotIn("alert(\"x\")", h)


class TestDeterminismo(unittest.TestCase):
    def test_mesma_entrada_mesmos_bytes(self):
        for nome in ("sky_two.json", "sky_two_aceito.json", "coleta_1b.json"):
            a, b = pagina(nome), pagina(nome)
            self.assertEqual(a.encode("utf-8"), b.encode("utf-8"), nome)

    def test_ordem_das_listas_do_json_nao_muda_a_saida(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        embaralhado = copy.deepcopy(b)
        embaralhado["components"].reverse()
        embaralhado["connections"].reverse()
        embaralhado["sources"].reverse()
        for c in embaralhado["components"]:
            c["portas"].reverse()
        self.assertEqual(html_mapa.gerar(b), html_mapa.gerar(embaralhado))

    def test_processos_com_hash_seed_diferente_e_arquivo_commitado(self):
        with tempfile.TemporaryDirectory() as d:
            saidas = []
            for seed in ("1", "random"):
                env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONIOENCODING="utf-8")
                destino = Path(d, f"m{seed}.html")
                r = subprocess.run(
                    [sys.executable, "-m", "fiacao", "html", "fixtures/sky_two_aceito.json", "-o", str(destino), "--rapido"],
                    cwd=base.RAIZ, env=env, capture_output=True, check=False,
                )
                self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
                saidas.append(destino.read_bytes())
            self.assertEqual(saidas[0], saidas[1])
            self.assertEqual(saidas[0], (base.RAIZ / "exemplos" / "sky_two" / "sky_two_mapa.html").read_bytes())
            self.assertNotIn(b"\r", saidas[0])


class TestCliHtml(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_gera_arquivo_e_sai_0(self):
        saida = self.tmp / "m.html"
        codigo, _, err = rodar_cli("html", str(base.FIXTURES / "sky_two_aceito.json"), "-o", str(saida), "--rapido")
        self.assertEqual(codigo, 0, err)
        self.assertIn("aceite válido", err)
        self.assertIn("Layout (", err)
        self.assertTrue(saida.read_bytes().startswith(b"<!DOCTYPE html>"))

    def test_sem_aceite_sai_0_e_avisa(self):
        saida = self.tmp / "m.html"
        codigo, _, err = rodar_cli("html", str(base.FIXTURES / "sky_two.json"), "-o", str(saida), "--rapido")
        self.assertEqual(codigo, 0)
        self.assertIn("NÃO CONFERIDO", err)
        self.assertIn("NÃO CONFERIDO", saida.read_text(encoding="utf-8"))

    def test_sem_o_vai_para_o_stdout(self):
        codigo, out, _ = rodar_cli("html", str(base.FIXTURES / "coleta_1b.json"), "--rapido")
        self.assertEqual(codigo, 0)
        self.assertTrue(out.startswith("<!DOCTYPE html>"))

    def test_com_erro_sai_1_mas_gera(self):
        saida = self.tmp / "m.html"
        codigo, _, _ = rodar_cli("html", str(base.FIXTURES / "sobrecarga_led.json"), "-o", str(saida), "--rapido")
        self.assertEqual(codigo, 1)
        self.assertTrue(saida.exists())

    def test_aceite_alterado_sai_1(self):
        b = base.carregar_fixture("sky_two_aceito.json")
        b["build"]["nome"] = "Outro"
        p = self.tmp / "b.json"
        p.write_text(json.dumps(b), encoding="utf-8")
        saida = self.tmp / "m.html"
        codigo, _, err = rodar_cli("html", str(p), "-o", str(saida), "--rapido")
        self.assertEqual(codigo, 1)
        self.assertIn("ALTERADOS", err)

    def test_entrada_invalida_sai_2_sem_gerar(self):
        p = self.tmp / "q.json"
        p.write_text("[]", encoding="utf-8")
        saida = self.tmp / "m.html"
        self.assertEqual(rodar_cli("html", str(p), "-o", str(saida))[0], 2)
        self.assertFalse(saida.exists())
        self.assertEqual(rodar_cli("html", str(self.tmp / "nada.json"))[0], 2)


if __name__ == "__main__":
    unittest.main()
