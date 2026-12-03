"""Monta, numa pasta nova, o repositório público do acervo (só dados), pronto para `git init` (etapa 2).

    python tools/montar_repo_acervo.py DESTINO [--licenca cc-by-4.0 (padrão)|odbl] [--repo-skill DONO/NOME]

O que vai:
- `pecas/`: as fichas de catalog/*.json, como estão (sem bloco curadoria = semente, vale como curado).
- `contribuicoes/`: onde cada pull request deixa um pacote gerado por `python -m fiacao contribuir`.
- `.github/workflows/`: validação automática, sem revisor humano (decisão de 03/12/2026). Os três fluxos baixam o
  código da skill do repositório público dela.
  - `validar.yml`: roda `acervo validar`, `acervo indice --conferir` e `acervo analisar` (normas, física e acervo) em
    cada pacote novo.
  - `juntar.yml`: junta sozinho o pull request aprovado que só acrescenta pacotes.
  - `incorporar.yml`: incorpora cada pacote, publica a versão nova do índice e faz o commit.
- README, CONTRIBUTING, a licença dos dados e os documentos jurídicos de docs/legal/.

O que nunca vai: catalog/arte (desenho do fabricante), dados_locais/ (manuais, fotos), builds, nomes.

Licença dos dados: CC BY 4.0, decidida em 02/12/2026 (docs/ESTRATEGIA_GLOBAL.md §8); é o padrão do terminal.
`montar(..., licenca=None)` ainda sai com LICENCA_PENDENTE.md. Nada aqui publica nada.
"""
from __future__ import annotations

import argparse
import shutil
from datetime import date
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from fiacao import acervo, acervo_remoto, doacao  # noqa: E402

LICENCAS = {
    "cc-by-4.0": ("Creative Commons Attribution 4.0 International (CC BY 4.0)",
                  "https://creativecommons.org/licenses/by/4.0/legalcode"),
    "odbl": ("Open Database License (ODbL) v1.0", "https://opendatacommons.org/licenses/odbl/1-0/"),
}

WORKFLOW = """name: validar
on:
  pull_request:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  validar:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          path: acervo
          fetch-depth: 0
      - uses: actions/checkout@v4
        with:
          repository: __REPO_SKILL__
          path: skill
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Pecas do acervo
        working-directory: skill
        run: python -m fiacao acervo validar ../acervo/pecas
      - name: Indice em dia (versao e SHA-256 que a skill baixa)
        working-directory: skill
        run: python -m fiacao acervo indice ../acervo/pecas --conferir
      - name: Analise automatica dos pacotes novos (normas, fisica e acervo)
        working-directory: skill
        env:
          BASE_REF: ${{ github.base_ref }}
        run: |
          set -eo pipefail
          if [ -n "$BASE_REF" ]; then
            novos=$(git -C ../acervo diff --name-only --diff-filter=AM "origin/$BASE_REF"...HEAD -- 'contribuicoes/*.json')
          else
            novos=""
          fi
          for p in $novos; do
            echo "### $p" >> "$GITHUB_STEP_SUMMARY"
            python -m fiacao acervo analisar ../acervo/pecas --pacote "../acervo/$p" 2>&1 | tee -a "$GITHUB_STEP_SUMMARY"
          done
"""

# Junta sozinho o pull request aprovado pela análise, se ele só traz pacotes novos em contribuicoes/.
# Não baixa nem roda o código do pull request; --match-head-commit impede juntar um commit que não foi analisado.
WORKFLOW_JUNTAR = """name: juntar
on:
  workflow_run:
    workflows: [validar]
    types: [completed]
permissions:
  contents: write
  pull-requests: write
jobs:
  juntar:
    if: github.event.workflow_run.event == 'pull_request' && github.event.workflow_run.conclusion == 'success'
    runs-on: ubuntu-latest
    steps:
      - name: Juntar se o pull request so traz pacotes novos
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          REPO: ${{ github.repository }}
          SHA: ${{ github.event.workflow_run.head_sha }}
        run: |
          set -e
          pr=$(gh pr list -R "$REPO" --state open --json number,headRefOid --jq ".[] | select(.headRefOid==\\"$SHA\\") | .number")
          if [ -z "$pr" ]; then echo "Nenhum pull request aberto com $SHA"; exit 0; fi
          outros=$(gh pr view "$pr" -R "$REPO" --json files --jq '.files[].path | select(test("^contribuicoes/[a-z0-9][a-z0-9_.-]*[.]json$") | not)')
          if [ -n "$outros" ]; then echo "Fica para o mantenedor (mexe em: $outros)"; exit 0; fi
          gh pr merge "$pr" -R "$REPO" --squash --match-head-commit "$SHA"
"""

