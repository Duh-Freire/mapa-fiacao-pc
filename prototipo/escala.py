"""Vista lateral do gabinete em milímetros reais (1 unidade = 1 mm) e folhas A3 para impressão.

Regras de desenho:
- Peças com medida oficial: contorno contínuo, na medida.
- Peças sem medida oficial (radiador e bomba do RM-WCB-04-ARGB): contorno tracejado e nota "medida não informada".
- Posições internas do gabinete são aproximadas: a Montech não publica desenho técnico do X3 MESH.
Folhas: NBR 10068 (formato A3, margem esquerda 25 mm, demais 10 mm, legenda no canto inferior direito)
e NBR 8196 (escalas 1:2 para o gabinete e 1:1 para a placa-mãe).
"""
import re
import sys
from html import escape as e
from pathlib import Path

AQUI = Path(__file__).parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
from geometria import cruzamentos as _cruzamentos  # noqa: E402  (regra comum ao gerador e ao verificador)
from roteador import rotear, posicionar_numeros, largura_texto, quebrar, caminho_d, _seg_na_caixa  # noqa: E402
_PAGINA_DO_MANUAL = AQUI / "vista_superior.svg"   # página do manual: fica fora do git; sem ela, o protótipo sai sem a arte
_SVG = _PAGINA_DO_MANUAL.read_text(encoding="utf-8") if _PAGINA_DO_MANUAL.exists() else "<svg></svg>"

# Contorno da placa na arte do manual (p. 4), em unidades do PDF, e escala arte -> mm (placa mATX 244 x 244 mm, manual p. 9)
PLACA_ART = (87.3, 132.0, 496.8, 541.1)
K = 244.0 / (PLACA_ART[2] - PLACA_ART[0])

CONN_ART = {
    "CPU_FAN": (343.1, 152.0), "SYS_FAN1": (160.2, 368.4), "SYS_FAN2": (422.7, 531.2),
    "D_LED1": (198.7, 529.2), "D_LED2": (485.6, 199.4), "LED_C1": (172.5, 529.0), "LED_C2": (474.4, 199.4),
    "LED_CPU": (186.9, 369.7), "SOCKET": (281.0, 262.0), "ATX_12V": (171.7, 149.7), "ATX": (479.0, 251.0),
    "PCIEX16": (236.0, 434.7), "F_PANEL": (387.3, 531.2), "F_U32": (332.5, 528.3), "F_USB1": (288.7, 527.8),
    "F_AUDIO": (125.5, 528.3),
}

# ---- medidas (mm) e fontes
GAB_D, GAB_H, PAREDE = 370, 480, 8          # Montech X3 MESH 370 x 210 x 480 mm (montechpc.com/x3-mesh)
PLACA_X, PLACA_Y = 24, 78                  # posição aproximada da placa no gabinete
FAN120, FAN140, FAN_E = 120, 140, 25       # fans 120 x 120 x 25 (risemode.com); 140 e 120 do X3 (montechpc.com); espessura 25 nominal
GPU_C, GPU_E = 269, 41                     # ASRock RX 6600 Challenger D 269 x 132 x 41 mm (asrock.com)
FONTE_P, FONTE_A = 140, 86                 # padrão ATX 150 x 86 x 140 mm; profundidade da A650BN a conferir


def mm(nome):
    x, y = CONN_ART[nome]
    return (round(PLACA_X + (x - PLACA_ART[0]) * K, 1), round(PLACA_Y + (y - PLACA_ART[1]) * K, 1))


def arte_placa_mm(rotulos=False):
    """Arte do manual posicionada e escalada para a placa ocupar 244 x 244 mm em (PLACA_X, PLACA_Y)."""
    corpo = _SVG[_SVG.index(">") + 1: _SVG.rindex("</svg>")]
    x0, y0, x1, y1 = PLACA_ART
    y1b = y1 + (62 if rotulos else 2)
    fica = []
    for p in re.findall(r"<path [^>]*/>", corpo):
        nums = [float(n) for n in re.findall(r"-?\d+\.?\d*", re.search(r'd="([^"]*)"', p).group(1))]
        xs, ys = nums[0::2], nums[1::2]
        if max(xs) < x0 - 16 or min(xs) > x1 + 2 or max(ys) < y0 - 2 or min(ys) > y1b:
            continue
        if not rotulos and max(ys) > y1 + 1:  # setas que apontam para os rótulos abaixo da placa
            continue
        if not rotulos and len(xs) <= 4 and min(ys) > y1 - 12 and 6 < max(xs) - min(xs) < 9:
            continue  # pontas dessas setas (triângulos) encostadas na borda de baixo
        fica.append(p.replace('fill="#231f20"', 'class="ink"').replace('fill="#ffffff"', 'class="paper"')
                    .replace('stroke="#231f20"', 'class="ink-s"'))
    return "".join(fica)


ARTE_MM = arte_placa_mm()


def rota(d, r=4):
    toks = re.findall(r"[MHV]|-?\d+\.?\d*", d)
    pts, i, cur = [], 0, None
    while i < len(toks):
        c = toks[i]
        if c == "M":
            cur = (float(toks[i + 1]), float(toks[i + 2])); i += 3
        elif c == "H":
            cur = (float(toks[i + 1]), cur[1]); i += 2
        else:
            cur = (cur[0], float(toks[i + 1])); i += 2
        pts.append(cur)

    def recua(p, q, dist):
        dx, dy = q[0] - p[0], q[1] - p[1]
        comp = max(abs(dx), abs(dy)) or 1
        k = min(dist, comp / 2) / comp
        return (q[0] - dx * k, q[1] - dy * k)

    out = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        p1, p2 = recua(a, b, r), recua(c, b, r)
        out.append(f"L{p1[0]:.1f} {p1[1]:.1f} Q{b[0]:.1f} {b[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}")
    out.append(f"L{pts[-1][0]:.1f} {pts[-1][1]:.1f}")
    return " ".join(out)


def marca(v, id_, dono=None, halo=False, cont=False):
    """Atributos de marcação para o verificador (docs/MOTOR_LAYOUT.md, seção 5.1). Sem id, não marca nada."""
    if not id_:
        return ""
    s = f' data-v="{v}" data-id="{e(id_)}"'
    if dono:
        s += f' data-dono="{e(dono)}"'
    if halo:
        s += ' data-halo="1"'
    if cont:
        s += ' data-cont="1"'
    return s


def fio(d, cls, atras=False, id_="", dono=None):
    return f'<path d="{rota(d)}" class="w {cls}{" atras" if atras else ""}"{marca("linha", id_, dono or id_)}/>'


def badge(x, y, n, cls, id_="", dono=None):
    dono = dono or id_
    return (f'<g class="bd {cls}"><circle cx="{x:.1f}" cy="{y:.1f}" r="4.6"{marca("marcador", id_, dono)}/>'
            f'<text x="{x:.1f}" y="{y+1.9:.1f}" text-anchor="middle"{marca("texto", id_ + ".n" if id_ else "", dono)}>{n}</text></g>')


def ponta(xy, n, cls, dx=7, dy=-7, id_="", dono=None):
    x, y = xy
    dono = dono or id_
    return (f'<circle cx="{x}" cy="{y}" r="1.8" class="pt {cls}"{marca("marcador", id_ + ".pt" if id_ else "", dono)}/>'
            + badge(x + dx, y + dy, n, cls, id_ + ".bd" if id_ else "", dono))


