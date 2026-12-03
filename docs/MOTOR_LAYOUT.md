# Motor de layout geral (Fase 2)

Problema: o protótipo foi acertado à mão para um PC (B550M + X3 MESH). Cada usuário terá outra placa,
outro gabinete e outra quantidade de cabos. Os defeitos que corrigimos um a um (seta cortada, texto
sobre seta, linhas cruzando, linha passando sobre caixa, tabela invadindo a legenda) não podem voltar.

Princípio: **o gerador não confia no próprio desenho.** Toda folha passa por um verificador automático
antes de sair. Se o verificador acha um defeito, o gerador tenta outro arranjo; se nenhum arranjo
passa, usa um formato mais simples que sempre funciona. Nunca entrega uma folha com defeito.

## 1. Entradas só por dados (nada fixo no código)

| Dado | De onde vem | Se faltar |
| --- | --- | --- |
| Desenho da placa (vetor do manual) e contorno 244 × 244 etc. | catálogo: `arte` + `contorno` | placa esquemática: retângulo no tamanho do form factor (ATX, mATX, ITX), conectores como blocos rotulados |
| Posição de cada conector na placa | catálogo: `coordenadas` (mm, origem no canto superior esquerdo) | conector sem posição vai só para a tabela, com aviso |
| Medidas das peças (gabinete, fans, radiador, placa de vídeo, fonte) | catálogo, com fonte | contorno tracejado "medida não informada" no tamanho mínimo dedutível (ex.: radiador ≥ fans) |
| Posição das peças no gabinete | regras por tipo de gabinete (ATX torre, mATX, ITX) | posições padrão da norma ATX, marcadas como aproximadas |
| Cabos | `connections` do build | — |

O desenho da placa e as coordenadas viram trabalho de catálogo, feito uma vez por modelo e assinado no
aceite, como os dados elétricos.

## 2. Chamadas e linhas (o problema das folhas 3)

Isto é um problema conhecido de "rotulagem de borda" (boundary labeling). Regra geral:

1. **Entrada pela borda mais próxima.** Cada conector entra na placa pela borda mais perto dele
   (cima, baixo, esquerda, direita), calculado pela posição, não por lista fixa. Conectores colados
   (ex.: D_LED2 ao lado do LED_C2) não podem ter linha passando por cima do vizinho: se passar, troca a borda.
2. **Lado da caixa.** Esquerda ou direita conforme o lado da placa onde fica o conector, equilibrando
   a quantidade dos dois lados.
3. **Ordem e faixas sem cruzamento.**
   - Até 8 caixas por lado: busca exata (todas as ordens viáveis), como hoje.
   - Mais que isso: ordem inicial pela regra de aninhamento (conector mais perto do canto = faixa mais
     interna e caixa mais próxima) e depois trocas locais até zerar cruzamentos.
   - Se mesmo assim sobrar cruzamento, divide a folha: as chamadas vão para duas folhas
     (ex.: energia em uma, LEDs e painel em outra).
4. **Espaço calculado.** Largura do corredor entre caixas e placa = número de faixas × espaçamento;
   a largura das caixas e o tamanho da placa se ajustam a isso. Nada de números fixos.
5. **Texto medido.** Largura do texto calculada por tabela de métricas da fonte (não por contagem de
   letras); quebra de linha e altura da caixa saem dessa medida.

## 3. Vista do gabinete

- Mesmas faixas encaixadas para os cabos, com as mesmas regras de cruzamento e verificação.
- Rótulos com prioridade: se dois rótulos colidem, o de menor prioridade muda de lugar (lista de posições
  candidatas ao redor do objeto) ou vira número com legenda.
- Setas de ar e peças sempre dentro da área desenhável: o `viewBox` é calculado pela caixa que envolve
  tudo (com margem), não fixo.

## 4. Folhas (NBR 10068 / 8196)

- Um formato por projeto (A3 retrato padrão; A4 ou A2 como opção).
- Escala escolhida automaticamente da série NBR 8196 (1:1, 1:2, 1:5, 1:10): a maior que cabe.
- Conteúdo (desenho, tabelas, notas, passo a passo) entra por **fluxo**: se não cabe na área livre acima da
  legenda, continua na folha seguinte (folha n/N). Tabela nunca invade a legenda.

