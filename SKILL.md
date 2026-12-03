---
name: mapa-fiacao-pc
description: Gera o mapa de fiação de um PC (fans, bomba, ARGB, controladora, botões) a partir de texto ou fotos das peças, pesquisa as especificações no site do fabricante, pede ao usuário para confirmar cada dado, registra um termo de aceite e entrega um HTML único com desenho, tabela, alertas e sugestões. Use quando o usuário pedir mapa de fiação, onde ligar fans/ARGB/bomba, montagem de PC, ligação de controladora de gabinete ou water cooler. Também para pedidos como "wiring map", "where do I plug the ARGB", "montar PC", "ligação dos fans".
metadata:
  author: Duh-Freire
  version: 1.1.0
---

# Mapa de fiação de PC

> Turns the parts of a PC build (typed or photographed) into a to-scale wiring map: where every fan, pump, ARGB strip
> and controller cable plugs in, each value traced to the manufacturer's manual, with a sign-off before power-on.
> Like a seating chart at a wedding: every cable has one right seat, and you check the chart before the doors open.
> Example: MSI B560M PRO-E + Montech SKY TWO case + Rise Mode 240 mm water cooler → 20 numbered cables, the case
> controller placed behind the tray, A3 sheets to scale and warnings such as ARGB polarity.

