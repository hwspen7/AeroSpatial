"""Offline canvas preview. No network access, geotags, or video frames."""
import json
import numpy as np


def render(summary, graph, placement):
    def cloud(points):
        return np.round(np.asarray(points), 5).tolist()
    positioned = [[c["source_component"], cloud(c["points"])]
                  for c in placement["common_coordinate_hypotheses"]]
    local = [[i, cloud(c["points"])] for i, c in enumerate(graph["components"])]
    data = json.dumps([summary, positioned, local], allow_nan=False).replace("<", r"\u003c")
    return _HTML.replace("__DATA__", data)


_HTML = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AeroSpatial • Recorded map review</title>
<style>
*{box-sizing:border-box}body{background:#0b131c;color:#eaf2f7;font:15px system-ui;margin:0 auto;padding:26px;max-width:1240px}
h1{font-size:30px;margin:9px 0}h2{font-size:17px}header,section,.row{display:flex;gap:18px;align-items:center;justify-content:space-between}
small,p{color:#a4b9ca;line-height:1.5}header small{letter-spacing:2px;color:#73dbca}strong{font-size:25px;display:block;font-weight:550}
section{margin:20px 0;flex-wrap:wrap}main{display:grid;grid-template-columns:2.3fr 1fr;gap:18px}
article{background:#111f2d;padding:18px;border-radius:12px;border:1px solid #274054}
canvas{width:100%;height:450px;touch-action:none;cursor:grab;display:block;background:#09141e;border-radius:8px;margin:14px 0}
select,button{background:#183044;border:1px solid #395367;color:#e6f1fa;border-radius:6px;padding:9px;max-width:80%}
.bar{height:6px;margin:7px 0 15px;background:#243d50;border-radius:4px}.bar div{height:100%;border-radius:4px;background:#65bdb3}
.row{font-size:13px;gap:6px}b{font-variant-numeric:tabular-nums}aside{color:#ffd490;font-size:13px}
@media(max-width:780px){main{display:block}article{margin-bottom:15px}body{padding:12px}canvas{height:340px}}
</style>
<header><small>AEROSPATIAL &nbsp; / &nbsp; RECORDED FLIGHT</small><aside>Research preview • Scale unverified</aside></header>
<h1>Map connectivity</h1><section id="metrics"></section>
<main><article><div class="row"><select aria-label="Map component" id="which"></select><button id="reset">Reset view</button></div>
<canvas id="map"></canvas><div class="row"><b id="detail"></b><small>Drag to rotate · Scroll to zoom</small></div>
<p id="note"></p></article>
<article><h2>Bridge checks</h2><div id="breakdown"></div><p>Passing links include auxiliary nodes. Only links joining previously separate published groups reduce the map count.</p>
<h2>Rejected candidates</h2><div id="reasons"></div></article></main>
<p>Only groups passing the separate DJI placement check appear together. All other clouds are displayed individually in local units. No independent position reference was used.</p>
<script>
const [s,placed,local]=__DATA__;
const el=id=>document.getElementById(id),fmt=n=>n.toLocaleString('en-US');
for(const [name,value] of [['Components',s.before+' → '+s.after],['Landmarks',fmt(s.points)],['Passed bridges',s.passed+' / '+s.tested],['Provisional points',fmt(s.provisional_points)]]){
 el('metrics').innerHTML+='<div><small>'+name+'</small><strong>'+value+'</strong></div>';
}
function bar(id,label,n,total,denom){
 el(id).innerHTML+='<div class="row"><span>'+label+'</span><b>'+n+(denom?' / '+total:'')+'</b></div><div class="bar"><div style="width:'+100*n/total+'%"></div></div>';
}
for(const [key,label] of [['original_intervals','Original intervals'],['common_frame','Shared frame'],['alternate_sampling','Alternate sampling']]){
 const x=s.breakdown[key];bar('breakdown',label,x.passed,x.tested,true);
}
const labels={'insufficient-complete-tracks':'Incomplete tracks','insufficient-joint-triangulation':'Local triangulation','insufficient-training-consensus':'Training fit','cross-projection-heldout-rejection':'Held-out projection','insufficient-spatial-support':'Image coverage'};
for(const [k,n] of Object.entries(s.reasons).sort((a,b)=>b[1]-a[1])){
 if(k!=='checked-joint-track') bar('reasons',labels[k]||k,n,s.tested-s.passed,false);
}
const select=el('which'),canvas=el('map'),ctx=canvas.getContext('2d');
if(placed.length)select.add(new Option('DJI placement · provisional','all'));
for(const [i,v] of local.slice().sort((a,b)=>b[1].length-a[1].length))select.add(new Option('Local group '+i+' · '+fmt(v.length)+' points',i));
const palette=['#61ddca','#ffb27d','#7daeff','#eb9dda','#e0dc76','#9dd8ff'];
let yaw,pitch,zoom,points,drag;
function reset(){
 const common=select.value==='all',groups=common?placed:[local[Number(select.value)]];
 const raw=groups.flatMap((g,j)=>g[1].map(p=>[...p,palette[j%palette.length]]));
 const center=[0,1,2].map(i=>raw.reduce((sum,p)=>sum+p[i],0)/raw.length);
 const radius=raw.reduce((r,p)=>Math.max(r,Math.hypot(...center.map((c,i)=>p[i]-c))),1e-9);
 points=raw.map(p=>[...center.map((c,i)=>(p[i]-c)/radius),p[3]]);
 yaw=.1;pitch=common?-.55:1.15;zoom=1;
 el('detail').textContent=fmt(points.length)+' points · '+groups.length+' group'+(groups.length===1?'':'s');
 el('note').textContent=common?'Each color identifies one provisional group. The positions depend on DJI telemetry.':'Local camera coordinates. This view does not imply a shared origin or metric scale.';
 draw();
}
function draw(){
 const w=canvas.clientWidth,h=canvas.clientHeight,dpr=window.devicePixelRatio||1;
 canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);
 const c=Math.cos(yaw),s=Math.sin(yaw),u=Math.cos(pitch),v=Math.sin(pitch),m=.47*Math.min(w,h)*zoom;
 ctx.globalAlpha=.78;
 for(const [x,y,z,col] of points){
 ctx.fillStyle=col;ctx.fillRect(w/2+m*(c*x-s*y),h/2-m*(u*(s*x+c*y)-v*z),2,2);}
}
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.008;pitch+=(e.clientY-drag[1])*.008;drag=[e.clientX,e.clientY];draw()};
canvas.onlostpointercapture=()=>{drag=null};
canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.25,Math.min(25,zoom*Math.exp(-e.deltaY*.001)));draw()};
select.onchange=el('reset').onclick=reset;window.onresize=draw;reset();
</script></html>"""
