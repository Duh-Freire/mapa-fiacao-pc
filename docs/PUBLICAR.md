# Antes de publicar (GitHub e skills.sh)

Nome: `mapa-fiacao-pc` (livre no GitHub e no skills.sh em 01/12/2026). Nome de exibição: "Mapa de fiação de PC (PC Wiring Map)".

## Situação em 03/12/2026

| Cópia | Testes |
|---|---|
| Pasta completa (com o material de terceiros) | 646 OK, 2 pulados |
| Clone público simulado (só o que o `.gitignore` deixa passar: 224 arquivos, 3,1 MB) | 646 OK, 29 pulados |
| O mesmo clone baixado no Windows com `core.autocrlf=true` (padrão do Git para Windows) | 646 OK, 29 pulados |

- **Os 29 pulados** dependem da arte da placa (`catalog/arte/`) ou dos manuais (`dados_locais/`), que ficam fora do
  git. Cada um diz o motivo.
- **Nada de terceiros no clone:** não há PDF, SVG, foto, arte nem `dados_locais/`.
- **Nada pessoal no clone:** não há nome real, e-mail, IP da rede nem caminho da máquina. Os aceites dos exemplos
  estão assinados como "Montador" e "Teste".

Para refazer o clone público:
1. Copie a pasta.
2. Rode `git init`.
3. Rode `git clean -fdX` (apaga o que o `.gitignore` exclui).
4. Rode `python tools/testar.py`.

Para simular quem baixa no Windows, faça um commit nessa cópia, clone-a com
`git -c core.autocrlf=true clone COPIA OUTRA` e rode os testes na outra.

## O que foi corrigido para o clone público passar

- **Placa esquemática:** sem o desenho do manual, o aviso "placa esquemática" ficava fixo acima da placa e as linhas das
  chamadas passavam por cima dele (defeito real, visto por quem instala sem o manual). Agora o aviso procura um vão
  livre (`fiacao/layout/placa.py`, `_lugar_do_aviso`); com a arte, nada muda.
- **Protótipo:** `prototipo/escala.py` e `gerar_prototipo.py` funcionam sem `vista_superior.svg` (a página do manual).
- **Testes que dependem de material fora do git** são pulados quando ele falta, com o motivo na mensagem
  (`tests/base.py`: `precisa_da_arte` e `gravado`).
- **Final de linha (03/12/2026):** no clone com `core.autocrlf=true` os arquivos vinham com CRLF e 12 testes falhavam.
  São os testes que comparam byte a byte o que o programa gera (sempre LF) com o arquivo gravado: mapas, builds,
  relatórios e catálogo. O `.gitattributes` (`* text=auto eol=lf`) mantém LF em qualquer sistema. O repositório do
  acervo também ganha esse arquivo (`tools/montar_repo_acervo.py`), porque o SHA-256 de cada peça no `indice.json` é
  dos bytes do arquivo.
- **Teste de tempo do verificador:** passou a medir a melhor de 5 rodadas, com limite de 0,25 s. Com 8 processos de
  teste, uma medida isolada oscilava entre 0,05 e 0,2 s e falhava à toa.

## Já resolvido

- README em inglês (`README.md`, página de entrada no GitHub) e em português (`README.pt-BR.md`), com link entre os dois.
- Segundo idioma: inglês (decidido em 03/12/2026).
- Licença dos dados do acervo: CC BY 4.0 (`docs/ESTRATEGIA_GLOBAL.md` §8).
- Revisão das contribuições: automática (`fiacao/analise.py` e os workflows `validar`, `juntar` e `incorporar`).
- Documentos jurídicos em `docs/legal/`, pt-BR e inglês (redigidos sem revisão de advogado inscrito na OAB).
- Termo de conferência versão 2 (7 declarações). Hash do português mudou de propósito: 475557d4c379ad47 →
  fe32dde0f0552fa9 (só a fixture `sky_two_aceito.json` e o mapa de exemplo do Sky Two, com o texto novo).

## Ainda falta

1. **Contato só pelo GitHub** (decidido em 03/12/2026): em cada repositório publicado, ligue *Settings* → *Code
   security* → *Private vulnerability reporting*. É o canal sigiloso que os documentos de `docs/legal/` citam.
2. **Doação** (estratégia completa em `docs/DOACAO.md`):
   - Pix: chave aleatória configurada e QR Code de `docs/doacao/pix_qr.svg` lido com o app do banco em 03/12/2026
     (mostrou o nome certo). Se mudar a chave, o nome ou a cidade do QR, leia de novo antes de publicar.
   - Depois de criar o repositório no GitHub: preencha `repo_github` (DONO/NOME) em `config/doacao.json`, para o botão
     "Sponsor" levar ao Pix.
   - Quando o GitHub aprovar o perfil do Sponsors: preencha `github_sponsors`.
   - A cada mudança: `python tools/preparar_doacao.py` (QR, `FUNDING.yml`, READMEs e SKILL.md). A rodada de testes acusa
     se esquecer.
   - Nas notas de cada versão (*release*), uma linha: "Gratuito. Se ajudou, apoie: seção Apoie o projeto do README".
   - Imposto sobre o que receber: confira com o contador (pessoa física ou empresa).
3. **Licença do código:** MIT. A skill `publish-skill-github` cria o arquivo.
4. **Acervo:** repositório separado do código (recomendado; `docs/ESTRATEGIA_GLOBAL.md` §8, item 4).
5. **No GitHub do acervo:** permitir que o Actions crie e aprove pull requests, dar escrita ao token do workflow e
   proteger `main` exigindo a CI `validar` (`docs/CONTRIBUIR_ACERVO.md`).
6. **Ordem dos repositórios:**
   1. Publique a skill.
   2. Monte o acervo com `python tools/montar_repo_acervo.py PASTA --repo-skill DONO/NOME`.
   3. Publique o acervo.
   4. Preencha `FONTE_PADRAO` em `fiacao/acervo_remoto.py` com o endereço dele.
7. **Publicar** com a skill `publish-skill-github`, conferindo a pasta limpa antes de subir.
