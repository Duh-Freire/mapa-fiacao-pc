"""Verificador automático de layout (docs/MOTOR_LAYOUT.md, seções 5 e 5.1).

Duas camadas:

1. `geometria_rapida(...)`: Python puro, a partir das coordenadas que o gerador já escreveu no HTML (atributos
   `data-v` em rect, circle, path). Cruzamento de linhas, linha sobre caixa de outro dono, elemento fora do
   viewBox. Leva milissegundos: é a camada do teste aleatório.
2. `medir_no_navegador(html)` + `verificar(medidas)`: abre o HTML num Edge/Chrome sem janela, mede a caixa real
   de cada elemento marcado (texto incluído: nada de estimar largura de fonte) e aplica as regras da seção 5.

Uso: python -m fiacao verificar-layout mapa.html   (código 0 = sem defeitos, 1 = com defeitos, 2 = sem navegador)

Marcação esperada no HTML (seção 5.1): data-v = texto | caixa | linha | seta | marcador | peca | legenda | arte;
data-id (único); data-dono (item a que o elemento pertence); data-halo="1" (texto com contorno).
Extensão: data-cont="1" numa `peca` que contém outras (o gabinete): texto dentro dela é normal; só vale a borda.
As folhas são os elementos de classe `folha`, com a moldura em `.moldura` e a legenda em `data-v="legenda"`.
"""
from __future__ import annotations

import html as _html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from ..i18n import tr
from . import geometria as G

AQUI = Path(__file__).resolve().parent

TOL_MM = 0.3                 # folga contra falso positivo de borda
TEXTO_MIN_MM = 2.5           # NBR 8196/10068: altura mínima do texto impresso
PX_POR_MM = 96 / 25.4

REGRAS = {
    "cruzamento_linhas": "Cruzamento de linhas (sem salto)",
    "linha_sobre_caixa": "Linha sobre caixa de outra chamada",
    "texto_sobre_texto": "Texto sobre texto",
    "texto_sobre_seta": "Texto sobre seta",
    "texto_sobre_marcador": "Texto sobre marcador",
    "texto_sobre_peca": "Texto sobre peça",
    "texto_sem_halo_sobre_linha": "Linha passando sobre texto sem contorno",
    "caixa_sobre_caixa": "Caixa sobre caixa",
    "texto_fora_da_caixa": "Texto saindo da própria caixa",
    "fora_da_moldura": "Fora da moldura da folha",
    "invade_legenda": "Invasão da legenda",
    "texto_pequeno": "Texto pequeno (menos de 2,5 mm)",
    "cortado_pelo_viewbox": "Elemento cortado pelo viewBox",
}


class NavegadorIndisponivel(RuntimeError):
    """Não há Edge/Chrome para medir. Os testes que dependem dele devem ser pulados."""


class MedicaoFalhou(RuntimeError):
    """O navegador abriu, mas não devolveu as medidas."""


@dataclass(frozen=True)
class Defeito:
    regra: str
    ids: tuple
    folha: str
    onde_mm: tuple
    mensagem: str

    def __str__(self):
        x, y = self.onde_mm
        return tr("[folha {folha}] {regra}: {mensagem} (perto de x={x:.1f} mm, y={y:.1f} mm)", folha=self.folha,
                  regra=self.regra, mensagem=self.mensagem, x=x, y=y)


# =====================================================================================================
# Camada 1: geometria rápida (Python puro)
# =====================================================================================================

@dataclass
class Linha:
    id: str
    dono: str
    pts: list


@dataclass
class Caixa:
    id: str
    dono: str
    box: tuple          # x0, y0, x1, y1


@dataclass
class Forma:
    id: str
    v: str              # seta | marcador | peca
    dono: str
    box: tuple


