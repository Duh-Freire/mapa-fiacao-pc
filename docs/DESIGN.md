# Assistente de fiação para PC: Fase 1 (MVP)

Entrada: lista de componentes e ligações em texto. Saída: JSON validado + relatório + alertas.
Fora da Fase 1: foto/visão computacional, desenho 2D/3D, app mobile, pesquisa automática na web.

## Stack

- Python 3.13, **só biblioteca padrão** (sem `jsonschema`, sem `pytest`; testes com `unittest`).
- Validação do schema por um validador mínimo próprio que cobre só o subconjunto usado em
  `schema/build.schema.json`: `type` (inclusive lista), `properties`, `required`,
  `additionalProperties: false`, `enum`, `const`, `items`, `minItems`, `pattern`, `minimum`,
  `anyOf`, `$ref` para `#/$defs/...`. Palavra-chave desconhecida no schema = erro (não ignorar em silêncio).
- Se `jsonschema` estiver instalado, os testes também validam com ele (teste pulado se não estiver).

## Pipeline

1. `texto → build JSON` (`fiacao/text_pipeline.py`): lê o formato de texto (abaixo), busca cada
   componente no catálogo local `catalog/*.json` pela chave `marca|modelo|revisao` (normalizada:
   minúsculas, espaços colapsados). Não achou → componente com `catalogo: "nao_encontrado"`,
   `portas: []` e alerta `CATALOGO_AUSENTE`. **Nunca inventar portas.**
2. Validação estrutural (schema) → erros com caminho JSON (`$.components[2].portas[0].tensao_v`).
3. Integridade (`fiacao/integrity.py`), lista em "Regras de integridade".
4. Regras elétricas determinísticas (`fiacao/rules.py`), lista em "Regras elétricas".
5. Relatório (`fiacao/report.py`): Markdown e JSON.

CLI: `python -m fiacao montar entrada.txt -o build.json` · `python -m fiacao validar build.json` ·
`python -m fiacao relatorio build.json -o relatorio.md [--json relatorio.json]`.
Código de saída: 0 sem ERRO; 1 com ERRO; 2 entrada inválida (schema/integridade).

### Formato de texto (entrada)

```
# comentário
build sky-two "Sky Two" 2026-11-22
componente mb    = MSI | B560M PRO-E | rev=null | bios=2.D1
componente ctrl  = Montech | GYPCB-22065B-1 | rev=null
componente r1    = Rise Mode | RM-WCB-04-ARGB fan | rev=null
ligar r1.argb_in -> ctrl.out5 | cabo="ARGB 3 pinos" | feito
ligar ctrl.argb_in -> - | cabo="ARGB IN" | intencionalmente_desconectado
cadeia ch-out5 = ctrl.out5 : r1, r2, bomba
bios mb | versoes=2.D1 | menu=Hardware Monitor > SYS_FAN1 | config=Modo | valor=PWM | pendente
```

## Regras de integridade (entrada inválida, código 2)

- I1 ids únicos: componentes; portas dentro do componente; conexões; cadeias; regras; fontes.
- I2 toda `PortRef`, `Chain.saida`, `Chain.dispositivos[]`, `BiosRule.componente` e `Valor.fonte` existe.
- I3 `Valor`: `verificado` ⇒ `valor` e `fonte` não nulos; `nao_verificado` ⇒ `valor` null.
- I4 `Source`: `manual` exige `url` e `pagina`; `pagina_fabricante` exige `url`.
- I5 `Connection`: `destino` null ⇔ status `intencionalmente_desconectado`. `origem` deve ter papel
  `plugue` ou `entrada_sinal`; `destino` papel `header` ou `passagem`.
- I6 cada porta `header`/`passagem` recebe no máximo uma conexão.
- I7 `Chain`: `dispositivos[0]` tem conexão para `saida`; `dispositivos[i]` tem conexão para uma porta
  `passagem` de `dispositivos[i-1]`, do mesmo `tipo` da saída.

## Regras elétricas (alertas)

