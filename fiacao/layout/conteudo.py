"""Textos do mapa gerados dos dados (nada escrito à mão por PC): chamadas da placa, tabela de ligação, passo a passo,
verificações, cuidados e o que conferir no primeiro boot. pt-BR simples. Todo número vem com a fonte ao lado.
"""
from __future__ import annotations

import re

from .. import rules
from ..i18n import tr
from ..util import fmt_decimal, para_decimal
from .modelo import ROTULO_TIPO, Cena, Item, citacao_fonte, fmt_mm, nome_curto, nome_maiusculo, rotulo_tipo, tr_dado

LIMITE_DETALHE = 135            # caracteres do detalhe de uma chamada (o resto fica só na tabela)
RE_FONTE = re.compile(r"\((?:fonte|source): ([a-z0-9][a-z0-9_.-]*)\)")      # pt-BR e inglês
LOCAL_PT = {"frente": "frente", "topo": "topo", "traseira": "traseira", "shroud": "shroud", "lateral": "painel lateral", "inferior": "piso"}
ONDE_PT = {"frente": "na frente", "topo": "no topo", "traseira": "na traseira", "shroud": "no shroud", "lateral": "no painel lateral", "inferior": "no piso"}
LOCAL_MASCULINO = ("topo", "shroud", "lateral", "inferior")      # "o topo", "o painel lateral", "o piso" (frente e traseira: "a")


# ---------------------------------------------------------------- fontes

def _local(local, padrao=None) -> str:
    """Nome da posição no gabinete no idioma atual (LOCAL_PT é o texto-fonte)."""
    v = LOCAL_PT.get(local, local if padrao is None else padrao)
    return tr(v) if v else v


def citacao(cena: Cena, fonte_id: str | None) -> str | None:
    """Como citar uma fonte num texto curto: 'manual p. 14', 'exemplo.com', 'padrão de mercado'."""
    return citacao_fonte(cena.fontes, fonte_id)


def com_citacoes(cena: Cena, texto: str) -> str:
    """Troca '(fonte: id)' por '(manual p. 14)', '(exemplo.com)' etc."""
    return RE_FONTE.sub(lambda m: f"({citacao(cena, m.group(1)) or m.group(1)})", texto)


def _com_cit(texto: str, cit: str | None) -> str:
    """'Texto.' + 'manual p. 14' -> 'Texto (manual p. 14).'"""
    if not cit:
        return texto
    base = texto.rstrip()
    ponto = base.endswith(".")
    return (base[:-1] if ponto else base) + f" ({cit})" + ("." if ponto else "")


def _fmt(v) -> str:
    return fmt_decimal(para_decimal(v))


def _primeira_frase(txt: str, maximo: int = 100) -> str:
    t = txt.strip()
    m = re.match(r"^(.+?[.!?])(\s|$)", t)
    f = m.group(1) if m else t
    return f if len(f) <= maximo else ""


# ---------------------------------------------------------------- portas

def _rot_porta(porta: dict) -> str:
    """'Motor (4 pinos)' -> 'motor'."""
    n = re.sub(r"\s*\([^)]*\)", "", tr_dado(porta["nome"])).strip()
    return n[:1].lower() + n[1:] if n[1:2].islower() else n


def _eletrico(cena: Cena, porta: dict) -> tuple[str, str | None]:
    """('ARGB de 3 pinos, 5 V, até 5 A', fonte citada) com os valores verificados da porta."""
    partes, fontes = [rotulo_tipo(porta["tipo"], "conector")], []
    t, c = porta["tensao_v"], porta["corrente_max_a"]
    if rules._verificado(t):
        partes.append(f"{_fmt(t['valor'])} V")
        fontes.append(t["fonte"])
    if rules._verificado(c):
        partes.append(tr("até {valor} A", valor=_fmt(c["valor"])))
        fontes.append(c["fonte"])
    cit = next((citacao(cena, f) for f in fontes if f), None)
    return ", ".join(partes), cit


def _regra_bios_da_porta(cena: Cena, ref: tuple):
    comp = cena.comps[ref[0]]
    nome = cena.portas[ref]["nome"].upper()
    for r in sorted(cena.build["bios_rules"], key=lambda x: x["id"]):
        if r["componente"] != comp["id"]:
            continue
        if any(nome in x.upper() for x in r["caminho_menu"]) or nome in r["configuracao"].upper():
            return r
    return None


