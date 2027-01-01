"""warp.py: ONE smooth motion for every soft part: a displacement field on a grid over the reference body, as smooth as it can be (second differences)
and pinned where the answer is known (the fitted bones; measured soft parts pull it gently toward their scan points). No part names.
Then by size and shape: a small part moves as one piece with what it lies on."""
import numpy as np, time, pyamg
from concurrent.futures import ThreadPoolExecutor
from scipy import sparse
from scipy.sparse.linalg import cg
from scipy.spatial import cKDTree

class Field:
    def __init__(s, lo, hi, h=8.0, smooth=0.5, reach=None):
        s.h = h; s.lo = lo - 3 * h; s.n = np.ceil((hi + 3 * h - s.lo) / h).astype(int) + 1; nx, ny, nz = s.n
        d1 = lambda n: sparse.diags([-np.ones(n - 1), np.ones(n - 1)], [0, 1], (n - 1, n)); d2 = lambda n: sparse.diags([np.ones(n - 2), -2 * np.ones(n - 2), np.ones(n - 2)], [0, 1, 2], (n - 2, n))
        I = sparse.identity; k = lambda a, b, c: sparse.kron(sparse.kron(a, b, 'csr'), c, 'csr')
        ops = [k(d2(nx), I(ny), I(nz)), k(I(nx), d2(ny), I(nz)), k(I(nx), I(ny), d2(nz)),
               np.sqrt(2) * k(d1(nx), d1(ny), I(nz)), np.sqrt(2) * k(d1(nx), I(ny), d1(nz)), np.sqrt(2) * k(I(nx), d1(ny), d1(nz))]
        K = sum((o.T @ o) for o in ops)
        if reach:      # the pull dies out about `reach` away from where it was measured
            q = (h / reach) ** 2; L = sum(o.T @ o for o in (k(d1(nx), I(ny), I(nz)), k(I(nx), d1(ny), I(nz)), k(I(nx), I(ny), d1(nz)))); K = K + 2 * q * L + q * q * I(nx * ny * nz)
        s.K = (smooth * K).tocsr(); s.U = np.zeros((nx * ny * nz, 3)); s.ml = None; s.pull = 0.0

    def weights(s, X):
        g = (X - s.lo) / s.h; i = np.clip(np.floor(g).astype(int), 0, s.n - 2); f = g - i; nx, ny, nz = s.n
        cols, vals = [], []
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1):
                    cols.append(((i[:, 0] + a) * ny + i[:, 1] + b) * nz + i[:, 2] + c)
                    vals.append((f[:, 0] if a else 1 - f[:, 0]) * (f[:, 1] if b else 1 - f[:, 1]) * (f[:, 2] if c else 1 - f[:, 2]))
        r = np.repeat(np.arange(len(X)), 8)
        return sparse.csr_matrix((np.stack(vals, 1).ravel(), (r, np.stack(cols, 1).ravel())), shape=(len(X), nx * ny * nz))

    def fit(s, X, U, w, tol=1e-4):
        C = s.weights(X); W = sparse.diags(w); A = (s.K + C.T @ W @ C + 1e-8 * sparse.identity(s.K.shape[0])).tocsr(); B = C.T @ (W @ U)
        if s.ml is None or abs(w.sum() - s.pull) > .02 * s.pull:      # made again when the pull on the grid changed, or it no longer fits the problem and every solve crawls; the null space of second differences is every straight-line field: hand it to the multigrid
            nx, ny, nz = s.n; g = np.stack(np.meshgrid(np.linspace(-1, 1, nx), np.linspace(-1, 1, ny), np.linspace(-1, 1, nz), indexing='ij'), -1).reshape(-1, 3)
            s.pull = w.sum(); s.ml = pyamg.smoothed_aggregation_solver(A, B=np.hstack([np.ones((len(g), 1)), g]), max_coarse=200)
        M = [s.ml.aspreconditioner() for _ in range(3)]
        def one(k):
            n = [0]; x, info = cg(A, B[:, k], x0=s.U[:, k], rtol=tol, M=M[k], maxiter=600, callback=lambda _: n.__setitem__(0, n[0] + 1)); return x, (n[0], info)
        with ThreadPoolExecutor(3) as ex: got = list(ex.map(one, range(3)))
        s.U = np.stack([x for x, _ in got], 1); its = [i for _, i in got]
        return its

    def at(s, X):
        return X + s.weights(X) @ s.U
