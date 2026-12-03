# Estratégia global: uso em qualquer país e acervo que cresce com o uso

Situação em 02/12/2026. Complementa `docs/ACERVO.md` (fases do acervo) e `docs/PUBLICAR.md` (publicação).

## 1. O que já é universal e o que não é

**Universal (não muda por país):**
- **Lógica:** conectores, compatibilidade, tensões e limites vêm de normas mundiais: ATX, PCIe CEM, USB e a especificação Intel de fan de 4 pinos.
- **Medidas:** em mm.
- **Regras e motor de layout:** iguais em qualquer lugar.
- **Chave das peças:** a chave do catálogo (marca + modelo + revisão) e os tipos de porta (`fan_4pin_pwm`, `atx_24pin`...) não dependem de idioma.

**Preso ao Brasil hoje:**

| Ponto | Situação atual | Efeito para quem está fora do Brasil |
|---|---|---|
| Idioma | Tudo em português, fixo no código: o mapa (`lang="pt-BR"`), os alertas, o passo a passo, o terminal, o termo de aceite e o SKILL.md. Os guias de cada porta são frases livres em português dentro das fichas. | O Claude conversa em qualquer língua, mas o mapa e os alertas saem em português. |
| Formato | Relatório na estrutura ABNT, papel A4 para o texto e A3 para os desenhos. | Nos EUA o papel é Letter e Tabloid; fora do Brasil a ABNT não faz sentido. |
| Termo de aceite | Modelo único, sem revisão jurídica, pensado para o Brasil. | Validade e linguagem mudam por jurisdição. |
| Acervo | 16 das 50 peças da lista de prioridade são de marcas vendidas quase só no Brasil (Rise Mode 7, Husky 3, Kalkan 3, Mancer, Acegeek e PCYes), e algumas fontes são páginas da KaBuM. | Funciona, mas falta o que é popular em outros países; nomes e variantes regionais da mesma peça não se juntam. |
| Desenho da placa | O desenho fica fora do git (direito autoral); cada usuário o gera a partir do manual que ele mesmo baixa. | Já é global. Sem o manual, a placa sai esquemática, com as mesmas coordenadas. |

**Resposta curta:** a skill funciona em qualquer lugar, mas hoje entrega o resultado em português, no formato brasileiro, com um acervo de viés brasileiro.

## 2. Como o acervo cresce hoje com o uso

**O que existe:**
- `python -m fiacao catalogar --de-build <build com aceite>` grava no catálogo as peças de um PC conferido.
  - Só aceita build com aceite válido.
  - Recusa fonte não confirmada.
- Quem grava é o próprio usuário, na sua cópia.

**O que não existe:**
- **Envio:** o dado validado fica só na máquina de quem montou e nunca chega aos outros usuários.
- **Repositório central** do acervo, separado do código.
- **Atualização:** a skill não baixa nem atualiza o acervo; o usuário só tem o que veio na versão que instalou.
- **Níveis de confiança:** `pendente`, `confirmado`, `curado` e `divergente` estão descritos em `docs/ACERVO.md` §3, mas não estão no código. Hoje uma peça está no catálogo ou não está.
- **Contagem de montagens** e detecção de divergência entre usuários.
- **Estatística de uso** para priorizar a curadoria.

Ou seja, o ganho de tempo e de validação real, que é a ideia central, ainda não acontece entre usuários. Acontece só dentro da mesma instalação.

## 3. Estratégia

### 3.1 Separar fato de texto (pré-requisito de tudo)

- **Fichas guardam só fatos:** número, tipo, página e foto, nunca uma frase num idioma.
- **Guia por código:** o guia da porta passa a ser um código com parâmetros, por exemplo `{"codigo": "usar_metade_4mais4", "fonte": "..."}`, e o texto vem do arquivo de idioma. Um guia que ainda não tem código continua como texto, marcado com o idioma (`"idioma": "pt-BR"`).
- **Mensagens em arquivo de idioma:** textos do mapa, alertas, terminal e termo vão para `fiacao/i18n/<idioma>.json`. Começar por `pt-BR` (o que já existe) e `en`.
- **Fallback:** chave que falta num idioma cai no inglês e o mapa avisa "texto sem tradução".

