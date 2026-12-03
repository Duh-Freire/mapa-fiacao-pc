"""Relatório (Markdown e JSON) a partir de um build válido.

Regras do relatório (docs/DESIGN.md): aviso fixo no topo; todo número elétrico vem com a fonte ao lado;
carga indeterminada nunca é apresentada como boa. Nada aqui depende de data/hora: mesma entrada,
mesmos bytes.
"""

from __future__ import annotations

from . import normas, rules
from .i18n import tr
from .util import dumps_estavel, fmt_decimal

AVISO_FIXO = "Confira este mapa com os manuais antes de ligar o PC. Itens 'não verificado' não têm fonte."

SITUACAO = {
    "feito": "feito",
    "pendente": "pendente",
    "planejada": "a ligar na montagem",
    "intencionalmente_desconectado": "solto de propósito",
}
ROTULO_CONF = {"atende": "atende", "erro": "ERRO", "aviso": "atenção", "indeterminado": "não dá para saber"}
ESTADO_CARGA = {
    "erro": "ERRO: carga acima do limite",
    "aviso": "AVISO: carga acima de 80% do limite",
    "dentro": "carga dentro do limite (até 80%)",
}


def _cel(txt) -> str:
    return str(txt).replace("|", "\\|").replace("\n", " ").strip()


def portas_em_uso(build: dict) -> set:
    """Portas que recebem ou mandam ligação (feita, planejada ou pendente), mais as que precisam estar ocupadas."""
    uso = set()
    for cx in build["connections"]:
        if cx["status"] == "intencionalmente_desconectado":
            continue
        uso.add((cx["origem"]["componente"], cx["origem"]["porta"]))
        if cx["destino"] is not None:
            uso.add((cx["destino"]["componente"], cx["destino"]["porta"]))
    for c in build["components"]:
        for p in c["portas"]:
            if p.get("obrigatorio_ocupado") is True:
                uso.add((c["id"], p["id"]))
    return uso


def faz_falta(idx, c: dict, p: dict, campo: str) -> bool:
    """O valor não verificado faz falta? Não faz se o campo não se aplica à porta (normas.aplicavel) nem se é o limite
    de um encaixe no meio de uma cadeia: a carga dele é parte da carga da porta-raiz, que já mostra o que falta."""
    if p[campo]["status"] != "nao_verificado" or not normas.aplicavel(p, campo):
        return False
    return not (campo == "corrente_max_a" and rules.alimentada_pela_cadeia(idx, (c["id"], p["id"])))


