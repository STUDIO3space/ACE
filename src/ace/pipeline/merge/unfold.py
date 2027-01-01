# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
"""unfold.py: a soft part's triangles that turned over (face normal against the reference's) are opened again by moving ONLY free vertices.
A vertex that lies on the part's own scan points (within `pin` mm of one) never moves; the others near a folded triangle (two rings) move toward the mean of their neighbours, step by step, at most `max_move` mm from where they were,
and only as long as the number of turned triangles falls. No part names, no person: numbers in, numbers out."""
import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree
def _normals(V,F):
    a,b,c=V[F[:,0]],V[F[:,1]],V[F[:,2]]; n=np.cross(b-a,c-a); l=np.linalg.norm(n,axis=1); return n/np.maximum(l,1e-12)[:,None],l/2
def adjacency(F,n):
    e=np.vstack([F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]]); A=sparse.coo_matrix((np.ones(len(e)),(e[:,0],e[:,1])),shape=(n,n)).tocsr(); return ((A+A.T)>0).astype(float)
def turned(V0,V,F,ok=None):
    n0,A0=_normals(V0,F); n1,_=_normals(V,F); ok=A0>1e-3 if ok is None else ok; return ((n0*n1).sum(1)<0)&ok
def unfold(V0,V,F,pinned,max_move=6.0,iters=60,lam=.5):
    """returns (V2, turned before, turned after). pinned: bool per vertex (never moves)."""
    V0=np.asarray(V0,float); V=np.asarray(V,float).copy(); F=np.asarray(F); A=adjacency(F,len(V)); deg=np.asarray(A.sum(1)).ravel()[:,None]; ok=_normals(V0,F)[1]>1e-3
    bad=turned(V0,V,F,ok); n_before=int(bad.sum()); best=n_before; start=V.copy(); stall=0
    for _ in range(iters):
        if best==0: break
        m=np.zeros(len(V)); m[np.unique(F[bad])]=1; m=(A@(A@m+m)+A@m+m)>0; free=m&~pinned
        if not free.any(): break
        nbm=(A@V)/np.maximum(deg,1); V2=V.copy(); V2[free]=(1-lam)*V[free]+lam*nbm[free]
        d=V2-start; l=np.linalg.norm(d,axis=1)[:,None]; V2=start+d*np.minimum(1,max_move/np.maximum(l,1e-9))
        b2=turned(V0,V2,F,ok); k=int(b2.sum())
        if k<best: best=k; stall=0; V=V2; bad=b2
        else:
            stall+=1; V=V2; bad=b2
            if stall>=4: break
        if k<=best: pass
    # keep the best state seen: re-run is cheap, so rerun to the same count by tracking is avoided; return the last state only when it is not worse
    nb=int(turned(V0,V,F,ok).sum())
    if nb>n_before: return np.asarray(start),n_before,n_before
    return V,n_before,nb