def _detalhe(cena: Cena, ref: tuple, extras: list[str] = (), antes: list[str] = ()) -> str:
    porta = cena.portas[ref]
    partes = list(antes)
    tem_valor = rules._verificado(porta["tensao_v"]) or rules._verificado(porta["corrente_max_a"])
    if tem_valor or porta["tipo"] in ("fan_4pin_pwm", "fan_3pin_dc", "argb_3pin_5v", "rgb_4pin_12v"):
        txt, cit = _eletrico(cena, porta)
        partes.append(_com_cit(txt + ".", cit))
    g = porta.get("guia")
    if g:
        partes.append(_com_cit(tr_dado(g["texto"]), citacao(cena, g.get("fonte"))))
    r = _regra_bios_da_porta(cena, ref)
    if r:
        prefixo = tr("No BIOS") if r["status"] == "aplicado" else tr("No primeiro boot, no BIOS")
        partes.append(_com_cit(f"{prefixo}: {' › '.join(r['caminho_menu'])} = {r['valor']}.", citacao(cena, r.get("fonte"))))
    partes += [x for x in extras if x]
    out = []
    for p in partes:
        if len(" ".join(out + [p])) > LIMITE_DETALHE and out:
            break
        out.append(p)
    return " ".join(out)


def _rotulo_cabo(cena: Cena, it: Item) -> str:
    """Nome do cabo de energia no passo a passo. Plugue CPU 4+4 numa placa com CPU de 4 pinos: entra só uma metade."""
    if it.tipo_porta == "eps_cpu_8pin" and it.destino and (cena.portas.get(it.destino) or {}).get("tipo") == "atx12v_4pin":
        return tr("CPU 4+4 só com uma metade")
    return rotulo_tipo(it.tipo_porta, it.cabo)


def _origem_txt(cena: Cena, it: Item) -> str:
    if it.cadeia is not None:
        return " → ".join(nome_curto(cena.comps[d]) for d in it.cadeia["dispositivos"] if d in cena.comps)
    cx = it.conexoes[0]
    cid, pid = cx["origem"]["componente"], cx["origem"]["porta"]
    comp = cena.comps[cid]
    usadas = {c["origem"]["porta"] for c in cena.build["connections"] if c["origem"]["componente"] == cid}
    if len(usadas) > 1 and (cid, pid) in cena.portas:
        return f"{nome_curto(comp)} ({_rot_porta(cena.portas[(cid, pid)])})"
    return nome_curto(comp)


def chamadas(cena: Cena) -> list[dict]:
    """Uma chamada por conector da placa que o desenho usa: ligações, porta livre útil, porta de risco e slot da placa de vídeo."""
    out, nomes = [], set()
    placa = cena.placa
    if placa is None:
        return out

    def add(n, id_, ref, cls, titulo, detalhe):
        nome = cena.portas[ref]["nome"]
        if nome in nomes:
            nome = f"{nome} ({ref[0]})"
        nomes.add(nome)
        out.append({"n": n, "id": re.sub(r"[^A-Za-z0-9_.-]", "-", id_), "ref": ref, "nome": nome, "cls": cls, "titulo": titulo, "detalhe": detalhe})

    for it in cena.itens:
        if it.tipo == "cabo" and it.alvo_placa is not None:
            ref = it.alvo_placa
            porta = cena.portas[ref]
            extras = [_primeira_frase(cx["nota"]) for cx in it.conexoes[:1] if cx.get("nota")]
            add(it.n, it.id, ref, it.classe, f"{tr_dado(porta['nome'])} ← {_origem_txt(cena, it)}", _detalhe(cena, ref, extras))
        elif it.tipo == "livre":
            ref = it.alvo_placa
            porta = cena.portas[ref]
            add(it.n, it.id, ref, "free", tr("{nome} livre", nome=porta["nome"]),
                _detalhe(cena, ref, antes=[tr("Porta de teste: ligue uma peça sozinha aqui para saber se o LED dela funciona.")]))
    for ref in cena.perigos:
        porta = cena.portas[ref]
        t = porta["tensao_v"]
        titulo_risco = f"{porta['nome']}: {_fmt(t['valor'])} V" if rules._verificado(t) else tr("{nome}: não ligue ARGB", nome=porta["nome"])
        cit = citacao(cena, t.get("fonte")) if rules._verificado(t) else None
        add("!", "risco." + ref[1], ref, "danger", titulo_risco,
            _com_cit(tr("{rotulo}. Plugue ARGB de 3 pinos aqui queima os LEDs.", rotulo=rotulo_tipo(porta["tipo"], "conector")), cit))
    for enc in cena.encaixes:
        ref = enc.slot
        if ref[0] != placa["id"]:
            continue
        gpu = cena.comps[enc.comp]
        n = next((it.n for it in cena.itens if it.destino and it.destino[0] == gpu["id"] and it.tipo == "cabo"), "•")
        pins = [p for p in gpu["portas"] if p["tipo"] in ("pcie_8pin", "pcie_6pin")]
        extras = []
        if pins:
            n6 = sum(1 for p in pins if p["tipo"] == "pcie_6pin")
            de = tr("de 6 pinos") if n6 == len(pins) else tr("de 8 pinos") if not n6 else tr("de 8 e 6 pinos")
            extras.append(tr("{n} conectores {de}.", n=len(pins), de=de) if len(pins) > 1 else tr("{n} conector {de}.", n=len(pins), de=de))
            g = pins[0].get("guia")
            if g:
                extras.append(_com_cit(tr_dado(g["texto"]), citacao(cena, g.get("fonte"))))
        add(n, "enc." + gpu["id"], ref, "pwr", f"{tr_dado(cena.portas[ref]['nome'])} ← {nome_curto(gpu)}", _detalhe(cena, ref, extras))
    # ordem estável: pelo número (ligações), depois risco
    out.sort(key=lambda c: (0 if isinstance(c["n"], int) else 1, c["n"] if isinstance(c["n"], int) else 0, c["id"]))
    return out


