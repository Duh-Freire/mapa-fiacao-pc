# Contribuir com o acervo

O acervo cresce com montagens reais: cada PC conferido e assinado pode mandar os dados das suas peças para todos os
usuários. Tudo é opcional e nada sai da sua máquina sem você enviar.

## Para quem montou um PC

1. **Monte, confira e assine o aceite**, como sempre:
   `python -m fiacao aceite build.json --responsavel "..." --papel montador --concordo -o build_aceito.json`.
2. **Gere o pacote** com as peças que você conferiu:

   ```
   python -m fiacao contribuir --de-build build_aceito.json --componente mb --componente fonte -o contribuicao.json
   ```

   - **Vai:** portas, valores conferidos, medidas, coordenadas, as fontes (manual, página) e o SHA-256 do aceite, como
     prova de que houve montagem conferida.
   - **Não vai:** seu nome, o build, fotos suas, caminhos de arquivo da sua máquina, desenhos do fabricante.
   - **Recusado:** peça cujo dado depende de página de loja, de foto sua, de dado sintético ou de pesquisa do
     fabricante que você não confirmou.
3. **Confira o veredito** antes de enviar: `python -m fiacao acervo analisar catalog --pacote contribuicao.json`
   (código 0 aceito, 1 recusado). É a mesma análise que o repositório roda.
4. **Leia o arquivo** e, se quiser, abra um pull request no repositório do acervo colocando-o em `contribuicoes/`.
   Ao enviar, você aceita o [Termo de Contribuição](legal/TERMO_DE_CONTRIBUICAO.md) (dados em CC BY 4.0).
   Se a análise aceitar, o pull request é juntado e incorporado sozinho; ninguém precisa aprovar.

## Níveis de confiança (bloco `curadoria`)

| Nível | Quando | No mapa |
|---|---|---|
| `curado` | 3 ou mais montagens iguais sem alerta e com fonte do fabricante (cura automática), revisão manual ou semente do acervo | sem marca |
| `confirmado` | 2 ou mais montagens diferentes mandaram os mesmos fatos | sem aviso |
| `pendente` | uma montagem só | aviso `CATALOGO_PENDENTE`: conferir na peça e no manual |
| `divergente` | montagens discordam | aviso `CATALOGO_DIVERGENTE`; as portas do acervo não são usadas |

- **Fatos:** a comparação usa só o que não depende de idioma: tipos de porta, valores verificados, medidas e
  coordenadas. Nomes, guias, notas e fontes ficam de fora, então duas pessoas que citam fontes diferentes para o mesmo
  valor confirmam uma à outra.
- **Contagem:** uma montagem conta uma vez (mesmo SHA-256 de aceite é ignorado).
- **Peça curada:** uma divergência numa peça curada não derruba a peça. Ela fica registrada para o revisor.
- **Diferença sem conflito:** se um lado tem um dado que o outro não tem, o nível não muda e o histórico guarda isso
  para o revisor.

## Receber o acervo atualizado

```
python -m fiacao acervo atualizar --fonte https://ENDERECO-DO-ACERVO   # mostra o plano; nada é baixado (código 3)
python -m fiacao acervo atualizar --confirmar                          # baixa só o que mudou e confere o SHA-256
python -m fiacao acervo status
```

- A cópia fica em `dados_locais/acervo/` e o `montar` passa a usá-la; sem rede, vale a última baixada.
- Peça que você mesmo gravou com `catalogar` continua valendo sobre a do acervo.

## Validação automática

Cada pacote passa por `fiacao/analise.py`, que cruza normas dos conectores, limites físicos e a distribuição do
próprio acervo. Erro recusa o pacote inteiro (nada é gravado); alerta deixa entrar, mas impede a cura automática.
Detalhes e limites: `docs/ESTRATEGIA_GLOBAL.md`, seção 9.

## Para o mantenedor do repositório do acervo

- **Montar o repositório:** `python tools/montar_repo_acervo.py PASTA_NOVA --repo-skill DONO/mapa-fiacao-pc`.
  - Copia as fichas de `catalog/` para `pecas/` e os textos de `docs/legal/`.
  - Cria as três CIs (`validar`, `juntar`, `incorporar`), o README e o CONTRIBUTING.
  - Nunca copia `catalog/arte` nem `dados_locais`.
  - Licença dos dados: CC BY 4.0, que é o padrão; quem reutiliza os dados cita o acervo.
- **No GitHub:** permitir que o GitHub Actions crie e aprove pull requests e dar permissão de escrita ao token do
  workflow (Settings → Actions → General); proteger `main` exigindo a CI `validar`.
- **Tudo o mais é automático:** validação, junção, incorporação, cura e índice novo.
- **Intervenção manual (só se preciso):** `python -m fiacao acervo curar pecas --peca ARQUIVO.json --revisor APELIDO`
  (com `--adotar SHA`, a peça passa a usar os dados da montagem divergente). Para retirar dado por pedido de
  titular de marca ou de direito, siga `legal/AVISO_DE_MARCAS_E_DIREITOS.md`.
