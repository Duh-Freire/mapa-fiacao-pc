"""Cruzamento com as normas dos conectores: o que a norma garante quando o fabricante não publica o número.

Conector padronizado (mesmo `tipo` dos dois lados, encaixe com chave) tem pinagem e tensão fixadas pela norma.
Aqui ficam, numa tabela só, os números que as normas publicam e o que cada uma garante, com a fonte citada.
Nada é estimado: só entra número que a própria norma fixa (tensão nominal, limite por porta).

Usado na hora de avaliar (regras, relatório, desenho), nunca gravado no build: o aceite continua
cobrindo só o que veio das peças, e a tabela é código versionado (mesma entrada, mesma saída).

- `efetivo(build)`: cópia do build com os valores que a norma fixa (só onde a porta está `nao_verificado`)
  e as fontes de norma usadas.
- `aplicavel(porta, campo)`: o campo faz sentido nesta porta? (consumo de header, limite de plugue,
  corrente de sinal... não fazem: não contam como "falta verificar").
- `carga_por_norma(tipo)` / `tensao_por_norma(tipo)`: o que a norma já garante para a regra de carga e de tensão.
"""

from __future__ import annotations

import copy

from .i18n import tr

DATA = "2026-11-30"

FONTES: dict[str, dict] = {
    "norma-atx": {
        "id": "norma-atx",
        "tipo": "padrao_industria",
        "descricao": "Intel ATX Version 3.0 Multi Rail Desktop Platform Power Supply Design Guide (ATX12V): pinagem e "
                     "tensões dos cabos da fonte. 24 pinos: +3,3 V, +5 V, +12 V, −12 V e +5 VSB; EPS 12 V 4+4: +12 V; "
                     "PCIe 6+2: +12 V; periférico de 4 pinos (Molex): +12 V e +5 V; SATA: +3,3 V, +5 V e +12 V.",
        "url": None, "pagina": None, "data_acesso": DATA,
    },
    "norma-pcie-cem": {
        "id": "norma-pcie-cem",
        "tipo": "padrao_industria",
        "descricao": "PCI Express Card Electromechanical Specification (PCI-SIG): o slot x16 de placa de vídeo fornece "
                     "até 75 W (+12 V até 5,5 A e +3,3 V até 3 A), e a placa certificada não passa disso no slot; o "
                     "conector auxiliar de 8 pinos fornece até 150 W em +12 V.",
        "url": None, "pagina": None, "data_acesso": DATA,
    },
    "norma-usb": {
        "id": "norma-usb",
        "tipo": "padrao_industria",
        "descricao": "USB 2.0 e USB 3.2 (USB-IF) com o Intel Front Panel I/O Connectivity Design Guide: VBUS de 5 V; "
                     "cada porta fornece até 500 mA (USB 2.0) ou 900 mA (USB 3.x); o header de 9 pinos (USB 2.0) e o de "
                     "19 pinos (USB 3) levam 2 portas cada, com proteção de corrente na placa-mãe.",
        "url": None, "pagina": None, "data_acesso": DATA,
    },
    "intel-4pin-pwm": {
        "id": "intel-4pin-pwm",
        "tipo": "padrao_industria",
        "descricao": "Intel 4-Wire PWM Controlled Fans Specification: header de fan de 4 pinos com 12 V. Citado como "
                     "padrão de mercado; o documento não foi aberto na Fase 1, por isso sem URL nem página.",
        "url": None, "pagina": None, "data_acesso": "2026-11-26",
    },
}

# Conectores só de sinal (botão, LED do painel, áudio): sem carga de energia a conferir.
SINAL = frozenset({"f_panel", "audio_hd", "botao_2pin"})

# Cabos de energia da fonte para a placa-mãe e a placa de vídeo: a capacidade é conferida pela potência da fonte
# (verificações FONTE_POTENCIA e ENERGIA_GPU), não por corrente de porta.
FORNECIMENTO = frozenset({"atx_24pin", "eps_cpu_8pin", "atx12v_4pin", "pcie_8pin", "pcie_6pin"})

# Conectores com várias tensões na mesma peça: a norma fixa a pinagem (não há um número só).
TENSAO_MULTIPLA = {
    "atx_24pin": ("norma-atx", "+3,3 V, +5 V, +12 V, −12 V e +5 VSB"),
    "molex_4pin": ("norma-atx", "+12 V e +5 V"),
    "sata_power": ("norma-atx", "+3,3 V, +5 V e +12 V"),
    "pcie_slot_x16": ("norma-pcie-cem", "+12 V e +3,3 V"),
}