def ondas_ar(x, y, comprimento, eixo, cls, n=3, espaco=8.0, amp=2.4, marca_=""):
    """Símbolo de fluxo de ar (como no ar-condicionado): `n` linhas onduladas paralelas.

    eixo "h": ondas na horizontal a partir de (x, y), andando `comprimento` (negativo = para a esquerda);
    eixo "v": ondas na vertical, andando `comprimento` (negativo = para cima).
    `cls`: "frio" (entrada, azul) ou "quente" (saída, vermelho).
    """
    out = []
    sinal = 1 if comprimento >= 0 else -1
    L = abs(comprimento)
    passos = 4
    for k in range(n):
        off = (k - (n - 1) / 2) * espaco
        if eixo == "h":
            d = [f"M{x:.1f} {y + off:.1f}"]
        else:
            d = [f"M{x + off:.1f} {y:.1f}"]
        for i in range(passos):
            a1 = (i + 1) * L / passos
            meio = (i + .5) * L / passos
            onda = amp if i % 2 == 0 else -amp
            if eixo == "h":
                d.append(f"Q{x + sinal * meio:.1f} {y + off + onda:.1f} {x + sinal * a1:.1f} {y + off:.1f}")
            else:
                d.append(f"Q{x + off + onda:.1f} {y + sinal * meio:.1f} {x + off:.1f} {y + sinal * a1:.1f}")
        m_k = re.sub(r'data-id="([^"]*)"', lambda mm_: f'data-id="{mm_.group(1)}{k + 1}"', marca_)   # id único por onda
        out.append(f'<path d="{" ".join(d)}" class="onda {cls}"{m_k}/>')
    return "".join(out)


def fan_perfil(x, y, w, h, luz=None, fluxo=None, rotulo="", vertical=False, fantasma=False, id_=""):
    """Fan visto de lado (de perfil): retângulo da moldura, cubo, sugestão das pás e faixa do LED."""
    if fantasma:
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.5" class="fantasma"{marca("peca", id_, id_)}/>'
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.5" class="fp-mold"{marca("peca", id_, id_)}/>']
    seta = marca("seta", id_ + ".ar" if id_ else "", id_)
    if vertical:   # fan em pé (frente/traseira): w = espessura, h = tamanho
        s.append(f'<rect x="{x+2}" y="{y+6}" width="{w-4}" height="{h-12}" fill="url(#pas-v)" class="fp-pas"/>')
        s.append(f'<rect x="{x+w/2-3}" y="{y+h/2-12}" width="6" height="24" rx="1" class="fp-cubo"/>')
        for yy in (y + 2, y + h - 6):
            s.append(f'<rect x="{x}" y="{yy}" width="{w}" height="4" class="fp-canto"/>')
        if luz:
            s.append(f'<rect x="{x+w-2.2}" y="{y+5}" width="2.2" height="{h-10}" class="led-{luz}"/>')
        if fluxo:
            cx, cy = x + w / 2, y + h / 2
            onda = marca("seta", id_ + ".onda" if id_ else "", id_)
            if fluxo == "entra":
                s.append(f'<path d="M{x+w+16} {cy-10} l-12 10 l12 10" class="ar entra"{seta}/>')
                s.append(ondas_ar(x + w + 20, cy, 24, "h", "frio", marca_=onda))
            else:
                s.append(f'<path d="M{x-16} {cy-10} l-12 10 l12 10" class="ar sai"{seta}/>')
                s.append(ondas_ar(x - 32, cy, -24, "h", "quente", marca_=onda))
    else:          # fan deitado (topo): w = tamanho, h = espessura
        s.append(f'<rect x="{x+6}" y="{y+2}" width="{w-12}" height="{h-4}" fill="url(#pas-h)" class="fp-pas"/>')
        s.append(f'<rect x="{x+w/2-12}" y="{y+h/2-3}" width="24" height="6" rx="1" class="fp-cubo"/>')
        for xx in (x + 2, x + w - 6):
            s.append(f'<rect x="{xx}" y="{y}" width="4" height="{h}" class="fp-canto"/>')
        if luz:
            s.append(f'<rect x="{x+5}" y="{y+h-2.2}" width="{w-10}" height="2.2" class="led-{luz}"/>')
        if fluxo == "sai":
            s.append(f'<path d="M{x+w/2-10} {y-4} l10 -10 l10 10" class="ar sai"{seta}/>')
            s.append(ondas_ar(x + w / 2, min(y - 18, -3), -24, "v", "quente", marca_=marca("seta", id_ + ".onda" if id_ else "", id_)))
    if rotulo:
        if vertical:
            s.append(f'<text x="{x+w/2}" y="{y+h/2+2.2}" class="rot" text-anchor="middle" '
                     f'transform="rotate(-90 {x+w/2} {y+h/2})"{marca("texto", id_ + ".t" if id_ else "", id_, halo=True)}>{e(rotulo)}</text>')
        else:
            s.append(f'<text x="{x+w/2}" y="{y+h/2+2.2}" class="rot" text-anchor="middle"{marca("texto", id_ + ".t" if id_ else "", id_, halo=True)}>{e(rotulo)}</text>')
    return "".join(s)


_CACHE_ROTAS = {}