## 5. Verificador automático (o que garante "funcionar sempre")

Roda em toda geração, sobre as caixas de cada elemento já posicionado:

| Verificação | Falha quando |
| --- | --- |
| Cruzamento de linhas | duas linhas de chamada ou dois cabos se cruzam ou se sobrepõem |
| Linha sobre caixa | uma linha atravessa uma caixa de chamada que não é a dela |
| Texto sobre texto | caixas de texto se sobrepõem |
| Texto sobre seta ou símbolo | texto encosta em seta de ar, marcador ou peça (exceto o próprio rótulo) |
| Fora da área | qualquer elemento passa do `viewBox` ou da moldura da folha |
| Invasão da legenda | qualquer elemento entra no retângulo da legenda |
| Texto pequeno | altura impressa < 2,5 mm |
| Escala | régua de conferência ≠ medida esperada na escala da folha |

Se falhar: tenta o próximo arranjo; se esgotar, usa o formato de segurança (numeração no desenho +
tabela, sem linhas). O relatório de geração diz qual formato foi usado e por quê.

### 5.1 Como o verificador mede (duas camadas)

1. **Medição real no navegador.** A folha é aberta num navegador sem janela (Edge ou Chrome, `--headless`),
   um script mede a caixa de cada elemento já desenhado (texto, seta, marcador, caixa, linha) e devolve
   em JSON. É a medida que o usuário vai ver impressa: sem estimativa de fonte.
2. **Geometria rápida em Python.** Cruzamento de linhas, linha sobre caixa e saída da área são calculados
   direto das coordenadas, sem navegador. É essa camada que roda nas centenas de casos do teste aleatório.

Cada elemento desenhado leva marcação para o verificador saber o que é permitido:

| Atributo | Valores | Uso |
| --- | --- | --- |
| `data-v` | `texto`, `caixa`, `linha`, `seta`, `marcador`, `peca`, `legenda`, `arte`, `salto` | tipo do elemento (`salto`: fio passando por cima de outro, sem ligação; único cruzamento permitido) |
| `data-id` | id único | aparece no relatório de defeito |
| `data-dono` | id da chamada ou do cabo | o que pertence ao mesmo item pode se tocar (texto dentro da própria caixa, linha no próprio marcador) |
| `data-halo` | `1` | texto com contorno: pode passar sobre linha, nunca sobre texto, seta ou marcador |
| `data-cont` | `1` | (extensão) `peca` que contém outras, como o gabinete: texto dentro dela é normal; só vale a borda |

`arte` (o desenho do manual) é fundo: não entra nas verificações de sobreposição.

Além da tabela da seção 5, o verificador também reprova: **caixa sobre caixa** (duas caixas de itens diferentes se
sobrepõem, inclusive tabela sobre bloco de notas) e **texto fora da própria caixa** (texto de uma chamada que passa da
caixa da mesma chamada). Código: `prototipo/verificador.py`; uso e limites no README, seção "Verificador".

## 6. Testes para publicar no GitHub

- **Casos fixos:** Sky Two, B550M + X3 (este) e builds sintéticos com 1, 5, 15 e 25 conexões.
- **Teste aleatório (fuzz):** gera centenas de configurações (placas diferentes, conectores em posições
  sorteadas, quantidades variadas) e exige zero falhas do verificador em todas.
- **Comparação visual:** as folhas dos casos fixos viram PDF e imagem de referência; mudança visual
  precisa ser aprovada.
- Integração contínua (GitHub Actions) roda tudo isso a cada mudança.

## 7. Ordem de trabalho

1. Verificador automático + testes que hoje reprovam o protótipo nos defeitos já vistos.
2. Motor de chamadas geral (itens 2.1–2.5) até o verificador passar no fuzz.
3. Vista do gabinete com viewBox calculado e rótulos com prioridade.
4. Folhas por fluxo e escala automática.
5. Levar para o gerador oficial (`fiacao/html_mapa.py`) e para o catálogo (arte + coordenadas).