# Depois de juntar: incorpora cada pacote, move para incorporadas/ (ou recusadas/), grava a versão nova do índice
# e publica. É a partir daqui que `python -m fiacao acervo atualizar` entrega a peça a todos os usuários.
WORKFLOW_INCORPORAR = """name: incorporar
on:
  push:
    branches: [main]
    paths: ['contribuicoes/*.json']
  workflow_dispatch:
permissions:
  contents: write
concurrency:
  group: incorporar
  cancel-in-progress: false
jobs:
  incorporar:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          path: acervo
      - uses: actions/checkout@v4
        with:
          repository: __REPO_SKILL__
          path: skill
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - name: Incorporar os pacotes e publicar a versao nova
        working-directory: acervo
        run: |
          set -eo pipefail
          novos=$(ls contribuicoes/*.json 2>/dev/null || true)
          if [ -z "$novos" ]; then exit 0; fi
          mkdir -p contribuicoes/incorporadas contribuicoes/recusadas
          for p in $novos; do
            echo "### $p" >> "$GITHUB_STEP_SUMMARY"
            if (cd ../skill && python -m fiacao acervo incorporar ../acervo/pecas --pacote "../acervo/$p") 2>&1 | tee -a "$GITHUB_STEP_SUMMARY"; then
              git mv "$p" contribuicoes/incorporadas/
            else
              git mv "$p" contribuicoes/recusadas/
            fi
          done
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          if git diff --quiet -- pecas; then
            msg="Contribuicoes analisadas: nenhuma peca mudou"
          else
            versao="$(date -u +%Y.%m.%d).${{ github.run_number }}"
            (cd ../skill && python -m fiacao acervo indice ../acervo/pecas --versao "$versao")
            msg="Acervo $versao: contribuicoes incorporadas automaticamente"
          fi
          git add -A pecas indice.json contribuicoes
          git commit -m "$msg"
          git push
"""

README = """# PC wiring map: parts library (data only)

Open parts library of the [PC wiring map skill](https://github.com/__REPO_SKILL__): ports, checked electrical values,
measurements and connector coordinates of motherboards, power supplies, coolers, cases and graphics cards.

- **Facts only:** each part is a JSON file in `pecas/` with its sources (manual, page). No manufacturer drawings, no
  copied manual text, no photos.
- **Grows with real builds:** someone builds a PC with the skill, checks it and signs it off, then runs
  `python -m fiacao contribuir`. The package goes here by pull request.
- **Automatic validation:** every package is checked by the CI with no human in the loop. The checks cross the
  data with:
  - **connector standards:** ATX, PCIe CEM, USB and Intel 4-pin PWM;
  - **physics:** possible voltages, currents and sizes, and whether each connector lies inside the board;
  - **the library itself:** values far from what similar parts have.

  An accepted package is merged and incorporated automatically, and a new versioned `indice.json` is published.
- **Confidence levels** (`curadoria` block): `pendente` (one build), `confirmado` (2 or more matching builds),
  `curado` (3 or more matching builds with no warning and a manufacturer source, promoted automatically as
  `verificacao-automatica`, or reviewed by a person), `divergente` (builds disagree: the skill does not use the data).
  A part without the block is seed data checked by the maintainer and counts as `curado`.

See CONTRIBUTING.md. License of the data: see LICENSE.md.

## Em português

Acervo aberto da skill: portas, valores elétricos conferidos, medidas e coordenadas das peças. Cresce com montagens
reais: quem monta, confere e assina o aceite roda `python -m fiacao contribuir` e manda o pacote por pull request.
A validação é automática: a CI cruza os dados com as normas, com a física e com o próprio acervo, junta o que passa,
incorpora e publica a versão nova. Níveis: pendente (1 montagem), confirmado (2 ou mais iguais), curado (3 ou mais
iguais sem alerta e com fonte do fabricante, automático), divergente (não usado).
"""

