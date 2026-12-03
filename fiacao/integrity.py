"""Regras de integridade I1 a I13 (docs/DESIGN.md, docs/FLUXO_COLETA.md e docs/INTEGRACAO_LAYOUT.md).

Assume que o build já passou na validação estrutural do schema. Cada problema traz a regra,
o caminho JSON e uma mensagem em português. Problema de integridade = entrada inválida (código 2).
"""

from __future__ import annotations

from typing import NamedTuple

from .i18n import portugues, tr

CAMPOS_VALOR = ("tensao_v", "corrente_max_a", "consumo_a")


class Problema(NamedTuple):
    regra: str
    caminho: str
    mensagem: str

    def __str__(self) -> str:
        return f"[{self.regra}] {self.caminho}: {self.mensagem}"


def _indices(build: dict):
    comps: dict[str, tuple[int, dict]] = {}
    for i, c in enumerate(build["components"]):
        comps.setdefault(c["id"], (i, c))
    portas: dict[tuple[str, str], tuple[int, int, dict, dict]] = {}
    for i, c in enumerate(build["components"]):
        for j, p in enumerate(c["portas"]):
            portas.setdefault((c["id"], p["id"]), (i, j, c, p))
    return comps, portas


def _i1_ids_unicos(build: dict, probs: list[Problema]) -> None:
    def checar(lista, base, rotulo):
        vistos: dict[str, int] = {}
        for i, item in enumerate(lista):
            ident = item["id"]
            if ident in vistos:
                probs.append(
                    Problema(
                        "I1",
                        f"{base}[{i}].id",
                        tr("id duplicado em {rotulo}: '{ident}' (já usado em {base}[{p1}].id)", rotulo=rotulo, ident=ident, base=base, p1=vistos[ident]),
                    )
                )
            else:
                vistos[ident] = i

    checar(build["components"], "$.components", tr("componentes"))
    for i, c in enumerate(build["components"]):
        checar(c["portas"], f"$.components[{i}].portas", tr("portas do componente '{id}'", id=c['id']))
    checar(build["connections"], "$.connections", tr("conexões"))
    checar(build["chains"], "$.chains", tr("cadeias"))
    checar(build["bios_rules"], "$.bios_rules", tr("regras de BIOS"))
    checar(build["sources"], "$.sources", "fontes" if portugues() else "sources")


def _resolve_ref(ref: dict, caminho: str, comps, portas, probs: list[Problema]):
    """Confere uma PortRef (I2). Devolve (componente, porta) ou None."""
    cid, pid = ref["componente"], ref["porta"]
    if cid not in comps:
        probs.append(Problema("I2", f"{caminho}.componente", tr("componente '{cid}' não existe", cid=cid)))
        return None
    if (cid, pid) not in portas:
        probs.append(Problema("I2", f"{caminho}.porta", tr("o componente '{cid}' não tem a porta '{pid}'", cid=cid, pid=pid)))
        return None
    _, _, c, p = portas[(cid, pid)]
    return c, p


def _i2_referencias(build: dict, comps, portas, fontes_ids: set, probs: list[Problema]) -> None:
    for i, cx in enumerate(build["connections"]):
        _resolve_ref(cx["origem"], f"$.connections[{i}].origem", comps, portas, probs)
        if cx["destino"] is not None:
            _resolve_ref(cx["destino"], f"$.connections[{i}].destino", comps, portas, probs)
    for i, ch in enumerate(build["chains"]):
        _resolve_ref(ch["saida"], f"$.chains[{i}].saida", comps, portas, probs)
        for j, dev in enumerate(ch["dispositivos"]):
            if dev not in comps:
                probs.append(Problema("I2", f"$.chains[{i}].dispositivos[{j}]", tr("componente '{dev}' não existe", dev=dev)))
    for i, r in enumerate(build["bios_rules"]):
        if r["componente"] not in comps:
            probs.append(Problema("I2", f"$.bios_rules[{i}].componente", tr("componente '{p1}' não existe", p1=r['componente'])))
        if r["fonte"] is not None and r["fonte"] not in fontes_ids:
            probs.append(Problema("I2", f"$.bios_rules[{i}].fonte", tr("fonte '{p1}' não existe em sources", p1=r['fonte'])))
    for i, c in enumerate(build["components"]):
        for j, p in enumerate(c["portas"]):
            for campo in CAMPOS_VALOR:
                f = p[campo]["fonte"]
                if f is not None and f not in fontes_ids:
                    probs.append(
                        Problema(
                            "I2",
                            f"$.components[{i}].portas[{j}].{campo}.fonte",
                            tr("fonte '{f}' não existe em sources", f=f),
                        )
                    )


