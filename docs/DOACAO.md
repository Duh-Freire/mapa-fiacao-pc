# Estratégia de doação

O projeto é gratuito. A doação é voluntária, de qualquer valor, e não libera nada. Este documento mostra onde o pedido
aparece e por quê. As regras jurídicas estão em `docs/legal/TERMOS_DE_USO.md`, seção 9.

## Princípio

O pedido aparece **onde a pessoa já decidiu que o projeto vale a pena**: na página do projeto, quando ela está lendo
sobre ele, e no fim de um mapa que deu certo. Nunca no meio do trabalho e nunca no documento que o montador entrega ao
cliente. O pedido mostra o meio de pagamento pronto para usar (QR Code, Pix copia e cola) e explica o botão "Sponsor"
em palavras simples.

## Onde aparece

| Lugar | O que aparece | Quando |
|---|---|---|
| **Topo do README.md** (inglês, página inicial no GitHub) | selo "Pix: apoie o projeto" e uma frase com link para a seção de apoio | sempre |
| **Fim do README** | seção "Apoie o projeto": QR Code do Pix, Pix copia e cola, chave aleatória, GitHub Sponsors explicado | sempre |
| **README em português** (`README.pt-BR.md`) | o mesmo, com o Pix primeiro | sempre |
| **Botão "Sponsor" do GitHub** (`.github/FUNDING.yml`) | GitHub Sponsors e, com `repo_github`, link para a seção do Pix | sempre |
| **SKILL.md** (página da skill no GitHub e catálogos de skills que mostram o SKILL.md, como o skills.sh) | seção curta com a chave e o Sponsors | sempre |
| **Repositório do acervo** | botão "Sponsor" e a seção de apoio com o QR Code no README | sempre |
| **Terminal** | aviso de 4 ou 5 linhas, com a chave e o copia e cola | 1º mapa e depois a cada 10, só com aceite válido e sem ERRO |
| **Chat** | o agente fecha a última mensagem com o copia e cola num bloco de código | quando o aviso sai no terminal, uma vez por conversa |
| **`python -m fiacao doacao`** | canais e QR Code desenhado no terminal | quando a pessoa pede |
| **Mapa, relatório e PDF** | nada | nunca |

## Peças técnicas

- `config/doacao.json`: chave Pix aleatória, rótulos do QR, usuário do Sponsors e `repo_github`.
- `fiacao/pix.py`: Pix copia e cola estático (BR Code do Banco Central), sem valor fixo. Testado contra o exemplo do
  manual do Banco Central.
- `fiacao/qr.py`: QR Code em SVG e no terminal, só com biblioteca padrão. Os testes leem o QR de volta e conferem a
  correção de erros.
- `fiacao/doacao.py`: textos, contador local e regras de quando mostrar.
- `tools/preparar_doacao.py`: gera o QR, o `FUNDING.yml` e os blocos dos READMEs e do SKILL.md; `--conferir` acusa
  arquivo desatualizado (a rodada de testes também).

## Por que não mais do que isso

- Pedido a cada mapa irrita e faz a pessoa desligar o aviso (ou deixar de usar).
- Pedido no mapa prejudica quem entrega o mapa ao cliente, que é justamente quem mais usa e mais pode doar.
- Recurso pago disfarçado de doação muda a natureza jurídica (vira venda, com nota e Código de Defesa do Consumidor).
- Rastrear quem doou contradiz a Política de Privacidade.

## O que medir (sem rastrear ninguém)

O GitHub mostra visitas e clones do repositório (*Insights → Traffic*), e o banco mostra os Pix recebidos. Comparar os
dois ao longo do tempo diz se a página está convertendo, sem nenhum dado do usuário.

## Ideias para depois

- Agradecimento público (opcional, com permissão) a quem doar, numa seção "Apoiadores" do README.
- Uma linha de apoio nas notas de cada versão publicada no GitHub (*release notes*).
- Meta transparente, por exemplo "R$ X por mês mantém o acervo atualizado", quando houver custo real para mostrar.
