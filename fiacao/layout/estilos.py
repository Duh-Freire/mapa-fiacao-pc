"""CSS e definições SVG da página. Tema claro e escuro por `prefers-color-scheme`; folhas sempre claras (papel).

Os textos dentro dos desenhos em escala usam `--k` (fator de escala do desenho: 1 para 1:2) para que a altura impressa
continue acima de 2,5 mm em escalas menores.
"""

CSS_BASE = r"""
:root{--bg:#e4e6e9;--surface:#fff;--ink:#1b1d20;--muted:#5b6168;--rule:#c3c8ce;--rule-strong:#1b1d20;--head:#f1f2f4;--accent:#1f3a5f;
--pwm:#2f6fd6;--dc:#0f8fa8;--argb:#c8338a;--rgb:#7a4fd0;--molex:#d9730a;--free:#1d7f52;--danger:#d93b3b;--warn:#8a5300;--warn-bg:#fbf3e4;
--ok:#256b3c;--ok-bg:#eaf3ed;--info:#2d4f86;--info-bg:#edf1f7;--erro:#a4161a;--erro-bg:#fbeaea;
--art-ink:#2a2f36;--art-paper:#f7f4ec;--case:#e4e8ec;--case-line:#b3bcc6;--in:#2a7fd6;--out:#d9573b;--psu:#a87b00;--fp:#6b7785;--outro:#6b7683;
--font:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;--doc:Arial,"Liberation Sans","Helvetica Neue",Helvetica,sans-serif;
--mono:Consolas,"Cascadia Mono",ui-monospace,Menlo,"Courier New",monospace;color-scheme:light}
@media screen and (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#111315;--surface:#1b1e22;--ink:#e3e6e9;--muted:#9aa2ab;--rule:#3a4047;--rule-strong:#c9ced4;--head:#24282d;--accent:#9db7da;
--pwm:#6ea0f2;--dc:#4cc3d9;--argb:#ec6bb5;--rgb:#a98cf0;--molex:#f2a04a;--free:#4cc48c;--danger:#f06c6c;--warn:#e0a84e;--warn-bg:#2e2516;
--ok:#6cc08a;--ok-bg:#182b20;--info:#8fb0e6;--info-bg:#1b2533;--erro:#f08b84;--erro-bg:#3a1c1b;
--art-ink:#c9d1da;--art-paper:#1b222a;--case:#141a20;--case-line:#34404c;--in:#6ea0f2;--out:#f08a6c;--psu:#e3c04a;--fp:#aab4c0;--outro:#9aa6b3;color-scheme:dark}}
:root[data-theme=dark]{--bg:#111315;--surface:#1b1e22;--ink:#e3e6e9;--muted:#9aa2ab;--rule:#3a4047;--rule-strong:#c9ced4;--head:#24282d;--accent:#9db7da;
--pwm:#6ea0f2;--dc:#4cc3d9;--argb:#ec6bb5;--rgb:#a98cf0;--molex:#f2a04a;--free:#4cc48c;--danger:#f06c6c;--warn:#e0a84e;--warn-bg:#2e2516;
--ok:#6cc08a;--ok-bg:#182b20;--info:#8fb0e6;--info-bg:#1b2533;--erro:#f08b84;--erro-bg:#3a1c1b;
--art-ink:#c9d1da;--art-paper:#1b222a;--case:#141a20;--case-line:#34404c;--in:#6ea0f2;--out:#f08a6c;--psu:#e3c04a;--fp:#aab4c0;--outro:#9aa6b3;color-scheme:dark}
*{box-sizing:border-box}html,body{margin:0}body{background:var(--bg);color:var(--ink);font:15.5px/1.6 var(--doc)}
main{max-width:1060px;margin:28px auto 56px;padding:56px 64px 48px;background:var(--surface);border:1px solid var(--rule);display:grid;gap:0}main>*{min-width:0}
@media(max-width:760px){main{margin:0;padding:24px 16px 40px;border:0}}
h1,h2,h3,h4{font-family:var(--doc);color:var(--ink);text-wrap:balance}
h1{font-size:26px;line-height:1.25;margin:18px 0 6px;overflow-wrap:anywhere}
h2{font-size:16px;font-weight:700;text-transform:uppercase;letter-spacing:.03em;margin:0 0 16px;padding-bottom:6px;border-bottom:1px solid var(--rule-strong)}
h2.centro{text-align:center;border-bottom:0;padding-bottom:0;margin-bottom:18px}
h3{font-size:15.5px;font-weight:700;margin:30px 0 10px}h4{font-size:14.5px;font-weight:700;margin:20px 0 8px}
.num{display:inline-block;min-width:2.2em;font-variant-numeric:tabular-nums}
p{margin:0 0 10px}.s1 p,.s2 p,.resumo p{text-align:justify;hyphens:auto}.sub{color:var(--muted);font-size:14px}.vazio{color:var(--muted);font-style:italic}
.centro-t{text-align:center}
.rosto{padding-bottom:28px;border-bottom:2px solid var(--rule-strong);margin-bottom:28px}
.rosto-topo{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);border-bottom:1px solid var(--rule);padding-bottom:8px}
.subtit{color:var(--muted);font-size:15px;margin:0 0 22px}
table.ident{width:100%;border-collapse:collapse;font-size:14px;margin:0 0 14px}
.ident th,.ident td{border:1px solid var(--rule-strong);padding:6px 10px;text-align:left;vertical-align:top}
.ident th{width:17%;background:var(--head);font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
table.ind{width:100%;border-collapse:collapse;table-layout:fixed;margin:0}
.ind td{border:1px solid var(--rule-strong);padding:10px 8px;text-align:center;font-size:12.5px;color:var(--muted);vertical-align:top}
.ind td b{display:block;font-size:24px;line-height:1.15;color:var(--ink);font-variant-numeric:tabular-nums}
.ind .i-erro b{color:var(--erro)}.ind .i-warn b{color:var(--warn)}.ind .i-info b{color:var(--info)}.ind .i-ok b{color:var(--ok)}
@media(max-width:640px){table.ind,.ind tbody,.ind tr{display:block}.ind td{display:inline-block;width:50%;border-width:0 0 1px}}
.acoes{margin-top:16px;display:flex;justify-content:flex-end}
.faixa{border:2px solid;padding:12px 16px;margin:0 0 18px}.faixa strong{display:block;font-size:15px;letter-spacing:.06em}.faixa p{margin:4px 0 0}
.faixa-pendente{color:var(--warn);border-color:var(--warn)}.faixa-erro{color:var(--erro);border-color:var(--erro)}
.aviso-seg{border-left:4px solid var(--warn);padding:4px 0 4px 16px;margin:0 0 8px}.aviso-seg h2{border:0;padding:0;margin:0 0 4px;font-size:13px;color:var(--warn)}
.pre,.pos{margin-top:44px}.s1{margin-top:48px}.s2{margin-top:6px}
.chaves{text-align:left!important}
.texto-termo{border:1px solid var(--rule);padding:8px 18px;margin:12px 0}.texto-termo p{margin:8px 0}
ul.colunas{columns:2;column-gap:32px}@media(max-width:760px){ul.colunas{columns:1}}
ol.sum{list-style:none;margin:0;padding:0;display:grid;gap:4px}
.sum a{display:flex;gap:6px;color:var(--ink);text-decoration:none;padding:2px 0;border-bottom:1px dotted var(--rule)}.sum a:hover .tit{text-decoration:underline}
.sum .n1 a{font-weight:700;text-transform:uppercase;font-size:14.5px;margin-top:6px}.sum .n2 a{padding-left:2.2em;font-size:14.5px}
.lista-il .sum a .num{min-width:5.2em}
.leg{font-size:13.5px;font-weight:700;text-align:center!important;margin:22px 0 8px;text-wrap:balance}
.fonte-leg{font-size:12.5px;color:var(--muted);margin:6px 0 0;text-align:left!important}
.qd{margin:6px 0 18px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}.scroll svg{display:block;width:100%;min-width:900px;height:auto}.scroll svg.gab-svg{min-width:600px;max-width:880px;margin:0 auto}
.hint{display:none;font-size:13px;color:var(--muted);margin-bottom:6px}@media(max-width:900px){.hint{display:block}}
.legend{display:flex;flex-wrap:wrap;gap:8px 22px;list-style:none;margin:8px 0 0;padding:12px 14px;font-size:13.5px;color:var(--ink);border:1px solid var(--rule)}
.legend li{display:flex;align-items:center;gap:8px}.sw{width:28px;border-top:4px solid}
.sw.pwm{border-color:var(--pwm)}.sw.dc{border-color:var(--dc)}.sw.argb{border-color:var(--argb)}.sw.rgb{border-color:var(--rgb)}.sw.molex{border-color:var(--molex)}
.sw.pwr{border-color:var(--psu)}.sw.fp{border-color:var(--fp)}.sw.behind{border-top:3px dashed var(--muted)}.sw.in{border-color:var(--in)}.sw.out{border-color:var(--out)}
.sw.free,.sw.danger{width:14px;height:14px;border-radius:50%;border:3px solid}.sw.free{border-color:var(--free);border-style:dashed}.sw.danger{border-color:var(--danger)}
.opts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:0;margin-top:12px;border:1px solid var(--rule-strong)}
.card{display:block;padding:14px 18px;background:var(--surface);border-right:1px solid var(--rule)}.card:last-child{border-right:0}.card.aprovada{background:var(--head)}
.card h4{margin:0 0 4px;font-size:15px}.card ul{margin:8px 0 0;padding-left:20px;font-size:14px;display:grid;gap:4px}.tags{margin:0 0 6px}
.tag{display:inline-block;font-size:11.5px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;padding:1px 6px;border:1px solid;margin-right:6px}
.tag.rec{color:var(--ok)}.tag.no{color:var(--warn)}.tag.ok{color:var(--ink)}
.src{font-size:13px;color:var(--muted);margin-top:8px}
input.opt{position:absolute;opacity:0;pointer-events:none}
figure{margin:0}.fig{margin:8px 0 26px}.fotos{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 28px}@media(max-width:760px){.fotos{grid-template-columns:1fr}}
.foto img{display:block;width:100%;height:auto;border:1px solid var(--rule);background:#fff}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:7px 9px;vertical-align:top;overflow-wrap:anywhere}
.tabela th{font-size:12.5px;font-weight:700;background:var(--head);color:var(--ink)}
.quadro{border:1px solid var(--rule-strong)}.quadro th,.quadro td{border:1px solid var(--rule)}.quadro thead th{border-color:var(--rule-strong)}.table-wrap{overflow-x:auto}
.ligacao td.num{width:42px;text-align:center}
.n{display:inline-grid;place-items:center;min-width:23px;height:23px;border-radius:50%;color:#fff;font:700 11.5px var(--doc);padding:0 3px}
.n.pwm{background:var(--pwm)}.n.dc{background:var(--dc)}.n.argb{background:var(--argb)}.n.rgb{background:var(--rgb)}.n.free{background:var(--free)}.n.molex{background:var(--molex)}
.n.pwr{background:var(--psu)}.n.fp{background:var(--fp)}.n.danger{background:var(--danger)}.n.outro{background:var(--outro)}
.st{display:inline-flex;align-items:baseline;gap:5px;font-size:12.5px;font-weight:700;white-space:nowrap;color:var(--muted)}
.st::before{content:"";width:8px;height:8px;background:currentColor;flex:none;transform:translateY(-1px)}
.st.ok{color:var(--ok)}.st.warn{color:var(--warn)}.st.info{color:var(--info)}.st.erro{color:var(--erro)}.st.livre{color:var(--free)}
.a-erro td{background:var(--erro-bg)}
.nota{display:block;margin-top:3px;font-size:13px;color:var(--muted)}
ul.plain,ul.check{margin:0 0 12px;padding:0}ul.plain{list-style:disc;padding-left:22px;display:block}ul.plain li{margin:3px 0;overflow-wrap:anywhere}
ul.check{list-style:none;display:grid;gap:8px}.check li{overflow-wrap:anywhere}
.check label{display:flex;gap:10px;align-items:flex-start}.check input{margin-top:4px;width:16px;height:16px;flex:none;accent-color:var(--ink)}
a{color:var(--accent)}code{font-family:var(--mono);font-size:.9em;overflow-wrap:anywhere}a.cod{text-decoration:none}
ol.passos{margin:0;padding-left:26px;display:grid;gap:8px}ol.passos li{padding-left:4px}ol.passos li::marker{font-weight:700}
ol.refs-abnt{list-style:none;margin:0;padding:0;display:grid;gap:14px}.refs-abnt li{text-align:left;line-height:1.45;overflow-wrap:anywhere;font-size:14.5px}
.ref-nota{display:block;font-size:13px;color:var(--muted);margin-top:2px}.ref-id{display:block;font-size:12px;color:var(--muted);margin-top:2px}
footer{margin-top:48px;padding-top:10px;border-top:1px solid var(--rule);font-size:12.5px;color:var(--muted)}
.botao-imprimir{font:600 14px var(--doc);padding:8px 14px;border:1px solid var(--rule-strong);border-radius:2px;background:var(--surface);color:var(--ink);cursor:pointer}
.botao-imprimir:hover{background:var(--head)}.botao-imprimir:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media(max-width:720px){h1{font-size:22px}table.tabela thead{display:none}table.tabela,table.tabela tbody,table.tabela tr,table.tabela td{display:block;width:100%}
table.tabela{border:0}table.tabela tr{border:1px solid var(--rule);margin-bottom:10px;padding:6px 10px}table.tabela td{border:0!important;padding:3px 0}
table.tabela td::before{content:attr(data-label);display:block;font-size:12px;color:var(--muted)}.ident th{width:30%}}
"""