def gabinete(opcao, camada, p=""):
    """SVG da vista lateral em mm. Devolve o conteúdo interno (sem a tag <svg>), viewBox 0 0 370 480.

    `p` é o prefixo dos `data-id` (único por desenho na página); sem `p` o desenho sai sem marcação.
    """
    usados = {}

    def nid(base):
        """id único dentro do desenho (e do documento, pelo prefixo)."""
        if not p:
            return ""
        usados[base] = usados.get(base, 0) + 1
        return f"{p}{base}" if usados[base] == 1 else f"{p}{base}.{usados[base]}"

    def mk(v, base, dono=None, halo=False, cont=False):
        return marca(v, nid(base), (p + dono) if dono else None, halo, cont) if p else ""

    def F(d, cls, atras, n):                                   # cabo n (o número da tabela de ligação)
        return fio(d, cls, atras, nid(f"cabo{n}"), f"{p}cabo{n}")

    def P(xy, n, cls, dx=7, dy=-7):
        return ponta(xy, n, cls, dx, dy, nid(f"cabo{n}.ponta"), f"{p}cabo{n}")

    s = []
    s.append(f'<rect x="0" y="0" width="{GAB_D}" height="{GAB_H}" rx="6" class="gab"{mk("peca", "gabinete", "gabinete", cont=True)}/>')
    s.append(f'<rect x="{PAREDE}" y="{PAREDE}" width="{GAB_D-2*PAREDE}" height="{GAB_H-2*PAREDE}" rx="3" class="gab-in"/>')
    s.append(f'<text x="12" y="20" class="cota"{mk("texto", "cota.traseira", "gabinete", True)}>TRASEIRA</text>'
             f'<text x="{GAB_D-12}" y="20" class="cota" text-anchor="end"{mk("texto", "cota.frente", "gabinete", True)}>FRENTE</text>')
    shroud_y = GAB_H - PAREDE - 100
    s.append(f'<line x1="{PAREDE}" y1="{shroud_y}" x2="{GAB_D-PAREDE}" y2="{shroud_y}" class="shroud"/>')
    s.append(f'<text x="160" y="{shroud_y+10}" class="cota"{mk("texto", "cota.shroud", "gabinete", True)}>SHROUD</text>')

    # placa-mãe (arte do manual, 244 x 244 mm)
    s.append(f'<rect x="{PLACA_X}" y="{PLACA_Y}" width="244" height="244" class="placa-fundo"{mk("arte", "placa.fundo", "placa")}/>')
    tx, ty = PLACA_X - PLACA_ART[0] * K, PLACA_Y - PLACA_ART[1] * K
    s.append(f'<use href="#arte-mm" transform="translate({tx:.2f} {ty:.2f}) scale({K:.5f})"{mk("arte", "placa.arte", "placa")}/>')

    # fonte (padrão ATX) no shroud
    fy = GAB_H - PAREDE - FONTE_A - 4
    s.append(f'<rect x="12" y="{fy}" width="{FONTE_P}" height="{FONTE_A}" rx="3" class="fonte"{mk("peca", "fonte", "fonte")}/>'
             f'<rect x="20" y="{fy+8}" width="44" height="{FONTE_A-16}" fill="url(#grade)" class="fonte-g"/>'
             f'<text x="72" y="{fy+30}" class="rot-c"{mk("texto", "fonte.t1", "fonte")}>MSI MAG A650BN</text>'
             f'<text x="72" y="{fy+40}" class="rot-c2"{mk("texto", "fonte.t2", "fonte")}>650 W · cabos fixos</text>')

    # placa de vídeo no PCIEX16: vista de cima do card (comprimento x espessura)
    gx, gy = mm("PCIEX16")
    g0 = 14
    s.append(f'<g class="gpu"><rect x="{g0}" y="{gy}" width="{GPU_C}" height="{GPU_E}" rx="2.5"{mk("peca", "gpu", "gpu")}/>'
             f'<rect x="{g0-3}" y="{gy-4}" width="4" height="{GPU_E+8}" class="gpu-b"{mk("peca", "gpu.suporte", "gpu")}/>'
             f'<text x="{g0+GPU_C/2}" y="{gy+GPU_E/2+2.5}" text-anchor="middle"{mk("texto", "gpu.t", "gpu", True)}>ASRock RX 6600 Challenger D · 269 mm</text></g>')
    gpu_pwr = (g0 + GPU_C - 30, gy)
    s.append(f'<rect x="{gpu_pwr[0]-8}" y="{gy-3}" width="16" height="5" rx="1" class="gpu-p"{mk("peca", "gpu.energia", "gpu")}/>')

    # fans e radiador
    topo_y = PAREDE + 2
    if opcao == "A":
        rx0 = 60
        s.append(f'<rect x="{rx0-14}" y="{topo_y}" width="{2*FAN120+28}" height="27" rx="2" class="desconhecido"{mk("peca", "radiador", "radiador")}/>')
        s.append(f'<text x="{rx0+FAN120}" y="{topo_y+16}" class="rot-d" text-anchor="middle"{mk("texto", "radiador.t", "radiador", True)}>radiador 240 · medida não informada</text>')
        s.append(fan_perfil(rx0, topo_y + 27, FAN120, FAN_E, luz="argb", fluxo="sai", rotulo="R1", id_=nid("fan.R1")))
        s.append(fan_perfil(rx0 + FAN120, topo_y + 27, FAN120, FAN_E, luz="argb", fluxo="sai", rotulo="R2", id_=nid("fan.R2")))
        for i in range(3):
            s.append(fan_perfil(GAB_D - PAREDE - FAN_E, 22 + i * FAN140, FAN_E, FAN140, luz="rgb", fluxo="entra", rotulo=f"F{i+1} · 140", vertical=True, id_=nid(f"fan.F{i+1}")))
        s.append(fan_perfil(PAREDE, 30, FAN_E, FAN120, luz="rgb", fluxo="sai", rotulo="T · 120", vertical=True, id_=nid("fan.T")))
        r1, r2 = (rx0, rx0 + FAN120)
        fit = (rx0 + 2 * FAN120 + 7, topo_y + 13)
    else:
        fx = GAB_D - PAREDE - FAN_E
        s.append(f'<rect x="{fx-27}" y="70" width="27" height="{2*FAN120+28}" rx="2" class="desconhecido"{mk("peca", "radiador", "radiador")}/>')
        s.append(fan_perfil(fx, 84, FAN_E, FAN120, luz="argb", fluxo="entra", rotulo="R1", vertical=True, id_=nid("fan.R1")))
        s.append(fan_perfil(fx, 84 + FAN120, FAN_E, FAN120, luz="argb", fluxo="entra", rotulo="R2", vertical=True, id_=nid("fan.R2")))
        s.append(fan_perfil(70, topo_y, FAN120, FAN_E, luz="rgb", fluxo="sai", rotulo="T1 · 120", id_=nid("fan.T1")))
        s.append(fan_perfil(190, topo_y, FAN120, FAN_E, luz="rgb", fluxo="sai", rotulo="T2 · 120", id_=nid("fan.T2")))
        s.append(fan_perfil(PAREDE, 30, FAN_E, FAN120, luz="rgb", fluxo="sai", rotulo="T · 120", vertical=True, id_=nid("fan.T")))
        s.append(f'<text x="{fx-14}" y="352" class="aviso" text-anchor="middle"{mk("texto", "radiador.aviso", "radiador", True)}>fora da ficha da Montech</text>')
        r1 = r2 = None
        fit = (fx - 13, 74)

    # bomba sobre o socket (medida não informada) e mangueiras
    bx, by = mm("SOCKET")
    s.append(f'<path d="M{bx+20} {by-22} C{bx+80} {by-60} {fit[0]} {fit[1]+60} {fit[0]} {fit[1]}" class="mang"{mk("peca", "bomba.mang", "bomba")}/>')
    s.append(f'<path d="M{bx+26} {by-8} C{bx+100} {by-40} {fit[0]+6} {fit[1]+70} {fit[0]+6} {fit[1]}" class="mang"{mk("peca", "bomba.mang", "bomba")}/>')
    s.append(f'<rect x="{bx-30}" y="{by-30}" width="60" height="60" rx="10" class="bomba desconhecido"{mk("peca", "bomba", "bomba")}/>'
             f'<circle cx="{bx}" cy="{by}" r="22" class="led-argb-anel"/><circle cx="{bx}" cy="{by}" r="16" class="bomba-f"/>'
             f'<text x="{bx}" y="{by+2}" class="rot" text-anchor="middle"{mk("texto", "bomba.t", "bomba", True)}>BOMBA</text>')

    PT = {k: mm(k) for k in CONN_ART}
    sx, sy = PT["SOCKET"]
    placa = (PLACA_X, PLACA_Y, PLACA_X + 244, PLACA_Y + 244)
    area = (PAREDE + 1, PAREDE + 1, GAB_D - PAREDE - 1, GAB_H - PAREDE - 1)

    def lado_entrada(nome):
        """Borda da placa mais perto do conector: é por ela que o cabo chega."""
        x, y = PT[nome]
        dist = {"cima": y - placa[1], "baixo": placa[3] - y, "esq": x - placa[0], "dir": placa[2] - x}
        return min(dist, key=dist.get)

    # --- pedidos de cabo: origem (peça), destino (conector) e por onde sai/chega; nada de traçado fixo
    fan_topo_y = topo_y + 27 + FAN_E if opcao == "A" else topo_y + FAN_E
    ped = []

    def pedir(n, sai, sai_dir, destino, chega_dir=None, sufixo="", toco=6.0):
        xy = PT[destino] if isinstance(destino, str) else destino
        ped.append({"id": f"cabo{n}{sufixo}", "n": n, "sai": sai, "sai_dir": sai_dir, "chega": xy, "toco": toco,
                    "chega_dir": chega_dir or (lado_entrada(destino) if isinstance(destino, str) else "cima"),
                    "destino": destino if isinstance(destino, str) else None})

    fx_frente = GAB_D - PAREDE - FAN_E
    # chicote Molex do X3: fonte -> fans (as duas camadas)
    if opcao == "A":
        pedir(6, (152, fy + 50), "dir", (fx_frente, 22 + FAN140 + FAN140 / 2), "esq")
    else:
        pedir(6, (152, fy + 50), "dir", (250, fan_topo_y), "baixo")
    pedir(6, (20, fy), "cima", (PAREDE + FAN_E / 2, 150), "baixo", sufixo="b")

    if camada == "energia":
        if opcao == "A":
            pedir(1, (r1 + 25, fan_topo_y), "baixo", "SYS_FAN1")
            pedir(2, (r2 + 30, fan_topo_y), "baixo", "CPU_FAN")
        else:
            pedir(1, (fx_frente, 84 + FAN120 / 2), "esq", "SYS_FAN1")
            pedir(2, (fx_frente, 84 + FAN120 + FAN120 / 2), "esq", "CPU_FAN")
        pedir(3, (sx - 20, sy + 30), "baixo", "SYS_FAN2")
        pedir(7, (130, fy), "cima", "ATX")
        pedir(8, (60, fy), "cima", "ATX_12V")
        pedir(9, (100, fy), "cima", gpu_pwr, "cima")
    else:
        d1 = PT["D_LED1"]
        if opcao == "A":
            pedir(4, (r1 + 12, fan_topo_y), "baixo", "D_LED1")
            pedir(4, (sx + 20, sy - 30), "cima", (r2 + 60, fan_topo_y), "baixo", sufixo="b")
        else:
            pedir(4, (fx_frente, 84 + 30), "esq", "D_LED1")
            pedir(4, (sx + 20, sy - 30), "cima", (fx_frente, 84 + FAN120 + 30), "esq", sufixo="b")
        # saídas de um mesmo feixe em ordem do destino (o mais à esquerda sai mais à esquerda): só assim aninham sem cruzar
        feixe = sorted((("F_PANEL", 10), ("F_U32", 11), ("F_USB1", 12), ("F_AUDIO", 13)), key=lambda c: PT[c[0]][0])
        for k, (nome, n) in enumerate(feixe):
            pedir(n, (316 + k * 4, PAREDE + 11), "baixo", nome, toco=6 + 4 * k)   # saídas vizinhas: tocos escalonados

    # --- áreas que cabo não deve atravessar: rótulos, marcadores de outros conectores e corpo das peças
    proibidas = []

    def proibir_texto(x, y, txt, fonte, ancora="middle", peso=60):
        w = largura_texto(txt, fonte)
        x0 = x - w / 2 if ancora == "middle" else (x - w if ancora == "end" else x)
        proibidas.append(((x0 - 1, y - fonte, x0 + w + 1, y + 1.5), peso))

    proibir_texto(g0 + GPU_C / 2, gy + GPU_E / 2 + 2.5, "ASRock RX 6600 Challenger D · 269 mm", 6)
    proibir_texto(72, fy + 30, "MSI MAG A650BN", 6.5, "start")
    proibir_texto(72, fy + 40, "650 W · cabos fixos", 5.5, "start")
    proibir_texto(bx, by + 2, "BOMBA", 6, peso=40)
    if opcao == "A":
        proibir_texto(rx0 + FAN120, topo_y + 16, "radiador 240 · medida não informada", 5.2)
    else:
        proibir_texto(fx_frente - 14, 352, "fora da ficha da Montech", 5.5, peso=3000)
    for nome in ("LED_C1", "LED_C2", "LED_CPU", "D_LED2"):          # marcadores de aviso: cabo não passa por cima
        x, y = PT[nome]
        proibidas.append(((x - 5, y - 5, x + 5, y + 5), 300))
    # corpo das peças: os números de cabo nunca ficam em cima; os cabos evitam o painel e os fans
    pecas = [((g0, gy, g0 + GPU_C, gy + GPU_E), 0), ((gpu_pwr[0] - 8, gy - 3, gpu_pwr[0] + 8, gy + 2), 0),
             ((12, fy, 12 + FONTE_P, fy + FONTE_A), 0), ((bx - 30, by - 30, bx + 30, by + 30), 0)]
    if opcao == "A":
        pecas += [((rx0, topo_y + 27, rx0 + 2 * FAN120, topo_y + 27 + FAN_E), 40), ((rx0 - 14, topo_y, rx0 + 2 * FAN120 + 14, topo_y + 27), 20)]
        pecas += [((GAB_D - PAREDE - FAN_E, 22 + i * FAN140, GAB_D - PAREDE, 22 + (i + 1) * FAN140), 40) for i in range(3)]
    else:
        fx_f = GAB_D - PAREDE - FAN_E
        pecas += [((fx_f, 84, fx_f + FAN_E, 84 + 2 * FAN120), 40), ((fx_f - 27, 70, fx_f, 70 + 2 * FAN120 + 28), 20),
                  ((70, topo_y, 310, topo_y + FAN_E), 40)]
    pecas.append(((PAREDE, 30, PAREDE + FAN_E, 30 + FAN120), 40))
    if camada == "led":
        pecas.append(((313, PAREDE + 1, 333, PAREDE + 11), 400))
    for k_t in range(0, 101, 5):                                   # mangueiras (curvas): amostradas em pontos
        tt = k_t / 100
        for (p0, p1, p2, p3) in (((bx + 20, by - 22), (bx + 80, by - 60), (fit[0], fit[1] + 60), fit),
                                 ((bx + 26, by - 8), (bx + 100, by - 40), (fit[0] + 6, fit[1] + 70), (fit[0] + 6, fit[1]))):
            mx_ = (1 - tt) ** 3 * p0[0] + 3 * (1 - tt) ** 2 * tt * p1[0] + 3 * (1 - tt) * tt * tt * p2[0] + tt ** 3 * p3[0]
            my_ = (1 - tt) ** 3 * p0[1] + 3 * (1 - tt) ** 2 * tt * p1[1] + 3 * (1 - tt) * tt * tt * p2[1] + tt ** 3 * p3[1]
            pecas.append(((mx_ - 4, my_ - 4, mx_ + 4, my_ + 4), 0))
    proibidas += [(cx_, w_) for cx_, w_ in pecas if w_]
    for nome in CONN_ART:                                          # conector dos outros cabos
        if nome in ("SOCKET", "PCIEX16"):
            continue
        x, y = PT[nome]
        proibidas.append(((x - 3, y - 3, x + 3, y + 3), 120))

    chave = (opcao, camada)
    if chave not in _CACHE_ROTAS:                                  # a mesma vista aparece na tela e na folha
        # atração: a placa alargada (os cabos de verdade passam rentes a ela, pelos furos da bandeja)
        atrator = ((placa[0] - 6, placa[1] - 6, placa[2] + 6, placa[3] + 6), 0.04)
        _CACHE_ROTAS[chave] = rotear(ped, area, proibidas, atrator=atrator)
    rotas, sobra = _CACHE_ROTAS[chave]

    def atras(pts):
        dentro = sum(_seg_na_caixa(a, b, placa) for a, b in zip(pts, pts[1:]))
        return dentro > 6

    for pd in ped:
        pts = rotas[pd["id"]]
        s.append(fio(caminho_d(pts), {1: "pwm", 2: "pwm", 3: "dc", 4: "argb", 6: "molex", 7: "pwr", 8: "pwr", 9: "pwr"}.get(pd["n"], "fp"),
                     atras(pts), nid(f"cabo{pd['n']}"), f"{p}cabo{pd['n']}"))
    # cruzamento que a geometria não permite evitar: desenha o salto (o fio horizontal passa por cima, sem ligação)
    if sobra:
        from geometria import cruzamentos_detalhe
        ids_r = list(rotas)
        for i, j, (xc, yc) in cruzamentos_detalhe([rotas[k] for k in ids_r]):
            for k in (ids_r[i], ids_r[j]):
                pts = rotas[k]
                if any(a[1] == b[1] == yc and min(a[0], b[0]) < xc < max(a[0], b[0]) for a, b in zip(pts, pts[1:])):
                    nk = int("".join(ch for ch in k[4:] if ch.isdigit()))
                    cls = {1: "pwm", 2: "pwm", 3: "dc", 4: "argb", 6: "molex", 7: "pwr", 8: "pwr", 9: "pwr"}.get(nk, "fp")
                    s.append(f'<line x1="{xc-3.4}" y1="{yc}" x2="{xc+3.4}" y2="{yc}" class="salto-fundo"/>'
                             f'<path d="M{xc-3} {yc} A3 3 0 0 1 {xc+3} {yc}" class="w {cls} salto"{mk("salto", f"salto.{k}", f"cabo{nk}")}/>')
                    break
    if camada == "led":
        if opcao == "A":
            s.append(f'<path d="M{r1+FAN120-14} {fan_topo_y+3} H{r2+14}" class="w argb"{mk("linha", "cabo4", "cabo4")}/>')
        else:
            s.append(f'<path d="M{fx_frente+FAN_E/2} {84+FAN120-12} V{84+FAN120+12}" class="w argb"{mk("linha", "cabo4", "cabo4")}/>')

    # --- marcadores e números: números em posição livre, calculada depois dos cabos
    todos_segs = [sg for pts in rotas.values() for sg in zip(pts, pts[1:])]
    marcadores = []
    if camada == "led":
        s.append(f'<g class="painel"><rect x="313" y="{PAREDE+1}" width="20" height="10" rx="2"{mk("peca", "painel", "painel")}/>'
                 f'<text x="323" y="{PAREDE+7.8}" text-anchor="middle"{mk("texto", "painel.t", "painel", True)}>painel</text></g>')
        x, y = PT["D_LED2"]
        s.append(f'<circle cx="{x}" cy="{y}" r="4" class="mk livre"{mk("marcador", "cabo5.mk", "cabo5")}/>')
        marcadores.append(("cabo5", (x, y), 5, "livre", None))
        for nome in ("LED_C1", "LED_C2", "LED_CPU"):
            x, y = PT[nome]
            s.append(f'<circle cx="{x}" cy="{y}" r="4" class="mk perigo"{mk("marcador", "led." + nome, "led." + nome)}/>')
    cls_n = {1: "pwm", 2: "pwm", 3: "dc", 4: "argb", 6: "molex", 7: "pwr", 8: "pwr", 9: "pwr", 10: "fp", 11: "fp", 12: "fp", 13: "fp"}
    vistos = set()
    for pd in ped:
        n = pd["n"]
        if n in vistos or pd["id"].endswith("b"):
            continue
        vistos.add(n)
        xy = pd["chega"] if n != 6 else rotas[pd["id"]][0]
        marcadores.append((f"cabo{n}", xy, n, cls_n[n], pd["id"]))
    prop_num = [(c, 2000) for c, _ in proibidas if _ >= 60] + [(c, 2000) for c, _ in pecas]
    alvos = [(mid, xy, set(zip(rotas[rid], rotas[rid][1:])) if rid else set()) for mid, xy, n, cls, rid in marcadores]
    pos_num = posicionar_numeros(alvos, todos_segs, prop_num, area=area)
    for mid, xy, n, cls, rid in marcadores:
        bxn, byn = pos_num[mid]
        if mid != "cabo5" and n != 6:
            s.append(f'<circle cx="{xy[0]}" cy="{xy[1]}" r="1.8" class="pt {cls}"{mk("marcador", mid + ".ponta.pt", mid)}/>')
        s.append(badge(bxn, byn, n, cls, nid(mid + ".bd"), f"{p}{mid}"))
    if sobra:
        s.append(f'<!-- roteador: {sobra} cruzamento(s) com salto -->')
    return "".join(s)


