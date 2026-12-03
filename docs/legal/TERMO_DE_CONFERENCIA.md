# Termo de Conferência (aceite do mapa) – natureza jurídica

Versão 1.0, vigente desde 03/12/2026. Texto redigido sem revisão de advogado inscrito na OAB (ver `README.md`).

O texto que a pessoa aceita fica em `fiacao/aceite.py` (`TEXTO_TERMO`) e é gravado, palavra por palavra, dentro do
build aceito. Este documento explica o que esse aceite vale.

## 1. O que é

- É uma **declaração unilateral** de quem conferiu o mapa: diz o que a pessoa conferiu, com quais fontes, e que
  entende os limites do mapa. Declarações em documento assinado presumem-se verdadeiras em relação a quem assina
  (Código Civil, art. 219).
- O registro tem: nome (ou apelido) e papel de quem assina, data e hora, o texto do termo, as fontes usadas, os itens
  não verificados e corrigidos, e um código SHA-256 dos dados do mapa.
- Do ponto de vista de assinatura eletrônica, é uma **assinatura eletrônica simples** (Lei 14.063/2020, art. 4º, I):
  identifica quem declarou, mas não usa certificado digital. Vale entre as partes que a aceitarem (Medida Provisória
  2.200-2/2001, art. 10, § 2º).
- O SHA-256 prova **integridade**: se qualquer dado mudar depois do aceite, o código deixa de bater e o mapa mostra
  "dados alterados após o aceite". Ele não prova identidade.

## 2. O que não é

- Não é laudo técnico, não é certificação e não é garantia do fabricante.
- Não transfere a quem assina a responsabilidade do fabricante pelas peças, nem a do montador pelo serviço que
  prestou (se forem pessoas diferentes).
- Não é contrato com o projeto: o projeto não é parte do aceite.

## 3. Uso entre montador e cliente

Quem monta PC para terceiros pode usar o aceite como registro de entrega. Recomendações:
- o cliente assina com o papel `usuario_final` depois de receber o mapa;
- o montador guarda o build aceito; o nome do cliente é dado pessoal e fica sob responsabilidade do montador
  (Política de Privacidade, item 3);
- se houver relação de consumo, o aceite não afasta os direitos do cliente previstos no CDC.

## 4. Texto do termo (versão 2, de 03/12/2026)

O texto exato está em `fiacao/aceite.py`. Ele contém sete declarações: conferência com peças e manuais; itens não
verificados; dados corrigidos; revisão antes de ligar o PC; integridade por SHA-256; natureza de auxílio (não é laudo
nem garantia); e onde fica o nome informado.

Builds aceitos com a versão 1 do texto continuam válidos: o mapa mostra o texto que estava gravado no aceite, não o
atual.
