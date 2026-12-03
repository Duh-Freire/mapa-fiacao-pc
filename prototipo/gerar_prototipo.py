"""Protótipo v2 do mapa: placa real (manual Gigabyte, p. 4), decisão de montagem com recomendação,
peças desenhadas com mais detalhe, vista geral + placa ampliada com chamadas numeradas.

Não faz parte do pacote ainda: serve para aprovar o visual antes de levar para fiacao/html_mapa.py.
Uso: python prototipo/gerar_prototipo.py   (gera prototipo/mapa_prototipo.html)
"""
import os
import re
from html import escape as e
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import escala  # noqa: E402

AQUI = Path(__file__).parent
_PAGINA_DO_MANUAL = AQUI / "vista_superior.svg"   # página do manual: fica fora do git; sem ela, o protótipo sai sem a arte
ART = _PAGINA_DO_MANUAL.read_text(encoding="utf-8") if _PAGINA_DO_MANUAL.exists() else "<svg></svg>"
CROP = (62, 112, 512, 600)  # recorte da placa na página do manual (unidades do PDF)

# Centro de cada conector, medido na arte do manual (p. 4), em unidades do PDF.
CONN = {
    "CPU_FAN": (343.1, 152.0), "SYS_FAN1": (160.2, 368.4), "SYS_FAN2": (422.7, 531.2),
    "D_LED1": (198.7, 529.2), "D_LED2": (485.6, 199.4),
    "LED_C1": (172.5, 529.0), "LED_C2": (474.4, 199.4), "LED_CPU": (186.9, 369.7),
    "SOCKET": (281.0, 262.0),
    "ATX_12V": (171.7, 149.7), "ATX": (479.0, 251.0), "PCIEX16": (236.0, 434.7),
    "F_PANEL": (387.3, 531.2), "F_U32": (332.5, 528.3), "F_USB1": (288.7, 527.8), "F_AUDIO": (125.5, 528.3),
}

FONTE_MONTECH = "https://www.montechpc.com/x3-mesh"
FONTE_GB = "https://download.gigabyte.com/FileList/Manual/mb_manual_b550m-aorus-elite_e_1201.pdf"


def arte_placa():
    corpo = ART[ART.index(">") + 1: ART.rindex("</svg>")]
    x0, y0, x1, y1 = CROP
    fica = []
    for p in re.findall(r"<path [^>]*/>", corpo):
        nums = [float(n) for n in re.findall(r"-?\d+\.?\d*", re.search(r'd="([^"]*)"', p).group(1))]
        xs, ys = nums[0::2], nums[1::2]
        if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
            continue
        p = p.replace('fill="#231f20"', 'class="ink"').replace('fill="#ffffff"', 'class="paper"')
        fica.append(p.replace('stroke="#231f20"', 'class="ink-s"'))
    return "".join(fica)


ARTE = arte_placa()


def placa(ox, oy, s=1.0, id_ref=None):
    """Arte da placa com o canto do recorte em (ox, oy) e escala s. Devolve (svg, função de ponto)."""
    tx, ty = ox - CROP[0] * s, oy - CROP[1] * s
    if id_ref:
        g = f'<use href="#{id_ref}" transform="translate({tx:.1f} {ty:.1f}) scale({s})"/>'
    else:
        g = f'<g transform="translate({tx:.1f} {ty:.1f}) scale({s})">{ARTE}</g>'
    w, h = (CROP[2] - CROP[0]) * s, (CROP[3] - CROP[1]) * s
    bandeja = f'<rect x="{ox-10:.1f}" y="{oy-8:.1f}" width="{w+20:.1f}" height="{h+14:.1f}" rx="10" class="tray"/>'
    return bandeja + g, (lambda nome: (tx + CONN[nome][0] * s, ty + CONN[nome][1] * s))


# ---------------------------------------------------------------- peças

def fan(cx, cy, r, rotulo, luz=None, fluxo=None, fantasma=False, sub=None):
    """Fan visto de frente: moldura com cantos chanfrados, calços, 9 pás curvas, cubo e anel de LED."""
    if fantasma:
        return (f'<g transform="translate({cx} {cy})" class="ghost"><rect x="{-r}" y="{-r}" width="{2*r}" height="{2*r}" rx="{r*.14:.1f}"/>'
                f'<circle r="{r*.9:.1f}"/><text y="4" text-anchor="middle">{e(rotulo)}</text></g>')
    c = r * 0.16
    moldura = (f'M{-r+c:.1f} {-r} H{r-c:.1f} L{r} {-r+c:.1f} V{r-c:.1f} L{r-c:.1f} {r} H{-r+c:.1f} L{-r} {r-c:.1f} V{-r+c:.1f}Z')
    pas = "".join(
        f'<path class="blade" transform="rotate({i*40})" d="M{r*.05:.1f} {-r*.24:.1f} C{r*.30:.1f} {-r*.52:.1f} {r*.66:.1f} {-r*.62:.1f} '
        f'{r*.80:.1f} {-r*.36:.1f} C{r*.58:.1f} {-r*.30:.1f} {r*.36:.1f} {-r*.16:.1f} {r*.22:.1f} {-r*.04:.1f}Z"/>' for i in range(9))
    calcos = "".join(f'<rect x="{sx*r*.86 - r*.1:.1f}" y="{sy*r*.86 - r*.1:.1f}" width="{r*.2:.1f}" height="{r*.2:.1f}" rx="{r*.05:.1f}" class="pad"/>'
                     for sx in (-1, 1) for sy in (-1, 1))
    anel = ""
    if luz == "argb":
        anel = f'<circle r="{r*.9:.1f}" class="glow-argb"/><circle r="{r*.9:.1f}" class="ring-argb"/>'
    elif luz == "rgb":
        anel = f'<circle r="{r*.9:.1f}" class="glow-rgb"/><circle r="{r*.9:.1f}" class="ring-rgb"/>'
    seta = ""
    if fluxo:
        cls = "in" if fluxo == "entrada" else "out"
        seta = f'<g class="flow {cls}"><path d="M{-r*.28:.1f} {r+12:.1f} l{r*.28:.1f} 10 l{r*.28:.1f} -10"/></g>'
    rot = f'<text class="t-hub" y="4" text-anchor="middle">{e(rotulo)}</text>'
    sub_t = f'<text class="t-sub" y="{r+(34 if fluxo else 18):.0f}" text-anchor="middle">{e(sub)}</text>' if sub else ""
    return (f'<g transform="translate({cx} {cy})"><path d="{moldura}" class="frame"/>{calcos}'
            f'<circle r="{r*.95:.1f}" class="throat"/>{anel}<g class="spin">{pas}</g>'
            f'<circle r="{r*.25:.1f}" class="hubc"/><circle r="{r*.17:.1f}" class="hub-sticker"/>{rot}</g>'
            f'<g transform="translate({cx} {cy})">{seta}{sub_t}</g>')


