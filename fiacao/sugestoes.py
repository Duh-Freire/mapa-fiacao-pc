"""Sugestões de melhoria (Fase 1b): ideias geradas por regra fixa, separadas dos alertas.

Cada sugestão é `{codigo, texto, refs, motivo}`. Não são erros nem avisos: o build funciona sem elas.
Tudo aqui é determinístico (tabelas e comparações explícitas) e o texto nunca traz número elétrico
(sem fonte): só nomes de peças e portas vindos do próprio build.

Códigos, na ordem em que saem:
- DIVIDIR_CADEIA: cadeia com 3 ou mais dispositivos e porta livre do mesmo tipo no mesmo componente da saída.
- PORTA_DE_TESTE: header ARGB livre.
- BOMBA_HEADER: bomba num header sem "PUMP" no nome (troca por um PUMP livre ou modo PWM no BIOS).
- ENVIAR_MANUAIS: correntes não verificadas que impedem fechar a conta de sobrecarga.
"""

from __future__ import annotations

from . import normas, rules
from .i18n import tr, tr_dado

ORDEM_CODIGOS = ("DIVIDIR_CADEIA", "PORTA_DE_TESTE", "BOMBA_HEADER", "ENVIAR_MANUAIS")

CADEIA_MINIMA = 3  # dispositivos em série a partir dos quais vale dividir
TIPO_ARGB = "argb_3pin_5v"
MARCA_PUMP = "PUMP"


def _sugestao(codigo: str, texto: str, refs: list[str], motivo: str) -> dict:
    return {"codigo": codigo, "texto": texto, "refs": list(refs), "motivo": motivo}


def _livre(idx: rules.Indice, comp: dict, porta: dict) -> bool:
    return (comp["id"], porta["id"]) not in idx.por_destino


def _lista_humana(nomes: list[str]) -> str:
    if len(nomes) <= 1:
        return "".join(nomes)
    return ", ".join(nomes[:-1]) + " " + tr("e") + " " + nomes[-1]


def _dividir_cadeia(idx: rules.Indice, out: list) -> None:
    for ch in sorted(idx.build["chains"], key=lambda x: x["id"]):
        if len(ch["dispositivos"]) < CADEIA_MINIMA:
            continue
        s = (ch["saida"]["componente"], ch["saida"]["porta"])
        if s not in idx.porta:
            continue
        comp, saida = idx.porta[s]
        livres = [
            p
            for p in sorted(comp["portas"], key=lambda x: x["id"])
            if p["papel"] == "header" and p["tipo"] == saida["tipo"] and p["id"] != saida["id"] and _livre(idx, comp, p)
        ]
        if not livres:
            continue
        nomes = [idx.nome_comp(idx.comp[d]) if d in idx.comp else d for d in ch["dispositivos"]]
        livres_txt = _lista_humana([tr_dado(p["nome"]) for p in livres])
        out.append(
            _sugestao(
                "DIVIDIR_CADEIA",
                tr("A cadeia '{cadeia}' liga em série {nomes} na porta {saida} de {peca}, e há porta livre do mesmo tipo "
                   "({livres}). Mova um dos dispositivos para {alvo} e divida a carga.", cadeia=ch["id"], nomes=_lista_humana(nomes),
                   saida=tr_dado(saida["nome"]), peca=idx.nome_comp(comp), livres=livres_txt, alvo=tr_dado(livres[0]["nome"])),
                [ch["id"], rules.ref_txt(s)] + [rules.ref_txt((comp["id"], p["id"])) for p in livres],
                tr("Regra DIVIDIR_CADEIA: cadeia com {n} ou mais dispositivos e porta livre do mesmo tipo no mesmo componente "
                   "da saída.", n=CADEIA_MINIMA),
            )
        )


def _porta_de_teste(idx: rules.Indice, out: list) -> None:
    for comp in sorted(idx.build["components"], key=lambda x: x["id"]):
        for p in sorted(comp["portas"], key=lambda x: x["id"]):
            if p["papel"] == "header" and p["tipo"] == TIPO_ARGB and _livre(idx, comp, p):
                ref = (comp["id"], p["id"])
                out.append(
                    _sugestao(
                        "PORTA_DE_TESTE",
                        tr("{porta} está livre: use como porta de teste de uma peça sozinha (ligue uma peça de cada vez nela "
                           "para saber se o LED dela funciona).", porta=idx.rotulo(ref)),
                        [rules.ref_txt(ref)],
                        tr("Regra PORTA_DE_TESTE: header ARGB sem ligação."),
                    )
                )


def _tem_regra_de_bios(build: dict, comp_id: str, header: dict) -> bool:
    """Existe BiosRule do componente que cita o nome do header no caminho do menu ou na configuração?"""
    nome = header["nome"].upper()
    for r in build["bios_rules"]:
        if r["componente"] != comp_id:
            continue
        textos = [x.upper() for x in r["caminho_menu"]] + [r["configuracao"].upper()]
        if any(nome in t for t in textos):
            return True
    return False


