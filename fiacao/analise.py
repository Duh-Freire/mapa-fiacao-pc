"""Análise automática de uma peça enviada ao acervo: cruzamento com as normas, com a física e com o próprio acervo.

Decisão de 03/12/2026: a validação das contribuições é automática (sem revisor humano obrigatório). Cada peça passa
por três cruzamentos e sai com `erros` (bloqueiam: o pacote é recusado) e `alertas` (não bloqueiam: a peça entra, mas
não sobe sozinha para `curado`).

1. **Normas** (`fiacao/normas.py`): tensão fixada pela norma do conector (ATX, PCIe CEM, USB, Intel 4-pin PWM) e pelo
   nome do tipo (ARGB 5 V, RGB 12 V). Valor verificado diferente da norma é erro. Limite de header acima do que a norma
   fixa é alerta.
2. **Física**: faixas que nenhuma peça real ultrapassa (tensões possíveis numa fonte de PC, corrente de um conector,
   tamanho de placa, gabinete, cooler...). Fora da faixa é erro. Coordenada de conector fora da placa é erro.
3. **Acervo**: o mesmo campo, no mesmo tipo de porta, nas peças que já existem. Valor mais de 3 vezes acima do maior ou
   abaixo de um terço do menor (com pelo menos 3 peças para comparar) é alerta. Fonte de manual ou página do fabricante
   sem endereço é alerta.

Promoção automática a `curado` (`pode_curar_sozinha`): `MIN_CURADO_AUTO` montagens independentes com os mesmos fatos,
nenhum erro nem alerta e ao menos uma fonte do fabricante (manual, página ou pesquisa confirmada pelo usuário) com endereço. A revisão fica registrada
como `verificacao-automatica`, com a data.
"""
from __future__ import annotations

from . import catalog, normas
from .i18n import tr

FONTES_DE_FABRICANTE = ("manual", "pagina_fabricante", "pesquisa_fabricante")

CAMPOS_VALOR = ("tensao_v", "corrente_max_a", "consumo_a")
REVISOR_AUTOMATICO = "verificacao-automatica"
MIN_CURADO_AUTO = 3
MAX_PECAS_POR_PACOTE = 20
FATOR_ACERVO = 3.0
MIN_AMOSTRA_ACERVO = 3

TENSOES_POSSIVEIS = {3.3, 5, 12, -12}
TENSAO_DO_NOME = {"argb_3pin_5v": 5, "rgb_4pin_12v": 12}
CORRENTE_MAX_FISICA = 15.0      # A: acima disso nenhum conector de PC (o 12V-2x6 inteiro chega a ~9,2 A por pino ×6)
CONSUMO_MAX_FISICO = 10.0       # A: consumo de uma porta só
CONSUMO_ALTO_ILUMINACAO_FAN = 3.0
# faixas físicas em mm (largura, altura, profundidade) por tipo de peça: do menor Mini-ITX/SFX ao maior E-ATX/full tower
FAIXAS_MM = {
    "placa_mae": {"largura": (150, 310), "altura": (150, 335)},
    "placa_video": {"largura": (100, 420), "altura": (50, 190), "profundidade": (15, 100)},
    "gabinete": {"largura": (120, 450), "altura": (150, 800), "profundidade": (150, 800)},
    "cooler_ar": {"largura": (50, 200), "altura": (25, 200), "profundidade": (20, 200)},
    "fonte": {"largura": (100, 200), "altura": (40, 100), "profundidade": (80, 230)},
    "fan": {"largura": (40, 200), "altura": (40, 200), "profundidade": (10, 40)},
}
TOLERANCIA_COORD_MM = 5


def _verificado(v) -> bool:
    return isinstance(v, dict) and v.get("status") == "verificado" and isinstance(v.get("valor"), (int, float))


def _normas(e: dict, erros: list, alertas: list) -> None:
    for p in e["portas"]:
        ref = f"{p['id']}"
        tipo = p["tipo"]
        t = p.get("tensao_v")
        if _verificado(t):
            esperado = None
            if tipo in TENSAO_DO_NOME:
                esperado = TENSAO_DO_NOME[tipo]
            elif tipo in normas.TENSAO_UNICA and (not tipo.startswith("fan_") or e["tipo"] in normas.COMP_FAN_NORMA):
                esperado = normas.TENSAO_UNICA[tipo][0]
            if esperado is not None and abs(t["valor"] - esperado) > 1e-9:
                erros.append(tr("porta {ref} ({tipo}): tensão {v} V, mas a norma do conector fixa {n} V.", ref=ref,
                                tipo=tipo, v=t["valor"], n=esperado))
        lim = normas.LIMITE_HEADER.get(tipo)
        c = p.get("corrente_max_a")
        if lim and p.get("papel") == "header" and _verificado(c) and c["valor"] > lim[0]:
            alertas.append(tr("porta {ref} ({tipo}): limite de {v} A, acima dos {n} A da norma.", ref=ref, tipo=tipo,
                              v=c["valor"], n=lim[0]))


