"""Regras elétricas determinísticas (docs/DESIGN.md, "Regras elétricas").

Sem heurística: tabelas explícitas e comparações exatas (Decimal). Falta de dado verificado
nunca vira "ok": vira INDETERMINADO. Assume build válido no schema e na integridade.
"""

from __future__ import annotations

from decimal import Decimal
from typing import NamedTuple

from . import aceite as aceite_mod
from . import normas
from .i18n import tr, tr_dado
from .util import fmt_decimal, para_decimal

SEVERIDADES = ("ERRO", "AVISO", "INDETERMINADO")
ORDEM_SEVERIDADE = {s: i for i, s in enumerate(SEVERIDADES)}

# Limiar de AVISO de sobrecarga: carga estritamente acima de 80% do limite (resposta padrão nº 2).
LIMIAR_AVISO = Decimal("0.8")

# Versão de firmware ainda não lida (PC desmontado): vira item do checklist do primeiro boot.
VERSAO_DESCONHECIDA = "desconhecida"

# Tabela fixa de compatibilidade de `tipo` (plugue, destino) -> situação.
COMPATIVEL = "compativel"
SEM_PWM = "sem_pwm"
COMPATIBILIDADE_TIPO: dict[tuple[str, str], str] = {
    ("fan_4pin_pwm", "fan_4pin_pwm"): COMPATIVEL,
    ("fan_3pin_dc", "fan_4pin_pwm"): COMPATIVEL,
    ("fan_3pin_dc", "fan_3pin_dc"): COMPATIVEL,
    ("fan_4pin_pwm", "fan_3pin_dc"): SEM_PWM,
    ("argb_3pin_5v", "argb_3pin_5v"): COMPATIVEL,
    ("rgb_4pin_12v", "rgb_4pin_12v"): COMPATIVEL,
    ("sata_power", "sata_power"): COMPATIVEL,
    ("botao_2pin", "botao_2pin"): COMPATIVEL,
    ("molex_4pin", "molex_4pin"): COMPATIVEL,
    # placa com CPU de 4 pinos: entra uma metade do plugue 4+4 da fonte (a outra fica solta)
    ("eps_cpu_8pin", "atx12v_4pin"): COMPATIVEL,
    # placa de vídeo com conector de 6 pinos: o plugue 6+2 da fonte entra só com a parte de 6
    ("pcie_8pin", "pcie_6pin"): COMPATIVEL,
}
# cabos de energia e do painel frontal (schema 1.2): só encaixam com o mesmo tipo
for _t in ("atx_24pin", "eps_cpu_8pin", "atx12v_4pin", "pcie_8pin", "pcie_6pin", "pcie_slot_x16", "f_panel", "usb3_19pin", "usb2_9pin", "audio_hd"):
    COMPATIBILIDADE_TIPO[(_t, _t)] = COMPATIVEL

CAMPOS_VALOR = ("tensao_v", "corrente_max_a", "consumo_a")


class _Traduzido(dict):
    """Dicionário de rótulos em pt-BR que devolve o texto no idioma atual a cada leitura."""

    def __getitem__(self, k):
        return tr(super().__getitem__(k))


ROTULO_CAMPO = _Traduzido({"tensao_v": "tensão", "corrente_max_a": "corrente máxima", "consumo_a": "consumo"})


def _e(itens) -> str:
    """'a e b e c' no idioma atual."""
    return (" " + tr("e") + " ").join(itens)


class Indice:
    """Consultas sobre o build (primeira ocorrência vence em caso de id repetido)."""

    def __init__(self, build: dict):
        build = normas.efetivo(build)      # valores fixados pela norma do conector, onde a peça não publica
        self.build = build
        self.comp: dict[str, dict] = {}
        self.porta: dict[tuple[str, str], tuple[dict, dict]] = {}
        for c in build["components"]:
            self.comp.setdefault(c["id"], c)
            for p in c["portas"]:
                self.porta.setdefault((c["id"], p["id"]), (c, p))
        self.por_destino: dict[tuple[str, str], list[dict]] = {}
        for cx in sorted(build["connections"], key=lambda x: x["id"]):
            d = cx["destino"]
            if d is not None:
                self.por_destino.setdefault((d["componente"], d["porta"]), []).append(cx)

    def nome_comp(self, comp: dict) -> str:
        return tr_dado(comp["nome"]) if comp.get("nome") else comp["id"]

    def rotulo(self, ref: tuple[str, str]) -> str:
        c, p = self.porta[ref]
        return f"{self.nome_comp(c)} · {tr_dado(p['nome'])}"


def ref_txt(ref: tuple[str, str]) -> str:
    return f"{ref[0]}.{ref[1]}"


def fmt_valor(v: dict, unidade: str) -> str:
    """'12 V (fonte: id)' ou 'não verificado'. Todo número exibido leva a fonte junto."""
    if v["status"] == "verificado" and v["valor"] is not None:
        return tr("{valor} {unidade} (fonte: {fonte})", valor=fmt_decimal(para_decimal(v["valor"])), unidade=unidade, fonte=v["fonte"])
    return tr("não verificado")


def _alerta(codigo: str, severidade: str, mensagem: str, refs: list[str]) -> dict:
    return {"codigo": codigo, "severidade": severidade, "mensagem": mensagem, "refs": list(refs)}


def _verificado(v: dict) -> bool:
    return v["status"] == "verificado" and v["valor"] is not None


# ---------------------------------------------------------------- carga

