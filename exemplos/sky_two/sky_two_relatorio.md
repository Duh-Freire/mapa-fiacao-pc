# Relatório de fiação: Sky Two

Build `sky-two`, data 2026-11-22.

Observações: Montagem de 22/11/2026: placa-mãe MSI B560M PRO-E, controladora Montech GYPCB-22065B-1 e water cooler Rise Mode RM-WCB-04-ARGB. Ligações e nomes de porta vêm do mapa de fiação do usuário; confira CPU_FAN1 e SYS_FAN1 impressos na placa.

> **Confira este mapa com os manuais antes de ligar o PC. Itens 'não verificado' não têm fonte.**

## Resumo

- ERRO: 0
- AVISO: 10
- INDETERMINADO: 16
- Valores elétricos não verificados: 31

## Ligação ponto a ponto

| # | Cabo | Sai de | Vai para | Situação | Nota |
| --- | --- | --- | --- | --- | --- |
| 1 | Energia da controladora (SATA) | Controladora Montech Sky Two · POWER IN | Fonte Gamemax GP 750 · Cabo SATA | feito | Mapa linha 1: da fonte para o POWER IN, lado esquerdo da controladora. |
| 2 | Sinal PWM (cabo Connect MB for fan PWM) | Controladora Montech Sky Two · PWM-IN | Placa-mãe MSI B560M PRO-E · CPU_FAN1 | feito | Mapa linha 2: PWM-IN, lado direito da controladora, para o CPU_FAN1 (conector da direita na borda de cima, perto das memórias). Alertas: TENSAO. |
| 3 | Energia da bomba (3 pinos) | Bomba Rise Mode (logo ARGB) · Energia (3 pinos) | Placa-mãe MSI B560M PRO-E · SYS_FAN1 | feito | Mapa linha 3: SYS_FAN1 é o conector da esquerda, ao lado do CPU_FAN1. Certo, falta o BIOS: Hardware Monitor, SYS_FAN1 em modo PWM. Alertas: TENSAO. |
| 4 | Motor do fan R1 do radiador (4 pinos) | Fan R1 do radiador · Motor (4 pinos) | Controladora Montech Sky Two · FAN6 | feito | Mapa linha 4: servem quaisquer duas FAN livres. |
| 5 | Motor do fan R2 do radiador (4 pinos) | Fan R2 do radiador · Motor (4 pinos) | Controladora Montech Sky Two · FAN5 | feito | Mapa linha 4: servem quaisquer duas FAN livres. |
| 6 | Motor do fan de gabinete 1 (4 pinos) | Fan de gabinete 1 · Motor (4 pinos) | Controladora Montech Sky Two · FAN1 | feito | Mapa linha 5: a FAN1 (conector branco) precisa ter fan: a rotação que o BIOS lê vem dela. |
| 7 | Motor do fan de gabinete 2 (4 pinos) | Fan de gabinete 2 · Motor (4 pinos) | Controladora Montech Sky Two · FAN2 | feito | Mapa linha 5. |
| 8 | Motor do fan de gabinete 3 (4 pinos) | Fan de gabinete 3 · Motor (4 pinos) | Controladora Montech Sky Two · FAN3 | feito | Mapa linha 5. |
| 9 | Motor do fan de gabinete 4 (4 pinos) | Fan de gabinete 4 · Motor (4 pinos) | Controladora Montech Sky Two · FAN4 | feito | Mapa linha 5. |
| 10 | LED ARGB do fan de gabinete 1 (3 pinos) | Fan de gabinete 1 · ARGB (3 pinos) | Controladora Montech Sky Two · OUT1 | feito | Mapa linha 6: OUT1 a OUT4, em qualquer ordem. Alertas: POLARIDADE. |
| 11 | LED ARGB do fan de gabinete 2 (3 pinos) | Fan de gabinete 2 · ARGB (3 pinos) | Controladora Montech Sky Two · OUT2 | feito | Mapa linha 6: OUT1 a OUT4, em qualquer ordem. Alertas: POLARIDADE. |
| 12 | LED ARGB do fan de gabinete 3 (3 pinos) | Fan de gabinete 3 · ARGB (3 pinos) | Controladora Montech Sky Two · OUT3 | feito | Mapa linha 6: OUT1 a OUT4, em qualquer ordem. Alertas: POLARIDADE. |
| 13 | LED ARGB do fan de gabinete 4 (3 pinos) | Fan de gabinete 4 · ARGB (3 pinos) | Controladora Montech Sky Two · OUT4 | feito | Mapa linha 6: OUT1 a OUT4, em qualquer ordem. Alertas: POLARIDADE. |
| 14 | LED ARGB do fan R1 do radiador (3 pinos) | Fan R1 do radiador · ARGB (3 pinos) | Controladora Montech Sky Two · OUT5 | feito | Mapa linha 7: R1 na OUT5, com o R2 encaixado nele. Alertas: POLARIDADE. |
| 15 | LED ARGB do fan R2 do radiador (3 pinos) | Fan R2 do radiador · ARGB (3 pinos) | Fan R1 do radiador · ARGB passagem | feito | Mapa linha 7: R2 encaixado na passagem do R1 (cadeia da OUT5). Alertas: POLARIDADE. |
| 16 | LED ARGB da logo da bomba (3 pinos) | Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos) | Fan R2 do radiador · ARGB passagem | feito | Mapa linha 8: na cadeia da OUT5 (aqui encaixada na passagem do R2). Acende e muda de cor junto com os fans (vídeo de 22/11). Alertas: POLARIDADE. |
| 17 | Botão LED do topo do gabinete | Botão LED do topo do gabinete · Cabo do botão (2 pinos) | Controladora Montech Sky Two · FAN LED SW | feito | Mapa linha 10. |
| 18 | Cabo ARGB IN (plugues IN VDG e For old Gigabyte MB only) | Controladora Montech Sky Two · ARGB IN | — (nada) | solto de propósito | Mapa linha 11: fica solto; a B560M PRO-E não tem conector RGB nem ARGB. |

