"""Gera os mapas e relatórios de exemplo num idioma e lista os textos sem tradução.

Uso: python tools/checar_traducao.py [--regiao US] [--sinteticos 20]
Saída: os textos em português que passaram por `tr` sem tradução (um por linha) e o total. Código 1 se faltar algum.
"""
import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests")]

from fiacao import i18n, regiao, report, rules  # noqa: E402
from fiacao.layout import pagina  # noqa: E402
from fiacao.util import canonicalizar, ler_json  # noqa: E402

EXEMPLOS = ["exemplos/teste_e2e/build_aceito.json", "exemplos/teste_e2e_2/build_aceito.json",
            "exemplos/pc_real/build_aceito.json", "exemplos/pc_real/build_preliminar.json", "fixtures/sky_two_aceito.json"]


def casos(n_sint):
    import sintetico
    out = [(f, ler_json(RAIZ / f)) for f in EXEMPLOS]
    out += [(f"sint-{s}", sintetico.build_sintetico(s)) for s in range(n_sint)]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--regiao", default="US")
    ap.add_argument("--sinteticos", type=int, default=20)
    a = ap.parse_args()
    i18n.faltando.clear()
    with regiao.usar(a.regiao):
        for nome, b in casos(a.sinteticos):
            pagina.gerar_com_info(b)
            report.para_markdown(report.montar_dados(canonicalizar(b)))
            rules.avaliar(canonicalizar(b))
    for t in sorted(i18n.faltando):
        print(repr(t))
    print(f"faltam {len(i18n.faltando)} texto(s)", file=sys.stderr)
    return 1 if i18n.faltando else 0


if __name__ == "__main__":
    sys.exit(main())