Assim uma contribuição feita no Japão vale no Brasil sem traduzir a ficha.

### 3.2 Perfil de região

O perfil é escolhido com `--regiao`, com padrão vindo do sistema ou da conversa. Ele define:
- **Idioma.**
- **Papel:**
  - A4 + A3 (Brasil, Europa, Ásia);
  - Letter + Tabloid/Ledger (EUA e Canadá).

  O motor de layout já trabalha em mm, então muda só o tamanho da folha e a escala.
- **Estrutura do relatório:** ABNT no Brasil; um formato neutro, com o mesmo conteúdo, no resto.
- **Termo de aceite:** um modelo por jurisdição. Sem modelo revisado, sai o texto neutro marcado "modelo, sem revisão jurídica".
- **Lojas e fontes locais** aceitas como referência, para conferir nome e variante, nunca como fonte de número elétrico.

### 3.3 Acervo global com nomes regionais

- **Identidade:** continua marca + modelo + revisão, a mesma no mundo inteiro.
- **Campos novos:**
  - `regioes`: onde a peça é vendida;
  - `aliases`: outros nomes da mesma peça;
  - `sku`: código por região, para juntar variantes regionais.
- **Marcas regionais** convivem no mesmo acervo: a busca mostra primeiro as da região do usuário.
- **Lista de prioridade por região:** mesma regra de hoje, com fonte de popularidade local e só nomes.

### 3.4 Crescimento com o uso (o ponto central)

Fluxo proposto. Todo envio é opcional e explícito:

```
montagem real → aceite → catalogar (local, como hoje)
             → "contribuir" (opcional): pacote só com dados de peça
             → pull request no repositório do acervo
             → CI valida (schema, integridade, fontes, duplicidade, divergência)
             → entra como pendente → 2ª montagem igual → confirmado
             → revisor confere com o manual → curado
             → a skill atualiza o acervo (acervo atualizar) → todos os usuários ganham
```

**Pacote de contribuição:**
- **Vai:** só os dados da peça (portas, valores, coordenadas, fontes e páginas) e o hash do aceite, como prova de que houve montagem conferida.
- **Nunca vai:** nome, foto, build inteiro, nada do usuário. Os desenhos do fabricante também nunca vão.

**Níveis de confiança:** os do `docs/ACERVO.md` §3, agora no código.

| Nível | Quando | Como o mapa mostra |
|---|---|---|
| `curado` | revisor conferiu contra o manual | sem marca |
| `confirmado` | 2 ou mais montagens independentes iguais | "confirmado por N montagens" |
| `pendente` | um envio só | "conferir", como hoje |
| `divergente` | envios discordam | o dado não é usado e o usuário confere na peça |

**Atualização:**
- O comando `acervo atualizar` baixa a versão nova do acervo, com hash de cada versão, e funciona offline com a última baixada.
- Atualizar é um download, então a skill pede permissão na primeira vez.
- A cópia local tem prioridade para as peças que o próprio usuário conferiu.

**Estatística:** contagem anônima e opcional de quais peças aparecem. Ela só reordena a fila de curadoria.

### 3.5 Riscos e cuidados

| Risco | Cuidado |
|---|---|
| Dado errado se espalha | níveis de confiança; divergência bloqueia o uso; histórico de cada valor; nada sobe sem aceite |
| Envio malicioso ou spam | pull request revisado; CI recusa ficha sem fonte; peso maior para contribuinte com histórico |
| Privacidade (LGPD, GDPR) | envio opcional, só dados de peça, pacote mostrado antes de enviar |
| Direito autoral | sem desenho nem texto copiado do fabricante; guia escrito por nós; só fatos e coordenadas |
| Licença dos dados | código em MIT; acervo em licença de dados aberta (CC BY 4.0 ou ODbL), para quem usa citar a fonte |
| Carga de revisão | CI faz o grosso; o revisor só olha o que a CI não decide; a fila é ordenada pela estatística |