Leitura da tabela: "Sai de" é o plugue ou a entrada (lado que consome); "Vai para" é a porta que fornece.

### Portas livres

- `bomba.argb_passagem` (Bomba Rise Mode (logo ARGB) · ARGB passagem): livre, sem ligação.
- `ctrl.out6` (Controladora Montech Sky Two · OUT6): livre, sem ligação.

## Cadeias

- **ch-out5**: saída `ctrl.out5` (Controladora Montech Sky Two · OUT5)
  - Ordem: Fan R1 do radiador (`r1`) → Fan R2 do radiador (`r2`) → Bomba Rise Mode (logo ARGB) (`bomba`)
  - Carga somada: indeterminada: faltam limite de corrente da porta Controladora Montech Sky Two · OUT5, consumo de Fan R1 do radiador · ARGB (3 pinos), consumo de Fan R2 do radiador · ARGB (3 pinos), consumo de Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos)

## O que foi conferido

- **Energia da controladora (SATA)** (Controladora Montech Sky Two · POWER IN → Fonte Gamemax GP 750 · Cabo SATA): Encaixe atende: mesmo conector dos dois lados; Tensão atende: mesma norma dos dois lados: +3,3 V, +5 V e +12 V pela pinagem (fonte: norma-atx); Carga não dá para saber: faltam limite de corrente da porta Fonte Gamemax GP 750 · Cabo SATA, consumo de Controladora Montech Sky Two · POWER IN
- **Sinal PWM (cabo Connect MB for fan PWM)** (Controladora Montech Sky Two · PWM-IN → Placa-mãe MSI B560M PRO-E · CPU_FAN1): Encaixe atende: mesmo conector dos dois lados; Tensão não dá para saber: falta a tensão de um dos lados; Carga não dá para saber: faltam limite de corrente da porta Placa-mãe MSI B560M PRO-E · CPU_FAN1, consumo de Controladora Montech Sky Two · PWM-IN
- **Energia da bomba (3 pinos)** (Bomba Rise Mode (logo ARGB) · Energia (3 pinos) → Placa-mãe MSI B560M PRO-E · SYS_FAN1): Encaixe atende: encaixa (tabela de compatibilidade); Tensão não dá para saber: falta a tensão de um dos lados; Carga não dá para saber: faltam limite de corrente da porta Placa-mãe MSI B560M PRO-E · SYS_FAN1, consumo de Bomba Rise Mode (logo ARGB) · Energia (3 pinos)
- **Motor do fan R1 do radiador (4 pinos)** (Fan R1 do radiador · Motor (4 pinos) → Controladora Montech Sky Two · FAN6): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 12 V (fonte: intel-4pin-pwm) = porta 12 V (fonte: intel-4pin-pwm); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · FAN6, consumo de Fan R1 do radiador · Motor (4 pinos)
- **Motor do fan R2 do radiador (4 pinos)** (Fan R2 do radiador · Motor (4 pinos) → Controladora Montech Sky Two · FAN5): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 12 V (fonte: intel-4pin-pwm) = porta 12 V (fonte: intel-4pin-pwm); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · FAN5, consumo de Fan R2 do radiador · Motor (4 pinos)
- **Motor do fan de gabinete 1 (4 pinos)** (Fan de gabinete 1 · Motor (4 pinos) → Controladora Montech Sky Two · FAN1): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 12 V (fonte: intel-4pin-pwm) = porta 12 V (fonte: intel-4pin-pwm); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · FAN1, consumo de Fan de gabinete 1 · Motor (4 pinos)
- **Motor do fan de gabinete 2 (4 pinos)** (Fan de gabinete 2 · Motor (4 pinos) → Controladora Montech Sky Two · FAN2): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 12 V (fonte: intel-4pin-pwm) = porta 12 V (fonte: intel-4pin-pwm); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · FAN2, consumo de Fan de gabinete 2 · Motor (4 pinos)
- **Motor do fan de gabinete 3 (4 pinos)** (Fan de gabinete 3 · Motor (4 pinos) → Controladora Montech Sky Two · FAN3): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 12 V (fonte: intel-4pin-pwm) = porta 12 V (fonte: intel-4pin-pwm); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · FAN3, consumo de Fan de gabinete 3 · Motor (4 pinos)
- **Motor do fan de gabinete 4 (4 pinos)** (Fan de gabinete 4 · Motor (4 pinos) → Controladora Montech Sky Two · FAN4): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 12 V (fonte: intel-4pin-pwm) = porta 12 V (fonte: intel-4pin-pwm); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · FAN4, consumo de Fan de gabinete 4 · Motor (4 pinos)
- **LED ARGB do fan de gabinete 1 (3 pinos)** (Fan de gabinete 1 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT1): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: obs-seta-5v-controladora); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · OUT1, consumo de Fan de gabinete 1 · ARGB (3 pinos)
- **LED ARGB do fan de gabinete 2 (3 pinos)** (Fan de gabinete 2 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT2): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: obs-seta-5v-controladora); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · OUT2, consumo de Fan de gabinete 2 · ARGB (3 pinos)
- **LED ARGB do fan de gabinete 3 (3 pinos)** (Fan de gabinete 3 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT3): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: obs-seta-5v-controladora); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · OUT3, consumo de Fan de gabinete 3 · ARGB (3 pinos)
- **LED ARGB do fan de gabinete 4 (3 pinos)** (Fan de gabinete 4 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT4): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: obs-seta-5v-controladora); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · OUT4, consumo de Fan de gabinete 4 · ARGB (3 pinos)
- **LED ARGB do fan R1 do radiador (3 pinos)** (Fan R1 do radiador · ARGB (3 pinos) → Controladora Montech Sky Two · OUT5): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: obs-seta-5v-controladora); Carga não dá para saber: faltam limite de corrente da porta Controladora Montech Sky Two · OUT5, consumo de Fan R1 do radiador · ARGB (3 pinos), consumo de Fan R2 do radiador · ARGB (3 pinos), consumo de Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos)
- **LED ARGB do fan R2 do radiador (3 pinos)** (Fan R2 do radiador · ARGB (3 pinos) → Fan R1 do radiador · ARGB passagem): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: argb-3pin-5v); Carga não dá para saber: faltam limite de corrente da porta Fan R1 do radiador · ARGB passagem, consumo de Fan R2 do radiador · ARGB (3 pinos), consumo de Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos)
- **LED ARGB da logo da bomba (3 pinos)** (Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos) → Fan R2 do radiador · ARGB passagem): Encaixe atende: mesmo conector dos dois lados; Tensão atende: plugue 5 V (fonte: argb-3pin-5v) = porta 5 V (fonte: argb-3pin-5v); Carga não dá para saber: faltam limite de corrente da porta Fan R2 do radiador · ARGB passagem, consumo de Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos)
- **Botão LED do topo do gabinete** (Botão LED do topo do gabinete · Cabo do botão (2 pinos) → Controladora Montech Sky Two · FAN LED SW): Encaixe atende: mesmo conector dos dois lados; Tensão atende: só sinal (botão, LED do painel ou áudio): sem alimentação a casar; Carga atende: só sinal: não há carga de energia

