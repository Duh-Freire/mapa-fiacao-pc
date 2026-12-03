"""Vista lateral do gabinete em milímetros reais (1 unidade = 1 mm), toda geometria vinda dos dados.

Regras (docs/INTEGRACAO_LAYOUT.md, seção 3):
- gabinete pelas dimensões do catálogo (sem medida: contorno tracejado no tamanho mínimo que comporta a placa);
- placa posicionada pela norma do form factor (I/O na traseira, topo a uma folga fixa do teto: posição aproximada);
- fans pelas montagens do gabinete e pela decisão aprovada (`montagem` do build); ondas de ar em todo fan com sentido;
- GPU no slot de cima (comprimento e espessura do catálogo); fonte no shroud; bomba sobre o socket; radiador pela decisão;
- arquitetura `camara_dupla` ("aquário"): sem shroud; a fonte é desenhada tracejada atrás da bandeja (posição aproximada);
  fans `inferior` deitados no piso (ondas de baixo); fans `lateral` como círculos de contorno vistos de frente, com o símbolo
  de fluxo perpendicular ao papel (⊗ entra, ⊙ sai), na metade da frente da área útil (posição aproximada);
- cada ligação vira um pedido ao roteador: origem = peça (lado de saída pela posição dela), destino = conector (borda
  de entrada mais próxima). Cadeias viram pedidos encadeados. Saídas vizinhas de uma mesma peça: ordenadas pelo destino.
Peça sem medida oficial: contorno tracejado. Posições internas são aproximadas (nenhum fabricante publica desenho técnico).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import verificador as V
from .desenho import badge, caminho_d, e, fio, marca, ondas_ar, ponta
from .geometria import cruzamentos_detalhe
from .modelo import Cena, Item, marca_modelo, nome_curto
from ..i18n import tr
from .roteador import _seg_na_caixa, largura_texto, posicionar_numeros, rotear

PAREDE = 8.0
PLACA_X, PLACA_Y = 24.0, 78.0           # folga da placa para a traseira e para o teto (aproximada)
ESPESSURA_FAN = 25.0                    # espessura nominal de fan sem medida de catálogo
ESPESSURA_RAD = 27.0                    # tarja tracejada do radiador (medida não informada)
FAN_TRASEIRO_Y = 30.0                   # altura do fan traseiro
G0 = PAREDE + 6                         # onde a placa de vídeo começa (o suporte fica na traseira)
SHROUD_H = 100.0
PSU_PADRAO = (140.0, 86.0)              # profundidade x altura, só para peça sem medida (desenhada tracejada)
GPU_PADRAO = (200.0, 40.0)
BOMBA_LADO = 60.0
TXT_FONTE_ATRAS = "fonte atrás da bandeja"
HUB_W, HUB_H = 62.0, 34.0               # caixa da controladora do gabinete (nenhuma ficha dá a medida: só o lugar aproximado)
R_SIMBOLO = 7.0                         # raio do símbolo ⊗ / ⊙ do fan lateral
TORRE_LARG, TORRE_PROF = 125.0, 75.0     # air cooler sem medida: tracejado neste tamanho (medida não informada)
FAN_TORRE = 25.0                        # espessura do fan do air cooler (perfil, no lado da frente)

_MANG1 = ((20, -22), (80, -60))       # mangueiras da bomba (relativas ao centro, para uma bomba de 60 mm)
_MANG2 = ((26, -8), (100, -40))

ARRANJOS = [
    {"limiar": 1.5, "ord": 1},
    {"limiar": 1.5, "ord": -1},
    {"limiar": 1e9, "ord": 1},
    {"limiar": 0.8, "ord": 1},
    {"limiar": 1e9, "ord": -1},
    {"limiar": 0.8, "ord": -1},
]


# ---------------------------------------------------------------- geometria das peças

@dataclass
class FanG:
    fan: object
    x: float
    y: float
    w: float
    h: float
    vertical: bool              # em pé (frente/traseira): w = espessura, h = tamanho
    normal: tuple               # (nx, ny) para fora do gabinete
    tracejado: bool
    rotulo: str
    lateral: bool = False       # círculo de contorno visto de frente (fan na lateral)
    oculto: tuple = ()          # fan da lateral atrás da placa: caixas (x0, y0, x1, y1) das peças da frente (placa-mãe, placa de vídeo)
    inferior: bool = False      # deitado no piso
    piso: float = 0.0           # y do piso do gabinete (só fan inferior: onde ficam as ondas de ar)

    @property
    def caixa(self):
        return (self.x, self.y, self.x + self.w, self.y + self.h)

    @property
    def centro(self):
        return (self.x + self.w / 2, self.y + self.h / 2)


@dataclass
class Geo:
    D: float
    H: float
    caixa_conhecida: bool
    placa: tuple                # x, y, w, h
    placa_conhecida: bool
    arte: object
    esc_arte: float
    PT: dict
    fonte: dict | None
    gpu: dict | None
    fans: list
    radiador: dict | None
    bomba: dict | None
    shroud_y: float | None
    painel: tuple | None
    fora_da_ficha: bool = False
    avisos: list = field(default_factory=list)
    camara_dupla: bool = False
    hub: dict | None = None         # controladora do gabinete atrás da bandeja (tracejada, posição aproximada)


def _normal(local):
    return {"frente": (1, 0), "traseira": (-1, 0), "topo": (0, -1), "shroud": (0, 1), "inferior": (0, 1), "lateral": (0, 0)}.get(local, (0, -1))


def montar_geo(cena: Cena, arte, k: float = 1.0) -> Geo:
    gab, placa = cena.gab, cena.placa
    pw, ph, p_conhecida = cena.placa_dims if placa else (244.0, 244.0, False)
    dim = (gab or {}).get("dimensoes_mm") or {}
    if dim.get("profundidade") and dim.get("altura"):
        D, H, conhecida = float(dim["profundidade"]), float(dim["altura"]), True
    else:
        D, H, conhecida = max(PLACA_X + pw + 50, 200.0), PLACA_Y + ph + 120, False
    avisos = []
    cam = cena.arquitetura == "camara_dupla"                # fonte atrás da bandeja, sem shroud
    rad_mid = (cena.decisao or {}).get("montagem")

    # ---- altura da placa no gabinete: logo abaixo do topo, mas sempre acima do shroud/fonte com a placa de vídeo
    tem_shroud = (not cam) and any(m["local"] == "shroud" for m in cena.mont_gab.values())
    no_piso = [f for f in cena.fans if not f.retirado and cena.mont_gab.get(f.mid, {}).get("local") == "inferior"]
    rad_piso = bool(rad_mid and cena.mont_gab.get(rad_mid, {}).get("local") == "inferior" and any(f.no_radiador and f.mid == rad_mid for f in no_piso))
    faixa_piso = (max((f.espessura or ESPESSURA_FAN) for f in no_piso) + (ESPESSURA_RAD if rad_piso else 0) + 2) if no_piso else 0.0
    psu_h = 0.0
    if cena.psus:
        dps = cena.psus[0].get("dimensoes_mm") or {}
        psu_h = float(dps["altura"]) if dps.get("altura") else PSU_PADRAO[1]
    if cam:                                                 # a fonte fica atrás da bandeja: a câmara da placa vai até o piso (ou os fans do piso)
        base = H - PAREDE - faixa_piso
    else:
        base = (H - PAREDE - SHROUD_H) if tem_shroud else (H - PAREDE - psu_h - 4 if cena.psus else H - PAREDE)
    extensao = ph
    if cena.gpus and placa is not None:
        g0_ = cena.gpus[0]
        enc0 = next((x for x in cena.encaixes if x.comp == g0_["id"]), None)
        slot0 = enc0.slot if enc0 else next((r for r, c in cena.conectores.items() if cena.portas[r]["tipo"] == "pcie_slot_x16"), None)
        if slot0 in cena.conectores and cena.conectores[slot0].y is not None:
            dg = g0_.get("dimensoes_mm") or {}
            extensao = max(ph, cena.conectores[slot0].y + (float(dg["profundidade"]) if dg.get("profundidade") else GPU_PADRAO[1]))
    no_topo = [f for f in cena.fans if not f.retirado and cena.mont_gab.get(f.mid, {}).get("local") == "topo"]
    rad_topo = bool((cena.decisao or {}).get("montagem") and cena.mont_gab.get((cena.decisao or {}).get("montagem"), {}).get("local") == "topo")
    topo_min = PAREDE + 2 + (ESPESSURA_RAD if rad_topo else 0) + (max((f.espessura or ESPESSURA_FAN) for f in no_topo) if no_topo else 0) + 6
    PY = min(PLACA_Y, base - 2 - extensao)
    if PY < topo_min:
        avisos.append(("NAO_CABE", tr("Pelas medidas informadas, a placa-mãe{gpu} não cabem entre o topo e o {limite} deste gabinete "
                                      "(faltam {mm} mm). Confira as medidas e os formatos de placa aceitos pelo gabinete.",
                                      gpu=tr(" e a placa de vídeo") if extensao > ph else "",
                                      limite=tr("shroud") if tem_shroud else tr("piso") if cam else tr("espaço da fonte"),
                                      mm=f"{topo_min - PY:.0f}")))
        PY = topo_min

    # ---- conectores da placa
    PT = {}
    if placa is not None:
        for ref, c in cena.conectores.items():
            if c.x is not None:
                PT[ref] = (round(PLACA_X + c.x, 1), round(PY + c.y, 1))

    # ---- fonte (padrão ATX) no shroud
    fonte = None
    if cena.psus:
        c = cena.psus[0]
        d = c.get("dimensoes_mm") or {}
        w, h = (float(d["profundidade"]), float(d["altura"])) if d.get("profundidade") and d.get("altura") else PSU_PADRAO
        pot = (c.get("potencia_w") or {}).get("valor")
        linha2 = []
        if pot:
            linha2.append(f"{pot:g} W")
        if c.get("modular") is False:
            linha2.append(tr("cabos fixos"))
        elif c.get("modular") is True:
            linha2.append(tr("modular"))
        fonte = {"comp": c, "x": 12.0, "y": H - PAREDE - h - 4, "w": w, "h": h, "tracejada": not (d.get("profundidade") and d.get("altura")),
                 "t1": marca_modelo(c), "t2": " · ".join(linha2), "atras": cam}
        if cam:
            avisos.append(("FONTE_ATRAS_APROX", tr("Câmara dupla: a fonte fica atrás da bandeja da placa-mãe e foi desenhada tracejada na câmara traseira. "
                                                   "A posição é aproximada (nenhum fabricante publica o desenho interno).")))

    # ---- placa de vídeo no slot
    gpu = None
    if cena.gpus:
        g = cena.gpus[0]
        enc = next((x for x in cena.encaixes if x.comp == g["id"]), None)
        slot = enc.slot if enc else next((r for r in PT if cena.portas[r]["tipo"] == "pcie_slot_x16"), None)
        if slot in PT:
            d = g.get("dimensoes_mm") or {}
            conh = bool(d.get("largura") and d.get("profundidade"))
            comp_, esp = (float(d["largura"]), float(d["profundidade"])) if conh else GPU_PADRAO
            gy = PT[slot][1]
            pins = [p for p in g["portas"] if p["tipo"] in ("pcie_8pin", "pcie_6pin")]
            energia = {(g["id"], p["id"]): (G0 + comp_ - 30 - 24 * i, gy) for i, p in enumerate(sorted(pins, key=lambda p: p["id"]))}
            gpu = {"comp": g, "x": G0, "y": gy, "w": comp_, "h": esp, "tracejada": not conh, "energia": energia,
                   "rotulo": f"{marca_modelo(g)} · {comp_:g} mm" if conh else tr("{peca} · medida não informada", peca=marca_modelo(g))}

    # ---- fans, radiador e shroud
    fans: list[FanG] = []
    radiador = None
    por_mont: dict[str, list] = {}
    for f in cena.fans:
        if not f.retirado:
            por_mont.setdefault(f.mid, []).append(f)
    shroud_y = H - PAREDE - SHROUD_H if tem_shroud else None
    painel = None
    if gab is not None and any(it.origem == gab["id"] for it in cena.itens if it.tipo == "cabo"):
        painel = (D - 37 - 20.0 * k, PAREDE + 1, 20.0 * k, 10.0 * k)       # cresce com o texto, nas escalas menores
    for mid, lista in sorted(por_mont.items()):
        local = cena.mont_gab[mid]["local"]
        if local == "lateral":                          # depois do painel (precisa do teto livre): ver mais abaixo
            continue
        lista = sorted(lista, key=lambda f: f.id)
        tam = [f.tamanho or 120.0 for f in lista]
        esp = [f.espessura or ESPESSURA_FAN for f in lista]
        total = sum(tam)
        com_rad = bool(rad_mid == mid and any(f.no_radiador for f in lista))
        n = _normal(local)
        if local == "topo":
            x = (D - total) / 2
            if painel is not None:                      # o painel frontal fica no canto de cima da frente: não invadir
                x = min(x, painel[0] - 3 - total - (14 if com_rad else 0))
            x = max(x, PAREDE + 2 + (14 if com_rad else 0))
            x_rad = x - 14
            y = PAREDE + 2 + (ESPESSURA_RAD if com_rad else 0)
            for f, t, es in zip(lista, tam, esp):
                fans.append(FanG(f, x, y, t, es, False, n, f.tamanho is None, _rotulo(f)))
                x += t
            if com_rad:
                radiador = {"mid": mid, "local": local, "x": x_rad, "y": PAREDE + 2, "w": total + 28, "h": ESPESSURA_RAD,
                            "tamanho": total, "n_fans": len(lista)}
        elif local == "frente":
            fx = D - PAREDE - max(esp)
            y = (H - total) / 2
            y0 = y
            for f, t, es in zip(lista, tam, esp):
                fans.append(FanG(f, fx, y, es, t, True, n, f.tamanho is None, _rotulo(f)))
                y += t
            if com_rad:
                radiador = {"mid": mid, "local": local, "x": fx - ESPESSURA_RAD, "y": y0 - 14, "w": ESPESSURA_RAD, "h": total + 28,
                            "tamanho": total, "n_fans": len(lista)}
        elif local == "traseira":
            y = max(PAREDE + 6, min(FAN_TRASEIRO_Y, PY))
            limite_tras = (gpu["y"] - 4) if gpu else base
            if y + total > limite_tras:
                avisos.append(("NAO_CABE", tr("Pelas medidas, {n} fan(s) na traseira ({mm} mm) passam da altura dos slots de "
                                              "expansão/fonte deste gabinete. Confira a quantidade de fans traseiros.", n=len(lista), mm=f"{total:.0f}")))
            for f, t, es in zip(lista, tam, esp):
                fans.append(FanG(f, PAREDE, y, es, t, True, n, f.tamanho is None, _rotulo(f)))
                y += t
            if com_rad:
                radiador = {"mid": mid, "local": local, "x": PAREDE + max(esp), "y": FAN_TRASEIRO_Y - 14, "w": ESPESSURA_RAD, "h": total + 28,
                            "tamanho": total, "n_fans": len(lista)}
        elif local == "inferior":                       # deitados no piso; a fonte (se estiver no piso) fica à esquerda
            lim = D - PAREDE - 2
            x = (D - total) / 2 if (cam or not fonte) else fonte["x"] + fonte["w"] + 6
            if x + total > lim:
                if not cam and fonte:
                    avisos.append(("NAO_CABE", tr("Pelas medidas, {n} fan(s) no piso ({mm} mm) não cabem ao lado da fonte neste gabinete. "
                                                  "Confira a quantidade de fans do piso.", n=len(lista), mm=f"{total:.0f}")))
                x = lim - total
            x = max(x, PAREDE + 2 + (14 if com_rad else 0))
            y_rad = H - PAREDE - 2 - ESPESSURA_RAD
            y = (y_rad if com_rad else H - PAREDE - 2) - max(esp)
            x_rad = x - 14
            for f, t, es in zip(lista, tam, esp):
                fans.append(FanG(f, x, y, t, es, False, n, f.tamanho is None, _rotulo(f), inferior=True, piso=H))
                x += t
            if com_rad:
                radiador = {"mid": mid, "local": local, "x": x_rad, "y": y_rad, "w": total + 28, "h": ESPESSURA_RAD,
                            "tamanho": total, "n_fans": len(lista)}
        else:                                           # shroud: fans deitados logo acima da linha do shroud
            x = (fonte["x"] + fonte["w"] + 10) if fonte else PAREDE + 10
            y = (shroud_y or H - PAREDE - SHROUD_H) - max(esp) - 2
            for f, t, es in zip(lista, tam, esp):
                fans.append(FanG(f, x, y, t, es, False, n, f.tamanho is None, _rotulo(f)))
                x += t

    # ---- o painel frontal desce se bater em fan ou radiador do topo
    if painel is not None:
        caixas = [g.caixa for g in fans] + ([(radiador["x"], radiador["y"], radiador["x"] + radiador["w"], radiador["y"] + radiador["h"])] if radiador else [])
        if cena.bombas and radiador and radiador["local"] == "topo":     # as mangueiras descem da ponta da frente do radiador
            fx_ = radiador["x"] + radiador["w"] - 7
            caixas.append((fx_ - 14, radiador["y"], fx_ + 20, radiador["y"] + radiador["h"] + 75))

        def descer(px):
            def bate(yy):
                a = (px - 3, yy - 3, px + painel[2] + 3, yy + painel[3] + 3)
                return any(not (c[2] < a[0] or c[0] > a[2] or c[3] < a[1] or c[1] > a[3]) for c in caixas)
            yy = PAREDE + 1
            while bate(yy) and yy < H / 2:
                yy += 10
            return (px, yy, painel[2], painel[3])
        painel = descer(painel[0])

    # ---- fans da lateral: círculos de contorno entre quem olha e a placa, na metade da frente da área útil
    laterais = {mid: sorted(lista, key=lambda f: f.id) for mid, lista in por_mont.items() if cena.mont_gab[mid]["local"] == "lateral"}
    if laterais:
        teto = max(PAREDE + 4, topo_min - 2)
        if painel is not None:
            # faixa x da coluna da frente (mesma conta de _fans_laterais): o painel só empurra o teto se ficar em cima dela
            t1 = max(f.tamanho or 120.0 for lista in laterais.values() for f in lista)
            pos1 = next((cena.mont_gab[m].get("posicao") for m in sorted(laterais) if cena.mont_gab[m].get("posicao")), None)
            cx0 = (min(D - pos1["frente_mm"] - t1 / 2, D - PAREDE - 2 - t1) if pos1 and pos1.get("frente_mm") is not None
                   else min((D / 2 + D - PAREDE - 2) / 2 - t1 / 2, D - PAREDE - 2 - t1))

            def em_cima(pn):
                return not (pn[0] + pn[2] < cx0 or pn[0] > cx0 + t1) and pn[1] + pn[3] + 4 > teto
            if em_cima(painel):                         # tenta encostar o painel na parede da frente, fora da coluna
                alt = descer(D - PAREDE - 2 - painel[2])
                if not em_cima(alt) or alt[1] < painel[1]:
                    painel = alt
            if em_cima(painel):
                teto = max(teto, painel[1] + painel[3] + 4)
        piso_util = H - PAREDE - 4 - faixa_piso
        if shroud_y is not None:                        # com shroud, a coluna fica acima dele e dos fans deitados nele
            no_shroud = [g.y for g in fans if cena.mont_gab[g.fan.mid]["local"] == "shroud"]
            piso_util = min(piso_util, min(no_shroud + [shroud_y]) - 4)
        pos = next((cena.mont_gab[m].get("posicao") for m in sorted(laterais) if cena.mont_gab[m].get("posicao")), None)
        src = next((s for s in (cena.build.get("sources") or []) + ((cena.gab or {}).get("sources") or []) if pos and s.get("id") == pos.get("fonte")), None)
        fl, rad_lat, av_lat = _fans_laterais(laterais, D, teto, piso_util, rad_mid, pos, src)
        if cena.placa is not None and (pos or {}).get("parede") != "vidro":
            for g_ in fl:                                   # presos atrás da bandeja: a placa fica na frente (mais perto do vidro)
                g_.oculto = ((PLACA_X, PY, PLACA_X + pw, PY + ph),) + (((gpu["x"], gpu["y"], gpu["x"] + gpu["w"], gpu["y"] + gpu["h"]),) if gpu else ())
        fans += fl
        radiador = rad_lat or radiador
        avisos += av_lat

    # ---- bomba sobre o socket (medida não informada) e mangueiras até o radiador
    bomba = None
    if cena.bombas:
        b = cena.bombas[0]
        ref = ((placa or {}).get("pontos_ref") or {}).get("socket_cpu")
        if ref:
            bx, by = PLACA_X + ref["x"], PY + ref["y"]
        else:
            bx, by = PLACA_X + pw * .46, PY + ph * .5
            avisos.append(("BOMBA_SEM_SOCKET", tr("A placa não informa a posição do socket: a bomba foi desenhada no meio da placa (aproximado).")))
        d = b.get("dimensoes_mm") or {}
        lado = float(d["largura"]) if d.get("largura") else BOMBA_LADO
        bomba = {"comp": b, "x": bx, "y": by, "lado": lado, "tracejada": not d.get("largura")}
        if radiador is not None:
            if radiador["local"] == "topo":
                fit = (radiador["x"] + radiador["w"] - 7, radiador["y"] + radiador["h"] / 2)
            elif radiador["local"] == "frente":
                fit = (radiador["x"] + radiador["w"] / 2, radiador["y"] + 4)
            else:
                fit = (radiador["x"] + radiador["w"] / 2, radiador["y"] + 4)
            bomba["fit"] = fit
    # ---- air cooler de torre (sem water cooler): sobre o socket, visto de lado = largura do fan x profundidade
    if bomba is None and cena.coolers:
        c = cena.coolers[0]
        ref = ((placa or {}).get("pontos_ref") or {}).get("socket_cpu")
        if ref:
            bx, by = PLACA_X + ref["x"], PY + ref["y"]
        else:
            bx, by = PLACA_X + pw * .46, PY + ph * .5
            avisos.append(("COOLER_SEM_SOCKET", tr("A placa não informa a posição do socket: o cooler foi desenhado no meio da placa (aproximado).")))
        d = c.get("dimensoes_mm") or {}
        w_t = float(d["profundidade"]) if d.get("profundidade") else TORRE_PROF
        h_t = float(d["largura"]) if d.get("largura") else TORRE_LARG
        bomba = {"comp": c, "x": bx, "y": by, "lado": max(w_t, h_t), "w": w_t, "h": h_t, "torre": True,
                 "tracejada": not (d.get("profundidade") and d.get("largura"))}
    # ---- radiador fora da ficha do fabricante (só aviso no desenho)
    fora = any(v["codigo"] == "RADIADOR_MONTAGEM" and v["situacao"] != "atende" for v in _verifs(cena))
    hub = _hub(cena, D, H, (PLACA_X, PY, pw, ph), bomba, avisos, k)
    return Geo(D, H, conhecida, (PLACA_X, PY, pw, ph), p_conhecida, arte, (arte.k if arte else 1.0), PT, fonte, gpu, fans,
               radiador, bomba, shroud_y, painel, fora, avisos, cam, hub)


def _hub(cena: Cena, D, H, placa, bomba, avisos, k=1.0):
    """Controladora do gabinete: só com `controladora_posicao` (região com fonte) no gabinete e uma controladora no build.
    É desenhada tracejada (atrás da bandeja ou da frente) numa posição aproximada; sem a região, não é desenhada."""
    pos = (cena.gab or {}).get("controladora_posicao")
    comp = next((c for c in cena.comps.values() if c["tipo"] == "controladora"), None)
    if not pos or comp is None or cena.placa is None:
        return None
    px, py, pw, ph = placa
    regiao = pos["regiao"]
    texto = {"frente": tr("atrás do painel da frente"), "atras_da_bandeja_topo": tr("atrás da bandeja, em cima"),
             "atras_da_bandeja_meio": tr("atrás da bandeja, no meio"), "atras_da_bandeja_baixo": tr("atrás da bandeja, embaixo")}[regiao]
    t1 = nome_curto(comp)
    HUB_W_ = max(HUB_W, largura_texto(t1, 5.5 * k) * 1.1 + 12, largura_texto(texto, 5.0 * k) * 1.1 + 12)   # o nome cabe dentro
    HUB_H_ = max(HUB_H, 10.0 * k * ENTRELINHA + 14)
    if regiao == "frente":
        x, y = D - PAREDE - 30 - HUB_W_, py + ph / 2 - HUB_H_ / 2
    else:
        x = px + 8                                       # do lado da traseira da placa: longe das mangueiras, que vão para a frente
        if bomba is not None and x + HUB_W_ > bomba["x"] - bomba["lado"] / 2 - 4:
            x = max(px + 2, bomba["x"] - bomba["lado"] / 2 - 4 - HUB_W_)
        y = {"atras_da_bandeja_topo": py + 24, "atras_da_bandeja_meio": py + ph / 2 - HUB_H_ / 2}.get(regiao, py + ph - HUB_H_ - 12)
    src = next((s_ for s_ in (cena.build.get("sources") or []) + ((cena.gab or {}).get("sources") or []) if s_.get("id") == pos["fonte"]), None)
    avisos.append(("HUB_APROX", tr("A controladora do gabinete fica {onde} e foi desenhada tracejada numa posição aproximada (fonte: {id}).",
                                   onde=texto, id=(src or {}).get("id", pos["fonte"]))))
    return {"comp": comp, "x": round(x, 1), "y": round(y, 1), "w": round(HUB_W_, 1), "h": round(HUB_H_, 1), "t1": t1, "t2": texto}


def _aviso_lateral(pos, src):
    """Aviso da posição dos fans da lateral: aproximada (sem dado), preliminar (fotos do fabricante, sem confirmação) ou conferida."""
    if not pos or pos.get("frente_mm") is None or src is None:
        return ("FAN_LATERAL_APROX", tr("Fans da lateral: o fabricante só diz quantos cabem; a posição (metade da frente da área útil) "
                                        "foi desenhada de forma aproximada."))
    prec = f" (±{pos['precisao_mm']:g} mm)" if pos.get("precisao_mm") is not None else ""
    parede = {"oposta_ao_vidro": "; ficam na parede oposta ao vidro, atrás da bandeja, e sopram para o lado do vidro",
              "vidro": "; ficam no painel de vidro"}.get(pos.get("parede"), "")
    parede = tr(parede) if parede else parede
    base = tr("Fans da lateral: centro da coluna a {mm} mm do painel da frente{prec}{parede} (fonte: {id})",
              mm=f"{pos['frente_mm']:g}", prec=prec, parede=parede, id=src["id"])
    if src.get("tipo") == "pesquisa_fabricante" and src.get("confirmado_por") != "usuario":
        return ("FAN_LATERAL_PRELIMINAR", base + tr(". Posição PRELIMINAR, medida nas fotos do fabricante: confirme na peça."))
    return ("FAN_LATERAL_FONTE", base + ".")


def _fans_laterais(grupos: dict, D: float, teto: float, piso: float, rad_mid, pos=None, src=None):
    """Fans da lateral (círculos de contorno vistos de frente), em colunas. Sem `pos` (posição medida em fotos ou desenhos do
    fabricante), ficam na metade da frente da área útil, de forma aproximada.

    Cada coluna é preenchida de cima para baixo, da frente para trás; os fans de uma coluna se distribuem na altura livre.
    Com radiador na lateral, os fans ficam encostados (o radiador os envolve). Devolve (FanG, radiador|None, avisos)."""
    todos = [(mid, f) for mid in sorted(grupos) for f in grupos[mid]]
    t_max = max(f.tamanho or 120.0 for _, f in todos)
    com_rad = bool(rad_mid in grupos and any(f.no_radiador for f in grupos[rad_mid]))
    livre = piso - teto
    cap = max(1, int(livre // t_max))
    cols = -(-len(todos) // cap)
    avisos = [_aviso_lateral(pos, src)]
    if livre < t_max:
        avisos.append(("NAO_CABE", tr("Pelas medidas, um fan de {mm} mm na lateral não cabe na altura livre deste gabinete ({livre} mm). Confira o tamanho dos fans.",
                                      mm=f"{t_max:.0f}", livre=f"{livre:.0f}")))
    larg = cols * t_max
    if avisos[0][0] != "FAN_LATERAL_APROX":                # centro da coluna da frente a frente_mm do painel da frente
        x0 = min(D - pos["frente_mm"] - t_max / 2 - (cols - 1) * t_max, D - PAREDE - 2 - larg)
    else:
        x0 = min((D / 2 + D - PAREDE - 2) / 2 - larg / 2, D - PAREDE - 2 - larg)
    if x0 < PAREDE + 2:
        x0 = PAREDE + 2
        avisos.append(("NAO_CABE", tr("Pelas medidas, {n} fans na lateral ({mm} mm de largura) não cabem na metade da frente deste gabinete.",
                                      n=len(todos), mm=f"{larg:.0f}")))
    fans, caixas_rad = [], []
    for c in range(cols):
        col = todos[c * cap:(c + 1) * cap]
        cx = x0 + larg - t_max * (c + .5)                  # a primeira coluna é a da frente
        soma = sum(f.tamanho or 120.0 for _, f in col)
        sobra = livre - soma
        folga = 0.0 if (com_rad or sobra < 0) else sobra / (len(col) + 1)
        y = teto + (sobra / 2 if (com_rad or sobra < 0) else folga)
        for mid, f in col:
            t = f.tamanho or 120.0
            g = FanG(f, cx - t / 2, y, t, t, False, (0, 0), f.tamanho is None, _rotulo(f), lateral=True)
            fans.append(g)
            if com_rad and mid == rad_mid and f.no_radiador:
                caixas_rad.append(g.caixa)
            y += t + folga
    rad = None
    if caixas_rad:
        x0_, y0_ = min(c[0] for c in caixas_rad), min(c[1] for c in caixas_rad)
        x1_, y1_ = max(c[2] for c in caixas_rad), max(c[3] for c in caixas_rad)
        rad = {"mid": rad_mid, "local": "lateral", "x": x0_ - 7, "y": y0_ - 14, "w": x1_ - x0_ + 14, "h": y1_ - y0_ + 28,
               "tamanho": sum(c[3] - c[1] for c in caixas_rad), "n_fans": len(caixas_rad)}
    return fans, rad, avisos


def _verifs(cena):
    from .. import rules
    return rules.verificacoes(cena.build)


def _rotulo(f) -> str:
    if f.no_radiador or not f.tamanho:
        return f.rotulo
    return f"{f.rotulo} · {f.tamanho:g}"


# ---------------------------------------------------------------- peças em SVG

def fan_perfil(g: FanG, luz, fluxo, id_, k=1.0, obstaculos=(), caixas_rot=None):
    """Fan visto de lado (de perfil): moldura, cubo, sugestão das pás, faixa do LED e símbolo de fluxo de ar.
    Fan da lateral: círculo de contorno visto de frente (ver `_fan_lateral`)."""
    if g.lateral:
        return _fan_lateral(g, luz, fluxo, id_, k, obstaculos, caixas_rot)
    x, y, w, h = g.x, g.y, g.w, g.h
    marca_p = marca("peca", id_, id_)
    if g.tracejado:
        s = [f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="1.5" class="fantasma"{marca_p}/>']
    else:
        s = [f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="1.5" class="fp-mold"{marca_p}/>']
    seta = marca("seta", id_ + ".ar" if id_ else "", id_)
    onda = marca("seta", id_ + ".onda" if id_ else "", id_)
    cx, cy = x + w / 2, y + h / 2
    nx, ny = g.normal
    if g.vertical:
        s.append(f'<rect x="{x + 2}" y="{y + 6}" width="{w - 4}" height="{h - 12}" fill="url(#pas-v)" class="fp-pas"/>')
        s.append(f'<rect x="{x + w / 2 - 3}" y="{y + h / 2 - 12}" width="6" height="24" rx="1" class="fp-cubo"/>')
        for yy in (y + 2, y + h - 6):
            s.append(f'<rect x="{x}" y="{yy}" width="{w}" height="4" class="fp-canto"/>')
        if luz:
            lx = x + w - 2.2 if nx > 0 else x
            s.append(f'<rect x="{lx}" y="{y + 5}" width="2.2" height="{h - 10}" class="led-{luz}"/>')
        if fluxo == "entrada":
            if nx > 0:    # frente: seta aponta para dentro (esquerda), ondas por fora
                s.append(f'<path d="M{x + w + 16} {cy - 10} l-12 10 l12 10" class="ar entra"{seta}/>')
                s.append(ondas_ar(x + w + 20, cy, 24, "h", "frio", marca_=onda))
            else:         # traseira: seta aponta para dentro (direita)
                s.append(f'<path d="M{x - 16} {cy - 10} l12 10 l-12 10" class="ar entra"{seta}/>')
                s.append(ondas_ar(x - 20, cy, -24, "h", "frio", marca_=onda))
        elif fluxo == "saida":
            if nx > 0:
                s.append(f'<path d="M{x + w + 16} {cy - 10} l12 10 l-12 10" class="ar sai"{seta}/>')
                s.append(ondas_ar(x + w + 32, cy, 24, "h", "quente", marca_=onda))
            else:
                s.append(f'<path d="M{x - 16} {cy - 10} l-12 10 l12 10" class="ar sai"{seta}/>')
                s.append(ondas_ar(x - 32, cy, -24, "h", "quente", marca_=onda))
    else:
        s.append(f'<rect x="{x + 6}" y="{y + 2}" width="{w - 12}" height="{h - 4}" fill="url(#pas-h)" class="fp-pas"/>')
        s.append(f'<rect x="{x + w / 2 - 12}" y="{y + h / 2 - 3}" width="24" height="6" rx="1" class="fp-cubo"/>')
        for xx in (x + 2, x + w - 6):
            s.append(f'<rect x="{xx}" y="{y}" width="4" height="{h}" class="fp-canto"/>')
        if luz:
            s.append(f'<rect x="{x + 5}" y="{y + h - 2.2}" width="{w - 10}" height="2.2" class="led-{luz}"/>')
        if ny < 0:
            if fluxo == "saida":
                s.append(f'<path d="M{cx - 10} {y - 4} l10 -10 l10 10" class="ar sai"{seta}/>')
                s.append(ondas_ar(cx, _y_ondas_topo(y, fluxo), -24, "v", "quente", marca_=onda))
            elif fluxo == "entrada":
                s.append(f'<path d="M{cx - 10} {y - 14} l10 10 l10 -10" class="ar entra"{seta}/>')
                s.append(ondas_ar(cx, _y_ondas_topo(y, fluxo), -24, "v", "frio", marca_=onda))
        elif g.inferior:                  # no piso: o ar vem de baixo (ondas frias fora do gabinete) e sobe; saída: desce
            yb = y + h
            if fluxo == "saida":
                s.append(f'<path d="M{cx - 10} {yb + 4} l10 10 l10 -10" class="ar sai"{seta}/>')
                s.append(ondas_ar(cx, _y_ondas_piso(yb, g.piso, fluxo), 24, "v", "quente", marca_=onda))
            elif fluxo == "entrada":
                s.append(f'<path d="M{cx - 10} {yb + 14} l10 -10 l10 10" class="ar entra"{seta}/>')
                s.append(ondas_ar(cx, _y_ondas_piso(yb, g.piso, fluxo), 24, "v", "frio", marca_=onda))
    if g.rotulo:
        t_m = marca("texto", id_ + ".t" if id_ else "", id_, halo=True)
        comp_t = largura_texto(g.rotulo, 6 * k) * 1.1 + 2
        meia_t = 4.2 * k
        pos_t = None
        for f_ in (.5, .35, .65, .2, .8):                # desliza ao longo do fan até não encostar em outra peça
            if g.vertical:
                c_ = y + h * f_
                if c_ - comp_t / 2 < y or c_ + comp_t / 2 > y + h:
                    continue
                caixa_t = (cx - meia_t, c_ - comp_t / 2, cx + meia_t, c_ + comp_t / 2)
            else:
                c_ = x + w * f_
                if c_ - comp_t / 2 < x or c_ + comp_t / 2 > x + w:
                    continue
                caixa_t = (c_ - comp_t / 2, cy - meia_t, c_ + comp_t / 2, cy + meia_t)
            if not any(not (o[2] <= caixa_t[0] or o[0] >= caixa_t[2] or o[3] <= caixa_t[1] or o[1] >= caixa_t[3]) for o in obstaculos):
                pos_t = c_
                break
        if pos_t is not None:
            if g.vertical:
                s.append(f'<text x="{cx}" y="{pos_t + 2.2 * k}" class="rot" text-anchor="middle" transform="rotate(-90 {cx} {pos_t})"{t_m}>{e(g.rotulo)}</text>')
            else:
                s.append(f'<text x="{pos_t}" y="{cy + 2.2 * k}" class="rot" text-anchor="middle"{t_m}>{e(g.rotulo)}</text>')
    return "".join(s)


def _y_ondas_topo(y, sentido):
    return min(y - 18, -3) if sentido == "saida" else min(y - 26, -3) - 4


def _y_ondas_piso(yb, piso, sentido):
    """Onde começam as ondas de um fan do piso (espelho do topo): sempre fora do gabinete, abaixo do piso."""
    return max(yb + 18, piso + 3) if sentido == "saida" else max(yb + 26, piso + 3) + 4


def _escondido(g: FanG, x, y, folga=0.0):
    """O ponto (x, y) do fan da lateral fica atrás de alguma peça da frente (placa-mãe, placa de vídeo)?"""
    return any(o[0] - folga <= x <= o[2] + folga and o[1] - folga <= y <= o[3] + folga for o in g.oculto)


def _caixa_livre(g: FanG, caixa):
    return not any(not (o[2] <= caixa[0] or o[0] >= caixa[2] or o[3] <= caixa[1] or o[1] >= caixa[3]) for o in g.oculto)


def _pontos_dentro(g: FanG, margem, passo=2.0):
    """Pontos do círculo (até `margem` da borda), do centro para fora."""
    cx, cy = g.centro
    r = g.w / 2 - margem
    n = int(r // passo)
    pts = [(cx + i * passo, cy + j * passo) for i in range(-n, n + 1) for j in range(-n, n + 1) if math.hypot(i * passo, j * passo) <= r]
    return sorted(pts, key=lambda q: (math.hypot(q[0] - cx, q[1] - cy), q[1], q[0]))


def centro_simbolo(g: FanG):
    """Centro do símbolo ⊗/⊙: no centro do fan ou, se uma peça da frente o esconde, no ponto visível mais perto do centro."""
    if not g.oculto:
        return g.centro
    m = R_SIMBOLO + 1.5
    for x, y in _pontos_dentro(g, m + 2):
        if _caixa_livre(g, (x - m, y - m, x + m, y + m)):
            return x, y
    return g.centro


def _x_borda(g: FanG, lado, i=0, n=1):
    """x do ponto de saída de cabo na borda de cima/baixo do círculo, só na parte que aparece."""
    cx, cy = g.centro
    r = g.w / 2
    xs = [g.x + g.w * f / 40 for f in range(4, 37)]
    vis = [x for x in xs if not _escondido(g, x, cy + (-1 if lado == "cima" else 1) * math.sqrt(max(r * r - (x - cx) ** 2, 0.0)), 2.0)]
    if not vis:
        vis = xs
    lo, hi = min(vis), max(vis)
    return lo + (hi - lo) * (.3 + .4 * i / (n - 1) if n > 1 else .5)


def _lado_visivel(g: FanG, preferido):
    """Lado (cima/baixo) por onde o cabo sai: o preferido, se a borda dele aparece; senão o outro."""
    if not g.oculto:
        return preferido
    cx, cy = g.centro
    r = g.w / 2

    def aparece(lado):
        sinal = -1 if lado == "cima" else 1
        return any(not _escondido(g, g.x + g.w * f / 40, cy + sinal * math.sqrt(max(r * r - (g.x + g.w * f / 40 - cx) ** 2, 0.0)), 2.0)
                   for f in range(4, 37))
    outro = "baixo" if preferido == "cima" else "cima"
    return preferido if aparece(preferido) or not aparece(outro) else outro


def _fan_lateral(g: FanG, luz, fluxo, id_, k, obstaculos, caixas_rot=None):
    """Fan na lateral, entre quem olha e a placa: círculo de contorno (sem preencher, para não esconder a placa), visto de frente.
    O ar anda perpendicular ao papel, como em desenho técnico: ⊗ (cruz) = entrando no gabinete (frio), ⊙ (ponto) = saindo (quente)."""
    cx, cy = g.centro
    r = g.w / 2
    s = []
    if g.oculto:                     # a placa fica na frente: só a parte do fan fora das peças da frente aparece (máscara)
        cid = "rec-" + (id_ or f"fan{cx:g}-{cy:g}")
        x0, y0, lado = cx - r - 2, cy - r - 2, 2 * r + 4
        furos = "".join(f'<rect x="{o[0]:g}" y="{o[1]:g}" width="{o[2] - o[0]:g}" height="{o[3] - o[1]:g}" fill="#000"/>' for o in g.oculto)
        s.append(f'<mask id="{cid}" maskUnits="userSpaceOnUse" x="{x0:g}" y="{y0:g}" width="{lado:g}" height="{lado:g}">'
                 f'<rect x="{x0:g}" y="{y0:g}" width="{lado:g}" height="{lado:g}" fill="#fff"/>{furos}</mask><g mask="url(#{cid})">')
    s += [f'<circle cx="{cx:g}" cy="{cy:g}" r="{r:g}" class="{"fantasma" if g.tracejado else "fl-ext"}"{marca("peca", id_, id_, cont=True)}/>',   # contorno sem preencher: recipiente
          f'<circle cx="{cx:g}" cy="{cy:g}" r="{r * .88:.1f}" class="fl-int"/>',
          f'<circle cx="{cx:g}" cy="{cy:g}" r="{r * .2:.1f}" class="fl-int"/>']
    if luz:
        s.append(f'<circle cx="{cx:g}" cy="{cy:g}" r="{r * .94:.1f}" class="fl-led led-{luz}"/>')
    if g.oculto:
        s.append("</g>")
        obstaculos = list(obstaculos) + [(o[0] - 1.5, o[1] - 1.5, o[2] + 1.5, o[3] + 1.5) for o in g.oculto]   # rótulo só na parte visível
    simbolo = None
    if fluxo in ("entrada", "saida"):
        cls = "entra" if fluxo == "entrada" else "sai"
        cx0, cy0 = cx, cy
        cx, cy = centro_simbolo(g)
        a = R_SIMBOLO * .6
        s.append(f'<circle cx="{cx:g}" cy="{cy:g}" r="{R_SIMBOLO:g}" class="sim {cls}"{marca("seta", id_ + ".ar" if id_ else "", id_)}/>')
        if fluxo == "entrada":       # ⊗
            s.append(f'<path d="M{cx - a:.1f} {cy - a:.1f} L{cx + a:.1f} {cy + a:.1f} M{cx - a:.1f} {cy + a:.1f} L{cx + a:.1f} {cy - a:.1f}" class="sim {cls}"/>')
        else:                        # ⊙
            s.append(f'<circle cx="{cx:g}" cy="{cy:g}" r="2.3" class="sim-ponto {cls}"/>')
        simbolo = (cx - R_SIMBOLO - 1, cy - R_SIMBOLO - 1, cx + R_SIMBOLO + 1, cy + R_SIMBOLO + 1)
        cx, cy = cx0, cy0
    if g.rotulo:                     # rótulo dentro do círculo, fora do símbolo, deslizando até um lugar livre
        comp_t = largura_texto(g.rotulo, 6 * k) * 1.1 + 2
        meia_t = 4.2 * k
        obst = list(obstaculos) + ([simbolo] if simbolo else [])
        pos_t = None
        if g.oculto:
            for x_, y_ in _pontos_dentro(g, 1.0):
                caixa_t = (x_ - comp_t / 2, y_ - meia_t, x_ + comp_t / 2, y_ + meia_t)
                if max(math.hypot(px_ - cx, py_ - cy) for px_ in (caixa_t[0], caixa_t[2]) for py_ in (caixa_t[1], caixa_t[3])) > r - 1:
                    continue
                if not any(not (o[2] <= caixa_t[0] or o[0] >= caixa_t[2] or o[3] <= caixa_t[1] or o[1] >= caixa_t[3]) for o in obst):
                    pos_t = (x_, y_)
                    break
        for dy in (() if g.oculto else (R_SIMBOLO + meia_t + 3, -(R_SIMBOLO + meia_t + 3), r * .55, -r * .55, r * .7, -r * .7, 0.0)):
            for dx in (0.0, -r * .3, r * .3, -r * .5, r * .5, -r * .6, r * .6, -r * .65, r * .65):
                caixa_t = (cx + dx - comp_t / 2, cy + dy - meia_t, cx + dx + comp_t / 2, cy + dy + meia_t)
                if max(math.hypot(px_ - cx, py_ - cy) for px_ in (caixa_t[0], caixa_t[2]) for py_ in (caixa_t[1], caixa_t[3])) > r - 1:
                    continue
                if not any(not (o[2] <= caixa_t[0] or o[0] >= caixa_t[2] or o[3] <= caixa_t[1] or o[1] >= caixa_t[3]) for o in obst):
                    pos_t = (cx + dx, cy + dy)
                    break
            if pos_t:
                break
        if pos_t:
            if caixas_rot is not None:                # quem vem depois (números dos cabos) desvia do rótulo
                caixas_rot.append((pos_t[0] - comp_t / 2, pos_t[1] - meia_t, pos_t[0] + comp_t / 2, pos_t[1] + meia_t))
            t_m = marca("texto", id_ + ".t" if id_ else "", id_, halo=True)
            s.append(f'<text x="{pos_t[0]:.1f}" y="{pos_t[1] + 2.2 * k:.1f}" class="rot-l" text-anchor="middle"{t_m}>{e(g.rotulo)}</text>')
    return "".join(s)


def caixa_ondas(g: FanG, sentido):
    """Retângulo que o símbolo de ar ocupa fora da peça (para o viewBox)."""
    if sentido is None:
        return None
    x, y, w, h = g.x, g.y, g.w, g.h
    cx, cy = x + w / 2, y + h / 2
    nx, ny = g.normal
    if g.vertical:
        if nx > 0:
            return (x + w, cy - 12.4, x + w + (32 if sentido == "saida" else 20) + 24 + (0 if sentido == "saida" else 0), cy + 12.4)
        return (x - (32 if sentido == "saida" else 20) - 24, cy - 12.4, x, cy + 12.4)
    if ny < 0:
        return (cx - 12.4, _y_ondas_topo(y, sentido) - 24 - 2.4, cx + 12.4, y)
    if g.inferior:
        return (cx - 12.4, y + h, cx + 12.4, _y_ondas_piso(y + h, g.piso, sentido) + 24 + 2.4)
    return None


# ---------------------------------------------------------------- vista lateral

DEFS_FANS = ('<pattern id="pas-h" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">'
             '<rect width="6" height="6" fill="#2d343c"/><rect width="2.2" height="6" fill="#4b5664"/></pattern>'
             '<pattern id="pas-v" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(55)">'
             '<rect width="6" height="6" fill="#2d343c"/><rect width="2.2" height="6" fill="#4b5664"/></pattern>'
             '<pattern id="grade" width="4" height="3.6" patternUnits="userSpaceOnUse"><rect width="4" height="3.6" fill="#171b1f"/>'
             '<path d="M1 .4L3 .4L4 1.8L3 3.2L1 3.2L0 1.8Z" fill="#2a3138"/></pattern>')


def _livre(caixa, obst, folga=0.8):
    return not any(not (o[2] + folga <= caixa[0] or o[0] - folga >= caixa[2] or o[3] + folga <= caixa[1] or o[1] - folga >= caixa[3]) for o in obst)


ENTRELINHA = 1.45                       # rótulo de várias linhas (fonte): folga para a fonte da tela, um pouco mais alta


def _achar_bloco(linhas, k, regiao, obst, passo=3.0):
    """Primeiro lugar livre para um bloco de linhas de texto (texto, tamanho da fonte em mm) dentro de `regiao`
    (x0, y0, x1, y1). Devolve (x, y_do_topo) ou None. Ordem de busca: de cima para baixo, da esquerda para a direita."""
    larg = max(largura_texto(t, fs * k) * 1.1 for t, fs in linhas) + 2
    alt = sum(fs * k * ENTRELINHA for _, fs in linhas) + 1.5
    y = regiao[1]
    while y + alt <= regiao[3] + 1e-6:
        x = regiao[0]
        while x + larg <= regiao[2] + 1e-6:
            if _livre((x, y, x + larg, y + alt), obst):
                return x, y
            x += passo
        y += passo
    return None


def _texto_rad(rad, geo) -> str:
    """Rótulo do radiador (peça sem medida oficial). Na lateral e no piso o aviso de ficha entra no próprio rótulo."""
    if geo.fora_da_ficha and rad["local"] in ("lateral", "inferior"):
        return tr("radiador {tam} · fora da ficha do fabricante", tam=f"{rad['tamanho']:g}")
    return tr("radiador {tam} · medida não informada", tam=f"{rad['tamanho']:g}")


def _pos_texto_rad(rt, tx, cyr, rad, geo, k):
    """Onde vai o rótulo do radiador do topo ou do piso: [(y da 1ª linha, linhas)].

    O normal é uma linha no meio do radiador. Num gabinete grande (escala menor) o texto fica mais largo que o vão entre
    as setas de ar dos fans presos no radiador: então ele quebra em duas linhas no mesmo vão; se não couber, fica só
    "radiador {tam}" (o contorno tracejado e a nota da figura já dizem que a medida não é oficial); por último desce
    para logo abaixo dos fans, longe das setas."""
    tam = 5.2 * k
    setas = []                                          # setas de ar (cx ± 11) e corpo dos fans presos no radiador
    for g_ in geo.fans:
        if g_.lateral or g_.vertical or not (rad["x"] - 1 <= g_.centro[0] <= rad["x"] + rad["w"] + 1):
            continue
        if abs(g_.centro[1] - cyr) > rad["h"] / 2 + g_.h + 2:
            continue
        setas.append((g_.centro[0] - 11, g_.y - 15, g_.centro[0] + 11, g_.y - 2))
        setas.append((g_.x, g_.y, g_.x + g_.w, g_.y + g_.h))

    def cabe(linhas, y0):
        larg = max(largura_texto(l_, tam) for l_ in linhas) * 1.1
        caixa = (tx - larg / 2, y0 - tam, tx + larg / 2, y0 + 5.6 * k * (len(linhas) - 1) + 2 * k)
        return not any(not (o[2] <= caixa[0] or o[0] >= caixa[2] or o[3] <= caixa[1] or o[1] >= caixa[3]) for o in setas)

    um = [rt]
    if cabe(um, cyr + 2.5 * k):
        return [(cyr + 2.5 * k, um)]
    if " · " in rt:
        dois = rt.split(" · ", 1)
        if cabe(dois, cyr - 0.3 * k):
            return [(cyr - 0.3 * k, dois)]
        curto = [dois[0]]
        if cabe(curto, cyr + 2.5 * k):
            return [(cyr + 2.5 * k, curto)]
    fundo = max([g_.y + g_.h for g_ in geo.fans if not g_.lateral and abs(g_.centro[1] - cyr) <= rad["h"] / 2 + g_.h + 2]
                + [rad["y"] + rad["h"]])
    if rad["local"] == "inferior":                      # no piso os fans ficam em cima: o texto sobe
        topo = min([g_.y for g_ in geo.fans if not g_.lateral and abs(g_.centro[1] - cyr) <= rad["h"] / 2 + g_.h + 2]
                   + [rad["y"]])
        return [(topo - 4 * k, um)]
    return [(fundo + 7 * k, um)]


class Vista:
    """Uma vista lateral (uma camada). `desenhar` devolve (conteúdo SVG, caixa, informações)."""

    def __init__(self, cena: Cena, geo: Geo, camada: str, k: float = 1.0):
        self.cena, self.geo, self.camada, self.k = cena, geo, camada, k
        self.itens = [it for it in cena.itens if camada in it.camadas]
        self._rotas: dict = {}
        self.escolhido: int | None = None       # índice do arranjo que passou na camada rápida (None = formato de segurança)
        self.defeitos: list = []

    # ---------------------------------------------------------- pontos de origem e destino
    def lado_entrada(self, ref):
        """Borda da placa mais perto do conector: é por ela que o cabo chega."""
        x, y = self.geo.PT[ref]
        px, py, pw, ph = self.geo.placa
        dist = {"cima": y - py, "baixo": py + ph - y, "esq": x - px, "dir": px + pw - x}
        return min(dist, key=dist.get)

    def _fans_de(self, comp_id):
        return [g for g in self.geo.fans if g.fan.comp["id"] == comp_id]

    def _alvo(self, comp_id):
        """Peça do gabinete que representa o componente: (tipo, objeto) ou None se não tem posição."""
        c = self.cena.comps.get(comp_id)
        if c is None:
            return None
        t, geo = c["tipo"], self.geo
        if t == "fonte" and geo.fonte:
            return ("fonte", geo.fonte)
        if t == "gabinete" and geo.painel:
            return ("painel", geo.painel)
        if t in ("bomba", "cooler_ar") and geo.bomba:
            return ("bomba", geo.bomba)
        if t == "placa_video" and geo.gpu:
            return ("gpu", geo.gpu)
        if t == "controladora" and geo.hub and geo.hub["comp"]["id"] == comp_id:
            return ("hub", geo.hub)
        if t == "botao" and geo.painel and geo.hub:          # o botão de LED fica no painel do gabinete
            return ("painel", geo.painel)
        fans = self._fans_de(comp_id)
        if len(fans) == 1:
            return ("fan", fans[0])
        if fans:
            return ("grupo", fans)
        return None

    def pedidos(self, arranjo):
        """Cada ligação desenhável vira um (ou mais) pedidos ao roteador. Devolve (pedidos, retas, não desenhados)."""
        geo, cena = self.geo, self.cena
        ped, retas, soltos = [], [], []
        for it in self.itens:
            if it.tipo != "cabo":
                continue
            for j, cx in enumerate(it.conexoes):
                o = (cx["origem"]["componente"], cx["origem"]["porta"])
                d = (cx["destino"]["componente"], cx["destino"]["porta"])
                pid = f"cabo{it.n}" + ("" if j == 0 else chr(ord("a") + j - 1))
                co, cd = cena.comps.get(o[0]), cena.comps.get(d[0])
                if co is None or cd is None:
                    continue
                base = dict(id=pid, n=it.n, cadeia_idx=j, classe=it.classe, ref_alvo=None, item=it)
                if cd["tipo"] == "placa_mae":
                    origem = self._alvo(o[0])
                    if d not in geo.PT:
                        soltos.append((it, tr("o conector não tem posição na placa")))
                    elif origem is None or origem[0] == "grupo":
                        soltos.append((it, tr("{peca} não tem posição no gabinete", peca=nome_curto(co))))
                    else:
                        ped.append(dict(base, origem=origem, chega=geo.PT[d], chega_dir=self.lado_entrada(d), ref_alvo=d))
                elif cd["tipo"] == "placa_video":
                    origem = self._alvo(o[0])
                    if geo.gpu is None or d not in geo.gpu["energia"]:
                        soltos.append((it, tr("a placa de vídeo não tem posição no gabinete")))
                    elif origem is None or origem[0] == "grupo":
                        soltos.append((it, tr("{peca} não tem posição no gabinete", peca=nome_curto(co))))
                    else:
                        ped.append(dict(base, origem=origem, chega=geo.gpu["energia"][d], chega_dir="cima", gpu=True))
                elif co["tipo"] == "fonte" or cd["tipo"] == "fonte":
                    # cabo entre a fonte e uma peça (ex.: Molex do chicote dos fans): a fonte é a origem do traçado
                    outro = self._alvo(o[0] if cd["tipo"] == "fonte" else d[0])
                    if outro is None or geo.fonte is None or outro[0] in ("placa", "gpu"):
                        soltos.append((it, tr("a peça não tem posição no gabinete")))
                    elif outro[0] == "grupo":
                        for gi, g in enumerate(_grupos_por_montagem(outro[1])):
                            pr = dict(base, id=pid + "b" * gi, origem=("fonte", geo.fonte), destino_fan=g)
                            pr["chega"], pr["chega_dir"] = _borda_fan(g)
                            ped.append(pr)
                    elif outro[0] == "fan":
                        pr = dict(base, origem=("fonte", geo.fonte), destino_fan=outro[1])
                        pr["chega"], pr["chega_dir"] = _borda_fan(outro[1])
                        ped.append(pr)
                    elif outro[0] == "hub":
                        ped.append(dict(base, origem=("fonte", geo.fonte), hub_destino=True))
                    else:
                        soltos.append((it, "a peça não tem ponto de ligação no desenho"))
                else:                                        # elo de cadeia entre duas peças (ex.: ARGB de fan para fan)
                    a_o, a_d = self._alvo(o[0]), self._alvo(d[0])
                    if a_o is None or a_d is None or a_o[0] in ("grupo", "gpu") or a_d[0] in ("grupo", "gpu"):
                        soltos.append((it, tr("uma das peças da cadeia não tem posição no gabinete")))
                    elif a_o[0] == "fan" and a_d[0] == "fan" and _vizinhos(a_o[1], a_d[1]):
                        retas.append((pid, it, _reta_entre(a_o[1], a_d[1])))
                    elif a_o[0] == "fan" and a_d[0] == "fan" and _vizinhos_lateral(a_o[1], a_d[1]):
                        retas.append((pid, it, _reta_lateral(a_o[1], a_d[1])))
                    elif a_d[0] == "hub":
                        ped.append(dict(base, origem=a_o, hub_destino=True))
                    else:
                        ponto, lado = _chegada_em(a_d)
                        if ponto is None:
                            soltos.append((it, "a peça não tem ponto de ligação no desenho"))
                        else:
                            ped.append(dict(base, origem=a_o, chega=ponto, chega_dir=lado))
        if geo.hub:
            _chegadas_no_hub(ped, geo.hub)
        return self._ancorar(ped, arranjo), retas, soltos

    def _ancorar(self, ped, arranjo):
        """Lado de saída pela posição da peça; saídas vizinhas de uma mesma peça ordenadas pelo destino."""
        limiar, ordem = arranjo["limiar"], arranjo["ord"]
        grupos: dict = {}
        for p in ped:
            tipo, obj = p["origem"]
            p["sai_dir"] = _lado_saida(tipo, obj, p["chega"], limiar)
            grupos.setdefault((tipo, id(obj), p["sai_dir"]), []).append(p)
        for (_, _, lado), lista in grupos.items():
            eixo = 0 if lado in ("cima", "baixo") else 1
            lista.sort(key=lambda p: (ordem * p["chega"][eixo], p["id"]))
            for i, p in enumerate(lista):
                p["sai"], p["toco"] = _ancora_saida(*p["origem"], lado, i, len(lista))
        return ped

    # ---------------------------------------------------------- desenho
    def _roteamento(self, indice, arranjo, proibidas, area):
        if indice not in self._rotas:
            ped, retas, soltos = self.pedidos(arranjo)
            rotas, sobra = ({}, 0)
            if ped:
                placa = self.geo.placa
                atrator = ((placa[0] - 6, placa[1] - 6, placa[0] + placa[2] + 6, placa[1] + placa[3] + 6), 0.04)
                rotas, sobra = rotear([dict(id=p["id"], sai=p["sai"], sai_dir=p["sai_dir"], chega=p["chega"],
                                            chega_dir=p["chega_dir"], toco=p["toco"]) for p in ped], area, proibidas, atrator=atrator)
                sem = [p for p in ped if p["id"] not in rotas]
                if sem:                                  # nenhum caminho livre: vira cabo não desenhado (a tabela segue valendo)
                    vistos = {id(it) for it, _ in soltos}
                    for pd in sem:
                        if id(pd["item"]) not in vistos:
                            vistos.add(id(pd["item"]))
                            soltos = soltos + [(pd["item"], tr("o desenho não achou caminho livre para este cabo"))]
                    ped = [p for p in ped if p["id"] in rotas]
            self._rotas[indice] = (ped, retas, soltos, rotas, sobra)
        return self._rotas[indice]

    def desenhar(self, p: str = "", indice: int = 0, seguro: bool = False):
        """Conteúdo SVG (sem a tag <svg>), caixa (x0, y0, x1, y1) e informações. `p` = prefixo dos data-id."""
        cena, geo, k = self.cena, self.geo, self.k
        arranjo = ARRANJOS[indice]
        D, H = geo.D, geo.H
        usados: dict = {}
        bbox = [0.0, 0.0, D, H]

        def ext(x0, y0, x1, y1):
            bbox[0], bbox[1], bbox[2], bbox[3] = min(bbox[0], x0), min(bbox[1], y0), max(bbox[2], x1), max(bbox[3], y1)

        def nid(base):
            if not p:
                return ""
            base = re.sub(r"[^A-Za-z0-9_.-]", "-", base)
            usados[base] = usados.get(base, 0) + 1
            return f"{p}{base}" if usados[base] == 1 else f"{p}{base}.{usados[base]}"

        def mk(v, base, dono=None, halo=False, cont=False):
            return marca(v, nid(base), (p + dono) if dono else None, halo, cont) if p else ""

        s: list[str] = []
        gcls = "gab" + ("" if geo.caixa_conhecida else " aprox")
        s.append(f'<rect x="0" y="0" width="{D:g}" height="{H:g}" rx="6" class="{gcls}"{mk("peca", "gabinete", "gabinete", cont=True)}/>')
        s.append(f'<rect x="{PAREDE:g}" y="{PAREDE:g}" width="{D - 2 * PAREDE:g}" height="{H - 2 * PAREDE:g}" rx="3" class="gab-in"/>')
        ocupado = [g.caixa for g in geo.fans] + [c for c in (caixa_ondas(g, g.fan.sentido) for g in geo.fans) if c]
        if geo.radiador:
            ocupado.append((geo.radiador["x"], geo.radiador["y"], geo.radiador["x"] + geo.radiador["w"], geo.radiador["y"] + geo.radiador["h"]))
        if geo.painel:
            x0_, y0_, w_, h_ = geo.painel
            ocupado.append((x0_, y0_, x0_ + w_, y0_ + h_))

        def cota(texto, x, y, ancora, base):
            """Rótulo do gabinete: no canto de cima se estiver livre; senão logo abaixo do gabinete (fora da peça)."""
            larg = largura_texto(texto, 5.5 * k) * 1.1
            x0 = x if ancora == "start" else (x - larg if ancora == "end" else x - larg / 2)

            def bate(x0_, y_):
                return any(not (c[2] <= x0_ - .5 or c[0] >= x0_ + larg + .5 or c[3] <= y_ - 6.6 * k or c[1] >= y_ + 1.5) for c in ocupado)
            if bate(x0, y):
                # abaixo do gabinete; se as ondas de um fan do piso estiverem lá, desliza para o lado (e depois para baixo)
                passo_x = 6.0 * (1 if ancora == "start" else -1)
                cands = [(x0 + i_ * passo_x, H + 12 * k + j_ * 8 * k) for j_ in range(6) for i_ in range(12)]
                cands = [(cx_, cy_) for cx_, cy_ in cands if 0 <= cx_ and cx_ + larg <= D] or [(x0, H + 12 * k)]
                x0, y = next(((cx_, cy_) for cx_, cy_ in cands if not bate(cx_, cy_)), cands[0])
                x = x0 if ancora == "start" else (x0 + larg if ancora == "end" else x0 + larg / 2)
                ext(x0, y - 6.6 * k, x0 + larg, y + 1.5)
            ocupado.append((x0, y - 6.6 * k, x0 + larg, y + 1.5))       # os rótulos que vêm depois (fonte) desviam dele
            return f'<text x="{x:g}" y="{y:g}" class="cota"{"" if ancora == "start" else f" text-anchor=" + chr(34) + ancora + chr(34)}{mk("texto", base, "gabinete", True)}>{e(texto)}</text>'
        y_cota = PAREDE + 12 * k
        s.append(cota(tr("TRASEIRA"), 4 + 8 * k, y_cota, "start", "cota.traseira") + cota(tr("FRENTE"), D - 4 - 8 * k, y_cota, "end", "cota.frente"))
        if not geo.caixa_conhecida:
            s.append(cota(tr("gabinete: medida não informada"), D / 2, y_cota, "middle", "cota.aprox"))
        if geo.shroud_y is not None:
            sy = geo.shroud_y
            s.append(f'<line x1="{PAREDE:g}" y1="{sy:g}" x2="{D - PAREDE:g}" y2="{sy:g}" class="shroud"/>')
            fonte = geo.fonte
            txt_shroud = tr("SHROUD")
            larg_s = largura_texto(txt_shroud, 5.5 * k) * 1.1
            x_ini = (fonte["x"] + fonte["w"] + 8) if fonte else 160
            for tx in [x_ini + 6.0 * i_ for i_ in range(int(max(0.0, D - PAREDE - larg_s - x_ini) // 6) + 1)]:
                cx_ = (tx, sy + 10 * k - 6.6 * k, tx + larg_s, sy + 10 * k + 1.5)
                if _livre(cx_, ocupado):            # fans e ondas do piso: o rótulo procura outro lugar na linha (ou some)
                    ocupado.append(cx_)
                    s.append(f'<text x="{tx:g}" y="{sy + 10 * k:g}" class="cota"{mk("texto", "cota.shroud", "gabinete", True)}>{e(txt_shroud)}</text>')
                    break

        # ---- placa-mãe: desenho do manual (ou retângulo esquemático) na posição e escala do form factor
        px, py, pw, ph = geo.placa
        if cena.placa is not None:
            s.append(f'<rect x="{px:g}" y="{py:g}" width="{pw:g}" height="{ph:g}" class="placa-fundo{"" if geo.placa_conhecida else " aprox"}"{mk("arte", "placa.fundo", "placa")}/>')
            if geo.arte is not None:
                tx, ty = px - geo.arte.contorno[0] * geo.arte.k, py - geo.arte.contorno[1] * geo.arte.k
                s.append(f'<use href="#arte-mm" transform="translate({tx:.2f} {ty:.2f}) scale({geo.arte.k:.5f})"{mk("arte", "placa.arte", "placa")}/>')
            else:
                for ref, c in cena.conectores.items():
                    if c.esquematico and c.x is not None:
                        s.append(f'<rect x="{px + c.x - 3:.1f}" y="{py + c.y - 3:.1f}" width="6" height="6" rx="1" class="bloco-mini"{mk("arte", "placa.bloco." + ref[1], "placa")}/>')

        # ---- fonte no shroud
        fonte = geo.fonte
        if fonte and fonte.get("atras"):          # câmara dupla: contorno tracejado (linha escondida), por cima da placa
            s.append(f'<rect x="{fonte["x"]:g}" y="{fonte["y"]:g}" width="{fonte["w"]:g}" height="{fonte["h"]:g}" rx="3" class="fonte-atras"'
                     f'{mk("arte", "fonte", "fonte")}/>')
        if geo.hub:                               # controladora atrás da bandeja: contorno tracejado e nome dentro
            hb = geo.hub
            s.append(f'<rect x="{hb["x"]:g}" y="{hb["y"]:g}" width="{hb["w"]:g}" height="{hb["h"]:g}" rx="2" class="fonte-atras"'
                     f'{mk("arte", "hub", "hub")}/>')
        rot_fonte_fora = False
        if fonte and not fonte.get("atras"):
            fx, fy, fw, fh = fonte["x"], fonte["y"], fonte["w"], fonte["h"]
            cls = "fonte" + (" tracejada" if fonte["tracejada"] else "")
            # o rótulo cabe dentro da fonte? (em escala pequena, k grande, o texto passa da fonte e invade o vizinho)
            cx_t = [(fx + 59, fy + 22 + 8 * k - 6.5 * k, fx + 61 + largura_texto(fonte["t1"], 6.5 * k) * 1.1, fy + 22 + 8 * k + 1.5)]
            if fonte["t2"]:
                cx_t.append((fx + 59, fy + 22 + 18 * k - 5.5 * k, fx + 61 + largura_texto(fonte["t2"], 5.5 * k) * 1.1, fy + 22 + 18 * k + 1.5))
            rot_fonte_fora = any(c[2] > fx + fw - 2 or c[3] > fy + fh - 2 or not _livre(c, ocupado, 0.3) for c in cx_t)
        if fonte and not fonte.get("atras") and rot_fonte_fora:
            s.append(f'<rect x="{fx:g}" y="{fy:g}" width="{fw:g}" height="{fh:g}" rx="3" class="{cls}"{mk("peca", "fonte", "fonte")}/>'
                     f'<rect x="{fx + 8:g}" y="{fy + 8:g}" width="44" height="{fh - 16:g}" fill="url(#grade)" class="fonte-g"/>')
        elif fonte and not fonte.get("atras"):
            s.append(f'<rect x="{fx:g}" y="{fy:g}" width="{fw:g}" height="{fh:g}" rx="3" class="{cls}"{mk("peca", "fonte", "fonte")}/>'
                     f'<rect x="{fx + 8:g}" y="{fy + 8:g}" width="44" height="{fh - 16:g}" fill="url(#grade)" class="fonte-g"/>'
                     f'<text x="{fx + 60:g}" y="{fy + 22 + 8 * k:g}" class="rot-c"{mk("texto", "fonte.t1", "fonte", True)}>{e(fonte["t1"])}</text>'
                     + (f'<text x="{fx + 60:g}" y="{fy + 22 + 18 * k:g}" class="rot-c2"{mk("texto", "fonte.t2", "fonte", True)}>{e(fonte["t2"])}</text>' if fonte["t2"] else ""))

        # ---- placa de vídeo no slot (vista de cima do card: comprimento x espessura)
        gpu = geo.gpu
        gpu_tx = None
        if gpu:
            larg_t = largura_texto(gpu["rotulo"], 6 * k) * 1.1
            obst = []
            if geo.bomba:
                obst.append(_cx_bomba(geo.bomba))
            if self.camada == "led":
                obst += [(x_ - 6, y_ - 6, x_ + 6, y_ + 6) for ref_, (x_, y_) in geo.PT.items() if cena.portas[ref_]["tipo"] in ("argb_3pin_5v", "rgb_4pin_12v")]
            obst += [g_.caixa for g_ in geo.fans if g_.lateral or g_.inferior]
            textos = [gpu["rotulo"]]
            if " · " in gpu["rotulo"]:
                textos.append(gpu["rotulo"].split(" · ")[0])
            textos.append(" ".join(gpu["rotulo"].split(" · ")[0].split()[-3:]))
            gpu_rot, gpu_ty = None, None
            dentro_y = gpu["y"] + gpu["h"] / 2 + 2.5 * k
            for txt in dict.fromkeys(textos):                     # do mais completo ao mais curto
                lt_ = largura_texto(txt, 6 * k) * 1.1
                if lt_ > gpu["w"] - 6:
                    continue
                for ty_ in (dentro_y,):
                    for f_ in (.5, .62, .38, .74, .26, .86, .14):
                        c_ = min(max(gpu["x"] + gpu["w"] * f_, gpu["x"] + lt_ / 2 + 3), gpu["x"] + gpu["w"] - lt_ / 2 - 3)
                        caixa_t = (c_ - lt_ / 2 - 1, ty_ - 6.8 * k - 1, c_ + lt_ / 2 + 1, ty_ + 2 * k + 1)   # caixa da fonte inteira (em-box) + folga
                        if not any(not (o[2] <= caixa_t[0] or o[0] >= caixa_t[2] or o[3] <= caixa_t[1] or o[1] >= caixa_t[3]) for o in obst):
                            gpu_tx, gpu_ty, gpu_rot = c_, ty_, txt
                            break
                    if gpu_rot:
                        break
                if gpu_rot:
                    break
        if gpu:
            gx, gy, gw, gh = gpu["x"], gpu["y"], gpu["w"], gpu["h"]
            cls = "gpu" + (" tracejada" if gpu["tracejada"] else "")
            s.append(f'<g class="{cls}"><rect x="{gx:g}" y="{gy:g}" width="{gw:g}" height="{gh:g}" rx="2.5"{mk("peca", "gpu", "gpu")}/>'
                     f'<rect x="{gx - 3:g}" y="{gy - 4:g}" width="4" height="{gh + 8:g}" class="gpu-b"{mk("peca", "gpu.suporte", "gpu")}/>'
                     + (f'<text x="{gpu_tx:g}" y="{gpu_ty:g}" text-anchor="middle"{mk("texto", "gpu.t", "gpu", True)}>{e(gpu_rot)}</text>' if gpu_rot else "")
                     + '</g>')
            for (ref, (ex_, ey_)) in gpu["energia"].items():
                s.append(f'<rect x="{ex_ - 8:g}" y="{ey_ - 3:g}" width="16" height="5" rx="1" class="gpu-p"{mk("peca", "gpu.energia" if ref == next(iter(gpu["energia"])) else "gpu.energia." + ref[1], "gpu")}/>')
            ext(gx - 3, gy - 4, gx + gw, gy + gh + 4)

        # ---- fans e radiador
        rad = geo.radiador
        if rad:
            rt = _texto_rad(rad, geo)
            s.append(f'<rect x="{rad["x"]:g}" y="{rad["y"]:g}" width="{rad["w"]:g}" height="{rad["h"]:g}" rx="2" class="desconhecido"{mk("peca", "radiador", "radiador", cont=rad["local"] == "lateral")}/>')   # na lateral só contorna os fans (sem preencher): é recipiente
            cxr, cyr = rad["x"] + rad["w"] / 2, rad["y"] + rad["h"] / 2
            presos = []
            if rad["local"] in ("topo", "inferior"):
                # número ímpar de fans: o do meio põe a seta de ar no centro; o texto vai para o vão entre os dois
                # fans mais perto do centro (com número par, o centro já é um vão: nada muda)
                presos = sorted(g_.centro[0] for g_ in geo.fans if not g_.lateral and not g_.vertical
                                and rad["x"] - 1 <= g_.centro[0] <= rad["x"] + rad["w"] + 1
                                and abs(g_.centro[1] - cyr) <= rad["h"] / 2 + g_.h + 2)
                tx = cxr
                if len(presos) >= 3 and len(presos) % 2 == 1:
                    meio = len(presos) // 2
                    tx = (presos[meio - 1] + presos[meio]) / 2
                for ty_, linhas in _pos_texto_rad(rt, tx, cyr, rad, geo, k):
                    if len(linhas) == 1:
                        s.append(f'<text x="{tx:g}" y="{ty_:g}" class="rot-d" text-anchor="middle"{mk("texto", "radiador.t", "radiador", True)}>{e(linhas[0])}</text>')
                    else:
                        s.append(f'<text x="{tx:g}" y="{ty_:g}" class="rot-d" text-anchor="middle"{mk("texto", "radiador.t", "radiador", True)}>'
                                 + "".join(f'<tspan x="{tx:g}" dy="{0 if i == 0 else 5.6 * k:g}">{e(l_)}</tspan>' for i, l_ in enumerate(linhas))
                                 + '</text>')
            elif rad["local"] == "lateral":            # na margem de cima do retângulo, acima do primeiro fan
                s.append(f'<text x="{cxr:g}" y="{rad["y"] + 3 + 5.2 * k:g}" class="rot-d" text-anchor="middle"{mk("texto", "radiador.t", "radiador", True)}>{e(rt)}</text>')
            else:
                s.append(f'<text x="{cxr:g}" y="{cyr + 2.5 * k:g}" class="rot-d" text-anchor="middle" transform="rotate(-90 {cxr:g} {cyr:g})"{mk("texto", "radiador.t", "radiador", True)}>{e(rt)}</text>')
            if geo.fora_da_ficha and rad["local"] not in ("lateral", "inferior"):
                ay = rad["y"] + rad["h"] + 14 if rad["local"] != "topo" else rad["y"] + rad["h"] + 30
                if rad["local"] == "topo":                 # abaixo dos fans presos no radiador, sem encostar neles
                    fundo = [g_.caixa[3] for g_ in geo.fans if not g_.lateral and g_.caixa[1] < rad["y"] + rad["h"] + 40]
                    if fundo:
                        ay = max(ay, max(fundo) + 12 * k)
                # radiador de 3 fans ou mais (360 mm): a bomba e as mangueiras ficam embaixo do meio; com 2 fans o
                # centro já é livre e o desenho fica como sempre foi
                ax = _x_livre_do_aviso(cxr, ay, rad, geo, k) if len(presos) >= 3 else cxr
                s.append(f'<text x="{ax:g}" y="{ay:g}" class="aviso" text-anchor="middle"{mk("texto", "radiador.aviso", "radiador", True)}>{e(tr("fora da ficha do fabricante"))}</text>')
            ext(rad["x"], rad["y"], rad["x"] + rad["w"], rad["y"] + rad["h"])
        obst_rot = []                                              # peças em que o rótulo de um fan não pode encostar
        if geo.gpu:
            gg = geo.gpu
            obst_rot += [(gg["x"] - 4, gg["y"] - 5, gg["x"] + gg["w"], gg["y"] + gg["h"] + 1)]
        if geo.fonte and not geo.fonte.get("atras"):
            ff = geo.fonte
            obst_rot.append((ff["x"], ff["y"], ff["x"] + ff["w"], ff["y"] + ff["h"]))
        if geo.bomba:
            obst_rot.append(_cx_bomba(geo.bomba))
        rot_laterais: list = []                    # rótulos dentro dos fans da lateral (peça transparente)
        # pontas dos cabos (o ponto e o número de cada cabo nascem ali): o rótulo do fan desliza para longe delas
        for p_ in self.pedidos(arranjo)[0]:
            for xy_ in (p_.get("sai"), p_.get("chega")):
                if xy_:
                    obst_rot.append((xy_[0] - 3.5, xy_[1] - 3.5, xy_[0] + 3.5, xy_[1] + 3.5))
        for g in geo.fans:
            f = g.fan
            outros = obst_rot + [o.caixa for o in geo.fans if o is not g]
            s.append(fan_perfil(g, f.luz, f.sentido, nid(f"fan.{f.rotulo}"), k, outros, rot_laterais))
            cb = caixa_ondas(g, f.sentido)
            if cb:
                ext(*cb)
            ext(*g.caixa)

        # ---- bomba sobre o socket e mangueiras
        bomba = geo.bomba
        if bomba:
            bx, by, l2 = bomba["x"], bomba["y"], bomba["lado"] / 2
            if bomba.get("fit"):
                fx_, fy_ = bomba["fit"]
                for (d0x, d0y), (c1x, c1y), dx1, dy_ctrl in ((_MANG1[0], _MANG1[1], 0, 60), (_MANG2[0], _MANG2[1], 6, 70)):
                    sc = l2 / 30
                    s.append(f'<path d="M{bx + d0x * sc:.1f} {by + d0y * sc:.1f} C{bx + c1x * sc:.1f} {by + c1y * sc:.1f} {fx_ + dx1:.1f} {fy_ + dy_ctrl:.1f} {fx_ + dx1:.1f} {fy_:.1f}" class="mang"{mk("peca", "bomba.mang", "bomba")}/>')
            if bomba.get("torre"):
                # air cooler de torre: aletas (dissipador) + fan de perfil na frente, soprando para a traseira
                x0_, y0_, x1_, y1_ = _cx_bomba(bomba)
                xa_ = (x0_ + x1_ - FAN_TORRE) / 2
                s.append(f'<rect x="{x0_:g}" y="{y0_:g}" width="{x1_ - x0_ - FAN_TORRE:g}" height="{y1_ - y0_:g}" rx="3" class="torre{" desconhecido" if bomba["tracejada"] else ""}"{mk("peca", "bomba", "bomba")}/>'
                         f'<rect x="{x1_ - FAN_TORRE:g}" y="{y0_:g}" width="{FAN_TORRE:g}" height="{y1_ - y0_:g}" rx="1.5" class="fp-mold"{mk("peca", "bomba.fan", "bomba")}/>'
                         f'<text x="{xa_:g}" y="{bomba["y"] + 2 * k:g}" class="rot" text-anchor="middle" transform="rotate(-90 {xa_:g} {bomba["y"]:g})"{mk("texto", "bomba.t", "bomba", True)}>{e(_rot_bomba(bomba, k))}</text>')
        if bomba and not bomba.get("torre"):
            cls = "bomba" + (" desconhecido" if bomba["tracejada"] else "")
            argb = "argb" == (bomba["comp"].get("iluminacao"))
            rot = _rot_bomba(bomba, k)
            s.append(f'<rect x="{bx - l2:g}" y="{by - l2:g}" width="{2 * l2:g}" height="{2 * l2:g}" rx="10" class="{cls}"{mk("peca", "bomba", "bomba")}/>'
                     + (f'<circle cx="{bx:g}" cy="{by:g}" r="{l2 * .73:.1f}" class="led-argb-anel"/>' if argb else "")
                     + f'<circle cx="{bx:g}" cy="{by:g}" r="{l2 * .53:.1f}" class="bomba-f"/>'
                     f'<text x="{bx:g}" y="{by + 2 * k:g}" class="rot" text-anchor="middle"{mk("texto", "bomba.t", "bomba", True)}>{e(rot)}</text>')

        # ---- rótulo da fonte atrás da bandeja: primeiro lugar livre dentro do contorno (senão, logo abaixo do gabinete)
        psu_caixas: list = []
        if fonte and (fonte.get("atras") or rot_fonte_fora):
            obst_f = [c for c in ocupado]
            obst_f += [(x_ - 5, y_ - 5, x_ + 5, y_ + 5) for _r, (x_, y_) in geo.PT.items()]
            if gpu:
                obst_f.append((gpu["x"] - 4, gpu["y"] - 5, gpu["x"] + gpu["w"], gpu["y"] + gpu["h"] + 1))
                obst_f += [(ex_ - 8, ey_ - 3, ex_ + 8, ey_ + 2) for ex_, ey_ in gpu["energia"].values()]
            if bomba:
                obst_f.append(_cx_bomba(bomba))
            obst_f += [(g_.x, g_.y, g_.x + g_.w, g_.y + g_.h) for g_ in geo.fans]
            linhas_f = ([(tr(TXT_FONTE_ATRAS), 5.5)] if fonte.get("atras") else []) + [(fonte["t1"], 6.0)] + ([(fonte["t2"], 5.5)] if fonte["t2"] else [])
            nomes_f = (("fonte.t3",) if fonte.get("atras") else ()) + ("fonte.t1", "fonte.t2")
            regiao = (fonte["x"] + 4, fonte["y"] + 4, fonte["x"] + fonte["w"] - 4, fonte["y"] + fonte["h"] - 4)
            achou, usadas_f = None, linhas_f
            for n_l in (range(len(linhas_f), 0, -1) if fonte.get("atras") else ()):
                usadas_f = linhas_f[:n_l]
                achou = _achar_bloco(usadas_f, k, regiao, obst_f)
                if achou:
                    break
            entrelinha = ENTRELINHA
            if not achou:                          # fora: abaixo do piso, onde não houver ondas de ar
                usadas_f = linhas_f
                entrelinha = 1.5                   # no papel, sem a moldura da fonte: um pouco mais de folga
                achou = (fonte["x"], H + 3.0)
                larg_f = max(largura_texto(t, fs * k) * 1.1 for t, fs in usadas_f) + 2
                alt_f = sum(fs * k * entrelinha for _, fs in usadas_f) + 1.5
                y_f = H + 3.0
                for _ in range(40):
                    xs = [x_ for x_ in [fonte["x"] + i_ * 6.0 for i_ in range(int((D - fonte["x"] - larg_f) // 6) + 1)] if _livre((x_, y_f, x_ + larg_f, y_f + alt_f), ocupado)]
                    if xs:
                        achou = (xs[0], y_f)
                        break
                    y_f += 4.0
                else:
                    achou = (fonte["x"], y_f)
            fx_, fy_ = achou
            for i_, (txt, fs) in enumerate(usadas_f):
                yb_ = fy_ + sum(f2 * k * entrelinha for _, f2 in usadas_f[:i_]) + fs * k
                nome_ = nomes_f[i_]
                s.append(f'<text x="{fx_:g}" y="{yb_:.1f}" class="{("rot-fa" + (" em" if nome_ == "fonte.t3" else "")) if fonte.get("atras") else "rot-l"}" style="font-size:calc({fs:g}px*var(--k,1))"{mk("texto", nome_, "fonte", True)}>{e(txt)}</text>')
                w_ = largura_texto(txt, fs * k) * 1.1
                psu_caixas.append((fx_ - 1, yb_ - fs * k, fx_ + w_ + 1, yb_ + 1.5))
                ext(fx_ - 1, yb_ - fs * k, fx_ + w_ + 1, yb_ + 1.5)

        # ---- rótulo da controladora (dentro do contorno tracejado, longe dos conectores da placa e da bomba)
        hub_caixas: list = []
        if geo.hub:
            hb = geo.hub
            obst_h = [c for c in ocupado] + psu_caixas + [(x_ - 5, y_ - 5, x_ + 5, y_ + 5) for _r, (x_, y_) in geo.PT.items()]
            if bomba:
                obst_h.append(_cx_bomba(bomba))
            obst_h += [(g_.x, g_.y, g_.x + g_.w, g_.y + g_.h) for g_ in geo.fans]
            linhas_h = [(hb["t1"], 5.5), (hb["t2"], 5.0)]       # 5.0: 2,5 mm impressos em 1:2 (mínimo da NBR)
            regiao_h = (hb["x"] + 4, hb["y"] + 4, hb["x"] + hb["w"] - 4, hb["y"] + hb["h"] - 4)
            achou_h = None
            for n_l in (2, 1):
                achou_h = _achar_bloco(linhas_h[:n_l], k, regiao_h, obst_h, passo=1.5)
                if achou_h:
                    linhas_h = linhas_h[:n_l]
                    break
            if achou_h:
                hx_, hy_ = achou_h
                for i_, (txt, fs) in enumerate(linhas_h):
                    yb_ = hy_ + sum(f2 * k * ENTRELINHA for _, f2 in linhas_h[:i_]) + fs * k
                    s.append(f'<text x="{hx_:g}" y="{yb_:.1f}" class="rot-fa{" em" if i_ else ""}" style="font-size:calc({fs:g}px*var(--k,1))"'
                             f'{mk("texto", f"hub.t{i_ + 1}", "hub", True)}>{e(txt)}</text>')
                    w_ = largura_texto(txt, fs * k) * 1.1
                    hub_caixas.append((hx_ - 1, yb_ - fs * k, hx_ + w_ + 1, yb_ + 1.5))

        # ---- áreas que cabo não deve atravessar
        area = (PAREDE + 1, PAREDE + 1, D - PAREDE - 1, H - PAREDE - 1)
        proibidas, pecas = [], []

        def proibir_texto(x, y, txt, fonte_mm, ancora="middle", peso=60):
            w = largura_texto(txt, fonte_mm * k)
            x0 = x - w / 2 if ancora == "middle" else (x - w if ancora == "end" else x)
            proibidas.append(((x0 - 1, y - fonte_mm * k, x0 + w + 1, y + 1.5), peso))

        if gpu:
            if gpu_rot:
                proibir_texto(gpu_tx, gpu_ty, gpu_rot, 6)
            pecas.append(((gpu["x"], gpu["y"], gpu["x"] + gpu["w"], gpu["y"] + gpu["h"]), 0))
            for (ex_, ey_) in gpu["energia"].values():
                pecas.append(((ex_ - 8, ey_ - 3, ex_ + 8, ey_ + 2), 0))
        proibidas += [(c_, 60) for c_ in hub_caixas]
        if fonte and fonte.get("atras"):
            proibidas += [(c_, 60) for c_ in psu_caixas]
        elif fonte:
            proibir_texto(fonte["x"] + 60, fonte["y"] + 30, fonte["t1"], 6.5, "start")
            if fonte["t2"]:
                proibir_texto(fonte["x"] + 60, fonte["y"] + 40, fonte["t2"], 5.5, "start")
            pecas.append(((fonte["x"], fonte["y"], fonte["x"] + fonte["w"], fonte["y"] + fonte["h"]), 150))     # cabo de outra peça não atravessa a fonte
        if bomba:
            if not bomba.get("torre"):                 # (no cooler de torre o rótulo fica em pé, dentro das aletas)
                proibir_texto(bomba["x"], bomba["y"] + 2 * k, _rot_bomba(bomba, k), 6, peso=40)
            pecas.append((_cx_bomba(bomba), 0))
        if rad:
            if rad["local"] in ("topo", "inferior"):
                proibir_texto(rad["x"] + rad["w"] / 2, rad["y"] + rad["h"] / 2 + 2.5, _texto_rad(rad, geo), 5.2)
            elif rad["local"] == "lateral":
                proibir_texto(rad["x"] + rad["w"] / 2, rad["y"] + 3 + 5.2 * k, _texto_rad(rad, geo), 5.2)
            pecas.append(((rad["x"], rad["y"], rad["x"] + rad["w"], rad["y"] + rad["h"]), 20))
            if geo.fora_da_ficha and rad["local"] not in ("lateral", "inferior"):
                proibir_texto(rad["x"] + rad["w"] / 2, rad["y"] + rad["h"] + 14, tr("fora da ficha do fabricante"), 5.5, peso=3000)
        for g in geo.fans:
            pecas.append((g.caixa, 0 if g.lateral else 40))       # fan da lateral: só contorno, o cabo pode passar por dentro
        if bomba and bomba.get("fit"):
            fx_, fy_ = bomba["fit"]
            bx, by, l2 = bomba["x"], bomba["y"], bomba["lado"] / 2
            sc = l2 / 30
            for k_t in range(0, 101, 5):
                tt = k_t / 100
                for (d0, c1, dx1, dyc) in ((_MANG1[0], _MANG1[1], 0, 60), (_MANG2[0], _MANG2[1], 6, 70)):
                    p0, p1 = (bx + d0[0] * sc, by + d0[1] * sc), (bx + c1[0] * sc, by + c1[1] * sc)
                    p2, p3 = (fx_ + dx1, fy_ + dyc), (fx_ + dx1, fy_)
                    mx_ = (1 - tt) ** 3 * p0[0] + 3 * (1 - tt) ** 2 * tt * p1[0] + 3 * (1 - tt) * tt * tt * p2[0] + tt ** 3 * p3[0]
                    my_ = (1 - tt) ** 3 * p0[1] + 3 * (1 - tt) ** 2 * tt * p1[1] + 3 * (1 - tt) * tt * tt * p2[1] + tt ** 3 * p3[1]
                    pecas.append(((mx_ - 4, my_ - 4, mx_ + 4, my_ + 4), 0))
        if self.camada == "led" and geo.painel:
            x0_, y0_, w_, h_ = geo.painel
            pecas.append(((x0_, y0_, x0_ + w_, y0_ + h_), 400))
        marcas_led = []                                       # portas livres úteis e de risco (só na camada de LEDs)
        if self.camada == "led":
            for it in self.itens:
                if it.tipo == "livre" and it.alvo_placa in geo.PT:
                    marcas_led.append(("livre", it, geo.PT[it.alvo_placa]))
            for ref in cena.perigos:
                if ref in geo.PT:
                    marcas_led.append(("perigo", ref, geo.PT[ref]))
            for _t, _o, (x, y) in marcas_led:
                proibidas.append(((x - 5, y - 5, x + 5, y + 5), 300))
        for ref, (x, y) in geo.PT.items():                    # conector dos outros cabos
            if cena.portas[ref]["tipo"] == "pcie_slot_x16":
                continue
            proibidas.append(((x - 3, y - 3, x + 3, y + 3), 120))
        proibidas += [(c_, w_) for c_, w_ in pecas if w_]

        # ---- cabos
        ped, retas, soltos, rotas, sobra = self._roteamento(indice, arranjo, proibidas, area) if not seguro else (self.pedidos(arranjo)[0], [], [], {}, 0)
        dentro_placa = (px, py, px + pw, py + ph)

        def atras(pts):
            return sum(_seg_na_caixa(a, b, dentro_placa) for a, b in zip(pts, pts[1:])) > 6

        classe_css = lambda c: c  # noqa: E731
        if not seguro:
            for pd in ped:
                pts = rotas[pd["id"]]
                por_tras = atras(pts) or (geo.camara_dupla and pd["origem"][0] == "fonte")      # câmara dupla: a fonte está atrás da bandeja
                s.append(fio(caminho_d(pts), pd["classe"], por_tras, nid(f"cabo{pd['n']}"), f"{p}cabo{pd['n']}"))
            if sobra:          # cruzamento que a geometria não permite evitar: desenha o salto (o fio horizontal passa por cima)
                ids_r = list(rotas)
                for i, j, (xc, yc) in cruzamentos_detalhe([rotas[q] for q in ids_r]):
                    for q in (ids_r[i], ids_r[j]):
                        pts = rotas[q]
                        if any(a[1] == b[1] == yc and min(a[0], b[0]) < xc < max(a[0], b[0]) for a, b in zip(pts, pts[1:])):
                            nk = int("".join(ch for ch in q[4:] if ch.isdigit()))
                            cls = next((x["classe"] for x in ped if x["id"] == q), "pwm")
                            s.append(f'<line x1="{xc - 3.4}" y1="{yc}" x2="{xc + 3.4}" y2="{yc}" class="salto-fundo"/>'
                                     f'<path d="M{xc - 3} {yc} A3 3 0 0 1 {xc + 3} {yc}" class="w {cls} salto"{mk("salto", f"salto.{q}", f"cabo{nk}")}/>')
                            break
            for pid_, it, pts in retas:
                s.append(f'<path d="{caminho_d(pts)}" class="w {it.classe}"{mk("linha", f"cabo{it.n}", f"cabo{it.n}")}/>')

        # ---- painel frontal, portas livres e de risco, números
        marcadores = []
        if self.camada == "led" and geo.painel:
            x0_, y0_, w_, h_ = geo.painel
            s.append(f'<g class="painel"><rect x="{x0_:g}" y="{y0_:g}" width="{w_:g}" height="{h_:g}" rx="2"{mk("peca", "painel", "painel")}/>'
                     f'<text x="{x0_ + w_ / 2:g}" y="{y0_ + 6.8 * k:g}" text-anchor="middle"{mk("texto", "painel.t", "painel", True)}>{e(tr("painel"))}</text></g>')
            ext(x0_, y0_, x0_ + w_, y0_ + h_)
        for tipo, obj, (x, y) in marcas_led:
            if tipo == "livre":
                s.append(f'<circle cx="{x}" cy="{y}" r="4" class="mk livre"{mk("marcador", f"cabo{obj.n}.mk", f"cabo{obj.n}")}/>')
                marcadores.append((f"cabo{obj.n}", (x, y), obj.n, "livre", None))
            else:
                nome_p = cena.portas[obj]["nome"].lower()
                s.append(f'<circle cx="{x}" cy="{y}" r="4" class="mk perigo"{mk("marcador", "led." + nome_p, "led." + nome_p)}/>')
        vistos = set()
        for pd in ped:
            if pd["n"] in vistos or pd["id"][len(f"cabo{pd['n']}"):]:
                continue
            vistos.add(pd["n"])
            gpu_ou_placa = pd.get("ref_alvo") is not None or pd.get("gpu")
            xy = pd["chega"] if (gpu_ou_placa or seguro) else pd["sai"]
            marcadores.append((f"cabo{pd['n']}", xy, pd["n"], pd["classe"], pd["id"], gpu_ou_placa))
        todos_segs = [sg for pts in rotas.values() for sg in zip(pts, pts[1:])]
        # peça só de contorno (fan da lateral, radiador da lateral): o número pode ficar dentro, só não cruza a borda
        # (o verificador mede a caixa do círculo: a borda que conta é a da caixa)
        transparentes = {g_.caixa: ("borda",) + tuple(g_.caixa) for g_ in geo.fans if g_.lateral}
        if geo.radiador and geo.radiador["local"] == "lateral":
            r_ = geo.radiador
            transparentes[(r_["x"], r_["y"], r_["x"] + r_["w"], r_["y"] + r_["h"])] = ("borda", r_["x"], r_["y"], r_["x"] + r_["w"], r_["y"] + r_["h"])
        prop_num = [(c_, 50000) for c_, w_ in proibidas if w_ >= 60] + [(transparentes.get(c_, c_), 50000) for c_, _ in pecas] + [(c_, 50000) for c_ in rot_laterais]
        prop_num += [((sx_ - R_SIMBOLO - 1, sy_ - R_SIMBOLO - 1, sx_ + R_SIMBOLO + 1, sy_ + R_SIMBOLO + 1), 50000)
                     for g_ in geo.fans if g_.lateral and g_.fan.sentido for sx_, sy_ in [centro_simbolo(g_)]]          # o símbolo ⊗/⊙ no centro do fan da lateral
        alvos = [(m[0], m[1], set(zip(rotas[m[4]], rotas[m[4]][1:])) if len(m) > 4 and m[4] in rotas else set()) for m in marcadores]
        pos_num = posicionar_numeros(alvos, todos_segs, prop_num, raio=4.6 * k, area=area, k=k) if alvos else {}
        for m in marcadores:
            mid, xy, n, cls = m[0], m[1], m[2], m[3]
            bxn, byn = pos_num[mid]
            if cls != "livre" and (len(m) < 6 or m[5]):
                s.append(f'<circle cx="{xy[0]}" cy="{xy[1]}" r="1.8" class="pt {cls}"{mk("marcador", mid + ".ponta.pt", mid)}/>')
            s.append(badge(bxn, byn, n, cls, nid(mid + ".bd"), f"{p}{mid}", k))
        info = {"sobra": sobra, "nao_desenhados": [(it.n, motivo) for it, motivo in (soltos if not seguro else [])], "cabos": len(ped)}
        return "".join(s), tuple(bbox), info


def _centro(origem):
    tipo, obj = origem
    if tipo == "fan":
        return obj.centro
    if tipo == "painel":
        return (obj[0] + obj[2] / 2, obj[1] + obj[3] / 2)
    if tipo == "bomba":
        return (obj["x"], obj["y"])
    return (obj["x"] + obj["w"] / 2, obj["y"] + obj["h"] / 2)


def _rot_bomba(b, k):
    """Rótulo da peça sobre o socket, cortado ao que cabe nela (no cooler de torre o texto fica em pé, na altura)."""
    cabe = (b.get("h", b["lado"]) if b.get("torre") else b["lado"]) / (4.0 * k)
    return nome_curto(b["comp"]).upper()[:max(3, int(cabe))]


def _x_livre_do_aviso(cx, ay, rad, geo, k):
    """x do aviso "fora da ficha" abaixo do radiador: o centro, se não bater na bomba nem nas mangueiras; senão o x
    livre mais perto do centro, em passos de 10 mm, sem sair da largura do radiador (radiador comprido, como o de
    360 mm, põe a bomba e as mangueiras embaixo do meio)."""
    bomba = geo.bomba
    if not bomba:
        return cx
    caixas = [_cx_bomba(bomba)]
    pontos = []
    if bomba.get("fit"):                                   # as duas mangueiras (mesmas curvas do desenho): a caixa de cada
                                                           # uma, como o verificador mede
        bx, by, l2 = bomba["x"], bomba["y"], bomba["lado"] / 2
        sc = l2 / 30
        fx_, fy_ = bomba["fit"]
        for (d0x, d0y), (c1x, c1y), dx1, dy_ctrl in ((_MANG1[0], _MANG1[1], 0, 60), (_MANG2[0], _MANG2[1], 6, 70)):
            p0, p1 = (bx + d0x * sc, by + d0y * sc), (bx + c1x * sc, by + c1y * sc)
            p2, p3 = (fx_ + dx1, fy_ + dy_ctrl), (fx_ + dx1, fy_)
            for n in range(41):
                u = n / 40
                a_, b_, c_, d_ = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
                pontos.append((a_ * p0[0] + b_ * p1[0] + c_ * p2[0] + d_ * p3[0], a_ * p0[1] + b_ * p1[1] + c_ * p2[1] + d_ * p3[1]))
            caixas.append((min(q[0] for q in pontos), min(q[1] for q in pontos), max(q[0] for q in pontos), max(q[1] for q in pontos)))
            pontos = []
    w = largura_texto(tr("fora da ficha do fabricante"), 5.5 * k, negrito=True)

    def livre(x):
        a = (x - w / 2 - 3, ay - 5.5 * k - 2, x + w / 2 + 3, ay + 3)
        return all(c[2] < a[0] or c[0] > a[2] or c[3] < a[1] or c[1] > a[3] for c in caixas)
    if livre(cx):
        return cx
    lim0, lim1 = rad["x"] + w / 2, rad["x"] + rad["w"] - w / 2
    for d in range(10, int(rad["w"]) + 10, 10):
        for x in (cx + d, cx - d):
            if lim0 <= x <= lim1 and livre(x):
                return x
    return cx


def _cx_bomba(b):
    """Caixa da peça sobre o socket: bomba (quadrada, `lado`) ou air cooler de torre (`w` x `h`)."""
    w, h = b.get("w", b["lado"]), b.get("h", b["lado"])
    return (b["x"] - w / 2, b["y"] - h / 2, b["x"] + w / 2, b["y"] + h / 2)


def _chegada_em(alvo):
    tipo, obj = alvo
    if tipo == "fan":
        return _borda_fan(obj)
    if tipo == "bomba":
        return (obj["x"], _cx_bomba(obj)[1]), "cima"
    if tipo == "fonte":
        return (obj["x"] + obj["w"] / 2, obj["y"]), "cima"
    return None, None


def _chegadas_no_hub(ped, hub):
    """Cabos que chegam à controladora: cada um pela borda que olha para a peça de origem, espalhados ao longo dela."""
    x, y, w, h = hub["x"], hub["y"], hub["w"], hub["h"]
    cx, cy = x + w / 2, y + h / 2
    por_lado: dict = {}
    for pd in ped:
        if not pd.get("hub_destino"):
            continue
        ox, oy = _centro(pd["origem"])
        dx, dy = ox - cx, oy - cy
        lado = ("dir" if dx > 0 else "esq") if abs(dx) * h > abs(dy) * w else ("baixo" if dy > 0 else "cima")
        por_lado.setdefault(lado, []).append((ox if lado in ("cima", "baixo") else oy, pd))
    for lado, lst in por_lado.items():
        lst.sort(key=lambda t: t[0])
        n = len(lst)
        for i, (_, pd) in enumerate(lst):
            fr = (i + 1) / (n + 1)
            pd["chega"] = {"cima": (x + w * fr, y), "baixo": (x + w * fr, y + h), "esq": (x, y + h * fr), "dir": (x + w, y + h * fr)}[lado]
            pd["chega_dir"] = lado


def _vizinhos(a: FanG, b: FanG) -> bool:
    if a.fan.mid != b.fan.mid or not (a.fan.no_radiador and b.fan.no_radiador) or a.vertical != b.vertical or a.lateral or b.lateral:
        return False
    if a.vertical:
        return abs((a.y + a.h) - b.y) < 1 or abs((b.y + b.h) - a.y) < 1
    return abs((a.x + a.w) - b.x) < 1 or abs((b.x + b.w) - a.x) < 1


def _vizinhos_lateral(a: FanG, b: FanG) -> bool:
    """Dois fans da mesma coluna da lateral, um encostado no outro (ex.: fans que encaixam entre si)."""
    if a.fan.mid != b.fan.mid or not (a.lateral and b.lateral):
        return False
    c_, b_ = (a, b) if a.y < b.y else (b, a)
    return abs(c_.x - b_.x) < 1 and b_.y - (c_.y + c_.h) < 30


def _reta_lateral(a: FanG, b: FanG):
    """Traço curto entre os dois círculos da coluna da lateral (fans encaixados), perto da borda da frente da coluna."""
    c_, b_ = (a, b) if a.y < b.y else (b, a)
    x = c_.x + c_.w - 19
    return [(x, c_.y + c_.h - 6), (x, b_.y + 6)]


def _reta_entre(a: FanG, b: FanG):
    """Traço curto que liga dois fans vizinhos (ARGB em cadeia): pela borda de baixo (deitados) ou pelo meio (em pé)."""
    if not a.vertical:
        e_, d_ = (a, b) if a.x < b.x else (b, a)
        y = e_.y - 3 if e_.inferior else e_.y + e_.h + 3
        return [(e_.x + e_.w - 14, y), (d_.x + 14, y)]
    c_, b_ = (a, b) if a.y < b.y else (b, a)
    x = c_.x + c_.w - 19
    return [(x, c_.y + c_.h - 12), (x, b_.y + 12)]


def _grupos_por_montagem(fans):
    por: dict = {}
    for g in fans:
        por.setdefault(g.fan.mid, []).append(g)
    return [sorted(por[m], key=lambda g: g.fan.id)[len(por[m]) // 2] for m in sorted(por)]   # o fan do meio de cada grupo


def _borda_fan(g: FanG):
    """Ponto de chegada no fan: pela face de dentro (frente) ou pela borda de baixo (topo e traseira)."""
    if g.lateral:
        lado = _lado_visivel(g, "baixo")
        xx = _x_borda(g, lado)
        dy = math.sqrt(max((g.w / 2) ** 2 - (xx - g.centro[0]) ** 2, 0.0))
        return (xx, g.centro[1] + (dy if lado == "baixo" else -dy)), lado
    if g.normal == (1, 0):
        return (g.x, g.y + g.h / 2), "esq"
    if g.normal == (0, 1):
        return (g.x + g.w / 2, g.y), "cima"
    return (g.x + g.w / 2, g.y + g.h), "baixo"


def _lado_saida(tipo, obj, chega, limiar):
    """Lado da peça por onde o cabo sai, pela posição do destino em relação a ela."""
    if tipo == "fan":
        if obj.lateral:
            return _lado_visivel(obj, "cima" if chega[1] < obj.centro[1] else "baixo")
        return {(1, 0): "esq", (0, 1): "cima"}.get(obj.normal, "baixo")
    if tipo == "painel":
        return "baixo"
    if tipo == "bomba":
        return "cima" if chega[1] < _cx_bomba(obj)[1] + 20 else "baixo"
    if tipo == "gpu":
        return "cima"
    if tipo in ("fonte", "hub"):
        cx, cy = obj["x"] + obj["w"] / 2, obj["y"] + obj["h"] / 2
        dx, dy = chega[0] - cx, chega[1] - cy
        if abs(dx) > limiar * max(abs(dy), 1e-9):
            return "dir" if dx > 0 else "esq"
        return "cima" if dy < 0 else "baixo"
    return "cima"


def _ancora_saida(tipo, obj, lado, i, n):
    """Ponto de saída e tamanho do toco, para o i-ésimo cabo (de n) que sai por `lado`."""
    if tipo == "fan":
        x, y, w, h = obj.x, obj.y, obj.w, obj.h
        if obj.lateral:                                   # ponto sobre o círculo, na borda de cima ou de baixo
            cx_, cy_ = obj.centro
            xx = _x_borda(obj, lado, i, n)
            dy = math.sqrt(max((w / 2) ** 2 - (xx - cx_) ** 2, 0.0))
            return (xx, cy_ - dy if lado == "cima" else cy_ + dy), 6.0
        if lado == "esq":
            return (x, y + (h * (.3 + .4 * i / (n - 1)) if n > 1 else h / 2)), 6.0
        fr = .2 + .35 * i / (n - 1) if n > 1 else .3
        return (x + w * fr, y + h if lado == "baixo" else y), 6.0
    if tipo == "painel":
        x, y, w, h = obj
        return (x + w * .15 + (w * .7) * i / max(1, n - 1) if n > 1 else x + w / 2, y + h), 6.0 + 4 * i
    if tipo == "bomba" and obj.get("torre"):            # air cooler: o cabo do fan sai pela coluna do fan (lado da frente)
        x0, y0, x1, y1 = _cx_bomba(obj)
        xf = x1 - FAN_TORRE / 2 - 4 * i
        return ((xf, y0) if lado == "cima" else (xf, y1)), 6.0
    if tipo == "bomba":
        l2 = obj["lado"] / 2
        fr = (.67 - .17 * i) * l2
        return ((obj["x"] + fr, obj["y"] - l2) if lado == "cima" else (obj["x"] - fr, obj["y"] + l2)), 6.0
    if tipo == "gpu":
        return (obj["x"] + obj["w"] / 2, obj["y"]), 6.0
    x, y, w, h = obj["x"], obj["y"], obj["w"], obj["h"]       # fonte
    fr = (i + 1) / (n + 1)
    if lado == "cima":
        return (x + w * fr, y), 6.0
    if lado == "baixo":
        return (x + w * fr, y + h), 6.0
    yy = y + h * (.25 + .5 * fr) if n > 1 else y + h * .58
    return ((x + w, yy) if lado == "dir" else (x, yy)), 6.0


# ---------------------------------------------------------------- escolha do arranjo e verificação

class Desenho:
    """Vista lateral pronta: escolhe o primeiro arranjo sem defeito na camada rápida; senão, o formato de segurança."""

    def __init__(self, cena: Cena, geo: Geo, camada: str, k: float = 1.0, forcar_seguro: bool = False):
        self.vista = Vista(cena, geo, camada, k)
        self.camada = camada
        self.tentativas: list = []
        self.defeitos: list = []
        self.formato = "completo"
        self.indice = 0
        if forcar_seguro:
            self.formato = "seguro"
        else:
            self._escolher()

    def _viewbox(self, bbox):
        m = 6
        x0, y0 = math.floor(bbox[0] - m), math.floor(bbox[1] - m)
        x1, y1 = math.ceil(bbox[2] + m), math.ceil(bbox[3] + m)
        return (x0, y0, x1 - x0, y1 - y0)

    def _checar(self, indice, seguro):
        conteudo, bbox, info = self.vista.desenhar("v.", indice, seguro)
        vb = self._viewbox(bbox)
        html = f'<svg viewBox="{vb[0]} {vb[1]} {vb[2]} {vb[3]}">{conteudo}</svg>'
        return V.geometria_rapida(html), info, vb

    def _escolher(self):
        melhor = None
        for i in range(len(ARRANJOS)):
            defeitos, info, vb = self._checar(i, False)
            self.tentativas.append(len(defeitos))
            if not defeitos:
                self.indice, self.formato, self.defeitos = i, "completo", []
                return
            if melhor is None or len(defeitos) < melhor[0]:
                melhor = (len(defeitos), i)
        defeitos, info, vb = self._checar(0, True)
        self.indice, self.formato, self.defeitos = 0, "seguro", [str(d) for d in defeitos]

    def renderizar(self, p: str):
        """(conteúdo, viewBox, informações) com o prefixo `p` nos data-id."""
        conteudo, bbox, info = self.vista.desenhar(p, self.indice, self.formato == "seguro")
        info = dict(info, formato=self.formato, arranjo=self.indice, tentativas=self.tentativas, defeitos=self.defeitos)
        return conteudo, self._viewbox(bbox), info
