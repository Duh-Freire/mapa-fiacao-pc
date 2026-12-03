"""Pedido de doação, discreto e voluntário (Pix e GitHub Sponsors).

Regras (docs/legal/TERMOS_DE_USO.md, seção 9, e docs/DOACAO.md):
- no terminal (e, repassado pelo agente, no chat) só depois de um mapa gerado com aceite válido e sem ERRO;
  nunca no mapa, no relatório nem no PDF;
- na 1ª vez e depois a cada `INTERVALO` mapas; o contador fica só nesta máquina (`dados_locais/doacao.json`);
- `python -m fiacao doacao` mostra os canais e o QR Code a qualquer hora (pedido explícito, sem contador);
- nada de rede, nada de rastreio, nada bloqueado ou liberado por doar;
- desliga com a variável de ambiente `FIACAO_SEM_DOACAO=1`;
- sem canal preenchido em `config/doacao.json`, não mostra nada e não grava contador.
"""
import json
import os
import re
from pathlib import Path

from . import catalog, pix
from .i18n import tr

CONFIG = catalog.RAIZ / "config" / "doacao.json"
CONTADOR = catalog.RAIZ / "dados_locais" / "doacao.json"
QR_SVG = "docs/doacao/pix_qr.svg"  # caminho relativo à raiz da skill (e do repositório publicado)
INTERVALO = 10
NOME_PADRAO = "MAPA FIACAO PC"
CIDADE_PADRAO = "BRASIL"
# chave aleatória do Pix (EVP): UUID; nunca CPF, CNPJ, e-mail ou telefone, para não expor dado pessoal
RE_PIX_ALEATORIA = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
RE_USUARIO_GITHUB = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
RE_REPO_GITHUB = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}/[A-Za-z0-9._-]{1,100}$")