## Alertas

| Severidade | Código | Mensagem | Refs |
| --- | --- | --- | --- |
| AVISO | ACEITE | Sem termo de aceite: mapa ainda não conferido pelo responsável. | `aceite` |
| AVISO | PENDENTE | Regra de BIOS pendente: em Hardware Monitor > SYS_FAN1, ajuste 'Modo' para 'PWM'. | `bios-001`, `mb` |
| AVISO | POLARIDADE | Fan de gabinete 1 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT1: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-010`, `g1.argb`, `ctrl.out1` |
| AVISO | POLARIDADE | Fan de gabinete 2 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT2: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-011`, `g2.argb`, `ctrl.out2` |
| AVISO | POLARIDADE | Fan de gabinete 3 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT3: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-012`, `g3.argb`, `ctrl.out3` |
| AVISO | POLARIDADE | Fan de gabinete 4 · ARGB (3 pinos) → Controladora Montech Sky Two · OUT4: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-013`, `g4.argb`, `ctrl.out4` |
| AVISO | POLARIDADE | Fan R1 do radiador · ARGB (3 pinos) → Controladora Montech Sky Two · OUT5: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-014`, `r1.argb`, `ctrl.out5` |
| AVISO | POLARIDADE | Fan R2 do radiador · ARGB (3 pinos) → Fan R1 do radiador · ARGB passagem: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-015`, `r2.argb`, `r1.argb_passagem` |
| AVISO | POLARIDADE | Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos) → Fan R2 do radiador · ARGB passagem: conector sem chave física; confira a seta de 5 V (fonte: argb-3pin-5v) nos dois lados (polaridade_conferida não está marcada). | `lig-016`, `bomba.argb`, `r2.argb_passagem` |
| AVISO | PONTA_SOLTA | Cadeia 'ch-out5': a passagem Bomba Rise Mode (logo ARGB) · ARGB passagem no fim da cadeia está sem ligação; pinos de 5 V (fonte: argb-3pin-5v) expostos: isolar. | `ch-out5`, `bomba.argb_passagem` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · FAN1 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · FAN1; consumo de Fan de gabinete 1 · Motor (4 pinos)). Não dá para saber se há sobrecarga. | `ctrl.fan1`, `g1.motor` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · FAN2 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · FAN2; consumo de Fan de gabinete 2 · Motor (4 pinos)). Não dá para saber se há sobrecarga. | `ctrl.fan2`, `g2.motor` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · FAN3 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · FAN3; consumo de Fan de gabinete 3 · Motor (4 pinos)). Não dá para saber se há sobrecarga. | `ctrl.fan3`, `g3.motor` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · FAN4 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · FAN4; consumo de Fan de gabinete 4 · Motor (4 pinos)). Não dá para saber se há sobrecarga. | `ctrl.fan4`, `g4.motor` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · FAN5 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · FAN5; consumo de Fan R2 do radiador · Motor (4 pinos)). Não dá para saber se há sobrecarga. | `ctrl.fan5`, `r2.motor` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · FAN6 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · FAN6; consumo de Fan R1 do radiador · Motor (4 pinos)). Não dá para saber se há sobrecarga. | `ctrl.fan6`, `r1.motor` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · OUT1 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · OUT1; consumo de Fan de gabinete 1 · ARGB (3 pinos)). Não dá para saber se há sobrecarga. | `ctrl.out1`, `g1.argb` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · OUT2 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · OUT2; consumo de Fan de gabinete 2 · ARGB (3 pinos)). Não dá para saber se há sobrecarga. | `ctrl.out2`, `g2.argb` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · OUT3 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · OUT3; consumo de Fan de gabinete 3 · ARGB (3 pinos)). Não dá para saber se há sobrecarga. | `ctrl.out3`, `g3.argb` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · OUT4 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · OUT4; consumo de Fan de gabinete 4 · ARGB (3 pinos)). Não dá para saber se há sobrecarga. | `ctrl.out4`, `g4.argb` |
| INDETERMINADO | SOBRECARGA | Carga em Controladora Montech Sky Two · OUT5 indeterminada: faltam valores verificados (limite de corrente da porta Controladora Montech Sky Two · OUT5; consumo de Fan R1 do radiador · ARGB (3 pinos); consumo de Fan R2 do radiador · ARGB (3 pinos); consumo de Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos)). Não dá para saber se há sobrecarga. | `ctrl.out5`, `r1.argb`, `r2.argb`, `bomba.argb` |
| INDETERMINADO | SOBRECARGA | Carga em Fonte Gamemax GP 750 · Cabo SATA indeterminada: faltam valores verificados (limite de corrente da porta Fonte Gamemax GP 750 · Cabo SATA; consumo de Controladora Montech Sky Two · POWER IN). Não dá para saber se há sobrecarga. | `fonte.sata1`, `ctrl.power_in` |
| INDETERMINADO | SOBRECARGA | Carga em Placa-mãe MSI B560M PRO-E · CPU_FAN1 indeterminada: faltam valores verificados (limite de corrente da porta Placa-mãe MSI B560M PRO-E · CPU_FAN1; consumo de Controladora Montech Sky Two · PWM-IN). Não dá para saber se há sobrecarga. | `mb.cpu_fan1`, `ctrl.pwm_in` |
| INDETERMINADO | SOBRECARGA | Carga em Placa-mãe MSI B560M PRO-E · SYS_FAN1 indeterminada: faltam valores verificados (limite de corrente da porta Placa-mãe MSI B560M PRO-E · SYS_FAN1; consumo de Bomba Rise Mode (logo ARGB) · Energia (3 pinos)). Não dá para saber se há sobrecarga. | `mb.sys_fan1`, `bomba.motor` |
| INDETERMINADO | TENSAO | Não dá para confirmar que as tensões combinam: falta valor verificado de tensão do plugue Controladora Montech Sky Two · PWM-IN. | `lig-002`, `ctrl.pwm_in`, `mb.cpu_fan1` |
| INDETERMINADO | TENSAO | Não dá para confirmar que as tensões combinam: falta valor verificado de tensão do plugue Bomba Rise Mode (logo ARGB) · Energia (3 pinos). | `lig-003`, `bomba.motor`, `mb.sys_fan1` |