[![Sheet 1/2: MSI B560M PRO-E at 1:1 with color-coded cables on the measured connector positions, numbered balloons, a 2:1 detail of the fan headers and the list of cables](https://raw.githubusercontent.com/Duh-Freire/mapa-fiacao-pc/main/docs/imagens/folha_1_placa.png)](https://raw.githubusercontent.com/Duh-Freire/mapa-fiacao-pc/main/docs/imagens/folha_1_placa.png) [![Sheet 2/2: Montech SKY TWO case side at 1:2 with the hub, fans, 240 mm AIO, RX 6600, cables in front of and behind the tray, and the full cable table](https://raw.githubusercontent.com/Duh-Freire/mapa-fiacao-pc/main/docs/imagens/folha_2_gabinete.png)](https://raw.githubusercontent.com/Duh-Freire/mapa-fiacao-pc/main/docs/imagens/folha_2_gabinete.png)

*Two A3 sheets drawn from a real build in the skill's own simulation (`exemplos/sky_two_completo/`): MSI B560M PRO-E + Montech SKY TWO + Rise Mode 240 mm AIO, with the same 20 cable numbers as the map the skill generates. Sheet 1/2 shows the motherboard connections at 1:1; sheet 2/2 shows the case side and every cable at 1:2. Frame, title block and scales follow NBR 10068 and NBR 8196 (ISO 5457 and ISO 5455). Connector positions are measured from the manual; the drawings are our own, since manufacturers' drawings are never distributed. Click a sheet to see it full size.*

Fluxo em 5 etapas. **Nunca pule a etapa 3.** Detalhes de projeto: `docs/FLUXO_COLETA.md`;
contrato dos dados: `schema/build.schema.json`; núcleo: pacote `fiacao/` (Python, só biblioteca padrão). O desenho em escala
(vista lateral, placa com chamadas e folhas A3) vem de `fiacao/layout/` e só depende dos dados: `docs/INTEGRACAO_LAYOUT.md`.

**Idioma e região.** Converse no idioma do usuário. Escolha a região pelo país e pelo idioma dele e passe a mesma
`--regiao` em todos os comandos (`python -m fiacao --regiao US html ...`):
- `BR` (padrão): pt-BR, A4/A3, ABNT;
- `US`: inglês, Letter/Tabloid;
- `INT`: inglês, A4/A3.

A sintaxe do texto de entrada (`componente`, `ligar`...) continua em português em todas as regiões. Os nomes, cabos e
notas que o usuário escreve saem como ele escreveu. Detalhes: `docs/ESTRATEGIA_GLOBAL.md`.

## Regras de segurança (valem em todas as etapas)

1. **Nenhum número elétrico sem fonte.** Tensão e corrente só como `verificado` com fonte do fabricante
   (manual ou página oficial) **confirmada pelo usuário**, ou padrão da indústria já listado no catálogo.
   Sem isso: `{"valor": null, "status": "nao_verificado", "fonte": null}`.
   **Cruze antes de deixar em aberto.** O que a norma do conector fixa o programa já preenche sozinho
   (`fiacao/normas.py`, citando a norma): 24 pinos, EPS 4+4, PCIe 6+2 e Molex (ATX12V), slot PCIe x16 (75 W, PCI-SIG),
   headers USB 2.0/3 (5 V, 500/900 mA por porta, 2 portas) e fan de 3/4 pinos (12 V). Campo que não se aplica (consumo de
   header, limite de plugue, corrente de conector só de sinal, porta livre) não conta como "não verificado". Não peça ao
   usuário o que a norma ou o manual já respondem: o alvo é **0 INDETERMINADO e 0 não verificados**; o que sobrar
   é pesquisa a fazer (etapa 2), não alerta para o usuário resolver sozinho.
2. Lojas, simuladores e comparadores (meupc.net, KaBuM!, Terabyte, Pichau, Versus) são `referencia_loja`:
   servem para achar o modelo exato e priorizar; **nunca** sustentam tensão ou corrente.
3. Leitura de foto é `foto_usuario` com `confianca`. Identifica peça e tipo de conector; nunca dá corrente.
   Confiança baixa → peça outra foto ou digitação. Não adivinhe.
4. As regras elétricas são as do código (`python -m fiacao validar`). Não decida tensão, polaridade ou
   sobrecarga "de cabeça"; rode o validador e mostre o que ele diz.
5. Mensagens ao usuário em português simples; o usuário pode ser leigo.

## Etapa 1: perguntas básicas (texto ou foto)

Use a ferramenta de perguntas do host (ex.: `AskUserQuestion`) quando existir; senão, pergunte em texto,
no máximo 4 perguntas por vez. Primeiro:

- Quem está respondendo: **montador** ou **usuário final**? Nome para o termo de aceite.
- Como prefere informar as peças: **digitar** ou **anexar fotos**?

Depois, por peça (pule as que não existem). "Não sei" é sempre resposta válida:

| Peça | Pergunta | Foto que ajuda |
| --- | --- | --- |
| Placa-mãe | marca e modelo | etiqueta da caixa; placa vista de cima |
| Gabinete | marca e modelo; tem controladora/hub? onde fica (atrás da bandeja: em cima, no meio ou embaixo; ou na frente)? → `controladora_posicao`, fonte `observacao_usuario` | etiqueta; a placa da controladora |
| Cooler / water cooler | marca e modelo | etiqueta da caixa |
| Fans avulsos | quantos; têm LED? | conectores de frente, mostrando os pinos |
| Fonte | marca e modelo | etiqueta lateral |
| Botões / LED do gabinete | tem botão de LED? | — |

**Não pergunte a versão da BIOS.** Grave `firmware.versao = "desconhecida"`; vira item do checklist do
primeiro boot.

Ao ler fotos, para cada dado diga de qual foto veio e a confiança. Foco no que mais queima peça:
**ARGB 3 pinos (5 V) × RGB 4 pinos (12 V)**, fan 3 × 4 pinos, conectores de passagem.

## Etapa 2: pesquisa em segundo plano

Rode a pesquisa em paralelo (subagente com busca na web, um por peça, quando o host permitir), enquanto
o usuário responde o resto. Para cada peça:

1. Achar o modelo exato. Se o usuário foi vago, use lojas/simuladores só para listar candidatos.
2. Achar a **página oficial e o manual em PDF no domínio do fabricante**.
3. Extrair: portas (nome impresso, tipo, pinos), tensões, limite de corrente por saída, regras de BIOS,
   revisões existentes. Cada item com **URL + página do manual + data de acesso**.
4. Não achou o manual → peça `catalogo: "nao_encontrado"`, sem portas inventadas.
5. Antes de pesquisar, procure em `catalog/` pela chave `marca|modelo|revisao`: peça já confirmada não
   precisa de nova pesquisa.

Fontes achadas entram como `pesquisa_fabricante` com `confirmado_por: null`.

**Antes de pesquisar, tente o catálogo:** escreva o texto do build (formato em `fixtures/sky_two.txt` e
`exemplos/teste_e2e/entrada.txt`) e rode `python -m fiacao montar entrada.txt -o build.json`. Peça que sai com
`catalogo: "encontrado"` já foi pesquisada, confirmada e assinada antes: não pesquise de novo. Só pesquise o que
saiu `nao_encontrado`.

**Quando a leitura direta falha** (comum: sites de fabricante respondem 403 a leitores automáticos, e
manuais de placa-mãe passam de 10 MB):
- **Baixar o PDF exige permissão do usuário.** Pergunte antes, dizendo o nome do arquivo, o domínio e o
  tamanho aproximado. Os subagentes de pesquisa não baixam nada por conta própria: escreva isso no
  pedido de cada um.
- Com a permissão, baixe numa pasta temporária nova e leia o texto com o leitor do projeto (`tools/extrator_pdf`,
  abre PDF criptografado sem senha, como os da ASUS) ou `pdftotext -layout`. Leia só a seção de conectores
  internos e a de fans no BIOS, e anote a página impressa no rodapé.
- **Posição dos conectores da placa-mãe**: rode `python -m tools.extrator_pdf manual.pdf --pagina N --placa-mm
  244x244 --nomes A,B,... -o extracao.json --revisao revisao.html` na página da vista superior. O estilo do desenho
  é detectado sozinho (`setas`: Gigabyte; `numerado`: ASUS, com círculos numerados). Abra a tela de revisão e confira
  cada conector no desenho antes de usar as coordenadas; confiança `media`/`baixa` exige essa conferência.
  O desenho da placa: `python tools/pdf_vetor_svg.py manual.pdf arte.svg --pagina N --sem-anotacoes`.
- **Air cooler** entra como `tipo: "cooler_ar"` com `dimensoes_mm` (largura do fan × altura × profundidade, com
  fonte): o mapa desenha a torre sobre o socket e confere a altura com o limite do gabinete (`COOLER_ALTURA`).
- A revisão da placa decide o manual (ex.: Gigabyte rev. 1.0–1.2 × 1.3). Pergunte a revisão impressa
  antes de baixar, para baixar um manual só.
- Se não houver manual (alguns gabinetes só têm página de produto), use a página oficial e pergunte ao
  usuário o que falta: como terminam os cabos (Molex, hub, conectores pequenos) e onde vai o botão LED.
- **Posição que a ficha não diz** (ex.: "lateral 2 × 120" sem dizer onde): antes de perguntar, olhe as **fotos oficiais
  do produto** no navegador, sem baixar nada (foto sem a tampa, de lado e de trás). Meça a posição na foto e grave na vaga
  (`montagens[].posicao`: `frente_mm`, `precisao_mm`, `parede`, `fonte`) com uma fonte `pesquisa_fabricante` que diz o que a
  foto mostra e `confirmado_por: null`. O mapa sai com o aviso `FAN_LATERAL_PRELIMINAR`. Mostre esse achado preliminar
  na etapa 3 para o usuário confirmar ou corrigir; confirmado, o aviso vira `FAN_LATERAL_FONTE`. Fans presos atrás da
  bandeja (`parede: oposta_ao_vidro`, o padrão) são desenhados **atrás** da placa-mãe e da placa de vídeo: só a parte que
  aparece é desenhada, nunca por cima da placa.
- **Fotos "como fica montado"**: as fotos oficiais ajudam o usuário a reconhecer as posições. Para entrarem no relatório
  (arquivo único, sem internet) elas precisam ser baixadas: **peça permissão** (arquivos, domínio, tamanho), grave em
  `dados_locais/fotos/<peça>/` (fora do repositório público) e liste em `fotos` da peça (`url`, `vista`, `arquivo`,
  `sha256`, `legenda`, `fonte`). Sem a cópia local, o relatório traz só o link. Nunca publique essas fotos.
  **Padrão das 4 vistas** (procure estas no site oficial, nesta ordem): `isometrica` (montado), `lateral_esquerda`,
  `lateral_direita` e `traseira` (fundo). Foto extra é `detalhe`. Vista do padrão que faltar aparece no relatório como
  "Falta a foto".

## Etapa 3: confirmação do usuário (obrigatória)

Para cada peça, mostre o que foi achado (nome, link, página, cada porta e cada valor) e ofereça:
**Confirmar** · **Corrigir** · **Não é a minha peça**.

- Confirmar → `confirmado_por: "usuario"`, `confirmado_em: <hoje>`; só então o `Valor` vira `verificado`.
- Corrigir → grave o valor do usuário com fonte `observacao_usuario` e anote em `itens_corrigidos`.
- Não é a minha peça → descarte e volte à etapa 1 para essa peça.
- Revisão desconhecida → preencha `revisao_candidatas` e mantenha `revisao: null`.

Depois, pergunte as ligações já feitas (se o PC está montado: `feito`). PC desmontado: as ligações do mapa são
`planejada` (a fazer na montagem; não geram alerta). `pendente` fica só para o que falta decidir ou resolver.

Antes de ir para a etapa 4, rode `python -m fiacao validar build.json` e olhe os INDETERMINADO e os não verificados que
sobraram: para cada um, volte à pesquisa (manual, página oficial, norma do conector) antes de levar ao usuário. Só leve ao
usuário o que nenhuma fonte responde, dizendo o que foi procurado e onde.

## Etapa 4: decisão de montagem, validar e aceitar

**Decisão de montagem (quando há gabinete e radiador ou fans com sentido de ar).** Antes do aceite, mostre ao usuário as
opções que cabem no gabinete (ex.: radiador no topo ou na frente), com a recomendação, os prós e contras e a fonte de cada uma
(a ficha do gabinete diz onde cabe radiador: o motor avisa `RADIADOR_MONTAGEM` se a escolha não consta na ficha). **O usuário
escolhe a opção; você não escolhe por ele.** Grave a escolha no texto do build (`montagem radiador = ... | aprovado_por=... |
aprovado_em=...`), todas as opções que ele viu (`opcao ...`) e o sentido do ar de cada fan (`fan ... | sentido=entrada|saida`);
formato em `fiacao/text_pipeline.py`. Fan de fábrica que sai do lugar entra como `retirado`. Sem a escolha do usuário, não
invente a decisão: o mapa sai sem a seção de decisão e os fans sem ondas de ar.

```bash
python -m fiacao validar build.json            # 0 = sem ERRO · 1 = ERRO · 2 = entrada inválida
python -m fiacao aceite build.json --responsavel "<nome>" --papel montador|usuario_final -o build.json
# sem --concordo: só imprime o termo e sai com 3, sem gravar; com --concordo: grava o aceite
```

Mostre o resumo dos alertas. Havendo ERRO, explique e corrija **antes** do aceite. Rode `aceite` sem
`--concordo` para mostrar o texto do termo, peça a concordância explícita do usuário e só então repita o
comando com `--concordo` (e `--corrigido ID ...` para o que ele corrigiu).

## Etapa 5: entregar o arquivo único

```bash
python -m fiacao html build.json -o mapa_fiacao.html [--json layout.json]   # 0 = ok · 1 = ERRO ou defeito de layout · 2 = entrada inválida
python -m fiacao pdf build.json -o mapa_fiacao.pdf                          # folhas A3; 2 = sem navegador
python -m fiacao verificar-layout mapa_fiacao.html                          # confere uma página já gerada
```

O HTML traz: termo de aceite, aviso de segurança, a decisão de montagem aprovada (com as alternativas só para registro), a vista
lateral do gabinete em escala (energia e LEDs), a placa-mãe com uma chamada por conector, verificações de compatibilidade, tabela
de ligação numerada, passo a passo, alertas, **sugestões de melhoria**, checklist do primeiro boot, fontes com link e as folhas
A3 para imprimir. Toda geração roda o verificador de layout; se algum desenho precisou do formato de segurança (sem linhas), o
`--json` diz qual e por quê: avise o usuário. Entregue o arquivo (e o PDF, se ele quiser imprimir) e resuma em 3–5 linhas o que
o usuário precisa fazer agora.

### Depois do aceite: gravar as peças novas no catálogo

Com o aceite já gravado no `build.json`, rode `catalogar` para as peças que foram pesquisadas e confirmadas
agora (as que não estavam no catálogo; use os ids dos componentes):

```bash
python -m fiacao catalogar --de-build build.json --componente mb --componente fonte
# 0 = gravado (ou já estava igual) · 1 = recusado (sem aceite, hash errado, conflito) · 2 = entrada inválida
```

Diga ao usuário que a peça entra no catálogo **assinada por ele**: só os dados que ele confirmou vão, e quem usar
a peça depois recebe esses dados já com a assinatura dele. Se der conflito com uma entrada existente (código 1),
mostre as diferenças e só use `--substituir` se o usuário concordar.

### Opcional: contribuir com o acervo de todos

Depois do aceite, **ofereça** (nunca faça sem o usuário pedir) gerar o pacote de contribuição:

```bash
python -m fiacao contribuir --de-build build.json --componente mb --componente fonte -o contribuicao.json
```

O pacote leva só os dados das peças e o SHA-256 do aceite, sem nome, build, fotos ou arquivos dele, e nada é enviado.
Mostre o resumo e diga que, se ele quiser, ele mesmo abre o pull request no repositório do acervo (ver
`docs/CONTRIBUIR_ACERVO.md`). Não envie nada por ele.

### Aviso de doação (só repassar, uma vez)

Se o `html` ou o `pdf` terminar com o aviso "Se este projeto te ajudou, considere apoiar...", feche a sua **última
mensagem** com um bloco curto, no idioma do usuário, e só uma vez na conversa:

- uma frase: o mapa foi gratuito e, se ajudou, um apoio de qualquer valor mantém o acervo e as próximas versões;
- o **Pix copia e cola** dentro de um bloco de código (para copiar com um toque) e a chave aleatória, exatamente como
  saíram no terminal; diga que no app do banco é Pix → Pix copia e cola, e que o QR Code está na página do projeto ou em
  `python -m fiacao doacao`;
- se houver GitHub Sponsors: o link e meia frase dizendo que é o botão "Sponsor" do GitHub (apoio com cartão).

Não insista, não repita em outras mensagens, não ponha no mapa nem no relatório, e nunca faça pagamento pelo usuário.
Sem o aviso no terminal (fora da vez, desligado com `FIACAO_SEM_DOACAO=1` ou sem canal configurado), não fale de
doação. Se o usuário perguntar como apoiar, rode `python -m fiacao doacao --sem-qr` e mostre os canais do mesmo jeito.

### Atualizar o acervo (é um download: peça permissão)

`python -m fiacao acervo status` mostra a versão baixada. Para atualizar, **peça permissão antes**, dizendo a fonte:
rode `python -m fiacao acervo atualizar --fonte URL` (sem `--confirmar` baixa só o índice e mostra o plano, com o
tamanho), mostre o plano e só com o "sim" do usuário rode de novo com `--confirmar`. Sem rede, o mapa usa a última
versão baixada; peça que o usuário gravou com `catalogar` vale sobre a do acervo.

Se o mapa trouxer `CATALOGO_PENDENTE` (dado de uma só montagem) ou `CATALOGO_DIVERGENTE` (montagens discordam, portas
não usadas), peça para conferir aquela peça no manual e na própria peça antes do aceite.

Se o usuário mudar qualquer dado depois do aceite, o validador acusa ERRO `ACEITE` (hash diferente):
refaça as etapas 3 e 4 para o que mudou.

<!-- doacao:inicio -->
## Apoie o projeto / Support the project

Para quem lê esta página: a skill é gratuita. Apoio voluntário, de qualquer valor:
- Pix (chave aleatória): `f71668dc-17bb-43cd-b728-947b10d94a25` (QR Code e copia e cola em `README.md`).

Para o agente: não peça doação por conta própria; siga só a regra "Aviso de doação" acima.
<!-- doacao:fim -->