def montar_dados(build: dict) -> dict:
    """Estrutura de dados do relatório (base tanto do Markdown quanto do JSON)."""
    alertas = rules.avaliar(build)
    idx = rules.Indice(build)
    ef = idx.build                     # com os valores fixados pela norma do conector
    cx_ids = {cx["id"] for cx in build["connections"]}

    conexoes = []
    for n, cx in enumerate(sorted(build["connections"], key=lambda x: x["id"]), 1):
        o = (cx["origem"]["componente"], cx["origem"]["porta"])
        d = None if cx["destino"] is None else (cx["destino"]["componente"], cx["destino"]["porta"])
        codigos = sorted({a["codigo"] for a in alertas if cx["id"] in a["refs"]})
        conexoes.append(
            {
                "n": n,
                "id": cx["id"],
                "cabo": cx["cabo"],
                "sai_de": idx.rotulo(o) if o in idx.porta else rules.ref_txt(o),
                "sai_de_ref": rules.ref_txt(o),
                "vai_para": None if d is None else (idx.rotulo(d) if d in idx.porta else rules.ref_txt(d)),
                "vai_para_ref": None if d is None else rules.ref_txt(d),
                "situacao": tr(SITUACAO[cx["status"]]),
                "status": cx["status"],
                "nota": cx.get("nota", ""),
                "alertas": codigos,
            }
        )

    livres = []
    for c in build["components"]:
        for p in c["portas"]:
            ref = (c["id"], p["id"])
            if p["papel"] in ("header", "passagem") and ref not in idx.por_destino:
                livres.append({"porta": rules.ref_txt(ref), "rotulo": idx.rotulo(ref), "papel": p["papel"]})
    livres.sort(key=lambda x: x["porta"])

    cadeias = []
    for ch in sorted(build["chains"], key=lambda x: x["id"]):
        s = (ch["saida"]["componente"], ch["saida"]["porta"])
        item = {
            "id": ch["id"],
            "saida": rules.ref_txt(s),
            "saida_rotulo": idx.rotulo(s) if s in idx.porta else rules.ref_txt(s),
            "ordem": list(ch["dispositivos"]),
            "ordem_rotulos": [idx.nome_comp(idx.comp[d]) if d in idx.comp else d for d in ch["dispositivos"]],
        }
        if s in idx.porta:
            carga = rules.calcular_carga(idx, s)
            estado = rules.classificar_carga(carga)
            item["estado"] = estado
            if estado == "indeterminada":
                item["carga"] = None
                item["faltam"] = [t for t, _ in carga.faltando]
                item["resumo"] = tr("indeterminada: faltam {lista}", lista=", ".join(t for t, _ in carga.faltando))
            else:
                item["carga"] = {
                    "total_a": fmt_decimal(carga.total),
                    "limite_a": fmt_decimal(carga.limite_dec),
                    "fontes": carga.fontes,
                }
                item["faltam"] = []
                item["resumo"] = tr("{total} A somados contra limite de {limite} A ({fontes}): {estado}",
                                    total=fmt_decimal(carga.total), limite=fmt_decimal(carga.limite_dec),
                                    fontes=rules._texto_fontes(carga.fontes), estado=tr(ESTADO_CARGA[estado]))
        cadeias.append(item)

    bios = []
    for r in sorted(build["bios_rules"], key=lambda x: x["id"]):
        comp = idx.comp.get(r["componente"])
        fw = comp["firmware"] if comp else None
        if fw is None:
            aplicavel = tr("indeterminado (componente sem versão de BIOS/firmware)")
        elif fw["versao"] in r["bios_versoes"]:
            aplicavel = tr("sim")
        else:
            aplicavel = tr("não (conferida em outra versão de BIOS)")
        bios.append(
            {
                "id": r["id"],
                "componente": r["componente"],
                "componente_rotulo": idx.nome_comp(comp) if comp else r["componente"],
                "versao_instalada": fw["versao"] if fw else None,
                "bios_versoes": list(r["bios_versoes"]),
                "aplicavel": aplicavel,
                "caminho_menu": list(r["caminho_menu"]),
                "configuracao": r["configuracao"],
                "valor": r["valor"],
                "motivo": r.get("motivo", ""),
                "status": r["status"],
                "fonte": r["fonte"],
            }
        )

    conferencias = rules.conferencias(build)
    nao_verificados = []
    total_nv = 0
    em_uso = portas_em_uso(ef)
    for c in ef["components"]:
        for p in c["portas"]:
            if (c["id"], p["id"]) not in em_uso:
                continue                   # porta livre: nada ligado, nada a conferir
            campos = [k for k in rules.CAMPOS_VALOR if faz_falta(idx, c, p, k)]
            if campos:
                total_nv += len(campos)
                nao_verificados.append(
                    {
                        "porta": f"{c['id']}.{p['id']}",
                        "rotulo": idx.rotulo((c["id"], p["id"])),
                        "campos": [rules.ROTULO_CAMPO[k] for k in campos],
                    }
                )
    nao_verificados.sort(key=lambda x: x["porta"])

    return {
        "aviso_fixo": tr(AVISO_FIXO),
        "build": dict(build["build"]),
        "resumo": {
            "erros": sum(1 for a in alertas if a["severidade"] == "ERRO"),
            "avisos": sum(1 for a in alertas if a["severidade"] == "AVISO"),
            "indeterminados": sum(1 for a in alertas if a["severidade"] == "INDETERMINADO"),
            "valores_nao_verificados": total_nv,
            "conferencias_ok": sum(1 for c in conferencias for i in c["itens"] if i["situacao"] == rules.ATENDE),
        },
        "dado_sintetico": any(s["tipo"] == "teste_sintetico" for s in build["sources"]),
        "conexoes": conexoes,
        "portas_livres": livres,
        "cadeias": cadeias,
        "alertas": alertas,
        "regras_bios": bios,
        "fontes": [dict(s) for s in sorted(ef["sources"], key=lambda x: x["id"])],
        "nao_verificados": nao_verificados,
        "conferencias": conferencias,
    }