Severidade: `ERRO` (pode danificar, ou ligação impossível) · `AVISO` (conferir) · `INDETERMINADO`
(falta dado verificado para decidir). Cada alerta tem `codigo`, `severidade`, `mensagem` (pt-BR),
`refs` (ids envolvidos). Ordem estável: severidade, depois código, depois id.

| Código | Regra |
| --- | --- |
| `TENSAO` | Plugue e porta de destino com tensões verificadas diferentes → ERRO. Caso crítico: `argb_3pin_5v` em porta de 12 V → ERRO com texto "queima os LEDs". Alguma tensão não verificada → INDETERMINADO. |
| `TIPO` | Tabela fixa de compatibilidade de `tipo` (abaixo). Par fora da tabela → ERRO. |
| `POLARIDADE` | Conector com `chaveado: false` em conexão `feito` sem `polaridade_conferida: true` → AVISO "confira a seta de 5 V". |
| `SOBRECARGA` | Para cada `header`/`passagem` raiz: soma de `consumo_a` de tudo que está nela (conexão direta ou cadeia inteira). Soma > `corrente_max_a` → ERRO; soma > 80% → AVISO. Qualquer parcela ou limite não verificado → INDETERMINADO, listando quais valores faltam. |
| `OCUPACAO` | Porta com `obrigatorio_ocupado: true` sem conexão `feito` → AVISO. |
| `PONTA_SOLTA` | `passagem` do último dispositivo de uma cadeia sem conexão → AVISO "pinos de 5 V expostos: isolar". |
| `PENDENTE` | Conexão ou `BiosRule` com status `pendente` → AVISO. |
| `BIOS_VERSAO` | `BiosRule` cujo `bios_versoes` não contém a `firmware.versao` do componente → AVISO "regra conferida em outra versão de BIOS". Componente sem firmware → INDETERMINADO. |
| `CATALOGO_AUSENTE` | Componente `nao_encontrado` → AVISO "sem manual: mapa incompleto". |
| `CATALOGO_PENDENTE` | Componente com `curadoria.nivel = pendente` (dados do acervo de uma só montagem) → AVISO "conferir na peça e no manual". |
| `CATALOGO_DIVERGENTE` | Componente com `curadoria.nivel = divergente` (montagens discordam; portas do acervo não usadas, `nao_encontrado`) → AVISO, no lugar de `CATALOGO_AUSENTE`. |
| `DADO_SINTETICO` | Alguma fonte `teste_sintetico` → AVISO no topo do relatório. |

Compatibilidade de `tipo` (plugue → destino): `fan_4pin_pwm → fan_4pin_pwm`; `fan_3pin_dc → fan_4pin_pwm | fan_3pin_dc`;
`fan_4pin_pwm → fan_3pin_dc` (AVISO: sem controle PWM); `argb_3pin_5v → argb_3pin_5v`; `rgb_4pin_12v → rgb_4pin_12v`;
`sata_power → sata_power`; `botao_2pin → botao_2pin`. Sinal PWM de controladora (`entrada_sinal` `fan_4pin_pwm`) → header `fan_4pin_pwm`.

## Relatório

1. Aviso fixo no topo: "Confira este mapa com os manuais antes de ligar o PC. Itens 'não verificado' não têm fonte."
2. Resumo: contagem por severidade; número de valores não verificados.
3. Tabela `# | Cabo | Sai de | Vai para | Situação | Nota` (Origem → Destino → Status).
4. Cadeias: saída, ordem, carga somada (ou "indeterminada: faltam X, Y").
5. Alertas.
6. Regras de BIOS com versão aplicável.
7. Fontes usadas e lista de dados não verificados.

O relatório nunca mostra um número de corrente/tensão sem a fonte ao lado, e nunca escreve "OK" para um
canal cuja carga é indeterminada.

### Página HTML no padrão ABNT (`fiacao/layout/abnt.py`)

Estrutura de relatório técnico (NBR 10719), numeração progressiva (NBR 6024), sumário (NBR 6027), resumo (NBR 6028),
referências (NBR 6023):
- Pré-textuais: folha de rosto (identificação + indicadores da verificação), faixa NÃO CONFERIDO / DADOS ALTERADOS,
  aviso de segurança, termo de conferência (no lugar da folha de aprovação), resumo com palavras-chave, lista de
  figuras, lista de quadros, sumário.