CONTRIBUTING = """# Contributing / Como contribuir

1. Build the PC with the skill, check it, and sign off (`python -m fiacao aceite ... --concordo`).
2. Create the package: `python -m fiacao contribuir --de-build build.json --componente mb -o my-board.json`.
   It carries only part data and the SHA-256 of the sign-off; never your name, the build, photos or local files.
   Read the file before sending.
3. Open a pull request that only adds the file to `contribuicoes/`.
   - **Checks:** the CI runs `python -m fiacao acervo analisar` against the connector standards, physics and the
     library.
   - **Accepted:** the pull request is merged automatically, the part is incorporated and a new version is published
     (users get it with `python -m fiacao acervo atualizar`).
   - **Refused:** the CI explains why.
4. A pull request that changes anything else waits for the maintainer.

By opening the pull request you accept the contribution terms (`legal/CONTRIBUTION_TERMS.md`): the data is licensed under
CC BY 4.0, it is yours or public facts, and it carries no personal data.

Optional human review: `python -m fiacao acervo curar pecas --peca <file> --revisor <handle>` (add `--adotar <sha>` to
keep the data of a divergent build). The handle is public.

Rules: a store page is never a source for an electrical value; manufacturer research needs the user's confirmation;
one build counts once; at most 20 parts per package.

---

1. Monte com a skill, confira e assine o aceite.
2. Gere o pacote com `python -m fiacao contribuir` (só dados da peça e o SHA-256 do aceite) e leia antes de enviar.
3. Abra um pull request que só acrescenta o arquivo em `contribuicoes/`.
   - **Análise:** a CI cruza com as normas, a física e o acervo.
   - **Aceito:** o pull request é juntado sozinho, a peça é incorporada e a versão nova é publicada (quem usa a skill
     recebe com `acervo atualizar`).
   - **Recusado:** a CI explica o motivo.
4. Ao abrir o pull request você aceita o termo de contribuição (`legal/TERMO_DE_CONTRIBUICAO.md`). Termos, privacidade e
   aviso de marcas: pasta `legal/`.
"""

PENDENTE = """# Licença dos dados: a definir

Escolha do mantenedor antes de publicar (docs/ESTRATEGIA_GLOBAL.md §8): CC BY 4.0 ou ODbL.
Gere de novo com `python tools/montar_repo_acervo.py DESTINO --licenca cc-by-4.0` (ou `odbl`).
Não publique este repositório sem licença: sem ela ninguém pode reutilizar os dados.
"""


