/* Medição de layout no navegador (usada por verificador.py; não faz parte da página publicada).
 *
 * Injetado numa CÓPIA do HTML. No `load`, percorre todo elemento com `data-v`, mede a caixa já desenhada
 * (getBoundingClientRect, sem estimar largura de fonte) e escreve o resultado em JSON no <pre id="geo">.
 *
 * Coordenadas em milímetros (1 mm = 96/25.4 px):
 *  - elemento dentro de uma `.folha`: origem no canto superior esquerdo da folha (a folha é medida com zoom 1);
 *  - elemento fora das folhas: origem no canto superior esquerdo do <svg> que o contém ("tela:<data-id do svg>").
 */
(function () {
  var PX = 96 / 25.4;
  var saida = { px_por_mm: PX, folhas: [], svgs: [], elementos: [], erro: null };

  function mm(v) { return Math.round(v / PX * 1000) / 1000; }
  function caixa(r, o) { return [mm(r.left - o.left), mm(r.top - o.top), mm(r.right - o.left), mm(r.bottom - o.top)]; }
  function ehSvg(el) { return el instanceof SVGElement; }

  // ---- contexto (folha ou svg) e origem de cada elemento
  var folhas = Array.prototype.slice.call(document.querySelectorAll('.folha'));
  function contexto(el) {
    var f = el.closest('.folha');
    if (f) return { nome: String(folhas.indexOf(f) + 1), origem: f.getBoundingClientRect() };
    var s = el.closest('svg');                       // fora das folhas: relativo ao <svg> (desenho na tela)
    if (s) return { nome: 'tela:' + (s.getAttribute('data-id') || 'svg'), origem: s.getBoundingClientRect() };
    return { nome: 'pagina', origem: { left: -window.scrollX, top: -window.scrollY } };
  }

  folhas.forEach(function (f, i) {
    var r = f.getBoundingClientRect();
    var m = f.querySelector('.moldura');
    var info = { id: String(i + 1), caixa: caixa(r, r), moldura: null, borda_mm: 0 };
    if (m) {
      var cs = getComputedStyle(m);
      info.moldura = caixa(m.getBoundingClientRect(), r);
      info.borda_mm = mm(parseFloat(cs.borderLeftWidth) || 0);
    }
    saida.folhas.push(info);
  });

  // ---- escala do elemento SVG (unidade do desenho -> px da página)
  function escalaSvg(el) {
    var m = el.getScreenCTM();
    return m ? Math.hypot(m.a, m.b) : 1;
  }

  function simplificar(pts, eps) {            // Ramer-Douglas-Peucker, iterativo
    if (pts.length < 3) return pts;
    var keep = new Array(pts.length).fill(false);
    keep[0] = keep[pts.length - 1] = true;
    var pilha = [[0, pts.length - 1]];
    while (pilha.length) {
      var par = pilha.pop(), a = par[0], b = par[1], maxd = 0, idx = -1;
      var ax = pts[a][0], ay = pts[a][1], bx = pts[b][0], by = pts[b][1];
      var dx = bx - ax, dy = by - ay, len = Math.hypot(dx, dy) || 1e-9;
      for (var i = a + 1; i < b; i++) {
        var d = Math.abs(dy * (pts[i][0] - ax) - dx * (pts[i][1] - ay)) / len;
        if (d > maxd) { maxd = d; idx = i; }
      }
      if (maxd > eps && idx > 0) { keep[idx] = true; pilha.push([a, idx], [idx, b]); }
    }
    return pts.filter(function (_, i) { return keep[i]; });
  }

  function amostrar(el, o) {                   // linha real do traço, em mm, na ordem do desenho
    var L = el.getTotalLength();
    var n = Math.max(2, Math.min(4000, Math.ceil(L / 0.5)));
    var m = el.getScreenCTM();
    var pts = [];
    for (var i = 0; i <= n; i++) {
      var p = el.getPointAtLength(L * i / n);
      pts.push([mm(m.a * p.x + m.c * p.y + m.e - o.left), mm(m.b * p.x + m.d * p.y + m.f - o.top)]);
    }
    return simplificar(pts, 0.01);
  }

  function fonteMinima(el) {                   // menor corpo de fonte (mm) entre os textos de dentro de um bloco HTML
    var min = Infinity, amostra = '';
    var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    var n;
    while ((n = w.nextNode())) {
      if (!n.nodeValue.trim()) continue;
      var fs = parseFloat(getComputedStyle(n.parentElement).fontSize);
      if (fs < min) { min = fs; amostra = n.nodeValue.trim().slice(0, 40); }
    }
    return min === Infinity ? [null, ''] : [Math.round(min / PX * 1000) / 1000, amostra];
  }

  function caixaTextoHtml(el) {                // caixa justa do texto (união das linhas), não do bloco
    var r = document.createRange();
    r.selectNodeContents(el);
    return r.getBoundingClientRect();
  }

  var svgsVistos = [];
  Array.prototype.forEach.call(document.querySelectorAll('[data-v]'), function (el) {
    var ctx = contexto(el);
    var v = el.getAttribute('data-v');
    var svg = ehSvg(el) ? (el.tagName.toLowerCase() === 'svg' ? el : el.closest('svg')) : null;
    var r = (!ehSvg(el) && v === 'texto') ? caixaTextoHtml(el) : el.getBoundingClientRect();
    var e = {
      v: v,
      id: el.getAttribute('data-id') || '',
      dono: el.getAttribute('data-dono') || el.getAttribute('data-id') || '',
      halo: el.getAttribute('data-halo') === '1',
      cont: el.getAttribute('data-cont') === '1',
      tag: el.tagName.toLowerCase(),
      folha: ctx.nome,
      svg: svg ? (svg.getAttribute('data-id') || 'svg') : null,
      caixa: caixa(r, ctx.origem),
      oculto: r.width === 0 && r.height === 0
    };
    var cs = getComputedStyle(el);
    if (ehSvg(el)) {
      var esc = escalaSvg(el);
      if (v !== 'texto' && cs.stroke !== 'none') e.traco_mm = Math.round(parseFloat(cs.strokeWidth) * esc / PX * 1000) / 1000;
      if (v === 'texto') e.fonte_mm = Math.round(parseFloat(cs.fontSize) * esc / PX * 1000) / 1000;
      var t = e.tag;
      if ((t === 'path' || t === 'line' || t === 'polyline') && el.getTotalLength && (cs.fill === 'none' || v === 'linha')) {
        e.pontos = amostrar(el, ctx.origem);
      }
      if (svg && svgsVistos.indexOf(svg) < 0) svgsVistos.push(svg);
    } else {
      var fm = fonteMinima(el);
      if (fm[0] !== null) { e.fonte_mm = fm[0]; e.fonte_amostra = fm[1]; }
    }
    saida.elementos.push(e);
  });

  svgsVistos.forEach(function (svg) {
    var ctx = contexto(svg);
    var vb = svg.viewBox && svg.viewBox.baseVal;
    var m = svg.getScreenCTM();
    var info = { id: svg.getAttribute('data-id') || 'svg', folha: ctx.nome, caixa: caixa(svg.getBoundingClientRect(), ctx.origem), viewbox: null };
    if (vb && vb.width && m) {
      var x0 = m.a * vb.x + m.e, y0 = m.d * vb.y + m.f, x1 = m.a * (vb.x + vb.width) + m.e, y1 = m.d * (vb.y + vb.height) + m.f;
      info.viewbox = [mm(x0 - ctx.origem.left), mm(y0 - ctx.origem.top), mm(x1 - ctx.origem.left), mm(y1 - ctx.origem.top)];
    }
    saida.svgs.push(info);
  });

  document.getElementById('geo').textContent = JSON.stringify(saida);
})();