- Textuais: 1 Introdução (peças, observações) · 2 Decisões de montagem e compatibilidade (decisão, verificações, fotos)
  · 3 Mapa de ligação (convenções, vista lateral, placa-mãe, ligação ponto a ponto) · 4 Procedimento de montagem
  (passo a passo, checklist) · 5 Verificação elétrica (conferências, cadeias, alertas, avisos do desenho) · 6 Folhas
  para imprimir (A3) · 7 Considerações finais (sugestões, dados sem fonte). Seção vazia não ganha número.
- Pós-textual: Referências, sempre por último, em ordem alfabética; autor = entidade (fabricante pelo domínio, mantenedor
  da norma, MONTADOR para informação do usuário).
- Figura e quadro: título em cima ("Figura 1 – ..."), fonte embaixo ("Fonte: ...").
- Impressão: A4 com margens 3/2/2/3 cm e número da página no canto superior direito a partir da introdução; folhas de
  desenho em página A3 própria (`@page folha`). `python -m fiacao pdf` gera o PDF completo.

## Critérios de aceite

- A1 `fixtures/sky_two.txt` → `montar` gera `build.json` válido no schema e na integridade, e o
  relatório cobre cada uma das 11 linhas da tabela do mapa Sky Two (uma linha do mapa pode virar várias
  conexões, uma por plugue; mesmos destino e situação). A `OUT6` aparece como porta livre.
- A2 No Sky Two: `PENDENTE` para o BIOS do `SYS_FAN1`; `SOBRECARGA` INDETERMINADO na `OUT5`
  (limites e consumos sem fonte); nenhum ERRO; `OCUPACAO` silenciosa (FAN1 ocupado).
- A3 Regressão da sobrecarga (`fixtures/sobrecarga_led.json`, dados `teste_sintetico`): cadeia cujo
  consumo somado passa do limite → ERRO `SOBRECARGA`; mesma cadeia a 85% → AVISO; a 50% → sem alerta.
- A4 Plugue ARGB 5 V ligado num header de fan 12 V → ERRO `TENSAO` (com "queima") e ERRO `TIPO`.
- A5 Cada regra de integridade I1–I7 tem um teste com entrada inválida que falha com mensagem e caminho.
- A6 `Valor` com `status: nao_verificado` e `valor` preenchido é rejeitado (I3).
- A7 Componente fora do catálogo → `CATALOGO_AUSENTE`, portas vazias, nada inventado.
- A8 `BiosRule` com versão diferente da BIOS do componente → `BIOS_VERSAO`.
- A9 Saída determinística: mesma entrada → mesmo JSON e mesmo relatório, byte a byte.
- A10 `python -m unittest discover -s tests` passa sem dependências externas.

## Dados do catálogo (regra de procedência)

Só entra valor `verificado` com fonte real. Para a Fase 1:
- Tensão 12 V de fan 4 pinos (header e plugue do motor): fonte `padrao_industria` "Intel 4-Wire PWM Controlled Fans Specification".
  Não vale para bomba de 3 pinos nem para o cabo PWM-IN da controladora (ficam `nao_verificado`).
- `POWER IN` da controladora é `plugue` (consome energia da fonte), não `entrada_sinal`.
- Tensão 5 V das saídas ARGB da controladora: fonte `observacao_usuario` (seta 5 V impressa nas saídas, mapa de 22/11/2026).
- Tensão 5 V dos plugues ARGB de 3 pinos: fonte `padrao_industria` (ARGB 3 pinos 5 V-D-G).
- **Todas as correntes (limite por porta e consumo de LED/motor): `nao_verificado`, `valor: null`**, até
  haver manual com URL e página.

### Cruzamento com as normas dos conectores (`fiacao/normas.py`)

