# Fluxo de coleta assistida (Fase 1b)

Problema: com o PC desmontado, o montador não sabe tudo (versão da BIOS, revisão da placa, limite de
corrente de cada saída). Hoje ele abre vários manuais ao mesmo tempo. Muitas vezes quem monta é o próprio
usuário, sem conhecimento técnico.

Objetivo: perguntar só o que dá para responder com o PC na caixa, pesquisar o resto no fabricante,
**fazer o usuário confirmar o que foi achado** e só então gerar o mapa. A confirmação fica gravada:
o usuário passa a ser corresponsável pelos dados.

## As 5 etapas

```
1. Perguntas básicas ──► 2. Pesquisa em segundo plano ──► 3. Confirmação do usuário
                                                                │
                         5. Mapa + sugestões (arquivo único) ◄── 4. Regras determinísticas
```

### 1. Perguntas básicas (caixa de perguntas)

Só o que se lê na caixa, na etiqueta ou na nota fiscal. "Não sei" é sempre uma resposta válida.

| Peça | Pergunta | Se "não sei" |
| --- | --- | --- |
| Placa-mãe | Marca e modelo (etiqueta na placa ou caixa) | Bloqueia: sem placa não há mapa |
| Gabinete | Marca e modelo; tem controladora/hub de fans? | Pesquisa pelo gabinete |
| Water cooler / cooler | Marca e modelo | Pesquisa por foto da caixa (fase futura) |
| Fans avulsos | Quantos; têm LED? cabo de 3 ou 4 pinos? | Pergunta de novo com foto do conector |
| Fonte | Marca e modelo | Usa só padrões (SATA, 24 pinos) |
| Placa de vídeo | Marca e modelo | Opcional na Fase 1b |
| Botões/LED do gabinete | Tem botão de LED? | Pesquisa pelo gabinete |
| BIOS | **Não perguntar.** Vira item "conferir no primeiro boot" | — |

### 2. Pesquisa em segundo plano

Para cada peça, em paralelo, enquanto o usuário segue respondendo:

- Procura a **página oficial do produto** e o **manual em PDF** no site do fabricante.
- Extrai: lista de portas (nome impresso, tipo, quantidade de pinos), tensões, limite de corrente por
  saída, regras de BIOS do manual, revisões existentes do modelo.
- Cada dado extraído guarda **URL + página do manual + data de acesso**.
- Domínios aceitos como fonte primária: só os do fabricante. Loja, fórum e vídeo entram como
  "referência" e **nunca** viram dado verificado.
- Não achou o manual → a peça fica `nao_encontrado` e o relatório avisa. Nada é preenchido por suposição.
- Cache por `marca + modelo + revisão`: a mesma placa pesquisada por outro usuário não é pesquisada de novo.

### 3. Confirmação do usuário (antes de seguir)

Uma tela por peça com o que foi achado (exemplo ilustrativo: os valores abaixo são marcadores, não dados reais):

```
<Marca Modelo da placa>                           fonte: <site do fabricante> · manual p. <N> · <data>
  Conectores de fan:  <lista lida no manual>                [ ] confere com minha placa
  Limite por conector: <valor do manual>                    [ ] confere
  Revisões existentes: <A>, <B>  → qual está impressa na placa?  ( ) <A> ( ) <B> ( ) não sei
  [Confirmar]   [Corrigir]   [Não é a minha peça]
```

- **Confirmar** grava `confirmado_por: usuario` + data no dado. Só dado confirmado vira `verificado`.
- **Corrigir** guarda o valor do usuário com fonte `observacao_usuario` e marca a divergência no relatório.
- **Não é a minha peça** descarta o resultado e volta à pergunta da etapa 1.
- O que ficar sem confirmação segue como `nao_verificado` (vira INDETERMINADO nas regras).

### 4. Regras determinísticas

As que já existem: tensão, tipo, polaridade, sobrecarga, ocupação, ponta solta, BIOS, catálogo.
**BIOS desconhecida** (PC desmontado): as regras de BIOS saem como "conferir no primeiro boot", com o
caminho para ver a versão (tela inicial ou aba principal do BIOS) e a versão mínima citada no manual.

### 5. Mapa e sugestões em um arquivo único

Um HTML só, no estilo do mapa Sky Two, que abre no celular sem internet:

1. Aviso de segurança e "dados confirmados por você em DD/MM/AAAA".
2. Desenho por camadas (energia/PWM e LED/botões).
3. Tabela Origem → Destino → Situação.
4. Passo a passo de montagem na ordem certa.
5. **Sugestões de melhoria**, geradas por regra e marcadas como sugestão. Exemplos:
   - "A OUT5 tem 3 peças em cadeia; a OUT6 está livre: divida a carga."
   - "Bomba no SYS_FAN1: use PUMP_FAN1 se existir na sua placa, ou modo PWM a 100%."
   - "FAN1 branco precisa de fan: é dela que o BIOS lê a rotação."
6. Checklist do primeiro boot (BIOS, versão, modo PWM, teste de LEDs).
7. Fontes, com link para cada página de manual usada.

## Mudanças no schema