CSS_SVG = r"""
.ink{fill:var(--art-ink)}.ink-s{stroke:var(--art-ink)}.paper{fill:var(--art-paper)}
.gab{fill:var(--case);stroke:var(--case-line);stroke-width:1.2}.gab.aprox{stroke-dasharray:6 4}.gab-in{fill:none;stroke:var(--case-line);stroke-width:.5;stroke-dasharray:3 2}
.shroud{stroke:var(--case-line);stroke-width:.8;stroke-dasharray:4 3}
.cota{fill:var(--muted);font-weight:600;font-size:calc(5.5px*var(--k,1));font-family:var(--font);letter-spacing:.08em;paint-order:stroke;stroke:var(--case);stroke-width:1.6px;stroke-linejoin:round}
.placa-fundo{fill:var(--art-paper);stroke:var(--case-line);stroke-width:.6}.placa-fundo.aprox{stroke-dasharray:4 3}
.bloco-mini{fill:var(--surface);stroke:var(--muted);stroke-width:.5}
.fonte{fill:#1d2227;stroke:#4a5461;stroke-width:.8}.fonte-g{stroke:#3c454f;stroke-width:.4}.tracejada{stroke-dasharray:3 2}
.rot-c{fill:#eef2f6;font-weight:600;font-size:calc(6.5px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:#1d2227;stroke-width:1.6px;stroke-linejoin:round}.rot-c2{fill:#aab4be;font-size:calc(5.5px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:#1d2227;stroke-width:1.6px;stroke-linejoin:round}
.gpu rect{fill:#22282e;stroke:#7d8894;stroke-width:.8;opacity:.85}.gpu .gpu-b{fill:#8a949f}
.gpu text{fill:#e3e8ee;font-weight:600;font-size:calc(6px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:#22282e;stroke-width:2px;stroke-linejoin:round}
.gpu-p{fill:#111;stroke:var(--psu);stroke-width:.8}
.desconhecido{fill:none;stroke:var(--muted);stroke-width:.8;stroke-dasharray:3 2}
.rot-d{fill:var(--muted);font-style:italic;font-size:calc(5.2px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:var(--case);stroke-width:1.6px;stroke-linejoin:round}
.aviso{fill:var(--warn);font-weight:600;font-size:calc(5.5px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:var(--case);stroke-width:1.6px;stroke-linejoin:round}
.fp-mold{fill:#1d2227;stroke:#5d6874;stroke-width:.7}.fp-pas{stroke:none}.fp-cubo{fill:#101316;stroke:#5d6874;stroke-width:.4}.fp-canto{fill:#3a434d}
.led-argb{fill:url(#arco)}.led-rgb{fill:#e8ecf0;opacity:.85}.led-argb-anel{fill:none;stroke:url(#arco);stroke-width:3}
.rot{fill:#f3f6f9;font-weight:700;font-size:calc(6px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:#1d2227;stroke-width:1.6px;stroke-linejoin:round}
.onda{fill:none;stroke-width:1.5;stroke-linecap:round}.onda.frio{stroke:var(--in)}.onda.quente{stroke:var(--out)}
.ar{fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}.ar.entra{stroke:var(--in)}.ar.sai{stroke:var(--out)}
.fantasma{fill:none;stroke:var(--muted);stroke-width:.6;stroke-dasharray:3 2}
.bomba{fill:#262c33}.bomba.desconhecido{stroke-dasharray:3 2}.bomba-f{fill:#15191d}.torre{fill:#5b6570;stroke:#2b3238;stroke-width:.8}.torre.desconhecido{fill:none;stroke:var(--muted);stroke-dasharray:3 2}
.mang{fill:none;stroke:#3d454e;stroke-width:7;stroke-linecap:round;opacity:.9}
.salto-fundo{stroke:var(--case);stroke-width:3.2}.w.salto{stroke-dasharray:none}.w{fill:none;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}.w.atras{stroke-dasharray:4 2.5}
.w.pwm{stroke:var(--pwm)}.w.dc{stroke:var(--dc)}.w.argb{stroke:var(--argb)}.w.rgb{stroke:var(--rgb)}.w.molex{stroke:var(--molex)}.w.pwr{stroke:var(--psu)}.w.fp{stroke:var(--fp)}.w.outro{stroke:var(--outro)}
.pt.pwm{fill:var(--pwm)}.pt.dc{fill:var(--dc)}.pt.argb{fill:var(--argb)}.pt.rgb{fill:var(--rgb)}.pt.pwr{fill:var(--psu)}.pt.fp{fill:var(--fp)}.pt.molex{fill:var(--molex)}.pt.outro{fill:var(--outro)}
.bd circle{stroke:var(--surface);stroke-width:.8}.bd text{fill:#fff;font-weight:700;font-size:calc(5.2px*var(--k,1));font-family:var(--font)}
.bd.pwm circle{fill:var(--pwm)}.bd.dc circle{fill:var(--dc)}.bd.argb circle{fill:var(--argb)}.bd.rgb circle{fill:var(--rgb)}.bd.molex circle{fill:var(--molex)}
.bd.pwr circle{fill:var(--psu)}.bd.fp circle{fill:var(--fp)}.bd.livre circle,.bd.free circle{fill:var(--free)}.bd.danger circle{fill:var(--danger)}.bd.outro circle{fill:var(--outro)}
.mk{fill:none;stroke-width:1.3}.mk.livre{stroke:var(--free);stroke-dasharray:2 1.4}.mk.perigo{stroke:var(--danger)}
.painel rect{fill:var(--surface);stroke:var(--fp);stroke-width:.7}
.painel text{fill:var(--fp);font-weight:600;font-size:calc(5px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:var(--surface);stroke-width:1.4px;stroke-linejoin:round}
"""