class Carga(NamedTuple):
    porta: tuple[str, str]
    parcelas: list  # [(ref do plugue, Valor consumo_a)]
    faltando: list  # [(rótulo, ref_txt)] valores sem verificação
    limite: dict  # Valor corrente_max_a
    total: Decimal | None  # None se indeterminada
    limite_dec: Decimal | None
    fontes: list  # ids de fontes das parcelas e do limite


def calcular_carga(idx: Indice, ref: tuple[str, str]) -> Carga:
    """Soma o `consumo_a` de tudo que está pendurado em `ref`, direto ou pela cadeia inteira.

    Percorre cada plugue ligado em `ref` e, a partir do componente dele, as portas `passagem`
    do mesmo `tipo` do plugue (as que continuam a cadeia). Protegido contra ciclos.
    """
    parcelas: list = []
    visitadas: set = set()

    def descer(alvo: tuple[str, str]) -> None:
        if alvo in visitadas:
            return
        visitadas.add(alvo)
        for cx in idx.por_destino.get(alvo, []):
            o = (cx["origem"]["componente"], cx["origem"]["porta"])
            if o not in idx.porta:
                continue
            comp, plug = idx.porta[o]
            parcelas.append((o, plug["consumo_a"]))
            for p in comp["portas"]:
                if p["papel"] == "passagem" and p["tipo"] == plug["tipo"]:
                    descer((comp["id"], p["id"]))

    descer(ref)
    _, porta = idx.porta[ref]
    limite = porta["corrente_max_a"]
    faltando = []
    if not _verificado(limite):
        faltando.append((tr("limite de corrente da porta {porta}", porta=idx.rotulo(ref)), ref_txt(ref)))
    for o, v in parcelas:
        if not _verificado(v):
            faltando.append((tr("consumo de {peca}", peca=idx.rotulo(o)), ref_txt(o)))
    fontes = sorted({v["fonte"] for _, v in parcelas if _verificado(v)} | ({limite["fonte"]} if _verificado(limite) else set()))
    if faltando:
        return Carga(ref, parcelas, faltando, limite, None, None, fontes)
    total = sum((para_decimal(v["valor"]) for _, v in parcelas), Decimal(0))
    return Carga(ref, parcelas, faltando, limite, total, para_decimal(limite["valor"]), fontes)


def classificar_carga(c: Carga) -> str:
    """'indeterminada' | 'erro' | 'aviso' | 'dentro'."""
    if c.total is None:
        return "indeterminada"
    if c.total > c.limite_dec:
        return "erro"
    if c.total > c.limite_dec * LIMIAR_AVISO:
        return "aviso"
    return "dentro"


def carga_conferivel(porta: dict) -> bool:
    """A porta tem carga de energia a somar? Sinal não tem; cabo de energia da fonte é conferido pela potência."""
    return porta["papel"] in ("header", "passagem") and porta["tipo"] not in normas.SINAL | normas.FORNECIMENTO


def alimentada_pela_cadeia(idx: Indice, ref: tuple[str, str]) -> bool:
    """Passagem de uma peça cujo plugue do mesmo tipo já está ligado numa porta conferível: a carga dela é parte da
    carga dessa porta (a raiz da cadeia), que já lista tudo o que falta."""
    c, p = idx.porta[ref]
    if p["papel"] != "passagem":
        return False
    plugues = {(c["id"], q["id"]) for q in c["portas"] if q["papel"] == "plugue" and q["tipo"] == p["tipo"]}
    for cxs in idx.por_destino.values():
        for cx in cxs:
            if (cx["origem"]["componente"], cx["origem"]["porta"]) in plugues:
                return True
    return False


def _texto_fontes(fontes: list) -> str:
    return tr("fonte: {fonte}", fonte=fontes[0]) if len(fontes) == 1 else tr("fontes: {fontes}", fontes=", ".join(fontes))


# ---------------------------------------------------------------- regras

def _regra_tensao(idx: Indice, cx: dict, plug: dict, dest: dict, out: list) -> None:
    tp, td = plug["tensao_v"], dest["tensao_v"]
    o, d = (cx["origem"]["componente"], cx["origem"]["porta"]), (cx["destino"]["componente"], cx["destino"]["porta"])
    refs = [cx["id"], ref_txt(o), ref_txt(d)]
    if _verificado(tp) and _verificado(td):
        vp, vd = para_decimal(tp["valor"]), para_decimal(td["valor"])
        if vp != vd:
            if plug["tipo"] == "argb_3pin_5v" and vd == Decimal(12):
                msg = tr("{plugue} é um plugue ARGB de 3 pinos de {vp} e vai em {porta}, uma porta de {vd}: queima os LEDs. "
                         "Não ligue.", plugue=idx.rotulo(o), vp=fmt_valor(tp, "V"), porta=idx.rotulo(d), vd=fmt_valor(td, "V"))
            else:
                msg = tr("{plugue} usa {vp}, mas {porta} fornece {vd}: tensões diferentes podem danificar o hardware.",
                         plugue=idx.rotulo(o), vp=fmt_valor(tp, "V"), porta=idx.rotulo(d), vd=fmt_valor(td, "V"))
            out.append(_alerta("TENSAO", "ERRO", msg, refs))
        return
    if plug["tipo"] in normas.SINAL and dest["tipo"] in normas.SINAL:
        return                                   # só sinal: não há tensão de alimentação a casar
    if plug["tipo"] == dest["tipo"] and plug["tipo"] in normas.TENSAO_MULTIPLA:
        return                                   # mesma norma dos dois lados: a pinagem fixa as tensões
    faltam = []
    if not _verificado(tp):
        faltam.append(tr("tensão do plugue {plugue}", plugue=idx.rotulo(o)))
    if not _verificado(td):
        faltam.append(tr("tensão da porta {porta}", porta=idx.rotulo(d)))
    out.append(
        _alerta(
            "TENSAO",
            "INDETERMINADO",
            tr("Não dá para confirmar que as tensões combinam: falta valor verificado de {itens}.", itens=_e(faltam)),
            refs,
        )
    )


