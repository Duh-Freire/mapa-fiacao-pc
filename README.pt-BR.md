# mapa-fiacao-pc: mapa de fiação de PC para agentes e linha de comando

> Transforma as peças de um PC (digitadas ou fotografadas) num mapa de fiação em escala: onde liga cada fan, bomba,
> fita ARGB e cabo de controladora, cada valor com a fonte no manual do fabricante e um termo de conferência antes de
> ligar. Como o mapa de mesas de um casamento: cada cabo tem um lugar certo, e você confere o mapa antes de abrir as
> portas. Exemplo: MSI B560M PRO-E + gabinete Montech SKY TWO + water cooler Rise Mode de 240 mm → 20 cabos numerados,
> a controladora desenhada atrás da bandeja, folhas A3 em escala e alertas como a polaridade do ARGB.

*English: [README.md](README.md). Regiões e idiomas: `--regiao BR|US|INT` (veja `docs/ESTRATEGIA_GLOBAL.md`).*

<!-- doacao-topo:inicio -->
[![Apoie com Pix](https://img.shields.io/badge/Pix-apoie_o_projeto-32BCAD)](#apoie-o-projeto)

> **Gratuito e de código aberto.** Se o mapa te poupou tempo ou uma peça queimada, [apoie o projeto](#apoie-o-projeto) com um Pix de qualquer valor: ajuda a manter o acervo de peças e as próximas versões.
<!-- doacao-topo:fim -->

<p align="center">
  <a href="docs/imagens/folha_1_placa.png"><img src="docs/imagens/folha_1_placa.png" width="49%" alt="Folha 1/2: MSI B560M PRO-E em 1:1 com os cabos coloridos nas posições medidas dos conectores, balões numerados, detalhe 2:1 dos conectores de fan e a lista de cabos"></a>
  <a href="docs/imagens/folha_2_gabinete.png"><img src="docs/imagens/folha_2_gabinete.png" width="49%" alt="Folha 2/2: lateral do gabinete Montech SKY TWO em 1:2 com o hub, os fans, o water cooler de 240 mm, a RX 6600, os cabos na frente e atrás da bandeja e o quadro completo de cabos"></a>
</p>

*Duas folhas A3 desenhadas a partir de uma montagem real, da simulação da própria skill (`exemplos/sky_two_completo/`): MSI B560M PRO-E + Montech SKY TWO + water cooler Rise Mode de 240 mm, com a mesma numeração dos 20 cabos do mapa que a skill gera. A folha 1/2 mostra as conexões da placa-mãe em 1:1; a folha 2/2, a lateral do gabinete e todos os cabos em 1:2. Moldura, legenda e escalas seguem a NBR 10068 e a NBR 8196. As posições dos conectores foram medidas no manual; os desenhos são nossos, porque desenho de fabricante nunca é distribuído. Clique numa folha para ver em tamanho real.*

Lê uma lista de componentes e ligações em texto, junta com o catálogo local de modelos e gera um
build em JSON, um relatório em Markdown e alertas de segurança elétrica. Python 3.13, só biblioteca
padrão. A especificação está em `docs/DESIGN.md` (Fase 1), `docs/FLUXO_COLETA.md` (Fase 1b: coleta
assistida e termo de aceite), `docs/MOTOR_LAYOUT.md` e `docs/INTEGRACAO_LAYOUT.md` (Fase 2: mapa em escala, com folhas A3 e
verificador de layout).

## Estrutura de pastas

| Pasta | O que tem |
|---|---|
| `SKILL.md` | instruções da skill (o fluxo em 5 etapas) |
| `fiacao/` | o programa (Python, só biblioteca padrão) |
| `schema/` | contrato dos dados (`build.schema.json`) |
| `catalog/` | fichas das peças, cada valor com a sua fonte |
| `docs/` | projeto, fluxo de coleta, acervo e layout |
| `exemplos/` | simulações completas: `sky_two_completo` (a das folhas acima, 20 cabos), `sky_two` (a 1ª versão, só a controladora), `teste_e2e` (1ª simulação), `teste_e2e_2` (cooler a ar), `pc_real` |
| `fixtures/` | entradas usadas pelos testes |
| `tests/` | testes (`python tools/testar.py --rapido` no dia a dia; veja "Testes") |
| `tools/` | extrator de conectores do manual em PDF e `testar.py` (testes em paralelo) |
| `prototipo/` | visual aprovado que os testes de layout comparam |

**Material de terceiros fica fora do git** (veja `.gitignore`): `dados_locais/` (manuais e fotos baixados),
`catalog/arte/` (desenhos das placas tirados dos manuais) e os mapas gerados que embutem esses desenhos ou fotos.
O catálogo público leva só fatos com a fonte; cada instalação gera a arte a partir do manual que o próprio usuário baixa.

## Aviso de segurança

**Confira o mapa com os manuais antes de ligar o PC.** Este programa não substitui o manual da placa,
da fonte ou do periférico. Um dado errado pode queimar hardware.

- Valor sem fonte fica `não verificado`, e a regra que depende dele responde `INDETERMINADO` (nunca "atende").
  Muitos fabricantes não publicam corrente nem consumo de fan, bomba e ARGB: nesses casos o indeterminado é legítimo
  e o mapa pede para conferir na peça.
- Os nomes `CPU_FAN1` e `SYS_FAN1` seguem o que o usuário informou: confira o nome impresso na placa.
- `fixtures/sobrecarga_led.json` usa números inventados (`teste_sintetico`) só para testar. O relatório avisa.
- `fixtures/coleta_1b.json` é sintético (URLs `example.invalid`, descrições "fixture de teste"): serve para testar
  a coleta da Fase 1b e não vale para PC de verdade.
- **Documentos jurídicos em `docs/legal/`** (pt-BR e inglês): termos de uso, aviso de segurança e
  responsabilidade, política de privacidade (LGPD/GDPR), termo de contribuição (CC BY 4.0), aviso de marcas e
  natureza do termo de conferência. Foram redigidos a partir da lei, sem revisão de advogado inscrito na OAB;
  antes de uso comercial, vale uma revisão profissional. O aceite registra quem conferiu e a impressão digital dos
  dados; não é laudo técnico nem garantia de que o mapa está certo.

## Como rodar

```
python -m fiacao montar fixtures/sky_two.txt -o fixtures/sky_two.json
python -m fiacao validar fixtures/sky_two.json
python -m fiacao relatorio fixtures/sky_two.json -o exemplos/sky_two/sky_two_relatorio.md [--json exemplos/sky_two/sky_two_relatorio.json]
python -m fiacao aceite fixtures/sky_two.json --responsavel "Montador Teste" --papel montador     --data-hora 2026-11-26T10:00:00-03:00 --concordo -o fixtures/sky_two_aceito.json
python -m fiacao html fixtures/sky_two_aceito.json -o exemplos/sky_two/sky_two_mapa.html
python -m fiacao pdf exemplos/teste_e2e/build_aceito.json -o exemplos/teste_e2e/mapa_fiacao.pdf
python -m fiacao verificar-layout exemplos/teste_e2e/mapa_fiacao.html
python -m fiacao catalogar --de-build exemplos/teste_e2e/build_aceito.json --componente mb --componente fonte --componente x3fans
python -m fiacao montar exemplos/teste_e2e/entrada.txt -o exemplos/teste_e2e/build.json
python tools/testar.py --rapido      # testes no dia a dia, em paralelo (~1 min)
python tools/testar.py               # suíte completa, em paralelo (~2 min); antes de publicar ou de mexer no layout
```

Código de saída: `0` sem ERRO; `1` há alerta ERRO ou defeito de layout (o arquivo é gerado mesmo assim; no `aceite` nada é
gravado); `2` entrada inválida (texto, schema ou integridade I1 a I13); `3` só no `aceite`: sem `--concordo`, o texto do
termo é mostrado e nada é gravado. No `catalogar`: `0` gravado (ou nada a fazer), `1` recusado, `2` entrada inválida.
No `pdf` e no `verificar-layout`, `2` também quando não há navegador (Edge ou Chrome) ou ele falha.

### Aceite (termo de conferência)

```
python -m fiacao aceite build.json --responsavel NOME --papel montador|usuario_final     [--corrigido ID ...] [--data-hora AAAA-MM-DDTHH:MM[:SS][fuso]] [--concordo] -o saida.json
```

Sem `--concordo` o comando só imprime o termo e sai com código 3. Com `--concordo` (e sem ERRO no `validar`) grava
o build com `schema_version` 1.1 e o bloco `aceite`: responsável, papel, data e hora, texto do termo, fontes
confirmadas pelo usuário, itens corrigidos, itens não verificados (`componente.porta.campo`) e o `sha256` dos dados.
O `sha256` é do JSON canônico do build sem o bloco `aceite` (chaves ordenadas, listas por id, `ensure_ascii=False`,
separadores `,` e `:`, UTF-8). Sem aceite, o validador dá AVISO `ACEITE`; se um dado mudar depois, dá ERRO `ACEITE`
("dados alterados após o aceite"). Para aceitar de novo, rode `aceite` outra vez no build alterado.

### Mapa em HTML (layout em escala)

`python -m fiacao html build.json -o mapa.html` gera um arquivo único, sem biblioteca nem rede, que abre no celular. O
único código da página é o botão de imprimir (`window.print()`). Conteúdo, nesta ordem: termo de aceite (ou a faixa
"NÃO CONFERIDO"; faixa vermelha se o hash não bater), aviso de segurança, **decisão de montagem aprovada** (com as
alternativas avaliadas, só para registro), **vista lateral do gabinete em escala** (duas camadas: energia/rotação e
LEDs/botões/painel; fans com ondas de ar pelo sentido; cabos roteados sem cruzamento), **placa-mãe ampliada** com uma
chamada numerada por conector, **verificações de compatibilidade**, tabela de ligação ponto a ponto, passo a passo,
cadeias com carga, alertas, **sugestões** (`fiacao/sugestoes.py`), checklist do primeiro boot (`fiacao/checklist.py`),
fontes com link e as **folhas A3** para imprimir. As sugestões, o checklist, o passo a passo e as verificações são calculados
na hora a partir do build e não são gravados no JSON.

Tudo vem dos dados (build + catálogo): o código de `fiacao/layout/` não conhece nenhum modelo de peça.

- **Vista lateral** (`gabinete.py`): gabinete, placa (posição pela norma do form factor, marcada como aproximada), fonte,
  placa de vídeo no slot de cima, bomba sobre o socket, radiador e fans, tudo em milímetros reais (1 unidade = 1 mm). Peça sem
  medida no catálogo (radiador, bomba...) é desenhada **tracejada**; gabinete sem medida: contorno mínimo tracejado.
- **Placa** (`placa.py`): desenho vetorial do manual (`ilustracao` + `coordenadas` em mm do canto superior esquerdo da placa).
  Sem desenho: **placa esquemática** (retângulo no tamanho do catálogo, ou tracejado se não houver medida) com um bloco por
  conector, em posições geradas pelo motor (avisadas como aproximadas). Porta sem coordenada numa placa com desenho vai só
  para a tabela, com o aviso `SEM_POSICAO`. O arquivo SVG fica em `catalog/arte/` e é conferido pelo `sha256` do catálogo.
- **Numeração dos cabos**: ordem fixa por categoria (motores, LEDs e porta livre de teste, Molex/SATA, 24 pinos, CPU, PCIe,
  painel frontal); o mesmo número aparece nos desenhos, nas chamadas, nas tabelas e no passo a passo.
- **Folhas A3** (`folhas.py`): NBR 10068 (margem esquerda de 25 mm, legenda no canto) e NBR 8196 (escala da série 1:1, 1:2,
  1:5, 1:10: a maior em que o desenho cabe); o conteúdo continua na folha seguinte (folha n/N) se não couber acima da legenda.
- **Verificações** (`rules.py`): `GPU_COMPRIMENTO`, `FONTE_POTENCIA`, `ENERGIA_GPU` e `RADIADOR_MONTAGEM`. Cada uma tem
  situação "atende", "erro", "aviso" ou "indeterminado" (sem dado nunca vira "atende"); só as que não atendem viram alerta.
- **Garantia**: toda geração roda o verificador de layout (camada rápida sempre; medição no navegador se houver Edge ou Chrome,
  salvo `--rapido`). Defeito num desenho: tenta outro arranjo; esgotados, usa o **formato de segurança** (sem linhas: o número vai
  junto do conector, e a tabela diz o resto). `--json arq.json` grava o formato usado por desenho, os avisos e os defeitos que
  sobraram; defeito que sobra faz o comando sair com código `1`.

`python -m fiacao pdf build.json -o mapa.pdf` gera o PDF pelo navegador sem janela: o relatório em A4 e as folhas A3 (sem navegador:
mensagem clara e código `2`). A página imprimida é a mesma da tela. Para imprimir, use "tamanho real".

## Formato de texto

Veja o cabeçalho de `fiacao/text_pipeline.py` e o exemplo `fixtures/sky_two.txt`. Resumo:

```
build sky-two "Sky Two" 2026-11-22
componente mb = MSI | B560M PRO-E | rev=null | bios=2.D1
ligar r1.argb -> ctrl.out5 | cabo="ARGB 3 pinos" | feito
ligar ctrl.argb_in -> - | cabo="ARGB IN" | intencionalmente_desconectado
cadeia ch-out5 = ctrl.out5 : r1, r2, bomba
bios mb | versoes=2.D1 | menu=Hardware Monitor > SYS_FAN1 | config=Modo | valor=PWM | pendente
```

Layout em escala (schema 1.2), diretivas opcionais:

```
componente r1 = Rise Mode | RM-WCB-04-ARGB fan | rev=null | nome_curto=R1
montagem radiador = topo | componente=radiador | aprovado_por="Teste" | aprovado_em=2026-11-27
opcao topo | titulo="A. Radiador no topo" | situacao=recomendada | resumo="..." | ponto="..." | ponto="..." | fonte=ID
opcao frente | titulo="B. Radiador na frente" | situacao=nao_consta_na_ficha | resumo="..."
fan fr1 = r1 | rotulo=R1 | montagem=topo | sentido=saida | no_radiador
fan ff1 = x3fans | rotulo=F1 | montagem=frente | sentido=entrada | tamanho=140 | fonte=ID
fan ft1 = x3fans | rotulo=T1 | montagem=topo | tamanho=120 | fonte=ID | retirado
```

`montagem` guarda a decisão que o **usuário aprovou** (qual montagem do gabinete recebe o radiador); `opcao`, as alternativas que ele
viu; `fan`, cada fan físico com o sentido do ar (`entrada` ou `saida`). `tamanho=` exige `fonte=`. Quando o build usa o layout
(componente com ilustração, form factor ou montagens no catálogo, gabinete, placa de vídeo, ou uma dessas diretivas), os dados de
layout do catálogo vão para o build e `schema_version` sai `1.2`; build sem nada disso (como o Sky Two) sai byte a byte como antes.

Para o PC desmontado: `bios=desconhecida` no componente, ligações com status `pendente` e regras de BIOS com
status `conferir_no_primeiro_boot` (`versoes=` é texto livre, ex.: `versoes=manual Rev. 1201`). A diretiva `fonte`
aceita `confirmado_por=usuario | confirmado_em=AAAA-MM-DD` (juntos) para fontes `pesquisa_fabricante` que o usuário já
confirmou; fonte declarada no texto serve a regras de BIOS e nunca cria valor elétrico (os valores vêm só do
catálogo). O `schema_version` sai `1.1` quando o build usa algo da Fase 1b. Exemplo completo:
`exemplos/teste_e2e/entrada.txt`.

Na ligação, a origem é o lado que consome (plugue ou entrada) e o destino é a porta que fornece
(header ou passagem). Componente fora do catálogo vira `nao_encontrado`, sem portas e com alerta
`CATALOGO_AUSENTE`: o programa nunca inventa porta.

## Catálogo

Um arquivo por modelo em `catalog/*.json`, buscado por `marca|modelo|revisao`. Os sete modelos da Fase 1 trazem só
as portas que o mapa do Sky Two mostra (nenhuma corrente verificada); `gigabyte_b550m-aorus-elite.json`,
`msi_mag-a650bn.json` e `montech_x3-mesh-chicote-de-fans.json` vieram de um build confirmado e assinado
(`exemplos/teste_e2e/build_aceito.json`). Para o layout em escala há também o gabinete Montech X3 MESH, a placa de vídeo ASRock
RX 6600 Challenger D e o radiador Rise Mode RM-WCB-04-ARGB (sem medida); o desenho da B550M fica em
`catalog/arte/gigabyte_b550m-aorus-elite.svg` (feito com `tools/pdf_vetor_svg.py` a partir da p. 4 do manual).

Campos de layout (schema 1.2, todos opcionais): `form_factor`, `ilustracao` (`arquivo` em `catalog/arte/`, `contorno` na arte,
`fonte`, `sha256`), `dimensoes_mm` (largura, altura, profundidade, `fonte`), `tamanho_mm` e `iluminacao` (fans),
`montagens` e `gpu_max_mm`/`cooler_max_mm`/`painel_frontal` (gabinete), `potencia_w` e `modular` (fonte),
`potencia_recomendada_w` (placa de vídeo), `pontos_ref` (ex.: `socket_cpu`); na porta, `coordenadas` (mm a partir do canto
superior esquerdo da placa) e `guia` (dica de encaixe com fonte). **Toda medida tem fonte** (integridade I11 a I13: loja e foto
nunca sustentam medida; pesquisa do fabricante só depois da confirmação do usuário); sem fonte, a medida fica ausente e o
desenho mostra tracejado. As portas novas (ATX, ATX_12V, PCIe, painel frontal) ficam `nao_verificado`: nenhuma fonte
registrada sustenta tensão ou corrente delas. Atenção: a potência (650 W) e os 2 cabos PCIe 6+2 da MSI MAG A650BN apontam
para o datasheet já citado no catálogo, cujo texto confirmado só descreve SATA, Molex e as correntes das saídas; confira.

Campo opcional `revisao_candidatas`: com `rev=1.1` no texto, vale a entrada de revisão 1.1 ou, se não houver, a entrada
(de revisão nula) que lista 1.1 nas candidatas; o componente fica com a revisão informada. Casamento exato tem
prioridade; duas entradas casando é erro. Com `rev=null`, a entrada vem com as suas candidatas.

### Gravar peças confirmadas no catálogo

```
python -m fiacao catalogar --de-build BUILD.json --componente ID [--componente ID ...] [--substituir] [--catalogo DIR]
```

Só entra no catálogo o que um responsável assinou: o build precisa ser válido (schema e integridade) e ter `aceite`
com SHA-256 que confere (sem aceite ou hash errado: código `1`; build inválido: `2`). Cada componente vira uma entrada
(`marca`, `modelo`, `nome`, `tipo`, `revisao`, `revisao_candidatas`, `portas`, `sources`) sem `id`, `firmware` e
`catalogo`, com as portas como estão e só as fontes citadas por algum valor das portas dele, copiadas como estão
(com `confirmado_por`/`confirmado_em`). Não entra valor elétrico novo, nem fonte `pesquisa_fabricante` sem
`confirmado_por: usuario`, nem fonte de loja, foto ou sintética sustentando valor verificado. O arquivo se chama
`marca_modelo[_rev-<revisao>].json` (minúsculo, sem acento); se já existe entrada com a mesma chave (mesmo que com
outro nome de arquivo): conteúdo igual, nada a fazer (código `0`); diferente, código `1` com o resumo das diferenças,
a menos que use `--substituir`. Fonte de mesmo `id` com conteúdo diferente em outro arquivo também dá `1`. Em qualquer
erro nada é gravado, nem as outras peças do mesmo pedido. Uma ficha com bloco `curadoria` (vinda do acervo) é igual ao
build quando os dados batem: a curadoria não conta como diferença.

### Contribuir com o acervo de todos

```
python -m fiacao contribuir --de-build BUILD.json --componente ID [--componente ID ...] -o pacote.json [--data AAAA-MM-DD]
python -m fiacao acervo validar|validar-pacote|incorporar|curar PASTA [--pacote P] [--simular] [--peca ARQ --revisor APELIDO [--adotar SHA]]
python -m fiacao acervo indice PASTA --versao AAAA.MM.DD [--conferir]
python -m fiacao acervo atualizar [--fonte https://...|PASTA] [--confirmar]
python -m fiacao acervo status
```

- **`atualizar`:** sem `--confirmar`, mostra o plano (código 3). Com ele, baixa só o que mudou, confere o SHA-256 de
  cada peça e só troca a cópia de `dados_locais/acervo/` se tudo bater. O `montar` sem `--catalogo` usa essa cópia,
  mas a peça que você gravou com `catalogar` vale sobre a do acervo.

- **`contribuir`:** gera o pacote só com os dados das peças e o SHA-256 do aceite. Nada é enviado.
- **`acervo`:** ferramentas do repositório do acervo.
- **Níveis:** pendente, confirmado, curado e divergente.
- **Detalhes:** `docs/CONTRIBUIR_ACERVO.md`. O repositório só de dados é montado com `tools/montar_repo_acervo.py`.

## Verificador

Toda página gerada passa por um verificador de layout (contrato em `docs/MOTOR_LAYOUT.md`, seções 5 e 5.1; código em
`fiacao/layout/verificador.py` e `medir_layout.js`). Só biblioteca padrão. O protótipo aprovado continua em `prototipo/`
como referência visual e para os testes de equivalência (`python prototipo/gerar_prototipo.py`); o pacote não importa dele.

```
python -m fiacao verificar-layout mapa.html [--so-geometria]
```

Saída: defeitos agrupados por regra, com ids, folha e posição em mm. Código `0` sem defeitos, `1` com defeitos,
`2` sem navegador ou falha na medição.

- **Camada rápida** (`geometria_rapida`, Python puro, milissegundos): cruzamento de linhas, linha sobre caixa de outro
  dono e elemento fora do `viewBox`, a partir das coordenadas que o gerador escreveu. É a que serve para o teste aleatório.
- **Medição no navegador** (`medir_no_navegador` + `verificar`): abre uma cópia do HTML no Edge ou Chrome sem janela
  (`--headless`), mede a caixa real de cada elemento marcado com `data-v` (largura de texto incluída, nada estimado) e
  aplica as regras: texto sobre texto, seta, marcador ou peça, linha sobre texto sem contorno, caixa sobre caixa,
  texto fora da própria caixa, fora da moldura, invasão da legenda, texto menor que 2,5 mm e elemento cortado pelo `viewBox`.
  As folhas A3 são medidas com zoom 1. O navegador é achado sozinho; a variável `NAVEGADOR` aponta para outro executável.
  Sem navegador, os testes que dependem dele são pulados.
- Tolerância de 0,3 mm nas bordas. "Altura" do texto é o tamanho da fonte em mm. O verificador não confere a escala
  da folha (régua de conferência) e a camada rápida não vê a largura do texto.

Testes: `python tools/testar.py` roda a suíte em paralelo, uma classe de teste por processo, as mais demoradas
primeiro (~2 min numa máquina de 6 núcleos; `python -m unittest discover -s tests`, em fila, leva ~5 min). Com
`--rapido` (~1 min), os testes de sorteio usam 5 sementes em vez de 12 ou 20; as placas de 13 e 14 conectores, que
são as que mais custam, ficam para a rodada completa. Os testes que abrem o navegador são pulados sem Edge ou Chrome.
`tests/test_layout_verificador.py` tem um caso que passa e um que falha para cada regra, os cinco defeitos já vistos no
protótipo e a verificação do `mapa_prototipo.html` (zero defeitos). `tests/test_layout_integracao.py` cobre os critérios de
aceite da integração (docs/INTEGRACAO_LAYOUT.md, seção 5): B1 (teste ponta a ponta equivalente ao protótipo e zero defeitos no
navegador), B2 (Sky Two com placa esquemática), B3 (20 builds sintéticos, `tests/sintetico.py`), B4 (nenhum nome de peça em
`fiacao/layout/`), além de formato de segurança, ilustração, CLI e determinismo.

O que o verificador de layout **não** cobre: a camada rápida não vê a largura do texto; a medição no navegador usa as fontes
instaladas no computador (Segoe UI, ou a primeira disponível da lista do CSS), então outro computador pode medir um pouco diferente.
Placa esquemática com mais de uns dez conectores e gabinete com peças muito apertadas podem sair no formato de segurança.

## Extrator de posição de conectores (acervo, passo 3)

`tools/extrator_pdf/` lê a página de layout do manual (PDF) e devolve, em mm a partir do canto superior esquerdo da
placa, o centro de cada conector, com confiança e motivo. Só biblioteca padrão; **não usa** `pdftotext`/poppler.
Contrato em `docs/ACERVO.md` (seção 4, passo 3).

```
python -m tools.extrator_pdf manual.pdf --pagina 4 --placa-mm 244x244 [--nomes CPU_FAN,SYS_FAN1,...] -o saida.json
                             [--revisao saida.html] [--gabarito tests/dados/gabarito_b550m_conectores.json]
python tools/pdf_vetor_svg.py manual.pdf arte.svg --pagina 4        # desenho da página em SVG (usa o mesmo leitor)
```

Sem `--nomes`, vale todo rótulo que casa com `^[A-Z][A-Z0-9_]{2,}$` dentro da placa ou logo abaixo dela. Código de saída:
`0` gravado; `1` gravado, mas algum nome de `--nomes` não foi achado; `2` entrada inválida (PDF, página, tamanho ou
contorno da placa não achado). A saída é determinística. `coordenadas` de cada conector já vem no formato do catálogo
(`x`, `y`, `referencia`), para o curador conferir e copiar; **nada é gravado no catálogo**.

Peças (`tools/extrator_pdf/`):
- `leitor.py`: xref em tabela e em stream, `/ObjStm`, `/Prev` e `/XRefStm`, Flate (com predictor PNG/TIFF), ASCIIHex,
  ASCII85, RunLength, árvore `/Pages` com `/Resources`, `/MediaBox` e `/Rotate` herdados, conteúdo em array; se a xref
  estiver quebrada, reconstrói varrendo os objetos.
- `fontes.py` e `texto.py`: BT/ET, Tf, Tm, Td, TD, T\*, TL, Tc, Tw, Tz, Ts, Tj, TJ, ' e " com CTM (cm/q/Q) e Form XObjects;
  decodificação por `/ToUnicode` (bfchar/bfrange), `/Encoding` com `/Differences`, WinAnsi, MacRoman; Type0/CID de 2 bytes;
  largura de glifo por `/Widths` ou `/W`+`/DW`. Saída: palavras com caixa (pt da página, origem no canto superior esquerdo) e
  rotação 0/90/270 (180 também sai se existir).
- `formas.py`: cada subcaminho pintado vira uma forma (`retangulo`, `triangulo`, `linha`, `polilinha`, `poligono`, `curva`).
- `associacao.py`: contorno da placa (maior retângulo arredondado), grupos de conector (formas pequenas que se tocam; o
  centro é o da caixa do grupo), setas (triângulo + haste) e a associação rótulo -> conector: (a) seta cuja cauda está
  perto do rótulo, seguida até a ponta; (b) senão, o grupo mais próximo da caixa do rótulo.
- Confiança: `alta` = seta seguida até um só grupo; `media` = vizinho mais próximo sem ambiguidade; `baixa` = vizinho ambíguo
  ou longe, ou rótulo/conector não achado. O motivo vem escrito em cada conector.
- `revisao.py`: HTML de revisão (arquivo único): o desenho da página com os pontos achados, nome, confiança e, com
  `--gabarito`, o vetor até o ponto medido à mão e a distância.

Teste com o manual real da B550M AORUS ELITE (Rev. 1201, p. 4; `dados_locais/manuais/`, fora do git, pulado se faltar): os
14 conectores do gabarito saem todos, 12 a até 3 mm e o pior a 4,9 mm (ATX, F\_U32); o gabarito tem ~1 mm de precisão e
nesses dois a medida manual parece ter ficado fora do centro do corpo do conector. Testes: `tests/test_extrator_leitor.py`,
`tests/test_extrator_conteudo.py` (PDFs sintéticos gerados por `tests/gerador_pdf.py`, com xref simples e com object
stream) e `tests/test_extrator_manual_real.py`.

**Limites** (também em `docs/ACERVO.md`): sem OCR (rótulo só em contorno vetorial não é lido); sem criptografia, LZW,
CMaps predefinidos além de Identity, escrita vertical e texto em Type3 sem codificação; recortes (`W`) e transparência são
ignorados; fonte sem `/ToUnicode` e sem `/Encoding` pode dar texto errado (há aviso). Estilos provados: setas (Gigabyte),
números com linha guia (ASUS) e linhas guia sem seta (MSI); `python tools/placar_extrator.py` compara com o catálogo
conferido (136 de 136 em 10 manuais). A ASRock desenha os rótulos em contorno e precisa de OCR. Nada disso substitui a
revisão do curador.

<!-- doacao:inicio -->
## Apoie o projeto

O programa é gratuito e vai continuar gratuito. Se ele te ajudou, você pode apoiar o desenvolvimento (voluntário, qualquer valor; não libera nada nem dá direito a suporte).

- **Pix:** aponte a câmera do app do banco para o QR Code ou use o **Pix copia e cola** (no app: Pix → Pix copia e cola). O valor é você quem escolhe.

  <img src="docs/doacao/pix_qr.svg" width="200" alt="QR Code do Pix">

  ```
  00020126580014br.gov.bcb.pix0136f71668dc-17bb-43cd-b728-947b10d94a255204000053039865802BR5914MAPA FIACAO PC6006BRASIL62070503***6304FFEF
  ```

  Chave aleatória: `f71668dc-17bb-43cd-b728-947b10d94a25`

Detalhes: `docs/legal/TERMOS_DE_USO.md`, seção 9.
<!-- doacao:fim -->
