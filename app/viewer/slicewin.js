// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// The real slice in the tap window. The line on it is the cut edge of the 3D part ITSELF, computed here from the mesh on screen,
// never a stored outline: if the model does not fit the picture, you see it.

// cut one part (vertices P, global index list IDX from i0 for ni) by the slice plane -> flat list [px,py,px,py,...] + the 3D points
export function cutPart(P, IDX, i0, ni, sl, out3) {
  const n = sl.normal, d = sl.d, o = sl.o, u = sl.u, v = sl.v;
  const uu = u[0] * u[0] + u[1] * u[1] + u[2] * u[2], vv = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
  const seg = [], pt = [0, 0, 0, 0, 0, 0];
  for (let f = i0; f < i0 + ni; f += 3) {
    const a = IDX[f] * 3, b = IDX[f + 1] * 3, c = IDX[f + 2] * 3;
    const ha = P[a] * n[0] + P[a + 1] * n[1] + P[a + 2] * n[2] - d, hb = P[b] * n[0] + P[b + 1] * n[1] + P[b + 2] * n[2] - d, hc = P[c] * n[0] + P[c + 1] * n[1] + P[c + 2] * n[2] - d;
    if ((ha < 0) === (hb < 0) && (hb < 0) === (hc < 0)) continue;
    let m = 0;
    const edge = (i, hi, j, hj) => {
      if ((hi < 0) === (hj < 0) || m > 3) return;
      const t = hi / (hi - hj);
      for (let k = 0; k < 3; k++) pt[m + k] = P[i + k] + (P[j + k] - P[i + k]) * t;
      m += 3;
    };
    edge(a, ha, b, hb); edge(b, hb, c, hc); edge(c, hc, a, ha);
    if (m !== 6) continue;
    for (const s of [0, 3]) {
      const x = pt[s] - o[0], y = pt[s + 1] - o[1], z = pt[s + 2] - o[2];
      seg.push((x * u[0] + y * u[1] + z * u[2]) / uu, (x * v[0] + y * v[1] + z * v[2]) / vv);
    }
    if (out3) out3.push(...pt);
  }
  return seg;
}

export function makeViewer({ box, img, path, halo, others, counter, prev, next, zoomBtn, onSlice, onTap }) {
  let list = null, k = 0, cut = null, zoom = false, bone = false, of = 0;
  const d = (s) => { let t = ''; for (let a = 0; a < s.length; a += 4) t += `M${s[a].toFixed(1)} ${s[a + 1].toFixed(1)}L${s[a + 2].toFixed(1)} ${s[a + 3].toFixed(1)}`; return t; };
  const url = (s) => (bone && s.url_bone) || s.url;
  function frame(mine) {
    const s = list[k], [w, h] = s.size, ay = Math.hypot(...s.v) / Math.hypot(...s.u);
    box.querySelector('g').setAttribute('transform', `scale(1 ${ay})`);
    let v = [0, 0, w, h];
    if (zoom && mine.length) {
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (let a = 0; a < mine.length; a += 2) { x0 = Math.min(x0, mine[a]); x1 = Math.max(x1, mine[a]); y0 = Math.min(y0, mine[a + 1]); y1 = Math.max(y1, mine[a + 1]); }
      const side = Math.max(48, Math.max(x1 - x0, y1 - y0) * 1.5);
      v = [(x0 + x1) / 2 - side / 2, (y0 + y1) / 2 - side / 2, side, side];
    }
    box.setAttribute('viewBox', [v[0], v[1] * ay, v[2], v[3] * ay].join(' '));
  }
  function draw() {
    const s = list[k], r = cut(s);
    img.setAttribute('href', url(s)); img.setAttribute('width', s.size[0]); img.setAttribute('height', s.size[1]);
    const line = d(r.mine); path.setAttribute('d', line); halo.setAttribute('d', line); others.setAttribute('d', d(r.others));
    counter.textContent = `slice ${s.n} of ${of}`;
    prev.disabled = k <= 0; next.disabled = k >= list.length - 1;
    box.dataset.slice = s.n; box.dataset.segments = r.mine.length / 4;
    frame(r.mine); onSlice(s, r);
    for (const j of [k - 1, k + 1]) if (list[j]) new Image().src = url(list[j]);
  }
  const go = (j) => { if (!list) return; const n = Math.max(0, Math.min(list.length - 1, j)); if (n !== k) { k = n; draw(); } };
  prev.addEventListener('click', () => go(k - 1)); next.addEventListener('click', () => go(k + 1));
  zoomBtn.addEventListener('click', () => { zoom = !zoom; zoomBtn.setAttribute('aria-pressed', zoom); if (list) draw(); });
  let sx = null, sk = 0, moved = false;
  box.addEventListener('pointerdown', (e) => { if (!list) return; box.setPointerCapture(e.pointerId); sx = e.clientX; sk = k; moved = false; });
  box.addEventListener('pointermove', (e) => { if (sx == null) return; const n = Math.round((e.clientX - sx) / 8); if (n) moved = true; go(sk + n); });
  box.addEventListener('pointerup', () => { if (sx == null) return; sx = null; if (!moved) onTap(); });
  box.addEventListener('pointercancel', () => { sx = null; });
  return {
    /** slices: the slices this part crosses, in order; start: index; cutOf(slice) -> {mine, others, ring} */
    show(slices, start, total, cutOf, isBone) { list = slices; k = start; of = total; cut = cutOf; bone = isBone; zoom = false; zoomBtn.setAttribute('aria-pressed', false); draw(); },
    goTo(n) { if (!list) return; const j = list.findIndex((s) => s.n === n); if (j >= 0) { k = j; draw(); } },
    // a picture that is not one of the slices (a side view made from them); previous or next goes back to the slices
    still(href, size, label) { if (!list) return; img.setAttribute('href', href); img.setAttribute('width', size[0]); img.setAttribute('height', size[1]); box.querySelector('g').removeAttribute('transform'); box.setAttribute('viewBox', `0 0 ${size[0]} ${size[1]}`); path.setAttribute('d', ''); halo.setAttribute('d', ''); others.setAttribute('d', ''); counter.textContent = label; prev.disabled = false; next.disabled = false; },
    clear() { list = null; cut = null; img.removeAttribute('href'); path.setAttribute('d', ''); halo.setAttribute('d', ''); others.setAttribute('d', ''); },
    current() { return list ? list[k] : null; },
  };
}