@dataclass
class Plano:
    """Um desenho (um <svg>), com os elementos em unidades do próprio desenho."""
    nome: str                                  # "1", "2"... (folha) ou "tela:<data-id do svg>"
    viewbox: tuple | None = None               # x, y, largura, altura
    mm_por_u: float | None = None              # mm de papel por unidade do desenho (None: tela)
    origem_mm: tuple = (0.0, 0.0)              # onde o canto do viewBox cai na folha, em mm
    linhas: list = field(default_factory=list)
    caixas: list = field(default_factory=list)
    formas: list = field(default_factory=list)
    saltos: list = field(default_factory=list)     # centros dos saltos (fio passa por cima, sem ligação)

    def para_mm(self, x, y):
        if self.viewbox is None or self.mm_por_u is None:
            return (x, y)
        return (self.origem_mm[0] + (x - self.viewbox[0]) * self.mm_por_u,
                self.origem_mm[1] + (y - self.viewbox[1]) * self.mm_por_u)

    def tol_u(self):
        return TOL_MM / self.mm_por_u if self.mm_por_u else TOL_MM


def _num(s, padrao=0.0):
    try:
        return float(s)
    except (TypeError, ValueError):
        return padrao


def _mm_do_estilo(estilo, chave):
    m = re.search(r"(?:^|;)\s*" + chave + r"\s*:\s*(-?[\d.]+)(?:mm)?\s*(?:;|$)", estilo or "")
    return float(m.group(1)) if m else None


def _transformacao(texto):
    """Só translate(a b) e scale(k); devolve (escala, dx, dy) ou None se tiver algo que não sabemos aplicar."""
    esc, dx, dy = 1.0, 0.0, 0.0
    for nome, args in re.findall(r"(\w+)\(([^)]*)\)", texto or ""):
        v = [float(n) for n in re.findall(r"-?\d+\.?\d*", args)]
        if nome == "translate" and v:
            dx, dy = dx + esc * v[0], dy + esc * (v[1] if len(v) > 1 else 0.0)
        elif nome == "scale" and v:
            esc *= v[0]
        else:
            return None
    return esc, dx, dy