def montar(destino: Path, licenca: str | None, repo_skill: str, versao: str = "2026.12.02") -> list[str]:
    if destino.exists() and any(destino.iterdir()):
        raise SystemExit(f"A pasta {destino} já existe e não está vazia: escolha uma pasta nova.")
    pecas = destino / "pecas"
    pecas.mkdir(parents=True)
    for arq in sorted((RAIZ / "catalog").glob("*.json")):
        shutil.copyfile(arq, pecas / arq.name)
    for sub in ("contribuicoes", "contribuicoes/incorporadas", "contribuicoes/recusadas"):
        (destino / sub).mkdir(parents=True, exist_ok=True)
        (destino / sub / ".gitkeep").write_bytes(b"")
    wf = destino / ".github" / "workflows"
    wf.mkdir(parents=True)
    for nome, texto in (("validar.yml", WORKFLOW), ("juntar.yml", WORKFLOW_JUNTAR), ("incorporar.yml", WORKFLOW_INCORPORAR)):
        (wf / nome).write_bytes(texto.replace("__REPO_SKILL__", repo_skill).encode("utf-8"))
    # botão "Sponsor" também no acervo (gerado na skill por tools/preparar_doacao.py, se a doação estiver configurada)
    if (RAIZ / ".github" / "FUNDING.yml").is_file():
        shutil.copyfile(RAIZ / ".github" / "FUNDING.yml", destino / ".github" / "FUNDING.yml")
    # documentos jurídicos (docs/legal/ da skill, pt-BR e inglês) vão inteiros para legal/
    origem_legal = RAIZ / "docs" / "legal"
    if origem_legal.is_dir():
        (destino / "legal").mkdir()
        for arq in sorted(origem_legal.glob("*.md")):
            shutil.copyfile(arq, destino / "legal" / arq.name)
    leia = README.replace("__REPO_SKILL__", repo_skill)
    # seção de apoio (Pix com QR Code, GitHub Sponsors), igual à da skill, se a doação estiver configurada
    canais, _ = doacao.ler_config()
    if doacao.tem_canal(canais):
        qr_origem = RAIZ / doacao.QR_SVG
        if "pix" in canais and qr_origem.is_file():
            (destino / "doacao").mkdir()
            shutil.copyfile(qr_origem, destino / "doacao" / "pix_qr.svg")
        leia += ("\n" + doacao.bloco_fim(canais, True, "doacao/pix_qr.svg") + "\n---\n\n"
                 + doacao.bloco_fim(canais, False, "doacao/pix_qr.svg"))
    (destino / "README.md").write_bytes(leia.encode("utf-8"))
    (destino / "CONTRIBUTING.md").write_bytes(CONTRIBUTING.encode("utf-8"))
    (destino / ".gitignore").write_bytes(b"__pycache__/\n*.pyc\n")
    # o indice.json guarda o SHA-256 dos bytes de cada peça: checkout com CRLF (Windows) mudaria o hash
    (destino / ".gitattributes").write_bytes(b"* text=auto eol=lf\n")
    avisos = []
    if licenca:
        nome, url = LICENCAS[licenca]
        (destino / "LICENSE.md").write_bytes(
            (f"# License\n\nThe data in `pecas/` is licensed under the {nome}.\nFull text: {url}\n\n"
             "Attribution: \"PC wiring map parts library (mapa-fiacao-pc) contributors\", with a link to this "
             "repository.\n").encode("utf-8"))
    else:
        (destino / "LICENCA_PENDENTE.md").write_bytes(PENDENTE.encode("utf-8"))
        avisos.append("Licença dos dados a definir: a pasta saiu com LICENCA_PENDENTE.md (não publique assim).")
    if "DONO/" in repo_skill:
        avisos.append("Repositório da skill não informado (--repo-skill): troque DONO/mapa-fiacao-pc no workflow e no README.")
    if not (destino / "legal").is_dir():
        avisos.append("Sem docs/legal/: o repositório saiu sem termos, privacidade e termo de contribuição (não publique assim).")
    else:
        avisos.append("Ao publicar, ligue Settings > Code security > Private vulnerability reporting: é o canal sigiloso "
                      "(dado pessoal, retirada, segurança) que os documentos de legal/ citam.")
    cod, linhas, erros = acervo.validar_acervo(pecas)
    if cod:
        raise SystemExit("\n".join(erros))
    cod, linhas_idx, erros = acervo_remoto.comando_indice(pecas, versao, False)
    if cod:
        raise SystemExit("\n".join(erros))
    return linhas + linhas_idx + avisos


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("destino")
    ap.add_argument("--licenca", choices=sorted(LICENCAS), default="cc-by-4.0")
    ap.add_argument("--repo-skill", default="DONO/mapa-fiacao-pc", help="DONO/NOME do repositório público da skill")
    ap.add_argument("--versao", default=date.today().strftime("%Y.%m.%d"), help="versão inicial do acervo (indice.json)")
    a = ap.parse_args(argv)
    for linha in montar(Path(a.destino), a.licenca, a.repo_skill, a.versao):
        print(linha)
    print(f"Repositório do acervo montado em {a.destino}. Nada foi publicado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