def _regra_tipo(idx: Indice, cx: dict, plug: dict, dest: dict, out: list) -> None:
    o, d = (cx["origem"]["componente"], cx["origem"]["porta"]), (cx["destino"]["componente"], cx["destino"]["porta"])
    refs = [cx["id"], ref_txt(o), ref_txt(d)]
    situacao = COMPATIBILIDADE_TIPO.get((plug["tipo"], dest["tipo"]))
    if situacao is None:
        out.append(
            _alerta(
                "TIPO",
                "ERRO",
                tr("{plugue} (tipo {tp}) não encaixa em {porta} (tipo {td}): combinação fora da tabela de compatibilidade.",
                   plugue=idx.rotulo(o), tp=plug["tipo"], porta=idx.rotulo(d), td=dest["tipo"]),
                refs,
            )
        )
    elif situacao == SEM_PWM:
        out.append(
            _alerta(
                "TIPO",
                "AVISO",
                tr("{plugue} (4 pinos PWM) em {porta} (3 pinos DC): encaixa, mas sem controle PWM.", plugue=idx.rotulo(o), porta=idx.rotulo(d)),
                refs,
            )
        )


def _regra_polaridade(idx: Indice, cx: dict, plug: dict, dest: dict, out: list) -> None:
    if cx["status"] != "feito" or cx.get("polaridade_conferida") is True:
        return
    if plug["chaveado"] is not False and dest["chaveado"] is not False:
        return
    o, d = (cx["origem"]["componente"], cx["origem"]["porta"]), (cx["destino"]["componente"], cx["destino"]["porta"])
    t = plug["tensao_v"] if _verificado(plug["tensao_v"]) else (dest["tensao_v"] if _verificado(dest["tensao_v"]) else None)
    seta = tr("a seta de {tensao}", tensao=fmt_valor(t, "V")) if t is not None else tr("a seta de polaridade")
    out.append(
        _alerta(
            "POLARIDADE",
            "AVISO",
            tr("{plugue} → {porta}: conector sem chave física; confira {seta} nos dois lados (polaridade_conferida não está marcada).",
               plugue=idx.rotulo(o), porta=idx.rotulo(d), seta=seta),
            [cx["id"], ref_txt(o), ref_txt(d)],
        )
    )


def _regra_sobrecarga(idx: Indice, out: list) -> None:
    for ref in sorted(idx.por_destino):
        c, p = idx.porta[ref]
        if not carga_conferivel(p):
            continue
        carga = calcular_carga(idx, ref)
        estado = classificar_carga(carga)
        rot = idx.rotulo(ref)
        if estado == "indeterminada" and normas.carga_por_norma(p["tipo"]):
            continue                             # a norma já limita o aparelho (slot PCIe, USB)
        if estado == "indeterminada" and alimentada_pela_cadeia(idx, ref):
            continue                             # meio de cadeia: a porta-raiz já mostra o que falta (sem repetir)
        if estado == "indeterminada":
            lista = "; ".join(t for t, _ in carga.faltando)
            refs = [ref_txt(ref)] + [r for _, r in carga.faltando if r != ref_txt(ref)]
            out.append(
                _alerta(
                    "SOBRECARGA",
                    "INDETERMINADO",
                    tr("Carga em {porta} indeterminada: faltam valores verificados ({lista}). Não dá para saber se há sobrecarga.",
                       porta=rot, lista=lista),
                    refs,
                )
            )
        elif estado in ("erro", "aviso"):
            total = f"{fmt_decimal(carga.total)} A"
            lim = f"{fmt_decimal(carga.limite_dec)} A"
            base = tr("{porta}: carga somada de {total} contra limite de {lim} ({fontes})", porta=rot, total=total, lim=lim,
                      fontes=_texto_fontes(carga.fontes))
            if estado == "erro":
                out.append(_alerta("SOBRECARGA", "ERRO", tr("Sobrecarga em {base}. Reduza a carga desta porta.", base=base), [ref_txt(ref)]))
            else:
                out.append(
                    _alerta(
                        "SOBRECARGA",
                        "AVISO",
                        tr("Carga alta em {base}: acima de 80% do limite.", base=base),
                        [ref_txt(ref)],
                    )
                )


def _regra_ocupacao(idx: Indice, out: list) -> None:
    feitas_por_porta: dict[tuple[str, str], int] = {}
    for cx in idx.build["connections"]:
        if cx["status"] not in ("feito", "planejada"):
            continue
        feitas_por_porta[(cx["origem"]["componente"], cx["origem"]["porta"])] = 1
        if cx["destino"] is not None:
            feitas_por_porta[(cx["destino"]["componente"], cx["destino"]["porta"])] = 1
    for c in idx.build["components"]:
        for p in c["portas"]:
            if p.get("obrigatorio_ocupado") is True and (c["id"], p["id"]) not in feitas_por_porta:
                ref = (c["id"], p["id"])
                out.append(
                    _alerta(
                        "OCUPACAO",
                        "AVISO",
                        tr("{porta} precisa estar ocupada e não tem ligação feita nem planejada.", porta=idx.rotulo(ref)),
                        [ref_txt(ref)],
                    )
                )


