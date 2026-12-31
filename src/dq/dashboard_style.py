"""Styles and the small page script for the dashboard. Light theme only: the page is
made for screen sharing. Colours follow one validated palette; status colours always
travel with an icon and a word."""

CSS = """
:root{color-scheme:light;
--plane:#f6f7f9;--surface:#fff;--ink:#191919;--ink2:#666;--hair:#e7e7e7;--axis:#c2c2c2;
--blue:#257de0;--blue-ink:#1b64be;--blue-track:#cce3fd;--orange:#f47230;--context:#c9ced6;
--good:#0aac23;--warn:#fbb315;--crit:#dc3c3d;--manual:#8a8a8a;
--good-wash:#e9f7eb;--warn-wash:#fff6dc;--crit-wash:#fdecec;--manual-wash:#f1f1f1;
--o1:#84b9f3;--o2:#519ced;--o3:#257de0;--o4:#1b64be;--o5:#0f4a96;
--sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
--code:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:64px}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}
body{margin:0;background:var(--surface);color:var(--ink);font:15px/1.55 var(--sans);-webkit-font-smoothing:antialiased}
a{color:var(--blue-ink)}
p{margin:0 0 12px}
h1,h2,h3{font-weight:650;letter-spacing:-.01em}
code{font:12.5px var(--code);background:var(--plane);border:1px solid var(--hair);padding:0 5px;border-radius:4px;white-space:nowrap}
:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
svg :focus-visible{outline:none}
svg .hit:focus-visible,svg rect[tabindex]:focus-visible{stroke:var(--blue);stroke-width:2;fill:rgba(37,125,224,.08)}
.wrap{max-width:1360px;margin:0 auto;padding:0 32px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}

/* header */
.top .wrap{display:flex;gap:40px;align-items:center;justify-content:space-between;padding-top:16px;padding-bottom:14px}
h1{font-size:28px;line-height:1.15;margin:0 0 4px}
.lede{color:var(--ink2);margin:0;max-width:96ch}
.prov-list{list-style:none;margin:0;padding:0;font-size:13px;color:var(--ink2);display:grid;gap:4px;flex:none}
.prov-list li{display:flex;align-items:center;gap:8px}
.prov{display:inline-block;min-width:76px;text-align:center;font-size:12px;font-weight:600;color:var(--ink);
border:1.5px solid var(--ink2);border-radius:4px;padding:0 6px;line-height:18px;background:var(--surface)}
.prov.sim{border-style:dashed}
.prov.syn{border-style:dotted;border-width:2px}

/* nav */
.nav{position:sticky;top:0;z-index:5;background:rgba(255,255,255,.97);border-top:1px solid var(--hair);border-bottom:1px solid var(--hair)}
.nav .wrap{display:flex;align-items:center;gap:12px}
.nav-links{display:flex;gap:2px;overflow-x:auto;flex:1 1 auto;min-width:0;scrollbar-width:none}
.nav a{padding:12px 10px 10px;color:var(--ink2);text-decoration:none;font-size:14px;white-space:nowrap;border-bottom:2px solid transparent}
.nav a:hover{color:var(--ink)}
.nav a.on{color:var(--ink);border-bottom-color:var(--blue)}
.nav button{flex:none;font:inherit;font-size:13px;color:var(--ink);background:var(--surface);
border:1px solid var(--axis);border-radius:6px;padding:5px 10px;cursor:pointer}
.nav button:hover{background:var(--plane)}

/* overview */
.ov{background:var(--plane);border-bottom:1px solid var(--hair)}
.ov .wrap{padding-top:18px;padding-bottom:16px}
.ov-top{display:grid;grid-template-columns:auto minmax(0,1fr);gap:40px;align-items:center}
.hero{display:flex;flex-direction:column}
.hero-val{font-size:64px;font-weight:650;line-height:1;letter-spacing:-.03em;margin:0}
.hero-label{font-size:14px;font-weight:600;margin:6px 0 0}
.hero-note{font-size:12.5px;color:var(--ink2);margin:0}
.verdict h2{font-size:24px;line-height:1.25;margin:0 0 6px}
.verdict p{margin:0;max-width:92ch;color:var(--ink)}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--hair)}
.kpi{padding:0 16px;border-left:1px solid var(--hair)}
.kpi:first-child{padding-left:0;border-left:0}
.kpi-label{font-size:13px;color:var(--ink2);margin:0}
.kpi-val{font-size:24px;font-weight:650;line-height:1.2;margin:2px 0 0;display:flex;align-items:center;gap:8px}
.kpi-val .ic{width:18px;height:18px}
.kpi-note{font-size:12.5px;color:var(--ink2);margin:0}
.panels{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1.05fr) minmax(0,0.95fr);gap:16px;margin-top:14px}
.panel{background:var(--surface);border:1px solid var(--hair);border-radius:10px;padding:14px 16px 12px;min-width:0;display:flex;flex-direction:column}
.panel-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:6px}
.panel h3{font-size:15px;margin:0}
.panel-head a{font-size:13px;white-space:nowrap}
.panel-foot{font-size:12.5px;color:var(--ink2);margin:6px 0 0}
.panel .chart{margin:2px 0 0}
.ov-kws{display:flex;flex-wrap:wrap;gap:6px 28px;list-style:none;margin:12px 0 0;padding:0;font-size:13px;line-height:1.45}
.ov-kws li{flex:1 1 220px;max-width:340px}
.ov-kws .kw{display:inline;font-size:13px}
.ov-kws .kw-def{display:inline;margin:0}
.ov-kws .kw::after{content:": ";font-weight:400}
.no-notes .ov-kws .kw::after{content:""}
.ov-kws .kw-title-inline{flex:0 0 auto;font-weight:600;color:var(--ink2)}

/* sections */
.sec{display:grid;grid-template-columns:232px minmax(0,1fr);gap:48px;padding:44px 0;border-bottom:1px solid var(--hair)}
.rail{position:sticky;top:68px;align-self:start}
.rail h2{font-size:22px;line-height:1.25;margin:0 0 6px}
.rail .q{color:var(--ink2);margin:0 0 10px}
.rail .src{font-size:12.5px;line-height:1.9;color:var(--ink2);margin:0 0 20px}
.rail .src .prov{min-width:0;margin-right:2px}
.kw-title{font-size:13px;font-weight:600;margin:0 0 4px}
.kws{list-style:none;margin:0;padding:0}
.kws li{padding:8px 0;border-top:1px solid var(--hair)}
.kw{display:block;font-weight:600;font-size:14px}
.kw-def{display:block;font-size:13px;line-height:1.45;color:var(--ink2);margin-top:2px}
.no-notes .kw-def{display:none}
.body{min-width:0}
.lead{font-size:16px;max-width:76ch}
.note{font-size:13px;color:var(--ink2)}
td .note{display:block;margin-top:2px}
h3{font-size:16px;margin:28px 0 10px}
.body>h3:first-child{margin-top:0}
.missing{background:var(--plane);border:1px dashed var(--axis);border-radius:8px;padding:14px 16px;color:var(--ink2);margin:0}
.missing code{background:var(--surface)}
.st{display:inline-flex;align-items:center;gap:7px;white-space:nowrap}
.ic{width:16px;height:16px;flex:none}
.line{display:flex;gap:8px;align-items:flex-start;max-width:80ch}
.line .ic{margin-top:3px}
.counts{display:flex;flex-wrap:wrap;gap:6px 22px;margin:0 0 14px;padding:0;list-style:none;font-size:14px}
.counts b{font-weight:650}

/* figures */
.fig{margin:0 0 28px}
.fig:last-child{margin-bottom:0}
figcaption{display:block;margin-bottom:8px}
.fig-title{display:block;font-size:16px;font-weight:600}
.fig-sub{display:block;font-size:13px;color:var(--ink2);margin-top:1px;max-width:90ch}
.fig-note{font-size:13px;color:var(--ink2);margin:8px 0 0;max-width:90ch}
.legend{display:flex;flex-wrap:wrap;gap:4px 18px;list-style:none;margin:0 0 8px;padding:0;font-size:13px;color:var(--ink2)}
.legend li{display:flex;align-items:center;gap:6px}
.key{display:inline-block;flex:none}
.key-rect{width:12px;height:12px;border-radius:3px}
.key-line{width:16px;height:0;border-top:2px solid}
.key-ref{width:18px;height:0;border-top:1.5px dashed var(--ink2)}
.key-tick{width:14px;height:0;border-top:2px solid var(--ink)}
.key-dot{width:10px;height:10px;border-radius:50%}
.c-ink{background:var(--ink)}
.c-blue{background:var(--blue);border-color:var(--blue)}
.c-track{background:var(--blue-track)}
.c-context{background:var(--context)}
.c-orange{background:var(--orange)}
.c-good{background:var(--good)}.c-manual{background:var(--manual)}.c-crit{background:var(--crit)}
.c-band{background:#e9edf3;border:1px solid #d5dbe4}
.c-o1{background:var(--o1)}.c-o2{background:var(--o2)}.c-o3{background:var(--o3)}.c-o4{background:var(--o4)}.c-o5{background:var(--o5)}

/* svg charts */
.chart{display:block;width:100%;height:auto;overflow:visible}
.chart text{font-family:var(--sans);font-size:var(--fs,13px);fill:var(--ink2)}
.chart .grid{stroke:var(--hair);stroke-width:1}
.chart .axis{stroke:var(--axis);stroke-width:1}
.chart .ref{stroke:var(--ink2);stroke-width:1.5;stroke-dasharray:6 4}
.chart .lab{fill:var(--ink);font-weight:600}
.chart .lab-sub{fill:var(--ink)}
.chart .series{fill:none;stroke:var(--blue);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.chart .dot{fill:var(--blue);stroke:#fff;stroke-width:2}
.chart .hdot{fill:var(--blue);stroke:#fff;stroke-width:2;pointer-events:none}
.chart .hit{fill:transparent;cursor:default}
.chart .cross{stroke:var(--axis);stroke-width:1;pointer-events:none}
.chart .col{fill:var(--o1)}
.chart .col.low{fill:var(--blue)}
.chart .col.bad{fill:var(--crit)}
.chart .usual{stroke:var(--ink);stroke-width:2;stroke-linecap:round;pointer-events:none}
.chart .band{fill:#e9edf3}
.chart .band-label{fill:var(--ink2)}
.chart .gapline{stroke:var(--ink);stroke-width:1.5}
.chart .gap-label{fill:var(--ink);font-weight:600}
.chart .src-dot{fill:var(--ink);stroke:#fff;stroke-width:2}
.chart .seg-on{fill:var(--blue)}
.chart .seg-late{fill:var(--context)}
.chart .seg-out{fill:var(--orange)}
.chart .in-light{fill:#fff;font-weight:600}
.chart .in-dark{fill:#0b0b0b;font-weight:600}
.chart .leader{fill:none;stroke:var(--ink2);stroke-width:1}
.chart .bracket{fill:none;stroke:var(--axis);stroke-width:1.5}
.chart .bracket.strong{stroke:var(--ink)}
.line-chart:focus-visible{outline:2px solid var(--blue);outline-offset:4px;border-radius:4px}

/* html bars */
.bars{--label:minmax(190px,300px);--extra:140px;display:grid;grid-template-columns:var(--label) minmax(0,1fr);column-gap:20px}
.bars.has-extra{grid-template-columns:var(--label) minmax(0,1fr) var(--extra)}
.bars-head,.bar-row{display:contents}
.bh-label,.bh-extra{font-size:13px;font-weight:600;color:var(--ink2);align-self:end;padding-bottom:6px;border-bottom:1px solid var(--axis)}
.bh-extra,.bar-extra{text-align:right}
.bh-plot{position:relative;border-bottom:1px solid var(--axis);padding-right:72px;padding-bottom:6px}
.bh-title{display:block;font-size:13px;font-weight:600;color:var(--ink2);margin-bottom:2px}
.ticks{position:relative;display:block;height:18px;font-size:12px;color:var(--ink2);font-variant-numeric:tabular-nums}
.tick{position:absolute;top:0;transform:translateX(-50%);white-space:nowrap}
.tick.first{transform:none}
.bar-label,.bar-plot,.bar-extra{padding:9px 0;border-bottom:1px solid var(--hair)}
.bar-label{font-size:14px;line-height:1.35}
.bar-label b{font-weight:600}
.bar-label .note{display:block;font-size:12.5px;line-height:1.35;margin-top:1px}
.bar-plot{display:flex;align-items:center;padding-right:72px}
.plot{position:relative;display:block;width:100%;height:100%;min-height:22px;
background-image:linear-gradient(to right,var(--hair) 1px,transparent 1px);background-repeat:repeat-x;border-left:1px solid var(--axis);
box-shadow:inset -1px 0 var(--hair)}
.fill,.track{position:absolute;left:0;top:50%;height:16px;margin-top:-8px;border-radius:0 4px 4px 0}
.fill{background:var(--blue)}
.track{background:var(--blue-track)}
.val{position:absolute;top:50%;transform:translateY(-50%);margin-left:8px;font-size:13.5px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.bar-extra{font-size:14px;font-variant-numeric:tabular-nums;display:flex;flex-direction:column;justify-content:center;align-items:flex-end}
.bar-extra .note{font-size:12.5px}
.bar-row:hover>div,.bar-row:focus-visible>div{background:var(--plane)}
.bar-row:focus-visible{outline:none}
.bar-row:focus-visible>.bar-label{box-shadow:inset 3px 0 var(--blue)}

/* segmented bars */
.segbar{display:flex;gap:2px;height:8px;margin:8px 0}
.segbar.tall{height:28px}
.seg{display:flex;align-items:center;min-width:3px;border-radius:4px;overflow:visible;position:relative}
.segbar:not(.tall) .seg{border-radius:4px}
.seg-lab{padding:0 8px;font-size:13px;font-weight:600;color:#fff;white-space:nowrap}
.seg.c-o1 .seg-lab,.seg.c-warn .seg-lab{color:#0b0b0b}
.seg:hover,.seg:focus-visible{filter:brightness(1.08)}

/* report health matrix */
.matrix{width:100%;border-collapse:separate;border-spacing:0 4px;font-size:14px}
.matrix th{font-size:13px;font-weight:600;color:var(--ink2);text-align:left;padding:0 10px 4px;vertical-align:bottom;line-height:1.3}
.matrix th:first-child{padding-left:0}
.matrix td{padding:10px;vertical-align:middle}
.matrix td.rep{padding:8px 16px 8px 0;border-bottom:1px solid var(--hair)}
.matrix td.stat{padding:8px 16px 8px 0;border-bottom:1px solid var(--hair);width:1%;white-space:nowrap}
.matrix .rep b{display:block;font-weight:600;line-height:1.3}
.matrix .rep .note{display:block;margin-top:2px}
.matrix .attn{display:block;font-size:13px;margin-top:4px;color:var(--ink)}
.cell{border-radius:6px;white-space:nowrap;width:1%}
.cell .st{gap:6px}
.cell.s-good{background:var(--good-wash)}
.cell.s-warning{background:var(--warn-wash)}
.cell.s-critical{background:var(--crit-wash)}
.cell.s-manual{background:var(--manual-wash);color:var(--ink2)}
.cell.s-pending{background:var(--plane);color:var(--ink2);border:1px dashed var(--axis)}
.cell:hover,.cell:focus-visible{box-shadow:inset 0 0 0 1.5px var(--ink2)}
.matrix.compact{font-size:13px;border-spacing:0 3px}
.matrix.compact td{padding:6px 8px}
.matrix.compact td.rep{padding:4px 10px 4px 0}
.matrix.compact th{padding:0 8px 2px;font-size:12px}
.matrix.compact th:first-child{padding-left:0}
.matrix.compact .rep b{font-size:13px}
.matrix.compact .rep .note{font-size:12px}
.matrix.compact .ic{width:14px;height:14px}

/* tables */
.t{width:100%;border-collapse:collapse;font-size:14px}
.t th{text-align:left;font-weight:600;font-size:13px;color:var(--ink2);padding:8px 14px 8px 0;border-bottom:1px solid var(--axis);vertical-align:bottom}
.t td{padding:10px 14px 10px 0;border-bottom:1px solid var(--hair);vertical-align:top}
.t .n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.t.small{font-size:13px}
.scroll{overflow-x:auto}
details{margin-top:14px}
summary{cursor:pointer;color:var(--blue-ink);font-weight:500;font-size:14px}
details[open] summary{margin-bottom:8px}

/* reconciliation */
.pair{display:flex;gap:48px;margin:0 0 20px}
.num .lbl{display:block;font-size:13px;color:var(--ink2)}
.num .big{display:block;font-size:40px;font-weight:650;line-height:1.1;letter-spacing:-.02em}
.num .st{font-size:13px}
.frac td:first-child{font-variant-numeric:tabular-nums}
.mini-head{font-size:12.5px;color:var(--ink2);margin:8px 0 0}
.mini{width:100%;border-collapse:collapse;font-size:12.5px;margin:2px 0 0}
.mini td{white-space:nowrap;padding:5px 8px 5px 0;border-top:1px solid var(--hair);font-variant-numeric:tabular-nums;vertical-align:middle}
.mini td.n{text-align:right;white-space:nowrap}
.mini td:last-child{padding-right:0;text-align:right;color:var(--ink2)}
.mini .tag{margin-left:0;white-space:nowrap}
.hit-row td{font-weight:600}
.tag{display:inline-block;margin-left:8px;font-size:12px;font-weight:600;color:var(--blue-ink);background:#eaf2fd;border-radius:4px;padding:1px 6px}
.cause{border-left:3px solid var(--ink);padding:2px 0 2px 14px;margin:16px 0 0;max-width:80ch}
.cause p:last-child{margin-bottom:0}

/* rule map */
.rmap{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px}
.rmap h3{font-size:13px;font-weight:600;letter-spacing:0;margin:0 0 6px;padding-bottom:4px;border-bottom:1px solid var(--axis)}
.rmap h3 span{font-weight:400;color:var(--ink2)}
.rtile{display:flex;gap:7px;align-items:flex-start;padding:6px 8px;border-radius:6px;margin-bottom:4px;background:var(--plane)}
.rtile .ic{margin-top:2px;width:14px;height:14px}
.rtile b{display:block;font-size:12px;font-weight:600;line-height:1.3;word-break:break-word}
.rtile span.note{display:block;font-size:12px;line-height:1.3}
.rtile.s-warning{background:var(--warn-wash)}
.rtile.s-critical{background:var(--crit-wash)}
.rtile:hover,.rtile:focus-visible{box-shadow:inset 0 0 0 1.5px var(--ink2)}

/* uat */
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:40px}
.uat h3{margin:0 0 2px;font-size:16px}
.uat .note{margin:0 0 4px}
.steps{list-style:none;margin:10px 0 0;padding:0;font-size:14px}
.steps li{display:grid;grid-template-columns:28px minmax(0,1fr) auto;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid var(--hair)}
.steps li:hover,.steps li:focus-visible{background:var(--plane)}
.steps .no{font-size:12px;font-weight:600;color:var(--ink2);text-align:center;border:1px solid var(--axis);border-radius:10px;line-height:18px}
.steps .res{font-size:13px;color:var(--ink2);white-space:nowrap;font-variant-numeric:tabular-nums}

/* personal data flow */
.flow{display:grid;grid-template-columns:190px minmax(0,1fr) 22px minmax(0,0.8fr);column-gap:14px;font-size:14px}
.flow>div{padding:10px 0;border-bottom:1px solid var(--hair);display:flex;flex-wrap:wrap;gap:6px;align-items:center;align-content:center}
.flow .fh{font-size:13px;font-weight:600;color:var(--ink2);border-bottom-color:var(--axis);padding:4px 0 6px}
.flow .tr{gap:8px;flex-wrap:nowrap;align-items:flex-start}
.flow .tr .key{margin-top:4px}
.flow .tr b{font-weight:600}
.flow .tr .note{display:block}
.flow .arrow{justify-content:center;color:var(--ink2)}
.flow .arrow svg{width:18px;height:12px}
.flow .gone{color:var(--ink2);font-size:13px}
.flow .eg{font-size:12.5px;color:var(--ink2);flex-basis:100%}

#tip{position:fixed;z-index:20;pointer-events:none;background:#191919;color:#fff;font-size:13px;line-height:1.45;
padding:8px 10px;border-radius:6px;white-space:pre-line;max-width:340px;box-shadow:0 6px 18px rgba(0,0,0,.18)}
#tip::first-line{font-weight:600}
footer{padding:32px 0 56px;font-size:13px;color:var(--ink2)}
footer p{max-width:100ch}

@media (max-width:1280px){.panels{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.panel-health{grid-column:1/-1}
.kpis{grid-template-columns:repeat(3,minmax(0,1fr));row-gap:12px}.kpi:nth-child(4){padding-left:0;border-left:0}}
@media (max-width:1100px){.nav a{padding:12px 7px 10px;font-size:13.5px}}
@media (max-width:1000px){.sec{grid-template-columns:1fr;gap:20px}.rail{position:static}
.two{grid-template-columns:1fr}.rmap{grid-template-columns:repeat(3,minmax(0,1fr))}
.top .wrap{flex-direction:column;align-items:flex-start;gap:14px}}
@media (max-width:760px){.wrap{padding:0 18px}.panels{grid-template-columns:1fr}.ov-top{grid-template-columns:1fr;gap:12px}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpi:nth-child(4){padding-left:16px;border-left:1px solid var(--hair)}
.kpi:nth-child(odd){padding-left:0;border-left:0}.rmap{grid-template-columns:repeat(2,minmax(0,1fr))}
.bars{--label:minmax(120px,170px);--extra:96px}.flow{grid-template-columns:120px minmax(0,1fr) 18px minmax(0,0.8fr)}}
@media print{.nav,#tip{display:none}.sec{break-inside:avoid}.rail{position:static}}
@media (forced-colors:active){.fill,.track,.seg,.cell{forced-color-adjust:none}}
"""