## Regras de BIOS

- `bios-001` (Placa-mãe MSI B560M PRO-E): Hardware Monitor > SYS_FAN1, `Modo` = `PWM`. Status: pendente.
  - Versões de BIOS conferidas: 2.D1; instalada: 2.D1; aplicável: sim. Fonte: obs-mapa-sky-two.
  - Motivo: Bomba de 3 pinos no SYS_FAN1: em modo DC com curva automática ela recebe menos tensão e gira menos; em modo PWM fica sempre a 100%.

## Fontes e dados não verificados

### Fontes usadas

- Fonte `argb-3pin-5v` (padrao_industria): Padrão de mercado do ARGB de 3 pinos (5 V, dados, terra; 'VDG'). Citado como padrão; sem URL nem página (nenhum manual aberto na Fase 1). (acesso em 2026-11-26)
- Fonte `intel-4pin-pwm` (padrao_industria): Intel 4-Wire PWM Controlled Fans Specification: header de fan de 4 pinos com 12 V. Citado como padrão de mercado; o documento não foi aberto na Fase 1, por isso sem URL nem página. (acesso em 2026-11-26)
- Fonte `norma-atx` (padrao_industria): Intel ATX Version 3.0 Multi Rail Desktop Platform Power Supply Design Guide (ATX12V): pinagem e tensões dos cabos da fonte. 24 pinos: +3,3 V, +5 V, +12 V, −12 V e +5 VSB; EPS 12 V 4+4: +12 V; PCIe 6+2: +12 V; periférico de 4 pinos (Molex): +12 V e +5 V; SATA: +3,3 V, +5 V e +12 V. (acesso em 2026-11-30)
- Fonte `obs-mapa-sky-two` (observacao_usuario): Observação do usuário: mapa de fiação Sky Two (HTML) e vídeo IMG_5262, 22/11/2026. Fonte das ligações e dos nomes de porta; nomes CPU_FAN1 e SYS_FAN1 conforme informado, a conferir na placa. (acesso em 2026-11-22)
- Fonte `obs-seta-5v-controladora` (observacao_usuario): Observação do usuário: seta de 5 V impressa nas saídas ARGB da controladora (mapa de fiação Sky Two, 22/11/2026). (acesso em 2026-11-22)