def _i3_valores(build: dict, probs: list[Problema]) -> None:
    for i, c in enumerate(build["components"]):
        for j, p in enumerate(c["portas"]):
            for campo in CAMPOS_VALOR:
                v = p[campo]
                base = f"$.components[{i}].portas[{j}].{campo}"
                if v["status"] == "verificado":
                    if v["valor"] is None:
                        probs.append(Problema("I3", f"{base}.valor", tr("status 'verificado' exige valor não nulo")))
                    if v["fonte"] is None:
                        probs.append(Problema("I3", f"{base}.fonte", tr("status 'verificado' exige fonte não nula")))
                else:  # nao_verificado
                    if v["valor"] is not None:
                        probs.append(
                            Problema(
                                "I3",
                                f"{base}.valor",
                                tr("status 'nao_verificado' exige valor null (veio {p1}): nunca preencher valor por suposição", p1=v['valor']),
                            )
                        )


def _i4_fontes(build: dict, probs: list[Problema]) -> None:
    for i, s in enumerate(build["sources"]):
        tipo = s["tipo"]
        if tipo in ("manual", "pagina_fabricante") and not (s.get("url") or "").strip():
            probs.append(Problema("I4", f"$.sources[{i}].url", tr("fonte do tipo '{tipo}' exige url", tipo=tipo)))
        if tipo == "manual" and not (s.get("pagina") or "").strip():
            probs.append(Problema("I4", f"$.sources[{i}].pagina", tr("fonte do tipo 'manual' exige pagina")))


def _i5_conexoes(build: dict, comps, portas, probs: list[Problema]) -> None:
    for i, cx in enumerate(build["connections"]):
        desconectado = cx["status"] == "intencionalmente_desconectado"
        if cx["destino"] is None and not desconectado:
            probs.append(
                Problema(
                    "I5",
                    f"$.connections[{i}].destino",
                    tr("destino null só é permitido com status 'intencionalmente_desconectado' (status: '{p1}')", p1=cx['status']),
                )
            )
        if cx["destino"] is not None and desconectado:
            probs.append(
                Problema(
                    "I5",
                    f"$.connections[{i}].status",
                    tr("status 'intencionalmente_desconectado' exige destino null"),
                )
            )
        o = cx["origem"]
        if (o["componente"], o["porta"]) in portas:
            papel = portas[(o["componente"], o["porta"])][3]["papel"]
            if papel not in ("plugue", "entrada_sinal"):
                probs.append(
                    Problema(
                        "I5",
                        f"$.connections[{i}].origem",
                        tr("a origem deve ter papel 'plugue' ou 'entrada_sinal', mas '{p1}.{p2}' é '{papel}'", p1=o['componente'], p2=o['porta'], papel=papel),
                    )
                )
        d = cx["destino"]
        if d is not None and (d["componente"], d["porta"]) in portas:
            papel = portas[(d["componente"], d["porta"])][3]["papel"]
            if papel not in ("header", "passagem"):
                probs.append(
                    Problema(
                        "I5",
                        f"$.connections[{i}].destino",
                        tr("o destino deve ter papel 'header' ou 'passagem', mas '{p1}.{p2}' é '{papel}'", p1=d['componente'], p2=d['porta'], papel=papel),
                    )
                )


def _i6_uma_conexao_por_porta(build: dict, portas, probs: list[Problema]) -> None:
    ocupadas: dict[tuple[str, str], int] = {}
    for i, cx in enumerate(build["connections"]):
        d = cx["destino"]
        if d is None:
            continue
        chave = (d["componente"], d["porta"])
        if chave not in portas or portas[chave][3]["papel"] not in ("header", "passagem"):
            continue
        if chave in ocupadas:
            probs.append(
                Problema(
                    "I6",
                    f"$.connections[{i}].destino",
                    tr("a porta '{p1}.{p2}' já recebe a conexão $.connections[{p3}] (cada header/passagem aceita no máximo uma conexão)", p1=chave[0], p2=chave[1], p3=ocupadas[chave]),
                )
            )
        else:
            ocupadas[chave] = i


