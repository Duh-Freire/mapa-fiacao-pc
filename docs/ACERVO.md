# Acervo de peças (catálogo compartilhado)

Objetivo: quando o usuário informa as peças, a maioria já está no acervo, conferida e com fonte. Cada montagem
confirmada aumenta ou reforça o acervo. É o ativo principal do projeto (skill hoje, app depois).

## 1. Princípios
1. **Popularidade escolhe a ordem; o manual dá os números.** Rankings (meupc.net, mais vendidos de lojas, guias)
   só decidem quais peças entram primeiro. Tensão, corrente, medida e posição vêm do fabricante, com página.
2. **Nada entra sem confiança declarada** (seção 3). Divergência nunca sobrescreve: vira alerta e revisão.
3. **Fatos são compartilháveis; desenho do fabricante não.** Coordenadas, tensões e medidas vão para o acervo
   público. A arte do manual fica fora: cada instalação gera o desenho a partir do manual que o próprio usuário baixa
   (o conversor `tools/pdf_vetor_svg.py` faz isso) ou a skill usa a placa esquemática / um redesenho próprio.
4. **Privacidade:** o acervo recebe só dados de peça. Nome, aceite, fotos e builds do usuário nunca saem da máquina.
   Contribuir é opcional e explícito.

## 2. Fases
| Fase | Entrega | Critério de pronto |
| --- | --- | --- |
| 1. Semente | ~50 peças populares curadas (seção 5) com o pipeline automático | tempo médio por peça medido; zero defeitos no verificador com cada placa |
| 2. Repositório | repositório público só de catálogo; a skill baixa e atualiza; contribuições por pull request revisado | fluxo de contribuição testado; CI valida schema, integridade e fontes |
| 3. Banco central | serviço com o mesmo formato, para o app (busca, versões, estatística de uso) | migração do repositório sem perda; API somente leitura pública |

## 3. Confiança de cada dado
Novo bloco `curadoria` por peça (e por valor, quando diferir):

| Nível | Quando | Uso no mapa |
| --- | --- | --- |
| `curado` | conferido por curador contra o manual (URL + página), 2ª pessoa revisou | dado verificado |
| `confirmado` | veio do aceite de N usuários com a mesma peça (N ≥ 2), sem divergência | dado verificado, mostra "confirmado por N montagens" |
| `pendente` | uma única fonte/usuário | entra como "conferir" (tratado como hoje: confirmação na etapa 3) |
| `divergente` | duas fontes ou usuários discordam | não usado; abre revisão e pede foto/manual ao usuário |

Chave de identidade: `marca + modelo + revisão de hardware` (e versão de BIOS para regras de BIOS).
Toda mudança guarda histórico (quem, quando, fonte), para auditoria e para desfazer.

