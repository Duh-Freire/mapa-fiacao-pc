"""Página HTML de revisão: desenho vetorial da página com os conectores achados, confiança e o vetor até o gabarito."""
import html
import math

from . import associacao as ass

COR = {"alta": "#1a9850", "media": "#e08a00", "baixa": "#d73027"}


def _esc(t):
    return html.escape(str(t), quote=True)


def gerar_html(ex, svg_arte: str, nome_manual="", gabarito=None) -> str:
    """`ex`: Extracao. `svg_arte`: SVG da página (viewBox em pontos, mesma origem). `gabarito`: nome -> [x_mm, y_mm]."""
    x0, y0, x1, y1 = ex.contorno
    sx = (x1 - x0) / ex.placa_mm[0]
    sy = (y1 - y0) / ex.placa_mm[1]

    def mm_pt(x, y):
        return x0 + x * sx, y0 + y * sy

    marca = []
    linhas = []
    comparacao = {}
    por_nome = {}
    for r in ex.resultados:
        if r.achado and r.nome not in por_nome:
            por_nome[r.nome] = r
    if gabarito:
        for nome, (gx, gy) in gabarito.items():
            r = por_nome.get(nome)
            gpx, gpy = mm_pt(gx, gy)
            marca.append('<g class="gab"><path d="M%.2f %.2fl1.6 1.6l-1.6 1.6l-1.6 -1.6z" transform="translate(0 -1.6)" '
                         'fill="none" stroke="#7b3fbf" stroke-width="0.5"/></g>' % (gpx, gpy))
            if r is not None:
                cx, cy = ass.pt_para_mm(r.grupo.centro, ex.contorno, ex.placa_mm)
                comparacao[nome] = math.hypot(cx - gx, cy - gy)
                px, py = r.grupo.centro
                marca.append('<line class="gab" x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#7b3fbf" '
                             'stroke-width="0.5" stroke-dasharray="1.5 1"/>' % (px, py, gpx, gpy))
    for r in sorted(ex.resultados, key=lambda r: (r.nome, r.rotulo_caixa or (0, 0, 0, 0))):
        cor = COR.get(r.confianca, COR["baixa"])
        if r.rotulo_caixa:
            a, b, c, d = r.rotulo_caixa
            marca.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="%s" stroke-width="0.4"/>'
                         % (a, b, c - a, d - b, cor))
        if r.achado:
            gx0, gy0, gx1, gy1 = r.grupo.caixa
            cx, cy = r.grupo.centro
            marca.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="%s" '
                         'stroke-width="0.4" stroke-dasharray="1.5 1"/>' % (gx0, gy0, gx1 - gx0, gy1 - gy0, cor))
            marca.append('<circle cx="%.2f" cy="%.2f" r="1.6" fill="%s" fill-opacity="0.85" stroke="#fff" stroke-width="0.3"/>'
                         % (cx, cy, cor))
            if r.seta is not None and r.seta.cauda:
                marca.append('<polyline points="%.2f,%.2f %.2f,%.2f" fill="none" stroke="%s" stroke-width="0.5" '
                             'stroke-dasharray="2 1"/>' % (r.seta.cauda[0], r.seta.cauda[1], r.seta.ponta[0], r.seta.ponta[1], cor))
            if r.rotulo_caixa:
                marca.append('<text x="%.2f" y="%.2f" font-size="4" font-family="sans-serif" fill="%s" stroke="#fff" '
                             'stroke-width="0.6" paint-order="stroke">%s</text>' % (cx + 2.2, cy - 2.2, cor, _esc(r.nome)))
    for r in sorted(ex.resultados, key=lambda r: (r.nome, r.rotulo_caixa or (0, 0, 0, 0))):
        cs = ""
        coord = "-"
        if r.achado:
            mx, my = ass.pt_para_mm(r.grupo.centro, ex.contorno, ex.placa_mm)
            coord = "%.1f, %.1f" % (mx, my)
        dist = "-"
        if r.nome in comparacao and r.achado and por_nome.get(r.nome) is r:
            dist = "%.1f mm" % comparacao[r.nome]
        linhas.append('<tr><td>%s</td><td>%s</td><td><span class="pil" style="background:%s">%s</span></td>'
                      '<td>%s</td><td>%s</td></tr>' % (_esc(r.nome), coord, COR.get(r.confianca, COR["baixa"]),
                                                       _esc(r.confianca), dist, _esc(r.motivo)))
    w = ex.contorno
    contorno = ('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="#2166ac" stroke-width="0.5" '
                'stroke-dasharray="4 2"/>' % (w[0], w[1], w[2] - w[0], w[3] - w[1]))
    n_ok = sum(1 for r in ex.resultados if r.achado)
    cab = svg_arte.rstrip()
    assert cab.endswith("</svg>")
    svg = cab[:-6].replace("<svg ", '<svg id="pagina" ', 1) + '<g id="achados">' + contorno + "".join(marca) + "</g></svg>"
    leg = "".join('<span class="pil" style="background:%s">%s</span> ' % (COR[k], k) for k in ("alta", "media", "baixa"))
    extra = ""
    if gabarito:
        dists = sorted(comparacao.values())
        extra = ("<p>Gabarito: losango roxo; linha tracejada roxa liga o ponto achado ao gabarito. "
                 "%d de %d dentro de 3 mm; maior distância %.1f mm.</p>"
                 % (sum(1 for d in dists if d <= 3.0), len(gabarito), dists[-1] if dists else 0.0))
    return """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revisão de conectores - %(manual)s p. %(pag)d</title>
<style>
:root{color-scheme:light dark;--fg:#1b1b1b;--bg:#fff;--bd:#c9c9c9}
@media (prefers-color-scheme:dark){:root{--fg:#e8e8e8;--bg:#161616;--bd:#444}#pagina{background:#fff}}
body{font:14px/1.45 system-ui,sans-serif;margin:16px;color:var(--fg);background:var(--bg)}
h1{font-size:18px;margin:0 0 6px}
#pagina{width:100%%;max-width:980px;height:auto;border:1px solid var(--bd);background:#fff;display:block}
table{border-collapse:collapse;margin-top:12px;font-size:13px}
td,th{border:1px solid var(--bd);padding:3px 8px;text-align:left;vertical-align:top}
.pil{color:#fff;border-radius:9px;padding:0 8px;font-size:12px}
label{margin-right:14px}
</style></head><body>
<h1>Revisão de conectores</h1>
<p>Manual: %(manual)s, página %(pag)d. Placa %(w).0f x %(h).0f mm. %(ok)d de %(tot)d rótulos associados. Confiança: %(leg)s
Círculo: centro do conector; retângulo cheio: rótulo; tracejado: grupo de formas; linha tracejada longa: seta seguida.</p>
%(extra)s
<p><label><input type="checkbox" id="arte" checked> desenho do manual</label>
<label><input type="checkbox" id="ach" checked> conectores achados</label></p>
%(svg)s
<table><thead><tr><th>Nome</th><th>x, y (mm)</th><th>Confiança</th><th>Distância ao gabarito</th><th>Motivo</th></tr></thead>
<tbody>%(linhas)s</tbody></table>
<script>
(function(){var s=document.getElementById('pagina');
function alterna(id,sel,inv){document.getElementById(id).addEventListener('change',function(e){
 var el=sel();for(var i=0;i<el.length;i++){el[i].style.display=e.target.checked?'':'none';}});}
alterna('ach',function(){return [document.getElementById('achados')];});
alterna('arte',function(){var r=[];var c=s.children;for(var i=0;i<c.length;i++){if(c[i].tagName==='path'){r.push(c[i]);}}return r;});
})();
</script>
</body></html>
""" % {"manual": _esc(nome_manual), "pag": ex.pagina, "w": ex.placa_mm[0], "h": ex.placa_mm[1], "ok": n_ok,
       "tot": len(ex.resultados), "leg": leg, "extra": extra, "svg": svg, "linhas": "".join(linhas)}
