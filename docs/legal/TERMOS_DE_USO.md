# Termos de Uso – mapa-fiacao-pc

Versão 1.1, vigente desde 03/12/2026. Texto redigido sem revisão de advogado inscrito na OAB (ver `README.md`).

## 1. O que é

1.1. O **mapa-fiacao-pc** ("programa") é um programa de computador gratuito e de código aberto que monta um mapa de
fiação de PC a partir de dados das peças e mostra de onde veio cada dado.

1.2. O **acervo** é o conjunto público de fichas de peças (portas, valores, medidas e fontes), mantido num
repositório separado e atualizado por contribuições de usuários, validadas de forma automática.

1.3. O **mantenedor** é quem publica o programa e o acervo. Contato: só pelo GitHub (ver o
item 1.4).

1.4. **Canal de contato:** a aba *Issues* do repositório. Assunto sigiloso (dado pessoal, pedido de retirada,
falha de segurança) vai pelo relato privado do GitHub (aba *Security* → *Report a vulnerability*), que só o
mantenedor lê. Nunca escreva dado pessoal num issue: ele é público.

## 2. Aceitação

2.1. Ao instalar, executar ou usar o programa ou o acervo, você concorda com estes Termos, com o Aviso de Segurança e
Responsabilidade e com a Política de Privacidade. Se não concordar, não use.

2.2. Quem envia dados ao acervo também aceita o Termo de Contribuição.

## 3. Licenças

3.1. **Código:** licença MIT (arquivo `LICENSE`), nos termos da Lei 9.609/1998. Você pode usar, copiar, alterar e
distribuir, mantendo o aviso de direitos autorais e a licença.

3.2. **Dados do acervo:** licença Creative Commons Atribuição 4.0 Internacional (CC BY 4.0). Quem reutiliza cita
"Acervo mapa-fiacao-pc e contribuidores" e o endereço do acervo.

3.3. **Não estão licenciados**, porque não pertencem ao projeto: manuais, fotos e desenhos de fabricantes, nem as
marcas citadas (ver Aviso de Marcas e Direitos). O programa guarda esse material só na sua máquina
(`dados_locais/`, `catalog/arte/`) e nunca o publica.

## 4. Uso permitido e proibido

4.1. Você pode usar o programa para fins pessoais, educacionais ou profissionais, inclusive comerciais (por exemplo,
entregar o mapa junto com um PC montado), respeitando as licenças e o item 5.

4.2. Você não pode:
- a) enviar ao acervo dados que sabe serem falsos, ou tentar enganar a validação automática;
- b) enviar ao acervo dados pessoais, manuais, fotos ou desenhos protegidos por direito autoral de terceiros;
- c) apresentar o mapa como laudo técnico, certificação ou garantia do fabricante;
- d) usar o nome do projeto ou do mantenedor para sugerir endosso que não existe;
- e) sobrecarregar de propósito o repositório do acervo (envio em massa, automação abusiva).

4.3. O mantenedor pode recusar, retirar ou corrigir contribuições que violem estes Termos, e bloquear contas no
repositório nesses casos.

## 5. Segurança e responsabilidade (resumo)

5.1. O mapa ajuda a conferir; ele **não substitui os manuais** das peças nem a conferência física. Antes de ligar o
PC, revise o mapa, principalmente os itens "não verificados", "pendentes" e "divergentes".

5.2. O programa e o acervo são fornecidos gratuitamente, **no estado em que se encontram**, sem garantia de que
estejam livres de erro. Os detalhes e os limites de responsabilidade estão no Aviso de Segurança e
Responsabilidade, que faz parte destes Termos.

5.3. Nada nestes Termos afasta direitos que a lei não permite afastar, inclusive os do Código de Defesa do
Consumidor quando ele se aplicar.

## 6. Validação automática

6.1. As contribuições ao acervo são aceitas, recusadas e promovidas de nível de confiança por análise automática
(normas de conectores, limites físicos e comparação com o próprio acervo). Nenhuma pessoa aprova caso a caso.

6.2. A análise automática detecta o impossível e o fora do padrão. Ela **não garante** que um dado plausível esteja
certo. Por isso o mapa mostra o nível de confiança de cada peça.

6.3. Se você discordar de uma recusa ou de um dado do acervo, abra um pedido (issue) no repositório do acervo
explicando o motivo e a fonte. O pedido é analisado pelo mantenedor.

## 7. Disponibilidade e mudanças

7.1. O projeto é mantido de forma voluntária. O acervo e o repositório podem ficar fora do ar, mudar ou ser
encerrados sem aviso. O programa continua funcionando com a última cópia baixada.

7.2. Estes Termos podem mudar. A versão nova é publicada no repositório com data e número de versão; mudanças
relevantes são anunciadas no histórico. O uso depois da publicação vale como aceite da versão nova.

## 8. Lei aplicável e foro

8.1. Estes Termos seguem a lei brasileira.

8.2. Fica eleito o foro do domicílio do mantenedor, **exceto** quando o usuário for consumidor: aí vale o foro do
domicílio do consumidor (CDC, art. 101, I). Usuários fora do Brasil mantêm os direitos que a lei do seu país não
permite afastar.

8.3. Se uma cláusula for considerada inválida, as demais continuam valendo.

## 9. Doações

9.1. O programa e o acervo são e continuam gratuitos. O mantenedor aceita doações voluntárias, de qualquer valor, por
Pix (chave aleatória, com QR Code e copia e cola) e GitHub Sponsors, mostradas na página do projeto no GitHub (README,
botão "Sponsor" e SKILL.md), no comando `python -m fiacao doacao` e, de vez em quando, no terminal e no chat.

9.2. **Doação é liberalidade** (Código Civil, art. 538): não compra produto nem serviço, não libera recurso, não dá
prioridade, suporte, garantia nem qualquer outro direito, e não cria relação de consumo com o projeto. Quem não doa
usa tudo igual.

9.3. **Sem reembolso**, salvo erro evidente (valor ou destinatário trocado), tratado com o mantenedor pelo canal do item
1.4 e conforme as regras do Pix ou do GitHub.

9.4. **Onde aparece o pedido:** no terminal e, repassado uma única vez pelo agente, no chat, só depois de um mapa gerado
com aceite válido e sem ERRO, na primeira vez e depois a cada 10 mapas. Nunca no mapa, no relatório ou no PDF que você entrega a alguém. Para desligar:
`FIACAO_SEM_DOACAO=1`.

9.5. O pagamento é feito no seu banco ou no GitHub, sob as regras e a política de privacidade deles. O programa não
processa pagamento, não sabe quem doou e não envia nada.

9.6. Obrigações fiscais sobre o valor recebido são do mantenedor.