def _i7_cadeias(build: dict, comps, portas, probs: list[Problema]) -> None:
    for i, ch in enumerate(build["chains"]):
        s = ch["saida"]
        if (s["componente"], s["porta"]) not in portas:
            continue  # I2 já reportou
        tipo_saida = portas[(s["componente"], s["porta"])][3]["tipo"]
        devs = ch["dispositivos"]
        for j, dev in enumerate(devs):
            if dev not in comps:
                continue  # I2 já reportou
            caminho = f"$.chains[{i}].dispositivos[{j}]"
            candidatas = [
                cx
                for cx in build["connections"]
                if cx["origem"]["componente"] == dev and cx["destino"] is not None
            ]
            if j == 0:
                alvo = f"{s['componente']}.{s['porta']}"
                ok = any(
                    cx["destino"]["componente"] == s["componente"] and cx["destino"]["porta"] == s["porta"]
                    for cx in candidatas
                )
                if not ok:
                    probs.append(
                        Problema("I7", caminho, tr("o primeiro dispositivo '{dev}' não tem conexão para a saída '{alvo}'", dev=dev, alvo=alvo))
                    )
                continue
            anterior = devs[j - 1]
            if anterior not in comps:
                continue
            para_anterior = [cx for cx in candidatas if cx["destino"]["componente"] == anterior]
            if not para_anterior:
                probs.append(
                    Problema("I7", caminho, tr("o dispositivo '{dev}' não tem conexão para uma passagem de '{anterior}'", dev=dev, anterior=anterior))
                )
                continue
            ok = False
            for cx in para_anterior:
                chave = (cx["destino"]["componente"], cx["destino"]["porta"])
                if chave in portas:
                    p = portas[chave][3]
                    if p["papel"] == "passagem" and p["tipo"] == tipo_saida:
                        ok = True
                        break
            if not ok:
                probs.append(
                    Problema(
                        "I7",
                        caminho,
                        tr("a conexão de '{dev}' para '{anterior}' não usa uma porta 'passagem' do tipo '{tipo_saida}' (o mesmo tipo da saída da cadeia)", dev=dev, anterior=anterior, tipo_saida=tipo_saida),
                    )
                )


FONTES_QUE_NAO_SUSTENTAM_NUMERO = {
    "referencia_loja": "referência de loja/simulador",
    "foto_usuario": "leitura de foto",
}


def _i8_i9_i10_fontes_da_coleta(build: dict, probs: list[Problema]) -> None:
    """Fase 1b: loja e foto nunca sustentam número elétrico (I8); pesquisa no fabricante exige url e,
    para sustentar um Valor verificado, a confirmação do usuário (I9); foto exige arquivo e confiança (I10)."""
    fontes: dict[str, dict] = {}
    for s in build["sources"]:
        fontes.setdefault(s["id"], s)
    for i, s in enumerate(build["sources"]):
        if s["tipo"] == "pesquisa_fabricante" and not (s.get("url") or "").strip():
            probs.append(Problema("I9", f"$.sources[{i}].url", tr("fonte do tipo 'pesquisa_fabricante' exige url")))
        if s["tipo"] == "foto_usuario":
            if not (s.get("arquivo") or "").strip():
                probs.append(Problema("I10", f"$.sources[{i}].arquivo", tr("fonte do tipo 'foto_usuario' exige arquivo")))
            if s.get("confianca") is None:
                probs.append(
                    Problema("I10", f"$.sources[{i}].confianca", tr("fonte do tipo 'foto_usuario' exige confianca (alta, media ou baixa)"))
                )
    for i, c in enumerate(build["components"]):
        for j, p in enumerate(c["portas"]):
            for campo in CAMPOS_VALOR:
                v = p[campo]
                if v["status"] != "verificado" or v["fonte"] not in fontes:
                    continue  # I3 e I2 já reportam
                s = fontes[v["fonte"]]
                caminho = f"$.components[{i}].portas[{j}].{campo}.fonte"
                if s["tipo"] in FONTES_QUE_NAO_SUSTENTAM_NUMERO:
                    probs.append(
                        Problema(
                            "I8",
                            caminho,
                            tr("a fonte '{p1}' é {p2} ('{p3}') e nunca sustenta um valor elétrico verificado", p1=s['id'], p2=tr(FONTES_QUE_NAO_SUSTENTAM_NUMERO[s['tipo']]), p3=s['tipo']),
                        )
                    )
                elif s["tipo"] == "pesquisa_fabricante" and (s.get("confirmado_por") != "usuario" or not s.get("confirmado_em")):
                    probs.append(
                        Problema(
                            "I9",
                            caminho,
                            tr("a fonte '{p1}' é 'pesquisa_fabricante': para sustentar um valor verificado ela exige confirmado_por 'usuario' e confirmado_em", p1=s['id']),
                        )
                    )