def radiador(x, y, w, h, vertical=False):
    """Radiador com aletas, tanques nas pontas e duas conexões G1/4 num dos tanques."""
    t = 22  # tanque
    if not vertical:
        corpo = f'<rect x="{x+t}" y="{y}" width="{w-2*t}" height="{h}" class="core"/>'
        tanques = (f'<rect x="{x}" y="{y-3}" width="{t}" height="{h+6}" rx="4" class="tank"/>'
                   f'<rect x="{x+w-t}" y="{y-3}" width="{t}" height="{h+6}" rx="4" class="tank"/>')
        fit = [(x + w - t / 2, y + h * .3), (x + w - t / 2, y + h * .7)]
    else:
        corpo = f'<rect x="{x}" y="{y+t}" width="{w}" height="{h-2*t}" class="core"/>'
        tanques = (f'<rect x="{x-3}" y="{y}" width="{w+6}" height="{t}" rx="4" class="tank"/>'
                   f'<rect x="{x-3}" y="{y+h-t}" width="{w+6}" height="{t}" rx="4" class="tank"/>')
        fit = [(x + w * .3, y + t / 2), (x + w * .7, y + t / 2)]
    fits = "".join(f'<circle cx="{fx}" cy="{fy}" r="7" class="fitting"/><circle cx="{fx}" cy="{fy}" r="3" class="fitting-in"/>' for fx, fy in fit)
    return corpo + tanques + fits, fit


def bomba(cx, cy):
    return (f'<g transform="translate({cx} {cy})"><rect x="-62" y="-62" width="124" height="124" rx="22" class="pump-base"/>'
            f'<circle r="50" class="pump-cap"/><circle r="40" class="glow-argb"/><circle r="40" class="ring-argb thin"/>'
            f'<circle r="30" class="pump-face"/><text class="t-hub" y="-2" text-anchor="middle">BOMBA</text>'
            f'<text class="t-sub2" y="13" text-anchor="middle">logo ARGB</text></g>')


def fonte(x, y):
    return (f'<rect x="{x}" y="{y}" width="340" height="100" rx="8" class="pwr"/>'
            f'<rect x="{x+190}" y="{y+10}" width="140" height="80" rx="6" fill="url(#grade-psu)" class="psu-grill"/>'
            f'<text class="t-dark-b" x="{x+16}" y="{y+30}">MSI MAG A650BN</text>'
            f'<text class="t-dark-s" x="{x+16}" y="{y+48}">650 W · cabos fixos</text>'
            f'<text class="t-dark-s" x="{x+16}" y="{y+64}">5 SATA · 2 Molex</text>'
            f'<path d="M{x+60} {y} C{x+60} {y-30} {x+90} {y-40} {x+110} {y-60}" class="sleeve"/>')


def badge(x, y, n, cls, id_="", dono=None):
    dono = dono or id_
    return (f'<g class="badge {cls}"><circle cx="{x:.1f}" cy="{y:.1f}" r="11"{escala.marca("marcador", id_, dono)}/>'
            f'<text x="{x:.1f}" y="{y+4.5:.1f}" text-anchor="middle"{escala.marca("texto", id_ + ".n" if id_ else "", dono)}>{n}</text></g>')


def rota_d(d, r=12):
    """Caminho ortogonal (M x y, H x, V y) com cantos arredondados de raio r."""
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


def fio(d, cls, atras=False):
    return f'<path d="{d}" class="wire {cls}{" behind" if atras else ""}"/>'


# ---------------------------------------------------------------- vista geral (por opção)

