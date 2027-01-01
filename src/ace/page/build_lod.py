"""Light copy of each layer glb: person/lod/<layer>.glb + lod/counts.json (fine vertex/index counts per node, as the page decodes them).
usage: build_lod.py PERSONDIR [keep=0.25] ; reads the fine glb, never changes them."""
import sys,os,json,numpy as np
sys.path.insert(0,os.path.dirname(__file__))
import glbio, fast_simplification as fs
D=sys.argv[1]; keep=float(sys.argv[2]) if len(sys.argv)>2 else 0.25
os.makedirs(D+'/lod',exist_ok=True)
counts={}; tot=[0,0]
for f in ['parts','muscles','organs','vessels','nerves','joints']:
    j,g=glbio.read_glb(D+'/'+f+'.glb'); out=[]; c={}
    for n,(V,F) in g.items():
        c[n]=[int(len(V)),int(len(F)*3)]
        nt=len(F); lo=max(80,int(nt*keep))
        if nt>lo:
            try:
                V2,F2=fs.simplify(V.astype(np.float32),F.astype(np.int32),target_count=lo,agg=5)
                if len(F2)>=4: V,F=V2,F2
            except Exception as e: pass
        out.append((n,V,F))
    glbio.write_glb(D+'/lod/'+f+'.glb',out,qbits=12)
    # the page reserves the FINE counts: a light shape must never decode to more than its fine one
    _,back=glbio.read_glb(D+'/lod/'+f+'.glb'); bad=[n for n,(V,F) in back.items() if len(V)>c[n][0] or len(F)*3>c[n][1]]
    if bad:
        for k,(n,V,F) in enumerate(out):
            if n in bad: out[k]=(n,g[n][0],g[n][1])
        glbio.write_glb(D+'/lod/'+f+'.glb',out,qbits=12)
        _,back=glbio.read_glb(D+'/lod/'+f+'.glb'); bad2=[n for n,(V,F) in back.items() if len(V)>c[n][0] or len(F)*3>c[n][1]]
        for qb in (14, 16):   # a handful of tiny parts still decode with more points at 12 bits than the fine copy: the layer is written again at the fine copy's own bits
            if not bad2: break
            glbio.write_glb(D+'/lod/'+f+'.glb',out,qbits=qb)
            _,back=glbio.read_glb(D+'/lod/'+f+'.glb'); bad2=[n for n,(V,F) in back.items() if len(V)>c[n][0] or len(F)*3>c[n][1]]
        print(f,'light bigger than fine:',len(bad),'after fallback:',len(bad2))
    counts[f]=c
    a,b=os.path.getsize(D+'/'+f+'.glb'),os.path.getsize(D+'/lod/'+f+'.glb'); tot[0]+=a; tot[1]+=b
    print(f,len(out),a,b)
json.dump(counts,open(D+'/lod/counts.json','w'),separators=(',',':'))
print('total fine',tot[0],'light',tot[1])