def _bomba_header(idx: rules.Indice, out: list) -> None:
    for cx in sorted(idx.build["connections"], key=lambda x: x["id"]):
        if cx["destino"] is None:
            continue
        o = (cx["origem"]["componente"], cx["origem"]["porta"])
        d = (cx["destino"]["componente"], cx["destino"]["porta"])
        if o not in idx.porta or d not in idx.porta:
            continue
        bomba, _ = idx.porta[o]
        placa, header = idx.porta[d]
        if bomba["tipo"] != "bomba" or header["papel"] != "header" or not header["tipo"].startswith("fan_"):
            continue
        if MARCA_PUMP in header["nome"].upper():
            continue
        pumps_livres = [
            p
            for p in sorted(placa["portas"], key=lambda x: x["id"])
            if p["papel"] == "header" and p["tipo"].startswith("fan_") and MARCA_PUMP in p["nome"].upper() and _livre(idx, placa, p)
        ]
        refs = [cx["id"], bomba["id"], rules.ref_txt(d)]
        if pumps_livres:
            alvo = pumps_livres[0]
            out.append(
                _sugestao(
                    "BOMBA_HEADER",
                    tr("{bomba} está em {porta}, que não é um header de bomba. {alvo} está livre na mesma placa e o nome indica "
                       "header de bomba: troque a ligação para ele.", bomba=idx.nome_comp(bomba), porta=idx.rotulo(d),
                       alvo=tr_dado(alvo["nome"])),
                    refs + [rules.ref_txt((placa["id"], alvo["id"]))],
                    tr("Regra BOMBA_HEADER: bomba em header sem PUMP no nome e header com PUMP livre na mesma placa."),
                )
            )
        elif not _tem_regra_de_bios(idx.build, placa["id"], header):
            out.append(
                _sugestao(
                    "BOMBA_HEADER",
                    tr("{bomba} está em {porta}, que não é um header de bomba, e a placa não tem header PUMP livre. No BIOS, "
                       "coloque {header} em modo PWM com velocidade fixa em 100%, para a bomba não seguir a curva de temperatura "
                       "dos fans.", bomba=idx.nome_comp(bomba), porta=idx.rotulo(d), header=tr_dado(header["nome"])),
                    refs,
                    tr("Regra BOMBA_HEADER: bomba em header sem PUMP no nome, sem header PUMP livre e sem regra de BIOS para esse header."),
                )
            )


def _enviar_manuais(idx: rules.Indice, out: list) -> None:
    precisam: dict[tuple[str, str], dict] = {}  # (marca, modelo) -> {"itens": set, "ids": set}

    def pedir(comp: dict, item: str) -> None:
        e = precisam.setdefault((comp["marca"], comp["modelo"]), {"itens": set(), "ids": set()})
        e["itens"].add(item)
        e["ids"].add(comp["id"])

    for ref in sorted(idx.por_destino):
        comp, porta = idx.porta[ref]
        if not rules.carga_conferivel(porta) or normas.carga_por_norma(porta["tipo"]):
            continue
        carga = rules.calcular_carga(idx, ref)
        if rules.classificar_carga(carga) != "indeterminada":
            continue
        if not rules._verificado(carga.limite):
            pedir(comp, tr("limite de corrente das portas"))
        for o, v in carga.parcelas:
            if not rules._verificado(v):
                pedir(idx.porta[o][0], tr("consumo"))
    if not precisam:
        return
    partes = [
        f"{marca} {modelo} ({(' ' + tr('e') + ' ').join(sorted(e['itens']))})" for (marca, modelo), e in sorted(precisam.items())
    ]
    ids = sorted({i for e in precisam.values() for i in e["ids"]})
    out.append(
        _sugestao(
            "ENVIAR_MANUAIS",
            tr("Para fechar a conta de sobrecarga falta a corrente de: {partes}. Envie o manual de cada uma dessas peças (ou a "
               "página do fabricante) para o programa conferir.", partes="; ".join(partes)),
            ids,
            tr("Regra ENVIAR_MANUAIS: há corrente não verificada em portas que recebem ligação, então a sobrecarga não pode "
               "ser calculada."),
        )
    )


def gerar(build: dict) -> list[dict]:
    """Sugestões em ordem estável (código na ordem de ORDEM_CODIGOS, depois pelos ids de cada regra)."""
    idx = rules.Indice(build)
    out: list[dict] = []
    _dividir_cadeia(idx, out)
    _porta_de_teste(idx, out)
    _bomba_header(idx, out)
    _enviar_manuais(idx, out)
    ordem = {c: i for i, c in enumerate(ORDEM_CODIGOS)}
    out.sort(key=lambda s: (ordem[s["codigo"]], s["refs"], s["texto"]))
    return out
