# Integração do motor de layout ao gerador oficial

Hoje o visual aprovado (vista lateral em escala, placa com chamadas, folhas A3, ondas de ar, roteador,
verificador) vive em `prototipo/` com dados **escritos no código** para um único PC (B550M + X3 MESH).
Objetivo: qualquer build aceito gera esse visual a partir dos **dados** (build + catálogo), sem código
específico de PC, e o verificador garante zero defeitos.

## 1. Onde fica o código

```
fiacao/layout/
  geometria.py      (de prototipo/geometria.py)
  roteador.py       (de prototipo/roteador.py)
  verificador.py    (de prototipo/verificador.py) + medir_layout.js
  gabinete.py       vista lateral em mm (de escala.gabinete), toda geometria vinda dos dados
  placa.py          placa com chamadas (de escala.placa_meia/organizar_chamadas/lados_e_entradas)
  folhas.py         folhas A3 NBR 10068/8196 (de escala.folha_*), paginação por fluxo
  conteudo.py       textos gerados dos dados: chamadas, tabela, passo a passo, verificações, cuidados
  pagina.py         página HTML (tela) — substitui fiacao/html_mapa.py
tools/pdf_vetor_svg.py   conversor de arte vetorial de manual (PDF) para SVG do catálogo (usa tools/extrator_pdf/leitor.py)
tools/extrator_pdf/      extrator de posição de conectores do manual (ver README)
```
`prototipo/` fica como está (referência), mas nada do pacote importa dele.

## 2. Dados novos (schema 1.2, compatível com 1.1)

### 2.1 Catálogo
- `Component.ilustracao` (opcional): `{arquivo: "catalog/arte/<slug>.svg", contorno: [x0, y0, x1, y1] (unidades da arte), fonte}`.
  Sem ilustração → placa esquemática (retângulo no form factor, conectores como blocos com nome).
- `Component.dimensoes_mm` (opcional): `{largura, altura, profundidade, fonte}` — medida com fonte, como os
  dados elétricos. Sem medida → contorno tracejado "medida não informada", tamanho mínimo dedutível.
- `Component.form_factor` (placa): `ATX` | `mATX` | `ITX` (244×244 para mATX etc., só se a fonte disser).
- `Port.coordenadas`: `{x, y}` em **mm a partir do canto superior esquerdo da placa** (já existe no schema;
  passa a ser usado). Sem coordenada → conector só na tabela, com aviso `SEM_POSICAO`.
- Gabinete (`tipo: "gabinete"`): `dimensoes_mm`, `montagens` = lista de `{id, local: frente|topo|traseira|shroud,
  tamanhos_fan: [120, 140], radiador: [120, 240, ...], fonte}`, `gpu_max_mm`, `cooler_max_mm`, `painel_frontal` (lista
  de conectores do painel com tipo) — tudo com fonte (montechpc.com para o X3).
- Fan/radiador/bomba: `dimensoes_mm`; fan: `tamanho_mm`, `iluminacao` (argb | rgb_fixo | nenhuma).

### 2.2 Build
- `montagem` (novo bloco): `{radiador: {montagem: <id>, opcoes_avaliadas: [...], aprovado_por, aprovado_em},
  fans: [{componente, montagem, sentido: entrada|saida}]}`. É a decisão aprovada pelo usuário (opção A/B).
- `Component.nome_curto` (opcional) para rótulos ("R1", "F2").

## 3. Regras de geração (nada fixo por PC)
- **Vista lateral:** gabinete pelas dimensões; placa posicionada pela norma do form factor (I/O na traseira,
  topo a uma folga fixa do teto, marcada como aproximada); fans pelas montagens; GPU no slot de cima
  (comprimento e espessura do catálogo); fonte no shroud; radiador pela decisão aprovada.
- **Cabos:** cada `connection` vira um pedido ao roteador: origem = peça (lado de saída deduzido da posição
  da peça no gabinete), destino = conector (borda de entrada mais próxima). Cadeias ARGB viram pedidos
  encadeados. Feixes (vários cabos da mesma peça) saem ordenados pelo destino.
- **Camadas:** energia/rotação (fan_*, sata, molex, 24 pinos, EPS, PCIe) e LEDs/botões/painel (argb, rgb,
  botão, F_PANEL, USB, áudio) — pela classe do tipo de porta.
- **Ondas de ar:** em todo fan com `sentido`, frio na entrada, quente na saída.
- **Chamadas da placa:** título "PORTA ← o que liga"; detalhe montado de: tensão/corrente com página da fonte,
  regra de BIOS aplicável, alertas da porta (ex.: 12 V perto de ARGB), guia de encaixe se houver no catálogo.
  Portas de risco (RGB 12 V com ARGB no build) e livres úteis (porta de teste) entram como chamadas.
- **Passo a passo:** ordem fixa por categoria (fora do gabinete → placa → refrigeração → fonte e cabos de
  energia → painel → fans → LEDs → placa de vídeo → conferência), com os números das ligações do build.