## 4. Pipeline de entrada de uma peça
1. **Identificar** a peça e as revisões (lista de prioridade → página oficial do fabricante).
2. **Baixar o manual** (no pipeline de curadoria; no usuário, só com permissão, como hoje).
3. **Extrair automaticamente**:
   - *Desenho da placa*: página de layout → SVG (conversor existente).
   - *Posição dos conectores*: `python -m tools.extrator_pdf` (stdlib pura, sem `pdftotext`/poppler). Lê o PDF (xref em
     tabela ou stream, object streams), extrai as **palavras com posição e rotação** (inclui os rótulos verticais) e as
     formas vetoriais, acha o contorno da placa e associa cada rótulo ao **grupo de formas do conector** (corpo + pinos):
     seguindo a seta que liga o rótulo ao conector, ou, sem seta, pelo grupo mais próximo. Devolve mm (a partir do canto
     superior esquerdo), confiança (alta/média/baixa) e o motivo; `--revisao` gera a tela de revisão do passo 4.
     Prova na B550M AORUS ELITE (manual Rev. 1201, p. 4): os 14 conectores do gabarito saem, 12 a até 3 mm e o pior a
     4,9 mm.
     **Estilo numerado (ASUS)**, escolhido sozinho (`--estilo auto`) quando a página tem círculos coloridos numerados:
     o rótulo da serigrafia fica colado ao conector e as peças se tocam, então o corpo de cada conector vem dos **pinos
     em grade** (passo de 2,54 mm convertido pela escala da placa), crescido até o contorno que os envolve (conectores de
     energia de passo 4,2 mm se juntam por esse contorno); SATA e slots entram pela forma. Rótulo -> corpo um-para-um
     (rótulo na diagonal do corpo é penalizado; rótulos não pedidos também disputam). A ponta da linha guia colorida
     encostada no corpo dá confiança `alta`. Prova na TUF GAMING B550M-PLUS (manual E17265, AES-256, p. 11): 22 de 22
     conectores no corpo certo (19 alta, 3 média), conferidos na tela de revisão; SATA a 16,9 mm um do outro.
     **Linhas guia sem seta (MSI)**: rótulo fora da placa e traço colorido, reto ou em L, até o conector, sem ponta de
     seta. A extremidade fora da placa, perto do rótulo, é a cauda; a outra leva ao grupo do conector (o contorno branco
     largo por baixo do traço sai junto). Prova na MSI A520M-A PRO (p. 7): 17 de 18 com confiança `alta`; e na
     B550M PRO-VDH WIFI (p. 26): 23 de 23 `alta`, conferidos na tela de revisão.
     Prova do estilo numerado também na TUF GAMING B650M-E WIFI (E23366, p. 1-2): 19 `alta`, 5 `media`; o ADD_GEN 2_2
     foi parar no furo de fixação colado ao rótulo e foi medido à mão no vetor (furo redondo ainda conta como grupo).
     **ASRock** (B450M-HDV R4.0): rótulos e números do desenho vêm como contorno, sem texto, e a placa é um retângulo
     reto; o extrator não serve, as coordenadas foram medidas à mão seguindo as linhas guia (dados_locais/medicao_*).
     Desenho sem setas (Gigabyte H610M K DDR4): só vizinho, confiança média; conferir tudo.
     **Slots** (`tools/extrator_pdf/slots.py`): rótulo PCIE*/PCI_E* vai para a forma comprida do slot (retângulo,
     polígono ou feixe de retas paralelas, como a Gigabyte desenha), seguindo a seta/linha guia ou, sem ela, o slot
     mais perto. **Círculos** (furo de fixação, bateria) não contam como conector. **Um rótulo por conector**: dois
     rótulos no mesmo grupo são redistribuídos pela combinação de menor distância somada (confiança `media`).
     **Placar** (`python tools/placar_extrator.py`): roda os manuais de dados_locais/ e compara com o catálogo
     conferido. Em 01/12/2026: antes 126 de 136 certos (10 errados, 3 deles com confiança `alta`); depois 136 de
     136, nenhum errado. `tests/test_extrator_placar.py` trava isso (pulado sem os manuais).
     Limites: sem OCR; a confiança `media`/`baixa` sempre pede conferência do curador.
     PDF criptografado (Standard Security Handler: RC4 40–128, AES-128, AES-256 R5/R6) abre só com senha de usuário vazia
     (ex.: manual ASUS, restrições só de dono); senha exigida → erro `PdfComSenha`; outros manipuladores → erro claro.
   - *Dados elétricos e de BIOS*: texto das seções de conectores e de fans, com página; extração assistida.
4. **Conferir** numa tela de revisão: desenho com os pontos achados; o curador corrige arrastando ou confirma.
5. **Validar** (schema, integridade, verificador de layout com a peça) e publicar como `curado`.

Meta de custo: placa-mãe 15–30 min de revisão; gabinete, fonte, cooler e placa de vídeo 5–10 min.

## 5. Lista de prioridade (semente)
Ver `docs/ACERVO_SEMENTE.md` (gerada da pesquisa de popularidade, com fonte de cada indicação).

## 6. Crescimento com o uso
- Ao fim do aceite, a skill oferece: "Enviar estas peças para o acervo?" (opcional). Vai só o que é da peça.
- Peça nova chega como `pendente`; segunda confirmação igual → `confirmado`; diferença → `divergente`.
- Estatística anônima de uso (quais peças aparecem mais) reordena a fila de curadoria. Opcional e agregada.

## 7. Riscos e cuidados
| Risco | Cuidado |
| --- | --- |
| Dado errado se espalha | níveis de confiança, revisão, histórico, divergência bloqueia uso |
| Direito autoral da arte | acervo público só com fatos; arte gerada localmente do manual do usuário |
| Termos de uso dos sites de ranking | ler termos/robots; só a lista de nomes; sem cópia de conteúdo |
| Revisões de hardware parecidas | identidade inclui revisão; tela de confirmação pergunta a revisão impressa |
| Abuso de contribuição | pull request revisado; CI rejeita entrada sem fonte |