### Dados não verificados (sem fonte)

- `bomba.argb` (Bomba Rise Mode (logo ARGB) · ARGB da logo (3 pinos)): consumo
- `bomba.motor` (Bomba Rise Mode (logo ARGB) · Energia (3 pinos)): tensão, consumo
- `ctrl.fan1` (Controladora Montech Sky Two · FAN1): corrente máxima
- `ctrl.fan2` (Controladora Montech Sky Two · FAN2): corrente máxima
- `ctrl.fan3` (Controladora Montech Sky Two · FAN3): corrente máxima
- `ctrl.fan4` (Controladora Montech Sky Two · FAN4): corrente máxima
- `ctrl.fan5` (Controladora Montech Sky Two · FAN5): corrente máxima
- `ctrl.fan6` (Controladora Montech Sky Two · FAN6): corrente máxima
- `ctrl.out1` (Controladora Montech Sky Two · OUT1): corrente máxima
- `ctrl.out2` (Controladora Montech Sky Two · OUT2): corrente máxima
- `ctrl.out3` (Controladora Montech Sky Two · OUT3): corrente máxima
- `ctrl.out4` (Controladora Montech Sky Two · OUT4): corrente máxima
- `ctrl.out5` (Controladora Montech Sky Two · OUT5): corrente máxima
- `ctrl.power_in` (Controladora Montech Sky Two · POWER IN): consumo
- `ctrl.pwm_in` (Controladora Montech Sky Two · PWM-IN): tensão
- `fonte.sata1` (Fonte Gamemax GP 750 · Cabo SATA): corrente máxima
- `g1.argb` (Fan de gabinete 1 · ARGB (3 pinos)): consumo
- `g1.motor` (Fan de gabinete 1 · Motor (4 pinos)): consumo
- `g2.argb` (Fan de gabinete 2 · ARGB (3 pinos)): consumo
- `g2.motor` (Fan de gabinete 2 · Motor (4 pinos)): consumo
- `g3.argb` (Fan de gabinete 3 · ARGB (3 pinos)): consumo
- `g3.motor` (Fan de gabinete 3 · Motor (4 pinos)): consumo
- `g4.argb` (Fan de gabinete 4 · ARGB (3 pinos)): consumo
- `g4.motor` (Fan de gabinete 4 · Motor (4 pinos)): consumo
- `mb.cpu_fan1` (Placa-mãe MSI B560M PRO-E · CPU_FAN1): corrente máxima
- `mb.sys_fan1` (Placa-mãe MSI B560M PRO-E · SYS_FAN1): corrente máxima
- `r1.argb` (Fan R1 do radiador · ARGB (3 pinos)): consumo
- `r1.motor` (Fan R1 do radiador · Motor (4 pinos)): consumo
- `r2.argb` (Fan R2 do radiador · ARGB (3 pinos)): consumo
- `r2.motor` (Fan R2 do radiador · Motor (4 pinos)): consumo