# ---------------------------------------------------------------- tabelas

def linhas_tabela(cena: Cena) -> list[tuple]:
    """(n, classe, cabo, de, para) de cada item numerado, na ordem do número."""
    return [(it.n, it.classe, it.cabo, it.de, it.para) for it in cena.itens if it.tipo in ("cabo", "livre")]


def linhas_camada(cena: Cena, camada: str) -> list[tuple]:
    return [(it.n, it.classe, it.cabo, it.de, it.para) for it in cena.itens if it.tipo in ("cabo", "livre") and camada in it.camadas]


def verificacoes_tabela(cena: Cena) -> list[dict]:
    """Linhas da tabela de compatibilidade (item, exigência, medida, situação), com as fontes citadas."""
    rot = {"atende": tr("Atende"), "erro": tr("ERRO"), "aviso": tr("Atenção"), "indeterminado": tr("Não dá para saber")}
    out = []
    for v in rules.verificacoes(cena.build):
        out.append({"codigo": v["codigo"], "titulo": v["titulo"], "exigencia": com_citacoes(cena, v["exigencia"]),
                    "medida": com_citacoes(cena, v["medida"]), "resultado": v["resultado"], "situacao": v["situacao"],
                    "rotulo": rot[v["situacao"]]})
    return out


# ---------------------------------------------------------------- passo a passo

def _opcao_letra(cena: Cena) -> str:
    rad = cena.decisao
    if not rad:
        return ""
    op = next((o for o in rad.get("opcoes_avaliadas", []) if o["montagem"] == rad["montagem"]), None)
    m = re.match(r"^([A-Za-z0-9]+)\.", (op or {}).get("titulo", ""))
    return tr(" (opção {letra})", letra=m.group(1)) if m else ""


def _lista_humana(itens: list[str]) -> str:
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + tr(" e ") + itens[-1]