DEFS_MM = ('<pattern id="pas-h" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">'
           '<rect width="6" height="6" fill="#2d343c"/><rect width="2.2" height="6" fill="#4b5664"/></pattern>'
           '<pattern id="pas-v" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(55)">'
           '<rect width="6" height="6" fill="#2d343c"/><rect width="2.2" height="6" fill="#4b5664"/></pattern>'
           '<pattern id="grade" width="4" height="3.6" patternUnits="userSpaceOnUse"><rect width="4" height="3.6" fill="#171b1f"/>'
           '<path d="M1 .4L3 .4L4 1.8L3 3.2L1 3.2L0 1.8Z" fill="#2a3138"/></pattern>'
           f'<g id="arte-mm">{ARTE_MM}</g>')

CSS_MM = r"""
.gab{fill:var(--case);stroke:var(--case-line);stroke-width:1.2}.gab-in{fill:none;stroke:var(--case-line);stroke-width:.5;stroke-dasharray:3 2}
.shroud{stroke:var(--case-line);stroke-width:.8;stroke-dasharray:4 3}
.cota{fill:var(--muted);font:600 5.5px var(--font);letter-spacing:.08em;paint-order:stroke;stroke:var(--case);stroke-width:1.6px;stroke-linejoin:round}
.placa-fundo{fill:var(--art-paper);stroke:var(--case-line);stroke-width:.6}
.fonte{fill:#1d2227;stroke:#4a5461;stroke-width:.8}.fonte-g{stroke:#3c454f;stroke-width:.4}
.rot-c{fill:#eef2f6;font:600 6.5px var(--font)}.rot-c2{fill:#aab4be;font:5.5px var(--font)}
.gpu rect{fill:#22282e;stroke:#7d8894;stroke-width:.8;opacity:.85}.gpu .gpu-b{fill:#8a949f}.gpu text{fill:#e3e8ee;font:600 6px var(--font);paint-order:stroke;stroke:#22282e;stroke-width:2px;stroke-linejoin:round}
.gpu-p{fill:#111;stroke:var(--psu);stroke-width:.8}
.desconhecido{fill:none;stroke:var(--muted);stroke-width:.8;stroke-dasharray:3 2}
.rot-d{fill:var(--muted);font:italic 5.2px var(--font);paint-order:stroke;stroke:var(--case);stroke-width:1.6px;stroke-linejoin:round}.aviso{fill:var(--warn);font:600 5.5px var(--font);paint-order:stroke;stroke:var(--case);stroke-width:1.6px;stroke-linejoin:round}
.fp-mold{fill:#1d2227;stroke:#5d6874;stroke-width:.7}.fp-pas{stroke:none}.fp-cubo{fill:#101316;stroke:#5d6874;stroke-width:.4}.fp-canto{fill:#3a434d}
.led-argb{fill:url(#arco)}.led-rgb{fill:#e8ecf0;opacity:.85}.led-argb-anel{fill:none;stroke:url(#arco);stroke-width:3}
.rot{fill:#f3f6f9;font:700 6px var(--font);paint-order:stroke;stroke:#1d2227;stroke-width:1.6px;stroke-linejoin:round}
.onda{fill:none;stroke-width:1.5;stroke-linecap:round}.onda.frio{stroke:var(--in)}.onda.quente{stroke:var(--out)}.ar{fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}.ar.entra{stroke:var(--in)}.ar.sai{stroke:var(--out)}
.fantasma{fill:none;stroke:var(--muted);stroke-width:.6;stroke-dasharray:3 2}
.bomba{fill:#262c33;stroke-dasharray:3 2}.bomba-f{fill:#15191d}
.mang{fill:none;stroke:#3d454e;stroke-width:7;stroke-linecap:round;opacity:.9}
.salto-fundo{stroke:var(--case);stroke-width:3.2}.w.salto{stroke-dasharray:none}.w{fill:none;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}.w.atras{stroke-dasharray:4 2.5}
.w.pwm{stroke:var(--pwm)}.w.dc{stroke:var(--dc)}.w.argb{stroke:var(--argb)}.w.molex{stroke:var(--molex)}.w.pwr{stroke:var(--psu)}.w.fp{stroke:var(--fp)}
.pt.pwm{fill:var(--pwm)}.pt.dc{fill:var(--dc)}.pt.argb{fill:var(--argb)}.pt.pwr{fill:var(--psu)}.pt.fp{fill:var(--fp)}
.bd circle{stroke:var(--surface);stroke-width:.8}.bd text{fill:#fff;font:700 5.2px var(--font)}
.bd.pwm circle{fill:var(--pwm)}.bd.dc circle{fill:var(--dc)}.bd.argb circle{fill:var(--argb)}.bd.molex circle{fill:var(--molex)}
.bd.pwr circle{fill:var(--psu)}.bd.fp circle{fill:var(--fp)}.bd.livre circle{fill:var(--free)}
.mk{fill:none;stroke-width:1.3}.mk.livre{stroke:var(--free);stroke-dasharray:2 1.4}.mk.perigo{stroke:var(--danger)}
.painel rect{fill:var(--surface);stroke:var(--fp);stroke-width:.7}.painel text{fill:var(--fp);font:600 5px var(--font);paint-order:stroke;stroke:var(--surface);stroke-width:1.4px;stroke-linejoin:round}
"""