def _regra_ponta_solta(idx: Indice, out: list) -> None:
    for ch in idx.build["chains"]:
        s = (ch["saida"]["componente"], ch["saida"]["porta"])
        if s not in idx.porta or not ch["dispositivos"]:
            continue
        tipo = idx.porta[s][1]["tipo"]
        ultimo = idx.comp.get(ch["dispositivos"][-1])
        if ultimo is None:
            continue
        for p in ultimo["portas"]:
            ref = (ultimo["id"], p["id"])
            if p["papel"] == "passagem" and p["tipo"] == tipo and ref not in idx.por_destino:
                tensao = fmt_valor(p["tensao_v"], "V") if _verificado(p["tensao_v"]) else None
                pinos = tr("pinos de {tensao}", tensao=tensao) if tensao else tr("pinos de alimentação")
                out.append(
                    _alerta(
                        "PONTA_SOLTA",
                        "AVISO",
                        tr("Cadeia '{cadeia}': a passagem {porta} no fim da cadeia está sem ligação; {pinos} expostos: isolar.",
                           cadeia=ch["id"], porta=idx.rotulo(ref), pinos=pinos),
                        [ch["id"], ref_txt(ref)],
                    )
                )


def _regra_aceite(build: dict, out: list) -> None:
    """Sem termo de aceite: AVISO. Hash diferente do registrado: ERRO."""
    estado = aceite_mod.estado(build)
    if estado == aceite_mod.ESTADO_AUSENTE:
        out.append(_alerta("ACEITE", "AVISO", tr("Sem termo de aceite: mapa ainda não conferido pelo responsável."), ["aceite"]))
    elif estado == aceite_mod.ESTADO_ALTERADO:
        quem = build["aceite"]["responsavel"]
        out.append(
            _alerta(
                "ACEITE",
                "ERRO",
                tr("O código de verificação não bate com o do termo de {quem}: dados alterados após o aceite. "
                   "Confira o que mudou e refaça o aceite.", quem=quem),
                ["aceite"],
            )
        )


# ---------------------------------------------------------------- verificações de compatibilidade (schema 1.2)

ATENDE = "atende"
SIT_ERRO, SIT_AVISO, SIT_INDETERMINADO = "erro", "aviso", "indeterminado"
SEVERIDADE_DA_SITUACAO = {SIT_ERRO: "ERRO", SIT_AVISO: "AVISO", SIT_INDETERMINADO: "INDETERMINADO"}


def _medida(comp: dict | None, campo: str):
    """(valor Decimal, fonte) de uma Medida do componente; (None, None) se não há."""
    m = (comp or {}).get(campo)
    if isinstance(m, dict) and m.get("valor") is not None:
        return para_decimal(m["valor"]), m["fonte"]
    return None, None


def _largura(comp: dict | None):
    d = (comp or {}).get("dimensoes_mm")
    if isinstance(d, dict):
        return para_decimal(d["largura"]), d["fonte"]
    return None, None


def _nome_curto(comp: dict) -> str:
    n = comp.get("nome_curto") or comp.get("nome")
    return tr_dado(n) if n else comp["modelo"]


def _nome_completo(comp: dict) -> str:
    return f"{comp['marca']} {comp['modelo']}"


def _verif(codigo, situacao, titulo, exigencia, medida, resultado, refs, frase=None) -> dict:
    """`frase`: o mesmo resultado numa frase curta para as notas da folha (números com '(fonte: id)')."""
    return {"codigo": codigo, "situacao": situacao, "titulo": titulo, "exigencia": exigencia, "medida": medida,
            "resultado": resultado, "refs": [r for r in refs if r], "frase": frase or f"{titulo}: {resultado}"}


def _v_gpu_comprimento(gab, gpu):
    titulo = tr("Comprimento da placa de vídeo")
    refs = [gab["id"] if gab else None, gpu["id"]]
    comp, f_gpu = _largura(gpu)
    limite, f_gab = _medida(gab, "gpu_max_mm")
    if gab is None or comp is None or limite is None:
        falta = []
        if gab is None:
            falta.append(tr("o gabinete do build"))
        elif limite is None:
            falta.append(tr("o limite de placa de vídeo do gabinete"))
        if comp is None:
            falta.append(tr("o comprimento da placa de vídeo"))
        return _verif("GPU_COMPRIMENTO", SIT_INDETERMINADO, titulo, tr("sem dado"), tr("sem dado"),
                      tr("Não dá para saber se a placa de vídeo cabe: falta {itens}. Meça à mão.", itens=_e(falta)), refs)
    p = dict(lim=fmt_decimal(limite), gab=_nome_curto(gab), f_gab=f_gab, comp=fmt_decimal(comp), gpu=_nome_completo(gpu), f_gpu=f_gpu)
    exig = tr("até {lim} mm no {gab} (fonte: {f_gab})", **p)
    med = tr("{comp} mm, {gpu} (fonte: {f_gpu})", **p)
    if comp <= limite:
        folga = fmt_decimal(limite - comp)
        return _verif("GPU_COMPRIMENTO", ATENDE, titulo, exig, med, tr("Cabe, com {folga} mm de folga.", folga=folga), refs,
                      tr("Placa de vídeo de {comp} mm (fonte: {f_gpu}); o {gab} aceita até {lim} mm (fonte: {f_gab}): cabe, com "
                         "{folga} mm de folga.", folga=folga, **p))
    passa = fmt_decimal(comp - limite)
    return _verif("GPU_COMPRIMENTO", SIT_ERRO, titulo, exig, med,
                  tr("Não cabe: passa {passa} mm do limite do gabinete.", passa=passa), refs,
                  tr("Placa de vídeo de {comp} mm (fonte: {f_gpu}); o {gab} aceita até {lim} mm (fonte: {f_gab}): não cabe, "
                     "passa {passa} mm.", passa=passa, **p))


