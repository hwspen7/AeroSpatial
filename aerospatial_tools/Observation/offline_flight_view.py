"""Build a network-free 3D review from the recorded global map export."""
import argparse
import json
from pathlib import Path

import numpy as np


def render(folder):
    def read(name):
        return json.loads((folder / (name+'.json')).read_text())
    def points(name):
        lines = (folder / (name+'.ply')).read_text().splitlines()
        xyz = np.array([line.split() for line in lines[lines.index('end_header')+1:]], float)
        if not len(xyz):
            return []
        if xyz.shape[1] != 6 or not np.isfinite(xyz).all():
            raise ValueError('invalid preview data')
        return np.round(xyz, 4).tolist()
    report = read('summary')
    poses = read('cameras')['poses']
    cloud = points('training-cloud')
    transferred = points('legacy-provisional')
    if len(poses) != report['cameras'] or len(cloud) != report['training_points']:
        raise ValueError('preview source count mismatch')
    extra = points('extended-provisional') if (folder/'extended-provisional.ply').exists() else []
    if extra and len(extra) != read('extension')['counts']['extended']:
        raise ValueError('extension count mismatch')
    data = [report, poses, cloud, transferred+extra,
            [[r['a'],r['b']] for r in read('revisits') if r['reason']=='accepted']]
    return HTML.replace('__PAYLOAD__', json.dumps(data,allow_nan=False,separators=(',',':')).replace('<',r'\u003c'))


