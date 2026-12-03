"""Checklist do primeiro boot (Fase 1b), determinístico, a partir do build.

Cada item é `{momento, texto, refs}`. Momentos, nesta ordem:
`antes_de_ligar`, `primeiro_boot`, `depois_de_ligar`.
Texto sem número elétrico sem fonte: a tensão só aparece (com a fonte) quando o build a traz verificada.
"""

from __future__ import annotations

from . import rules
from .i18n import tr

ANTES = "antes_de_ligar"
BOOT = "primeiro_boot"
DEPOIS = "depois_de_ligar"
MOMENTOS = (ANTES, BOOT, DEPOIS)
ROTULO_MOMENTO = rules._Traduzido({            # lido no idioma atual a cada acesso
    ANTES: "Antes de ligar o PC",
    BOOT: "No primeiro boot (dentro do BIOS)",
    DEPOIS: "Com o PC ligado",
})

TIPOS_LED = ("argb_3pin_5v", "rgb_4pin_12v")
STATUS_BIOS_A_CONFERIR = ("pendente", "conferir_no_primeiro_boot")


def _item(momento: str, texto: str, refs: list[str]) -> dict:
    return {"momento": momento, "texto": texto, "refs": list(refs)}


def _seta_argb(idx: rules.Indice) -> tuple[str, list[str]]:
    """Texto da seta ARGB e os ids de portas ARGB. Traz a tensão (com fonte) só se houver uma verificada."""
    portas = []
    tensao = None
    for c in sorted(idx.build["components"], key=lambda x: x["id"]):
        for p in sorted(c["portas"], key=lambda x: x["id"]):
            if p["tipo"] == "argb_3pin_5v":
                portas.append(rules.ref_txt((c["id"], p["id"])))
                if tensao is None and rules._verificado(p["tensao_v"]):
                    tensao = p["tensao_v"]
    seta = tr("a seta de {tensao}", tensao=rules.fmt_valor(tensao, "V")) if tensao is not None else tr("a seta de polaridade")
    return seta, portas


def gerar(build: dict) -> list[dict]:
    idx = rules.Indice(build)
    itens: list[dict] = []
    comps = sorted(build["components"], key=lambda x: x["id"])
    com_regra = {r["componente"] for r in build["bios_rules"]}

    # Antes de ligar: ARGB tem polaridade; ligar ao contrário queima.
    seta, portas_argb = _seta_argb(idx)
    if portas_argb:
        itens.append(
            _item(
                ANTES,
                tr("Em cada conector ARGB, confira {seta} impressa na placa e no plugue antes de ligar o PC. "
                   "Se a seta não bater, não ligue.", seta=seta),
                portas_argb,
            )
        )

    # Primeiro boot: versão do firmware.
    for c in comps:
        fw = c["firmware"]
        if c["tipo"] != "placa_mae" and c["id"] not in com_regra:
            continue
        if fw is None or fw["versao"] == rules.VERSAO_DESCONHECIDA:
            itens.append(
                _item(
                    BOOT,
                    tr("Veja a versão da BIOS de {peca} na tela inicial ou na aba principal do BIOS e anote.", peca=idx.nome_comp(c)),
                    [c["id"]],
                )
            )

    # Primeiro boot: regras de BIOS que faltam aplicar ou conferir.
    for r in sorted(build["bios_rules"], key=lambda x: x["id"]):
        if r["status"] not in STATUS_BIOS_A_CONFERIR:
            continue
        comp = idx.comp.get(r["componente"])
        onde = idx.nome_comp(comp) if comp else r["componente"]
        caminho = " > ".join(r["caminho_menu"])
        if r["status"] == "pendente":
            texto = tr("No BIOS de {onde}, abra {caminho} e ajuste '{config}' para '{valor}'.", onde=onde, caminho=caminho,
                       config=r["configuracao"], valor=r["valor"])
        else:
            texto = tr("No BIOS de {onde}, abra {caminho} e confira se '{config}' está em '{valor}'. Se não estiver, ajuste.",
                       onde=onde, caminho=caminho, config=r["configuracao"], valor=r["valor"])
        if r.get("motivo"):
            texto += tr(" Motivo: {motivo}", motivo=r["motivo"])
        itens.append(_item(BOOT, texto, [r["id"], r["componente"]]))

    # Primeiro boot: rotação dos fans (fixo).
    itens.append(
        _item(
            BOOT,
            tr("Entre no BIOS, abra o Hardware Monitor e confira se todos os fans e a bomba mostram rotação."),
            [],
        )
    )

    # Depois de ligar: testar cada LED e cada botão.
    for c in comps:
        if c["tipo"] == "botao":
            itens.append(_item(DEPOIS, tr("Aperte {peca} e confira se o efeito de LED muda.", peca=idx.nome_comp(c)), [c["id"]]))
        elif any(p["papel"] == "plugue" and p["tipo"] in TIPOS_LED for p in c["portas"]):
            itens.append(_item(DEPOIS, tr("Teste o LED de {peca}: confira se acende e muda de cor.", peca=idx.nome_comp(c)), [c["id"]]))
    return itens