def vista_geral(opcao, camada):
    W, H = 1120, 1060
    BX, BY = 230, 215
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Gabinete pela lateral, opção {opcao}">']
    s.append('<rect x="20" y="20" width="1080" height="1020" rx="22" class="case"/>')
    s.append('<rect x="20" y="20" width="1080" height="1020" rx="22" fill="url(#grade-mesh)" opacity=".35"/>')
    s.append('<text class="t-case" x="44" y="50">TRASEIRA</text><text class="t-case" x="1076" y="50" text-anchor="end">FRENTE (grade mesh)</text>')
    s.append('<text class="t-case" x="560" y="50" text-anchor="middle">TOPO</text>')
    s.append('<rect x="40" y="868" width="1040" height="152" rx="10" class="shroud-box"/>')
    s.append('<text class="t-case" x="60" y="892">SHROUD · cobre a fonte · aceita 2 fans de 120 mm</text>')

    art, pt = placa(BX, BY, 1.0, id_ref="arte-placa")
    s.append(art)
    s.append(f'<text class="t-title" x="{BX-10}" y="{BY+500}">Gigabyte B550M AORUS ELITE · desenho do manual, p. 4</text>')
    sock = pt("SOCKET")

    # fans do gabinete e radiador
    if opcao == "A":
        core, fits = radiador(300, 62, 480, 84)
        s.append(core)
        s.append(fan(420, 104, 46, "R1", luz="argb", fluxo="saida"))
        s.append(fan(660, 104, 46, "R2", luz="argb", fluxo="saida"))
        s.append('<text class="t-lbl" x="290" y="98" text-anchor="end">Radiador 240 mm</text><text class="t-lbl" x="290" y="114" text-anchor="end">R1 e R2: saída</text>')
        for i, y in enumerate((300, 510, 720)):
            s.append(fan(985, y, 92, f"F{i+1}", luz="rgb", fluxo="entrada", sub="140 mm · entrada"))
        s.append(fan(115, 270, 62, "T", luz="rgb", fluxo="saida", sub="120 mm · saída"))
        s.append(fan(700, 950, 52, "S1", fantasma=True))
        s.append(fan(830, 950, 52, "S2", fantasma=True))
        s.append('<text class="t-lbl" x="765" y="1030" text-anchor="middle">Opcional: os 2 fans de 120 mm do topo do X3 aqui</text>')
        tubo_dest = fits
    else:
        core, fits = radiador(890, 230, 84, 480, vertical=True)
        s.append(core)
        s.append(fan(932, 360, 46, "R1", luz="argb", fluxo="entrada"))
        s.append(fan(932, 590, 46, "R2", luz="argb", fluxo="entrada"))
        s.append('<text class="t-lbl" x="932" y="740" text-anchor="middle">Radiador 240 mm na frente</text>')
        s.append('<text class="t-warn" x="932" y="758" text-anchor="middle">fora da ficha de suporte da Montech</text>')
        for i, y in enumerate((300, 470, 640)):
            s.append(fan(1050, y, 40, f"F{i+1}", fantasma=True))
        s.append('<text class="t-lbl" x="1050" y="700" text-anchor="middle">3× 140 mm</text><text class="t-lbl" x="1050" y="716" text-anchor="middle">retirados</text>')
        s.append(fan(420, 104, 46, "T1", luz="rgb", fluxo="saida"))
        s.append(fan(660, 104, 46, "T2", luz="rgb", fluxo="saida"))
        s.append('<text class="t-lbl" x="368" y="98" text-anchor="end">2 fans de 120 mm</text><text class="t-lbl" x="368" y="114" text-anchor="end">do X3 · saída</text>')
        s.append(fan(115, 270, 62, "T", luz="rgb", fluxo="saida", sub="120 mm · saída"))
        tubo_dest = fits

    # mangueiras da bomba até o radiador
    (f1x, f1y), (f2x, f2y) = tubo_dest
    s.append(f'<path d="M{sock[0]+44} {sock[1]-30} C{sock[0]+200} {sock[1]-60} {f1x} {f1y+160} {f1x} {f1y}" class="tube"/>')
    s.append(f'<path d="M{sock[0]+48} {sock[1]+4} C{sock[0]+230} {sock[1]-20} {f2x} {f2y+180} {f2x} {f2y}" class="tube"/>')
    s.append(bomba(*sock))

    s.append(fonte(70, 906))

    # placa de vídeo no PCIEX16 (translúcida para não esconder os conectores de baixo)
    gx, gy = pt("PCIEX16")
    g_esq = BX + (73 - CROP[0]) - 8
    g_dir = g_esq + round(269 * (CROP[2] - CROP[0]) / 244)  # 269 mm (asrock.com) na escala da placa mATX de 244 mm
    s.append(f'<g class="gpu"><rect x="{g_esq}" y="{gy-6}" width="{g_dir-g_esq}" height="118" rx="10"/>'
             f'<rect x="{g_esq-6}" y="{gy-12}" width="10" height="130" rx="2" class="gpu-bracket"/>'
             f'<circle cx="{g_esq+150}" cy="{gy+56}" r="46" class="gpu-fan"/><circle cx="{g_esq+350}" cy="{gy+56}" r="46" class="gpu-fan"/>'
             f'<text x="{g_esq+250}" y="{gy+20}" text-anchor="middle">ASRock RX 6600 Challenger D · 269 mm</text></g>')
    gp = (g_dir - 40, gy - 6)
    s.append(f'<rect x="{gp[0]-16}" y="{gp[1]-8}" width="32" height="12" rx="2" class="gpu-pwr"/>')

    P = {k: pt(k) for k in CONN}
    cf, s1, s2, d1, atx, a12 = P["CPU_FAN"], P["SYS_FAN1"], P["SYS_FAN2"], P["D_LED1"], P["ATX"], P["ATX_12V"]
    sx_, sy_ = sock

    def ponta(nome, n, cls, dx=16, dy=-16, xy=None):
        x, y = xy or P[nome]
        s.append(f'<circle cx="{x}" cy="{y}" r="5" class="end {cls}"/>')
        s.append(badge(x + dx, y + dy, n, cls))

    # chicote Molex dos fans do X3 (nas duas camadas: alimenta motor e LED fixo)
    molex_dir = "M410 948 H870 V300 H893" if opcao == "A" else "M410 948 H870 V210 H700 V150"
    s.append(fio(rota_d(molex_dir), "molex", True))
    s.append(fio(rota_d("M115 332 V352 H45 V960 H70"), "molex", True))
    s.append(badge(640, 948, 6, "molex"))

    if camada == "energia":
        if opcao == "A":
            s.append(fio(rota_d(f"M420 150 V172 H{cf[0]} V{cf[1]-8}"), "pwm"))
            s.append(fio(rota_d(f"M660 150 V184 H372 V{s1[1]} H{s1[0]+8}"), "pwm", True))
        else:
            s.append(fio(rota_d(f"M886 340 H835 V172 H{cf[0]} V{cf[1]-8}"), "pwm", True))
            s.append(fio(rota_d(f"M886 590 H850 V184 H372 V{s1[1]} H{s1[0]+8}"), "pwm", True))
        s.append(fio(rota_d(f"M{sx_} {sy_+62} V745 H{s2[0]} V{s2[1]+8}"), "dc", True))
        s.append(fio(rota_d(f"M380 906 V850 H805 V{atx[1]} H{atx[0]+12}"), "pwr", True))
        s.append(fio(rota_d(f"M110 906 V880 H196 V196 H{a12[0]} V{a12[1]-8}"), "pwr", True))
        s.append(fio(rota_d(f"M330 906 V835 H790 V505 H{gp[0]} V{gp[1]-8}"), "pwr", True))
        ponta("CPU_FAN", 1, "pwm"); ponta("SYS_FAN1", 2, "pwm"); ponta("SYS_FAN2", 3, "dc")
        ponta("ATX", 7, "pwr"); ponta("ATX_12V", 8, "pwr"); ponta(None, 9, "pwr", 26, -16, gp)
    else:
        # ARGB: R1 -> D_LED1 (entra por cima, por trás da bandeja); R2 na passagem do R1; bomba na passagem do R2
        if opcao == "A":
            s.append(fio(rota_d(f"M390 150 V172 H196 V600 H{d1[0]} V{d1[1]-8}"), "argb", True))
            s.append(fio("M466 104 H614", "argb"))
            s.append(fio(rota_d(f"M{sx_} {sy_-62} V190 H660 V150"), "argb"))
        else:
            s.append(fio(rota_d(f"M886 360 H760 V172 H196 V600 H{d1[0]} V{d1[1]-8}"), "argb", True))
            s.append(fio("M932 406 V544", "argb"))
            s.append(fio(rota_d(f"M{sx_} {sy_-62} V190 H745 V610 H886"), "argb", True))
        # painel frontal: faixas paralelas, encaixadas umas dentro das outras para não cruzar
        s.append('<g class="fp-box"><rect x="780" y="210" width="70" height="34" rx="6"/><text x="815" y="231" text-anchor="middle">painel</text></g>')
        faixas = [("F_PANEL", 10, 790, 760), ("F_U32", 11, 805, 775), ("F_USB1", 12, 820, 790), ("F_AUDIO", 13, 835, 805)]
        for nome, n, lx, ly in faixas:
            x, y = P[nome]
            s.append(fio(rota_d(f"M{lx} 244 V{ly} H{x} V{y+8}"), "fp", True))
            ponta(nome, n, "fp", 14, 18)
        ponta("D_LED1", 4, "argb")
        x, y = P["D_LED2"]; s.append(f'<circle cx="{x}" cy="{y}" r="9" class="mk free"/>'); s.append(badge(x + 16, y - 16, 5, "free"))
        for nome in ("LED_C1", "LED_C2", "LED_CPU"):
            x, y = P[nome]; s.append(f'<circle cx="{x}" cy="{y}" r="9" class="mk danger"/>')
        s.append('<text class="t-lbl" x="560" y="1030" text-anchor="middle">Fans do X3: LED RGB fixo no próprio chicote Molex (6); o botão LED do topo vai nele.</text>')
    s.append("</svg>")
    return "\n".join(s)