# ---------------------------------------------------------------- folhas A3 (NBR 10068 / NBR 8196)

def legenda(titulo, folha, total, escala, formato):
    return f"""<table class="legenda"{marca("legenda", f"f{folha}.legenda")}>
<tr><td colspan="3" class="lg-tit">{e(titulo)}</td></tr>
<tr><td><b>Montagem</b><br>B550M AORUS ELITE + X3 MESH + RM-WCB-04-ARGB</td><td><b>Escala</b><br>{escala}</td><td><b>Folha</b><br>{folha}/{total}</td></tr>
<tr><td><b>Responsável</b><br>Teste (usuário final) · aceite 26/11/2026</td><td><b>Formato</b><br>{formato}</td><td><b>Data</b><br>27/11/2026</td></tr>
<tr><td colspan="3" class="lg-nota">Medidas das peças pelos fabricantes; posições internas aproximadas. Confira com os manuais antes de ligar o PC.</td></tr>
</table>"""


NOTAS = {
    "energia": """<h3>Verificações</h3>
<ul><li>Placa de vídeo 269 mm; o X3 aceita até 305 mm: cabe, com 36 mm de folga.</li>
<li>Fonte 650 W; a ASRock recomenda 500 W: atende. A placa de vídeo usa 1 × 8 pinos (cabo PCIe 6+2 com as duas partes juntas).</li>
<li>Radiador de 240 mm no topo: consta na ficha do X3.</li>
<li>Os 2 fans de 120 mm que saem do topo podem ir no shroud (aceita 2 × 120 mm) ou ficar guardados.</li></ul>
<h3>No primeiro boot</h3>
<ul><li>Anote a versão da BIOS (tela inicial).</li>
<li>Smart Fan 5 › SYS_FAN2 › Fan Control Mode = Voltage (bomba de 3 pinos, manual p. 32).</li>
<li>Hardware Monitor: confira a rotação de R1, R2 e da bomba.</li></ul>""",
    "led": """<h3>Cuidados</h3>
<ul><li>ARGB de 3 pinos é 5 V: só em D_LED1 ou D_LED2. LED_C1, LED_C2 e LED_CPU são 12 V e queimam os LEDs.</li>
<li>A seta do plugue ARGB vai no pino de 5 V (pino 1 do D_LED, manual p. 15).</li>
<li>Na cadeia R1 → R2 → bomba, a ponta que sobra no fim tem pinos expostos: isole com fita.</li>
<li>D_LED2 fica livre para testar uma peça sozinha.</li>
<li>Fans do X3: LED fixo no chicote Molex, com o botão LED do topo; não vão na placa-mãe.</li>
<li>Painel frontal: F_PANEL tem + e − (manual p. 18); USB 3.0, USB 2.0 e áudio só encaixam de um jeito.</li></ul>""",
}


