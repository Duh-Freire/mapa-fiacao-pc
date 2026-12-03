"""Placar do extrator: roda cada manual e compara com as coordenadas conferidas do catálogo.

Uso: python tools/placar_extrator.py [saida.json]
Certo: centro a até 5 mm do catálogo. Errado: achado mais longe. Faltou: não achado.
Os manuais ficam em dados_locais/manuais/ (fora do git): placa sem manual é pulada. A ASRock B450M-HDV R4.0 fica na
lista como "faltou" de propósito: o desenho dela não tem texto (rótulos em contorno) e só OCR resolveria.
"""
import contextlib
import io
import json
import math
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from tools.extrator_pdf import cli  # noqa: E402

PLACAS = [  # ficha, manual, página, placa_mm
    ("gigabyte_b550m-aorus-elite", "gigabyte_b550m-aorus-elite_rev1201.pdf", 4, "244x244"),
    ("asus_tuf-gaming-b550m-plus", "asus_tuf-gaming-b550m-plus_E17265.pdf", 11, "244x244"),
    ("asus_tuf-gaming-b650m-e-wifi", "asus_tuf-gaming-b650m-e-wifi_E23366.pdf", 12, "244x244"),
    ("asus_tuf-gaming-a520m-plus", "asus_tuf-gaming-a520m-plus_E16798.pdf", 9, "244x244"),
    ("msi_a520m-a-pro", "msi_a520m-a-pro.pdf", 7, "200x236"),
    ("msi_b550m-pro-vdh-wifi", "msi_b550m-pro-vdh-wifi.pdf", 26, "244x244"),
    ("msi_pro-b760m-a-wifi", "msi_pro-b760m-a-wifi.pdf", 27, "244x244"),
    ("gigabyte_b650m-gaming-wifi", "gigabyte_b650m-gaming-wifi_1302.pdf", 4, "225x240"),
    ("gigabyte_a520m-ds3h-v2", "gigabyte_a520m-ds3h-v2_1101.pdf", 4, "244x244"),
    ("gigabyte_h610m-k-ddr4", "gigabyte_h610m-k-ddr4_1001.pdf", 4, "185x226"),
    ("asrock_b450m-hdv-r4.0", "asrock_b450m-hdv-r4.0.pdf", 11, "201x230"),
]
TOL = 5.0


def disponiveis():
    return [p for p in PLACAS if (RAIZ / "dados_locais" / "manuais" / p[1]).is_file() and (RAIZ / "catalog" / f"{p[0]}.json").is_file()]


def rodar(ficha, manual, pagina, placa):
    cat = json.load(open(RAIZ / "catalog" / f"{ficha}.json", encoding="utf-8"))
    gab = {p["nome"]: (p["coordenadas"]["x"], p["coordenadas"]["y"]) for p in cat["portas"] if p.get("coordenadas")}
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "x.json"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                cli.main([str(RAIZ / "dados_locais" / "manuais" / manual), "--pagina", str(pagina), "--placa-mm", placa,
                          "--nomes", ",".join(gab), "-o", str(out)])
            except SystemExit:
                pass
            except Exception as e:  # noqa: BLE001
                return {"erro": f"{type(e).__name__}: {e}", "n": len(gab)}
        if not out.exists():
            return {"erro": "sem saída", "n": len(gab)}
        ex = json.load(open(out, encoding="utf-8"))
    linhas = {}
    for r in ex["conectores"]:
        if r["nome"] not in gab:
            continue
        c = r.get("coordenadas")
        if not c:
            linhas[r["nome"]] = ("faltou", r["confianca"], None)
            continue
        d = math.hypot(c["x"] - gab[r["nome"]][0], c["y"] - gab[r["nome"]][1])
        linhas[r["nome"]] = ("certo" if d <= TOL else "errado", r["confianca"], round(d, 1))
    return {"n": len(gab), "linhas": linhas}


def main():
    total = {"certo": 0, "errado": 0, "faltou": 0, "errado_alta": 0, "certo_alta": 0, "n": 0}
    saida = {}
    for ficha, manual, pagina, placa in disponiveis():
        r = rodar(ficha, manual, pagina, placa)
        saida[ficha] = r
        total["n"] += r["n"]
        if "erro" in r:
            total["faltou"] += r["n"]
            print(f"{ficha:32s} ERRO {r['erro'][:70]}")
            continue
        cont = {"certo": 0, "errado": 0, "faltou": 0}
        for nome, (sit, conf, d) in r["linhas"].items():
            cont[sit] += 1
            total[sit] += 1
            if sit == "errado" and conf == "alta":
                total["errado_alta"] += 1
            if sit == "certo" and conf == "alta":
                total["certo_alta"] += 1
        cont["faltou"] += r["n"] - len(r["linhas"])
        total["faltou"] += r["n"] - len(r["linhas"])
        erros = ", ".join(f"{n}({c},{d})" for n, (s, c, d) in r["linhas"].items() if s != "certo")
        print(f"{ficha:32s} {cont['certo']:2d}/{r['n']:2d} certos  {erros}")
    print("TOTAL", total)
    if len(sys.argv) > 1:
        json.dump(saida, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
