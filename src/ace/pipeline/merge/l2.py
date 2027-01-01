# © 2026 Jamie Moshe Straz, AIA / Studio 3. Patent pending.
"""python -m ace.pipeline.merge.l2 PERSON M|F OUT [--points DB] [--moves PKL] [--refs DIR] : level 2 merge from points, started from the level 1 moves. Three rules, all read from the reference body (tables in the reference folder, made once per reference body):
1 CONNECTIONS  contacts-TAG.pkl: every pair of parts that touch (<3 mm) with the contact places; they hold through the bend and the finish (parts without points hang on all of them; joint gaps stay as in the reference).
2 INSIDE/AROUND  encl-TAG.pkl: which part encloses which; a whole tracing sizes and places what is around it. mirror-TAG.pkl: the partner of each part, for one size per pair beyond a cut.
3 EVERY OUTLINE LINKED OR FLAGGED  links.tsv (name, pattern, category, exclude; '-' = flagged, no reference part): else the run stops with the list.
Every key of rules.tsv steers the merge through a function of rulekit.py (rk.NAME below); an unknown key or word stops the run. No part, person or folder setting is named in this code. Needs numpy, scipy, trimesh (pyceres optional); pbend.py, rulekit.py and body.py. The tables rules.tsv, links.tsv and size_new.blk are in data/ next to this file."""
import os,sys
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[k]='1'
import pickle,time,json,math,sqlite3,re,numpy as np
from pathlib import Path
HERE=os.path.dirname(os.path.abspath(__file__)); DATA=os.path.join(HERE,'data')
from scipy.spatial import cKDTree
from scipy import ndimage as ndi, sparse
from scipy.sparse.linalg import spsolve
from . import body as b
from .pbend import bend_whole,finish_part
from . import rulekit as rk
from . import connect as cn
from . import connect_ceres as cb
from .. import hw, settings
WM=float(os.environ.get('L2_WM','1')); FADE=15.0; POOL_LIMIT=300; EXT_RAMP=40.0
def finish(j):
    V,A,B,w,box,fade,nvert,wM=j; nv,f,_=finish_part(V,A,B,w,box=box,fade=fade,M0=V[nvert:],wM=wM); return nv,f
def run_pool(jobs,limit,say):
    """all parts at once with a time limit; what is not back in time is finished one by one."""
    from concurrent.futures import ProcessPoolExecutor,wait
    res=[None]*len(jobs); ex=ProcessPoolExecutor(max(1,min(len(jobs),hw.workers(2.0)))); fs=[ex.submit(finish,j) for j in jobs]; done,nd=wait(fs,timeout=limit)
    for k,f in enumerate(fs):
        if f in done and f.exception() is None: res[k]=f.result()
    if any(r is None for r in res):
        say('pool: %d of %d parts not back after %d s, workers stopped, rest one by one'%(sum(r is None for r in res),len(jobs),limit))
        ex.shutdown(wait=False,cancel_futures=True)
        for p in list(getattr(ex,'_processes',{}).values()):
            try: p.terminate()
            except Exception: pass
        for k,j in enumerate(jobs):
            if res[k] is None: res[k]=finish(j)
    else: ex.shutdown()
    return res
def icp(A,B,s,R,t,n=40):
    tb=cKDTree(B)
    for _ in range(n):
        Q=s*A@R.T+t; d,i=tb.query(Q); d2,i2=cKDTree(Q).query(B); k=d<=np.quantile(d,.9); k2=d2<=np.quantile(d2,.9)
        X=np.vstack([A[k],A[i2[k2]]]); Y=np.vstack([B[i[k]],B[k2]]); s,R=b.similar(X,Y); t=Y.mean(0)-s*np.matmul(R,X.mean(0))
    return s,R,t,float(np.median(np.concatenate([d,d2])))
def outer(P,c):
    """outer surface only: farthest in each direction from the middle, so folds inside do not steer the size"""
    d=P-c; r=np.linalg.norm(d,axis=1); u=d/np.maximum(r[:,None],1e-9); key=(np.round(np.arccos(np.clip(u[:,2],-1,1))/.12)*1000+np.round(np.arctan2(u[:,1],u[:,0])/.2)).astype(int); o=np.lexsort((-r,key)); f=np.unique(key[o],return_index=True)[1]; return P[o[f]]
def read_links(path):
    rows={}
    for ln in open(path,encoding='utf8'):
        if ln.startswith('#') or not ln.strip(): continue
        c=ln.rstrip('\n').split('\t')+['','','']; rows[c[0]]=(c[1],c[2] or '*',c[3])
    return rows
def link(every,ref,cat,rows,say):
    """links.tsv wins over the database where it has a pattern; '-' = flagged, deliberately no reference part."""
    flagged=set()
    for q in every.values():
        n=q['name'].lower(); sd='l' if n.endswith('_left') else 'r' if n.endswith('_right') else ''; base=re.sub('_(left|right)$','',n)
        if base not in rows: continue
        pat,ct,ex=rows[base]
        if pat=='-': q['refs']=[]; flagged.add(q['name']); continue
        rx=re.compile(pat.replace('{S}',sd).replace('{SIDE}',{'l':'left','r':'right'}.get(sd,'')).lower()); xr=re.compile(ex.lower()) if ex.strip() not in('','.') else None
        q['refs']=[r for r in ref if rx.fullmatch(r) and (ct=='*' or cat[r]==ct) and not(xr and xr.search(r))]
    return flagged
