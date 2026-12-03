"""A9: mesma entrada, mesmo JSON e mesmo relatório, byte a byte."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import base
from fiacao import report
from fiacao.util import dumps_estavel


def rodar(*args, hashseed="0"):
    env = dict(os.environ, PYTHONHASHSEED=hashseed, PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "fiacao", *args], cwd=base.RAIZ, env=env, capture_output=True, check=False
    )


class TestDeterminismo(unittest.TestCase):
    def test_montar_duas_vezes_em_processo(self):
        a = dumps_estavel(base.montar_sky_two())
        b = dumps_estavel(base.montar_sky_two())
        self.assertEqual(a.encode("utf-8"), b.encode("utf-8"))

    def test_formato_estavel_do_json(self):
        txt = dumps_estavel(base.montar_sky_two())
        self.assertTrue(txt.endswith("}\n"))
        self.assertFalse(txt.endswith("\n\n"))
        self.assertNotIn("\r", txt)
        self.assertIn("é", txt)  # ensure_ascii=False
        self.assertNotIn("\\u00", txt)
        self.assertTrue(txt.startswith('{\n  "bios_rules"'))  # chaves ordenadas, indent=2

    def test_relatorio_duas_vezes(self):
        b = base.carregar_fixture("sky_two.json")
        d1, d2 = report.montar_dados(b), report.montar_dados(base.carregar_fixture("sky_two.json"))
        self.assertEqual(report.para_markdown(d1), report.para_markdown(d2))
        self.assertEqual(report.para_json(d1), report.para_json(d2))

    def test_processos_diferentes_com_hash_seed_diferente(self):
        with tempfile.TemporaryDirectory() as d:
            saidas = []
            for seed in ("1", "2", "random"):
                j = Path(d, f"b{seed}.json")
                m = Path(d, f"r{seed}.md")
                rj = Path(d, f"r{seed}.json")
                r1 = rodar("montar", "fixtures/sky_two.txt", "-o", str(j), hashseed=seed)
                self.assertEqual(r1.returncode, 0, r1.stderr.decode("utf-8", "replace"))
                r2 = rodar("relatorio", str(j), "-o", str(m), "--json", str(rj), hashseed=seed)
                self.assertEqual(r2.returncode, 0, r2.stderr.decode("utf-8", "replace"))
                saidas.append((j.read_bytes(), m.read_bytes(), rj.read_bytes()))
            self.assertEqual(saidas[0], saidas[1])
            self.assertEqual(saidas[0], saidas[2])
            # e iguais aos arquivos commitados
            self.assertEqual(saidas[0][0], (base.FIXTURES / "sky_two.json").read_bytes())
            self.assertEqual(saidas[0][1], (base.RAIZ / "exemplos" / "sky_two" / "sky_two_relatorio.md").read_bytes())

    def test_arquivos_gravados_com_lf(self):
        for p in (base.FIXTURES / "sky_two.json", base.RAIZ / "exemplos" / "sky_two" / "sky_two_relatorio.md"):
            self.assertNotIn(b"\r", p.read_bytes(), p.name)

    def test_listas_do_json_ordenadas(self):
        b = base.carregar_fixture("sky_two.json")
        for chave in ("sources", "components", "connections", "chains", "bios_rules"):
            ids = [x["id"] for x in b[chave]]
            self.assertEqual(ids, sorted(ids), chave)
        for c in b["components"]:
            ids = [p["id"] for p in c["portas"]]
            self.assertEqual(ids, sorted(ids), c["id"])


if __name__ == "__main__":
    unittest.main()