Na avaliação (regras, relatório, desenho), nunca gravado no build (o aceite continua cobrindo só os dados das peças):
- Tensão única fixada pela norma, onde a porta está `nao_verificado`: EPS 4+4 e PCIe 6+2 = 12 V (`norma-atx`), headers
  USB 2.0/3 = 5 V (`norma-usb`), fan de 3/4 pinos = 12 V (`intel-4pin-pwm`; só placa-mãe, fan, cooler e gabinete; bomba e
  PWM-IN da controladora ficam de fora).
- Várias tensões pela pinagem (24 pinos, Molex, SATA, slot PCIe): mesmo tipo dos dois lados → tensão confere pela norma.
- Limite do header pela norma: USB 3 = 1,8 A e USB 2.0 = 1 A (2 portas), slot PCIe x16 = 5,5 A em +12 V.
- Carga limitada pela norma (slot PCIe 75 W, portas USB): a regra de sobrecarga não fica indeterminada.
- Só sinal (F_PANEL, HD Audio, botão): sem tensão nem carga a conferir. Cabos de energia da fonte para a placa e a GPU:
  capacidade conferida pela potência da fonte (`FONTE_POTENCIA`, `ENERGIA_GPU`), não por corrente de porta.
- "Valores não verificados" conta só portas em uso e campos que se aplicam (`normas.aplicavel`).
- Meio de cadeia (passagem de uma peça cujo plugue do mesmo tipo já está ligado; ex.: encaixe entre fans, cabo Y do
  kit): carga indeterminada não vira alerta próprio nem conta o limite como "não verificado"; a porta-raiz da cadeia já
  lista tudo o que falta (`rules.alimentada_pela_cadeia`). Erro ou aviso de carga calculável continuam aparecendo.
- Elo de cadeia no desenho: só a ligação do mesmo tipo de conector da saída (duas peças podem ter mais de uma ligação
  entre si, como motor pelo cabo Y e ARGB).
- Ligação `planejada` = do mapa, a fazer na montagem: não gera `PENDENTE` e ocupa a porta obrigatória.
- O relatório mostra "O que foi conferido": por ligação, encaixe, tensão e carga, com a base de cada conclusão.
- Ligações e nomes de porta do Sky Two: fonte `observacao_usuario` (mapa HTML e vídeo IMG_5262).

## Perguntas em aberto (com o padrão adotado até resposta)

1. Manuais: você tem os PDFs da MSI B560M PRO-E, da Montech Sky Two e do Rise Mode? Padrão: correntes ficam "não verificado".
2. Limiar de AVISO de sobrecarga: 80% do limite? Padrão: 80%.
3. Nomes impressos `CPU_FAN1`/`SYS_FAN1`: confirmados na placa? Padrão: fonte `observacao_usuario`, com nota "confira".
4. O pipeline de texto deve aceitar descrições livres ("water cooler rise mode 240")? Padrão: não; só o formato acima.
5. Onde guardar o catálogo depois do MVP (repositório, servidor)? Padrão: arquivos locais em `catalog/`.
6. Custo/limite de pesquisa, privacidade de fotos e modo offline: não se aplicam à Fase 1 (tudo local, sem rede).

## Fase 1b (implementada): resumo

Detalhes em `docs/FLUXO_COLETA.md`. No código:

- Integridade nova: I8 (`referencia_loja` e `foto_usuario` nunca sustentam `Valor` verificado), I9
  (`pesquisa_fabricante` exige `url`; `Valor` verificado exige `confirmado_por: usuario` e `confirmado_em`),
  I10 (`foto_usuario` exige `arquivo` e `confianca`).
- Regra `ACEITE` (`fiacao/aceite.py`, `fiacao/rules.py`): sem aceite, AVISO; hash diferente, ERRO. Firmware
  `desconhecida`: `BIOS_VERSAO` INDETERMINADO.
- Sugestões (`fiacao/sugestoes.py`: `DIVIDIR_CADEIA`, `PORTA_DE_TESTE`, `BOMBA_HEADER`, `ENVIAR_MANUAIS`) e checklist
  do primeiro boot (`fiacao/checklist.py`) são calculados do build, não gravados nele (o schema não tem bloco
  `sugestoes`).
- CLI nova: `aceite` (código 3 sem `--concordo`) e `html` (arquivo único; `fiacao/html_mapa.py`).