HTML = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AeroSpatial | Flight reconstruction</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:22px 4%;max-width:1550px;background:#08131d;color:#ecf4fc;font:14px system-ui}
header,.line,.tools,.metrics{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{color:#84e2ce;letter-spacing:.16em;font-size:12px;font-weight:600}em{color:#ffc679;font-style:normal;letter-spacing:.03em}
h1{font-size:clamp(26px,3vw,38px);font-weight:570;letter-spacing:-.035em;margin:20px 0 14px}
main{display:grid;grid-template-columns:minmax(0,1fr) 310px;gap:16px}
article,aside{background:#10202f;border:1px solid #253d50;border-radius:16px;padding:18px;min-width:0}
h2{font-size:17px;font-weight:550;margin:4px 0 13px}
p,small{color:#a4b8ca;line-height:1.55}small{font-size:12px}strong{font-size:24px;display:block;font-weight:580;letter-spacing:-.02em}
b{font-weight:550;font-variant-numeric:tabular-nums}p{margin:10px 0}
.metrics{margin:18px 0 22px;justify-content:flex-start;gap:28px}
button,select{background:#182f42;color:#ebf5ff;border:1px solid #355168;border-radius:8px;padding:8px;font:inherit;font-size:13px;cursor:pointer}
button:hover{background:#26526a}.tools{justify-content:flex-start;gap:6px;margin-bottom:12px}
canvas{display:block;width:100%;touch-action:none;cursor:grab;border-radius:9px}
#map{height:clamp(330px,49vh,670px);background:#07121c}
#strip{height:44px;background:#0a1824;cursor:crosshair}
#frame{accent-color:#5ee0c4;width:100%;margin:7px 0}
.legend{display:flex;gap:12px;font-size:12px;flex-wrap:wrap;margin:12px 0}
label{cursor:pointer}input{accent-color:#5ee0c4;vertical-align:middle}
hr{border:none;border-top:1px solid #284156;margin:18px 0}
aside .line{font-size:13px;margin-top:10px}.meter{height:5px;border-radius:5px;background:#253d50;margin:7px 0;overflow:hidden}
.meter div{height:100%;background:#5de1bf}.amber{color:#ffbd71}.teal{color:#5de1bf}
@media(max-width:860px){main{display:block}aside{margin-top:14px}body{padding:14px}.metrics{gap:15px}article{padding:12px}}
</style>
<header><span>AEROSPATIAL &nbsp; / &nbsp; FIELD REPLAY</span><em>Research candidate · Unverified scale</em></header>
<h1>Flight reconstruction</h1>
<div id="metrics" class="metrics"></div>
<main><article>
<div class="tools"><select id="layer" aria-label="Point layer"><option value="0">New visual landmarks</option><option value="1">Original IDs · extended in gold</option><option value="2">Camera paths only</option></select>
<button id="plan">Top view</button><button id="persp">Oblique</button><button id="fit">Fit cloud</button><button id="reset">Reset</button></div>
<canvas id="map"></canvas>
<div class="legend"><label class="teal"><input id="path" type="checkbox" checked> Optimized path</label>
<label style="color:#92b8ff"><input id="base" type="checkbox" checked> DJI position</label>
<label style="color:#eaa6ff"><input id="links" type="checkbox" checked> Revisit edges</label>
<span class="amber">● Weak 3D support</span></div>
<div class="line"><b id="selected"></b><small id="support"></small></div>
<input type="range" id="frame" min="0" value="0" aria-label="Keyframe">
<canvas id="strip"></canvas>
<div class="line" style="margin-top:9px"><button id="play">Play path</button><small>Drag to rotate · Shift + drag to pan · Scroll to zoom</small></div>
</article>
<aside><h2>Geometry checks</h2><div id="audit"></div><hr>
<h2>Position agreement</h2><div id="position"></div>
<p>These comparisons use withheld DJI positions from the same recording. They cannot establish accuracy against an external reference.</p>
<hr><h2>Camera model</h2><div id="lens"></div>
<p>Focal length and radial distortion were fitted to the video. Exposure timing and lens calibration have no independent verification.</p>
</aside></main>
<p>One provisional coordinate system is shown for inspection. The orange intervals have fewer than 25 shared published landmarks. Connecting path segments show ordered estimates and do not certify continuous visual tracking. Gold points required longer tracks. The two landmark layers are alternatives and can overlap.</p>
<script>
const [s,c,visual,old,loops]=__PAYLOAD__;
const $=id=>document.getElementById(id),fmt=v=>v.toLocaleString('en-US'),canvas=$('map'),slider=$('frame');
slider.max=c.length-1;
for(const [k,v] of [['Keyframes',c.length],['New landmarks',visual.length],['Original IDs · provisional',old.length],['Checked image links',loops.length],['Weak transitions',s.weak_boundaries]]){
 $('metrics').innerHTML+='<div><small>'+k+'</small><strong>'+fmt(v)+'</strong></div>';
}
function stat(id,k,v,cls=''){ $(id).innerHTML+='<div class="line"><span>'+k+'</span><b class="'+cls+'">'+v+'</b></div>' }
function meter(k,v,total){stat('audit',k,v+' / '+total);$('audit').innerHTML+='<div class="meter"><div style="width:'+100*v/total+'%"></div></div>'}
meter('Fixed three-view checks',s.fixed.passed,s.fixed.tested);meter('Adaptive checks',s.adaptive.passed,s.adaptive.possible);
stat('audit','Local 95th percentile',s.fixed.heldout.p95?.toFixed(2)+' px','teal');
stat('audit','Long-track 95th percentile',s.long_tracks.interior.p95?.toFixed(2)+' px','amber');
stat('audit','Limit','2.00 px');stat('audit','Visual connectivity',s.global_relative_connectivity?'Passed':'Open','amber');
stat('position','Horizontal 95th percentile',s.position_holdout.horizontal_p95_m.toFixed(3)+' m');
stat('position','Vertical 95th percentile',s.position_holdout.vertical_p95_m.toFixed(3)+' m');
stat('lens','Estimated focal length',s.lens.focal_px.toFixed(1)+' px');
stat('lens','Radial k1 / k2',s.lens.k1.toFixed(4)+' / '+s.lens.k2.toFixed(4));
let yaw=0,pitch=.48,zoom=.46,pan=[0,0],drag=null,timer=null;
const low=[0,1,2].map(i=>Math.min(...c.map(p=>p.center[i]))),high=[0,1,2].map(i=>Math.max(...c.map(p=>p.center[i])));
const origin=low.map((a,i)=>(a+high[i])/2),span=Math.max(...high.map((v,i)=>v-low[i]),1);
const layers=[visual,old,[]].map((cloud,k)=>cloud.map(([x,y,z,r,g,b])=>[x,y,z,k?(r>200?'#f4b755':'#6ccbc8'):'rgb('+[r,g,b].map(n=>Math.min(255,45+1.2*n)).join(',')+')']));
function context(el){
 const w=el.clientWidth,h=el.clientHeight,d=Math.min(2,window.devicePixelRatio||1);
 el.width=w*d;el.height=h*d;const ctx=el.getContext('2d');ctx.scale(d,d);return [ctx,w,h];
}
function draw(){
 const [g,w,h]=context(canvas),cos=Math.cos(yaw),sin=Math.sin(yaw),a=Math.cos(pitch),b=Math.sin(pitch);
 const scale=.78*Math.min(w,h)*zoom/span;
 function pt([X,Y,Z]){const x=X-origin[0],y=Y-origin[1],z=Z-origin[2];return [w/2+pan[0]+scale*(x*cos-y*sin),h/2+pan[1]-scale*(a*(x*sin+y*cos)+b*z)]}
 function line(x,y,col,l=1){g.strokeStyle=col;g.lineWidth=l;g.beginPath();g.moveTo(...pt(x));g.lineTo(...pt(y));g.stroke()}
 for(let k=-40;k<=40;k+=5){line([k,-40,0],[k,40,0],'#142837');line([-40,k,0],[40,k,0],'#142837')}
 g.globalAlpha=.8;let visible=0;const cloud=layers[+$('layer').value];
 for(const p of cloud){const [x,y]=pt(p);if(x<0||x>w||y<0||y>h)continue;visible++;g.fillStyle=p[3];g.fillRect(x,y,2,2)}
 g.globalAlpha=1;
 if($('links').checked)for(const [i,j] of loops)line(c[i].center,c[j].center,'#eaa6ff',2.3);
 if($('base').checked)for(let i=1;i<c.length;i++)line(c[i-1].dji,c[i].dji,'#92b8ff',1.5);
 if($('path').checked)for(let i=1;i<c.length;i++)line(c[i-1].center,c[i].center,c[i-1].adjacent_points<25?'#ff9e4d':'#5de1bf',2.3);
 const idx=+slider.value,p=c[idx],o=p.center,forward=p.rotation_world_to_camera[2];
 line(o,o.map((v,j)=>v+2*forward[j]),'#fff',2.3);
 g.beginPath();g.arc(...pt(o),5,0,Math.PI*2);g.fillStyle='#fff';g.fill();
 g.font='12px system-ui';g.fillStyle='#acc9de';g.fillText('Grid 5 m · DJI scale estimate',14,h-14);if(cloud.length)g.fillText(fmt(visible)+' / '+fmt(cloud.length)+' points in view',14,22);
 $('selected').textContent='Frame '+p.frame+'  /  '+p.pts_s.toFixed(2)+' s';
 $('support').textContent=p.points+' landmarks · '+(p.used_position?'Position prior':'Withheld position');
 const [t,W,H]=context($('strip')),peak=Math.max(...c.map(x=>x.points),1);
 for(let i=0;i<c.length;i++){const n=c[i],z=n.points*H/peak;t.fillStyle=n.adjacent_points!==null&&n.adjacent_points<25?'#ff9e4d':'#41b69d';t.fillRect(i*W/c.length,H-z,W/c.length+1,z||1)}
 t.fillStyle='white';t.fillRect(idx*W/c.length,0,2,H)
}
canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{if(!drag)return;const x=e.clientX-drag[0],y=e.clientY-drag[1];if(e.shiftKey){pan[0]+=x;pan[1]+=y}else{yaw+=.008*x;pitch=Math.min(1.56,Math.max(-1.56,pitch+.008*y))}drag=[e.clientX,e.clientY];draw()};
canvas.onlostpointercapture=()=>{drag=null};
canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.02,Math.min(40,zoom*Math.exp(-e.deltaY*.001)));draw()};
$('reset').onclick=()=>{yaw=0;pitch=.48;zoom=.46;pan=[0,0];draw()};
$('plan').onclick=()=>{yaw=0;pitch=0;draw()};$('persp').onclick=()=>{pitch=1.04;yaw=-.35;draw()};
$('fit').onclick=()=>{let r=span/2;for(const p of layers[+$('layer').value])r=Math.max(r,Math.hypot(...origin.map((x,i)=>x-p[i])));zoom=span/(2*r);pan=[0,0];draw()};
$('strip').onclick=e=>{slider.value=Math.floor(e.offsetX*c.length/$('strip').clientWidth);draw()};
$('play').onclick=()=>{if(timer){clearInterval(timer);timer=null;$('play').textContent='Play path'}else{$('play').textContent='Pause';timer=setInterval(()=>{slider.value=(+slider.value+1)%c.length;draw()},100)}};
for(const id of ['frame','base','path','links','layer'])$(id).oninput=draw;
window.onresize=draw;draw();
</script></html>"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    content = render(args.folder)
    with (args.folder/'AeroSpatial-flight.html').open('x',encoding='utf-8') as f:
        f.write(content)