MEDIDAS_ESCALARES = ("gpu_max_mm", "cooler_max_mm", "potencia_w", "potencia_recomendada_w", "conectores_energia")
CONTAGENS = ("conectores_energia",)   # contagem: zero vale (placa de vídeo só pelo slot)


def _refs_de_fonte(build: dict):
    """(caminho, id da fonte, é medida numérica) de todo dado de layout que cita uma fonte."""
    for i, c in enumerate(build["components"]):
        base = f"$.components[{i}]"
        for campo in ("dimensoes_mm", "ilustracao"):
            if isinstance(c.get(campo), dict):
                yield f"{base}.{campo}.fonte", c[campo].get("fonte"), campo == "dimensoes_mm"
        for campo in MEDIDAS_ESCALARES:
            if isinstance(c.get(campo), dict):
                yield f"{base}.{campo}.fonte", c[campo].get("fonte"), True
        for j, m in enumerate(c.get("montagens") or []):
            yield f"{base}.montagens[{j}].fonte", m.get("fonte"), True
            if isinstance(m.get("posicao"), dict):
                yield f"{base}.montagens[{j}].posicao.fonte", m["posicao"].get("fonte"), False
        for j, f in enumerate(c.get("fotos") or []):
            if isinstance(f, dict):
                yield f"{base}.fotos[{j}].fonte", f.get("fonte"), False
        if isinstance(c.get("painel_frontal"), dict):
            yield f"{base}.painel_frontal.fonte", c["painel_frontal"].get("fonte"), False
        if isinstance(c.get("controladora_posicao"), dict):
            yield f"{base}.controladora_posicao.fonte", c["controladora_posicao"].get("fonte"), False
        if c.get("arquitetura_fonte") is not None or c.get("arquitetura") == "camara_dupla":
            yield f"{base}.arquitetura_fonte", c.get("arquitetura_fonte"), False
        for j, p in enumerate(c["portas"]):
            g = p.get("guia")
            if isinstance(g, dict) and g.get("fonte") is not None:
                yield f"{base}.portas[{j}].guia.fonte", g["fonte"], False
    mont = build.get("montagem") or {}
    for j, op in enumerate((mont.get("radiador") or {}).get("opcoes_avaliadas") or []):
        if op.get("fonte") is not None:
            yield f"$.montagem.radiador.opcoes_avaliadas[{j}].fonte", op["fonte"], False
    for j, f in enumerate(mont.get("fans") or []):
        if f.get("fonte") is not None:
            yield f"$.montagem.fans[{j}].fonte", f["fonte"], True


def _i11_fontes_das_medidas(build: dict, probs: list[Problema]) -> None:
    """Toda medida (mm, W) e todo dado de layout cita uma fonte que existe. Loja e foto nunca sustentam medida;
    pesquisa no fabricante só sustenta medida depois da confirmação do usuário (como nos dados elétricos)."""
    fontes = {s["id"]: s for s in build["sources"]}
    for caminho, fid, numerica in _refs_de_fonte(build):
        if fid is None or fid not in fontes:
            probs.append(Problema("I11", caminho, tr("a fonte '{fid}' não existe em sources: toda medida exige fonte", fid=fid)))
            continue
        s = fontes[fid]
        if not numerica:
            continue
        if s["tipo"] in FONTES_QUE_NAO_SUSTENTAM_NUMERO:
            probs.append(
                Problema("I11", caminho, tr("a fonte '{fid}' é {p1} e nunca sustenta uma medida", fid=fid, p1=tr(FONTES_QUE_NAO_SUSTENTAM_NUMERO[s['tipo']])))
            )
        elif s["tipo"] == "pesquisa_fabricante" and (s.get("confirmado_por") != "usuario" or not s.get("confirmado_em")):
            probs.append(
                Problema("I11", caminho, tr("a fonte '{fid}' é 'pesquisa_fabricante': para sustentar uma medida ela exige confirmado_por 'usuario' e confirmado_em", fid=fid))
            )