- `Source.tipo`: novo valor `pesquisa_fabricante` (achado na pesquisa, ainda não confirmado).
- `Source`: novos campos `confirmado_por` (`usuario` | null) e `confirmado_em` (data).
- Regra de integridade nova: `Valor` `verificado` com fonte `pesquisa_fabricante` exige `confirmado_por`.
- `Firmware.versao` aceita `"desconhecida"`, e `BiosRule.status` ganha `conferir_no_primeiro_boot`.
- `Component.revisao_candidatas`: lista de revisões existentes quando o usuário não sabe a sua.
- Novo bloco `sugestoes[]`: código, texto, refs e o motivo (qual regra gerou).
- `Source.tipo`: novo valor `foto_usuario`, com `arquivo` (nome da foto) e `confianca` (alta | media | baixa).
- Novo bloco `aceite`: `responsavel`, `papel` (montador | usuario_final), `data_hora`, `sha256` do JSON
  confirmado (sem o próprio bloco `aceite`), `itens_confirmados`, `itens_corrigidos`, `itens_nao_verificados`.
- Regra nova `ACEITE`: sem aceite → AVISO "mapa não conferido"; hash diferente → ERRO "dados alterados após o aceite".

## Da skill para o app

| Peça | Na skill (agora) | No app (depois) |
| --- | --- | --- |
| Perguntas | Caixa de perguntas do Claude | Formulário passo a passo |
| Pesquisa | Subagente com busca na web | Serviço de pesquisa + fila |
| Confirmação | Caixa de perguntas por peça | Tela com caixas de seleção |
| Regras e schema | `fiacao/` em Python | O mesmo núcleo, como API |
| Catálogo | Arquivos em `catalog/` | Banco compartilhado entre clientes |
| Saída | HTML único | HTML/PDF e tela no celular |

O núcleo (schema, regras, relatório) já é o do app; o que muda é a camada de coleta. O **catálogo
confirmado** é o ativo principal: cada montagem confirmada enriquece a base, e as peças mais comuns passam
a sair sem pesquisa.

## Decisões (26/11/2026)

### 1. Aceite formal

Ao fim da etapa 3, um **termo de conferência** com:
- nome do responsável, papel (montador ou usuário final), data e hora;
- lista de cada dado confirmado, com a fonte e o link;
- lista do que ficou "não verificado" e do que o usuário corrigiu;
- **impressão digital (SHA-256) do JSON confirmado**: se alguém mudar um dado depois, o código não bate
  e o relatório mostra "dados alterados após o aceite".

O termo vai no topo do HTML final e no JSON (bloco `aceite`). O texto do termo é um modelo; vale passar
por um advogado antes de usar com clientes.

### 2. Fontes de pesquisa: dois papéis diferentes

| Fonte | Para que serve | Vira dado elétrico verificado? |
| --- | --- | --- |
| meupc.net (filtro de popularidade), KaBuM!, Terabyte, Pichau | Ranking das peças mais montadas; nome exato do modelo e variantes; link para o fabricante | **Não** |
| Versus | Comparar especificações entre peças parecidas | **Não** |
| Site e manual do fabricante | Portas, tensões, limites de corrente, regras de BIOS | **Sim**, depois da confirmação |

Lojas e simuladores erram e mudam a ficha sem aviso, então servem para achar e priorizar, nunca como
origem de tensão ou corrente. Uso previsto:
- **Priorizar o catálogo:** as peças mais populares (placas-mãe, gabinetes com controladora, water coolers)
  são pesquisadas e confirmadas primeiro, para saírem prontas sem pesquisa.
- **Desambiguar:** quando o usuário digita "water cooler rise mode 240", a lista das lojas ajuda a achar o
  modelo exato, que depois é confirmado na etapa 3.
- Antes de automatizar a leitura desses sites, conferir os termos de uso e o robots.txt de cada um; se não
  permitirem, a pesquisa cai para busca normal na web.

### 3. Foco: skill primeiro

A Fase 1b é uma **skill**. O app só depois da validação, para todos os públicos. A skill já separa coleta
(muda no app) do núcleo `fiacao/` (vira a API do app).

### 4. Fotos desde a coleta

Na etapa 1, para cada peça: **digitar** ou **anexar fotos**. Fotos pedidas, em ordem de utilidade:

1. Etiqueta da caixa ou da peça (modelo, revisão, código de barras).
2. Conectores dos cabos (de frente, mostrando os pinos).
3. Placa-mãe inteira, de cima (nomes impressos ao lado dos conectores).

O que a foto resolve para o leigo:
- Ler o modelo e a revisão da etiqueta.
- **Distinguir ARGB 3 pinos (5 V) de RGB 4 pinos (12 V)**: é o erro que mais queima LED.
- Distinguir fan de 3 e de 4 pinos; identificar conectores de passagem (daisy chain).

Regras da leitura por foto:
- Cada dado lido sai com **confiança** (alta / média / baixa) e a foto de onde veio.
- Nada lido em foto pula a etapa 3: tudo aparece na confirmação.
- Confiança baixa ou etiqueta ilegível → pede nova foto ou digitação, nunca adivinha.
- Fonte nova no schema: `foto_usuario` (com nome do arquivo). Vale como `observacao_usuario`: serve para
  identificar a peça e o tipo de conector, não para limite de corrente.
- Privacidade: na skill, as fotos ficam na conversa e na pasta do projeto; o JSON guarda só o nome do arquivo.