# ---------------------------------------------------------------- placa ampliada

CHAMADAS = [  # (n, conector, lado, classe, título, detalhe)
    (1, "SYS_FAN1", "esq", "pwm", "SYS_FAN1 ← motor do R1", "Fan de 4 pinos (PWM). O cabo desce reto do R1, sem cruzar outros."),
    (2, "CPU_FAN", "dir", "pwm", "CPU_FAN ← motor do R2", "Precisa ter fan aqui, senão o BIOS acusa falha. R1 e R2 trocados: tanto faz para o BIOS."),
    (3, "SYS_FAN2", "dir", "dc", "SYS_FAN2 ← bomba (3 pinos)", "No BIOS: Smart Fan 5 › SYS_FAN2 › Fan Control Mode = Voltage (manual p. 32)."),
    (4, "D_LED1", "esq", "argb", "D_LED1 ← R1 → R2 → bomba", "ARGB 5 V, até 5 A e 1000 LEDs (manual p. 15). Seta do plugue no pino 1 (5 V)."),
    (5, "D_LED2", "dir", "free", "D_LED2 livre", "Porta de teste: ligue uma peça sozinha aqui para saber se o LED dela funciona."),
    ("!", "LED_C1", "esq", "danger", "LED_C1 · LED_CPU: 12 V", "RGB de 4 pinos. Plugue ARGB de 3 pinos aqui queima os LEDs."),
    ("!", "LED_C2", "dir", "danger", "LED_C2: 12 V", "Fica ao lado do D_LED2. Não confunda os dois."),
    (7, "ATX", "dir", "pwr", "ATX ← 24 pinos da fonte", "Encaixa de um jeito só; empurre até a trava estalar (manual p. 14)."),
    (8, "ATX_12V", "esq", "pwr", "ATX_12V ← CPU 4+4 da fonte", "Junte as duas metades 4+4. Sem esse cabo o PC não liga (manual p. 14)."),
    (9, "PCIEX16", "esq", "pwr", "PCIEX16 ← RX 6600 Challenger D", "Slot de cima. 1 conector de 8 pinos: um cabo PCIe 6+2 da fonte, com as duas partes juntas (asrock.com)."),
    (10, "F_PANEL", "dir", "fp", "F_PANEL ← botões e LEDs", "Power, reset e LEDs do gabinete. Fios têm + e −: siga o desenho do manual, p. 18."),
    (11, "F_U32", "dir", "fp", "F_U32 ← USB 3.0 do painel", "Cabo grosso de 19 pinos; a posição 20 não tem pino e serve de guia (p. 18)."),
    (12, "F_USB1", "esq", "fp", "F_USB1 ← USB 2.0 do painel", "As 2 portas USB 2.0 do X3 num conector só; posição 9 sem pino (p. 19)."),
    (13, "F_AUDIO", "esq", "fp", "F_AUDIO ← áudio do painel", "Conector \"HD AUDIO\"; a posição 8 não tem pino e serve de guia (manual p. 17)."),
]


def placa_ampliada():
    s_ = 1.45
    W = 1280
    ox, oy = 314, 40
    art, pt = placa(ox, oy, s_, id_ref="arte-placa")
    H = int(oy + (CROP[3] - CROP[1]) * s_ + 40)
    # marcação para o verificador: ids com prefixo "tp." (placa ampliada da tela); a arte e a bandeja são fundo
    out = [f'<svg data-id="tela-placa" viewBox="0 0 {W} {H}" role="img" aria-label="Placa-mãe ampliada com os conectores usados numerados">',
           art.replace('class="tray"', 'class="tray" data-v="arte" data-id="tp.bandeja"', 1)
              .replace('<use href="#arte-placa"', '<use data-v="arte" data-id="tp.arte" href="#arte-placa"', 1)]
    esq = [c for c in CHAMADAS if c[2] == "esq"]
    dir_ = [c for c in CHAMADAS if c[2] == "dir"]

    def bloco(lista, x, ancora):
        # cada chamada tenta ficar na altura do seu conector; empurra para baixo se encostar na anterior
        lista = sorted(lista, key=lambda c: pt(c[1])[1])
        alvos, ult = [], -1e9
        for c in lista:
            y = max(pt(c[1])[1], ult + 98, 50)
            alvos.append(y); ult = y
        excesso = alvos[-1] - (H - 60) if alvos else 0
        if excesso > 0:  # passou do fim: sobe o bloco todo, mantendo o espaçamento
            alvos = [max(50 + i * 98, y - excesso) for i, y in enumerate(alvos)]
        for cy, (n, nome, lado, cls, tit, det) in zip(alvos, lista):
            px, py = pt(nome)
            bw = 270
            bx = x if ancora == "esq" else x - bw
            ex = bx + bw if ancora == "esq" else bx
            dono = f"tp.ch.{nome}"
            M = escala.marca
            out.append(f'<path d="M{ex} {cy} L{(ex + px) / 2:.1f} {cy} L{(ex + px) / 2:.1f} {py:.1f} L{px:.1f} {py:.1f}" class="leader {cls}"{M("linha", dono + ".lider", dono)}/>')
            out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="11" class="mk {cls}"{M("marcador", dono + ".mk", dono)}/>')
            out.append(f'<g class="callout {cls}"><rect x="{bx}" y="{cy-34}" width="{bw}" height="88" rx="10"{M("caixa", dono, dono)}/>')
            out.append(badge(bx + 22, cy - 12, n, cls, dono + ".bd", dono))
            out.append(f'<text class="c-tit" x="{bx+40}" y="{cy-7}"{M("texto", dono + ".t", dono)}>{e(tit)}</text>')
            linhas, cur = [], ""
            for palavra in det.split():
                if len(cur) + len(palavra) > 40:
                    linhas.append(cur); cur = palavra
                else:
                    cur = (cur + " " + palavra).strip()
            linhas.append(cur)
            for j, l in enumerate(linhas[:3]):
                out.append(f'<text class="c-det" x="{bx+14}" y="{cy+16+j*16}"{M("texto", dono + f".d{j+1}", dono)}>{e(l)}</text>')
            out.append("</g>")

    bloco(esq, 20, "esq")
    bloco(dir_, W - 20, "dir")
    lx, ly = pt("LED_CPU")  # 12 V sem chamada própria (citado na chamada do LED_C1)
    out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="11" class="mk danger"{escala.marca("marcador", "tp.led.LED_CPU.mk", "tp.led.LED_CPU")}/>')
    out.append(badge(lx + 18, ly - 14, "!", "danger", "tp.led.LED_CPU.bd", "tp.led.LED_CPU"))
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- página

