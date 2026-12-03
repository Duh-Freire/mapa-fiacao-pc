"""Confere config/doacao.json e prepara tudo o que mostra a doação na página do GitHub e nos catálogos de skills.

Uso: python tools/preparar_doacao.py [--conferir]
Grava (ou apaga, sem canal):
- .github/FUNDING.yml: botão "Sponsor" do GitHub (Sponsors e, com `repo_github`, link para a seção do README);
- docs/doacao/pix_qr.svg: QR Code do Pix copia e cola;
- README.md (inglês) e README.pt-BR.md: selos e chamada no topo, seção completa no fim (entre marcadores <!-- doacao... -->);
- SKILL.md: seção curta no fim (entre marcadores).
--conferir: não grava nada; código 1 se algum arquivo estiver desatualizado.
Códigos: 0 ok, 1 erro na configuração (ou desatualizado), 3 nenhum canal preenchido.
"""
import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fiacao import doacao, qr  # noqa: E402

MARCAS = {"topo": ("<!-- doacao-topo:inicio -->", "<!-- doacao-topo:fim -->"),
          "fim": ("<!-- doacao:inicio -->", "<!-- doacao:fim -->")}


def com_bloco(texto: str, marca: str, novo: str) -> str:
    ini, fim = MARCAS[marca]
    i, f = texto.index(ini), texto.index(fim)
    return texto[:i + len(ini)] + "\n" + novo + texto[f:]


def alvos(raiz: Path, canais: dict) -> dict[Path, str | None]:
    """Arquivo -> conteúdo esperado (None = não deve existir)."""
    out: dict[Path, str | None] = {
        raiz / ".github" / "FUNDING.yml": doacao.funding_yml(canais),
        raiz / doacao.QR_SVG: qr.svg(canais["pix_cc"], titulo="QR Code Pix") if "pix" in canais else None,
    }
    for nome, ingles in (("README.pt-BR.md", False), ("README.md", True)):
        arq = raiz / nome
        t = arq.read_text(encoding="utf-8")
        t = com_bloco(t, "topo", doacao.bloco_topo(canais, ingles))
        out[arq] = com_bloco(t, "fim", doacao.bloco_fim(canais, ingles))
    skill = raiz / "SKILL.md"
    if skill.exists():
        out[skill] = com_bloco(skill.read_text(encoding="utf-8"), "fim", doacao.bloco_skill(canais))
    return out


def main(argv=None, raiz: Path = RAIZ) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conferir", action="store_true")
    a = ap.parse_args(argv)
    canais, erros = doacao.ler_config(raiz / "config" / "doacao.json")
    for e in erros:
        print("ERRO:", e)
    if erros:
        return 1
    desatualizados = []
    for arq, esperado in alvos(raiz, canais).items():
        atual = arq.read_text(encoding="utf-8") if arq.exists() else None
        if atual == esperado:
            continue
        desatualizados.append(arq.relative_to(raiz).as_posix())
        if a.conferir:
            continue
        if esperado is None:
            arq.unlink()
        else:
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_bytes(esperado.encode("utf-8"))
    if a.conferir and desatualizados:
        print("Desatualizado(s):", ", ".join(desatualizados), "(rode python tools/preparar_doacao.py)")
        return 1
    if not doacao.tem_canal(canais):
        print("Nenhum canal de doação em config/doacao.json: nenhum aviso, selo, QR ou seção de apoio.")
        return 3
    if "pix" in canais and "repo" not in canais:
        print("Aviso: sem repo_github, o botão Sponsor do GitHub não leva ao Pix (preencha depois de criar o repositório).")
    print("Doação pronta:", ", ".join(k for k in ("pix", "sponsors", "repo") if k in canais),
          "| atualizado(s):", ", ".join(desatualizados) or "nada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