def _fisica(e: dict, erros: list, alertas: list) -> None:
    for p in e["portas"]:
        ref, tipo = p["id"], p["tipo"]
        t, c, k = p.get("tensao_v"), p.get("corrente_max_a"), p.get("consumo_a")
        if _verificado(t) and tipo != "outro" and t["valor"] not in TENSOES_POSSIVEIS:
            erros.append(tr("porta {ref}: tensão {v} V não existe numa fonte de PC (3,3, 5, 12 ou −12 V).", ref=ref,
                            v=t["valor"]))
        if _verificado(c) and not 0 < c["valor"] <= CORRENTE_MAX_FISICA:
            erros.append(tr("porta {ref}: limite de corrente {v} A fora do possível (0 a {m} A).", ref=ref, v=c["valor"],
                            m=CORRENTE_MAX_FISICA))
        if _verificado(k):
            if not 0 < k["valor"] <= CONSUMO_MAX_FISICO:
                erros.append(tr("porta {ref}: consumo {v} A fora do possível (0 a {m} A).", ref=ref, v=k["valor"],
                                m=CONSUMO_MAX_FISICO))
            elif tipo.startswith(("fan_", "argb_", "rgb_")) and k["valor"] > CONSUMO_ALTO_ILUMINACAO_FAN:
                alertas.append(tr("porta {ref}: consumo de {v} A é alto para fan ou iluminação.", ref=ref, v=k["valor"]))
    faixas = FAIXAS_MM.get(e["tipo"], {})
    d = e.get("dimensoes_mm") or {}
    for eixo, (lo, hi) in faixas.items():
        v = d.get(eixo)
        if isinstance(v, (int, float)) and not lo <= v <= hi:
            erros.append(tr("medida {eixo} = {v} mm fora do possível para {tipo} ({lo} a {hi} mm).", eixo=eixo, v=v,
                            tipo=e["tipo"], lo=lo, hi=hi))
    larg, alt = d.get("largura"), d.get("altura")
    if e["tipo"] == "placa_mae" and isinstance(larg, (int, float)) and isinstance(alt, (int, float)):
        tol = TOLERANCIA_COORD_MM
        for p in e["portas"]:
            co = p.get("coordenadas")
            if isinstance(co, dict) and isinstance(co.get("x"), (int, float)) and isinstance(co.get("y"), (int, float)):
                if not (-tol <= co["x"] <= larg + tol and -tol <= co["y"] <= alt + tol):
                    erros.append(tr("porta {ref}: coordenada ({x}, {y}) fora da placa ({l} × {a} mm).", ref=p["id"],
                                    x=co["x"], y=co["y"], l=larg, a=alt))


def faixas_do_acervo(entradas) -> dict:
    """(tipo de porta, papel, campo) -> lista de valores verificados nas peças do acervo."""
    tab: dict = {}
    for e in entradas:
        for p in e["portas"]:
            for campo in CAMPOS_VALOR:
                v = p.get(campo)
                if _verificado(v) and v["valor"] > 0:
                    tab.setdefault((p["tipo"], p.get("papel"), campo), []).append(v["valor"])
    return tab


def _acervo(e: dict, faixas: dict, alertas: list) -> None:
    for p in e["portas"]:
        for campo in ("corrente_max_a", "consumo_a"):
            v = p.get(campo)
            amostra = faixas.get((p["tipo"], p.get("papel"), campo), [])
            if not _verificado(v) or len(amostra) < MIN_AMOSTRA_ACERVO or v["valor"] <= 0:
                continue
            lo, hi = min(amostra), max(amostra)
            if v["valor"] > hi * FATOR_ACERVO or v["valor"] < lo / FATOR_ACERVO:
                alertas.append(tr("porta {ref}: {campo} = {v} A destoa do acervo ({lo} a {hi} A em {n} peças).",
                                  ref=p["id"], campo=campo, v=v["valor"], lo=lo, hi=hi, n=len(amostra)))
    for s in e["sources"]:
        if s["tipo"] in ("manual", "pagina_fabricante") and not s.get("url"):
            alertas.append(tr("fonte '{f}' ({tipo}) sem endereço: ninguém consegue conferir.", f=s["id"], tipo=s["tipo"]))


def checar(entrada: dict, faixas: dict | None = None) -> tuple[list[str], list[str]]:
    """(erros, alertas) de uma peça. `faixas` vem de `faixas_do_acervo` (sem ela, pula o cruzamento com o acervo)."""
    erros: list[str] = []
    alertas: list[str] = []
    _normas(entrada, erros, alertas)
    _fisica(entrada, erros, alertas)
    if faixas:
        _acervo(entrada, faixas, alertas)
    tem_layout = any(entrada.get(k) for k in catalog.CAMPOS_LAYOUT if k != "nome_curto")
    tem_porta = any(p.get("coordenadas") for p in entrada["portas"]) or bool(entrada["portas"])
    if not any(_verificado(p.get(c)) for p in entrada["portas"] for c in CAMPOS_VALOR) and not tem_layout and not tem_porta:
        alertas.append(tr("a peça não traz nenhum valor verificado nem medida."))
    return erros, alertas


def pode_curar_sozinha(entrada: dict, faixas: dict | None = None) -> bool:
    cur = entrada.get("curadoria") or {}
    if cur.get("nivel") != "confirmado" or len(cur.get("montagens") or []) < MIN_CURADO_AUTO:
        return False
    erros, alertas = checar(entrada, faixas)
    if erros or alertas:
        return False
    return any(s["tipo"] in FONTES_DE_FABRICANTE and s.get("url") for s in entrada["sources"])