# Tensão única fixada pela norma: tipo -> (volts, fonte). Os de fan valem só para estes tipos de componente
# (a bomba e o cabo PWM-IN da controladora ficam de fora: docs/DESIGN.md).
TENSAO_UNICA = {
    "eps_cpu_8pin": (12, "norma-atx"),
    "atx12v_4pin": (12, "norma-atx"),
    "pcie_8pin": (12, "norma-atx"),
    "pcie_6pin": (12, "norma-atx"),
    "usb3_19pin": (5, "norma-usb"),
    "usb2_9pin": (5, "norma-usb"),
    "fan_4pin_pwm": (12, "intel-4pin-pwm"),
    "fan_3pin_dc": (12, "intel-4pin-pwm"),
}
COMP_FAN_NORMA = frozenset({"placa_mae", "fan", "cooler_ar", "gabinete"})

# Limite do lado que fornece (header), fixado pela norma: tipo -> (ampères, fonte).
LIMITE_HEADER = {
    "usb3_19pin": (1.8, "norma-usb"),       # 2 portas × 900 mA
    "usb2_9pin": (1, "norma-usb"),          # 2 portas × 500 mA
    "pcie_slot_x16": (5.5, "norma-pcie-cem"),   # linha de +12 V do slot
}

# Carga que a norma já limita no próprio aparelho: a regra de sobrecarga não fica "indeterminada".
CARGA_POR_NORMA = {
    "pcie_slot_x16": ("norma-pcie-cem", "a placa de vídeo certificada PCIe puxa no máximo 75 W do slot"),
    "usb3_19pin": ("norma-usb", "cada porta USB 3 fornece até 900 mA, com proteção de corrente na placa"),
    "usb2_9pin": ("norma-usb", "cada porta USB 2.0 fornece até 500 mA, com proteção de corrente na placa"),
}


def _v(valor, fonte):
    return {"valor": valor, "status": "verificado", "fonte": fonte}


def tensao_por_norma(tipo: str):
    """(fonte, texto) quando a norma fixa a tensão do conector, ou None."""
    if tipo in TENSAO_MULTIPLA:
        f, texto = TENSAO_MULTIPLA[tipo]
        return f, tr(texto)
    if tipo in TENSAO_UNICA:
        v, f = TENSAO_UNICA[tipo]
        return f, f"{v} V"
    return None


def carga_por_norma(tipo: str):
    """(fonte, texto) quando a norma já limita a carga desse conector, ou None. Texto no idioma atual."""
    n = CARGA_POR_NORMA.get(tipo)
    return (n[0], tr(n[1])) if n else None


def aplicavel(porta: dict, campo: str) -> bool:
    """O campo faz sentido nesta porta? Os que não fazem não contam como dado faltando."""
    tipo, papel = porta["tipo"], porta["papel"]
    if tipo in SINAL:
        return False
    if campo == "tensao_v":
        return tipo not in TENSAO_MULTIPLA        # a norma fixa a pinagem: não há um número só
    if tipo in FORNECIMENTO:
        return False                              # capacidade conferida pela potência da fonte
    if campo == "consumo_a":
        if papel != "plugue":
            return False                          # header e passagem fornecem, não consomem
        return tipo not in CARGA_POR_NORMA        # carga limitada pela norma (USB, slot PCIe)
    # corrente_max_a: limite de quem fornece
    return papel in ("header", "passagem")


def _preencher(comp: dict, porta: dict, usadas: set) -> None:
    tipo = porta["tipo"]
    t = TENSAO_UNICA.get(tipo)
    if t and porta["tensao_v"]["status"] != "verificado":
        if not tipo.startswith("fan_") or comp["tipo"] in COMP_FAN_NORMA:
            porta["tensao_v"] = _v(t[0], t[1])
            usadas.add(t[1])
    lim = LIMITE_HEADER.get(tipo)
    if lim and porta["papel"] == "header" and porta["corrente_max_a"]["status"] != "verificado":
        porta["corrente_max_a"] = _v(lim[0], lim[1])
        usadas.add(lim[1])


def efetivo(build: dict) -> dict:
    """Cópia do build com os valores fixados por norma onde a porta não tem valor verificado."""
    b = copy.deepcopy(build)
    usadas: set = set()
    for c in b["components"]:
        for p in c["portas"]:
            _preencher(c, p, usadas)
    # fontes de norma citadas por TENSAO_MULTIPLA / CARGA_POR_NORMA também aparecem na lista
    for c in b["components"]:
        for p in c["portas"]:
            for tab in (TENSAO_MULTIPLA, CARGA_POR_NORMA):
                if p["tipo"] in tab:
                    usadas.add(tab[p["tipo"]][0])
    existentes = {s["id"] for s in b["sources"]}
    novas = [dict(copy.deepcopy(FONTES[f]), descricao=tr(FONTES[f]["descricao"])) for f in sorted(usadas) if f not in existentes]
    if novas:
        b["sources"] = sorted(b["sources"] + novas, key=lambda s: s["id"])
    return b