def folha_gabinete(camada, n, total, linhas):
    titulo = "Vista lateral · " + ("energia e rotação" if camada == "energia" else "LEDs, botões e painel frontal")
    tabela = "".join(f'<tr><td><span class="n {c}">{num}</span></td><td>{e(cabo)}</td><td>{e(para)}</td></tr>' for num, c, cabo, _de, para in linhas)
    # 1:2 → 370 x 480 mm vira 185 x 240 mm (viewBox com margem para as setas de ar: 402 x 486 → 201 x 243 mm)
    return f"""<section class="folha a3-retrato">
<div class="moldura">
<svg class="desenho" data-id="folha{n}-desenho" style="left:{(262-238)/2:.1f}mm;top:2mm;width:238mm;height:262mm" viewBox="-62 -38 476 524">{gabinete("A", camada, f"f{n}.")}</svg>
<div class="cota-escala" style="left:{(262-238)/2:.1f}mm;top:265mm"{marca("texto", f"f{n}.cota")}>Escala 1:2 · opção A (radiador no topo) · tracejado = cabo por trás da bandeja, ou peça sem medida oficial</div>
<table class="tab-folha" style="left:4mm;top:272mm;width:126mm"{marca("caixa", f"f{n}.tabela")}><tbody>{tabela}</tbody></table>
<div class="notas" style="left:134mm;top:272mm;width:124mm"{marca("caixa", f"f{n}.notas")}>{NOTAS[camada]}</div>
{legenda(titulo, n, total, "1:2", "A3 retrato")}
</div></section>"""


def folha_placa(n, total, chamadas, passos, linhas):
    lista = "".join(f"<li>{e(p)}</li>" for p in passos)
    tabela = "".join(f'<tr><td><span class="n {c}">{num}</span></td><td>{e(cabo)}</td><td>{e(de)}</td><td>{e(para)}</td></tr>' for num, c, cabo, de, para in linhas)
    return f"""<section class="folha a3-retrato">
<div class="moldura">{placa_meia(chamadas, p=f"f{n}.")}
<div class="cota-escala" style="left:4mm;top:208mm;width:254mm;text-align:center"{marca("texto", f"f{n}.cota")}>Placa 244 × 244 mm (manual p. 9) desenhada em 1:2 · desenho do manual Gigabyte Rev. 1201, p. 4</div>
<div class="notas passos" style="left:4mm;top:216mm;width:254mm"{marca("caixa", f"f{n}.passos")}><h3>Passo a passo da montagem (opção A)</h3><ol>{lista}</ol></div>
<div class="notas" style="left:4mm;top:283mm;width:254mm"{marca("caixa", f"f{n}.ligacao")}><h3>Ligação ponto a ponto</h3></div>
<table class="tab-folha compacta" style="left:4mm;top:289mm;width:254mm"{marca("caixa", f"f{n}.tabela")}><tbody>{tabela}</tbody></table>
{legenda("Placa-mãe Gigabyte B550M AORUS ELITE · onde encaixar cada cabo", n, total, "1:2", "A3 retrato")}
</div></section>"""