def _v_cooler_altura(gab, cooler):
    """Altura do air cooler (do socket ao topo) contra o limite do gabinete."""
    titulo = tr("Altura do cooler")
    refs = [gab["id"] if gab else None, cooler["id"]]
    d = cooler.get("dimensoes_mm") if isinstance(cooler.get("dimensoes_mm"), dict) else {}
    alt, f_c = (para_decimal(d["altura"]), d["fonte"]) if d.get("altura") is not None else (None, None)
    limite, f_gab = _medida(gab, "cooler_max_mm")
    if gab is None or alt is None or limite is None:
        falta = []
        if gab is None:
            falta.append(tr("o gabinete do build"))
        elif limite is None:
            falta.append(tr("a altura máxima de cooler do gabinete"))
        if alt is None:
            falta.append(tr("a altura do cooler"))
        return _verif("COOLER_ALTURA", SIT_INDETERMINADO, titulo, tr("sem dado"), tr("sem dado"),
                      tr("Não dá para saber se o cooler cabe: falta {itens}. Meça à mão.", itens=_e(falta)), refs)
    p = dict(lim=fmt_decimal(limite), gab=_nome_curto(gab), f_gab=f_gab, alt=fmt_decimal(alt), cooler=_nome_completo(cooler), f_c=f_c)
    exig = tr("até {lim} mm no {gab} (fonte: {f_gab})", **p)
    med = tr("{alt} mm, {cooler} (fonte: {f_c})", **p)
    base = tr("Cooler de {alt} mm de altura (fonte: {f_c}); o {gab} aceita até {lim} mm (fonte: {f_gab})", **p)
    if alt <= limite:
        folga = fmt_decimal(limite - alt)
        return _verif("COOLER_ALTURA", ATENDE, titulo, exig, med, tr("Cabe, com {folga} mm de folga.", folga=folga), refs,
                      base + tr(": cabe, com {folga} mm de folga.", folga=folga))
    passa = fmt_decimal(alt - limite)
    return _verif("COOLER_ALTURA", SIT_ERRO, titulo, exig, med,
                  tr("Não cabe: passa {passa} mm do limite do gabinete (a tampa lateral não fecha).", passa=passa), refs,
                  base + tr(": não cabe, passa {passa} mm.", passa=passa))


def _v_fonte_potencia(fontes, gpu):
    titulo = tr("Potência da fonte")
    rec, f_rec = _medida(gpu, "potencia_recomendada_w")
    com_pot = [(f, _medida(f, "potencia_w")) for f in fontes]
    com_pot = [(f, m) for f, m in com_pot if m[0] is not None]
    refs = [gpu["id"]] + [f["id"] for f in fontes]
    if rec is None or not com_pot:
        falta = []
        if rec is None:
            falta.append(tr("a potência recomendada pela placa de vídeo"))
        if not com_pot:
            falta.append(tr("a potência da fonte"))
        return _verif("FONTE_POTENCIA", SIT_INDETERMINADO, titulo, tr("sem dado"), tr("sem dado"),
                      tr("Não dá para saber se a fonte basta: falta {itens}.", itens=_e(falta)), refs)
    f, (pot, f_pot) = com_pot[0]
    p = dict(rec=fmt_decimal(rec), gpu=_nome_completo(gpu), f_rec=f_rec, pot=fmt_decimal(pot), fonte_psu=_nome_completo(f), f_pot=f_pot)
    exig = tr("{rec} W recomendado para {gpu} (fonte: {f_rec})", **p)
    med = tr("{pot} W, {fonte_psu} (fonte: {f_pot})", **p)
    base = tr("Fonte de {pot} W (fonte: {f_pot}); a placa de vídeo recomenda {rec} W (fonte: {f_rec})", **p)
    if pot >= rec:
        return _verif("FONTE_POTENCIA", ATENDE, titulo, exig, med, tr("Atende."), refs, base + tr(": atende."))
    falta_w = fmt_decimal(rec - pot)
    return _verif("FONTE_POTENCIA", SIT_AVISO, titulo, exig, med,
                  tr("Abaixo do recomendado: faltam {w} W para chegar ao valor que o fabricante indica.", w=falta_w), refs,
                  base + tr(": abaixo do recomendado, faltam {w} W.", w=falta_w))


def _conectores_gpu(portas) -> str:
    n8 = sum(1 for p in portas if p["tipo"] == "pcie_8pin")
    n6 = sum(1 for p in portas if p["tipo"] == "pcie_6pin")
    return " + ".join(x for x in (tr("{n} × 8 pinos", n=n8) if n8 else "", tr("{n} × 6 pinos", n=n6) if n6 else "") if x)


