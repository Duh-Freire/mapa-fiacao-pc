"""Roda os testes em paralelo, uma classe de teste por processo, as mais demoradas primeiro.

    python tools/testar.py              # suíte completa (os mesmos testes de `python -m unittest discover -s tests`)
    python tools/testar.py --rapido     # dia a dia: os testes de sorteio usam 5 sementes em vez de 20 (tests/base.py)
    python tools/testar.py -j 4         # número de processos (padrão: metade dos núcleos, no máximo 8)
    python tools/testar.py test_html    # só os módulos citados

O tempo de cada classe fica em tests/.tempos.json (fora do git) e ordena a próxima rodada. Código de saída: 0 se tudo
passou, 1 se algo falhou (a saída das classes que falharam é mostrada inteira).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TESTES = RAIZ / "tests"
TEMPOS = TESTES / ".tempos.json"
# módulos que rodam num processo só: as classes dividem um preparo caro (test_layout_verificador gera o protótipo uma
# vez para todas) e, separadas, regravariam o mesmo arquivo ao mesmo tempo
JUNTOS = {"test_layout_verificador"}


def _classes(suite, saida):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            _classes(t, saida)
        elif isinstance(t, unittest.loader._FailedTest):           # módulo que nem importa: vira uma "classe" para mostrar o erro
            saida.setdefault(t.id().rsplit(".", 1)[-1], 0)
        else:
            mod_cls = t.id().rsplit(".", 1)[0]
            if mod_cls.split(".")[0] in JUNTOS:
                mod_cls = mod_cls.split(".")[0]
            saida[mod_cls] = saida.get(mod_cls, 0) + 1
    return saida


def listar(modulos):
    sys.path[:0] = [str(TESTES), str(RAIZ)]
    os.chdir(TESTES)
    suite = unittest.defaultTestLoader.discover(str(TESTES), top_level_dir=str(TESTES))
    classes = _classes(suite, {})
    if modulos:
        classes = {k: v for k, v in classes.items() if k.split(".")[0] in modulos}
    return classes


def rodar(classe, env):
    t0 = time.perf_counter()
    r = subprocess.run([sys.executable, "-m", "unittest", classe], cwd=TESTES, env=env, capture_output=True)
    saida = r.stderr.decode("utf-8", "replace") + r.stdout.decode("utf-8", "replace")
    m = re.search(r"Ran (\d+) tests?", saida)
    pulados = re.search(r"skipped=(\d+)", saida)
    return classe, r.returncode, time.perf_counter() - t0, int(m.group(1)) if m else 0, int(pulados.group(1)) if pulados else 0, saida


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("modulos", nargs="*", help="módulos de teste (padrão: todos)")
    ap.add_argument("--rapido", action="store_true", help="sorteios com 5 sementes (dia a dia)")
    ap.add_argument("-j", "--processos", type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)))
    a = ap.parse_args(argv)

    classes = listar(a.modulos)
    try:
        tempos = json.loads(TEMPOS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        tempos = {}
    ordem = sorted(classes, key=lambda c: (-tempos.get(c, 1.0), c))   # as mais demoradas primeiro
    env = dict(os.environ, PYTHONIOENCODING="utf-8", FIACAO_TESTES_RAPIDOS="1" if a.rapido else "0")

    t0 = time.perf_counter()
    total = pulados = 0
    falhas = []
    with ThreadPoolExecutor(max_workers=a.processos) as ex:
        for f in as_completed([ex.submit(rodar, c, env) for c in ordem]):
            classe, codigo, dur, n, p, saida = f.result()
            tempos[classe] = round(dur, 2)
            total += n
            pulados += p
            if codigo != 0:
                falhas.append((classe, saida))
                print(f"FALHOU  {classe} ({dur:.1f} s)", flush=True)
    dur = time.perf_counter() - t0
    try:
        TEMPOS.write_text(json.dumps(dict(sorted(tempos.items())), indent=1), encoding="utf-8")
    except OSError:
        pass
    for classe, saida in falhas:
        print(f"\n{'=' * 70}\n{classe}\n{'=' * 70}\n{saida.rstrip()}")
    modo = "rápida" if a.rapido else "completa"
    print(f"\nRodada {modo}: {total} testes em {dur:.0f} s com {a.processos} processos; {pulados} pulados; "
          + ("OK" if not falhas else f"{len(falhas)} classe(s) com falha"))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