CSS = r"""
:root{--bg:#f2f4f6;--surface:#fff;--ink:#17202a;--muted:#5b6672;--rule:#d5dbe2;
--pwm:#2f6fd6;--dc:#0f8fa8;--argb:#c8338a;--molex:#d9730a;--free:#1d7f52;--danger:#d93b3b;--warn:#8f5a0c;--warn-bg:#fbefd9;
--ok-bg:#e3f4ec;--art-ink:#2a2f36;--art-paper:#f7f4ec;--case:#e4e8ec;--case-line:#b3bcc6;--mesh:#c9d0d8;--in:#2a7fd6;--out:#d9573b;--psu:#a87b00;--fp:#6b7785;
--font:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0f1317;--surface:#171d24;--ink:#e6ebf0;--muted:#9aa6b3;--rule:#2a333d;
--pwm:#6ea0f2;--dc:#4cc3d9;--argb:#ec6bb5;--molex:#f2a04a;--free:#4cc48c;--danger:#f06c6c;--warn:#eab25c;--warn-bg:#3a2c14;--ok-bg:#16372a;
--art-ink:#c9d1da;--art-paper:#1b222a;--case:#141a20;--case-line:#34404c;--mesh:#222a33;--in:#6ea0f2;--out:#f08a6c;--psu:#e3c04a;--fp:#aab4c0;color-scheme:dark}}
:root[data-theme=dark]{--bg:#0f1317;--surface:#171d24;--ink:#e6ebf0;--muted:#9aa6b3;--rule:#2a333d;
--pwm:#6ea0f2;--dc:#4cc3d9;--argb:#ec6bb5;--molex:#f2a04a;--free:#4cc48c;--danger:#f06c6c;--warn:#eab25c;--warn-bg:#3a2c14;--ok-bg:#16372a;
--art-ink:#c9d1da;--art-paper:#1b222a;--case:#141a20;--case-line:#34404c;--mesh:#222a33;--in:#6ea0f2;--out:#f08a6c;--psu:#e3c04a;--fp:#aab4c0;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 var(--font)}
main{max-width:1240px;margin:0 auto;padding:24px 16px 56px;display:grid;gap:20px}main>*{min-width:0}
h1{font-size:28px;line-height:1.2;margin:0 0 6px;text-wrap:balance}h2{font-size:19px;margin:0 0 10px}
p{margin:0}.sub{color:var(--muted);max-width:78ch}
.panel{background:var(--surface);border:1px solid var(--rule);border-radius:14px;padding:18px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}.scroll svg{display:block;width:100%;min-width:900px;height:auto}.scroll svg.gab-svg{min-width:600px;max-width:880px;margin:0 auto}
.hint{display:none;font-size:13px;color:var(--muted);margin-bottom:6px}@media(max-width:900px){.hint{display:block}}
.legend{display:flex;flex-wrap:wrap;gap:8px 20px;list-style:none;margin:0;padding:0;font-size:14px;color:var(--muted)}
.legend li{display:flex;align-items:center;gap:8px}.sw{width:30px;border-top:4px solid}
.sw.pwm{border-color:var(--pwm)}.sw.dc{border-color:var(--dc)}.sw.argb{border-color:var(--argb)}.sw.molex{border-color:var(--molex)}
.sw.behind{border-top:3px dashed var(--muted)}.sw.in{border-color:var(--in)}.sw.out{border-color:var(--out)}
.sw.free,.sw.danger{width:14px;height:14px;border-radius:50%;border:3px solid}.sw.free{border-color:var(--free);border-style:dashed}.sw.danger{border-color:var(--danger)}
/* decisão */
.opts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;margin-top:12px}
input.opt{position:absolute;opacity:0;pointer-events:none}
.card{display:block;border:2px solid var(--rule);border-radius:12px;padding:14px 16px;cursor:pointer;background:var(--surface)}
.card h3{margin:0 0 4px;font-size:17px}.card ul{margin:8px 0 0;padding-left:20px;font-size:14.5px;display:grid;gap:4px}
.tag{display:inline-block;font-size:12.5px;font-weight:600;padding:2px 9px;border-radius:999px;border:1px solid;margin-right:6px}
.tag.rec{color:var(--free);background:var(--ok-bg)}.tag.no{color:var(--warn);background:var(--warn-bg)}
.src{font-size:13px;color:var(--muted);margin-top:8px}
#op-a:checked~.opts label[for=op-a],#op-b:checked~.opts label[for=op-b]{border-color:var(--pwm);box-shadow:0 0 0 3px color-mix(in srgb,var(--pwm) 25%,transparent)}
#op-a:focus-visible~.opts label[for=op-a],#op-b:focus-visible~.opts label[for=op-b]{outline:2px solid var(--pwm);outline-offset:2px}
.view{display:none}#op-a:checked~#ly-e:checked~.views .v-a-e,#op-a:checked~#ly-l:checked~.views .v-a-l,#op-b:checked~#ly-e:checked~.views .v-b-e,#op-b:checked~#ly-l:checked~.views .v-b-l{display:block}.tabs{display:flex;gap:8px;margin:16px 0 10px;flex-wrap:wrap}.tabs label{cursor:pointer;padding:8px 14px;border-radius:999px;border:1.5px solid var(--rule);font-weight:600;font-size:14.5px}#ly-e:checked~.tabs label[for=ly-e],#ly-l:checked~.tabs label[for=ly-l]{background:var(--ink);color:var(--bg);border-color:var(--ink)}#ly-e:focus-visible~.tabs label[for=ly-e],#ly-l:focus-visible~.tabs label[for=ly-l]{outline:2px solid var(--pwm);outline-offset:2px}
.approve{margin-top:14px;padding:12px 14px;border-radius:10px;background:var(--warn-bg);color:var(--warn);font-size:14.5px}
figure{margin:0}figcaption{font-size:14px;color:var(--muted);margin-top:10px;max-width:90ch}
table{width:100%;border-collapse:collapse;font-size:15px}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--rule);vertical-align:top}
th{font-size:13px;color:var(--muted)}
.n{display:inline-grid;place-items:center;width:24px;height:24px;border-radius:50%;color:#fff;font:700 12px var(--font)}
.n.pwm{background:var(--pwm)}.n.dc{background:var(--dc)}.n.argb{background:var(--argb)}.n.free{background:var(--free)}.n.molex{background:var(--molex)}
@media(max-width:720px){thead{display:none}tr{display:block;border-bottom:1px solid var(--rule);padding:8px 0}td{display:block;border:0;padding:2px 0}}
/* SVG */
.ink{fill:var(--art-ink)}.ink-s{stroke:var(--art-ink)}.paper{fill:var(--art-paper)}
.case{fill:var(--case);stroke:var(--case-line);stroke-width:2}.shroud-box{fill:none;stroke:var(--case-line);stroke-width:1.5;stroke-dasharray:6 5}
.tray{fill:var(--art-paper);stroke:var(--case-line);stroke-width:1.5}
.t-case{fill:var(--muted);font:600 12px var(--font);letter-spacing:.12em}.t-title{fill:var(--muted);font:600 13px var(--font)}
.t-lbl{fill:var(--muted);font:13px var(--font)}.t-warn{fill:var(--warn);font:600 12.5px var(--font)}
.frame{fill:#1d2227;stroke:#56616d;stroke-width:1.5}.pad{fill:#3a434d}.throat{fill:#272e35;stroke:#3f4954;stroke-width:2}
.blade{fill:#4b5664;stroke:#6a7684;stroke-width:.7}.hubc{fill:#14181c;stroke:#59636e}.hub-sticker{fill:#20262c}
.ring-argb{fill:none;stroke:url(#arco);stroke-width:4}.ring-argb.thin{stroke-width:5}.glow-argb{fill:none;stroke:url(#arco);stroke-width:12;opacity:.35;filter:url(#brilho)}
.ring-rgb{fill:none;stroke:#e8ecf0;stroke-width:3;opacity:.7}.glow-rgb{fill:none;stroke:#ffffff;stroke-width:10;opacity:.18;filter:url(#brilho)}
.t-hub{fill:#f3f6f9;font:700 13px var(--font)}.t-sub{fill:var(--muted);font:12px var(--font)}.t-sub2{fill:#c3ccd5;font:11px var(--font)}
.flow path{fill:none;stroke-width:3;stroke-linecap:round;stroke-linejoin:round}.flow.in path{stroke:var(--in)}.flow.out path{stroke:var(--out)}
.ghost rect,.ghost circle{fill:none;stroke:var(--muted);stroke-width:1.5;stroke-dasharray:5 4;opacity:.7}.ghost text{fill:var(--muted);font:600 12px var(--font)}
.core{fill:url(#aletas);stroke:#4f5a66;stroke-width:1.5}.tank{fill:#22282e;stroke:#4f5a66;stroke-width:1.5}
.fitting{fill:#8a949f;stroke:#c3ccd5}.fitting-in{fill:#2a3036}
.pump-base{fill:#262c33;stroke:#56616d;stroke-width:1.5}.pump-cap{fill:#30373f;stroke:#cfd6de;stroke-width:2}.pump-face{fill:#15191d}
.tube{fill:none;stroke:#3d454e;stroke-width:13;stroke-linecap:round}
.psu{fill:#1d2227;stroke:#4a5461;stroke-width:1.5}.psu-grill{stroke:#3c454f}.sleeve{fill:none;stroke:#2a3036;stroke-width:16;stroke-linecap:round}
.t-dark-b{fill:#eef2f6;font:600 13px var(--font)}.t-dark-s{fill:#aab4be;font:12px var(--font)}
.wire{fill:none;stroke-width:4;stroke-linecap:round;stroke-linejoin:round}
.wire.pwm{stroke:var(--pwm)}.wire.dc{stroke:var(--dc)}.wire.argb{stroke:var(--argb)}.wire.molex{stroke:var(--molex)}
.wire.behind{stroke-dasharray:9 7;opacity:.8}
.end.pwm{fill:var(--pwm)}.end.dc{fill:var(--dc)}.end.argb{fill:var(--argb)}
.mk{fill:none;stroke-width:3}.mk.pwm{stroke:var(--pwm)}.mk.dc{stroke:var(--dc)}.mk.argb{stroke:var(--argb)}.mk.free{stroke:var(--free);stroke-dasharray:4 3}.mk.danger{stroke:var(--danger)}
.badge circle{stroke:var(--surface);stroke-width:2}.badge text{fill:#fff;font:700 12px var(--font)}
.badge.pwm circle{fill:var(--pwm)}.badge.dc circle{fill:var(--dc)}.badge.argb circle{fill:var(--argb)}.badge.free circle{fill:var(--free)}
.badge.molex circle{fill:var(--molex)}.badge.danger circle{fill:var(--danger)}
.leader{fill:none;stroke-width:2}.leader.pwm{stroke:var(--pwm)}.leader.dc{stroke:var(--dc)}.leader.argb{stroke:var(--argb)}.leader.free{stroke:var(--free)}.leader.danger{stroke:var(--danger)}
.callout rect{fill:var(--surface);stroke-width:1.5}.callout.pwm rect{stroke:var(--pwm)}.callout.dc rect{stroke:var(--dc)}.callout.argb rect{stroke:var(--argb)}
.callout.free rect{stroke:var(--free)}.callout.danger rect{stroke:var(--danger)}
.wire.pwr{stroke:var(--psu)}.wire.fp{stroke:var(--fp)}.end.pwr{fill:var(--psu)}.end.fp{fill:var(--fp)}
.badge.pwr circle{fill:var(--psu)}.badge.fp circle{fill:var(--fp)}.leader.pwr{stroke:var(--psu)}.leader.fp{stroke:var(--fp)}
.mk.pwr{stroke:var(--psu)}.mk.fp{stroke:var(--fp)}.callout.pwr rect{stroke:var(--psu)}.callout.fp rect{stroke:var(--fp)}
.n.pwr{background:var(--psu)}.n.fp{background:var(--fp)}.sw.pwr{border-color:var(--psu)}.sw.fp{border-color:var(--fp)}
.gpu rect{fill:#1c2126;stroke:#7d8894;stroke-width:2;opacity:.75}.gpu .gpu-bracket{fill:#8a949f;opacity:.9}
.gpu-fan{fill:none;stroke:#56616d;stroke-width:2;opacity:.7}.gpu text{fill:#d8dee5;font:600 12px var(--font)}
.gpu-pwr{fill:#111;stroke:var(--psu);stroke-width:1.5}
.fp-box rect{fill:var(--surface);stroke:var(--fp);stroke-width:1.5}.fp-box text{fill:var(--fp);font:600 11px var(--font)}
ol.passos{margin:0;padding-left:24px;display:grid;gap:8px}ol.passos li::marker{font-weight:700;color:var(--muted)}
.c-tit{fill:var(--ink);font:700 14px var(--font)}.c-det{fill:var(--muted);font:12.5px var(--font)}
"""