CSS_PLACA = r"""
.lider{fill:none;stroke-width:.6;stroke-linejoin:round}.lider.pwm{stroke:var(--pwm)}.lider.dc{stroke:var(--dc)}.lider.argb{stroke:var(--argb)}.lider.rgb{stroke:var(--rgb)}
.lider.molex{stroke:var(--molex)}.lider.free{stroke:var(--free)}.lider.danger{stroke:var(--danger)}.lider.pwr{stroke:var(--psu)}.lider.fp{stroke:var(--fp)}.lider.outro{stroke:var(--outro)}
.mk.pwm{stroke:var(--pwm)}.mk.dc{stroke:var(--dc)}.mk.argb{stroke:var(--argb)}.mk.rgb{stroke:var(--rgb)}.mk.molex{stroke:var(--molex)}.mk.free{stroke:var(--free)}
.mk.danger{stroke:var(--danger)}.mk.pwr{stroke:var(--psu)}.mk.fp{stroke:var(--fp)}.mk.outro{stroke:var(--outro)}
.bloco{fill:var(--surface);stroke-width:.5}.bloco.pwm{stroke:var(--pwm)}.bloco.dc{stroke:var(--dc)}.bloco.argb{stroke:var(--argb)}.bloco.rgb{stroke:var(--rgb)}
.bloco.molex{stroke:var(--molex)}.bloco.free{stroke:var(--free);stroke-dasharray:1.2 .8}.bloco.danger{stroke:var(--danger)}.bloco.pwr{stroke:var(--psu)}.bloco.fp{stroke:var(--fp)}.bloco.outro{stroke:var(--outro)}
.bloco-t{fill:var(--ink);font:600 2.5px var(--font)}
.cham rect{fill:#fff;stroke-width:.45}.cham.pwm rect{stroke:var(--pwm)}.cham.dc rect{stroke:var(--dc)}.cham.argb rect{stroke:var(--argb)}.cham.rgb rect{stroke:var(--rgb)}
.cham.molex rect{stroke:var(--molex)}.cham.free rect{stroke:var(--free)}.cham.danger rect{stroke:var(--danger)}.cham.pwr rect{stroke:var(--psu)}.cham.fp rect{stroke:var(--fp)}.cham.outro rect{stroke:var(--outro)}
.ch-t{fill:#111;font:700 2.8px var(--font)}.ch-d{fill:#333;font:2.5px var(--font)}
"""