- **Verificações:** regras determinísticas novas em `rules.py`: `GPU_COMPRIMENTO` (gpu ≤ gpu_max do gabinete),
  `FONTE_POTENCIA` (fonte ≥ recomendada pela GPU), `RADIADOR_MONTAGEM` (tamanho suportado na montagem escolhida),
  `ENERGIA_GPU` (conectores PCIe suficientes). Sem dado → INDETERMINADO, como as outras regras.
- **Folhas:** escala automática da série NBR 8196 (a maior que cabe), conteúdo por fluxo (o que não couber vai
  para a folha seguinte), legenda com dados do aceite.

## 4. Garantias
- Toda geração roda o verificador rápido; se o navegador existir, o completo. Defeito → tenta outro arranjo →
  formato de segurança. O relatório (`--json`) diz o formato usado.
- Saída determinística (mesma entrada, mesmo HTML byte a byte).

## 5. Critérios de aceite
- B1 `exemplos/teste_e2e/build_aceito.json` (com catálogo atualizado) gera página e folhas **visualmente equivalentes** ao
  protótipo atual e com **zero defeitos** no verificador completo.
- B2 Sky Two (`fixtures/sky_two_aceito.json`, placa MSI sem ilustração) gera com placa esquemática e zero defeitos.
- B3 Teste aleatório: 20 builds sintéticos (placas esquemáticas com 4–14 conectores, gabinetes com montagens
  variadas) → zero defeitos na camada rápida.
- B4 Nenhum dado de PC escrito no código do pacote (teste que procura nomes de modelos em `fiacao/layout/`).
- B5 Todos os testes existentes passam (ajustar os que testavam o HTML antigo).

## 6. Estado da implementação

Feito conforme as seções 1 a 5; `fiacao/layout/` tem também `modelo.py` (build -> cena), `desenho.py` (marcação e peças SVG
comuns) e `estilos.py` (CSS). Decisões onde o contrato era aberto:

- **Numeração**: ordem fixa por categoria do tipo de porta (motores 1.., LEDs e porta livre de teste, Molex/SATA, 24 pinos, CPU,
  PCIe, painel frontal, resto); cadeia ARGB é um número só; a placa de vídeo no slot é uma ligação "de encaixe" (sem número
  próprio): a chamada do slot leva o número do cabo PCIe.
- **Chamadas de risco**: uma por porta RGB de 12 V livre (o protótipo juntava LED_CPU na chamada do LED_C1; o motor faz 15
  chamadas em vez de 14).
- **Direção das ligações**: `origem` = plugue do cabo, `destino` = o encaixe que o recebe (placa, placa de vídeo, fonte, passagem
  de outro dispositivo). O desenho trata a fonte como origem do traçado nos cabos entre a fonte e uma peça.
- **`montagem.fans`**: um item por fan físico (inclusive os 6 do chicote de um gabinete), com `rotulo`, `tamanho_mm` + `fonte`,
  `no_radiador` e `retirado` (fan de fábrica que sai do lugar: aparece no passo a passo, não no desenho).
- **Severidade**: `GPU_COMPRIMENTO` e `ENERGIA_GPU` sem como atender = ERRO; `FONTE_POTENCIA` abaixo do recomendado e
  `RADIADOR_MONTAGEM` fora da ficha = AVISO (recomendação e ficha não são prova de que não funciona).
- **Dados sem fonte**: o `montar` só copia os dados de layout do catálogo quando o build usa o layout em escala; build antigo
  (Sky Two) sai idêntico.


### 6.1 Acrescentado na 2ª simulação (29/11/2026)
- **Air cooler de torre** (`tipo: "cooler_ar"`): `dimensoes_mm` = largura do fan × altura (do processador ao topo) ×
  profundidade (aletas + fan). Na vista lateral fica sobre o socket (`pontos_ref.socket_cpu` da placa), visto de lado:
  aletas (profundidade − 25 mm) e o fan de perfil no lado da frente, soprando para a traseira. Sem medida: tracejado
  125 × 75 mm. O cabo do fan sai pela coluna do fan. Água (bomba) tem prioridade: com bomba no build, o cooler não é desenhado.
- **Regra `COOLER_ALTURA`**: altura do cooler ≤ `cooler_max_mm` do gabinete; passa = ERRO (a tampa não fecha); sem dado = INDETERMINADO.
- **Peças só de contorno** (fan da lateral, radiador da lateral) são recipientes (`data-cont="1"`): texto e número de cabo
  podem ficar dentro; só cruzar a borda é defeito. Os números de cabo desviam do símbolo ⊗/⊙ e do rótulo do fan.
- **Rótulos que não cabem**: com escala pequena (k > 1) o rótulo da fonte que não cabe nela vai para fora do gabinete;
  "TRASEIRA", "FRENTE" e "SHROUD" procuram lugar livre (ondas de ar do piso, fans) e entram na lista de ocupados.
- **Sorteio**: 80 builds sintéticos (convencional e câmara dupla, fans na lateral e no piso) com zero defeitos no navegador.
