"""Placa-mãe com chamadas (docs/MOTOR_LAYOUT.md, seção 2): desenho do manual (ou placa esquemática), conectores
marcados e uma caixa de texto por conector, ligada por uma linha que não cruza nenhuma outra.

Tudo vem dos dados: contorno, escala e coordenadas do catálogo (mm a partir do canto superior esquerdo da placa), os
textos de `conteudo.py`. Sem desenho (`ilustracao`) a placa é esquemática: retângulo no tamanho dado pelo catálogo (ou,
sem medida, tracejado), com um bloco rotulado por conector, em posições geradas aqui (e avisadas como tal).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path

from ..i18n import tr
from .. import catalog
from . import verificador as V
from .desenho import badge, e, marca, rota
from .geometria import contar_cruzamentos, cruzamentos_detalhe, pontos_de_caminho
from .roteador import largura_texto, quebrar

ESC_SERIE = (1.0, 0.5, 0.2, 0.1)        # NBR 8196: 1:1, 1:2, 1:5, 1:10
W_PLACA = 261.0                          # largura útil da folha A3 retrato (moldura): mm de papel = unidades do SVG
                                         # (em outro papel, `_w_placa()` usa a área útil da região)


def _bw() -> float:
    """Largura da caixa de chamada: BW no A3; em papel mais estreito (Tabloid), cada caixa perde metade da diferença,
    para a placa continuar em 1:2 (o texto quebra em mais linhas)."""
    falta = 261.0 - _w_placa()
    return BW if falta <= 0 else round(BW - falta / 2, 1)


def _w_placa() -> float:
    from .folhas import area_util
    return area_util()[0]
H_MIN = 204.0
BW = 50.0                                # largura da caixa de chamada (mm)
PASSO = 1.4                              # espaço entre faixas paralelas das linhas (mm)
LT, LD = 3.7, 3.3                        # espaço entre linhas do título e do detalhe (a caixa do texto mede ~1,32 do corpo)
F_T, F_D = 2.8, 2.5                      # corpo do título e do detalhe (mm; NBR: mínimo 2,5)
TOL_PARALELO = 0.95                      # folga sobre os 0,6 mm do verificador: as coordenadas saem com 1 casa decimal
BLOCO_W, BLOCO_H = 14.0, 4.6             # bloco de conector da placa esquemática (mm de papel)

_PADRAO_D = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9eE.,\s+-]+$")
_PADRAO_COR = re.compile(r"^(#[0-9a-fA-F]{3,6}|none)$")
_PADRAO_NUM = re.compile(r"^-?\d+(\.\d+)?$")


# ---------------------------------------------------------------- desenho do manual

@dataclass
class Arte:
    corpo: str                 # <path class="ink|paper|ink-s" ...> já recortados, em unidades da arte
    contorno: tuple            # x0, y0, x1, y1 na arte
    k: float                   # mm por unidade da arte
    arquivo: str
    sha256: str


_CACHE_ARTE: dict = {}


def recortar_arte(svg: str, contorno, rotulos: bool = False) -> str:
    """Só os traços que tocam a placa (a arte do manual traz a página inteira). Reescreve cada `<path>` com atributos
    conferidos (nada do arquivo vai para a página além de `d`, cor e espessura) e troca as cores por classes."""
    x0, y0, x1, y1 = contorno
    y1b = y1 + (62 if rotulos else 2)
    corpo = svg[svg.index(">") + 1: svg.rindex("</svg>")]
    fica = []
    for tag in re.findall(r"<path [^>]*/>", corpo):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        d = attrs.get("d", "")
        if not d or not _PADRAO_D.match(d):
            continue
        nums = [float(n) for n in re.findall(r"-?\d+\.?\d*", d)]
        xs, ys = nums[0::2], nums[1::2]
        if not xs or not ys:
            continue
        if max(xs) < x0 - 16 or min(xs) > x1 + 2 or max(ys) < y0 - 2 or min(ys) > y1b:
            continue
        if not rotulos and max(ys) > y1 + 1:      # setas que apontam para os rótulos abaixo da placa
            continue
        if not rotulos and len(xs) <= 4 and min(ys) > y1 - 12 and 6 < max(xs) - min(xs) < 9:
            continue                               # pontas dessas setas (triângulos) encostadas na borda de baixo
        fill, stroke, sw = attrs.get("fill", "none"), attrs.get("stroke"), attrs.get("stroke-width")
        if not _PADRAO_COR.match(fill) or (stroke is not None and not _PADRAO_COR.match(stroke)) or (sw is not None and not _PADRAO_NUM.match(sw)):
            continue
        cls = "paper" if fill.lower() in ("#fff", "#ffffff") else ("ink" if fill != "none" else "")
        extra = ""
        if stroke is not None and stroke != "none":
            cls = (cls + " ink-s").strip()
            extra = f' stroke-width="{sw}"' if sw else ""
        if attrs.get("fill-rule") == "evenodd":
            extra += ' fill-rule="evenodd"'
        fica.append(f'<path d="{d}"' + (' fill="none"' if fill == "none" else "") + (f' class="{cls}"' if cls else "") + extra + "/>")
    return "".join(fica)


def carregar_arte(cena) -> Arte | None:
    """Lê o SVG da placa (relativo à raiz do projeto), confere o hash e recorta. None = placa esquemática."""
    placa = cena.placa
    il = (placa or {}).get("ilustracao")
    if not il:
        return None
    caminho = (catalog.RAIZ / il["arquivo"])
    try:
        bruto = caminho.read_bytes()
    except OSError:
        cena.avisar("ARTE_AUSENTE", tr("O arquivo do desenho da placa ({arquivo}) não foi achado: a placa saiu esquemática.", arquivo=il["arquivo"]))
        return None
    sha = hashlib.sha256(bruto).hexdigest()
    if il.get("sha256") and il["sha256"] != sha:
        cena.avisar("ARTE_ALTERADA", tr("O arquivo do desenho da placa ({arquivo}) mudou desde o catálogo (SHA-256 diferente): a placa saiu esquemática.", arquivo=il["arquivo"]))
        return None
    larg = (placa.get("dimensoes_mm") or {}).get("largura")
    chave = (il["arquivo"], sha, tuple(il["contorno"]), larg)
    if chave not in _CACHE_ARTE:
        texto = bruto.decode("utf-8", "replace")
        ct = tuple(il["contorno"])
        k = float(larg) / (ct[2] - ct[0])
        _CACHE_ARTE[chave] = Arte(recortar_arte(texto, ct), ct, k, il["arquivo"], sha)
    return _CACHE_ARTE[chave]


# ---------------------------------------------------------------- placa esquemática

def dimensoes_da_placa(cena, n_blocos: int, esc: float):
    """(largura, altura, conhecida) em mm. Sem medida no catálogo, o tamanho mínimo que comporta os blocos (tracejado)."""
    d = (cena.placa or {}).get("dimensoes_mm")
    if d:
        return float(d["largura"]), float(d["altura"]), True
    bw, bh = BLOCO_W / esc, BLOCO_H / esc
    por_lado = max(1, -(-n_blocos // 4))
    lado = max(120.0, 2 * (bh + 2 / esc) + por_lado * (bw + 3 / esc))
    return lado, lado, False


def posicionar_esquematica(cena, esc: float) -> None:
    """Põe um bloco para cada porta usada que ainda não tem posição: metade numa coluna junto da borda esquerda, metade
    junto da direita (cada caixa de chamada fica do lado do seu bloco, sem linha atravessando a placa). O que não cabe
    na coluna vai para a borda de baixo."""
    if cena.placa is None or cena.placa_tem_arte:
        return
    refs = [r for r in cena.precisa_de_posicao() if not cena.tem_posicao(r)]
    if not refs:
        return
    refs.sort(key=lambda r: cena.portas[r]["nome"])
    ja = [r for r in cena.conectores if getattr(cena.conectores[r], "esquematico", False) and cena.tem_posicao(r)]
    w, h, _ = dimensoes_da_placa(cena, len(refs) + len(ja), esc)
    bw, bh, m, gap = BLOCO_W / esc, BLOCO_H / esc, 3 / esc, 4 / esc
    # vagas fixas da placa (coluna esquerda, coluna direita, depois a fileira de baixo de fora para o meio);
    # cada chamada desta função só usa vagas livres: lotes diferentes nunca caem um sobre o outro
    capacidade = max(1, int((h - 2 * m - 2 * (bh + gap)) // (bh + gap)) + 1)
    passo = bh + gap
    vagas = []
    n_col = min(capacidade, max(1, -(-(len(refs) + len(ja)) // 2)))       # coluna só do tamanho necessário, centrada
    topo = (h - (n_col - 1) * passo) / 2
    for i in list(range(n_col)) + list(range(n_col, capacidade)):       # alterna esquerda/direita: os lados ficam equilibrados
        yy = topo + i * passo if i < n_col else topo - (i - n_col + 1) * passo
        if not (m + bh / 2 <= yy <= h - m - bh - gap - bh / 2):
            continue
        for x in (m + bw / 2, w - m - bw / 2):
            vagas.append((round(x, 1), round(yy, 1)))
    meio_livre = bw / 2 + gap / 2
    for i in range(int(w // (bw + gap)) + 1):
        for xx in (m + bw / 2 + i * (bw + gap), w - m - bw / 2 - i * (bw + gap)):
            if m <= xx <= w - m and abs(xx - w / 2) >= meio_livre:
                vagas.append((round(xx, 1), round(h - m - bh / 2, 1)))
    vagas = list(dict.fromkeys(vagas))

    def livre(v):
        for r in ja:
            c = cena.conectores[r]
            if abs(c.x - v[0]) < bw + gap * .5 and abs(c.y - v[1]) < bh + gap * .5:
                return False
        return True

    sem_lugar = []
    # metade para cada lado, como antes: alterna a coluna preferida para equilibrar
    for i, r in enumerate(refs):
        vaga = next((v for v in vagas if livre(v)), None)
        if vaga is None:
            sem_lugar.append(r)
            continue
        c = cena.conectores[r]
        c.x, c.y, c.esquematico = vaga[0], vaga[1], True
        ja.append(r)
    for r in sem_lugar:
        cena.avisar("SEM_POSICAO", tr("{nome} não coube na placa esquemática: fica só na tabela.", nome=cena.portas[r]["nome"]), [f"{r[0]}.{r[1]}"])


# ---------------------------------------------------------------- escolha de lados e entradas

def entrada_obstruida(P, meia, nome, modo, lado_borda, placa):
    """O trecho final da linha (do conector até a borda `modo`) passaria por cima de outro conector ou bloco?"""
    bx0, by0, bx1, by1 = placa
    x, y = P[nome]
    ex, ey = {"topo": (x, by0), "baixo": (x, by1)}.get(modo, (lado_borda, y))
    for outro, (ox2, oy2) in P.items():
        if outro == nome:
            continue
        hw2, hh2 = meia.get(outro, (0.0, 0.0))
        if modo == "lado" and min(ex, x) - 1 - hw2 < ox2 < max(ex, x) + 1 + hw2 and abs(oy2 - y) < 2.5 + hh2:
            return True
        if modo != "lado" and min(ey, y) - 1 - hh2 < oy2 < max(ey, y) + 1 + hh2 and abs(ox2 - x) < 2.5 + hw2:
            return True
    return False


def lados_e_entradas(chamadas, pos, placa, meia=None):
    """Para cada chamada: de que lado fica a caixa e por qual borda a linha entra na placa (nada fixo por conector).

    Lado: esquerda se o conector está na metade esquerda, com rebalanceamento (no máximo 1 de diferença).
    Entrada: a borda mais próxima entre cima, baixo e a do lado da caixa; se o trecho final passar a menos
    de 2,5 mm de outro conector (ou do corpo dele, se for um bloco: `meia[nome]` = metades da largura e da altura),
    tenta a próxima borda.
    """
    meia = meia or {}
    bx0, by0, bx1, by1 = placa
    meio = (bx0 + bx1) / 2
    P = {c["nome"]: pos(c["ref"]) for c in chamadas}
    lados = {c["nome"]: ("esq" if P[c["nome"]][0] < meio else "dir") for c in chamadas}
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
        opcoes = sorted([("topo", y - by0), ("baixo", by1 - y), ("lado", abs(x - lado_borda))], key=lambda o: o[1])
        escolha = opcoes[0][0]
        for modo, _d in opcoes:
            if not entrada_obstruida(P, meia, nome, modo, lado_borda, placa):
                escolha = modo
                break
        entrada[nome] = escolha
    return lados, entrada


def _ordens_candidatas(lista, chave_y, limite_exato=8, janela=3):
    """Ordens de caixas a testar, da mais parecida com a ordem natural (altura do conector) para a menos parecida.
    Até `limite_exato` caixas: todas as permutações com cada caixa no máximo `janela` posições fora do lugar natural."""
    base = sorted(lista, key=chave_y)
    if len(lista) <= limite_exato:
        rank = {c["nome"]: i for i, c in enumerate(base)}
        validas = []
        for perm in permutations(lista):
            desl = [abs(i - rank[c["nome"]]) for i, c in enumerate(perm)]
            if max(desl) <= janela:
                validas.append((sum(desl), perm))
        validas.sort(key=lambda t: t[0])           # estável: empate mantém a ordem das permutações
        return [p for _, p in validas]
    return [tuple(base)]


def _organizar(lista, P, half, entrada, lado, x0, bw, alturas, H, placa, passo, max_perms=2500):
    """Escolhe a ordem das caixas e das faixas que não deixa linhas se cruzarem.

    Testa as ordens das caixas (da mais natural para a menos) e os dois sentidos de faixa; fica com a de menos
    cruzamentos e, empatando, a de linhas mais curtas. Achou zero cruzamento, olha só mais algumas ordens.
    """
    bx0, by0, bx1, by1 = placa
    n = len(lista)
    livre = H - 4 - sum(alturas.values())
    gap = max(3.0, livre / max(1, n - 1))

    def posicoes(perm):
        ys, y = [], 2.0
        for c in perm:
            ys.append(y)
            y += alturas[c["nome"]] + gap
        return ys
    sinal = -1 if lado == "esq" else 1
    borda = bx0 if lado == "esq" else bx1
    folga = 4.5 if lado == "esq" else 2.5          # à esquerda, por fora do painel traseiro (I/O)
    ex = x0 + bw if lado == "esq" else x0
    melhor = None
    grupos = ("lado", "topo", "baixo")
    estrategias_x = [("slot", False), ("slot", True)] + [(g, inv) for g in permutations(grupos) for inv in (False, True)]

    def ponta(nome, modo):
        px, py = P[nome]
        hw, hh = half[nome]
        if modo == "topo":
            return px, py - hh
        if modo == "baixo":
            return px, py + hh
        return (px - hw if lado == "esq" else px + hw), py

    def avaliar(perm):
        nonlocal melhor
        local = None
        ys_perm = posicoes(perm)
        for ex_tipo, inv_x in estrategias_x:
            if ex_tipo == "slot":
                seq = list(perm)
            else:
                seq = [c for g in ex_tipo for c in perm if entrada.get(c["nome"], "baixo") == g]
            if inv_x:
                seq = seq[::-1]
            fx = {c["nome"]: borda + sinal * (folga + i * passo) for i, c in enumerate(seq)}
            for inv_t, inv_b in ((False, False), (False, True), (True, False), (True, True)):
                fy = {}
                for grupo, base, s, inv in (("topo", by0, -1, inv_t), ("baixo", by1, 1, inv_b)):
                    g = [c for c in perm if entrada.get(c["nome"], "baixo") == grupo]
                    if inv:
                        g = g[::-1]
                    for j, c in enumerate(g):
                        fy[c["nome"]] = base + s * (2.5 + j * passo)
                pts_all, custo_len = [], 0.0
                for i, c in enumerate(perm):
                    nome = c["nome"]
                    px, py = ponta(nome, entrada.get(nome, "baixo"))
                    cy = ys_perm[i] + alturas[nome] / 2
                    if entrada.get(nome, "baixo") == "lado":
                        pts = [(ex, cy), (fx[nome], cy), (fx[nome], py), (px, py)]
                    else:
                        pts = [(ex, cy), (fx[nome], cy), (fx[nome], fy[nome]), (px, fy[nome]), (px, py)]
                    pts_all.append(pts)
                    custo_len += sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(pts, pts[1:]))
                cr = contar_cruzamentos(pts_all, TOL_PARALELO)
                custo = cr * 10000 + custo_len
                if melhor is None or custo < melhor[0]:
                    melhor = (custo, perm, fx, fy, pts_all, cr, ys_perm)
                if local is None or custo < local:
                    local = custo
        return local

    extra = 0
    for k_perm, perm in enumerate(_ordens_candidatas(lista, lambda c: P[c["nome"]][1])):
        if k_perm >= max_perms:
            break
        avaliar(perm)
        if melhor[5] == 0:
            extra += 1
            if extra > 40:
                break
    if len(lista) > 8 and melhor[5] > 0:                          # lista grande: subida de encosta por trocas
        atual = list(melhor[1])
        c_atual = melhor[0]
        for _ in range(40):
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
    if melhor[5] > 0:                                              # refino: embaralha a ordem das faixas (caixas acima e abaixo do conector pedem ordens diferentes)
        melhor = _refinar_faixas(melhor, ponta, entrada, alturas, ex, sinal, borda, folga, passo, by0, by1)
    _, perm, fx, fy, pts_all, cr, slots = melhor
    # só nomes e números no resultado (ele fica em cache e outro build pode reusá-lo: nada de objetos do build)
    caminhos = {"ordem": [c["nome"] for c in perm], "cruzamentos": cr, "pts": {c["nome"]: pts for c, pts in zip(perm, pts_all)}}
    return slots, caminhos


def _refinar_faixas(melhor, ponta, entrada, alturas, ex, sinal, borda, folga, passo, by0, by1):
    """Subida de encosta sobre a ordem das faixas (verticais e horizontais), com a ordem das caixas já escolhida."""
    import random
    _, perm, fx0, fy0, _pts, cr0, ys_perm = melhor
    nomes = [c["nome"] for c in perm]
    lado_x = sorted(nomes, key=lambda n: fx0[n] * -sinal)       # da mais perto da placa para a mais longe
    topo = sorted([n for n in nomes if entrada.get(n, "baixo") == "topo"], key=lambda n: -fy0[n])
    baixo = sorted([n for n in nomes if entrada.get(n, "baixo") == "baixo"], key=lambda n: fy0[n])

    def montar(lx, tp, bx):
        fx = {n: borda + sinal * (folga + i * passo) for i, n in enumerate(lx)}
        fy = {}
        for grupo, base, sg in ((tp, by0, -1), (bx, by1, 1)):
            for j, n in enumerate(grupo):
                fy[n] = base + sg * (2.5 + j * passo)
        pts_all, comp = [], 0.0
        for i, c in enumerate(perm):
            n = c["nome"]
            px, py = ponta(n, entrada.get(n, "baixo"))
            cy = ys_perm[i] + alturas[n] / 2
            if entrada.get(n, "baixo") == "lado":
                pts = [(ex, cy), (fx[n], cy), (fx[n], py), (px, py)]
            else:
                pts = [(ex, cy), (fx[n], cy), (fx[n], fy[n]), (px, fy[n]), (px, py)]
            pts_all.append(pts)
            comp += sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(pts, pts[1:]))
        cr = contar_cruzamentos(pts_all, TOL_PARALELO)
        return cr * 10000 + comp, cr, fx, fy, pts_all

    atual = (list(lado_x), list(topo), list(baixo))
    custo, cr, fx, fy, pts_all = montar(*atual)
    melhor_ = (custo, perm, fx, fy, pts_all, cr, ys_perm)
    if custo >= melhor[0]:
        melhor_ = melhor
        custo = melhor[0]
    sorteio = random.Random(11)                                    # determinístico
    listas = [i for i, l in enumerate(atual) if len(l) > 1]
    if not listas:
        return melhor_
    for _ in range(400):
        if melhor_[5] == 0:
            break
        i = sorteio.choice(listas)
        nova = [list(l) for l in atual]
        a_, b_ = sorteio.sample(range(len(nova[i])), 2)
        nova[i][a_], nova[i][b_] = nova[i][b_], nova[i][a_]
        c2, cr2, fx2, fy2, pts2 = montar(*nova)
        if c2 < custo:
            atual, custo = tuple(nova), c2
            melhor_ = (c2, perm, fx2, fy2, pts2, cr2, ys_perm)
    return melhor_


_CACHE_ORG: dict = {}


def organizar_chamadas(lista, P, half, entrada, lado, x0, bw, alturas, H, placa, passo, max_perms=2500):
    chave = (max_perms, tuple((c["nome"], round(P[c["nome"]][0], 2), round(P[c["nome"]][1], 2), entrada.get(c["nome"], "baixo"),
                    round(alturas[c["nome"]], 2), half[c["nome"]]) for c in lista),
             lado, x0, bw, round(H, 2), tuple(round(v, 2) for v in placa), passo)
    if chave not in _CACHE_ORG:
        if len(_CACHE_ORG) > 200:
            _CACHE_ORG.clear()
        _CACHE_ORG[chave] = _organizar(lista, P, half, entrada, lado, x0, bw, alturas, H, placa, passo, max_perms)
    return _CACHE_ORG[chave]


# ---------------------------------------------------------------- desenho

def escolher_escala(cena, n_chamadas: int) -> float:
    """A maior escala da série NBR 8196 em que placa e corredores das linhas cabem na largura da folha."""
    larg, alt, _ = dimensoes_da_placa(cena, n_chamadas, 0.5)
    por_lado = max(1, -(-n_chamadas // 2))
    corredor = 4.5 + PASSO * (por_lado - 1) + 2.0
    for esc in ESC_SERIE:
        if larg * esc + 2 * (_bw() + corredor) + 4 <= _w_placa():
            return esc
    return ESC_SERIE[-1]


def preparar(cena, n_chamadas: int) -> None:
    """Escolhe a escala da placa e, se ela é esquemática, as posições dos blocos; guarda na cena para a vista lateral."""
    esc = escolher_escala(cena, n_chamadas)
    posicionar_esquematica(cena, esc)
    cena.placa_esc = esc
    cena.placa_dims = dimensoes_da_placa(cena, n_chamadas, esc)


def _textos(chamadas):
    out = {}
    for c in chamadas:
        lt = quebrar(c["titulo"], _bw() - 16, F_T, negrito=True)         # folga de 2 mm: o navegador arredonda a largura do texto
        ld = quebrar(c["detalhe"], _bw() - 7, F_D) if c["detalhe"] else []
        out[c["nome"]] = (lt, ld, 3.4 + len(lt) * LT + len(ld) * LD + 2.2)
    return out


def desenhar(cena, chamadas, p="", tela=False, forcar_seguro=False):
    """SVG da placa com as chamadas. Devolve (svg, informações). `p` = prefixo dos data-id (único na página).

    informações: formato ('completo' ou 'seguro'), esc, W, H, arte (bool), aprox (placa de medida não informada).
    """
    arte = carregar_arte(cena)
    n = len(chamadas)
    preparar(cena, n)
    esc = cena.placa_esc
    larg, alt, conhecida = cena.placa_dims
    lado_w, lado_h = larg * esc, alt * esc
    tex = _textos(chamadas)
    cham = [c for c in chamadas if cena.tem_posicao(c["ref"])]
    W = _w_placa()
    ox = (W - lado_w) / 2

    def rel(ref):
        c = cena.conectores[ref]
        return (c.x * esc, c.y * esc)

    # 1) lados e entradas (só dependem das posições relativas à placa)
    meia = {c["nome"]: ((BLOCO_W / 2, BLOCO_H / 2) if cena.conectores[c["ref"]].esquematico else (0.0, 0.0)) for c in cham}
    if cham:
        lados, entrada = lados_e_entradas(cham, lambda ref: (ox + rel(ref)[0], rel(ref)[1]), (ox, 0.0, ox + lado_w, lado_h), meia)
    else:
        lados, entrada = {}, {}
    # 2) altura do desenho: cabe a pilha de caixas mais alta de cada lado e a placa
    soma_lado = {"esq": 0.0, "dir": 0.0}
    n_lado = {"esq": 0, "dir": 0}
    for c in cham:
        soma_lado[lados[c["nome"]]] += tex[c["nome"]][2]
        n_lado[lados[c["nome"]]] += 1
    pilha = max(soma_lado[k] + 3 * max(0, n_lado[k] - 1) + 4 for k in soma_lado)
    H = float(int(max(H_MIN, lado_h + 24, pilha + 2) + 0.9999))
    oy = (H - lado_h) / 2
    bx0, by0, bx1, by1 = ox, oy, ox + lado_w, oy + lado_h
    P = {c["nome"]: (ox + rel(c["ref"])[0], oy + rel(c["ref"])[1]) for c in cham}
    half = {c["nome"]: ((BLOCO_W / 2, BLOCO_H / 2) if cena.conectores[c["ref"]].esquematico else (0.0, 0.0)) for c in cham}

    id_svg = f' data-id="{p}desenho"' if p else ""
    estilo = "display:block;width:100%;min-width:900px;height:auto" if tela else f"left:0;top:3mm;width:{W:g}mm;height:{H:g}mm"
    out = [f'<svg class="{"placa-tela" if tela else "desenho"}"{id_svg} style="{estilo}" viewBox="0 0 {W:g} {H:g}">']
    cls_fundo = "placa-fundo" + ("" if conhecida else " aprox")
    out.append(f'<rect x="{ox:.2f}" y="{oy:.2f}" width="{lado_w:.2f}" height="{lado_h:.2f}" class="{cls_fundo}"{marca("arte", p + "placa.fundo" if p else "")}/>')
    if arte is not None:
        k = arte.k * esc
        tx, ty = ox - arte.contorno[0] * k, oy - arte.contorno[1] * k
        out.append(f'<use href="#arte-mm" transform="translate({tx:.2f} {ty:.2f}) scale({k:.5f})"{marca("arte", p + "placa.arte" if p else "")}/>')
    aviso = None if arte is not None else (
        tr("placa esquemática: posição dos conectores aproximada") if conhecida
        else tr("placa esquemática, medida não informada: posição dos conectores aproximada"))
    i_aviso = len(out)                                             # o aviso entra aqui, depois que as linhas forem traçadas

    # 3) ordem das caixas e faixas das linhas, por lado
    seguro_geral = forcar_seguro
    resultado_lados = {}
    for lado, x0 in (("esq", 2.0), ("dir", W - 2 - _bw())):
        lista = [c for c in cham if lados[c["nome"]] == lado]
        if not lista:
            continue
        alturas = {c["nome"]: tex[c["nome"]][2] for c in lista}
        caixa_placa = (bx0, by0, bx1, by1)
        ys, caminhos = organizar_chamadas(lista, P, half, entrada, lado, x0, _bw(), alturas, H, caixa_placa, PASSO)
        if caminhos["cruzamentos"]:                                # defesa 1: tenta outra borda de entrada
            ordem = caminhos["ordem"]
            envolvidos = set()
            pts_ord = [caminhos["pts"][nome] for nome in ordem]
            for i, j, _pt in cruzamentos_detalhe(pts_ord):
                envolvidos.update((ordem[i], ordem[j]))
            for nome in sorted(envolvidos):
                for modo in ("topo", "baixo", "lado"):
                    if caminhos["cruzamentos"] == 0 or modo == entrada.get(nome):
                        continue
                    if entrada_obstruida(P, meia, nome, modo, bx0 if lado == "esq" else bx1, caixa_placa):
                        continue
                    tentativa = dict(entrada, **{nome: modo})
                    r = organizar_chamadas(lista, P, half, tentativa, lado, x0, _bw(), alturas, H, caixa_placa, PASSO, 120)
                    if r[1]["cruzamentos"] < caminhos["cruzamentos"]:
                        entrada = tentativa
                        ys, caminhos = r
        resultado_lados[lado] = (lista, x0, ys, caminhos)
        if caminhos["cruzamentos"] > 0:
            seguro_geral = True                                    # defesa 2: formato de segurança

    caixas, linhas_svg = [], []
    numeros_seguro = {}
    if seguro_geral:
        pts_n = []
        for lado, (lista, x0, ys, caminhos) in resultado_lados.items():
            for c in lista:
                px, py = P[c["nome"]]
                hw, hh = half[c["nome"]]
                pts_n.append((c["id"], px, py, hw, hh))
        numeros_seguro = _posicoes_numeros(pts_n, W, H)
    for lado, (lista, x0, ys, caminhos) in resultado_lados.items():
        por_nome = {c["nome"]: c for c in lista}
        for y, c in zip(ys, [por_nome[nome] for nome in caminhos["ordem"]]):
            nome, cls, n_ = c["nome"], c["cls"], c["n"]
            px, py = P[nome]
            hw, hh = half[nome]
            dono = f"{p}ch.{c['id']}" if p else ""
            pts = caminhos["pts"][nome]
            bloco = cena.conectores[c["ref"]].esquematico
            dono_m = (f"{p}pt.{c['id']}" if p else "") if seguro_geral else dono     # sem linha, o conector e seu número formam um grupo
            if bloco:
                dono_b = f"{p}bl.{c['id']}" if p else ""          # o bloco é uma peça à parte da caixa de chamada
                linhas_svg.append(f'<rect x="{px - hw:.2f}" y="{py - hh:.2f}" width="{2 * hw:.2f}" height="{2 * hh:.2f}" rx="1" class="bloco {cls}"{marca("marcador", dono_b + ".mk" if p else "", dono_b)}/>'
                                  f'<text x="{px:.2f}" y="{py + 0.9:.2f}" text-anchor="middle" class="bloco-t"{marca("texto", dono_b + ".bt" if p else "", dono_b)}>{e(nome)}</text>')
            else:
                linhas_svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="1.9" class="mk {cls}"{marca("marcador", dono_m + ".mk" if p else "", dono_m)}/>')
            if seguro_geral:                                       # formato de segurança: sem linha, o número junto do conector
                dono_p = f"{p}pt.{c['id']}" if p else ""           # número junto do conector: não é da caixa de chamada
                bx_, by_ = numeros_seguro[c["id"]]
                linhas_svg.append(badge(bx_, by_, n_, cls, dono_p + ".bdp" if p else "", dono_p))
            else:
                linhas_svg.append(f'<path d="{rota(_d(pts), 1.2)}" class="lider {cls}"{marca("linha", dono + ".lider" if p else "", dono)}/>')
            lt, ld, h = tex[nome]
            cx = [f'<g class="cham {cls}"><rect x="{x0}" y="{y:.1f}" width="{_bw()}" height="{h:.1f}" rx="2"{marca("caixa", dono, dono)}/>',
                  badge(x0 + 5.5, y + 5.5, n_, cls, dono + ".bd" if p else "", dono)]
            for j, l in enumerate(lt):
                cx.append(f'<text class="ch-t" x="{x0 + 11.5}" y="{y + 6.6 + j * LT:.1f}"{marca("texto", dono + (".t" if j == 0 else f".t{j + 1}") if p else "", dono)}>{e(l)}</text>')
            y_det = y + 6.6 + (len(lt) - 1) * LT + 5.2
            for j, l in enumerate(ld):
                cx.append(f'<text class="ch-d" x="{x0 + 2.5}" y="{y_det + j * LD:.1f}"{marca("texto", dono + f".d{j + 1}" if p else "", dono)}>{e(l)}</text>')
            cx.append("</g>")
            caixas.append("".join(cx))
    if aviso:
        pos = _lugar_do_aviso(aviso, (bx0, by0, bx1, by1), W, H, resultado_lados, P, half, tex,
                              numeros_seguro if seguro_geral else {}, seguro_geral)
        if pos:
            out.insert(i_aviso, f'<text x="{pos[0]:.1f}" y="{pos[1]:.1f}" text-anchor="middle" class="ch-d"{marca("texto", p + "placa.esq" if p else "", p + "placa" if p else "")}>{e(aviso)}</text>')
    out.extend(linhas_svg)
    out.extend(caixas)
    out.append("</svg>")
    info = {"formato": "seguro" if seguro_geral else "completo", "esc": esc, "W": W, "H": H, "arte": arte is not None,
            "aprox": not conhecida, "chamadas": n, "sem_posicao": [c["nome"] for c in chamadas if not cena.tem_posicao(c["ref"])]}
    return "".join(out), info


def _lugar_do_aviso(aviso, placa, W, H, resultado_lados, P, half, tex, numeros, seguro):
    """Ponto (x, linha de base) do aviso de placa esquemática onde nenhuma linha, número, bloco ou caixa passa.

    O primeiro candidato é o de sempre (centro, logo acima da placa). Com muitas chamadas os feixes de linhas passam
    rente à placa: o aviso se afasta dela, em cima ou embaixo, até achar um vão; por último tenta dentro da placa.
    None = não há lugar livre (o aviso fica só na legenda da página).
    """
    bx0, by0, bx1, by1 = placa
    larg = largura_texto(aviso, F_D) + 1.0
    cx = (bx0 + bx1) / 2
    candidatos = [(cx, max(3.2, by0 - 1.6))]                       # o de sempre
    for passo in range(1, 40):                                     # afastando da placa: em cima e embaixo, alternando
        d = 1.0 * passo
        candidatos += [(cx, by0 - 1.6 - d), (cx, by1 + F_D + 1.4 + d - 1.0)]
    for y in (by0 + F_D + 2.0, by1 - 2.0):                         # por último, dentro da placa
        for dx in (0.0, -(bx1 - bx0) / 4, (bx1 - bx0) / 4):
            candidatos.append((cx + dx, y))
    obst = []                                                      # caixas (x0, y0, x1, y1) a evitar
    for nome, (px, py) in P.items():
        hw, hh = max(half[nome][0], 1.9), max(half[nome][1], 1.9)        # bloco ou marcador (raio 1,9)
        obst.append((px - hw, py - hh, px + hw, py + hh))
    for bx, by in numeros.values():
        obst.append((bx - 4.6, by - 4.6, bx + 4.6, by + 4.6))
    for _lado, (lista, x0, ys, caminhos) in resultado_lados.items():
        for y, nome in zip(ys, caminhos["ordem"]):
            obst.append((x0, y, x0 + _bw(), y + tex[nome][2]))
            if not seguro:
                pts = caminhos["pts"][nome]
                for (ax, ay), (qx, qy) in zip(pts, pts[1:]):
                    obst.append((min(ax, qx) - .4, min(ay, qy) - .4, max(ax, qx) + .4, max(ay, qy) + .4))
    for x, y in candidatos:
        caixa = (x - larg / 2, y - F_D - .6, x + larg / 2, y + .9)
        if caixa[0] < 1 or caixa[2] > W - 1 or caixa[1] < .5 or caixa[3] > H - .5:
            continue
        if all(o[2] < caixa[0] or o[0] > caixa[2] or o[3] < caixa[1] or o[1] > caixa[3] for o in obst):
            return x, y
    return None


def _posicoes_numeros(pontos, W, H):
    """Formato de segurança: o número de cada conector num ponto livre perto dele (longe de outros conectores e números).

    `pontos`: lista de (chave, x, y, meia_largura, meia_altura). Devolve {chave: (x, y)}.
    """
    import math
    R = 4.6
    direcoes = [(1, -1), (-1, -1), (1, 1), (-1, 1), (1, 0), (-1, 0), (0, -1), (0, 1)]
    colocados, saida = [], {}
    for chave, px, py, hw, hh in pontos:
        melhor = None
        for dist in (6, 9, 13, 18, 24):
            for dx, dy in direcoes:
                n = math.hypot(dx, dy)
                cx, cy = px + dx / n * (hw + dist) if dx else px, py + dy / n * (hh + dist) if dy else py
                if not (R + .5 <= cx <= W - R - .5 and R + .5 <= cy <= H - R - .5):
                    continue
                livre = all(math.hypot(cx - ox, cy - oy) > 2 * R + 1.4 for ox, oy in colocados)
                for _k2, qx, qy, qhw, qhh in pontos:                # todos os conectores, inclusive o próprio bloco
                    if (qx, qy) == (px, py) and not (qhw or qhh):
                        continue
                    if abs(cx - qx) < qhw + R + .8 and abs(cy - qy) < qhh + R + .8 and (qhw or qhh or math.hypot(cx - qx, cy - qy) < R + 2.7):
                        livre = False
                    elif not (qhw or qhh) and math.hypot(cx - qx, cy - qy) < R + 2.9:
                        livre = False
                if livre:
                    melhor = (cx, cy)
                    break
            if melhor:
                break
        melhor = melhor or (px + 8, py - 8)
        colocados.append(melhor)
        saida[chave] = melhor
    return saida


def _d(pts):
    out = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for a, b in zip(pts, pts[1:]):
        out.append(f"H{b[0]:.1f}" if a[1] == b[1] else f"V{b[1]:.1f}")
    return " ".join(out)


def gerar_verificado(cena, chamadas, p="", tela=False, forcar_seguro=False):
    """Desenha e confere na camada rápida do verificador; defeito -> formato de segurança (sem linhas)."""
    svg, info = desenhar(cena, chamadas, p, tela, forcar_seguro=forcar_seguro)
    defeitos = V.geometria_rapida(f"<html><body>{svg}</body></html>")
    if defeitos and info["formato"] != "seguro":
        svg, info = desenhar(cena, chamadas, p, tela, forcar_seguro=True)
        defeitos = V.geometria_rapida(f"<html><body>{svg}</body></html>")
        info["motivo"] = tr("a camada rápida do verificador achou defeito no formato completo")
    info["defeitos"] = [str(d) for d in defeitos]
    return svg, info