DEFS = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
        '<linearGradient id="arco" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#ff4d6d"/><stop offset=".33" stop-color="#ffd166"/>'
        '<stop offset=".66" stop-color="#4cc9f0"/><stop offset="1" stop-color="#b5179e"/></linearGradient>'
        '<filter id="brilho" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="5"/></filter>'
        '<pattern id="aletas" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="4" fill="#2b3239"/><path d="M0 0L4 4M4 0L0 4" stroke="#3b444e" stroke-width=".8"/></pattern>'
        '<pattern id="grade-psu" width="10" height="9" patternUnits="userSpaceOnUse"><rect width="10" height="9" fill="#171b1f"/>'
        '<path d="M2.5 1L7.5 1L10 4.5L7.5 8L2.5 8L0 4.5Z" fill="#2a3138"/></pattern>'
        '<pattern id="grade-mesh" width="8" height="8" patternUnits="userSpaceOnUse"><circle cx="4" cy="4" r="1" fill="var(--mesh)"/></pattern>'
        f'<g id="arte-placa">{ARTE}</g>' + escala.DEFS_MM + '</defs></svg>')

LINHAS = [
    ("1", "pwm", "Motor do fan R1 (4 pinos)", "R1 do radiador", "SYS_FAN1"),
    ("2", "pwm", "Motor do fan R2 (4 pinos)", "R2 do radiador", "CPU_FAN"),
    ("3", "dc", "Energia da bomba (3 pinos)", "Bomba", "SYS_FAN2 · BIOS em Voltage"),
    ("4", "argb", "ARGB em cadeia (3 pinos, 5 V)", "R1 → R2 → bomba", "D_LED1"),
    ("5", "free", "—", "—", "D_LED2 livre, porta de teste"),
    ("6", "molex", "Molex do chicote dos fans + botão LED", "Fans do X3 MESH", "Molex da fonte"),
    ("7", "pwr", "24 pinos", "Fonte", "ATX"),
    ("8", "pwr", "CPU 4+4 pinos", "Fonte", "ATX_12V (sem ele o PC não liga)"),
    ("9", "pwr", "PCIe 6+2, as duas partes juntas (1 × 8 pinos)", "Fonte", "ASRock RX 6600 Challenger D no PCIEX16"),
    ("10", "fp", "Power, reset e LEDs do gabinete", "Painel do X3", "F_PANEL (manual p. 18)"),
    ("11", "fp", "USB 3.0 (19 pinos)", "Painel do X3", "F_U32"),
    ("12", "fp", "USB 2.0 (2 portas, 9 pinos)", "Painel do X3", "F_USB1"),
    ("13", "fp", "HD AUDIO", "Painel do X3", "F_AUDIO"),
]