def passos(cena: Cena) -> list[str]:
    """Passo a passo em ordem fixa por categoria, com os números das ligações do build."""
    out: list[str] = []
    gab, placa = cena.gab, cena.placa
    nome_gab = nome_curto(gab) if gab else tr("gabinete")
    por = lambda classe: [it for it in cena.itens if it.tipo == "cabo" and it.classe == classe]  # noqa: E731
    if placa is not None:
        out.append(tr("Fora do gabinete: processador, memórias e SSD M.2 na {placa}.", placa=nome_curto(placa)))
    # fans de fábrica que saem do lugar
    retirados: dict = {}
    for f in cena.fans:
        if f.retirado:
            retirados.setdefault((f.mid, f.local, f.tamanho), []).append(f)
    for (mid, local, tam), lista in sorted(retirados.items(), key=lambda t: t[0][0]):
        shroud = next((m for m in cena.mont_gab.values() if m["local"] == "shroud" and (tam is None or tam in [float(x) for x in m.get("tamanhos_fan", [])])), None)
        t = tr(" de {tam} mm", tam=f"{tam:g}") if tam else ""
        guarda = tr(" Guarde-os ou instale no shroud.") if shroud else tr(" Guarde-os.")
        out.append(tr("Retire os {n} fans{t} do {local} do {gabinete}{opcao}.{guarda}", n=len(lista), t=t, local=_local(local),
                      gabinete=nome_gab, opcao=_opcao_letra(cena), guarda=guarda))
    if placa is not None and gab is not None:
        out.append(tr("Prenda a {placa} no {gabinete}.", placa=nome_curto(placa), gabinete=nome_gab))
    rad = cena.decisao
    fans_rad = [f for f in cena.fans if f.no_radiador and not f.retirado]
    if rad and fans_rad:
        onde = ONDE_PT.get(cena.mont_gab[rad["montagem"]]["local"], "")
        onde = tr(onde) if onde else onde
        sentidos = {f.sentido for f in fans_rad}
        sopro = tr(" soprando para fora") if sentidos == {"saida"} else tr(" soprando para dentro") if sentidos == {"entrada"} else ""
        out.append(tr("Instale o radiador {onde} com {fans}{sopro} (a seta na lateral do fan mostra o sentido do ar).",
                      onde=onde, fans=_lista_humana([f.rotulo for f in fans_rad]), sopro=sopro))
    if cena.bombas and cena.placa is not None:
        dest = ""
        if rad:
            loc = cena.mont_gab[rad["montagem"]]["local"]
            dest = (tr(" Mangueiras para o {local}, sem dobras.", local=_local(loc, "")) if loc in LOCAL_MASCULINO
                    else tr(" Mangueiras para a {local}, sem dobras.", local=_local(loc, "")))
        out.append(tr("{bomba} sobre o processador, com pasta térmica.{dest}", bomba=nome_maiusculo(cena.bombas[0]), dest=dest))
    elif cena.coolers and cena.placa is not None:
        out.append(tr("{cooler} sobre o processador, com pasta térmica; o fan do cooler sopra para a traseira (a seta na "
                      "lateral do fan mostra o sentido do ar).", cooler=nome_maiusculo(cena.coolers[0])))
    # fonte e cabos de energia
    psu_itens = [it for it in cena.itens if it.tipo == "cabo" and it.classe == "pwr"]
    if cena.psus:
        psu = cena.psus[0]
        shroud = any(m["local"] == "shroud" for m in cena.mont_gab.values())
        cabos = [f"{_rotulo_cabo(cena, it)} ({it.n})" for it in psu_itens]
        camara = cena.arquitetura == "camara_dupla"
        extra = (tr(" Os cabos {cabos} saem por trás da bandeja, pelas aberturas dela.", cabos=_lista_humana(cabos)) if camara else
                 tr(" Passe por trás da bandeja os cabos {cabos}.", cabos=_lista_humana(cabos))) if cabos else ""
        onde = tr("no shroud") if shroud else tr("atrás da bandeja da placa-mãe") if camara else tr("no gabinete")
        out.append(tr("{fonte} {onde}.{extra}", fonte=nome_maiusculo(psu), onde=onde, extra=extra))
    na_placa = [it for it in psu_itens if it.alvo_placa is not None]
    if na_placa:
        ligar = _lista_humana([f"{_rotulo_cabo(cena, it)} ({it.n})" for it in na_placa])
        gpu_solto = tr(" Deixe o PCIe solto até instalar a placa de vídeo.") if any(it.destino and it.destino[0] in {g["id"] for g in cena.gpus} for it in psu_itens) else ""
        out.append(tr("Ligue o {cabos}.{gpu}", cabos=ligar, gpu=gpu_solto))
    painel = [it for it in por("fp") if it.origem == (gab or {}).get("id")]
    if painel:
        out.append(tr("Painel frontal: ") + _lista_humana([f"{cena.portas[it.destino]['nome']} ({it.n})" for it in painel if it.destino in cena.portas]) + ".")
    motores = [it for it in cena.itens if it.tipo == "cabo" and it.classe in ("pwm", "dc") and it.alvo_placa is not None]
    if motores:
        out.append(tr("Motores: ") + _lista_humana([tr("{peca} no {porta} ({n})", peca=nome_curto(cena.comps[it.origem]), porta=cena.portas[it.destino]["nome"], n=it.n) for it in motores]) + ".")
    for it in cena.itens:
        if it.tipo == "cabo" and it.classe in ("argb", "rgb") and it.destino in cena.portas:
            if it.cadeia is not None:
                devs = [nome_curto(cena.comps[d]) for d in it.cadeia["dispositivos"] if d in cena.comps]
                partes = ([tr("{peca} no {porta} ({n})", peca=devs[0], porta=cena.portas[it.destino]["nome"], n=it.n)]
                          + [tr("{peca} na passagem do {anterior}", peca=devs[i], anterior=devs[i - 1]) for i in range(1, len(devs))])
                p0 = cena.portas[(it.conexoes[0]["origem"]["componente"], it.conexoes[0]["origem"]["porta"])]
                seta = (_com_cit(tr(" Confira a seta de {v} V.", v=_fmt(p0["tensao_v"]["valor"])), citacao(cena, p0["tensao_v"]["fonte"]))
                        if rules._verificado(p0["tensao_v"]) else tr(" Confira a seta de polaridade."))
                out.append(tr("{tipo}: {partes}. Isole a ponta que sobrar.{seta}", tipo="ARGB" if it.classe == "argb" else "RGB",
                              partes=", ".join(partes), seta=seta))
            else:
                out.append(tr("{tipo}: {origem} no {porta} ({n}).", tipo="ARGB" if it.classe == "argb" else "RGB",
                              origem=_origem_txt(cena, it), porta=tr_dado(cena.portas[it.destino]["nome"]), n=it.n))
    for it in por("molex"):
        out.append(tr("{cabo} ({n}): ligue no {para} ({peca}).", cabo=it.cabo, n=it.n, para=it.para, peca=nome_curto(cena.comps[it.destino[0]])))
    for gpu in cena.gpus:
        enc = next((e for e in cena.encaixes if e.comp == gpu["id"]), None)
        cabos = [it for it in psu_itens if it.destino and it.destino[0] == gpu["id"]]
        slot = tr(" no {slot}", slot=cena.portas[enc.slot]["nome"]) if enc else ""
        cab = tr(" e o cabo PCIe 6+2 no conector de 8 pinos dela ({ns})", ns=", ".join(str(it.n) for it in cabos)) if cabos else ""
        out.append(f"{nome_maiusculo(gpu)}{slot}{cab}.")
    boot = []
    if placa is not None and (placa["firmware"] is None or placa["firmware"]["versao"] == rules.VERSAO_DESCONHECIDA):
        boot.append(tr("versão da BIOS"))
    for r in sorted(cena.build["bios_rules"], key=lambda x: x["id"]):
        if r["status"] != "aplicado":
            boot.append(tr("{item} em {valor}", item=r["caminho_menu"][-2] if len(r["caminho_menu"]) > 1 else r["configuracao"], valor=r["valor"]))
    boot.append(tr("rotação dos fans"))
    out.append(tr("Antes de ligar: confira cada número deste mapa. No primeiro boot, siga o checklist ({itens}).", itens=", ".join(boot)))
    return out