# Só entra na página quando o gabinete é de câmara dupla ou tem fan na lateral/no piso (as demais páginas não mudam).
CSS_ARQUITETURA = r"""
.fonte-atras{fill:none;stroke:var(--muted);stroke-width:.9;stroke-dasharray:5 3}
.rot-fa{fill:var(--art-ink);font-weight:600;font-size:calc(5.5px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:var(--art-paper);stroke-width:1.8px;stroke-linejoin:round}.rot-fa.em{font-style:italic}
.rot-l{fill:var(--art-ink);font-weight:700;font-size:calc(6px*var(--k,1));font-family:var(--font);paint-order:stroke;stroke:var(--art-paper);stroke-width:1.8px;stroke-linejoin:round}
.fl-ext{fill:none;stroke:var(--art-ink);stroke-width:1.1}.fl-int{fill:none;stroke:var(--muted);stroke-width:.5}
.fl-led{fill:none;stroke-width:1.2}.fl-led.led-argb{stroke:url(#arco)}.fl-led.led-rgb{stroke:#c9ced4}
.sim{fill:none;stroke-width:1.5;stroke-linecap:round}.sim.entra{stroke:var(--in)}.sim.sai{stroke:var(--out)}
.sim-ponto.entra{fill:var(--in)}.sim-ponto.sai{fill:var(--out)}
.sw-sim{display:inline-block;width:30px;text-align:center;font:700 20px/1 var(--font)}.sw-sim.entra{color:var(--in)}.sw-sim.sai{color:var(--out)}
"""