def placa_meia(chamadas, W=262, H=204, p="", tela=False):
    """Placa-mãe em 1:2 (244 mm → 122 mm) com as chamadas nas margens; unidades do SVG = mm do papel."""
    esc = 0.5
    lado_placa = 244 * esc
    ox, oy = (W - lado_placa) / 2, (H - lado_placa) / 2
    k = K * esc
    tx, ty = ox - PLACA_ART[0] * k, oy - PLACA_ART[1] * k

    def pos(nome):
        x, y = CONN_ART[nome]
        return (ox + (x - PLACA_ART[0]) * k, oy + (y - PLACA_ART[1]) * k)

    id_svg = f' data-id="{p}desenho"' if p else ""
    estilo = "display:block;width:100%;min-width:900px;height:auto" if tela else f"left:0;top:3mm;width:{W}mm;height:{H}mm"
    out = [f'<svg class="{"placa-tela" if tela else "desenho"}"{id_svg} style="{estilo}" viewBox="0 0 {W} {H}">',
           f'<rect x="{ox}" y="{oy}" width="{lado_placa}" height="{lado_placa}" class="placa-fundo"{marca("arte", p + "placa.fundo" if p else "")}/>',
           f'<use href="#arte-mm" transform="translate({tx:.2f} {ty:.2f}) scale({k:.5f})"{marca("arte", p + "placa.arte" if p else "")}/>']
    bx0, by0, bx1, by1 = ox, oy, ox + lado_placa, oy + lado_placa
    chamadas, ENTRADA = lados_e_entradas(chamadas, pos, (bx0, by0, bx1, by1))
    passo = 1.4
    bw = 50
    F_T, F_D = 2.8, 2.5                                           # mm (NBR: mínimo 2,5)
    texto_cx = {}
    for (n, nome, _l, cls, tit, det) in chamadas:                 # altura de cada caixa sai do texto medido
        lt = quebrar(tit, bw - 14, F_T, negrito=True)
        ld = quebrar(det, bw - 5, F_D)
        texto_cx[nome] = (lt, ld, 3.4 + len(lt) * 3.5 + len(ld) * 3.2 + 2.2)
    caixas, linhas_svg = [], []
    for lado, x0 in (("esq", 2), ("dir", W - 2 - bw)):
        lista = [c for c in chamadas if c[2] == lado]
        alturas = {c[1]: texto_cx[c[1]][2] for c in lista}
        caixa_placa = (bx0, by0, bx1, by1)
        ys, faixa_x, faixa_y, caminhos = organizar_chamadas(lista, pos, ENTRADA, lado, x0, bw, alturas, H, caixa_placa, passo)
        # defesa 1: se sobrou cruzamento, tenta outra borda de entrada para as chamadas envolvidas
        if caminhos["cruzamentos"]:
            from geometria import cruzamentos_detalhe, pontos_de_caminho
            ordem = caminhos["ordem"]
            envolvidos = set()
            for i, j, _pt in cruzamentos_detalhe([pontos_de_caminho(caminhos[c[1]]) for c in ordem]):
                envolvidos.update((ordem[i][1], ordem[j][1]))
            for nome in sorted(envolvidos):
                for modo in ("topo", "baixo", "lado"):
                    if caminhos["cruzamentos"] == 0 or modo == ENTRADA.get(nome):
                        continue
                    tentativa = dict(ENTRADA, **{nome: modo})
                    r = organizar_chamadas(lista, pos, tentativa, lado, x0, bw, alturas, H, caixa_placa, passo)
                    if r[3]["cruzamentos"] < caminhos["cruzamentos"]:
                        ENTRADA = tentativa
                        ys, faixa_x, faixa_y, caminhos = r
        # defesa 2 (formato de segurança): sem linhas de chamada; o número vai junto do conector
        seguro = caminhos["cruzamentos"] > 0
        for y, (n, nome, _l, cls, tit, det) in zip(ys, lista_ordenada := caminhos["ordem"]):
            px, py = pos(nome)
            d = caminhos[nome]
            dono = f"{p}ch.{nome}" if p else ""
            if seguro:
                linhas_svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="1.9" class="mk {cls}"{marca("marcador", dono + ".mk" if p else "", dono)}/>'
                                  + badge(px + 5.5, py - 5.5, n, cls, dono + ".bdp" if p else "", dono))
            else:
                linhas_svg.append(f'<path d="{rota(d, 1.2)}" class="lider {cls}"{marca("linha", dono + ".lider" if p else "", dono)}/>'
                                  f'<circle cx="{px:.1f}" cy="{py:.1f}" r="1.9" class="mk {cls}"{marca("marcador", dono + ".mk" if p else "", dono)}/>')
            lt, ld, h = texto_cx[nome]
            c = [f'<g class="cham {cls}"><rect x="{x0}" y="{y:.1f}" width="{bw}" height="{h:.1f}" rx="2"{marca("caixa", dono, dono)}/>',
                 badge(x0 + 5.5, y + 5.5, n, cls, dono + ".bd" if p else "", dono)]
            for j, l in enumerate(lt):
                c.append(f'<text class="ch-t" x="{x0+11.5}" y="{y+6.6+j*3.5:.1f}"{marca("texto", dono + (".t" if j == 0 else f".t{j+1}") if p else "", dono)}>{e(l)}</text>')
            y_det = y + 6.6 + (len(lt) - 1) * 3.5 + 5.2
            for j, l in enumerate(ld):
                c.append(f'<text class="ch-d" x="{x0+2.5}" y="{y_det+j*3.2:.1f}"{marca("texto", dono + f".d{j+1}" if p else "", dono)}>{e(l)}</text>')
            c.append("</g>")
            caixas.append("".join(c))
    out.extend(linhas_svg)
    out.extend(caixas)
    out.append("</svg>")
    return "".join(out)


def lados_e_entradas(chamadas, pos, placa):
    """Para cada chamada: de que lado fica a caixa e por qual borda a linha entra na placa (nada fixo por conector).

    Lado: esquerda se o conector está na metade esquerda, com rebalanceamento (no máximo 1 de diferença).
    Entrada: a borda mais próxima entre cima, baixo e a do lado da caixa; se o trecho final passar a menos
    de 2,5 mm de outro conector, tenta a próxima borda.
    """
    bx0, by0, bx1, by1 = placa
    meio = (bx0 + bx1) / 2
    P = {c[1]: pos(c[1]) for c in chamadas}
    lados = {c[1]: ("esq" if P[c[1]][0] < meio else "dir") for c in chamadas}
    while True:
        ne = sum(1 for v in lados.values() if v == "esq")
        nd = len(lados) - ne
        if abs(ne - nd) <= 1:
            break
        de, para = ("esq", "dir") if ne > nd else ("dir", "esq")
        cand = min((k for k, v in lados.items() if v == de), key=lambda k: abs(P[k][0] - meio))
        lados[cand] = para
    entrada = {}
    for nome, (x, y) in P.items():
        lado_borda = bx0 if lados[nome] == "esq" else bx1
        opcoes = sorted([("topo", y - by0, (x, by0)), ("baixo", by1 - y, (x, by1)),
                         ("lado", abs(x - lado_borda), (lado_borda, y))], key=lambda o: o[1])
        escolha = opcoes[0][0]
        for modo, _d, (ex, ey) in opcoes:
            obstruido = False
            for outro, (ox2, oy2) in P.items():
                if outro == nome:
                    continue
                if modo == "lado" and min(ex, x) - 1 < ox2 < max(ex, x) + 1 and abs(oy2 - y) < 2.5:
                    obstruido = True
                if modo != "lado" and min(ey, y) - 1 < oy2 < max(ey, y) + 1 and abs(ox2 - x) < 2.5:
                    obstruido = True
            if not obstruido:
                escolha = modo
                break
        entrada[nome] = escolha
    novas = [(n, nome, lados[nome], cls, tit, det) for (n, nome, _l, cls, tit, det) in chamadas]
    return novas, entrada


_CACHE_ORG = {}


def organizar_chamadas(lista, pos, entrada, lado, x0, bw, alturas, H, placa, passo):
    chave = (tuple((c[1], round(pos(c[1])[0], 2), round(pos(c[1])[1], 2), entrada.get(c[1], "baixo"), round(alturas[c[1]], 2)) for c in lista),
             lado, x0, bw, H, tuple(round(v, 2) for v in placa), passo)
    if chave not in _CACHE_ORG:
        _CACHE_ORG[chave] = _organizar(lista, pos, entrada, lado, x0, bw, alturas, H, placa, passo)
    return _CACHE_ORG[chave]


def _ordens_candidatas(lista, chave_y, limite_exato=8, janela=3):
    """Ordens de caixas a testar. Até `limite_exato` caixas: todas as permutações perto da ordem natural
    (cada caixa no máximo `janela` posições fora). Acima disso: ordem natural + vizinhanças por trocas
    (o chamador refina com subida de encosta)."""
    from itertools import permutations
    base = sorted(lista, key=chave_y)
    if len(lista) <= limite_exato:
        rank = {c[1]: i for i, c in enumerate(base)}
        for perm in permutations(lista):
            if all(abs(i - rank[c[1]]) <= janela for i, c in enumerate(perm)):
                yield perm
        return
    yield tuple(base)


