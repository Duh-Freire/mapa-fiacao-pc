"""Linha de comando do extrator de conectores.

    python -m tools.extrator_pdf manual.pdf --pagina 4 --placa-mm 244x244 [--nomes A,B,...] [--estilo auto] -o saida.json
                                 [--revisao saida.html] [--gabarito gabarito.json]

Código de saída: 0 gravado; 1 gravado, mas algum nome de `--nomes` não foi achado; 2 entrada inválida.
"""
import argparse
import json
import re
import sys
from pathlib import Path

from .extrator import extrair, comparar_gabarito
from .leitor import Documento, ErroPdf


def _placa(texto):
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*[xX×]\s*(\d+(?:[.,]\d+)?)\s*", texto)
    if not m:
        raise argparse.ArgumentTypeError("use LARGURAxALTURA em mm, ex.: 244x244")
    return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))


def _ler_gabarito(caminho):
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if isinstance(dados, dict) and isinstance(dados.get("conectores"), dict):
        dados = dados["conectores"]
    return {str(k): [float(v[0]), float(v[1])] for k, v in dados.items()}


def main(argv=None, saida=None):
    saida = saida or sys.stdout
    ap = argparse.ArgumentParser(prog="python -m tools.extrator_pdf",
                                 description="Extrai a posição dos conectores da página de layout de um manual de placa-mãe (PDF).")
    ap.add_argument("manual", help="PDF do manual")
    ap.add_argument("--pagina", type=int, required=True, help="página do PDF com o layout (1 = primeira)")
    ap.add_argument("--placa-mm", type=_placa, required=True, help="tamanho da placa, ex.: 244x244 (largura x altura em mm)")
    ap.add_argument("--nomes", help="nomes dos conectores separados por vírgula (padrão: todo rótulo ^[A-Z][A-Z0-9_]{2,}$)")
    ap.add_argument("--estilo", choices=("auto", "setas", "numerado"), default="auto",
                    help="estilo do desenho: setas (Gigabyte), numerado (ASUS: círculos numerados e serigrafia) ou auto")
    ap.add_argument("-o", "--saida", required=True, help="JSON de saída")
    ap.add_argument("--revisao", help="HTML de revisão a gerar")
    ap.add_argument("--gabarito", help="JSON com nome -> [x_mm, y_mm] para comparar")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    nomes = [n.strip() for n in args.nomes.split(",") if n.strip()] if args.nomes else None
    try:
        doc = Documento.abrir(args.manual)
        ex = extrair(doc, args.pagina, args.placa_mm, nomes, args.estilo)
        gab = _ler_gabarito(args.gabarito) if args.gabarito else None
    except (ErroPdf, OSError, ValueError, KeyError, IndexError, json.JSONDecodeError) as e:
        print("erro: %s" % e, file=sys.stderr)
        return 2
    dados = ex.como_dict(Path(args.manual).name)
    if gab is not None:
        dados["comparacao_gabarito"] = comparar_gabarito(ex, gab)
    Path(args.saida).write_text(json.dumps(dados, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
    if args.revisao:
        from tools import pdf_vetor_svg
        pg = doc.pagina(args.pagina)
        svg, _ = pdf_vetor_svg.converter(pg.conteudo(), pg.mediabox, 2)
        from .revisao import gerar_html
        Path(args.revisao).write_text(gerar_html(ex, svg, Path(args.manual).name, gab), encoding="utf-8", newline="\n")
    achados = [c for c in dados["conectores"] if c["achado"]]
    print("%d conector(es) achado(s) de %d rótulo(s); confiança alta=%d media=%d baixa=%d"
          % (len(achados), len(dados["conectores"]),
             *(sum(1 for c in achados if c["confianca"] == k) for k in ("alta", "media", "baixa"))), file=saida)
    if dados["nao_achados"]:
        print("não achados: %s" % ", ".join(dados["nao_achados"]), file=saida)
    return 1 if (nomes and dados["nao_achados"]) else 0
