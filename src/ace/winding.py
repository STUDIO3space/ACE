# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
"""winding: learned line 16. After the standard is built (and mirrored), every part's faces must face out.
usage: python winding.py STD_PARTS.pkl OUT_STD_PARTS.pkl      (refbuild calls fix_std(parts) before it writes)
Closed part (every edge in exactly 2 faces): signed volume must be positive, else the faces are turned.
Open sheet or tube: 'facing out' = sum over faces of area * dot(normal, centre - body axis) (body axis = vertical line through x=0, y = middle of the whole standard);
a mirror pair is settled by its clear side (the other copy is turned to match: mirroring reversed it); where neither side is clear both faces are drawn. Every part is tested, no list of names."""
import sys,pickle,re,numpy as np
def closed(F):
    e=np.sort(np.concatenate([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]),1); _,c=np.unique(e,axis=0,return_counts=True); return bool((c==2).all())
def vol(V,F):
    V=V.astype(np.float64); o=V.mean(0); a,b,c=V[F[:,0]]-o,V[F[:,1]]-o,V[F[:,2]]-o; return float(np.einsum('ij,ij->i',a,np.cross(b,c)).sum()/6)
def outward(V,F,y0):
    V=V.astype(np.float64); a,b,c=V[F[:,0]],V[F[:,1]],V[F[:,2]]; n=np.cross(b-a,c-a); ctr=(a+b+c)/3; r=np.c_[ctr[:,0],ctr[:,1]-y0,np.zeros(len(ctr))]
    return float(np.einsum('ij,ij->i',n,r).sum()), float(np.linalg.norm(n,axis=1).sum()/2)
def fix_std(std):
    P=[s for s in std if s.get('V') is not None]; allv=np.vstack([s['V'][::20] for s in P]); y0=float((allv[:,1].min()+allv[:,1].max())/2)
    by={s['name']:s for s in P}; info={}
    for s in P:
        s['_closed']=closed(s['F']); s['_m']=None if s['_closed'] else outward(s['V'],s['F'],y0)
    rep={'closed_flipped':0,'open_flipped':0,'open_from_twin':0,'open_unclear':0}; flip={}
    for s in P:
        n=s['name']
        if s['_closed']: flip[n]=vol(s['V'],s['F'])<0; rep['closed_flipped']+=int(flip[n]); continue
        m,ar=s['_m']
        if ar>0 and abs(m)>=0.02*ar*max(1.0,np.abs(s['V'][:,0]).mean()): flip[n]=m<0; rep['open_flipped']+=int(flip[n])
    tw=lambda n:(n[:-2]+'_R') if n.endswith('_L') else (n[:-2]+'_L') if n.endswith('_R') else None
    both=[]
    for s in P:
        n=s['name']
        if n in flip: continue
        t=tw(n)
        if t in flip: flip[n]=not flip[t]; rep['open_from_twin']+=int(flip[n])      # a mirror pair is settled by the clear side: the copy turns the other way round (mirroring reversed it)
        else: both.append(n)
    byn={s['name']:s for s in P}
    for n in both: s=byn[n]; s['F']=np.vstack([s['F'],s['F'][:,[0,2,1]]]).astype(s['F'].dtype); rep['open_unclear']+=1      # neither side clear (thin tube): both faces are drawn
    for s in P:
        if flip.get(s['name']): s['F']=s['F'][:,[0,2,1]].copy()
    # last test, pair by pair: a mirror pair that still disagrees (twins that are not exact mirrors) shows both faces of both copies
    def sg(s):
        m,ar=outward(s['V'],s['F'],y0); return 0.0 if ar<=0 or abs(m)<0.02*ar*max(1.0,np.abs(s['V'][:,0]).mean()) else float(np.sign(m))
    for s in P:
        n=s['name']
        if s['_closed'] or not n.endswith('_L') or n[:-2]+'_R' not in byn or byn[n[:-2]+'_R']['_closed']: continue
        t=byn[n[:-2]+'_R']
        if sg(s)!=sg(t):
            for u in (s,t):
                if sg(u)!=0.0: u['F']=np.vstack([u['F'],u['F'][:,[0,2,1]]]).astype(u['F'].dtype); rep['open_unclear']+=1
    for s in P: s.pop('_closed',None); s.pop('_m',None)
    return rep
if __name__=='__main__':
    std=pickle.load(open(sys.argv[1],'rb')); print(fix_std(std)); pickle.dump(std,open(sys.argv[2],'wb'))
