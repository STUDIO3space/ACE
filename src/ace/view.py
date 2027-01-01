# Copyright (c) 2026 Jamie Moshe Straz, AIA. License: ACE LICENSE, source available (see LICENSE).
"""ace view: ONE html file. Open it from disk, no server, no internet, no outside script.
Two sides: yours (left) and the reference (right). Drag to turn, wheel or pinch to zoom, tap a part to zoom both
sides to it. Parts whose number differs by more than the error are highlighted on both sides.
The reference side shows meshes_reference.json if you have a mesh atlas; otherwise your own parts at the
reference size (cord only so far) and the rest the standard solid light grey. It says so on the page.
"""
import html, json, math, os
import numpy as np
from . import NOTICE

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ACE: Anatomical Comparison Environment</title>
<style>
body{margin:0;font:15px/1.4 system-ui,sans-serif;background:#10141a;color:#e8ecf1}
header{padding:10px 14px;background:#1a212b;border-bottom:1px solid #2c3644}
h1{font-size:17px;margin:0}.note{color:#f3c969;font-size:13px;margin-top:3px}
#wrap{display:flex;flex-wrap:wrap}
.side{flex:1 1 360px;min-width:300px;position:relative}
.side h2{font-size:14px;margin:6px 10px;color:#9fb3c8}
canvas{width:100%;height:56vh;min-height:300px;background:#0b0e13;touch-action:none;display:block}
#info{padding:8px 14px}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid #2c3644;padding:4px 6px;text-align:left}
.hi{color:#ff8f6b}.ok{color:#8bd48b}
#parts{display:flex;flex-wrap:wrap;gap:4px;padding:6px 14px}
#parts button{background:#222c39;color:#e8ecf1;border:1px solid #34425a;border-radius:12px;padding:3px 9px;font-size:12px}
#parts button.on{background:#3b6ea5}
.legend span{display:inline-block;margin-right:12px;font-size:12px}
</style></head><body>
<header><h1>ACE, Anatomical Comparison Environment <small id="ver"></small></h1>
<div class="note">__NOTICE__</div></header>
<div id="wrap">
<div class="side"><h2>Yours</h2><canvas id="c0"></canvas></div>
<div class="side"><h2 id="rt">Reference</h2><canvas id="c1"></canvas></div></div>
<div class="legend" style="padding:4px 14px"><span>full colour = clear</span><span>washed = less sure</span><span>pale grey-blue = guess</span>
<span style="color:#ff8f6b">orange = differs by more than the error</span><span>drag: turn &nbsp; wheel / pinch: zoom &nbsp; tap a part: zoom both sides</span><button id="reset">show all</button></div>
<div id="parts"></div><div id="info"></div><footer style="padding:10px 14px;color:#7f8ea3;font-size:12px">© 2026 Jamie Moshe Straz, AIA, Studio 3. ACE, Anatomical Comparison Environment. For learning and for talking with your doctor; not a medical device.</footer>
<script>
const D=__DATA__;
document.getElementById('ver').textContent='v'+D.version;
const COL={bone:[220,210,185],disc:[120,170,220],nerve:[240,215,90],muscle:[200,95,95],other:[170,170,180]};
const MIX={'clear':0,'less sure':.35,'guess':.7};   // sureness = how far the solid colour is washed toward grey; never see-through
const side=[{parts:D.parts},{parts:D.ref_parts,ref:true}];
document.getElementById('rt').textContent=D.ref_title;
let all=[];D.parts.forEach(p=>p.verts.forEach(v=>all.push(v)));
function bbox(vs){let a=[1e9,1e9,1e9],b=[-1e9,-1e9,-1e9];vs.forEach(v=>{for(let i=0;i<3;i++){a[i]=Math.min(a[i],v[i]);b[i]=Math.max(b[i],v[i]);}});return[a,b]}
const BB=bbox(all),CEN=BB[0].map((x,i)=>(x+BB[1][i])/2),SPAN=Math.max(...BB[1].map((x,i)=>x-BB[0][i]))||1;
const cam={yaw:0.6,pitch:0.15,zoom:1,cx:CEN[0],cy:CEN[1],cz:CEN[2],sel:null};
D.parts.concat(D.ref_parts).forEach(p=>{const b=bbox(p.verts);p.c=b[0].map((x,i)=>(x+b[1][i])/2);p.r=Math.max(...b[1].map((x,i)=>x-b[0][i]))/2||1;});
const hl=new Set(D.highlight);
let drag=false;
function proj(v,w,h){let x=v[0]-cam.cx,y=v[1]-cam.cy,z=v[2]-cam.cz;
 const cy=Math.cos(cam.yaw),sy=Math.sin(cam.yaw),cp=Math.cos(cam.pitch),sp=Math.sin(cam.pitch);
 let x1=x*cy+y*sy,y1=-x*sy+y*cy;let y2=y1*cp+z*sp,z2=-y1*sp+z*cp;
 const s=Math.min(w,h)/SPAN*0.9*cam.zoom;return[w/2+x1*s,h/2-z2*s,y2];}
function draw(ci){const cv=document.getElementById('c'+ci),r=cv.getBoundingClientRect(),dpr=window.devicePixelRatio||1;
 if(cv.width!==Math.round(r.width*dpr)){cv.width=Math.round(r.width*dpr);cv.height=Math.round(r.height*dpr);}
 const g=cv.getContext('2d');g.setTransform(dpr,0,0,dpr,0,0);const w=r.width,h=r.height;g.clearRect(0,0,w,h);
 const tris=[];const stride=drag?3:1;
 side[ci].parts.forEach((p,pi)=>{const P=p.verts.map(v=>proj(v,w,h));const c=COL[p.grey?'other':p.group]||COL.other;
  const hi=hl.has(p.name),sel=cam.sel===p.name;const f=p.faces;
  for(let i=0;i<f.length;i+=stride){const a=P[f[i][0]],b=P[f[i][1]],d=P[f[i][2]];tris.push([a,b,d,(a[2]+b[2]+d[2])/3,pi,i,hi,sel,c]);}});
 tris.sort((u,v)=>u[3]-v[3]);
 tris.forEach(t=>{const p=side[ci].parts[t[4]];const e=(t[1][0]-t[0][0])*(t[2][1]-t[0][1])-(t[1][1]-t[0][1])*(t[2][0]-t[0][0]);
  const shade=0.55+0.45*Math.min(1,Math.abs(e)/Math.max(1,0.0)+0.3*Math.sign(e));const k=Math.max(.35,Math.min(1,.5+.5*(e>0?1:.6)));
  let c=t[8];const m=MIX[p.sure]||0;c=c.map(x=>x*(1-m)+190*m);if(t[6])c=[255,143,107];if(p.grey)c=[200,202,208];
  const dim=cam.sel&&!t[7]?0.55:1;c=c.map(x=>x*dim+20*(1-dim));
  g.globalAlpha=1;g.fillStyle='rgb('+Math.round(c[0]*k)+','+Math.round(c[1]*k)+','+Math.round(c[2]*k)+')';
  g.beginPath();g.moveTo(t[0][0],t[0][1]);g.lineTo(t[1][0],t[1][1]);g.lineTo(t[2][0],t[2][1]);g.closePath();g.fill();g.strokeStyle=g.fillStyle;g.lineWidth=.6;g.stroke();});   // same colour as the face: closes seams, draws no lines
 g.globalAlpha=1;cv._tris=tris;}
function redraw(){draw(0);draw(1);}
function pick(ci,x,y){const tris=document.getElementById('c'+ci)._tris||[];
 for(let i=tris.length-1;i>=0;i--){const t=tris[i],a=t[0],b=t[1],c=t[2];
  const d=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1]);if(!d)continue;
  const l1=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/d,l2=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/d;
  if(l1>=0&&l2>=0&&1-l1-l2>=0)return side[ci].parts[t[4]].name;}return null;}
function focus(name){cam.sel=name;const p=D.parts.find(q=>q.name===name);if(p){cam.cx=p.c[0];cam.cy=p.c[1];cam.cz=p.c[2];cam.zoom=Math.min(12,SPAN/(p.r*2.6));}
 document.querySelectorAll('#parts button').forEach(b=>b.classList.toggle('on',b.dataset.n===name));info(name);redraw();}
function showAll(){cam.sel=null;cam.cx=CEN[0];cam.cy=CEN[1];cam.cz=CEN[2];cam.zoom=1;document.querySelectorAll('#parts button').forEach(b=>b.classList.remove('on'));info(null);redraw();}
document.getElementById('reset').onclick=showAll;
[0,1].forEach(ci=>{const cv=document.getElementById('c'+ci);let pts={},moved=0,last=null,pd=0;
 cv.addEventListener('pointerdown',e=>{cv.setPointerCapture(e.pointerId);pts[e.pointerId]=[e.clientX,e.clientY];moved=0;last=[e.clientX,e.clientY];drag=true;});
 cv.addEventListener('pointermove',e=>{if(!(e.pointerId in pts))return;const ids=Object.keys(pts);pts[e.pointerId]=[e.clientX,e.clientY];
  if(ids.length>=2){const a=pts[ids[0]],b=pts[ids[1]],dd=Math.hypot(a[0]-b[0],a[1]-b[1]);if(pd)cam.zoom=Math.max(.3,Math.min(30,cam.zoom*dd/pd));pd=dd;moved=9;}
  else{const dx=e.clientX-last[0],dy=e.clientY-last[1];moved+=Math.abs(dx)+Math.abs(dy);cam.yaw+=dx*.01;cam.pitch=Math.max(-1.5,Math.min(1.5,cam.pitch+dy*.01));last=[e.clientX,e.clientY];}
  redraw();});
 const up=e=>{if(!(e.pointerId in pts))return;delete pts[e.pointerId];pd=0;drag=false;
  if(moved<6){const r=cv.getBoundingClientRect(),n=pick(ci,e.clientX-r.left,e.clientY-r.top);if(n)focus(n);}redraw();};
 cv.addEventListener('pointerup',up);cv.addEventListener('pointercancel',up);
 cv.addEventListener('wheel',e=>{e.preventDefault();cam.zoom=Math.max(.3,Math.min(30,cam.zoom*(e.deltaY<0?1.15:.87)));redraw();},{passive:false});});
const pbox=document.getElementById('parts');
D.parts.map(p=>p.name).sort().forEach(n=>{const b=document.createElement('button');b.textContent=n.replace(/_/g,' ');b.dataset.n=n;b.onclick=()=>focus(n);pbox.appendChild(b);});
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function info(name){const I=document.getElementById('info');let h='';
 if(name){const g=D.glossary[name];if(g)h+='<div style="background:#18202b;padding:8px 12px;border-radius:8px"><b>'+esc(g.title)+'</b> <small>('+esc(g.system)+')</small><br>'+esc(g.what_it_is)+' '+esc(g.what_it_does)+'<br><small>Connects to: '+g.connects_to.map(esc).join(', ')+'. '+(g.checked?'Checked against ':'Not yet checked against a source: ')+esc(g.source)+'. Learning only, not a diagnosis.</small></div>';const p=D.parts.find(q=>q.name===name);h+='<p><b>'+esc(name)+'</b>: '+p.sure+' ('+esc(p.sure_why)+'), found by '+esc(p.tool)+'</p>';if(p.source)h+='<p><small>Where it came from: study '+esc(p.source.study)+' ('+esc(p.source.series)+', '+esc(p.source.scan_type)+'), voxels '+p.source.voxel_range.map(r=>r.join('-')).join(' / ')+', tool '+esc(p.source.tool)+' '+esc(p.source.tool_version)+', scale '+esc(p.source.scale)+'.</small></p>';}
 h+='<table><tr><th>number</th><th>yours</th><th>reference</th><th>difference</th><th>error</th><th></th></tr>';
 D.compare.rows.filter(r=>!name||r.measure.indexOf(name)>=0||(name==='spinal_cord'&&r.measure.indexOf('cord_area')===0)).forEach(r=>{
  h+='<tr><td>'+esc(r.measure)+'</td><td>'+r.yours+' '+r.unit+'</td><td>'+r.reference+' (n='+r.reference_n+', '+esc(r.source)+')</td><td class="'+(r.above_error?'hi':'ok')+'">'+(r.above_error?r.difference:'within error')+'</td><td>±'+r.error+'</td><td>'+esc(r.says)+'</td></tr>';});
 h+='</table><p>'+D.compare.n_above_error+' differ by more than the error, '+D.compare.n_within_error+' within error, '+D.measure_count+' numbers measured. '+esc(D.compare.note)+'</p>';
 if(!name&&D.sides.rows.length){h+='<h3>Left against right (mirror-corrected)</h3><table><tr><th>part</th><th>corrected left/right</th><th>error</th><th>mirror test: scan, mirrored scan, tool bias</th></tr>'+D.sides.rows.map(r=>'<tr><td>'+esc(r.measure)+'</td><td class="'+(r.above_error?'hi':'ok')+'">'+r.corrected_ratio+(r.above_error?'':' (equal within error)')+'</td><td>±'+r.error+'</td><td>'+r.mirror_test.scan_left_over_right+', '+r.mirror_test.mirrored_scan_left_over_right+', ×'+r.mirror_test.tool_bias_factor+'</td></tr>').join('')+'</table><p><small>The mirror test turns the scan left for right and measures again. Whatever stays "smaller on the left" is the tool, not you.</small></p>';}
 if(!name&&D.sides.needs_mirror){h+='<p>'+esc(D.sides.note)+'</p>';}
 if(!name&&D.change){const c=D.change;h+='<h3>Over time: '+esc(c.before.scan_type)+' '+esc(c.before.scan_date||'')+' ('+esc(c.before.position)+') to '+esc(c.after.scan_type)+' '+esc(c.after.scan_date||'')+' ('+esc(c.after.position)+')</h3><p>'+c.n_changed+' changed by more than both errors, '+(c.n_compared-c.n_changed)+' no change beyond error, '+c.not_compared.length+' not compared.</p><table><tr><th>number</th><th>before</th><th>after</th><th>change</th><th>errors</th></tr>'+c.rows.filter(r=>r.above_error).map(r=>'<tr><td>'+esc(r.measure)+'</td><td>'+r.before+'</td><td>'+r.after+'</td><td class="hi">'+r.change+' '+esc(r.unit)+'</td><td>±'+r.error_before+', ±'+r.error_after+'</td></tr>').join('')+'</table>'+(c.not_compared.length?'<p><small>Not compared: '+c.not_compared.slice(0,6).map(x=>esc(x.measure)+' ('+esc(x.why)+')').join('; ')+'</small></p>':'');}
 h+='<p>Parts: '+D.sure.clear+' clear, '+D.sure['less sure']+' less sure, '+D.sure.guess+' guess. Tools used: '+esc(D.tools.join(', '))+'.</p>';
 h+='<p>References used: '+D.refs.map(r=>esc(r.title)+' ('+esc(r.license)+')').join('; ')+'</p>';I.innerHTML=h;}
info(null);addEventListener('resize',redraw);redraw();
</script></body></html>"""


def _scaled_reference(parts, comp):
    """Reference side when there is no mesh atlas: parts at the reference size where a reference number exists
    (cord: cross-section scaled by sqrt(reference/yours) around its centre line), the rest grey."""
    ref = []
    ratio = {}
    for r in comp.get("rows", []):
        if r["measure"].startswith("cord_area") and r["yours"] > 0:
            ratio["spinal_cord"] = math.sqrt(max(r["reference"], 1e-6) / r["yours"])
    for p in parts:
        q = dict(p)
        if p["name"] in ratio:
            v = np.array(p["verts"], float)
            c = v.mean(0)
            k = ratio[p["name"]]
            v[:, 0] = c[0] + (v[:, 0] - c[0]) * k          # left-right and front-back only; length stays
            v[:, 1] = c[1] + (v[:, 1] - c[1]) * k
            q["verts"] = np.round(v, 1).tolist()
            q["grey"] = False
        else:
            q["grey"] = True
        ref.append(q)
    return ref


def build_page(study, out_path=None):
    from . import __version__
    meshes = study.load("meshes.json")
    if not meshes:
        raise SystemExit("No outlines yet, so there is nothing to put on the body. Run a tracing tool first: ace segment, then ace model (see docs/PLUGINS.md).")
    comp = study.load("compare.json", {"rows": [], "n_above_error": 0, "n_within_error": 0, "note": ""})
    meas = study.load("measures.json", {"measures": {}})["measures"]
    normal = study.load("normal.json", {"references": []})
    parts = meshes["parts"]
    refmesh = study.load("meshes_reference.json")
    if refmesh:
        ref_parts, title = refmesh["parts"], "Reference (mesh atlas)"
    else:
        ref_parts = _scaled_reference(parts, comp)
        title = "Reference size (your own parts at the reference number; light grey = no reference number yet)"
    names = {p["name"] for p in parts}
    hi = set()
    for r in comp["rows"]:
        if r["above_error"]:
            m = r["measure"]
            if m.startswith("cord_area"):
                hi.add("spinal_cord")
            for pfx in ("height_", "volume_"):
                if m.startswith(pfx):
                    hi.add(m[len(pfx):])
    sure = {"clear": 0, "less sure": 0, "guess": 0}
    for p in parts:
        sure[p["sure"]] += 1
    gloss = {}
    gp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "parts.json")
    if os.path.isfile(gp):
        allg = {e["name"]: e for e in json.load(open(gp, encoding="utf-8"))}
        for p in parts:
            e = allg.get(p["name"]) or allg.get("muscle group" if p["group"] == "muscle" else "")
            if e:
                gloss[p["name"]] = {k: e[k] for k in ("title", "what_it_is", "what_it_does", "connects_to", "system", "checked")}
                gloss[p["name"]]["source"] = (e["sources"][0]["title"] + ", " + e["sources"][0]["license"]) if e.get("sources") else ""
    data = {"glossary": gloss, "sides": study.load("sides.json") or {"rows": []}, "change": study.load("change.json"), "version": __version__, "parts": parts, "ref_parts": ref_parts, "ref_title": title, "compare": comp,
            "highlight": sorted(hi & names), "measure_count": len(meas), "sure": sure,
            "tools": sorted({p["tool"] for p in parts}),
            "refs": [{"title": r["title"], "license": r["license"]} for r in normal["references"]]}
    page = PAGE.replace("__NOTICE__", html.escape(NOTICE)).replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    out_path = out_path or study.path("ace.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)
    return out_path