# ---------------------------------------------------------------- notas das folhas

def notas(cena: Cena, camada: str) -> list[tuple[str, list[str]]]:
    """Blocos (título, itens) para o rodapé de cada folha da vista lateral."""
    blocos: list[tuple[str, list[str]]] = []
    if camada == "energia":
        itens = []
        for v in rules.verificacoes(cena.build):
            itens.append(com_citacoes(cena, v["frase"]))
        for (mid, local, tam), lista in sorted(_retirados(cena).items(), key=lambda t: t[0][0]):
            m = next((m for m in cena.mont_gab.values() if m["local"] == "shroud" and (tam is None or tam in [float(x) for x in m.get("tamanhos_fan", [])])), None)
            if m:
                itens.append(tr("Os {n} fans{t} que saem do {local} podem ir no shroud (aceita {q} × {tam} mm) ou ficar guardados.",
                                n=len(lista), t=tr(" de {tam} mm", tam=f"{tam:g}") if tam else "", local=_local(local),
                                q=m.get("quantidade", "?"), tam=f"{tam:g}") if tam and m.get("quantidade") else
                             tr("Os {n} fans que saem do {local} podem ficar guardados.", n=len(lista), local=_local(local)))
        if itens:
            blocos.append((tr("Verificações"), itens))
        boot = []
        if cena.placa is not None and (cena.placa["firmware"] is None or cena.placa["firmware"]["versao"] == rules.VERSAO_DESCONHECIDA):
            boot.append(tr("Anote a versão da BIOS (tela inicial)."))
        for r in sorted(cena.build["bios_rules"], key=lambda x: x["id"]):
            if r["status"] == "aplicado":
                continue
            t = _com_cit(f"{' › '.join(r['caminho_menu'])} = {r['valor']}.", citacao(cena, r.get("fonte")))
            if r.get("motivo") and len(r["motivo"]) <= 60:
                t += f" {r['motivo']}"
            boot.append(t)
        nomes = [nome_curto(cena.comps[it.origem]) for it in cena.itens if it.tipo == "cabo" and it.classe in ("pwm", "dc") and it.alvo_placa is not None]
        if nomes:
            boot.append(tr("Hardware Monitor: confira a rotação de {nomes}.", nomes=_lista_humana(nomes)))
        if boot:
            blocos.append((tr("No primeiro boot"), boot))
    else:
        itens = []
        placa = cena.placa
        if placa is not None:
            argb = [p for p in placa["portas"] if p["tipo"] == "argb_3pin_5v" and p["papel"] == "header"]
            rgb = [p for p in placa["portas"] if p["tipo"] == "rgb_4pin_12v" and p["papel"] == "header"]
            if argb:
                t5 = argb[0]["tensao_v"]
                v5 = tr(" é {v} V", v=_fmt(t5["valor"])) if rules._verificado(t5) else ""
                txt = tr("ARGB de 3 pinos{v5}: só em {portas}.", v5=v5, portas=_lista_humana([p["nome"] for p in argb]).replace(tr(" e "), tr(" ou ")))
                if rgb:
                    t12 = rgb[0]["tensao_v"]
                    v12 = tr(" são {v} V", v=_fmt(t12["valor"])) if rules._verificado(t12) else tr(" são RGB de 4 pinos")
                    txt += tr(" {portas}{v12} e queimam os LEDs ARGB.", portas=_lista_humana([p["nome"] for p in rgb]), v12=v12)
                itens.append(_com_cit(txt, citacao(cena, t5.get("fonte")) if rules._verificado(t5) else None))
                g = argb[0].get("guia")
                if g:
                    itens.append(_com_cit(tr_dado(g["texto"]), citacao(cena, g.get("fonte"))))
        for ch in sorted(cena.build["chains"], key=lambda x: x["id"]):
            ultimo = cena.comps.get(ch["dispositivos"][-1]) if ch["dispositivos"] else None
            s = (ch["saida"]["componente"], ch["saida"]["porta"])
            if ultimo is None or s not in cena.portas:
                continue
            tipo = cena.portas[s]["tipo"]
            if any(p["papel"] == "passagem" and p["tipo"] == tipo and (ultimo["id"], p["id"]) not in cena.idx.por_destino for p in ultimo["portas"]):
                itens.append(tr("Na cadeia {cadeia}, a ponta que sobra no fim tem pinos expostos: isole com fita.",
                                cadeia=" → ".join(nome_curto(cena.comps[d]) for d in ch["dispositivos"])))
        for it in cena.itens:
            if it.tipo == "livre":
                itens.append(tr("{porta} fica livre para testar uma peça sozinha.", porta=cena.portas[it.destino]["nome"]))
        for it in cena.itens:
            if it.tipo == "cabo" and it.classe == "molex" and any(c.get("nota") for c in it.conexoes):
                comp = cena.comps[it.origem]
                itens.append(f"{nome_maiusculo(comp)}: {it.conexoes[0]['nota']}")
        painel = [it for it in cena.itens if it.tipo == "cabo" and it.classe == "fp" and it.origem == (cena.gab or {}).get("id") and it.destino in cena.portas]
        if painel:
            polar = [it for it in painel if cena.portas[it.destino]["chaveado"] is False]
            fixos = [it for it in painel if cena.portas[it.destino]["chaveado"] is True]
            txt = tr("Painel frontal: ")
            if polar:
                g = cena.portas[polar[0].destino].get("guia")
                txt += _com_cit(tr("{porta} tem polaridade", porta=cena.portas[polar[0].destino]["nome"]), citacao(cena, (g or {}).get("fonte"))) + "; "
            txt += (tr("{portas} só encaixam de um jeito.", portas=_lista_humana([cena.portas[it.destino]["nome"] for it in fixos])) if fixos
                    else tr("confira o encaixe de cada cabo."))
            itens.append(txt)
        if itens:
            blocos.append((tr("Cuidados"), itens))
    return blocos


def _retirados(cena: Cena) -> dict:
    out: dict = {}
    for f in cena.fans:
        if f.retirado:
            out.setdefault((f.mid, f.local, f.tamanho), []).append(f)
    return out