JS = """
(function(){
var tip=document.getElementById('tip');
function place(x,y){var w=tip.offsetWidth,h=tip.offsetHeight,l=x+14,t=y+14;
if(l+w>innerWidth-8)l=x-w-14;if(t+h>innerHeight-8)t=y-h-14;if(l<8)l=8;if(t<8)t=8;
tip.style.left=l+'px';tip.style.top=t+'px';}
function svgOf(el){return el.ownerSVGElement||null;}
function cross(el,on){var svg=svgOf(el);if(!svg||!el.hasAttribute('data-cx'))return;
var c=svg.querySelector('.cross'),d=svg.querySelector('.hdot');if(!c)return;
if(on){c.setAttribute('x1',el.dataset.cx);c.setAttribute('x2',el.dataset.cx);d.setAttribute('cx',el.dataset.cx);
d.setAttribute('cy',el.dataset.cy);}c.setAttribute('visibility',on?'visible':'hidden');d.setAttribute('visibility',on?'visible':'hidden');}
function show(el,x,y){tip.textContent=el.getAttribute('data-tip');tip.hidden=false;place(x,y);cross(el,true);}
function hide(el){tip.hidden=true;cross(el,false);}
function showAt(el){var r=el.getBoundingClientRect();show(el,r.left+Math.min(r.width/2,60),r.top+r.height/2);}
document.querySelectorAll('[data-tip]').forEach(function(el){
el.addEventListener('mouseenter',function(e){show(el,e.clientX,e.clientY);});
el.addEventListener('mousemove',function(e){place(e.clientX,e.clientY);});
el.addEventListener('mouseleave',function(){hide(el);});
el.addEventListener('focus',function(){showAt(el);});
el.addEventListener('blur',function(){hide(el);});});
document.querySelectorAll('svg.line-chart').forEach(function(svg){
var hits=svg.querySelectorAll('.hit'),i=-1;
svg.addEventListener('keydown',function(e){var k=e.key;
if(['ArrowLeft','ArrowRight','Home','End'].indexOf(k)<0)return;e.preventDefault();
if(i>=0)hide(hits[i]);
if(k==='Home')i=0;else if(k==='End')i=hits.length-1;
else i=Math.max(0,Math.min(hits.length-1,i<0?(k==='ArrowRight'?0:hits.length-1):i+(k==='ArrowRight'?1:-1)));
showAt(hits[i]);});
svg.addEventListener('blur',function(){if(i>=0)hide(hits[i]);});});
function fit(){document.querySelectorAll('.seg-lab').forEach(function(l){l.style.visibility='';
if(l.offsetWidth>l.parentNode.clientWidth)l.style.visibility='hidden';});}
fit();addEventListener('resize',fit);
var btn=document.getElementById('notes');
btn.addEventListener('click',function(){var off=document.body.classList.toggle('no-notes');
btn.setAttribute('aria-pressed',String(!off));btn.textContent=off?'Show keyword notes':'Hide keyword notes';});
var links={};document.querySelectorAll('.nav a').forEach(function(a){links[a.getAttribute('href').slice(1)]=a;});
if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){
if(e.isIntersecting){Object.keys(links).forEach(function(k){links[k].classList.toggle('on',k===e.target.id);});}});},
{rootMargin:'-40% 0px -55% 0px'});document.querySelectorAll('[data-nav]').forEach(function(s){io.observe(s);});}
})();
"""
