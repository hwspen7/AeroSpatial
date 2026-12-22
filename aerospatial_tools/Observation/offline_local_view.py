"""Standalone viewer for independent, arbitrary-unit camera components."""
import json


def render(components):
    payload = json.dumps(components, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
    return HTML.replace('__COMPONENTS__', payload)


HTML = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AeroSpatial | Video reconstruction</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:24px;max-width:1250px;background:#08131d;color:#ecf4fc;font:15px system-ui}header{display:flex;gap:12px;align-items:baseline;justify-content:space-between;flex-wrap:wrap}h1{font-size:25px;font-weight:560}p{color:#a4b8ca}button,select{background:#183044;color:#ecf4fc;border:1px solid #395367;border-radius:6px;padding:9px;font:inherit}canvas{width:100%;height:70vh;min-height:300px;display:block;touch-action:none;cursor:grab;background:#07121c;border:1px solid #253d50;border-radius:9px;margin:12px 0}small{color:#a4b8ca}
</style><header><h1>AeroSpatial / Video reconstruction</h1><small>Independent components · arbitrary units</small></header>
<label for="part">Component</label> <select id="part"></select> <button id="reset">Fit view</button>
<canvas id="view" aria-label="Local point cloud with camera trajectory"></canvas>
<div id="detail"></div><p>Drag to rotate · Scroll to zoom. Components do not share a verified origin or scale.</p>
<script>
const groups=__COMPONENTS__, el=id=>document.getElementById(id), select=el('part'), canvas=el('view'), ctx=canvas.getContext('2d');
for(const g of groups)select.add(new Option(g.label+' · '+g.points.length+' points',g.id));
let points=[],path=[],yaw=0,pitch=0,zoom=1,drag=null;
function fit(){const g=groups.find(v=>v.id===select.value);if(!g)return;
 const all=g.points.concat(g.path), lo=[Infinity,Infinity,Infinity], hi=[-Infinity,-Infinity,-Infinity];
 for(const xyz of all)for(let i=0;i<3;i++){lo[i]=Math.min(lo[i],xyz[i]);hi[i]=Math.max(hi[i],xyz[i]);}
 const center=lo.map((v,i)=>(v+hi[i])/2), span=Math.max(1e-9,...lo.map((v,i)=>hi[i]-v));
 const norm=p=>p.map((v,i)=>(v-center[i])/span);points=g.points.map(norm);path=g.path.map(norm);
 yaw=.4;pitch=.95;zoom=1;el('detail').textContent=g.points.length+' landmarks · '+g.path.length+' camera poses';draw();}
function draw(){const w=canvas.clientWidth,h=canvas.clientHeight,dpr=window.devicePixelRatio||1;
 canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);const c=Math.cos(yaw),s=Math.sin(yaw),u=Math.cos(pitch),v=Math.sin(pitch),m=.83*Math.min(w,h)*zoom;
 const screen=([x,y,z])=>[w/2+m*(c*x-s*z),h/2+m*(u*y+v*(s*x+c*z))];
 ctx.fillStyle='#75bbc6';for(const p of points){const [x,y]=screen(p);ctx.fillRect(x,y,2,2);}
 ctx.strokeStyle='#ff996d';ctx.lineWidth=2;ctx.beginPath();path.forEach((p,i)=>{const [x,y]=screen(p);if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y);});ctx.stroke();
 ctx.fillStyle='#ff996d';for(const p of path){const [x,y]=screen(p);ctx.fillRect(x-2,y-2,4,4);}}
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
canvas.onpointermove=e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.008;pitch+=(e.clientY-drag[1])*.008;drag=[e.clientX,e.clientY];draw();};
canvas.onlostpointercapture=()=>drag=null;canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.25,Math.min(25,zoom*Math.exp(-e.deltaY*.001)));draw();};
select.onchange=el('reset').onclick=fit;window.onresize=draw;fit();
</script></html>'''