def ler_config(arquivo: Path | None = None) -> tuple[dict, list[str]]:
    """Devolve (canais válidos, erros). Canais: pix, pix_cc (copia e cola), sponsors, repo. Sem arquivo: nada."""
    try:
        bruto = json.loads((arquivo or CONFIG).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, []
    except (OSError, ValueError) as exc:
        return {}, [tr("config/doacao.json ilegível: {exc}", exc=exc)]
    canais, erros = {}, []
    chave = str(bruto.get("pix_chave_aleatoria") or "").strip().lower()
    if chave:
        if RE_PIX_ALEATORIA.match(chave):
            canais["pix"] = chave
            canais["pix_cc"] = pix.copia_e_cola(chave, str(bruto.get("pix_nome_no_qr") or NOME_PADRAO),
                                                str(bruto.get("pix_cidade_no_qr") or CIDADE_PADRAO))
        else:
            erros.append(tr("Pix: use só chave aleatória (formato 1234abcd-...); CPF, e-mail ou telefone expõem dado pessoal."))
    usuario = str(bruto.get("github_sponsors") or "").strip().lstrip("@")
    if usuario:
        if RE_USUARIO_GITHUB.match(usuario):
            canais["sponsors"] = usuario
        else:
            erros.append(tr("GitHub Sponsors: nome de usuário inválido: {u}", u=usuario))
    repo = str(bruto.get("repo_github") or "").strip().strip("/")
    if repo:
        if RE_REPO_GITHUB.match(repo):
            canais["repo"] = repo
        else:
            erros.append(tr("repo_github: use DONO/NOME (ex.: fulano/mapa-fiacao-pc): {r}", r=repo))
    return canais, erros


def tem_canal(canais: dict) -> bool:
    return "pix" in canais or "sponsors" in canais


def desligado() -> bool:
    return os.environ.get("FIACAO_SEM_DOACAO") == "1"


def linhas(canais: dict) -> list[str]:
    if not tem_canal(canais):
        return []
    out = [tr("Se este projeto te ajudou, considere apoiar o desenvolvimento (voluntário, qualquer valor):")]
    if "pix" in canais:
        out.append("  " + tr("Pix (chave aleatória): {chave}", chave=canais["pix"]))
        out.append("  " + tr("Pix copia e cola: {codigo}", codigo=canais["pix_cc"]))
    if "sponsors" in canais:
        out.append("  " + tr("GitHub Sponsors (apoio pelo GitHub, com cartão): {url}",
                             url=f"https://github.com/sponsors/{canais['sponsors']}"))
    out.append(tr("  (QR Code: python -m fiacao doacao · desligar este aviso: FIACAO_SEM_DOACAO=1)"))
    return out


def _vez(contador: Path) -> int:
    try:
        n = int(json.loads(contador.read_text(encoding="utf-8")).get("mapas", 0))
    except (OSError, ValueError, AttributeError, TypeError):
        n = 0
    n += 1
    try:
        contador.parent.mkdir(parents=True, exist_ok=True)
        contador.write_text(json.dumps({"mapas": n}) + "\n", encoding="utf-8")
    except OSError:
        pass  # sem gravar, o aviso só aparece na 1ª vez de cada execução: aceitável
    return n


def aviso(config: Path | None = None, contador: Path | None = None) -> list[str]:
    """Linhas para o terminal depois de um mapa bom, ou [] (desligado, sem canal ou fora da vez)."""
    if desligado():
        return []
    canais, _ = ler_config(config)
    if not tem_canal(canais):
        return []
    n = _vez(contador or CONTADOR)
    return linhas(canais) if n % INTERVALO == 1 else []


def funding_yml(canais: dict) -> str | None:
    """Conteúdo de .github/FUNDING.yml (botão "Sponsor" do repositório), ou None sem canal.

    O Pix entra como link `custom` para a seção de apoio do README.md em inglês, a página de entrada do repositório
    (precisa de `repo_github`)."""
    linhas_yml = []
    if "sponsors" in canais:
        linhas_yml.append(f"github: [{canais['sponsors']}]")
    if "pix" in canais and "repo" in canais:
        linhas_yml.append(f'custom: ["https://github.com/{canais["repo"]}#support-the-project"]')
    return "\n".join(linhas_yml) + "\n" if linhas_yml else None


# ---- textos dos READMEs (gerados por tools/preparar_doacao.py; ficam entre marcadores) ----

def bloco_topo(canais: dict, ingles: bool) -> str:
    if not tem_canal(canais):
        return ""
    if ingles:
        selos = []
        if "sponsors" in canais:
            selos.append("[![GitHub Sponsors](https://img.shields.io/badge/GitHub_Sponsors-support-EA4AAA)](#support-the-project)")
        if "pix" in canais:
            selos.append("[![Pix](https://img.shields.io/badge/Pix_(Brazil)-support-32BCAD)](#support-the-project)")
        return (" ".join(selos) + "\n\n> **Free and open source.** If the map saved you time or a burnt part, "
                "[support the project](#support-the-project): any amount helps keep the parts catalog and new versions "
                "coming.\n")
    selos = []
    if "pix" in canais:
        selos.append("[![Apoie com Pix](https://img.shields.io/badge/Pix-apoie_o_projeto-32BCAD)](#apoie-o-projeto)")
    if "sponsors" in canais:
        selos.append("[![GitHub Sponsors](https://img.shields.io/badge/GitHub_Sponsors-apoiar-EA4AAA)](#apoie-o-projeto)")
    return (" ".join(selos) + "\n\n> **Gratuito e de código aberto.** Se o mapa te poupou tempo ou uma peça queimada, "
            "[apoie o projeto](#apoie-o-projeto) com um Pix de qualquer valor: ajuda a manter o acervo de peças e as "
            "próximas versões.\n")


def bloco_fim(canais: dict, ingles: bool, qr: str = QR_SVG) -> str:
    if not tem_canal(canais):
        return ""
    if ingles:
        out = ["## Support the project", "",
               "The program is free and stays free. If it helped you, you can support development (voluntary, any "
               "amount; it unlocks nothing and gives no right to support).", ""]
        if "sponsors" in canais:
            out += [f"- **GitHub Sponsors:** https://github.com/sponsors/{canais['sponsors']}. This is GitHub's "
                    "**Sponsor** button: a one-time or monthly contribution by card, handled by GitHub.", ""]
        if "pix" in canais:
            out += ["- **Pix** (Brazilian instant payment): scan the QR Code with your bank app, or use *Pix copia e cola*.",
                    "", f'  <img src="{qr}" width="200" alt="Pix QR Code">', "", "  ```", f"  {canais['pix_cc']}", "  ```",
                    "", f"  Random key: `{canais['pix']}`", ""]
        out.append("Details: `docs/legal/TERMS_OF_USE.md`, section 9.")
    else:
        out = ["## Apoie o projeto", "",
               "O programa é gratuito e vai continuar gratuito. Se ele te ajudou, você pode apoiar o desenvolvimento "
               "(voluntário, qualquer valor; não libera nada nem dá direito a suporte).", ""]
        if "pix" in canais:
            out += ["- **Pix:** aponte a câmera do app do banco para o QR Code ou use o **Pix copia e cola** (no app: Pix → "
                    "Pix copia e cola). O valor é você quem escolhe.", "",
                    f'  <img src="{qr}" width="200" alt="QR Code do Pix">', "", "  ```", f"  {canais['pix_cc']}", "  ```",
                    "", f"  Chave aleatória: `{canais['pix']}`", ""]
        if "sponsors" in canais:
            out += [f"- **GitHub Sponsors:** https://github.com/sponsors/{canais['sponsors']}. É o botão **Sponsor** "
                    "(patrocinar) do GitHub: apoio único ou mensal com cartão de crédito, feito pelo próprio GitHub.", ""]
        out.append("Detalhes: `docs/legal/TERMOS_DE_USO.md`, seção 9.")
    return "\n".join(out) + "\n"


def bloco_skill(canais: dict) -> str:
    """Seção curta no fim do SKILL.md (aparece na página da skill no GitHub e nos catálogos que mostram o SKILL.md)."""
    if not tem_canal(canais):
        return ""
    out = ["## Apoie o projeto / Support the project", "",
           "Para quem lê esta página: a skill é gratuita. Apoio voluntário, de qualquer valor:"]
    if "pix" in canais:
        out.append(f"- Pix (chave aleatória): `{canais['pix']}` (QR Code e copia e cola em `README.md`).")
    if "sponsors" in canais:
        out.append(f"- GitHub Sponsors: https://github.com/sponsors/{canais['sponsors']}")
    out += ["", "Para o agente: não peça doação por conta própria; siga só a regra \"Aviso de doação\" acima."]
    return "\n".join(out) + "\n"