def _v_energia_gpu(fontes, gpu):
    titulo = tr("Energia da placa de vídeo")
    precisa = [p for p in gpu["portas"] if p["tipo"] in ("pcie_8pin", "pcie_6pin") and p["papel"] in ("header", "entrada_sinal")]
    cabos = sum(1 for f in fontes for p in f["portas"] if p["tipo"] == "pcie_8pin" and p["papel"] == "plugue")
    refs = [gpu["id"]] + [f["id"] for f in fontes]
    n_con, _f_con = _medida(gpu, "conectores_energia")
    med = tr("{cabos} cabo(s) PCIe 6+2 na fonte", cabos=cabos)
    if not precisa and n_con == 0:
        return _verif("ENERGIA_GPU", ATENDE, titulo, tr("nenhum conector de energia ({gpu})", gpu=_nome_completo(gpu)),
                      med, tr("Atende: a placa recebe tudo pelo slot PCIe x16."), refs,
                      tr("A placa de vídeo não tem conector de energia: recebe tudo pelo slot PCIe x16; nenhum cabo PCIe é usado."))
    if not precisa or not cabos:
        falta = []
        if not precisa:
            falta.append(tr("os conectores de energia da placa de vídeo"))
        if not cabos:
            falta.append(tr("os cabos PCIe da fonte"))
        return _verif("ENERGIA_GPU", SIT_INDETERMINADO, titulo, tr("sem dado"), tr("sem dado"),
                      tr("Não dá para saber se há cabos PCIe suficientes: falta informar {itens}.", itens=_e(falta)), refs)
    usa = _conectores_gpu(precisa)
    exig = f"{usa} ({_nome_completo(gpu)})"
    if cabos >= len(precisa):
        sobra = cabos - len(precisa)
        fim = tr("; sobra {n} cabo.", n=sobra) if sobra == 1 else tr("; sobram {n} cabos.", n=sobra) if sobra else "."
        return _verif("ENERGIA_GPU", ATENDE, titulo, exig, med, tr("Atende") + fim, refs,
                      tr("A placa de vídeo usa {usa}; a fonte tem {cabos} cabo(s) PCIe 6+2: atende", usa=usa, cabos=cabos) + fim)
    faltam = len(precisa) - cabos
    return _verif("ENERGIA_GPU", SIT_ERRO, titulo, exig, med, tr("Faltam {n} cabo(s) PCIe na fonte.", n=faltam), refs,
                  tr("A placa de vídeo usa {usa}; a fonte tem só {cabos} cabo(s) PCIe 6+2: faltam {n}.", usa=usa, cabos=cabos, n=faltam))


def _v_radiador(build, gab):
    titulo = tr("Radiador na montagem escolhida")
    rad = (build.get("montagem") or {}).get("radiador")
    comps = {c["id"]: c for c in build["components"]}
    mid = rad["montagem"]
    refs = [gab["id"] if gab else None, rad.get("componente")]
    montagem = next((m for m in (gab or {}).get("montagens") or [] if m["id"] == mid), None)
    fans = [f for f in (build.get("montagem") or {}).get("fans", []) if f.get("no_radiador") and not f.get("retirado") and f["montagem"] == mid]
    tamanhos = []
    for f in fans:
        t = f.get("tamanho_mm") or (comps.get(f["componente"]) or {}).get("tamanho_mm")
        if t:
            tamanhos.append(para_decimal(t))
    if montagem is None or not fans or len(tamanhos) != len(fans):
        return _verif("RADIADOR_MONTAGEM", SIT_INDETERMINADO, titulo, tr("sem dado"), tr("sem dado"),
                      tr("Não dá para saber se o radiador cabe nesta montagem: falta o tamanho dos fans do radiador ou a montagem no gabinete."), refs)
    total = sum(tamanhos, Decimal(0))
    aceitos = [para_decimal(x) for x in montagem.get("radiador") or []]
    p = dict(mid=mid, gab=_nome_curto(gab), total=fmt_decimal(total), n=len(fans), fonte=montagem["fonte"])
    onde = tr("montagem '{mid}' do {gab}", **p)
    med = tr("radiador de {total} mm ({n} fans), montagem '{mid}'", **p)
    if not aceitos:
        return _verif("RADIADOR_MONTAGEM", SIT_AVISO, titulo, tr("{onde}: a ficha não lista radiador (fonte: {fonte})", onde=onde, fonte=p["fonte"]), med,
                      tr("Não consta na ficha do fabricante: confira na peça antes de montar."), refs,
                      tr("Radiador de {total} mm na montagem '{mid}': não consta na ficha do fabricante (fonte: {fonte}); confira na peça.", **p))
    exig = f"{onde}: " + (" " + tr("ou") + " ").join(fmt_decimal(x) for x in aceitos) + tr(" mm (fonte: {fonte})", fonte=p["fonte"])
    if total in aceitos:
        return _verif("RADIADOR_MONTAGEM", ATENDE, titulo, exig, med, tr("Consta na ficha do fabricante."), refs,
                      tr("Radiador de {total} mm na montagem '{mid}': consta na ficha do {gab} (fonte: {fonte}).", **p))
    return _verif("RADIADOR_MONTAGEM", SIT_AVISO, titulo, exig, med, tr("Este tamanho não consta na ficha do fabricante para esta montagem: confira na peça."), refs,
                  tr("Radiador de {total} mm na montagem '{mid}': esse tamanho não consta na ficha do {gab} (fonte: {fonte}); confira na peça.", **p))