## 4. Ordem sugerida

| Etapa | Entrega | Por que nessa ordem |
|---|---|---|
| 1. Antes de publicar | i18n do núcleo (pt-BR e en), perfil de região mínimo (idioma e papel), README em inglês, termo marcado como modelo | sem isso, quem está fora do Brasil recebe tudo em português |
| 2. Repositório do acervo | repositório público só de dados, CI de validação, níveis de confiança no código, comando `contribuir` | é o que transforma uso em validação real |
| 3. Atualização na skill | `acervo atualizar`, versão e hash, prioridade da cópia local | fecha o ciclo: o que um usuário confirma chega aos outros |
| 4. Banco central e app | serviço com o mesmo formato, busca e estatística | só quando o volume justificar; o repositório aguenta o começo |

## 5. Estado da etapa 1 (02/12/2026)

**Feito:**
- **Idioma:** `fiacao/i18n/` (`tr`, `tr_dado`, traduções em `en/*.json`, glossário) e `fiacao/regiao.py` (BR, US, INT),
  com `--regiao` no terminal.
- **Textos em inglês:** mapa, alertas, relatório, terminal, termo e textos do catálogo (guias, nomes e legendas).
- **Papel:** Letter/Tabloid no perfil US.
- **Documentação:** `README.md` (inglês, página de entrada no GitHub), `README.pt-BR.md` e o SKILL.md orientando a escolha da região.

**Provas:**
- **Português idêntico:** o pt-BR sai byte a byte igual (`tools/hash_saida.py`: 475557d4c379ad47).
- **Nada sem tradução:** `tools/checar_traducao.py` dá 0 textos faltando nos exemplos e em 20 PCs sintéticos.
- **Testes:** `tests/test_i18n.py` confere o mecanismo, os campos {...} e os mapas em inglês sem defeito.

**Limites conhecidos:**
- **Tabloid mais estreito:** a folha Tabloid é 17,6 mm mais estreita que a A3. A caixa de chamada da placa encolhe (de
  50 para 41,2 mm) para a placa continuar em 1:2. Placa com muitas chamadas (15 na B550M AORUS ELITE) ainda pode sair no
  formato de segurança, que não tem defeito e tem o número junto de cada conector. No A3, em inglês, sai completa.
- **O que segue em português:**
  - a sintaxe do texto de entrada;
  - as descrições das fontes no catálogo;
  - os nomes de cabo e as notas escritos pelo usuário. Os apelidos genéricos ("placa-mãe", "bomba", "fonte"...)
    e os nomes de porta do catálogo são traduzidos.
- **Termo:** o texto em português não mudou, porque mudar alteraria os aceites já assinados. A versão em inglês
  traz "Template text: not reviewed by a lawyer for your jurisdiction".

## 6. Estado da etapa 2 (02/12/2026)

**Feito** (guia de uso em `docs/CONTRIBUIR_ACERVO.md`):
- **Níveis de confiança no código:** `fiacao/curadoria.py`, bloco `curadoria` na ficha.
  - Sem o bloco, a peça é semente e vale como curada, então o catálogo atual não mudou.
  - No mapa:
    - `pendente` dá o aviso `CATALOGO_PENDENTE`;
    - `divergente` dá o aviso `CATALOGO_DIVERGENTE` e não usa as portas do acervo;
    - `confirmado` e `curado` não marcam nada.
- **`python -m fiacao contribuir`:** gera o pacote a partir de um build com aceite válido. O pacote leva os dados da
  peça e o SHA-256 do aceite, sem nome, build, foto ou caminho local, e nada é enviado.