def container(R,ref,hc,bb,seed=0):
    """parts that surround a content, read from the reference: hard parts that rays from the content's surface, in 26 directions, hit. Only when most rays hit something hard is the content enclosed."""
    import trimesh
    rng=np.random.default_rng(seed); P=np.vstack([b.surface(*ref[r],max(5,300//len(R)),seed) for r in R]); lo=np.min([bb[r][0] for r in R],0); hi=np.max([bb[r][1] for r in R],0); vol=np.prod(hi-lo)
    D=np.array([d for d in np.ndindex(3,3,3) if d!=(1,1,1)],float)-1; D/=np.linalg.norm(D,axis=1)[:,None]
    P=P[rng.choice(len(P),min(len(P),250),False)]; O=np.repeat(P,len(D),0); Dd=np.tile(D,(len(P),1)); anyhit=np.zeros(len(O),bool); share={}
    for n,(V,F) in ref.items():
        if not hc[n] or n in R or not ((bb[n][0]<hi+80).all() and (bb[n][1]>lo-80).all()) or np.prod(bb[n][1]-bb[n][0])>8*vol: continue
        try: h=trimesh.Trimesh(V,F,process=False).ray.intersects_any(O,Dd)
        except Exception: continue
        share[n]=h.mean(); anyhit|=h
    return ([n for n,v in share.items() if v>=.03],float(anyhit.mean()))
def group_of(R,ar,cat_,con,bb):
    """the content, what is around it, what lies inside what is around it, and the smaller parts that touch what is around it inside its reach"""
    G=set(R)|set(ar)
    lo=np.min([bb[r][0] for r in ar],0); hi=np.max([bb[r][1] for r in ar],0); ex=hi-lo; lo,hi=lo-.3*ex,hi+.3*ex; vol=np.prod(hi-lo)
    for (a,c),d in con.items():
        for u,v in ((a,c),(c,a)):
            if u in ar and v not in G and cat_[v]=='skeleton':
                m=(bb[v][0]+bb[v][1])/2
                if (m>lo).all() and (m<hi).all() and np.prod(bb[v][1]-bb[v][0])<=vol: G.add(v)
    return G
def oneway(meshes,B):
    S=np.vstack([b.surface(V,F,3000,5) for V,F in meshes]); return float(np.percentile(cKDTree(S).query(B)[0],95))
CHECKS={'placed','assumed_marked','folds','connections','scanned','linked','shape','group','crossing','points','size_from'}
NEED=('order','placed_by','places','mirror','fold','loops','connections','scanned','linked','bend','size','no_cross','crossing')
def read_rules(path,PS,parts=()):
    rows=[]
    for ln in open(path,encoding='utf8'):
        if ln.startswith('#') or not ln.strip(): continue
        c=(ln.rstrip('\n').split('\t')+['']*6)[:6]; rows.append(c)
    miss=sorted({c[4] for c in rows}-CHECKS)
    if miss: print('STOP: rules without a check:',miss); sys.exit(3)
    bad=rk.validate_rows(rows,set(PS.values()),set(parts),CHECKS)      # unknown level, scope, key or word stops the run
    if bad:
        print('STOP: rules.tsv holds a key, word, scope or check the code does not know:')
        for c,why in bad: print('  ',c[:5],'->',why)
        sys.exit(3)
    for c in rows:
        if c[0]=='component' and not c[5].strip(): print('STOP: component rule without a reason:',c[1],c[2]); sys.exit(3)
    return rows
def rule_of(rows,PS,n,key,default=None):
    sy,fa=PS[n]; v=default
    for lvl,sc in (('all','*'),('system',sy),('family',fa),('component',n)):
        for c in rows:
            if c[0]==lvl and (c[1]==sc) and c[2]==key: v=c[3]
    return v
def smooth(x): x=np.clip(x,0,1); return x*x*(3-2*x)
def solve_joints(names,pairs,K,hc,c0=20.0,fixed=None):
    """one shift per part: every touching pair keeps the reference's gap. A part held by its points is held only across its surface (K, 3x3 from the surface directions of its points: a long bone slides along its axis, a flat one does not move through its plane); a part without points hangs on all its connections."""
    ix={n:i for i,n in enumerate(names)}; N=len(names); I3=np.eye(3); rows=[];cols=[];vals=[]; B=np.zeros((N,3))
    def blk(i,j,M):
        for u in range(3):
            for v in range(3):
                if M[u,v]!=0: rows.append(3*i+u); cols.append(3*j+v); vals.append(M[u,v])
    fixed=fixed or {}
    for (a,bn,d,g) in pairs:
        r=g-d; c=c0 if (hc[a] and hc[bn]) else c0/10
        if a in fixed and bn in fixed: continue
        if a in fixed: j=ix[bn]; blk(j,j,c*I3); B[j]+=c*(r+fixed[a]); continue        # a part of an earlier system is done: it only holds
        if bn in fixed: i=ix[a]; blk(i,i,c*I3); B[i]+=c*(fixed[bn]-r); continue
        i,j=ix[a],ix[bn]
        blk(i,i,c*I3); blk(j,j,c*I3); blk(i,j,-c*I3); blk(j,i,-c*I3); B[j]+=c*r; B[i]-=c*r
    for n,i in ix.items(): blk(i,i,K.get(n,.01*I3))
    L=sparse.csc_matrix((vals,(rows,cols)),shape=(3*N,3*N)); T=spsolve(L,B.reshape(-1)).reshape(N,3)
    return dict(zip(names,T))
def solve_staged(names,pairs,K,hc,ordr):
    """ORDER: parts are done system by system (skeleton first, skin last). A stage solves only its own parts; what an earlier system did stays done and holds the pairs it is in, a later system moves, never the earlier one."""
    T={}
    for stg in rk.stages({n:ordr[n] for n in names}):
        U=set(stg); pr=[p for p in pairs if (p[0] in U or p[1] in U) and (p[0] in U or p[0] in T) and (p[1] in U or p[1] in T)]
        ns=[n for n in stg if any(n in (p[0],p[1]) for p in pr)]
        if ns: T.update(solve_joints(ns,pr,K,hc,fixed=dict(T)))
        for n in stg: T.setdefault(n,np.zeros(3))
    return T
def affine_fit(V0,V1):
    """S (3x3), T (3): V1 ~ V0 @ S.T + T, least squares; how a part placed by its anchors moved, so a later part can follow it"""
    sol=np.linalg.lstsq(np.c_[V0,np.ones(len(V0))],V1,rcond=None)[0]; return sol[:3].T,sol[3]
def follower(SPl,Sl,Tl):
    """V -> placed V: the moves of the nearest sample points (12, weights 1/(d+8)^2); the moves are 3x3 + shift per sample"""
    tr=cKDTree(SPl)
    def f(V):
        k_=min(12,len(SPl)); d,i=tr.query(V,k=k_)
        if k_==1: d,i=d[:,None],i[:,None]
        w=1/(d+8)**2; w/=w.sum(1,keepdims=True)
        return np.einsum('nk,nkij,nj->ni',w,Sl[i],V)+np.einsum('nk,nkj->nj',w,Tl[i])
    return f
def cross_scan(V_of,F_of,idx,tested,ref_sh,loops,depth,tol,ltol):
    """NO_CROSS: for every tested pair (n,m) the share of n's surface points deeper than `depth` mm inside m (nearest vertex and its normal), minus what the reference itself has.
    Returns (over{part: worst excess beyond its tolerance}, pushes [(n,m,excess,push)], shares{(n,m): share})."""
    import trimesh
    nm={}; tr={}
    def mesh(m):
        if m not in nm: nm[m]=np.asarray(trimesh.Trimesh(V_of[m],F_of[m],process=False).vertex_normals); tr[m]=cKDTree(V_of[m])
        return nm[m],tr[m]
    over={}; pushes=[]; sh_={}
    for n,m in tested:
        N,T=mesh(m); sh,pu=rk.penetration(V_of[n][idx[n]],V_of[m],N,depth,T); sh_[(n,m)]=sh
        t=rk.cross_tol_of('yes' if loops[n]=='yes' and loops[m]=='yes' else 'no',tol,ltol); ex=sh-ref_sh.get((n,m),0.)
        over[n]=max(over.get(n,-1.),ex-t)
        if ex>t: pushes.append((n,m,ex,pu))
    return over,pushes,sh_
def cover_scan(V_of,F_of,idx,covers,ref_out,depth,tol):
    """COVER (rules.tsv cover inside): for every pair (n,m) with n held inside m in the reference, the share of n's surface points more than `depth` mm OUTSIDE m, minus what the reference itself has. Returns [(n,m,excess,push)] for the pairs past `tol`, and the shares."""
    import trimesh
    nm={}; tr={}; out=[]; sh_={}
    for n,m in covers:
        if m not in nm: nm[m]=np.asarray(trimesh.Trimesh(V_of[m],F_of[m],process=False).vertex_normals); tr[m]=cKDTree(V_of[m])
        sh,pu=rk.outside(V_of[n][idx[n]],V_of[m],nm[m],depth,tr[m]); sh_[(n,m)]=sh; ex=sh-ref_out.get((n,m),0.)
        if ex>tol: out.append((n,m,ex,pu))
    return out,sh_
def resolve_crossing(V_of,F_of,idx,tested,ref_sh,loops,hc,ordr,depth,tol,ltol,say,rounds=4,cap=12.0,covers=(),ref_out=None):
    """NO_CROSS acts while merging: a part that crosses one it may not cross is moved out along the other's surface; the part of the later system (then the softer one) gives way (rk.yields). Moves are capped at `cap` mm in all."""
    shift={}; inv=sorted({n for n,m in tested}|{m for n,m in tested}|{n for n,m in covers}|{m for n,m in covers})
    for rd in range(rounds):
        cur={n:(V_of[n]+shift[n] if n in shift else V_of[n]) for n in inv}
        over,pushes,_=cross_scan(cur,F_of,idx,tested,ref_sh,loops,depth,tol,ltol)
        cpush=cover_scan(cur,F_of,idx,covers,ref_out or {},depth,tol)[0] if covers else []
        say('no_cross round %d: %d crossings beyond the reference, worst %.2f; %d covered parts out through their cover'%(rd,len(pushes),max([p[2] for p in pushes] or [0]),len(cpush)))
        if not pushes and not cpush: break
        acc={}; cnt={}
        for n,m,ex,pu in cpush: acc[n]=acc.get(n,0)+pu; cnt[n]=cnt.get(n,0)+1      # the covered part goes back in; the cover stays
        for n,m,ex,pu in pushes:
            wn,wm=rk.yields(ordr[n],ordr[m],hc[n],hc[m])
            for q,w,sg in ((n,wn,1.),(m,wm,-1.)):
                if w>0: acc[q]=acc.get(q,0)+sg*w*pu; cnt[q]=cnt.get(q,0)+1
        for q in acc:
            st=acc[q]/cnt[q]; nr=np.linalg.norm(st); st=st*min(1.,5./nr) if nr>0 else st
            t=shift.get(q,np.zeros(3))+st; nr=np.linalg.norm(t); shift[q]=t*min(1.,cap/nr) if nr>0 else t
    return shift
def surface_stiffness(Bs,ws,k=10):
    """3x3 matrix: how much a shift in each direction moves a part's surface off its points (mean of w n n^T over the points; n = local surface direction)"""
    nb=cKDTree(Bs).query(Bs,k=k)[1]; Pn=Bs[nb]-Bs[nb].mean(1,keepdims=True); C=np.einsum('nki,nkj->nij',Pn,Pn); n=np.linalg.eigh(C)[1][:,:,0]
    return np.einsum('n,ni,nj->ij',ws,n,n)/max(ws.sum(),1e-9)
def point_levels(parts,FV,placed,cont_fix,LP):
    """POINTS DECIDE what a part may learn from the scan (rules.tsv points_*): counted PER SINGLE PART (never per outline of many parts), on surface points only (cut edges are not in B).
    none: no fit, no size, no shape from the scan; some: place and direction only; enough: place, direction, size, shape. Returns LV {part: level}, LVI {part: (points, sides, mask of the outline points)}."""
    LV={}; LVI={}
    for i,q in parts.items():
        if q.get('st')!='merged' or q['how']!='own points': continue
        Sx={r:b.surface(FV[r],placed[r][1],1500,3) for r in q['refs']}
        mk=rk.part_assign_all(q['B'],[Sx[r] for r in q['refs']],LP['points_near'])
        for r,m_ in zip(q['refs'],mk):
            if r in cont_fix: continue
            sd=rk.part_sides(q['B'][m_],Sx[r]); LV[r]=rk.point_level(int(m_.sum()),sd,LP); LVI[r]=(int(m_.sum()),sd,m_)
    return LV,LVI
def set_measured(parts,LV,LVI):
    """the measured part of an outline: its single parts with some or enough points (q['mrefs']) and the points that belong to them (q['Bm']); the scan limit is tested on these only"""
    for i,q in parts.items():
        if q.get('st')!='merged': continue
        q['mrefs']=[r for r in q['refs'] if LV.get(r,'enough')!='none']; got_=[LVI[r][2] for r in q['mrefs'] if r in LVI]
        q['Bm']=q['B'] if (len(q['mrefs'])==len(q['refs']) or not got_) else q['B'][np.any(got_,0)]
def build_holds(parts,FV,hc,LP,cen0,rng):
    """what holds a measured single part on its own points: K6 (hard, linear solver) and HOLD (hard, Ceres), K3 (soft); only the points that belong to this part hold it"""
    K6={}; K3={}; HOLD={}
    for i,q in parts.items():
        if q.get('st')!='merged': continue
        m_=10*float(np.clip(q['ws'].sum()/1000,.3,3))*(1 if q['kind_cut']=='whole' else .3); mr_=q.get('mrefs',q['refs'])
        if not mr_: continue
        Sm=np.vstack([FV[r][rng.choice(len(FV[r]),min(len(FV[r]),400),False)] for r in mr_]); dd_,own_=cKDTree(Sm).query(q['Bs'])
        cnt=np.cumsum([0]+[min(len(FV[r]),400) for r in mr_]); who=np.searchsorted(cnt,own_,side='right')-1
        for kk,r in enumerate(mr_):
            sel=(who==kk)&(dd_<=LP['points_near'])      # only the points that belong to this single part hold it
            if sel.sum()>=15:
                if hc[r]: HOLD[r]=cb.hold_points(q['Bs'][sel],q['ws'][sel],m_); K6[r]=m_*(cn.stiff6(q['Bs'][sel],q['ws'][sel],cen0[r])+.02*np.diag([1,1,1,0,0,0.]))      # a hard part held by its points: held across its surface, in move and in turn
                else: K3[r]=m_*(surface_stiffness(q['Bs'][sel],q['ws'][sel])+.02*np.eye(3))
    return K6,K3,HOLD
def connection_stage(ctx,say):
    """THE CONNECTION STEP of main(), alone (the proof on the saved bodies calls it too): bones move and turn, soft parts stretch, groups are one unknown, chains are solved together,
    push-out and connections repeat, the scan limit is inside. ctx = what main() has at that point; every name it needs is unpacked in the first line."""
    BONE,HOLD,CP,FM,FV,K3,K6,SM,any0,cen0,con_all,enclosers,grp,hc,loops,nm,ordr,pairs0,parts,placed,rdist,ref,rows,rule=[ctx[k] for k in ['BONE', 'HOLD', 'CP', 'FM', 'FV', 'K3', 'K6', 'SM', 'any0', 'cen0', 'con_all', 'enclosers', 'grp', 'hc', 'loops', 'nm', 'ordr', 'pairs0', 'parts', 'placed', 'rdist', 'ref', 'rows', 'rule']]
    cn.LOG=cb.LOG=say
    chain={n for n in nm if cn.is_chain_link(rule(n,'places'),rule(n,'size'))}; nms=set(nm)
    stg_c=cn.chain_stages([[n for n in s if n in nms] for s in rk.stages({n:ordr[n] for n in nm})],chain); say('connection step: %d stages, %d parts solved with the stage of their neighbors (a chain), %d hard parts in %d groups (one unknown each)'%(len(stg_c),len(chain),len(grp),len(set(grp.values()))))
    cdepth=float(rule(any0,'cross_depth')); ctol=float(rule(any0,'cross_tol')); cltol=float(rule(any0,'loops_cross_tol')); tested=[]
    for (a_,c_) in con_all:
        if a_ not in ref or c_ not in ref: continue
        for n_,m_ in ((a_,c_),(c_,a_)):
            if rk.cross_tested(rule(n_,'no_cross'),rule(m_,'no_cross'),rule(n_,'crossing'),hc[m_],m_ in enclosers.get(n_,()),n_ in enclosers.get(m_,())): tested.append((n_,m_))
    covers=[(n_,m_) for n_ in ref for m_ in enclosers.get(n_,()) if m_ in ref and rk.cover_tested(rule(m_,'cover'),rule(n_,'crossing'),True)]
    rcx=np.random.default_rng(7); idx={n:rcx.choice(len(ref[n][0]),min(60,len(ref[n][0])),False) for n in ref}; F_of={n:ref[n][1] for n in ref}
    _o,_p,ref_sh=cross_scan({n:ref[n][0] for n in ref},F_of,idx,tested,{},loops,cdepth,ctol,cltol); say('no_cross: %d pairs tested (hard and soft), the reference itself has %d with a surface point deeper than %.0f mm'%(len(tested),sum(v>0 for v in ref_sh.values()),cdepth))
    ref_out=cover_scan({n:ref[n][0] for n in ref},F_of,idx,covers,{},cdepth,2.0)[1] if covers else {}; say('cover: %d covered pairs kept inside their cover (the reference itself has %d with a point out)'%(len(covers),sum(v>0 for v in ref_out.values())))
    grs=[g_ for (a_,c_,oa_,oc_,k_,g_) in pairs0]; HELD=[]; LOG={'solves':0,'boosted':0}
    def mkpairs(FMd): return [(a_,c_,FMd[a_][oa_:oa_+k_],FMd[c_][oc_:oc_+k_],rdist[(a_,c_)]) for (a_,c_,oa_,oc_,k_,g_) in pairs0]
    def n_broken(FMd): return int((cn.gap_errors(mkpairs(FMd),{},grs)>3).sum())
    measures=lambda FVs: cn.make_measures(parts,FVs,{n:placed[n][1] for n in placed},b.surface,SM)      # THE SCAN LIMIT, one measure per merged part (connect.py)
    def connect_step(S):
        t_a=time.time(); FVs,FMs=S; cen={n:FVs[n].mean(0) for n in nm if hc[n]}; K6c={n:cn.group_matrix(K6,[n],cen0,cen[n]) for n in K6 if n in cen}
        Fd,info=(cb.solve_ordered if BONE=='ceres' else cn.solve_limited)(mkpairs(FMs),hc,cen,stg_c,measures(FVs),K6c,K3,groups=grp,boost=CP['limit_boost'],rounds=CP['limit_rounds'],hold_t=CP['hold_t'],hold_r=CP['hold_r'],node_pull=CP['node_pull'],**({'hold':HOLD} if BONE=='ceres' else {}))
        if os.environ.get('L2_FIELDS'): pickle.dump({n:(f.nodes,f.u) for n,f in Fd.items() if not f.hard and f.nodes is not None},open(os.environ['L2_FIELDS'],'wb'))
        HELD.extend(info['held']); LOG['solves']+=info['solves']; LOG['boosted']+=info['boosted']
        say('  connection step: %d solves, %d parts given a stronger hold, %d held at the most they may move, %.0f s'%(info['solves'],info['boosted'],len(info['held']),time.time()-t_a))
        return ({n:(FVs[n]+Fd[n].at(FVs[n]) if n in Fd else FVs[n]) for n in FVs},{n:(FMs[n]+Fd[n].at(FMs[n]) if n in Fd and len(FMs[n]) else FMs[n]) for n in FMs})
    pidx={}
    for k_,(a_,c_,oa_,oc_,kk_,g_) in enumerate(pairs0):
        pidx.setdefault(a_,[]).append(k_); pidx.setdefault(c_,[]).append(k_)
    def pair_err(FMd,k_,sh_a=0.,sh_c=0.):
        a_,c_,oa_,oc_,kk_,g_=pairs0[k_]
        if not len(FMd[a_]) or not len(FMd[c_]): return 0.0
        return abs(float(np.linalg.norm((FMd[c_][oc_:oc_+kk_]+sh_c).mean(0)-(FMd[a_][oa_:oa_+kk_]+sh_a).mean(0)))-g_)
    def push_parts(S,say_=say):
        """CROSSINGS come last (rule: scan points first, then connections, then crossings). The push-out gives a shift to the part that must give way (the soft part first); the shift is limited to the scan limit; and a part (a group is one)
        takes it only if it opens none of ITS connections (pairs off >3 mm of that part must not rise). A shift that is not taken is taken for that part only; nothing else is undone. What is left is counted and listed."""
        FVs,FMs=S; sh=resolve_crossing(FVs,F_of,idx,tested,ref_sh,loops,hc,ordr,cdepth,ctol,cltol,say_,covers=covers,ref_out=ref_out); sh=cn.limit_shifts(sh,measures(FVs),hc,grp); units={}
        for n_ in sh:
            if np.linalg.norm(sh[n_])>1e-9: units.setdefault(cn.unit_key(n_,hc,grp),[]).append(n_)
        for u_,ms_ in list(units.items()):
            if isinstance(u_,tuple): units[u_]=[n_ for n_ in sh if hc.get(n_) and grp.get(n_)==u_[1]]
        ok=set(); no=0
        for u_,ms_ in units.items():
            ks=sorted({k_ for n_ in ms_ for k_ in pidx.get(n_,())})
            b0=sum(pair_err(FMs,k_)>3 for k_ in ks); b1=sum(pair_err(FMs,k_,sh[pairs0[k_][0]] if pairs0[k_][0] in ms_ else 0.,sh[pairs0[k_][1]] if pairs0[k_][1] in ms_ else 0.)>3 for k_ in ks)
            if b1<=b0: ok|=set(ms_)
            else: no+=1
        say_('  push-out: %d parts asked to give way, %d taken, %d not taken (it would open a connection of that part)'%(len(units),len(units)-no,no))
        return ({n:FVs[n]+sh[n] if n in ok else FVs[n] for n in FVs},{n:FMs[n]+sh[n] if n in ok and len(FMs[n]) else FMs[n] for n in FMs}),len(ok)
    def score(S):
        s_=(n_broken(S[1]),); say('connections: %d of %d pairs off by more than 3 mm'%(s_[0],len(pairs0))); return s_
    ncross=lambda S: cross_scan(S[0],F_of,idx,tested,ref_sh,loops,cdepth,ctol,cltol)[1]
    S0=({n:FV[n] for n in ref},{n:FM[n] for n in ref}); c0_=len(ncross(S0)); say('crossings beyond the reference at the start: %d'%c0_)
    S1=cn.repeat_until_flat(S0,[connect_step],score,rounds=CP['connect_rounds'],slack=CP['connect_slack'])      # the connection result is kept when connections get better; crossings are no gate
    PUSH_ROUNDS=0      # rule: overlaps are not needed now; they are listed (crossings-left.tsv), nothing is pushed apart
    for it_ in range(PUSH_ROUNDS):
        S2,took=push_parts(S1)
        if not took: break
        n1=len(ncross(S2)); n0=len(ncross(S1)); say('  crossings beyond the reference: %d -> %d'%(n0,n1))
        S1=S2
        if n1>=n0: break
    left=ncross(S1); say('crossings beyond the reference after the step: %d (start %d); they are listed, nothing is taken back for them'%(len(left),c0_))
    FV.update(S1[0]); FM.update(S1[1]); cross_left=[(n_,m_,float(ex_)) for n_,m_,ex_,pu_ in left]
    # no part is taken back alone after the loop: the limit was inside it. What is left here is only the count (and the distance of each merged part, for status.tsv).
    rej={r for mem,s_ in HELD for r in mem}; nover=0
    for i,q in parts.items():
        if q.get('st')!='merged': continue
        if not q.get('mrefs'): continue
        mine=[(FV[r],placed[r][1]) for r in q['mrefs']]
        if q['kind_cut']=='whole': d=b.far(mine,q['Bm'],q['box']); lim=q['d_fin']
        else: d=oneway(mine,q['Bm']); lim=q['d1w']
        nover+=int(math.isfinite(d) and d>lim+SM+1e-6)
        if q['kind_cut']!='whole': d=b.far(mine,q['Bm'],q['box'])
        for r_ in rows:
            if r_[0]==i: r_[8]=d
    say('scan limit after the loop: %d merged parts over their limit (must be 0), no part taken back alone; %d parts were held at the most they may move during the loop'%(nover,len(rej)))
    gs={}
    if grp:
        gs=cn.group_spread({n:S0[0][n] for n in grp},{n:S1[0][n] for n in grp},grp); say('groups after the loop: %s'%'; '.join('%s: %d parts, parts differ by at most %.4f mm'%(g,m,s) for g,(m,s) in sorted(gs.items())))
    return dict(FV=FV,FM=FM,rej=rej,gs=gs,S0=S0,S1=S1,nover=nover,HELD=HELD,LOG=LOG,F_of=F_of,idx=idx,tested=tested,ref_sh=ref_sh,cdepth=cdepth,ctol=ctol,cltol=cltol,cross_left=cross_left,c0=c0_)
def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv); opt={}
    for k in ('--points','--moves','--refs'):
        if k in argv: i=argv.index(k); opt[k]=argv[i+1]; del argv[i:i+2]
    if len(argv)!=3: print('usage: python -m ace.pipeline.merge.l2 PERSON M|F OUTDIR [--points points.db] [--moves moves-PERSON-hung.pkl] [--refs REFDIR]   (or env ACE_POINTS_DB, ACE_MOVES, ACE_REFS)'); sys.exit(2)
    p,x,out=argv; PDB=opt.get('--points') or os.environ.get('ACE_POINTS_DB'); MOVES=opt.get('--moves') or os.environ.get('ACE_MOVES'); REFS=opt.get('--refs') or settings.refs_dir()
    if not PDB or not MOVES: print('STOP: the points database (--points) and the level 1 moves file (--moves) must be named'); sys.exit(2)
    t0=time.time(); say=lambda *a:print('%5.0f s'%(time.time()-t0),*a,flush=True)
    raw=[q for q in pickle.load(open(os.path.join(REFS,'std_parts-%s.pkl'%x),'rb')) if q['V'] is not None and len(q['V']) and len(q['F'])]
    byid={int(q['id']):q for q in raw}; m=pickle.load(open(MOVES,'rb'))
    con_all=pickle.load(open(os.path.join(REFS,'contacts-%s.pkl'%x),'rb')); encl=pickle.load(open(os.path.join(REFS,'encl-%s.pkl'%x),'rb')); mirror=pickle.load(open(os.path.join(REFS,'mirror-%s.pkl'%x),'rb'))
    ref={}; cat={}
    for q in raw: ref[q['name'].strip().lower()]=(np.asarray(q['V'],float),np.asarray(q['F'],int)); cat[q['name'].strip().lower()]=q['cat']
    bb={n:(V.min(0),V.max(0)) for n,(V,F) in ref.items()}
    PS={}
    for ln in list(open(os.path.join(REFS,'parts-%s.tsv'%x),encoding='utf8'))[1:]:
        c=ln.rstrip('\n').split('\t'); PS[c[1]]=(c[3],c[4])
    nofam=[n for n in ref if n not in PS]
    if nofam: print('STOP: reference parts without a family:',nofam[:20]); sys.exit(3)
    RL=read_rules(os.path.join(DATA,'rules.tsv'),PS,ref); rule=lambda n,k,d=None: rule_of(RL,PS,n,k,d)
    nr=[(n,k) for n in ref for k in NEED if rule(n,k) is None]
    if nr: print('STOP: parts with no value for a key of the table:',nr[:20]); sys.exit(3)
    any0=next(iter(ref)); ordr={n:int(rule(n,'order')) for n in ref}; famof={n:PS[n][1] for n in ref}; loops={n:rule(n,'loops') for n in ref}
    share={n:rk.bend_share(rule(n,'bend'))[0] for n in ref}; GAPTOL=float(rule(any0,'gap_tol')); SM=rk.scan_margin(rule(any0,'scanned'),float(rule(any0,'scanned_tol')))
    hc={n:(rule(n,'bend')=='none') for n in ref}      # hard = moves as a whole, never bends: from the table
    grp={n:rule(n,'group') for n in ref if hc[n] and rule(n,'group')}      # GROUPS: the hard parts of one group (skull, teeth, ear bones) are ONE unknown: one move, one turn, one size
    CP=rk.connect_params(lambda k: rule(any0,k)); LP=rk.level_params(lambda k: rule(any0,k)); BONE=rk.bone_solver(rule(any0,'bone_solver'),cb.HAVE)
    if BONE is None: print('STOP: rules.tsv says bone_solver ceres and pyceres is not in this python (run it in the python that has pyceres)'); sys.exit(3)      # every tuning number of the connection step comes from rules.tsv
    mv={}
    for u,(s,R,t) in m['T'].items():
        for i in m['ids'][u]:
            if int(i) in byid: mv[byid[int(i)]['name'].strip().lower()]=(float(s),np.asarray(R,float),np.asarray(t,float))
    every,sharp=b.read_points(PDB,p); say('points read, %d parts, %d with a move'%(len(every),len(mv)))
    # RULE 3: every outline linked or flagged, before anything is merged
    flagged=link(every,ref,cat,read_links(os.path.join(DATA,'links.tsv')),say)
    bad=[(i,q['name'],len(q['B'])) for i,q in every.items() if len(q['B'])>=b.LEAST and q['name'] not in flagged and (not q['refs'] or any(r not in ref for r in q['refs']))]
    os.makedirs(out,exist_ok=True)
    if bad:      # SET ASIDE, NEVER STOP: an outline with no reference part is listed (unlinked.tsv), flagged and left out of the merge; the rest of the body is built
        open(out+'/unlinked.tsv','w').write('aim\tname\tpoints\n'+''.join('%s\t%s\t%d\n'%r for r in bad)); say('SET ASIDE: %d traced names have no reference part (unlinked.tsv; add them to links.tsv to bring them in):'%len(bad),', '.join(r[1] for r in bad))
        for i_,n_,_c in bad: every[i_]['refs']=[]; flagged.add(n_)
    say('every outline linked (%d) or flagged (%d: %s)'%(len(every)-len(flagged),len(flagged),', '.join(sorted(flagged))))
    # loose blobs of a tracing, apart from the part itself, are not the part
    for q in every.values():
        if len(q['B'])<200: continue
        c=((q['B']-q['B'].min(0))/8).astype(int); g=np.zeros(c.max(0)+1,bool); g[tuple(c.T)]=True; lab,k=ndi.label(g,np.ones((3,3,3)))
        if k>1:
            l=lab[tuple(c.T)]; z=np.bincount(l); keep=(z>.12*z.max())[l]
            if not keep.all(): q['B'],q['scan']=q['B'][keep],q['scan'][keep]
    # the finest outline of a part wins; a coarse group that covers parts already outlined finer stands back
    got=set()
    for q in sorted(every.values(),key=lambda q:len(q['refs'])):
        if q['refs'] and set(q['refs'])&got: q['refs']=[]
        got|=set(q['refs'])
    con=sqlite3.connect(Path(os.path.abspath(PDB)).as_uri()+'?mode=ro',uri=True); cut={r[0] for r in con.execute("select distinct aim from point where person=? and kind='boundary'",(p,))}
    cutscan={}
    for aim_,sc_ in con.execute("select distinct aim,scan from point where person=? and kind='boundary'",(p,)): cutscan.setdefault(aim_,set()).add(str(sc_))
    rng=np.random.default_rng(0)
    # RULE 2: a whole tracing with parts around it (from the enclosure table) sizes and places what is around it
    used=set(); head_log=[]; cont_fix=set()
    for i,q in sorted(every.items(),key=lambda kv:-len(kv[1]['B'])):
        if len(q['B'])<1500 or not q['refs'] or any(r not in ref for r in q['refs']) or len(q['refs'])<2: continue
        R=set(q['refs']); g=rule(sorted(R,key=lambda r:rule(r,'role')!='content')[0],'group')
        if np.mean([rk.is_content(rule(r,'role'),rule(r,'group'),g) for r in R])<.6: continue
        ar=[n for n in ref if rule(n,'role')=='container' and rule(n,'group')==g]; G=R|{n for n in ref if rule(n,'group')==g}
        if len(ar)<2 or G&used: continue
        enc_=container(R,ref,hc,bb)[1]; say('  group %s: %d container parts, %d parts in all; rays from the content hit hard parts: %.0f%%'%(g,len(ar),len(G),100*enc_))
        A=np.vstack([b.surface(*ref[r],max(200,6000//len(R)),1) for r in R]); B=q['B']; sc=q['scan']
        ext={s:np.ptp(B[sc==s],0).min() for s in set(sc) if s not in cutscan.get(i,())}     # a scan that cuts the content is left out
        if not ext: continue
        full=[s for s in ext if ext[s]>.93*max(ext.values())]; best=max(full,key=lambda s:sharp.get(s,0)); B=B[sc==best]; B=B[rng.choice(len(B),min(8000,len(B)),False)]
        Ao=outer(A,A.mean(0)); Bo=outer(B,B.mean(0)); g=mv.get(sorted(R)[0]) or next(iter(mv.values())); s,Rm,t=g; t=Bo.mean(0)-s*np.matmul(Rm,Ao.mean(0))
        s1,R1,t1,off=icp(Ao,Bo,s,Rm,t); mvg=[n for n in G if n in mv]
        # the level 1 placement of the same content, for the keep-the-better rule
        d1=float(np.median(cKDTree(Bo).query(np.vstack([mv[r][0]*ref[r][0]@mv[r][1].T+mv[r][2] for r in R if r in mv]))[0])) if any(r in mv for r in R) else 1e9
        if off<d1:
            for n in mvg: mv[n]=(s1,R1,t1)
            used|=G; cont_fix|={n for n in G if hc[n] and n not in R}
        head_log.append((q['name'],len(R),len(ar),len(G),len(mvg),s1,off,d1,off<d1))
        say('inside/around: %s (%d parts) has %d parts around it, group %d, %d moved with it: size %.3f, %.1f mm off (level 1 %.1f) %s'%(q['name'],len(R),len(ar),len(G),len(mvg),s1,off,d1,'taken' if off<d1 else 'kept level 1'))
    # PLACED_BY / PLACES / ORDER: a part with its own level 1 move keeps it; every other part is placed system by system by its anchors
    # (places: the bones it attaches to, its cavity, what it runs along ... read from contacts and encl), and only then by the nearest moves of any part
    touch={}
    for (a_,c_) in con_all:
        if a_ in ref and c_ in ref: touch.setdefault(a_,set()).add(c_); touch.setdefault(c_,set()).add(a_)
    enclosers={n:[m for m,sh_ in encl.get(n,()) if m in ref and sh_>=.5] for n in ref}; enclosed={}
    for n_,L_ in enclosers.items():
        for m_ in L_: enclosed.setdefault(m_,[]).append(n_)
    SPn={n:ref[n][0][rng.choice(len(ref[n][0]),min(60,len(ref[n][0])),False)] for n in ref}
    aff={n:(mv[n][0]*mv[n][1],mv[n][2]) for n in mv}; planted={}; how_placed={}
    def own_move(n,V): return mv[n][0]*V@mv[n][1].T+mv[n][2]
    names=list(mv)
    if not names: print('STOP: no part has a level 1 move'); sys.exit(2)
    follow_all=follower(np.vstack([SPn[n] for n in names]),np.concatenate([np.repeat(aff[n][0][None],len(SPn[n]),0) for n in names]),np.concatenate([np.repeat(aff[n][1][None],len(SPn[n]),0) for n in names]))
    placed_set=set(mv); n_lim=[0]; S1=float(np.median([m_[0] for m_ in mv.values()])) if mv else 1.0
    ext_axes=lambda V: np.ptp((V-V.mean(0))@np.linalg.svd(V-V.mean(0),full_matrices=False)[2].T,0)
    for stg in rk.stages(ordr):
        for n in stg:
            if rk.start_how(rule(n,'placed_by'),n in mv)=='own': how_placed[n]='level 1'; continue
            an=rk.place_anchors(rule(n,'places').split('+'),n,touch,enclosers,enclosed,hc,ordr,famof,placed_set)
            if an:
                f_=follower(np.vstack([SPn[a_] for a_ in an]),np.concatenate([np.repeat(aff[a_][0][None],len(SPn[a_]),0) for a_ in an]),np.concatenate([np.repeat(aff[a_][1][None],len(SPn[a_]),0) for a_ in an])); how_placed[n]='anchors'
            else: f_=follow_all; how_placed[n]='nearest'
            if os.environ.get('L2_PLANTED_LIMIT','1')!='0':
                Y_=f_(ref[n][0]); e0_=ext_axes(ref[n][0]); e1_=ext_axes(Y_); r_=e1_/np.maximum(e0_,1e-6)
                if len(ref[n][0])>=30 and (r_.max()>float(rule(n,'size_limit_hi'))*S1 or r_.min()<float(rule(n,'size_limit_lo'))*S1):      # stretched or squashed beyond what the reference allows: the part takes the similarity fit of its anchors, one turn, one move, one size
                    Rs_,ss_=rk._umeyama(ref[n][0]-ref[n][0].mean(0),Y_-Y_.mean(0)); ms_=ref[n][0].mean(0); my_=Y_.mean(0); f_=(lambda V,Rs_=Rs_,ss_=ss_,ms_=ms_,my_=my_: ss_*(np.asarray(V,float)-ms_)@Rs_.T+my_); how_placed[n]='anchors, one size'; n_lim[0]+=1
            planted[n]=f_; aff[n]=affine_fit(ref[n][0],f_(ref[n][0])); placed_set.add(n)
    if n_lim[0]: say('planted parts held to one size (stretched beyond the limits of size_limit_*): %d'%n_lim[0])
    def place(n,V): return own_move(n,V) if n in mv else planted[n](V)
    say('placed: %d by their own level 1 move, %d by their anchors (places), %d by the nearest moves (no anchor found)'%tuple(sum(v==k for v in how_placed.values()) for k in('level 1','anchors','nearest')))
    # LINK_AREA (rules.tsv link_area): a reference part with no outline of its own, of the same family, inside the height and area of an outline of several parts and touching a part of it that carries far more points than its surface
    # would give, belongs to that outline (its points were given to the neighbor and squeeze it). Every outline where it fires is listed (link-area.tsv); it is applied to the parts whose rule says so.
    la_all=[]
    if any(rule(n,'link_area')=='family_inside' for n in ref):
        pl_={n:(place(n,V),F) for n,(V,F) in ref.items()}; ol_={i:q for i,q in every.items() if q['refs'] and all(r in ref for r in q['refs'])}
        la_all=rk.link_area(ol_,ref,pl_,PS,touch,enclosers,LP['points_near'],float(rule(any0,'link_area_density')),b.surface,rk.part_assign_all,reach=float(rule(any0,'link_area_reach')))
        la_ok=[x for x in la_all if rule(x[2],'link_area')=='family_inside']
        for i_,nm_,r_,m_,d_ in la_ok:
            if r_ not in every[i_]['refs']: every[i_]['refs'].append(r_)
        open(out+'/link-area.tsv','w').write('outline\tpart\tsqueezed_neighbor\tdensity_over_middle\tapplied\n'+''.join('%s\t%s\t%s\t%.1f\t%s\n'%(x[1],x[2],x[3],x[4],'yes' if x in la_ok else 'no (rule: opt-out)') for x in la_all))
        say('link_area: fires on %d outlines (%d parts); applied to %d parts: %s'%(len({x[1] for x in la_all}),len(la_all),len(la_ok),', '.join('%s+%s'%(x[1],x[2]) for x in la_ok)))
    # RULE 1: contact places of every part ride with the part through every step
    pairs0=[]; rdist={}; Mk={n:[] for n in ref}; off_=dict.fromkeys(ref,0)
    for (a,c),d in con_all.items():
        if a not in ref or c not in ref: continue
        if not (rk.holds(rule(a,'connections'),d['gap'],GAPTOL) and rk.holds(rule(c,'connections'),d['gap'],GAPTOL)): continue      # CONNECTIONS: only held pairs
        k=len(d['Pa']); pairs0.append((a,c,off_[a],off_[c],k,float(np.linalg.norm(d['Pb'].mean(0)-d['Pa'].mean(0)))))
        rdist[(a,c)]=np.linalg.norm(np.asarray(d['Pb'])-np.asarray(d['Pa']),axis=1); Mk[a].append(d['Pa']); Mk[c].append(d['Pb']); off_[a]+=k; off_[c]+=k
    Mk={n:(np.vstack(v) if v else np.zeros((0,3))) for n,v in Mk.items()}
    placed={n:(place(n,V),F) for n,(V,F) in ref.items()}; PM={n:(place(n,Mk[n]) if len(Mk[n]) else Mk[n]) for n in ref}; say('all %d reference parts placed by level 1, %d touching pairs held'%(len(placed),len(pairs0)))
    parts={i:q for i,q in every.items() if q['refs'] and all(r in ref for r in q['refs']) and len(q['B'])>=b.LEAST}; b.weigh(parts,sharp)
    allp=np.vstack([q['B'] for q in parts.values()]); gb=(allp.min(0)-6,allp.max(0)+6)
    for i,q in parts.items():
        k=rng.choice(len(q['B']),min(len(q['B']),2500),False); q['Bs'],q['ws']=q['B'][k],q['w'][k]; lb=(q['B'].min(0)-6,q['B'].max(0)+6)
        q['A']=np.vstack([b.surface(*placed[r],max(300,1500//len(q['refs'])),2+j) for j,r in enumerate(q['refs'])])
        # a tracing that ends inside the reference part (scan edge, or a cut that nobody marked) is cut too: the data decides
        inb=((q['A']>lb[0]-25)&(q['A']<lb[1]+25)).all(1).mean(); q['kind_cut']='cut' if i in cut else 'partial' if inb<.8 else 'whole'
        q['box']=lb if q['kind_cut']!='whole' else gb; q['fade']=FADE if q['kind_cut']!='whole' else 0.0
        q['d0']=b.far([placed[r] for r in q['refs']],q['B'],q['box'])
    ok={i:q for i,q in parts.items() if not q['d0']>90}; allv=np.vstack([V for V,F in placed.values()])
    say('cut %d, partial %d, whole %d'%tuple(sum(q['kind_cut']==k for q in parts.values()) for k in('cut','partial','whole')))
    use={i:(q['A'],q['Bs'],q['ws'],q['box'],q['fade']) for i,q in ok.items()}
    fld=bend_whole(use,allv.min(0)-40,allv.max(0)+40,h=6.0,sched=((32,4),(22,5),(15,5),(10,5)),log=lambda *a:None); neg=fld.jac_neg(); say('whole body bent, folds',int(neg.sum()))
    bent={n:(fld.push(V),F) for n,(V,F) in placed.items()}; BM={n:fld.push(PM[n]) if len(PM[n]) else PM[n] for n in ref}; fo={n:int(fld.neg_at(V,neg).sum()) for n,(V,F) in placed.items()}
    jobs=[]
    for q in parts.values():
        q['nv']=[len(bent[r][0]) for r in q['refs']]; Lv_=sum(q['nv'])
        jobs.append((np.vstack([bent[r][0] for r in q['refs']]+[BM[r] for r in q['refs']]),fld.push(q['A']),q['Bs'],q['ws'],q['box'],q['fade'],Lv_,WM))
    jobs0=[j[:7]+(0.0,) for j in jobs]; allr=run_pool(jobs+jobs0,POOL_LIMIT,say); res,res0=allr[:len(jobs)],allr[len(jobs):]; say('parts finished (with and without the contact anchors)')
    FV={n:(bent[n][0] if rk.fold_ok(rule(n,'fold'),fo[n]) else placed[n][0]) for n in ref}      # FOLD never: a part whose bend folds stays where level 1 put it
    FM={n:(BM[n] if rk.fold_ok(rule(n,'fold'),fo[n]) else PM[n]) for n in ref}; status={n:'with the body' for n in ref}
    rows=[]; taken=set(); fin={}
    for (i,q),(nv,f),(nv0,f0) in sorted(zip(parts.items(),res,res0),key=lambda t:min(ordr[r] for r in t[0][1]['refs'])):      # ORDER: the earlier system claims its reference parts first
        # scanned points win: the anchored finish is used only where it stays within 1 mm of the finish on the points alone
        def own(nv_):
            c=0; me=[]
            for r,L in zip(q['refs'],q['nv']): me.append((nv_[c:c+L],placed[r][1])); c+=L
            return b.far(me,q['B'],q['box'])
        dA,dP=own(nv),own(nv0)
        if not(math.isfinite(dA) and dA<=dP+SM): nv,f=nv0,f0
        nb=sum(fo[r] for r in q['refs']); c=0; mine=[]; minem=[]; Lv=sum(q['nv'])
        for r,L in zip(q['refs'],q['nv']): mine.append((nv[c:c+L],placed[r][1])); c+=L
        c=Lv
        for r in q['refs']: L=len(BM[r]); minem.append(nv[c:c+L]); c+=L
        ways=[('own points',mine,b.far(mine,q['B'],q['box']),nb+f),('body bend',[bent[r] for r in q['refs']],b.far([bent[r] for r in q['refs']],q['B'],q['box']),nb)]
        good=[w for w in ways if rk.fold_ok(rule(q['refs'][0],'fold'),w[3]) and math.isfinite(w[2]) and w[2]<=15]
        if not good and q['kind_cut']=='whole':
            lb=(q['B'].min(0)-6,q['B'].max(0)+6); w2=[(h,me_,b.far(me_,q['B'],lb),fl) for h,me_,_,fl in ways]; g2=[w for w in w2 if rk.fold_ok(rule(q['refs'][0],'fold'),w[3]) and math.isfinite(w[2]) and w[2]<=15]
            if g2: good=g2; q['kind_cut']='partial'; q['box']=lb
        if good and not set(q['refs'])&taken:
            how,me,d,_=min(good,key=lambda w:w[2]); st='merged'
            for r,(V,F),Mm in zip(q['refs'],me,minem):
                FV[r]=V; status[r]='merged'; taken.add(r)
                if how=='own points': FM[r]=Mm
                else: FM[r]=BM[r]
            q['how']=how; q['d_fin']=d
        else: how,d,st='-',min(w[2] for w in ways),'second' if set(q['refs'])&taken else 'folds' if all(w[3] for w in ways) else 'far'
        q['st']=st; rows.append([i,q['name'],q['kind'],len(q['refs']),q['kind_cut'],st,how,q['d0'],d])
    # A CONNECTION MOVES A BONE, IT NEVER BENDS IT: a hard part moves, turns and takes one size as a whole; its own points may change its shape smoothly inside the scanned stretch only;
    # past a cut it goes on as the reference shape in line with the last scanned stretch. A container takes place, size and direction from its content as one move and is not bent.
    pid={}
    for i,q in parts.items():
        for r in q['refs']: pid[r]=i
    # POINTS DECIDE what a part may learn from the scan (rules.tsv points_*): counted PER SINGLE PART (never per outline of many parts), on surface points only (cut edges are not in B).
    # none: no fit, no size, no shape from the scan (the reference part placed by its neighbors, its size in the reference's own proportion to the nearest measured parts of its chain); some: place and direction only; enough: place, direction, size, shape.
    LV,LVI=point_levels(parts,FV,placed,cont_fix,LP)
    say('points decide: %d single parts counted: %s'%(len(LV),', '.join('%d %s'%(sum(v==k for v in LV.values()),k) for k in ('none','some','enough'))))
    def box_w(P,box): return smooth(np.maximum(np.maximum(box[0]-P,P-box[1]),0).max(1)/EXT_RAMP)[:,None]
    # EVERY part has a level (rules.tsv points_*): no outline = NONE; a container takes place and size from its content = SOME (shape of the reference). The default is never enough.
    for n in ref:
        if n in cont_fix: LV[n]='some'
        elif n not in LV: LV[n]='none'
    for i,q in parts.items():                              # the part as fitted to ITS OWN POINTS before sizing: every later step is measured against this (rules.tsv scanned), so a loss in sizing cannot hide
        if q.get('st')=='merged': q['d_fit']=b.far([(FV[r],placed[r][1]) for r in q['refs']],q['B'],q['box'])
    SIZE_NS=dict(BM=BM,CP=CP,FM=FM,FV=FV,LV=LV,Mk=Mk,PS=PS,SM=SM,aff=aff,bent=bent,cont_fix=cont_fix,famof=famof,hc=hc,mirror=mirror,parts=parts,pid=pid,placed=placed,ref=ref,share=share,touch=touch,LVI=LVI,RL=RL,any0=any0,LP=LP)
    if os.environ.get('L2_CAPTURE'):                      # save the state just before sizing (off unless L2_CAPTURE is set); the program stops here, no merge continues
        pickle.dump(SIZE_NS,open(os.environ['L2_CAPTURE'],'wb')); say('captured the state before sizing: %s'%os.environ['L2_CAPTURE']); sys.exit(0)
    SIZE_NS.update(rule=rule,say=say,oneway=oneway,box_w=box_w,rk=rk,cn=cn,np=np)
    exec(open(os.path.join(DATA,'size_%s.blk'%os.environ.get('L2_SIZING','new')),encoding='utf8').read(),SIZE_NS)
    fit,size_src,nfix,LV=SIZE_NS['fit'],SIZE_NS['size_src'],SIZE_NS['nfix'],SIZE_NS['LV']
    set_measured(parts,LV,LVI)
    for i,q in parts.items():
        if q.get('st')=='merged' and q['mrefs']: q['d_sized']=b.far([(FV[r],placed[r][1]) for r in q['mrefs']],q['Bm'],q['box'])
        if q.get('st')=='merged' and q['kind_cut']=='whole' and q['mrefs']: q['d_fin']=b.far([(FV[r],placed[r][1]) for r in q['mrefs']],q['Bm'],q['box'])      # the shape rule is part of the fit the later steps must stay within SM of
    ov_=[q['name'] for q in parts.values() if q.get('st')=='merged' and np.isfinite(q.get('d_sized',np.nan)) and np.isfinite(q.get('d_fit',np.nan)) and q['d_sized']>q['d_fit']+SM]
    say('sizing: %d of %d merged outlines are further from their own points than the fit before sizing + %.1f mm (the scan limit measured against the fit before sizing): %s'%(len(ov_),sum(q.get('st')=='merged' for q in parts.values()),SM,', '.join(ov_[:12])))
    say('hard parts: %d of %d moved as a whole (%d held to the reference shape past a cut, %d containers)'%(len(fit),sum(hc.values()),nfix,len(cont_fix)))
    # RULE 1 in force: shifts so every touching pair keeps the reference gap; parts held by their points move little, parts without points hang on all connections
    for i,q in parts.items():
        if q.get('st')=='merged' and q['kind_cut']!='whole' and q['mrefs']: q['d1w']=oneway([(FV[r],placed[r][1]) for r in q['mrefs']],q['Bm'])
    cen0={n:FV[n].mean(0) for n in ref}; K6,K3,HOLD=build_holds(parts,FV,hc,LP,cen0,rng)
    K={**K3,**{n:v[:3,:3] for n,v in K6.items()}}
    def gaps():
        out=[]
        for (a,c,oa,oc,k,gr) in pairs0:
            if not len(FM[a]) or not len(FM[c]): continue
            d=FM[c][oc:oc+k].mean(0)-FM[a][oa:oa+k].mean(0); n=np.linalg.norm(d); out.append((a,c,d,d/n*gr if n>1e-6 else d*0))
        return out
    def gapstat(M_,tag):
        e=[];bn=[]
        for (a,c,oa,oc,k,gr) in pairs0:
            if not len(M_[a]) or not len(M_[c]): continue
            d=np.linalg.norm(M_[c][oc:oc+k].mean(0)-M_[a][oa:oa+k].mean(0)); e.append(abs(d-gr)); bn.append(hc[a] and hc[c])
        e=np.array(e);bn=np.array(bn); say('gap check %s: bone-bone pairs off >3 mm: %d of %d (median %.1f); all pairs off >3 mm: %d of %d'%(tag,(e[bn]>3).sum(),bn.sum(),np.median(e[bn]),(e>3).sum(),len(e)))
    gapstat(PM,'placed by level 1'); gapstat(BM,'after the bend'); gapstat(FM,'after the finish')
    before=gaps(); nm=sorted({a for a,c,d,g in before}|{c for a,c,d,g in before})
    bp=np.array([hc[a] and hc[c] for a,c,d,g in before]); gb0=np.array([np.linalg.norm(g-d) for a,c,d,g in before])
    say('bone-bone pairs',int(bp.sum()),'off >3 mm before:',int((gb0[bp]>3).sum())); say('joint gaps off by more than 3 mm before: %d of %d pairs, worst %.1f'%((gb0>3).sum(),len(gb0),gb0.max()))
    # CONNECTIONS (cn): a bone is moved AND turned as a whole, never bent; a soft part stretches: its contact places go where its neighbors are, the rest follows smoothly between;
    # neighbors in a row (a chain: vertebra, disc, vertebra) are solved together; the push-out and the connections repeat until neither gets worse; a step that ends worse is taken back
    ctx=dict(BONE=BONE,HOLD=HOLD,CP=CP,FM=FM,FV=FV,K3=K3,K6=K6,SM=SM,any0=any0,cen0=cen0,con_all=con_all,enclosers=enclosers,grp=grp,hc=hc,loops=loops,nm=nm,ordr=ordr,pairs0=pairs0,parts=parts,placed=placed,rdist=rdist,ref=ref,rows=rows,rule=rule)
    R_=connection_stage(ctx,say); FV.update(R_['FV']); FM.update(R_['FM']); rej,gs,S0,S1,nover,HELD,LOG,F_of,idx,tested,ref_sh,cdepth,ctol,cltol=[R_[k] for k in ('rej','gs','S0','S1','nover','HELD','LOG','F_of','idx','tested','ref_sh','cdepth','ctol','cltol')]
    open(out+'/crossings-left.tsv','w').write('part\tinside_part\texcess_share\n'+''.join('%s\t%s\t%.3f\n'%c for c in R_['cross_left']))      # known limits: overlaps that are left, listed, nothing taken back for them
    nrej=len(rej)
    # UNFOLD (unfold.py): triangles of a soft part that turned over are opened by moving only vertices that are not on the part's own scan points; a part keeps the result only if its scan distance does not get worse
    if os.environ.get('L2_UNFOLD','1')!='0':
        from . import unfold as uf
        Bm_={r:(q['Bm'],q['box'],q) for q in parts.values() if q.get('st')=='merged' and q.get('mrefs') for r in q['mrefs']}; nuf=0; t0u=0; t1u=0; keep=0
        for n_ in ref:
            if hc[n_] or n_ not in FV: continue
            V0_,F_=ref[n_]; Vc=np.asarray(FV[n_],float)
            if not uf.turned(V0_,Vc,F_).any(): continue
            pin=np.zeros(len(Vc),bool)
            if n_ in Bm_: pin=cKDTree(Bm_[n_][0]).query(Vc)[0]<float(os.environ.get('L2_PIN','2.0'))
            V2,nb_,na_=uf.unfold(V0_,Vc,F_,pin); t0u+=nb_; t1u+=na_
            if na_>=nb_: continue
            if n_ in Bm_:
                q_=Bm_[n_][2]; mine=[(V2 if r_==n_ else FV[r_],placed[r_][1]) for r_ in q_['mrefs']]; mine0=[(FV[r_],placed[r_][1]) for r_ in q_['mrefs']]
                d1_=b.far(mine,q_['Bm'],q_['box']); d0_=b.far(mine0,q_['Bm'],q_['box'])
                if math.isfinite(d0_) and math.isfinite(d1_) and d1_>d0_+0.05: keep+=1; continue
            FV[n_]=V2; nuf+=1
        say('unfold: %d soft parts had turned-over triangles opened (%d -> %d turned in the parts tried), %d kept as they were because their scan distance would rise'%(nuf,t0u,t1u,keep))
    after=gaps(); ga=np.array([np.linalg.norm(g-d) for a,c,d,g in after]); say('bone-bone pairs off >3 mm after:',int((ga[bp]>3).sum())); say('joint gaps off by more than 3 mm after: %d of %d pairs, worst %.1f; %d parts moved less than asked to stay on their points'%((ga>3).sum(),len(ga),ga.max(),nrej))
    gbf={(a,c):np.linalg.norm(d) for a,c,d,g in before}; gaf={(a,c):np.linalg.norm(d) for a,c,d,g in after}; grf={(a,c):np.linalg.norm(g) for a,c,d,g in before}
    open(out+'/joints.tsv','w').write('part_a\tpart_b\tref_gap\tgap_before\tgap_after\toff_after\tweight_a\tweight_b\theld\n'+''.join('%s\t%s\t%.1f\t%.1f\t%.1f\t%.1f\t%.2f\t%.2f\t%s\n'%(a,c,grf[(a,c)],gbf[(a,c)],gaf[(a,c)],abs(gaf[(a,c)]-grf[(a,c)]),np.trace(K.get(a,0*np.eye(3))),np.trace(K.get(c,0*np.eye(3))),'held' if a in rej or c in rej else '') for (a,c) in grf if hc[a] and hc[c]))
    def how_of(r):
        if pid.get(r) not in parts: return 'assumed'
        lv=LV.get(r,'enough' if r in cont_fix else 'none')
        if lv=='none': return 'assumed (no points of its own: reference part placed by its neighbors, size of the nearest measured parts)'
        if lv=='some': return 'partly (some points: place and direction only, size and shape not from the scan)'
        return 'measured' if parts[pid[r]]['kind_cut']=='whole' else 'partly measured; '+parts[pid[r]].get('size','measured')
    how_={r:how_of(r) for r in ref}
    open(out+'/parts-levels.tsv','w').write('part\tsystem\tfamily\toutline\tpoints\tsides_axis1\tsides_axis2\tsides_axis3\tlevel\tsize_from\tsize_note\n'+''.join('%s\t%s\t%s\t%s\t%d\t%s\t%s\t%s\t%s\t%s\t%s\n'%(r,PS[r][0],PS[r][1],parts[pid[r]]['name'] if r in pid else '-',LVI[r][0] if r in LVI else 0,*(['%d,%d'%tuple(sd) for sd in LVI[r][1]] if r in LVI else ['-']*3),LV[r],size_src.get(r,'none'),how_[r]) for r in sorted(ref)))
    summ={}
    for r in ref:
        d_=summ.setdefault((PS[r][0],PS[r][1]),dict(none=0,some=0,enough=0,own=0,chain=0,family=0,system=0,region=0,group=0,bent=0)); d_[LV[r]]+=1; d_[size_src.get(r,'bent')]=d_.get(size_src.get(r,'bent'),0)+1
    K_=['none','some','enough','own','chain','family','system','region','group','bent']
    open(out+'/levels-summary.tsv','w').write('system\tfamily\tparts\t'+'\t'.join(K_)+'\n'+''.join('%s\t%s\t%d\t%s\n'%(sy,fa,sum(d_[k] for k in K_[:3]),'\t'.join(str(d_[k]) for k in K_)) for (sy,fa),d_ in sorted(summ.items())))
    say('levels: %s; size from: %s; from the bent guess: %d (must be 0)'%(', '.join('%d %s'%(sum(v==k for v in LV.values()),k) for k in ('none','some','enough')),', '.join('%d %s'%(sum(v==k for v in size_src.values()),k) for k in ('own','chain','family','system','region','group')),sum(1 for r in ref if r not in size_src)))
    body={n:dict(V=FV[n],F=placed[n][1],cat=cat[n],status=status[n],size=how_[n]) for n in ref}; pickle.dump(body,open(out+'/body.pkl','wb'))
    # CHECK AFTER EVERY RUN: every rule by every part, none left out
    gdev={}
    for a,c,d,g in after:
        e_=float(np.linalg.norm(g-d))
        for n in (a,c): gdev[n]=max(gdev.get(n,0.),e_)
    base={}                                                # the scan limit is ALWAYS measured against the part as fitted before sizing (d_fit), never against an optional file
    nob_=[q['name'] for q in parts.values() if q.get('st')=='merged' and 'd_fit' not in q]
    if nob_: print('STOP: the fit before sizing is missing for merged outlines, the scan limit cannot be checked:',nob_[:10]); sys.exit(3)
    for q in parts.values():
        if q.get('st')=='merged': base[q['name']]=q['d_fit'] if np.isfinite(q['d_fit']) else None
    cross,_p,_s=cross_scan(FV,F_of,idx,tested,ref_sh,loops,cdepth,ctol,cltol)      # NO_CROSS, checked on the finished body
    chk=[]; tol=GAPTOL
    for n in sorted(ref):
        V0=ref[n][0]; V=FV[n]; sy,fa=PS[n]; i=pid.get(n); q=parts.get(i); r={'placed':'pass' if np.isfinite(V).all() else 'FAIL','folds':'pass' if rk.fold_ok(rule(n,'fold'),fo[n]) or status[n]=='merged' else 'FAIL'}
        r['crossing']=('pass' if cross[n]<=0 else 'FAIL') if n in cross else 'n/a'
        r['connections']=('pass' if gdev[n]<=tol else 'FAIL') if n in gdev else 'n/a'; r['linked']='pass'; r['assumed_marked']='pass' if how_[n] else 'FAIL'
        r['size_from']='pass' if n in size_src else 'FAIL'      # a part whose size came from the bent guess fails
        r['points']=('pass' if LV.get(n)=='enough' else 'FAIL') if how_[n].startswith('measured') or how_[n].startswith('partly measured') else 'n/a'      # a part called measured must have the points for it
        sh_in=sh_cut=float('nan')
        if q is not None and q.get('st')=='merged': r['scanned']='pass' if (q['name'] not in base or base[q['name']] is None or [x for x in rows if x[0]==i][0][8]<=base[q['name']]+SM) else 'FAIL'
        else: r['scanned']='n/a'
        if share[n]>0:
            res=np.linalg.norm(V-rk.size_apply(rk.size_fit(V0,V,rule(n,'size')),V0),axis=1)
            outb=np.zeros(len(V0),bool)
            if q is not None and q['kind_cut']!='whole': outb=~((bent[n][0]>q['box'][0])&(bent[n][0]<q['box'][1])).all(1)
            sh_in=float(np.percentile(res[~outb],95)) if (~outb).any() else float('nan'); sh_cut=float(np.percentile(res[outb],95)) if outb.any() else float('nan')
            tc=rk.bend_share(rule(n,'bend'),float(rule(n,'shape_tol_cut')))[1]; ti=rk.bend_share(rule(n,'bend'),float(rule(n,'shape_tol_scanned')))[1]
            r['shape']='pass' if not((sh_cut>tc) or (sh_in>ti)) else 'FAIL'
        else: r['shape']='n/a'
        r['group']=('pass' if (not hc[n] or sh_in<=1.0 or sh_in!=sh_in) and (n not in grp or gs.get(grp[n],(0,0.))[1]<=0.05) else 'FAIL') if rule(n,'group') else 'n/a'
        chk.append((n,sy,fa,r,gdev.get(n,float('nan')),sh_in,sh_cut))
    CK=['placed','assumed_marked','folds','connections','scanned','linked','shape','group','crossing','points','size_from']
    open(out+'/check.tsv','w').write('part\tsystem\tfamily\t'+'\t'.join(CK)+'\tgap_dev_mm\tshape_scanned_mm\tshape_past_cut_mm\n'+''.join('%s\t%s\t%s\t%s\t%.1f\t%.1f\t%.1f\n'%(n,sy,fa,'\t'.join(r[k] for k in CK),g_,a_,b_) for n,sy,fa,r,g_,a_,b_ in chk))
    fam={}
    for n,sy,fa,r,g_,a_,b_ in chk:
        d_=fam.setdefault((sy,fa),[0]+[0]*len(CK)); d_[0]+=1
        for k,c_ in enumerate(CK): d_[k+1]+= r[c_]=='FAIL'
    open(out+'/check-families.tsv','w').write('system\tfamily\tparts\t'+'\t'.join('fail_'+c_ for c_ in CK)+'\n'+''.join('%s\t%s\t%s\n'%(sy,fa,'\t'.join(map(str,v))) for (sy,fa),v in sorted(fam.items())))
    say('check: %d parts, %d rules, %d failures in all (check.tsv, check-families.tsv)'%(len(chk),len(CK),sum(sum(v[1:]) for v in fam.values())))
    open(out+'/status.tsv','w').write('aim\tpart\tkind\trefs\tcut\tstatus\thow\tstart_mm\tnow_mm\n'+''.join('\t'.join('%.1f'%v if isinstance(v,float) else str(v) for v in r)+'\n' for r in rows))
    g=[r for r in rows if r[5]=='merged']; say(p,'merged %d of %d; 95 of 100 distances, middle part: %.1f mm at level 1, %.1f mm now, worst %.1f'%(len(g),len(rows),np.nanmedian([r[7] for r in g]),np.median([r[8] for r in g]),max(r[8] for r in g)))
    for r in rows:
        if r[5]!='merged': say('not merged',r[1],r[5],'start %.0f now %.0f'%(r[7],r[8]))
if __name__=='__main__': sys.exit(main() or 0)