def verificacoes(build: dict) -> list[dict]:
    """Verificações de compatibilidade (schema 1.2): GPU_COMPRIMENTO, FONTE_POTENCIA, ENERGIA_GPU, RADIADOR_MONTAGEM.

    Cada item traz `situacao` ('atende', 'erro', 'aviso' ou 'indeterminado'), a exigência, a medida e o resultado,
    com a fonte de cada número. Só existem se o build tem placa de vídeo (as três primeiras) ou radiador (a última).
    Falta de dado nunca vira 'atende': vira 'indeterminado'.
    """
    comps = sorted(build["components"], key=lambda c: c["id"])
    gab = next((c for c in comps if c["tipo"] == "gabinete"), None)
    fontes = [c for c in comps if c["tipo"] == "fonte"]
    out = []
    for gpu in (c for c in comps if c["tipo"] == "placa_video"):
        out.append(_v_gpu_comprimento(gab, gpu))
        out.append(_v_fonte_potencia(fontes, gpu))
        out.append(_v_energia_gpu(fontes, gpu))
    if (build.get("montagem") or {}).get("radiador"):
        out.append(_v_radiador(build, gab))
    for cooler in (c for c in comps if c["tipo"] == "cooler_ar"):
        out.append(_v_cooler_altura(gab, cooler))
    return out


def _regra_verificacoes(build: dict, out: list) -> None:
    for v in verificacoes(build):
        if v["situacao"] == ATENDE:
            continue
        out.append(_alerta(v["codigo"], SEVERIDADE_DA_SITUACAO[v["situacao"]], f"{v['titulo']}: {v['resultado']}", v["refs"]))


def avaliar(build: dict) -> list[dict]:
    """Roda todas as regras e devolve os alertas em ordem estável (severidade, código, id)."""
    idx = Indice(build)
    out: list[dict] = []

    for cx in sorted(build["connections"], key=lambda x: x["id"]):
        if cx["status"] == "pendente":
            out.append(
                _alerta(
                    "PENDENTE",
                    "AVISO",
                    tr("Conexão '{cabo}' está pendente.", cabo=cx["cabo"]),
                    [cx["id"]],
                )
            )
        if cx["destino"] is None:
            continue
        o, d = (cx["origem"]["componente"], cx["origem"]["porta"]), (cx["destino"]["componente"], cx["destino"]["porta"])
        if o not in idx.porta or d not in idx.porta:
            continue
        plug, dest = idx.porta[o][1], idx.porta[d][1]
        _regra_tensao(idx, cx, plug, dest, out)
        _regra_tipo(idx, cx, plug, dest, out)
        _regra_polaridade(idx, cx, plug, dest, out)

    _regra_sobrecarga(idx, out)
    _regra_ocupacao(idx, out)
    _regra_ponta_solta(idx, out)
    _regra_verificacoes(build, out)

    for r in sorted(build["bios_rules"], key=lambda x: x["id"]):
        comp = idx.comp.get(r["componente"])
        caminho = " > ".join(r["caminho_menu"])
        if r["status"] == "pendente":
            out.append(
                _alerta(
                    "PENDENTE",
                    "AVISO",
                    tr("Regra de BIOS pendente: em {caminho}, ajuste '{config}' para '{valor}'.", caminho=caminho,
                       config=r["configuracao"], valor=r["valor"]),
                    [r["id"], r["componente"]],
                )
            )
        if comp is not None:
            fw = comp["firmware"]
            if fw is None:
                out.append(
                    _alerta(
                        "BIOS_VERSAO",
                        "INDETERMINADO",
                        tr("{peca} não informa a versão de BIOS/firmware: não dá para saber se a regra '{regra}' vale.",
                           peca=idx.nome_comp(comp), regra=r["id"]),
                        [r["id"], r["componente"]],
                    )
                )
            elif fw["versao"] == VERSAO_DESCONHECIDA:
                out.append(
                    _alerta(
                        "BIOS_VERSAO",
                        "INDETERMINADO",
                        tr("A versão da BIOS de {peca} ainda é desconhecida: não dá para saber se a regra '{regra}' vale. "
                           "Veja a versão no primeiro boot (checklist).", peca=idx.nome_comp(comp), regra=r["id"]),
                        [r["id"], r["componente"]],
                    )
                )
            elif fw["versao"] not in r["bios_versoes"]:
                out.append(
                    _alerta(
                        "BIOS_VERSAO",
                        "AVISO",
                        tr("Regra conferida em outra versão de BIOS: a regra '{regra}' foi conferida em {versoes}, mas {peca} está "
                           "na versão {versao}.", regra=r["id"], versoes=", ".join(r["bios_versoes"]), peca=idx.nome_comp(comp),
                           versao=fw["versao"]),
                        [r["id"], r["componente"]],
                    )
                )

    for c in build["components"]:
        nivel = (c.get("curadoria") or {}).get("nivel")
        if nivel == "divergente":
            out.append(_alerta(
                "CATALOGO_DIVERGENTE", "AVISO",
                tr("{peca} ({marca} {modelo}): as montagens enviadas ao acervo discordam, então os dados do acervo não "
                   "foram usados. Confira as portas na peça e no manual.", peca=idx.nome_comp(c), marca=c["marca"],
                   modelo=c["modelo"]),
                [c["id"]]))
            continue
        if nivel == "pendente":
            out.append(_alerta(
                "CATALOGO_PENDENTE", "AVISO",
                tr("{peca} ({marca} {modelo}): os dados do acervo vieram de uma só montagem conferida e ainda não foram "
                   "revisados. Confira as portas e os valores na peça e no manual.", peca=idx.nome_comp(c),
                   marca=c["marca"], modelo=c["modelo"]),
                [c["id"]]))
        if c["catalogo"] == "nao_encontrado":
            out.append(
                _alerta(
                    "CATALOGO_AUSENTE",
                    "AVISO",
                    tr("{peca} ({marca} {modelo}) não está no catálogo: sem manual: mapa incompleto.", peca=idx.nome_comp(c),
                       marca=c["marca"], modelo=c["modelo"]),
                    [c["id"]],
                )
            )

    for s in build["sources"]:
        if s["tipo"] == "teste_sintetico":
            out.append(
                _alerta(
                    "DADO_SINTETICO",
                    "AVISO",
                    tr("A fonte '{fonte}' é dado de teste sintético: não vale para um PC de verdade.", fonte=s["id"]),
                    [s["id"]],
                )
            )

    _regra_aceite(build, out)

    out.sort(key=lambda a: (ORDEM_SEVERIDADE[a["severidade"]], a["codigo"], a["refs"], a["mensagem"]))
    return out