PASSOS = [
    "Fora do gabinete: processador, memórias e SSD M.2 na placa-mãe.",
    "Retire os 2 fans de 120 mm do topo do X3 (opção A). Guarde-os ou instale no shroud.",
    "Prenda a placa-mãe no gabinete.",
    "Instale o radiador no topo com R1 e R2 soprando para fora (a seta na lateral do fan mostra o sentido do ar).",
    "Bomba sobre o processador, com pasta térmica. Mangueiras para o topo, sem dobras.",
    "Fonte no shroud. Passe por trás da bandeja os cabos 24 pinos (7), CPU 4+4 (8) e PCIe (9).",
    "Ligue o 24 pinos (7) e o CPU 4+4 (8). Deixe o PCIe solto até instalar a placa de vídeo.",
    "Painel frontal: F_PANEL (10), USB 3.0 (11), USB 2.0 (12) e áudio (13).",
    "Motores: R1 no SYS_FAN1 (1), R2 no CPU_FAN (2), bomba no SYS_FAN2 (3).",
    "ARGB: R1 no D_LED1 (4), R2 na passagem do R1, bomba na passagem do R2. Isole a ponta que sobrar. Confira a seta de 5 V.",
    "Molex do chicote dos fans do X3 (6) num Molex da fonte.",
    "Placa de vídeo no PCIEX16 (slot de cima) e um cabo PCIe 6+2 no conector de 8 pinos dela (9).",
    "Antes de ligar: confira cada número deste mapa. No primeiro boot, siga o checklist (versão da BIOS, SYS_FAN2 em Voltage, rotação dos fans).",
]


def pagina():
    en = [l for l in LINHAS if l[0] in ('1', '2', '3', '6', '7', '8', '9')]
    le = [l for l in LINHAS if l[0] in ('4', '5', '6', '10', '11', '12', '13')]
    folha1 = escala.folha_gabinete('energia', 1, 3, en)
    folha2 = escala.folha_gabinete('led', 2, 3, le)
    folha3 = escala.folha_placa(3, 3, CHAMADAS, PASSOS, LINHAS)
    tabela = "".join(f'<tr><td><span class="n {c}">{n}</span></td><td>{e(cabo)}</td><td>{e(de)}</td><td>{e(para)}</td></tr>'
                     for n, c, cabo, de, para in LINHAS)
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mapa de fiação B550M</title><style>{CSS}{escala.CSS_MM}{escala.CSS_FOLHAS}{escala.CSS_1A1}</style></head><body>{DEFS}<main>
<header><h1>Mapa de fiação: B550M AORUS ELITE + X3 MESH</h1>
<p class="sub">Protótipo v2. A placa-mãe vem do desenho do manual da Gigabyte (p. 4), com cada conector no lugar real.
A posição do radiador é uma escolha sua: veja as opções, a recomendação e aprove uma.</p></header>