def _positivo(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _i12_medidas(build: dict, probs: list[Problema]) -> None:
    for i, c in enumerate(build["components"]):
        base = f"$.components[{i}]"
        d = c.get("dimensoes_mm")
        if isinstance(d, dict):
            for k in ("largura", "altura", "profundidade"):
                if k in d and not _positivo(d[k]):
                    probs.append(Problema("I12", f"{base}.dimensoes_mm.{k}", tr('a medida deve ser maior que zero')))
        for campo in MEDIDAS_ESCALARES:
            m = c.get(campo)
            if campo in CONTAGENS:
                if isinstance(m, dict) and not (isinstance(m.get("valor"), int) and m["valor"] >= 0):
                    probs.append(Problema("I12", f"{base}.{campo}.valor", tr('a contagem deve ser um inteiro >= 0')))
            elif isinstance(m, dict) and not _positivo(m.get("valor")):
                probs.append(Problema("I12", f"{base}.{campo}.valor", tr('a medida deve ser maior que zero')))
        if "tamanho_mm" in c:
            if not _positivo(c["tamanho_mm"]):
                probs.append(Problema("I12", f"{base}.tamanho_mm", tr('o tamanho deve ser maior que zero')))
            elif not isinstance(d, dict):
                probs.append(Problema("I12", f"{base}.tamanho_mm", tr('tamanho_mm exige dimensoes_mm (de onde vem a fonte)')))
            elif d["largura"] != c["tamanho_mm"]:
                probs.append(Problema("I12", f"{base}.tamanho_mm", tr('tamanho_mm ({p1}) difere de dimensoes_mm.largura ({p2})', p1=c['tamanho_mm'], p2=d['largura'])))
        for j, m in enumerate(c.get("montagens") or []):
            for campo in ("tamanhos_fan", "radiador"):
                for k, v in enumerate(m.get(campo) or []):
                    if not _positivo(v):
                        probs.append(Problema("I12", f"{base}.montagens[{j}].{campo}[{k}]", tr('o tamanho deve ser maior que zero')))
        ids = [m["id"] for m in c.get("montagens") or []]
        if len(ids) != len(set(ids)):
            probs.append(Problema("I12", f"{base}.montagens", tr('ids de montagem repetidos')))
        il = c.get("ilustracao")
        if isinstance(il, dict):
            ct = il["contorno"]
            if len(ct) != 4 or not (ct[2] > ct[0] and ct[3] > ct[1]):
                probs.append(Problema("I12", f"{base}.ilustracao.contorno", tr('contorno deve ser [x0, y0, x1, y1] com x1 > x0 e y1 > y0')))
            if not isinstance(d, dict):
                probs.append(Problema("I12", f"{base}.ilustracao", tr('a ilustração exige dimensoes_mm da placa (é dela que sai a escala)')))
        for j, p in enumerate(c["portas"]):
            co = p.get("coordenadas")
            if not isinstance(co, dict):
                continue
            x, y = co["x"], co["y"]
            larg = d["largura"] if isinstance(d, dict) else None
            alt = d["altura"] if isinstance(d, dict) else None
            if x < 0 or y < 0 or (larg is not None and x > larg) or (alt is not None and y > alt):
                probs.append(
                    Problema("I12", f"{base}.portas[{j}].coordenadas", tr('({x}, {y}) mm fica fora da placa; as coordenadas são em mm a partir do canto superior esquerdo', x=x, y=y))
                )
        for nome, co in (c.get("pontos_ref") or {}).items():
            if co["x"] < 0 or co["y"] < 0:
                probs.append(Problema("I12", f"{base}.pontos_ref.{nome}", tr('coordenada negativa')))
        pf = c.get("painel_frontal")
        if isinstance(pf, dict):
            ids_porta = {p["id"] for p in c["portas"]}
            for k, pid in enumerate(pf["portas"]):
                if pid not in ids_porta:
                    probs.append(Problema("I12", f"{base}.painel_frontal.portas[{k}]", tr("o componente não tem a porta '{pid}'", pid=pid)))
    mont = build.get("montagem") or {}
    for j, f in enumerate(mont.get("fans") or []):
        if "tamanho_mm" in f and not _positivo(f["tamanho_mm"]):
            probs.append(Problema("I12", f"$.montagem.fans[{j}].tamanho_mm", tr('o tamanho deve ser maior que zero')))


def _i13_montagem(build: dict, comps, probs: list[Problema]) -> None:
    mont = build.get("montagem")
    gabinetes = [c for c in build["components"] if c["tipo"] == "gabinete"]
    if len(gabinetes) > 1:
        probs.append(Problema("I13", "$.components", tr('mais de um gabinete no build: o desenho só trata um')))
    ids_montagem = {m["id"] for g in gabinetes for m in g.get("montagens") or []}
    for i, c in enumerate(build["components"]):
        base = f"$.components[{i}]"
        if c.get("arquitetura") is not None and c["tipo"] != "gabinete":
            probs.append(Problema("I13", f"{base}.arquitetura", tr('arquitetura só vale para gabinete')))
        if c.get("controladora_posicao") is not None and c["tipo"] != "gabinete":
            probs.append(Problema("I13", f"{base}.controladora_posicao", tr('controladora_posicao só vale para gabinete')))
        if c.get("arquitetura") == "camara_dupla":
            if c["tipo"] == "gabinete" and any(m["local"] == "shroud" for m in c.get("montagens") or []):
                probs.append(Problema("I13", f"{base}.montagens", tr('gabinete de câmara dupla não tem shroud (a fonte fica atrás da bandeja)')))
        elif c.get("arquitetura_fonte") is not None and c.get("arquitetura") is None:
            probs.append(Problema("I13", f"{base}.arquitetura_fonte", tr('arquitetura_fonte sem arquitetura')))
    if not mont:
        return
    rad = mont.get("radiador")
    if rad is not None:
        if rad["montagem"] not in ids_montagem:
            probs.append(Problema("I13", "$.montagem.radiador.montagem", tr("o gabinete do build não tem a montagem '{p1}'", p1=rad['montagem'])))
        if rad.get("componente") is not None and rad["componente"] not in comps:
            probs.append(Problema("I13", "$.montagem.radiador.componente", tr("componente '{p1}' não existe", p1=rad['componente'])))
        for j, op in enumerate(rad.get("opcoes_avaliadas") or []):
            if op["montagem"] not in ids_montagem:
                probs.append(Problema("I13", f"$.montagem.radiador.opcoes_avaliadas[{j}].montagem", tr("o gabinete do build não tem a montagem '{p1}'", p1=op['montagem'])))
        avaliadas = {o["montagem"] for o in rad.get("opcoes_avaliadas") or []}
        if avaliadas and rad["montagem"] not in avaliadas:
            probs.append(Problema("I13", "$.montagem.radiador.opcoes_avaliadas", tr('a opção aprovada tem de estar entre as opções avaliadas')))
    vistos: dict[str, int] = {}
    for j, f in enumerate(mont.get("fans") or []):
        caminho = f"$.montagem.fans[{j}]"
        if f["id"] in vistos:
            probs.append(Problema("I13", f"{caminho}.id", tr("id de fan repetido: '{p1}'", p1=f['id'])))
        vistos.setdefault(f["id"], j)
        if f["componente"] not in comps:
            probs.append(Problema("I13", f"{caminho}.componente", tr("componente '{p1}' não existe", p1=f['componente'])))
        if f["montagem"] not in ids_montagem:
            probs.append(Problema("I13", f"{caminho}.montagem", tr("o gabinete do build não tem a montagem '{p1}'", p1=f['montagem'])))
        if not f.get("retirado") and "sentido" not in f:
            probs.append(Problema("I13", f"{caminho}.sentido", tr('fan instalado exige sentido (entrada ou saida)')))
        if "tamanho_mm" in f and f.get("fonte") is None:
            probs.append(Problema("I13", f"{caminho}.fonte", tr('tamanho_mm exige fonte: nunca inventar medida')))


def verificar(build: dict) -> list[Problema]:
    """Roda I1 a I13. Lista vazia = íntegro."""
    probs: list[Problema] = []
    comps, portas = _indices(build)
    fontes_ids = {s["id"] for s in build["sources"]}
    _i1_ids_unicos(build, probs)
    _i2_referencias(build, comps, portas, fontes_ids, probs)
    _i3_valores(build, probs)
    _i4_fontes(build, probs)
    _i5_conexoes(build, comps, portas, probs)
    _i6_uma_conexao_por_porta(build, portas, probs)
    _i7_cadeias(build, comps, portas, probs)
    _i8_i9_i10_fontes_da_coleta(build, probs)
    _i11_fontes_das_medidas(build, probs)
    _i12_medidas(build, probs)
    _i13_montagem(build, comps, probs)
    return probs