class _Extrator(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.planos = []
        self.pilha = []             # (tag, é_folha, é_moldura)
        self.folha = 0
        self.n_svg = 0
        self.svg = None             # plano em construção
        self.transf = []            # transformações de <g> abertos (None = não suportada)
        self.grupos = []            # <g data-v> abertos: dicts com acumulador de caixa

    # -- utilidades
    def _transformar_pts(self, pts):
        esc, dx, dy = 1.0, 0.0, 0.0
        for t in self.transf:
            if t is None:
                return None
            e2, tx, ty = t
            dx, dy, esc = dx + esc * tx, dy + esc * ty, esc * e2
        return [(dx + esc * x, dy + esc * y) for x, y in pts]

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        eh_folha = tag != "svg" and "folha" in classes
        if eh_folha:
            self.folha += 1
        if tag not in ("br", "img", "meta", "link", "input", "hr", "path", "rect", "circle", "line", "use", "stop", "polyline", "ellipse"):
            self.pilha.append((tag, eh_folha))
        if tag == "svg" and self.svg is None:
            self._abre_svg(a)
            return
        if self.svg is None:
            return
        if tag == "g":
            self.transf.append(_transformacao(a["transform"]) if a.get("transform") else (1.0, 0.0, 0.0))
            if a.get("data-v"):
                self.grupos.append({"a": a, "box": None, "prof": len(self.transf)})
            return
        self._elemento(tag, a)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        for i in range(len(self.pilha) - 1, -1, -1):
            if self.pilha[i][0] == tag:
                del self.pilha[i:]
                break
        if self.svg is None:
            return
        if tag == "svg":
            if self.svg.linhas or self.svg.caixas or self.svg.formas:
                self.planos.append(self.svg)
            self.svg = None
            self.transf, self.grupos = [], []
        elif tag == "g" and self.transf:
            if self.grupos and self.grupos[-1]["prof"] == len(self.transf):
                g = self.grupos.pop()
                if g["box"]:
                    self._emite_forma(g["a"], g["box"])
            self.transf.pop()

    # -- svg
    def _abre_svg(self, a):
        self.n_svg += 1
        nome_svg = a.get("data-id") or f"svg{self.n_svg}"
        vb = tuple(float(n) for n in re.findall(r"-?\d+\.?\d*", a.get("viewbox") or a.get("viewBox") or "")) or None
        if vb is not None and len(vb) != 4:
            vb = None
        em_folha = any(f for _, f in self.pilha)
        plano = Plano(nome=str(self.folha) if em_folha else f"tela:{nome_svg}", viewbox=vb)
        estilo = a.get("style", "")
        if em_folha and vb:
            l, t = _mm_do_estilo(estilo, "left"), _mm_do_estilo(estilo, "top")
            w, h = _mm_do_estilo(estilo, "width"), _mm_do_estilo(estilo, "height")
            if None not in (l, t, w, h):
                esc = min(w / vb[2], h / vb[3])
                plano.mm_por_u = esc
                # a moldura começa em (25, 10) mm da folha e tem borda de 0,5 mm; viewBox centrado se sobrar espaço
                plano.origem_mm = (25.5 + l + (w - vb[2] * esc) / 2, 10.5 + t + (h - vb[3] * esc) / 2)
        self.svg = plano
        self.transf, self.grupos = [], []

    def _box_do_elemento(self, tag, a):
        """Pontos do elemento já com as transformações dos <g> acima; (lista de pontos, é_traço) ou (None, _)."""
        if tag == "rect":
            x, y, w, h = (_num(a.get(k)) for k in ("x", "y", "width", "height"))
            return [(x, y), (x + w, y + h)], False
        if tag == "circle":
            cx, cy, r = _num(a.get("cx")), _num(a.get("cy")), _num(a.get("r"))
            return [(cx - r, cy - r), (cx + r, cy + r)], False
        if tag == "path":
            return G.pontos_de_caminho(a.get("d", "")), True
        if tag == "line":
            return [(_num(a.get("x1")), _num(a.get("y1"))), (_num(a.get("x2")), _num(a.get("y2")))], True
        if tag == "polyline":
            n = [float(v) for v in re.findall(r"-?\d+\.?\d*", a.get("points", ""))]
            return list(zip(n[0::2], n[1::2])), True
        return None, False

    def _elemento(self, tag, a):
        if not a.get("data-v") and not self.grupos:
            return                                   # sem marcação e fora de grupo marcado: não interessa (arte etc.)
        pts, traco = self._box_do_elemento(tag, a)
        if not pts:
            return
        pts = self._transformar_pts(pts)
        if pts is None:
            return
        box = G.caixa_de_pontos(pts)
        for g in self.grupos:                       # o grupo marcado cobre tudo que tem dentro
            gb = g["box"]
            g["box"] = box if gb is None else (min(gb[0], box[0]), min(gb[1], box[1]), max(gb[2], box[2]), max(gb[3], box[3]))
        v = a.get("data-v")
        if not v or v in ("texto", "arte", "legenda"):
            return
        ident = a.get("data-id") or f"{tag}?"
        dono = a.get("data-dono") or ident
        if v == "salto":
            self.svg.saltos.append(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            return
        if v == "linha":
            if traco:
                self.svg.linhas.append(Linha(ident, dono, pts))
        elif v == "caixa":
            self.svg.caixas.append(Caixa(ident, dono, box))
        else:
            self.svg.formas.append(Forma(ident, v, dono, box))

    def _emite_forma(self, a, box):
        v = a.get("data-v")
        ident = a.get("data-id") or "g?"
        dono = a.get("data-dono") or ident
        if v == "caixa":
            self.svg.caixas.append(Caixa(ident, dono, box))
        elif v in ("seta", "marcador", "peca"):
            self.svg.formas.append(Forma(ident, v, dono, box))


def planos_do_html(html: str) -> list:
    """Lê o HTML do gerador e devolve um Plano por <svg>, com as coordenadas que o gerador calculou."""
    ex = _Extrator()
    ex.feed(html)
    ex.close()
    return ex.planos


def _fora(box, vb, tol):
    return box[0] < vb[0] - tol or box[1] < vb[1] - tol or box[2] > vb[0] + vb[2] + tol or box[3] > vb[1] + vb[3] + tol


def geometria_rapida(origem) -> list:
    """Cruzamento de linhas, linha sobre caixa de outro dono e elemento fora do viewBox.

    `origem`: texto HTML, caminho de arquivo (Path) ou lista de `Plano` (o que o motor de layout já tem na mão).
    Não precisa de navegador.
    """
    if isinstance(origem, Path):
        origem = origem.read_text(encoding="utf-8")
    if isinstance(origem, str):
        origem = planos_do_html(origem)
    achados = []
    for pl in origem:
        tol = pl.tol_u()
        # 1. cruzamento / sobreposição entre linhas de donos diferentes
        pts = [ln.pts for ln in pl.linhas]
        vistos = set()
        for i, j, (x, y) in G.cruzamentos_detalhe(pts):
            a, b = pl.linhas[i], pl.linhas[j]
            if a.dono == b.dono or (a.id, b.id) in vistos:
                continue
            if any(abs(sx - x) < 3.5 and abs(sy - y) < 4.5 for sx, sy in pl.saltos):
                continue                       # cruzamento desenhado com salto: convenção de desenho elétrico, permitido
            vistos.add((a.id, b.id))
            achados.append(Defeito("cruzamento_linhas", (a.id, b.id), pl.nome, pl.para_mm(x, y),
                                   tr('as linhas «{p1}» e «{p2}» se cruzam ou correm uma sobre a outra', p1=a.id, p2=b.id)))
        # 2. linha atravessando (ou correndo sobre a borda de) caixa de outro dono
        for ln in pl.linhas:
            for cx in pl.caixas:
                if cx.dono == ln.dono:
                    continue
                if G.comprimento_dentro(ln.pts, cx.box, 0.05 / (pl.mm_por_u or 1)) > tol:
                    x, y = G.primeiro_ponto_dentro(ln.pts, cx.box, 0.05) or cx.box[:2]
                    achados.append(Defeito("linha_sobre_caixa", (ln.id, cx.id), pl.nome, pl.para_mm(x, y),
                                           tr('a linha «{p1}» passa sobre a caixa «{p2}», que é de outro item', p1=ln.id, p2=cx.id)))
        # 3. elemento fora do viewBox
        if pl.viewbox:
            todos = ([(l.id, G.caixa_de_pontos(l.pts)) for l in pl.linhas] + [(c.id, c.box) for c in pl.caixas]
                     + [(f.id, f.box) for f in pl.formas])
            for ident, box in todos:
                if _fora(box, pl.viewbox, tol):
                    achados.append(Defeito("cortado_pelo_viewbox", (ident,), pl.nome, pl.para_mm(box[0], box[1]),
                                           tr('«{ident}» passa do viewBox do desenho e sai cortado', ident=ident)))
    return achados


# =====================================================================================================
# Camada 2: medição no navegador
# =====================================================================================================

def achar_navegador() -> str:
    """Caminho do Edge/Chrome (o primeiro de `achar_navegadores`). A variável de ambiente NAVEGADOR manda em tudo."""
    return achar_navegadores()[0]


def achar_navegadores() -> list[str]:
    """Todos os Edge/Chrome instalados, em ordem de preferência (Edge primeiro). Com a variável NAVEGADOR, só ele.
    Quem usa o navegador tenta o seguinte se um deles não devolver nada (ex.: Edge recém-atualizado, à espera de
    reiniciar, abre e fecha sem saída)."""
    env = os.environ.get("NAVEGADOR")
    if env:
        achado = shutil.which(env) or (env if Path(env).is_file() else None)
        if not achado:
            raise NavegadorIndisponivel(tr("A variável NAVEGADOR aponta para «{env}», que não existe.", env=env))
        return [achado]
    achados = []
    pastas = [os.environ.get(v) for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    fixos = []
    for base in filter(None, pastas):
        fixos += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                  Path(base) / "Google/Chrome/Application/chrome.exe"]
    fixos += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
              Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    for c in fixos:
        if c.is_file() and str(c) not in achados:
            achados.append(str(c))
    for nome in ("msedge", "microsoft-edge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        achado = shutil.which(nome)
        if achado and achado not in achados:
            achados.append(achado)
    if achados:
        return achados
    raise NavegadorIndisponivel(tr("Não achei Edge nem Chrome. Instale um deles ou defina a variável NAVEGADOR "
                                   "com o caminho do executável."))


_CSS_MEDIDA = ("<style>.folhas .folha,.folha{zoom:1!important}.view{display:block!important}"
               "#geo{position:absolute;left:-99999px;top:0;white-space:pre}</style>")


def _injetar(html: str, base_uri: str) -> str:
    js = (AQUI / "medir_layout.js").read_text(encoding="utf-8")
    script = ("<pre id=\"geo\"></pre><script>window.addEventListener('load',function(){try{" + js +
              "}catch(e){document.getElementById('geo').textContent=JSON.stringify({erro:String((e&&e.stack)||e)});}});</script>")
    base = f'<base href="{base_uri}">'
    if re.search(r"<head[^>]*>", html, re.I):
        html = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + base, html, count=1, flags=re.I)
    else:
        html = base + html
    cabeca_css = _CSS_MEDIDA
    if re.search(r"</body>", html, re.I):
        i = html.lower().rindex("</body>")
        return html[:i] + cabeca_css + script + html[i:]
    return html + cabeca_css + script


def medir_no_navegador(caminho_html, janela=(1400, 1000), timeout=180) -> dict:
    """Abre o HTML num navegador sem janela e devolve as medidas de cada elemento com `data-v`.

    Trabalha numa cópia temporária (o original não muda); nas folhas o zoom de tela é forçado para 1 e as quatro
    vistas do gabinete ficam visíveis. Coordenadas em mm (1 mm = 96/25.4 px); ver fiacao/layout/medir_layout.js.
    Levanta NavegadorIndisponivel se não houver Edge/Chrome e MedicaoFalhou se ele não devolver o JSON.
    """
    navegadores = achar_navegadores()
    origem = Path(caminho_html).resolve()
    html = origem.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="verificador_", ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        copia = tmp / "medir.html"
        copia.write_text(_injetar(html, origem.parent.as_uri() + "/"), encoding="utf-8")
        m = None
        cauda = ""
        tentativas = [(nav, modo) for nav in navegadores for modo in ("--headless=new", "--headless")]
        for i, (nav, modo) in enumerate(tentativas):        # Chrome/Edge antigos só conhecem o segundo modo
            cmd = [nav, modo, "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--disable-extensions",
                   f"--user-data-dir={tmp / ('perfil%d' % i)}", f"--window-size={janela[0]},{janela[1]}",
                   "--virtual-time-budget=5000", "--dump-dom", copia.as_uri()]
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=str(tmp))
            except subprocess.TimeoutExpired as exc:
                raise MedicaoFalhou(tr("O navegador não respondeu em {timeout} s.", timeout=timeout)) from exc
            except OSError as exc:
                raise NavegadorIndisponivel(tr("Não consegui abrir o navegador «{nav}»: {exc}", nav=nav, exc=exc)) from exc
            saida = r.stdout.decode("utf-8", "replace")
            m = re.search(r'<pre id="geo"[^>]*>(.*?)</pre>', saida, re.S)
            if m and m.group(1).strip():
                break
            cauda = r.stderr.decode("utf-8", "replace").strip()[-300:]
            m = None
    if not m:
        raise MedicaoFalhou(tr("O navegador abriu a página, mas não devolveu as medidas. ") + cauda)
    dados = json.loads(_html.unescape(m.group(1)))
    if dados.get("erro"):
        raise MedicaoFalhou(tr("Erro no script de medição: ") + dados["erro"])
    return dados


# =====================================================================================================
# Regras sobre as medidas
# =====================================================================================================

class _El:
    def __init__(self, d):
        self.v = d["v"]
        self.id = d.get("id") or "?"
        self.dono = d.get("dono") or self.id
        self.halo = bool(d.get("halo"))
        self.cont = bool(d.get("cont"))
        self.folha = d["folha"]
        self.svg = d.get("svg")
        self.caixa = tuple(d["caixa"])
        self.traco = d.get("traco_mm") or 0.0
        self.fonte = d.get("fonte_mm")
        self.amostra = d.get("fonte_amostra") or ""
        self.pontos = [tuple(p) for p in d.get("pontos") or []]
        self.oculto = bool(d.get("oculto"))

    @property
    def box_tr(self):
        """Caixa com a metade do traço de cada lado (o que a tinta realmente cobre)."""
        h = self.traco / 2
        x0, y0, x1, y1 = self.caixa
        return (x0 - h, y0 - h, x1 + h, y1 + h)


def _centro(c):
    return ((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)


def _toca(a, b):
    """Ponto (mm) onde `a` e `b` se sobrepõem além da tolerância, ou None.

    Elemento com `pontos` é uma linha (traço medido de verdade); sem `pontos` é uma caixa.
    Duas linhas não são comparadas aqui (o cruzamento de linhas é da camada rápida).
    """
    if a.pontos and b.pontos:
        return None
    if a.pontos or b.pontos:
        lin, cx = (a, b) if a.pontos else (b, a)
        folga = lin.traco / 2 + cx.traco / 2
        if G.comprimento_dentro(lin.pontos, cx.caixa, folga) > TOL_MM:
            return G.primeiro_ponto_dentro(lin.pontos, cx.caixa, folga) or _centro(cx.caixa)
        return None
    inter = G.intersecao(a.box_tr, b.box_tr)
    if inter and inter[2] - inter[0] > TOL_MM and inter[3] - inter[1] > TOL_MM:
        return _centro(inter)
    return None


def _contido(a, b, tol=TOL_MM):
    return a[0] >= b[0] - tol and a[1] >= b[1] - tol and a[2] <= b[2] + tol and a[3] <= b[3] + tol


def _mm(p):
    return (round(p[0], 1), round(p[1], 1))


def verificar(medidas: dict) -> list:
    """Aplica as regras da seção 5 às medidas do navegador. Devolve a lista de `Defeito`."""
    els = [_El(d) for d in medidas.get("elementos", [])]
    els = [e for e in els if not e.oculto]
    folhas = {f["id"]: f for f in medidas.get("folhas", [])}
    svgs = {(s["folha"], s["id"]): s for s in medidas.get("svgs", [])}
    por_plano: dict = {}
    for e in els:
        por_plano.setdefault(e.folha, []).append(e)

    achados: list[Defeito] = []

    def d(regra, a, b, folha, onde, msg):
        ids = (a.id,) if b is None else (a.id, b.id)
        achados.append(Defeito(regra, ids, folha, _mm(onde), msg))

    for nome, lista in por_plano.items():
        vis = [e for e in lista if e.v != "arte"]
        textos = [e for e in vis if e.v == "texto"]
        setas = [e for e in vis if e.v == "seta"]
        marcs = [e for e in vis if e.v == "marcador"]
        pecas = [e for e in vis if e.v == "peca"]
        linhas = [e for e in vis if e.v == "linha"]
        caixas = [e for e in vis if e.v == "caixa"]
        leg = [e for e in vis if e.v == "legenda"]
        em_folha = nome in folhas

        # texto × texto
        for i, a in enumerate(textos):
            for b in textos[i + 1:]:
                p = _toca(a, b)
                if p:
                    d("texto_sobre_texto", a, b, nome, p, tr('o texto «{p1}» se sobrepõe ao texto «{p2}»', p1=a.id, p2=b.id))
        # texto × seta (qualquer dono: a seta de ar não pode ficar sobre rótulo nenhum)
        for t in textos:
            for s in setas:
                p = _toca(t, s)
                if p:
                    d("texto_sobre_seta", t, s, nome, p, tr('o texto «{p1}» fica sobre a seta «{p2}»', p1=t.id, p2=s.id))
        # texto × marcador e texto × peça (exceto do mesmo dono)
        for t in textos:
            for m in marcs:
                if m.dono == t.dono:
                    continue
                p = _toca(t, m)
                if p:
                    d("texto_sobre_marcador", t, m, nome, p, tr('o texto «{p1}» encosta no marcador «{p2}»', p1=t.id, p2=m.id))
            for pc in pecas:
                if pc.dono == t.dono:
                    continue
                if pc.cont:        # gabinete: texto dentro é normal; só a borda conta
                    inter = G.intersecao(t.caixa, pc.box_tr)
                    if inter and not _contido(t.caixa, pc.box_tr) and inter[2] - inter[0] > TOL_MM and inter[3] - inter[1] > TOL_MM:
                        d("texto_sobre_peca", t, pc, nome, _centro(inter), tr('o texto «{p1}» cruza a borda da peça «{p2}»', p1=t.id, p2=pc.id))
                    continue
                p = _toca(t, pc)
                if p:
                    d("texto_sobre_peca", t, pc, nome, p, tr('o texto «{p1}» fica sobre a peça «{p2}»', p1=t.id, p2=pc.id))
        # linha × texto sem contorno (halo)
        for t in textos:
            if t.halo:
                continue
            for ln in linhas:
                if ln.dono == t.dono:
                    continue
                p = _toca(t, ln)
                if p:
                    d("texto_sem_halo_sobre_linha", t, ln, nome, p,
                      tr('a linha «{p1}» passa sobre o texto «{p2}», que não tem contorno', p1=ln.id, p2=t.id))
        # linha × caixa de outro dono
        for ln in linhas:
            for cx in caixas:
                if cx.dono == ln.dono:
                    continue
                p = _toca(ln, cx)
                if p:
                    d("linha_sobre_caixa", ln, cx, nome, p, tr('a linha «{p1}» passa sobre a caixa «{p2}», que é de outro item', p1=ln.id, p2=cx.id))
        # texto de uma chamada tem de caber na caixa da própria chamada (mesmo dono)
        for cx in caixas:
            for t in textos:
                if t.dono == cx.dono and not _contido(t.caixa, cx.box_tr):
                    d("texto_fora_da_caixa", t, cx, nome, t.caixa[:2],
                      tr('o texto «{p1}» passa da caixa «{p2}» a que pertence', p1=t.id, p2=cx.id))
        # caixa × caixa de donos diferentes
        for i, a in enumerate(caixas):
            for b in caixas[i + 1:]:
                if a.dono == b.dono:
                    continue
                p = _toca(a, b)
                if p:
                    d("caixa_sobre_caixa", a, b, nome, p, tr('a caixa «{p1}» se sobrepõe à caixa «{p2}»', p1=a.id, p2=b.id))

        if em_folha:
            f = folhas[nome]
            area = tuple(f["moldura"] or f["caixa"])
            borda = f.get("borda_mm") or 0.0
            area = (area[0] + borda, area[1] + borda, area[2] - borda, area[3] - borda)
            for e in vis:
                b = e.box_tr
                if (b[0] < area[0] - TOL_MM or b[1] < area[1] - TOL_MM or b[2] > area[2] + TOL_MM or b[3] > area[3] + TOL_MM):
                    d("fora_da_moldura", e, None, nome, (b[0], b[1]),
                      tr('«{p1}» passa da moldura da folha ({p2:.1f}, {p3:.1f} até {p4:.1f}, {p5:.1f} mm; área útil {p6:.1f}, {p7:.1f} até {p8:.1f}, {p9:.1f} mm)', p1=e.id, p2=b[0], p3=b[1], p4=b[2], p5=b[3], p6=area[0], p7=area[1], p8=area[2], p9=area[3]))
            for lg in leg:
                for e in vis:
                    if e is lg or e.v == "legenda":
                        continue
                    p = _toca(e, lg)
                    if p:
                        d("invade_legenda", e, lg, nome, p, tr('«{p1}» entra no retângulo da legenda', p1=e.id))
            for e in vis:
                if e.fonte is not None and e.fonte < TEXTO_MIN_MM - 0.005:
                    resto = tr(" (texto: «{amostra}»)", amostra=e.amostra) if e.amostra else ""
                    d("texto_pequeno", e, None, nome, e.caixa[:2],
                      tr('«{p1}» imprime com {p2:.2f} mm de altura de fonte; o mínimo é {TEXTO_MIN_MM} mm{resto}', p1=e.id, p2=e.fonte, TEXTO_MIN_MM=TEXTO_MIN_MM, resto=resto))

        # elemento cortado pelo viewBox (caixa do elemento além da caixa do <svg>)
        for e in vis:
            if not e.svg:
                continue
            sv = svgs.get((nome, e.svg))
            if not sv:
                continue
            sb = sv["caixa"]
            b = e.box_tr if e.v != "texto" else e.caixa
            if b[0] < sb[0] - TOL_MM or b[1] < sb[1] - TOL_MM or b[2] > sb[2] + TOL_MM or b[3] > sb[3] + TOL_MM:
                d("cortado_pelo_viewbox", e, None, nome, (b[0], b[1]),
                  tr('«{p1}» passa da caixa do desenho «{p2}» e sai cortado', p1=e.id, p2=e.svg))
    return achados


# =====================================================================================================
# Verificação completa e linha de comando
# =====================================================================================================

def _chave(df: Defeito):
    return (df.regra, tuple(sorted(df.ids)), df.folha)


def _tela_para_mm(defeitos, planos, medidas):
    """Na tela o desenho não tem escala fixa: a camada rápida dá a posição em unidades do desenho; com a medida
    do navegador (largura real do <svg>) dá para passar para mm, como as demais."""
    caixas = {s["folha"]: s["caixa"] for s in medidas.get("svgs", [])}
    vb = {pl.nome: pl.viewbox for pl in planos}
    saida = []
    for df in defeitos:
        caixa, v = caixas.get(df.folha), vb.get(df.folha)
        if df.folha.startswith("tela:") and caixa and v:
            f = (caixa[2] - caixa[0]) / v[2]
            x, y = (df.onde_mm[0] - v[0]) * f, (df.onde_mm[1] - v[1]) * f
            df = Defeito(df.regra, df.ids, df.folha, (round(x, 1), round(y, 1)), df.mensagem)
        saida.append(df)
    return saida


def verificar_html(caminho_html, com_navegador=True, medidas=None) -> list:
    """Camada rápida + camada do navegador, sem repetir o mesmo defeito achado nas duas."""
    caminho = Path(caminho_html)
    planos = planos_do_html(caminho.read_text(encoding="utf-8"))
    achados = geometria_rapida(planos)
    if com_navegador:
        if medidas is None:
            medidas = medir_no_navegador(caminho)
        achados = _tela_para_mm(achados, planos, medidas)
        vistos = {_chave(x) for x in achados}
        achados += [x for x in verificar(medidas) if _chave(x) not in vistos]
    return achados


def relatorio(defeitos) -> str:
    if not defeitos:
        return tr("Nenhum defeito de layout.")
    grupos: dict = {}
    for df in defeitos:
        grupos.setdefault(df.regra, []).append(df)
    linhas = [tr("{n} defeito(s) de layout em {g} regra(s):", n=len(defeitos), g=len(grupos))]
    for regra, lista in grupos.items():
        linhas.append("")
        linhas.append(f"== {tr(REGRAS[regra]) if regra in REGRAS else regra} ({regra}): {len(lista)}")
        for df in lista:
            x, y = df.onde_mm
            linhas.append(tr("  - folha {folha}, x={x:.1f} mm, y={y:.1f} mm: {mensagem}", folha=df.folha, x=x, y=y, mensagem=df.mensagem))
    return "\n".join(linhas)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=tr("Verificador automático de layout do mapa de fiação."))
    ap.add_argument("html", help=tr("página gerada (ex.: mapa.html)"))
    ap.add_argument("--so-geometria", action="store_true", help=tr("só a camada rápida (sem navegador)"))
    args = ap.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):          # acentos certos também no console do Windows
        try:
            fluxo.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        defeitos = verificar_html(args.html, com_navegador=not args.so_geometria)
    except NavegadorIndisponivel as exc:
        print(tr("Sem navegador: {exc}\nUse --so-geometria para rodar só a camada rápida.", exc=exc), file=sys.stderr)
        return 2
    except MedicaoFalhou as exc:
        print(tr("Falha na medição: {exc}", exc=exc), file=sys.stderr)
        return 2
    print(relatorio(defeitos))
    return 1 if defeitos else 0


if __name__ == "__main__":
    sys.exit(main())
