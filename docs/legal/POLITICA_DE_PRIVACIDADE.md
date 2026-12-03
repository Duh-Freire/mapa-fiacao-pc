# Política de Privacidade – mapa-fiacao-pc

Versão 1.1, vigente desde 03/12/2026. Texto redigido sem revisão de advogado inscrito na OAB (ver `README.md`).
Base legal: Lei 13.709/2018 (LGPD) e, para quem está na União Europeia, Regulamento (UE) 2016/679 (GDPR).

## 1. Resumo

- O programa roda **na sua máquina**. Ele não tem conta, não tem servidor próprio, não coleta estatística de uso e
  não envia nada sozinho.
- O nome que você digita no aceite **fica só no arquivo do mapa**, na sua máquina.
- Só saem dados quando **você** decide: ao baixar o acervo (conexão com o GitHub) e ao enviar uma contribuição
  (pull request no GitHub). A contribuição não leva dado pessoal.

## 2. Quem é o controlador

O mantenedor do projeto é o controlador dos dados que recebe no
repositório do acervo (item 4.2). O canal de contato é só pelo GitHub:
- **pedidos sobre dados pessoais:** relato privado do repositório do acervo (aba *Security* → *Report a
  vulnerability*), que só o mantenedor lê. Não use issue para isso: issue é público;
- **demais assuntos:** aba *Issues*.

Esse canal faz as vezes de encarregado (LGPD, art. 41; a Resolução
CD/ANPD nº 2/2022 dispensa agentes de pequeno porte de indicar encarregado, desde que mantenham canal com o titular).

## 3. Dados tratados só na sua máquina

| Dado | Onde fica | Observação |
|---|---|---|
| Nome e papel de quem assina o aceite | no arquivo do build/mapa (`aceite`) | você escolhe o que digitar (pode ser apelido) |
| Fotos, manuais e desenhos que você guardar | `dados_locais/`, `catalog/arte/` | nunca são enviados nem publicados |
| Número de mapas gerados (para o aviso de doação a cada 10) | `dados_locais/doacao.json` | só um número; nunca sai da máquina |
| Peças que você mesmo catalogou | `catalog/`, `dados_locais/acervo/locais.json` | só saem se você montar um pacote de contribuição |

O uso do programa por uma pessoa física, para fins particulares e não econômicos, está fora da LGPD (art. 4º, I) e do
GDPR (art. 2(2)(c)). Quem usa o programa profissionalmente (por exemplo, montando PCs para clientes) e grava o nome do
cliente no aceite passa a ser controlador desse dado e responde por ele.

## 4. Dados que saem da sua máquina

### 4.1. Ao baixar o acervo (`acervo atualizar --confirmar`)

O programa baixa arquivos do endereço do acervo (GitHub). Como em qualquer acesso à internet, o GitHub recebe o seu
endereço IP e dados técnicos da conexão, tratados pelo GitHub conforme a política de privacidade dele. O projeto não
recebe esses dados.

### 4.2. Ao contribuir (`contribuir` + pull request)

- **O pacote leva:** portas, valores verificados, medidas, coordenadas, fontes (endereço do manual ou da página) e o
  SHA-256 do aceite. Não leva nome de quem assinou, fotos, caminhos de arquivo nem o build.
- **O SHA-256 do aceite** é um código calculado a partir dos dados do mapa; ele serve para contar cada montagem uma vez
  e não permite recuperar o nome de quem assinou.
- **O GitHub mostra publicamente** o seu nome de usuário, o horário e o nome e e-mail gravados no commit. Use o e-mail
  "noreply" do GitHub se não quiser expor o seu. Esses dados ficam no histórico público do repositório.
- **Base legal:** consentimento (LGPD, art. 7º, I; GDPR, art. 6(1)(a)), manifestado ao abrir o pull request, e
  legítimo interesse do projeto em manter o histórico de quem contribuiu (LGPD, art. 7º, IX; GDPR, art. 6(1)(f)).
- **Finalidade:** só validar, incorporar e creditar a contribuição.

## 5. Transferência internacional

O GitHub guarda os dados em servidores fora do Brasil (principalmente nos EUA). Ao abrir o pull request você
consente com essa transferência, de forma específica e destacada nesta seção (LGPD, art. 33, VIII). Para quem está
na UE, o GitHub declara usar cláusulas contratuais padrão e o EU-US Data Privacy Framework.

## 6. Decisões automatizadas

A aceitação, a recusa e o nível de confiança de uma contribuição são decididos por análise automática. Essa análise
olha só os dados técnicos da peça, não a pessoa. Mesmo assim, você pode pedir revisão por uma pessoa (LGPD, art. 20;
GDPR, art. 22) abrindo um pedido (issue) ou pelo contato do item 2.

## 7. Seus direitos

Você pode pedir: confirmação e acesso aos dados, correção, anonimização ou eliminação, informação sobre
compartilhamento, revogação do consentimento e oposição (LGPD, art. 18; GDPR, arts. 15 a 21). Peça pelo contato do
item 2. A resposta sai em até 15 dias (LGPD, art. 19, II).

**Limite técnico:** o histórico de um repositório Git é público e copiado por terceiros (forks, espelhos). O
mantenedor pode retirar o arquivo e reescrever o histórico do repositório dele, mas não consegue apagar cópias feitas
por outras pessoas. Os dados técnicos da peça, depois de incorporados, não identificam ninguém e continuam no acervo
sob a licença CC BY 4.0.

Você também pode reclamar à Autoridade Nacional de Proteção de Dados (ANPD) ou, na UE, à autoridade de controle do seu
país (GDPR, art. 77).

## 8. Retenção

- Dados na sua máquina: até você apagar.
- Pacotes de contribuição e histórico do repositório: enquanto o acervo existir, salvo pedido do item 7.

## 9. Segurança

O programa valida tudo o que baixa (HTTPS obrigatório, SHA-256 de cada arquivo, nomes de arquivo restritos) e não
executa nada que vem do acervo. O repositório do acervo aceita só arquivos de dados (`contribuicoes/*.json`).

## 10. Crianças e adolescentes

O programa não pede idade nem coleta dados de crianças. Quem tem menos de 18 anos deve contribuir com acompanhamento
do responsável (LGPD, art. 14).

## 11. Mudanças nesta política

Versões novas são publicadas no repositório com data e número de versão. Se uma mudança passar a tratar dado pessoal
novo, ela será destacada e, quando a base for o consentimento, pedido de novo.

## 12. Doações

Quem doa por Pix trata com o próprio banco; o mantenedor vê o que o Pix mostra a quem recebe (nome do pagador e
valor), usa só para a contabilidade dele e guarda pelo prazo da lei fiscal (base: obrigação legal, LGPD art. 7º, II).
Quem doa pelo GitHub Sponsors trata com o GitHub, sob a política dele; o mantenedor vê o que o GitHub mostra (usuário,
valor, e se o doador escolheu ser público). O projeto não publica a lista de doadores sem a vontade de cada um.