<section class="panel" aria-labelledby="dec">
<h2 id="dec">1. Decisão de montagem: onde vai o radiador de 240 mm</h2>
<input type="radio" name="cfg" id="op-a" class="opt" checked><input type="radio" name="cfg" id="op-b" class="opt"><input type="radio" name="ly" id="ly-e" class="opt" checked><input type="radio" name="ly" id="ly-l" class="opt">
<div class="opts">
<label class="card" for="op-a"><h3><span class="tag rec">Recomendada</span>A. Radiador no topo</h3>
<p>Segue a ficha da Montech: o topo aceita radiador de 120/240 mm.</p>
<ul><li>Os 3 fans de 140 mm da frente ficam como entrada de ar frio.</li>
<li>R1 e R2 no topo jogam o ar para fora; o fan traseiro também.</li>
<li>Os 2 fans de 120 mm do topo do X3 saem. Podem ir para o shroud (aceita 2 × 120 mm) ou ficar guardados.</li>
<li>Fluxo de ar (regra geral): entra 3 × 140 mm, sai 3 × 120 mm. Pressão levemente positiva: entra menos poeira.</li>
<li>A CPU recebe ar um pouco mais quente que na opção B, mas a placa de vídeo recebe ar frio da frente.</li></ul>
<p class="src">Fonte: <a href="{FONTE_MONTECH}">montechpc.com/x3-mesh</a>, tabelas "Radiator Support" e "Fan Support" (acesso 27/11/2026).</p></label>
<label class="card" for="op-b"><h3><span class="tag no">Não consta na ficha</span>B. Radiador na frente</h3>
<p>Era a sua indicação. A ficha da Montech não lista radiador na frente (só topo 120/240 e traseira 120).</p>
<ul><li>Os 3 fans de 140 mm da frente precisam sair; R1 e R2 viram a entrada de ar.</li>
<li>Os 2 fans de 120 mm do topo e o traseiro ficam como saída.</li>
<li>Fluxo de ar (regra geral): entra 2 × 120 mm, sai 3 × 120 mm. Pressão negativa: entra mais poeira pelas frestas.</li>
<li>A CPU recebe ar frio, mas o ar aquecido pelo radiador vai para a placa de vídeo e para os VRMs.</li>
<li>Só faça se conferir na peça: furação de 120 mm na frente, espessura do radiador com os fans e folga com a placa de vídeo (máx. 305 mm).</li></ul>
<p class="src">Fonte: mesma página. "Regra geral" = princípio de fluxo de ar, não medição desta montagem.</p></label>
</div>
<p class="approve">Nada é fixado até você aprovar. Na skill, essa escolha é feita numa pergunta antes do aceite, e o mapa final mostra só a opção aprovada, com as alternativas listadas no fim.</p>
<div class="tabs" role="tablist"><label for="ly-e">1. Energia e rotação</label><label for="ly-l">2. LEDs, botões e painel</label></div>
<div class="views">
<figure class="view v-a-e"><p class="hint">Arraste para o lado para ver o desenho inteiro.</p><div class="scroll"><svg class="gab-svg" data-id="tela-gab-A-energia" viewBox="-66 -40 486 530" role="img" aria-label="Vista lateral em escala, opção A, energia">{escala.gabinete("A", "energia", "tAe.")}</svg></div>
<figcaption>Opção A · energia e rotação: fonte, motores dos fans e bomba. Peças em escala real (medidas dos fabricantes); posições internas aproximadas. Tracejado = por trás da bandeja, ou peça sem medida oficial (radiador e bomba).</figcaption></figure>
<figure class="view v-a-l"><p class="hint">Arraste para o lado para ver o desenho inteiro.</p><div class="scroll"><svg class="gab-svg" data-id="tela-gab-A-led" viewBox="-66 -40 486 530" role="img" aria-label="Vista lateral em escala, opção A, led">{escala.gabinete("A", "led", "tAl.")}</svg></div>
<figcaption>Opção A · LEDs, botões e painel frontal. Vermelho = conectores de 12 V onde ARGB não pode ir; verde tracejado = D_LED2 livre.</figcaption></figure>
<figure class="view v-b-e"><p class="hint">Arraste para o lado para ver o desenho inteiro.</p><div class="scroll"><svg class="gab-svg" data-id="tela-gab-B-energia" viewBox="-66 -40 486 530" role="img" aria-label="Vista lateral em escala, opção B, energia">{escala.gabinete("B", "energia", "tBe.")}</svg></div>
<figcaption>Opção B · energia e rotação. Contornos tracejados = peças retiradas.</figcaption></figure>
<figure class="view v-b-l"><p class="hint">Arraste para o lado para ver o desenho inteiro.</p><div class="scroll"><svg class="gab-svg" data-id="tela-gab-B-led" viewBox="-66 -40 486 530" role="img" aria-label="Vista lateral em escala, opção B, led">{escala.gabinete("B", "led", "tBl.")}</svg></div>
<figcaption>Opção B · LEDs, botões e painel frontal.</figcaption></figure>
</div></section>

<section class="panel"><ul class="legend">
<li><span class="sw pwm"></span>Motor de fan (PWM)</li><li><span class="sw dc"></span>Bomba (3 pinos)</li><li><span class="sw argb"></span>ARGB 5 V</li>
<li><span class="sw molex"></span>Molex da fonte</li><li><span class="sw pwr"></span>Energia da fonte (24 pinos, CPU, PCIe)</li><li><span class="sw fp"></span>Painel frontal</li><li><span class="sw behind"></span>Por trás da bandeja</li>
<li><span class="sw in"></span>Entrada de ar frio</li><li><span class="sw out"></span>Saída de ar quente</li>
<li><span class="sw free"></span>Livre</li><li><span class="sw danger"></span>12 V: não ligue ARGB</li></ul></section>

<figure class="panel"><h2>2. Placa-mãe ampliada: onde encaixar cada cabo</h2>
<p class="hint">Arraste para o lado para ver o desenho inteiro.</p><div class="scroll">{escala.placa_meia(CHAMADAS, p="tela.placa.", tela=True)}</div>
<figcaption>Desenho: manual Gigabyte B550M AORUS ELITE, Rev. 1201, p. 4 (<a href="{FONTE_GB}">download.gigabyte.com</a>). Valores de tensão e corrente: p. 14–16 e 32.</figcaption></figure>

<section class="panel"><h2>3. Verificações de compatibilidade</h2>
<table><thead><tr><th>Item</th><th>Exigência</th><th>Esta montagem</th><th>Situação</th></tr></thead><tbody>
<tr><td>Comprimento da placa de vídeo</td><td>até 305 mm no X3 MESH (montechpc.com)</td><td>269 mm, ASRock RX 6600 Challenger D (asrock.com)</td><td>Cabe, com 36 mm de folga (opção A). Na opção B o radiador na frente ocupa parte desse espaço: meça antes.</td></tr>
<tr><td>Potência da fonte</td><td>500 W recomendado pela ASRock</td><td>650 W, MSI MAG A650BN</td><td>Atende</td></tr>
<tr><td>Energia da placa de vídeo</td><td>1 × 8 pinos (asrock.com)</td><td>2 cabos PCIe 6+2 na fonte (datasheet MSI)</td><td>Atende; sobra 1 cabo</td></tr>
<tr><td>Radiador de 240 mm</td><td>topo 120/240 mm (montechpc.com)</td><td>opção A: topo</td><td>Atende na A; a B não consta na ficha</td></tr>
</tbody></table></section>
<section class="panel"><h2>4. Ligação ponto a ponto</h2>
<table><thead><tr><th>#</th><th>Cabo</th><th>Sai de</th><th>Vai para</th></tr></thead><tbody>{tabela}</tbody></table></section>
<section class="panel"><h2>5. Passo a passo da montagem (opção A)</h2>
<ol class="passos">{"".join(f"<li>{e(p)}</li>" for p in PASSOS)}</ol>
<p class="src">Com a opção B, troque os passos 2 e 4: retire os 3 fans de 140 mm da frente e instale o radiador lá.</p></section>
<section class="panel folhas-sec"><h2>6. Folhas para imprimir (A3)</h2>
<p class="sub">Formato A3 com margens e legenda da NBR 10068; escalas da NBR 8196. Folhas 1 e 2: gabinete em 1:2 (370 × 480 mm viram 185 × 240 mm), com a tabela e as verificações de cada camada.
Folha 3: placa-mãe em 1:2 com as chamadas e o passo a passo. Tudo em A3 retrato; imprima em "tamanho real" (sem ajustar à página).</p>
<button class="botao-imprimir" type="button" onclick="window.print()">Imprimir as 3 folhas</button>
<div class="folhas">{folha1}{folha2}{folha3}</div></section>
</main></body></html>"""


# grava num temporário e troca de uma vez: outro processo de teste nunca lê o arquivo pela metade
_tmp = AQUI / f"mapa_prototipo.{os.getpid()}.tmp"
_tmp.write_text(pagina(), encoding="utf-8")
os.replace(_tmp, AQUI / "mapa_prototipo.html")
print("ok")
