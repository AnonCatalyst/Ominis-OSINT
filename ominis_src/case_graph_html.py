"""Standalone interactive case-graph HTML exporter.

Used by ``ominis case graph --format html``. The page is fully self-contained
(no external scripts or network requests) and gives investigators a
Maltego-style view of a case: draggable nodes, pan/zoom, search, type filters
and a details panel.
"""

from __future__ import annotations

import html
import json

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#070d1b;--panel:#0d1730;--alt:#101d3b;--line:#223352;--ink:#dbe7ff;--muted:#8fa3c8;--cyan:#58e1ff;--violet:#b18cff;--green:#7ef0b2;--amber:#ffb45c;--red:#ff6b81}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 20% 10%,#12244a 0,var(--bg) 55%);color:var(--ink);font-family:"Segoe UI",system-ui,sans-serif;height:100vh;display:flex;flex-direction:column;overflow:hidden}
header{display:flex;gap:12px;align-items:center;padding:10px 14px;background:#081226;border-bottom:1px solid var(--line);flex-wrap:wrap}
h1{font-size:15px;margin:0 12px 0 0;letter-spacing:.4px}input,select,button{background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:7px 10px;font:inherit}
button{cursor:pointer}button:hover{border-color:var(--cyan);color:var(--cyan)}
main{flex:1;display:flex;min-height:0}.canvas-wrap{flex:1;position:relative;min-width:0}
svg{width:100%;height:100%;display:block;cursor:grab}svg.dragging{cursor:grabbing}
.edge{stroke:#31517f;stroke-opacity:.55;stroke-width:1.4}.edge.hi{stroke:var(--cyan);stroke-opacity:1;stroke-width:2.4}.edge-label{fill:#8fa3c8;font-size:9px;pointer-events:none;opacity:.75}
.node{cursor:pointer}.node rect{stroke:#4d7cc7;stroke-width:1.4}.node text{fill:#dbe7ff;font-size:11px;pointer-events:none;text-anchor:middle;dominant-baseline:middle}.node.dim{opacity:.16}.node.sel rect{stroke:#ffffff;stroke-width:2.6}
.legend{display:flex;gap:8px;flex-wrap:wrap;font-size:11px;color:var(--muted)}.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px}
aside{width:310px;background:var(--panel);border-left:1px solid var(--line);padding:14px;overflow:auto}
aside h2{font-size:13px;margin:0 0 10px;color:var(--cyan);letter-spacing:.5px}.kv{font-size:12px;margin:6px 0;word-break:break-word}.kv b{color:var(--muted);font-weight:600}.muted{color:var(--muted);font-size:12px;line-height:1.5}
.stats{position:absolute;left:12px;bottom:12px;background:rgba(8,18,38,.85);border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:11px;color:var(--muted)}
</style>
</head>
<body>
<header>
  <h1>__HEADING__</h1>
  <input id="search" placeholder="Search nodes..." style="min-width:190px">
  <select id="filter"><option value="">All node types</option></select>
  <button id="fit">Fit</button><button id="relayout">Re-layout</button>
  <div class="legend" id="legend"></div>
</header>
<main>
  <div class="canvas-wrap">
    <svg id="graph"><g id="viewport"><g id="edges"></g><g id="nodes"></g></g></svg>
    <div class="stats" id="stats"></div>
  </div>
  <aside>
    <h2>INSPECTOR</h2>
    <div id="detail" class="muted">Select a node to inspect its relationships. Drag nodes to arrange them, drag the background to pan and use the mouse wheel to zoom.</div>
  </aside>
</main>
<script>
const GRAPH = __GRAPH_JSON__;
const COLORS = {handle:"#7ef0b2",domain:"#58e1ff",email:"#ffb45c",phone:"#ff9f6b",url:"#89c7ff",ip:"#6ee7d0",wallet:"#f7c873",user_id:"#a9bdf0",other:"#9fb3d9",profile:"#b18cff",record:"#6f9ee8",source:"#ffd479",cluster:"#f78bd4"};
const svg=document.getElementById("graph"), viewport=document.getElementById("viewport"), nodesG=document.getElementById("nodes"), edgesG=document.getElementById("edges"), detail=document.getElementById("detail"), search=document.getElementById("search"), filter=document.getElementById("filter"), stats=document.getElementById("stats");
const ns="http://www.w3.org/2000/svg"; const el=(n,a={})=>{const e=document.createElementNS(ns,n); for(const k in a) e.setAttribute(k,a[k]); return e;};
const kinds=[...new Set(GRAPH.nodes.map(n=>n.kind))].sort(); kinds.forEach(k=>{const o=document.createElement("option"); o.value=k; o.textContent=k+" ("+GRAPH.nodes.filter(n=>n.kind===k).length+")"; filter.appendChild(o);});
document.getElementById("legend").innerHTML=kinds.map(k=>`<span><span class="dot" style="background:${COLORS[k]||COLORS.other}"></span>${k}</span>`).join("");
const nodeById={}; GRAPH.nodes.forEach((n,i)=>{nodeById[n.id]=Object.assign(n,{x:0,y:0,vx:0,vy:0,_i:i});});
const edges=GRAPH.edges.map(e=>Object.assign({},e));
let W=1600,H=1100; const view={x:0,y:0,k:1};
function applyView(){viewport.setAttribute("transform",`translate(${view.x},${view.y}) scale(${view.k})`);}
function seed(){const ids=Object.keys(nodeById); ids.forEach((id,i)=>{const n=nodeById[id],a=i*2.399963229728653; n.x=Math.cos(a)*Math.min(W,H)*(0.18+0.27*((i%7)/7)); n.y=Math.sin(a)*Math.min(W,H)*(0.18+0.27*((i%5)/5));});}
function tick(iters=260,alpha=1){const ids=Object.keys(nodeById); const k=Math.sqrt((W*H)/Math.max(1,ids.length))*0.62; for(let it=0;it<iters;it++){const a=alpha*(1-it/iters)+0.02; for(let i=0;i<ids.length;i++){const u=nodeById[ids[i]]; for(let j=i+1;j<ids.length;j++){const v=nodeById[ids[j]]; let dx=u.x-v.x,dy=u.y-v.y,d=Math.hypot(dx,dy)||0.01; const rep=(k*k)/d*0.06; u.vx+=dx/d*rep; u.vy+=dy/d*rep; v.vx-=dx/d*rep; v.vy-=dy/d*rep;} u.vx-=u.x*0.0018; u.vy-=u.y*0.0018;} edges.forEach(e=>{const u=nodeById[e.source],v=nodeById[e.target]; if(!u||!v)return; const dx=v.x-u.x,dy=v.y-u.y,d=Math.hypot(dx,dy)||0.01; const f=(d*d)/k*0.004; u.vx+=dx/d*f; u.vy+=dy/d*f; v.vx-=dx/d*f; v.vy-=dy/d*f;}); ids.forEach(id=>{const n=nodeById[id]; n.x+=n.vx*a; n.y+=n.vy*a; n.vx*=0.72; n.vy*=0.72;});}}
function fit(){const ns=Object.values(nodeById); if(!ns.length)return; const xs=ns.map(n=>n.x),ys=ns.map(n=>n.y); const minx=Math.min(...xs)-100,maxx=Math.max(...xs)+100,miny=Math.min(...ys)-80,maxy=Math.max(...ys)+80; const r=svg.getBoundingClientRect(); view.k=Math.min(r.width/(maxx-minx),r.height/(maxy-miny)); view.x=r.width/2-view.k*(minx+maxx)/2; view.y=r.height/2-view.k*(miny+maxy)/2; applyView();}
function draw(){edgesG.innerHTML=""; nodesG.innerHTML=""; const q=(search.value||"").trim().toLowerCase(),fk=filter.value; const match=n=>{if(fk&&n.kind!==fk)return false; if(!q)return true; return (n.label+" "+(n.value||"")+" "+(n.platform||"")).toLowerCase().includes(q);}; const visible={}; Object.values(nodeById).forEach(n=>{visible[n.id]=match(n);});
edges.forEach(e=>{const u=nodeById[e.source],v=nodeById[e.target]; if(!u||!v)return; if((q||fk)&&!visible[e.source]&&!visible[e.target])return; const l=el("line",{x1:u.x,y1:u.y,x2:v.x,y2:v.y,class:"edge"+(visible[e.source]&&visible[e.target]?"":"")}); edgesG.appendChild(l);});
Object.values(nodeById).forEach(n=>{const g=el("g",{class:"node"+(visible[n.id]?"":" dim")+((detail.dataset.id===n.id)?" sel":""),transform:`translate(${n.x},${n.y})`}); const color=COLORS[n.kind]||COLORS.other; const w=Math.max(76,Math.min(210,n.label.length*7+28)),h=30; g.appendChild(el("rect",{x:-w/2,y:-h/2,width:w,height:h,rx:10,fill:"#101d3b"})); g.appendChild(el("rect",{x:-w/2,y:-h/2,width:5,height:h,rx:3,fill:color})); const t=el("text",{x:2,y:1}); t.textContent=n.label.length>26?n.label.slice(0,25)+"…":n.label; g.appendChild(t); g.addEventListener("pointerdown",ev=>{ev.stopPropagation(); detail.dataset.id=n.id; showDetail(n); draw(); let sx=ev.clientX,sy=ev.clientY,ox=n.x,oy=n.y; const move=e2=>{n.x=ox+(e2.clientX-sx)/view.k; n.y=oy+(e2.clientY-sy)/view.k; draw();}; const up=()=>{window.removeEventListener("pointermove",move);window.removeEventListener("pointerup",up);}; window.addEventListener("pointermove",move);window.addEventListener("pointerup",up);}); nodesG.appendChild(g);});
stats.textContent=`${GRAPH.nodes.length} nodes · ${GRAPH.edges.length} edges${q||fk?" · filtered":""}`;}
function showDetail(n){const rows=[["Type",n.kind],["Label",n.label],...(n.value&&n.value!==n.label?[["Value",n.value]]:[]),...(n.platform?[["Platform",n.platform]]:[]),...(n.url?[["URL",n.url]]:[]),...(n.engine?[["Engine",n.engine]]:[]),...(n.confidence?[["Confidence",n.confidence]]:[]),...(n.source?[["Source",n.source]]:[])]; const rel=edges.filter(e=>e.source===n.id||e.target===n.id); detail.innerHTML=rows.map(r=>`<div class="kv"><b>${r[0]}:</b> ${String(r[1]).replace(/[<>&]/g,c=>({"<":"&lt;",">":"&gt;","&":"&amp;"}[c]))}</div>`).join("")+`<div class="kv"><b>Links:</b> ${rel.length}</div>`+rel.slice(0,24).map(e=>{const o=nodeById[e.source===n.id?e.target:e.source]; return `<div class="kv">— ${e.relation} → ${o?o.label:e.source===n.id?e.target:e.source}</div>`;}).join("");}
let pan=null, moved=false; svg.addEventListener("pointerdown",ev=>{pan={x:ev.clientX,y:ev.clientY,vx:view.x,vy:view.y}; moved=false; svg.classList.add("dragging");});
window.addEventListener("pointermove",ev=>{if(!pan)return; const dx=ev.clientX-pan.x,dy=ev.clientY-pan.y; if(Math.abs(dx)+Math.abs(dy)>3)moved=true; view.x=pan.vx+dx; view.y=pan.vy+dy; applyView();});
window.addEventListener("pointerup",()=>{pan=null; svg.classList.remove("dragging");});
svg.addEventListener("wheel",ev=>{ev.preventDefault(); const r=svg.getBoundingClientRect(),mx=ev.clientX-r.left,my=ev.clientY-r.top; const f=ev.deltaY<0?1.12:0.89; const nk=Math.max(0.15,Math.min(4,view.k*f)); view.x=mx-(mx-view.x)*(nk/view.k); view.y=my-(my-view.y)*(nk/view.k); view.k=nk; applyView();},{passive:false});
search.addEventListener("input",draw); filter.addEventListener("change",draw);
document.getElementById("fit").onclick=fit; document.getElementById("relayout").onclick=()=>{seed(); tick(320,1); draw(); fit();};
seed(); tick(300,1); draw(); requestAnimationFrame(fit); window.addEventListener("resize",fit);
</script>
</body>
</html>
"""


def render_graph_html(graph: dict, *, case_name: str = "") -> str:
    """Return a self-contained HTML document for a ``case.build_graph`` dict."""
    title = f"InsightHub Graph - {case_name}" if case_name else "InsightHub Graph"
    payload = json.dumps(graph, ensure_ascii=False, default=str).replace("</", "<\\/")
    heading = html.escape(title)
    return (_TEMPLATE.replace("__TITLE__", heading)
            .replace("__HEADING__", heading)
            .replace("__GRAPH_JSON__", payload))