# ---------------------------------------------------------------- o que foi conferido (lado positivo dos alertas)

def _conf(item: str, situacao: str, texto: str) -> dict:
    """`item` em pt-BR ("Tensão", "Encaixe", "Carga"): sai traduzido."""
    return {"item": tr(item), "situacao": situacao, "texto": texto}


def _conf_tensao(plug: dict, dest: dict) -> dict:
    tp, td = plug["tensao_v"], dest["tensao_v"]
    if _verificado(tp) and _verificado(td):
        if para_decimal(tp["valor"]) == para_decimal(td["valor"]):
            return _conf("Tensão", ATENDE, tr("plugue {vp} = porta {vd}", vp=fmt_valor(tp, "V"), vd=fmt_valor(td, "V")))
        return _conf("Tensão", SIT_ERRO, tr("plugue {vp} ≠ porta {vd}", vp=fmt_valor(tp, "V"), vd=fmt_valor(td, "V")))
    if plug["tipo"] in normas.SINAL and dest["tipo"] in normas.SINAL:
        return _conf("Tensão", ATENDE, tr("só sinal (botão, LED do painel ou áudio): sem alimentação a casar"))
    norma = normas.tensao_por_norma(plug["tipo"])
    if plug["tipo"] == dest["tipo"] and plug["tipo"] in normas.TENSAO_MULTIPLA:
        return _conf("Tensão", ATENDE, tr("mesma norma dos dois lados: {tensoes} pela pinagem (fonte: {fonte})", tensoes=norma[1], fonte=norma[0]))
    return _conf("Tensão", SIT_INDETERMINADO, tr("falta a tensão de um dos lados"))


def _conf_carga(idx: Indice, ref: tuple[str, str]) -> dict:
    _, p = idx.porta[ref]
    if p["tipo"] in normas.SINAL:
        return _conf("Carga", ATENDE, tr("só sinal: não há carga de energia"))
    if p["tipo"] in normas.FORNECIMENTO:
        return _conf("Carga", ATENDE, tr("cabo de energia da fonte: a capacidade é conferida pela potência da fonte (verificações de compatibilidade)"))
    if not carga_conferivel(p):
        return _conf("Carga", ATENDE, tr("porta que não fornece energia"))
    carga = calcular_carga(idx, ref)
    estado = classificar_carga(carga)
    if estado == "indeterminada":
        norma = normas.carga_por_norma(p["tipo"])
        if norma:
            return _conf("Carga", ATENDE, tr("limitada pela norma: {desc} (fonte: {fonte})", desc=norma[1], fonte=norma[0]))
        return _conf("Carga", SIT_INDETERMINADO, tr("faltam {itens}", itens=", ".join(t for t, _ in carga.faltando)))
    texto = tr("{total} A de {lim} A ({fontes})", total=fmt_decimal(carga.total), lim=fmt_decimal(carga.limite_dec),
               fontes=_texto_fontes(carga.fontes))
    sit = {"dentro": ATENDE, "aviso": SIT_AVISO, "erro": SIT_ERRO}[estado]
    return _conf("Carga", sit, texto)


def conferencias(build: dict) -> list[dict]:
    """Para cada ligação: encaixe, tensão e carga, com a base de cada conclusão (manual, norma ou cálculo).

    É o lado positivo dos alertas: mostra o que o programa conseguiu cruzar e confirmar, e com que fonte."""
    idx = Indice(build)
    out = []
    for cx in sorted(build["connections"], key=lambda x: x["id"]):
        if cx["destino"] is None or cx["status"] == "intencionalmente_desconectado":
            continue
        o, d = (cx["origem"]["componente"], cx["origem"]["porta"]), (cx["destino"]["componente"], cx["destino"]["porta"])
        if o not in idx.porta or d not in idx.porta:
            continue
        plug, dest = idx.porta[o][1], idx.porta[d][1]
        sit_tipo = COMPATIBILIDADE_TIPO.get((plug["tipo"], dest["tipo"]))
        encaixe = (_conf("Encaixe", ATENDE, tr("mesmo conector dos dois lados") if plug["tipo"] == dest["tipo"] else tr("encaixa (tabela de compatibilidade)"))
                   if sit_tipo == COMPATIVEL else
                   _conf("Encaixe", SIT_AVISO, tr("encaixa, mas sem controle PWM")) if sit_tipo == SEM_PWM else
                   _conf("Encaixe", SIT_ERRO, tr("não encaixa")))
        out.append({"id": cx["id"], "cabo": cx["cabo"], "de": idx.rotulo(o), "para": idx.rotulo(d),
                    "itens": [encaixe, _conf_tensao(plug, dest), _conf_carga(idx, d)]})
    return out


def contar(alertas: list[dict]) -> dict:
    return {s: sum(1 for a in alertas if a["severidade"] == s) for s in SEVERIDADES}