CSS_FOLHAS = r"""
.folhas{display:grid;gap:24px;justify-items:center}
.folha{position:relative;background:#fff;color:#111;box-shadow:0 2px 12px rgba(0,0,0,.25);overflow:hidden;
--surface:#fff;--ink:#111;--muted:#555;--case:#f4f5f6;--case-line:#9aa3ad;--art-ink:#222;--art-paper:#fbfaf6;color-scheme:light}
.a3-retrato{width:297mm;height:420mm}
.moldura{position:absolute;left:25mm;top:10mm;right:10mm;bottom:10mm;border:.5mm solid #111}
.desenho{position:absolute}
.cota-escala{position:absolute;font:3mm/1.3 var(--font);color:#333}
.tab-folha{position:absolute;border-collapse:collapse;font:3.1mm/1.35 var(--font)}
.tab-folha td{border-bottom:.2mm solid #bbb;padding:.8mm 1.5mm;vertical-align:top}
.tab-folha .n{width:5mm;min-width:5mm;height:5mm;font-size:2.6mm;padding:0}.tab-folha.compacta{font-size:2.8mm}.tab-folha.compacta td{padding:.45mm 1.5mm}.tab-folha.compacta .n{width:4.6mm;min-width:4.6mm;height:4.6mm;font-size:2.5mm}
.tab-folha .tab-tit{font:700 3.2mm/1.25 var(--font);border-bottom:.3mm solid #111;padding-bottom:1mm}
.notas{position:absolute;font:3.1mm/1.45 var(--font);color:#222}.notas h3{font:700 3.2mm var(--font);margin:0 0 1.5mm}.notas ul,.notas ol{margin:0 0 3mm;padding-left:5mm}.notas li{margin-bottom:1mm}.passos ol{columns:2;column-gap:8mm}
.legenda{position:absolute;right:0;bottom:0;width:178mm;border-collapse:collapse;font:2.6mm/1.3 var(--font);background:#fff}
.legenda td{border:.3mm solid #111;padding:1mm 1.6mm;vertical-align:top}.legenda b{font-size:2.5mm;color:#444;font-weight:600}
.legenda .lg-tit{font:700 3.6mm var(--font)}.legenda .lg-nota{font-size:2.5mm;color:#333}
.folhas{overflow-x:auto;padding:4px}@media screen{.folhas .folha{zoom:.42}}@media screen and (max-width:700px){.folhas .folha{zoom:.2}}
@media screen and (min-width:1100px){.folhas .folha{zoom:.55}}
@page{size:A4 portrait;margin:30mm 20mm 20mm 30mm;@top-right{content:counter(page);font:10pt Arial,sans-serif;color:#000}}
@page pre{@top-right{content:none}}
@page folha{size:A3 portrait;margin:0;@top-right{content:none}}
@media print{
  html,body{margin:0;padding:0;background:#fff}body{font-size:12pt;line-height:1.5}
  main{display:block;max-width:none;margin:0;padding:0;border:0}
  .acoes,.hint{display:none!important}
  .rosto,.faixa,.aviso-seg,.pre{page:pre}
  .pre,.s1,.pos{break-before:page;margin-top:0}
  .s2{break-before:auto}h2,h3,h4,.leg{break-after:avoid}tr,figure,.card,.refs-abnt li{break-inside:avoid}
  .scroll{overflow:visible}.scroll svg,.scroll svg.gab-svg{min-width:0!important;max-width:100%}
  .table-wrap{overflow:visible}a{color:inherit;text-decoration:none}
  .folhas{display:block;padding:0;overflow:visible}
  .folha{page:folha;box-shadow:none;zoom:1;break-before:page;break-inside:avoid;margin:0}
  footer{display:none}
}
"""