def _organizar(lista, pos, entrada, lado, x0, bw, alturas, H, placa, passo):
    """Escolhe a ordem das caixas e das faixas que não deixa linhas se cruzarem.

    Testa todas as ordens das caixas (até 7! = 5040) e os dois sentidos de faixa; fica com a de menos
    cruzamentos e, empatando, a de linhas mais curtas (caixa perto da altura do seu conector).
    """
    from itertools import permutations
    bx0, by0, bx1, by1 = placa
    n = len(lista)
    livre = H - 4 - sum(alturas.values())
    gap = max(3.0, livre / max(1, n - 1))                     # espaço entre caixas distribuído por igual

    def posicoes(perm):
        ys, y = [], 2.0
        for c in perm:
            ys.append(y)
            y += alturas[c[1]] + gap
        return ys
    sinal = -1 if lado == "esq" else 1
    borda = bx0 if lado == "esq" else bx1
    folga = 4.5 if lado == "esq" else 2.5          # à esquerda, por fora do painel traseiro (I/O)
    ex = x0 + bw if lado == "esq" else x0
    P = {c[1]: pos(c[1]) for c in lista}
    melhor = None
    grupos = ("lado", "topo", "baixo")
    estrategias_x = [("slot", False), ("slot", True)] + [(g, inv) for g in permutations(grupos) for inv in (False, True)]

    def avaliar(perm):
        nonlocal melhor
        local = None
        for ex_tipo, inv_x in estrategias_x:
            if ex_tipo == "slot":
                seq = list(perm)
            else:
                seq = [c for g in ex_tipo for c in perm if entrada.get(c[1], "baixo") == g]
            if inv_x:
                seq = seq[::-1]
            fx = {c[1]: borda + sinal * (folga + i * passo) for i, c in enumerate(seq)}
            for inv_t, inv_b in ((False, False), (False, True), (True, False), (True, True)):
                fy = {}
                for grupo, base, s, inv in (("topo", by0, -1, inv_t), ("baixo", by1, 1, inv_b)):
                    g = [c for c in perm if entrada.get(c[1], "baixo") == grupo]
                    if inv:
                        g = g[::-1]
                    for j, c in enumerate(g):
                        fy[c[1]] = base + s * (2.5 + j * passo)
                pts_all, custo_len = [], 0.0
                ys_perm = posicoes(perm)
                for i, c in enumerate(perm):
                    nome = c[1]
                    px, py = P[nome]
                    cy = ys_perm[i] + alturas[nome] / 2
                    if entrada.get(nome, "baixo") == "lado":
                        pts = [(ex, cy), (fx[nome], cy), (fx[nome], py), (px, py)]
                    else:
                        pts = [(ex, cy), (fx[nome], cy), (fx[nome], fy[nome]), (px, fy[nome]), (px, py)]
                    pts_all.append(pts)
                    custo_len += sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(pts, pts[1:]))
                cr = _cruzamentos(pts_all)
                custo = cr * 10000 + custo_len
                if melhor is None or custo < melhor[0]:
                    melhor = (custo, perm, fx, fy, pts_all, cr, ys_perm)
                if local is None or custo < local:
                    local = custo
        return local

    for perm in _ordens_candidatas(lista, lambda c: P[c[1]][1]):
        avaliar(perm)
    if len(lista) > 8:                                             # lista grande: subida de encosta por trocas
        atual = list(melhor[1])
        c_atual = melhor[0]
        for _ in range(60):
            if melhor[5] == 0:
                break
            melhorou = False
            for i in range(len(atual)):
                for j in range(i + 1, min(len(atual), i + 4)):
                    viz = atual[:]
                    viz[i], viz[j] = viz[j], viz[i]
                    c = avaliar(tuple(viz))
                    if c < c_atual:
                        atual, c_atual, melhorou = viz, c, True
            if not melhorou:
                break
    _, perm, fx, fy, pts_all, cr, slots = melhor
    caminhos = {"ordem": list(perm), "cruzamentos": cr}
    for c, pts in zip(perm, pts_all):
        caminhos[c[1]] = "M" + " ".join(f"{'' if k == 0 else ('H' if pts[k][1] == pts[k-1][1] else 'V')}"
                                         f"{(f'{pts[k][0]:.1f} {pts[k][1]:.1f}' if k == 0 else (f'{pts[k][0]:.1f}' if pts[k][1] == pts[k-1][1] else f'{pts[k][1]:.1f}'))}"
                                         for k in range(len(pts)))
    return slots, fx, fy, caminhos


CSS_FOLHAS = r"""
.folhas{display:grid;gap:24px;justify-items:center}
.folha{position:relative;background:#fff;color:#111;box-shadow:0 2px 12px rgba(0,0,0,.25);overflow:hidden;
--surface:#fff;--ink:#111;--muted:#555;--case:#f4f5f6;--case-line:#9aa3ad;--art-ink:#222;--art-paper:#fbfaf6;color-scheme:light}
.a3-retrato{width:297mm;height:420mm}
.moldura{position:absolute;left:25mm;top:10mm;right:10mm;bottom:10mm;border:.5mm solid #111}
.desenho{position:absolute}
.cota-escala{position:absolute;font:3mm var(--font);color:#333;width:185mm}
.tab-folha{position:absolute;border-collapse:collapse;font:3.1mm/1.35 var(--font)}
.tab-folha td{border-bottom:.2mm solid #bbb;padding:.8mm 1.5mm;vertical-align:top}
.tab-folha .n{width:5mm;height:5mm;font-size:2.6mm}.tab-folha.compacta{font-size:2.8mm}.tab-folha.compacta td{padding:.45mm 1.5mm}.tab-folha.compacta .n{width:4.6mm;height:4.6mm;font-size:2.5mm}
.legenda{position:absolute;right:0;bottom:0;width:178mm;border-collapse:collapse;font:2.6mm/1.3 var(--font);background:#fff}
.legenda td{border:.3mm solid #111;padding:1mm 1.6mm;vertical-align:top}.legenda b{font-size:2.5mm;color:#444;font-weight:600}
.legenda .lg-tit{font:700 3.6mm var(--font)}.legenda .lg-nota{font-size:2.5mm;color:#333}
.botao-imprimir{justify-self:start;font:600 15px var(--font);padding:9px 16px;border-radius:999px;border:1.5px solid var(--ink);background:var(--surface);color:var(--ink);cursor:pointer}
.folhas{overflow-x:auto;padding:4px}@media screen{.folhas .folha{zoom:.42}}@media screen and (max-width:700px){.folhas .folha{zoom:.2}}
@media screen and (min-width:1100px){.folhas .folha{zoom:.55}}
@page{size:A3 portrait;margin:0}
@media print{
  body{background:#fff}
  main>*:not(.folhas-sec){display:none!important}
  .folhas-sec{padding:0;border:0;background:none}.folhas-sec>h2,.folhas-sec>p,.botao-imprimir{display:none}
  html,body{margin:0;padding:0}main{display:block;padding:0;margin:0;max-width:none}
  .folhas{display:block;padding:0;overflow:visible}.folha{box-shadow:none;zoom:1;break-after:page;break-inside:avoid;margin:0}
  .folha:last-child{break-after:auto}
}
"""


CSS_1A1 = r"""
.lider{fill:none;stroke-width:.6;stroke-linejoin:round}.lider.pwm{stroke:var(--pwm)}.lider.dc{stroke:var(--dc)}.lider.argb{stroke:var(--argb)}
.lider.free{stroke:var(--free)}.lider.danger{stroke:var(--danger)}.lider.pwr{stroke:var(--psu)}.lider.fp{stroke:var(--fp)}
.mk.pwm{stroke:var(--pwm)}.mk.dc{stroke:var(--dc)}.mk.argb{stroke:var(--argb)}.mk.free{stroke:var(--free)}.mk.danger{stroke:var(--danger)}
.mk.pwr{stroke:var(--psu)}.mk.fp{stroke:var(--fp)}
.cham rect{fill:#fff;stroke-width:.45}.cham.pwm rect{stroke:var(--pwm)}.cham.dc rect{stroke:var(--dc)}.cham.argb rect{stroke:var(--argb)}
.cham.free rect{stroke:var(--free)}.cham.danger rect{stroke:var(--danger)}.cham.pwr rect{stroke:var(--psu)}.cham.fp rect{stroke:var(--fp)}
.bd.free circle{fill:var(--free)}.bd.danger circle{fill:var(--danger)}
.ch-t{fill:#111;font:700 2.8px var(--font)}.ch-d{fill:#333;font:2.5px var(--font)}.cota-p{fill:#444;font:2.8px var(--font)}.notas{position:absolute;font:3.1mm/1.45 var(--font);color:#222}.notas h3{font:700 3.2mm var(--font);margin:0 0 1.5mm}.notas ul,.notas ol{margin:0 0 3mm;padding-left:5mm}.notas li{margin-bottom:1mm}.passos ol{columns:2;column-gap:8mm}
"""