- **`python -m fiacao acervo`:**
  - `validar`: confere as peças;
  - `validar-pacote`: confere um pacote, como a CI faz;
  - `incorporar`: aplica as regras de nível; `--simular` mostra o resultado sem gravar;
  - `curar`: revisão do mantenedor; `--adotar SHA` usa os dados de uma montagem divergente.
- **Repositório só de dados:** `tools/montar_repo_acervo.py` monta a pasta com:
  - `pecas/` (as fichas de `catalog/`);
  - `contribuicoes/`;
  - a CI do GitHub (`.github/workflows/validar.yml`), o README e o CONTRIBUTING;
  - a licença dos dados, CC BY 4.0 (`LICENSE.md`).

  Não copia arte nem manuais. Nada foi publicado.

**Provas:**
- `tests/test_acervo.py` (19 testes):
  - o pacote não traz o nome de quem assinou nem caminhos locais;
  - pendente → confirmado com 2 montagens; a mesma montagem não conta duas vezes;
  - conflito → divergente, e `curar` resolve;
  - a semente continua curada;
  - o mapa avisa nos níveis pendente e divergente;
  - o gerador do repositório não leva arte.
- O português sai byte a byte igual (hash 475557d4c379ad47), e o inglês não tem nenhum texto faltando.

**Limites:**
- **Independência:** duas montagens só contam como independentes se o SHA-256 do aceite for diferente. Uma pessoa
  pode gerar dois aceites; o peso por histórico do contribuinte fica para depois.
- **Incorporação manual:** o mantenedor roda `incorporar` depois de aceitar o pull request; ainda não há bot.
- **Sem volta aos usuários:** resolvido na etapa 3 (seção 7).

## 7. Estado da etapa 3 (03/12/2026)

**Feito** (`fiacao/acervo_remoto.py`):
- **Versão e hash:** o repositório do acervo publica `indice.json` ao lado de `pecas/`, com a versão, o SHA-256 e o
  tamanho de cada peça e um SHA-256 total. O mantenedor grava com `acervo indice pecas --versao AAAA.MM.DD`; a CI
  recusa índice desatualizado (`--conferir`). O gerador do repositório já cria o índice.
- **`python -m fiacao acervo atualizar --fonte https://...` (ou pasta):**
  - sem `--confirmar`: baixa só o índice e mostra o plano (peças novas, mudadas, removidas, KB). Código 3.
  - com `--confirmar`: baixa só o que mudou, confere o SHA-256 de cada arquivo, valida o acervo inteiro e só então
    troca a cópia em `dados_locais/acervo/atual/` (a anterior fica em `anterior/`). Qualquer falha deixa a versão
    local intacta.
  - a fonte fica gravada: da segunda vez basta `acervo atualizar`. `http://` é recusado; nomes de arquivo do índice
    só `[a-z0-9_.-].json`; cada arquivo até 2 MB.
- **Offline:** sem rede, o `montar` usa a última versão baixada.
- **`acervo status`:** versão, data, fonte e peças por nível.
- **Prioridade da cópia local:** o `montar` (sem `--catalogo`) mescla o catálogo local com o acervo baixado:
  - peça gravada pelo próprio usuário com `catalogar` (anotada em `dados_locais/acervo/locais.json`): vale a dele;
  - peça nos dois lados que o usuário não gravou: vale a do acervo (mais nova, com o nível de confiança);
  - se a mescla ficar inconsistente, usa só o local e avisa.

**Provas:**
- `tests/test_acervo_remoto.py` (8 testes): plano sem gravar; download incremental (1 arquivo); SHA errado não troca
  a versão; índice com `../` e `http://` recusados; mescla e prioridade; conflito volta para o local.
- Os testes desligam o acervo baixado da instalação (`FIACAO_SEM_ACERVO=1` em `tests/base.py`).
- Rodada completa: 646 testes OK; português byte a byte igual (475557d4c379ad47).