def para_markdown(dados: dict) -> str:
    L: list[str] = []
    b = dados["build"]
    L.append(tr("# Relatório de fiação: {nome}", nome=b['nome']))
    L.append("")
    L.append(tr("Build `{id}`, data {data}.", id=b['id'], data=b['data']))
    if b.get("observacoes"):
        L.append("")
        L.append(tr("Observações: {obs}", obs=b['observacoes']))
    L.append("")
    L.append(f"> **{dados['aviso_fixo']}**")
    if dados["dado_sintetico"]:
        L.append("")
        L.append(tr("> **AVISO (DADO_SINTETICO): este build usa dados de teste sintético. Os números não são de "
                    "nenhum componente real; não use para ligar um PC.**"))
    r = dados["resumo"]
    L += ["", tr("## Resumo"), ""]
    L.append(f"- ERRO: {r['erros']}")
    L.append(f"- AVISO: {r['avisos']}")
    L.append(f"- INDETERMINADO: {r['indeterminados']}")
    L.append(tr("- Valores elétricos não verificados: {n}", n=r['valores_nao_verificados']))

    L += ["", tr("## Ligação ponto a ponto"), ""]
    L.append(tr("| # | Cabo | Sai de | Vai para | Situação | Nota |"))
    L.append("| --- | --- | --- | --- | --- | --- |")
    for c in dados["conexoes"]:
        nota = c["nota"]
        if c["alertas"]:
            extra = tr("Alertas: {lista}.", lista=", ".join(c["alertas"]))
            nota = f"{nota} {extra}".strip()
        vai = c["vai_para"] if c["vai_para"] is not None else tr("— (nada)")
        L.append(
            f"| {c['n']} | {_cel(c['cabo'])} | {_cel(c['sai_de'])} | {_cel(vai)} | {_cel(c['situacao'])} | {_cel(nota)} |"
        )

    L += ["", tr("Leitura da tabela: \"Sai de\" é o plugue ou a entrada (lado que consome); \"Vai para\" é a porta que fornece."), ""]
    L += [tr("### Portas livres"), ""]
    if dados["portas_livres"]:
        for p in dados["portas_livres"]:
            L.append(tr("- `{porta}` ({rotulo}): livre, sem ligação.", porta=p['porta'], rotulo=p['rotulo']))
    else:
        L.append(tr("Nenhuma porta livre."))

    L += ["", tr("## Cadeias"), ""]
    if not dados["cadeias"]:
        L.append(tr("Nenhuma cadeia."))
    for c in dados["cadeias"]:
        L.append(tr("- **{id}**: saída `{saida}` ({rotulo})", id=c['id'], saida=c['saida'], rotulo=c['saida_rotulo']))
        L.append(tr("  - Ordem: {lista}", lista=" → ".join(f"{rot} (`{i}`)" for i, rot in zip(c["ordem"], c["ordem_rotulos"]))))
        L.append(tr("  - Carga somada: {resumo}", resumo=c['resumo'] if 'resumo' in c else tr('saída não encontrada')))

    L += ["", tr("## O que foi conferido"), ""]
    if not dados["conferencias"]:
        L.append(tr("Nenhuma ligação para conferir."))
    for c in dados["conferencias"]:
        L.append(f"- **{c['cabo']}** ({c['de']} → {c['para']}): "
                 + "; ".join(f"{i['item']} {tr(ROTULO_CONF[i['situacao']])}: {i['texto']}" for i in c["itens"]))
    L += ["", tr("## Alertas"), ""]
    if not dados["alertas"]:
        L.append(tr("Nenhum alerta."))
    else:
        L.append(tr("| Severidade | Código | Mensagem | Refs |"))
        L.append("| --- | --- | --- | --- |")
        for a in dados["alertas"]:
            refs = ", ".join(f"`{x}`" for x in a["refs"])
            L.append(f"| {a['severidade']} | {a['codigo']} | {_cel(a['mensagem'])} | {_cel(refs)} |")

    L += ["", tr("## Regras de BIOS"), ""]
    if not dados["regras_bios"]:
        L.append(tr("Nenhuma regra de BIOS."))
    for g in dados["regras_bios"]:
        inst = g["versao_instalada"] or tr("não informada")
        fonte = g["fonte"] or tr("sem fonte")
        L.append(tr("- `{id}` ({comp}): {menu}, `{config}` = `{valor}`. Status: {status}.", id=g['id'],
                    comp=g['componente_rotulo'], menu=' > '.join(g['caminho_menu']), config=g['configuracao'],
                    valor=g['valor'], status=g['status']))
        L.append(tr("  - Versões de BIOS conferidas: {versoes}; instalada: {inst}; aplicável: {aplicavel}. Fonte: {fonte}.",
                    versoes=', '.join(g['bios_versoes']), inst=inst, aplicavel=g['aplicavel'], fonte=fonte))
        if g["motivo"]:
            L.append(tr("  - Motivo: {motivo}", motivo=g['motivo']))

    L += ["", tr("## Fontes e dados não verificados"), "", tr("### Fontes usadas"), ""]
    for s in dados["fontes"]:
        extra = []
        if s.get("url"):
            extra.append(f"URL {s['url']}")
        if s.get("pagina"):
            extra.append(tr("página {pagina}", pagina=s['pagina']))
        extra.append(tr("acesso em {data}", data=s['data_acesso']))
        L.append(tr("- Fonte `{id}` ({tipo}): {descricao} ({extra})", id=s['id'], tipo=s['tipo'], descricao=s['descricao'],
                    extra='; '.join(extra)))
    L += ["", tr("### Dados não verificados (sem fonte)"), ""]
    if not dados["nao_verificados"]:
        L.append(tr("Nenhum."))
    for n in dados["nao_verificados"]:
        L.append(f"- `{n['porta']}` ({n['rotulo']}): {', '.join(n['campos'])}")
    return "\n".join(L) + "\n"


def para_json(dados: dict) -> str:
    return dumps_estavel(dados)