DEFS_BASE = ('<linearGradient id="arco" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#ff4d6d"/><stop offset=".33" stop-color="#ffd166"/>'
             '<stop offset=".66" stop-color="#4cc9f0"/><stop offset="1" stop-color="#b5179e"/></linearGradient>'
             '<pattern id="pas-h" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">'
             '<rect width="6" height="6" fill="#2d343c"/><rect width="2.2" height="6" fill="#4b5664"/></pattern>'
             '<pattern id="pas-v" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(55)">'
             '<rect width="6" height="6" fill="#2d343c"/><rect width="2.2" height="6" fill="#4b5664"/></pattern>'
             '<pattern id="grade" width="4" height="3.6" patternUnits="userSpaceOnUse"><rect width="4" height="3.6" fill="#171b1f"/>'
             '<path d="M1 .4L3 .4L4 1.8L3 3.2L1 3.2L0 1.8Z" fill="#2a3138"/></pattern>')


def css(extra_arquitetura: bool = False) -> str:
    """CSS da página. O papel sai do perfil de região: A4/A3 (BR, INT) ou Letter/Tabloid (US); no perfil BR o texto é o
    de sempre, byte a byte. Margens do relatório: as da ABNT (30/20 mm) no BR, 25 mm nos perfis sem ABNT."""
    from ..regiao import atual
    out = CSS + (CSS_ARQUITETURA if extra_arquitetura else "")
    perfil = atual()
    papel = perfil.papel
    if papel.nome_folha != "A3":
        w, h = papel.folha_mm
        out = out.replace(".a3-retrato{width:297mm;height:420mm}", f".a3-retrato{{width:{w:g}mm;height:{h:g}mm}}")
        out = out.replace("@page folha{size:A3 portrait;", f"@page folha{{size:{papel.nome_folha};")
    if papel.nome_texto != "A4" or not perfil.abnt:
        margem = "30mm 20mm 20mm 30mm" if perfil.abnt else "25mm"
        out = out.replace("@page{size:A4 portrait;margin:30mm 20mm 20mm 30mm;", f"@page{{size:{papel.nome_texto} portrait;margin:{margem};")
    return out


def defs(arte_corpo: str = "") -> str:
    extra = f'<g id="arte-mm">{arte_corpo}</g>' if arte_corpo else ""
    return f'<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>{DEFS_BASE}{extra}</defs></svg>'


CSS = CSS_BASE + CSS_SVG + CSS_PLACA + CSS_FOLHAS