**Limites:**
- `FONTE_PADRAO` está vazio até o repositório do acervo ser publicado: por enquanto `--fonte` é obrigatório na
  primeira vez.
- Não há assinatura criptográfica do índice: a confiança vem do HTTPS e do repositório. Basta para o começo.
- A estatística anônima de uso fica para a etapa 4.

## 8. Decisões do usuário

1. **Segundo idioma:** decidido em 03/12/2026, **inglês**.
2. **Licença dos dados do acervo:** decidido em 02/12/2026, **CC BY 4.0** (quem reutiliza cita a fonte; o código segue em MIT).
3. **Revisão:** decidido em 03/12/2026, **automática**, sem revisor humano: análise e cruzamento de dados (seção 9).
4. **Acervo e código:** repositório separado (recomendado: versões independentes e contribuição só de dados) ou junto do código.
5. **Documentação jurídica:** sem advogado disponível; os textos de `docs/legal/` foram redigidos a partir da lei
   (LGPD, Marco Civil, Lei 9.610, Lei 9.279, CDC, GDPR) e ficam marcados como não revisados por advogado inscrito na OAB.

## 9. Validação automática das contribuições (03/12/2026)

Nenhuma pessoa aprova pull request nem cura peça. Tudo passa por `fiacao/analise.py`, que cruza três fontes:

| Cruzamento | Exemplo | Efeito |
|---|---|---|
| **Normas** (`fiacao/normas.py`) | ARGB de 3 pinos tem de ser 5 V; limite acima do da norma do conector | erro: pacote recusado |
| **Física** | tensão fora de 3,3/5/12/−12 V; corrente acima de 15 A; medida fora da faixa do tipo de peça; coordenada fora da placa | erro: pacote recusado |
| **Acervo** | valor fora de 3× a faixa das peças do mesmo tipo de porta (mínimo 3 peças); consumo alto para fan; manual ou página sem endereço | alerta: entra, mas não é curada sozinha |

**Fluxo no repositório do acervo** (gerado por `tools/montar_repo_acervo.py`):
1. `validar.yml`: em cada pull request roda `acervo validar`, `validar-pacote` e `acervo analisar` em cada pacote
   novo. Qualquer erro falha a CI.
2. `juntar.yml`: se a CI passou e o pull request só traz `contribuicoes/*.json`, junta sozinho
   (`gh pr merge --squash --match-head-commit`, para não juntar um commit diferente do validado).
3. `incorporar.yml`: no push para `main`, incorpora cada pacote, move para `incorporadas/` (ou `recusadas/`, se a
   análise recusar) e, se alguma peça mudou, grava índice novo com versão `AAAA.MM.DD.N`.

**Cura automática:** a peça passa a `curado` (revisor `verificacao-automatica`) quando tem pelo menos 3 montagens
com os mesmos fatos, nenhum erro nem alerta e ao menos uma fonte de fabricante com endereço. Divergência continua
derrubando peça não curada para `divergente`; peça curada fica curada e a divergência fica no histórico.

**Limites:** até 20 peças por pacote. A análise não lê o manual: ela pega o impossível e o fora do padrão, não o
plausível e errado. Por isso a peça só confirmada continua avisando no mapa enquanto não tiver 3 montagens.

**Provas:** `tests/test_analise.py` (sementes sem erro; erros de norma, física e coordenada; desvio do acervo vira
alerta; pacote recusado não grava nada; 3 montagens levam a curado; alerta impede a cura; limite de peças). Fluxo dos
workflows simulado localmente com git: pacote bom incorporado e versão nova publicada; pacote ruim (5 V em porta de
fan) movido para `recusadas/`. Rodada completa: 656 testes OK. O hash do português mudou de propósito
(fe32dde0f0552fa9) por causa do termo de conferência versão 2.
