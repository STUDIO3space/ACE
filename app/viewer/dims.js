// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// dims.js: dimension lines in 3D and on the real slice, for any part that is tapped. Plug-in, no build step.
// Data: dims.json + std_bent.bin made by make_dims.py. Coordinates there are the contract's (x left, y back, z up).
// The host's 3D axes are (x left, y up, z front). See HOOK.md.
const toApp = (p) => [p[0], p[2], -p[1]];
const PAL = {
  dark:  { you: '#ffb000', std: '#6cc4ff', ink: '#f4f1ea', halo: '#0d0f12', ghost: 0x4a86b8, mid: [0.74, 0.72, 0.68], less: [0.20, 0.55, 0.95], more: [0.98, 0.60, 0.05], band: '#ffffff33' },
  paper: { you: '#8a4b00', std: '#005a9e', ink: '#1d1b17', halo: '#fbf8f1', ghost: 0x2f6f9f, mid: [0.66, 0.63, 0.57], less: [0.02, 0.36, 0.66], more: [0.75, 0.40, 0.00], band: '#00000022' },
};
const NS = 'http://www.w3.org/2000/svg';
const el = (tag, at, parent) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); if (parent) parent.appendChild(e); return e; };
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]], add = (a, b) => [a[0] + b[0], a[1] + b[1]], mul = (a, s) => [a[0] * s, a[1] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1], len = (a) => Math.hypot(a[0], a[1]), unit = (a) => mul(a, 1 / (len(a) || 1));
const inBox = (p, b, m = 0) => p[0] > b.x - m && p[0] < b.x + b.w + m && p[1] > b.y - m && p[1] < b.y + b.h + m;
const overlap = (a, b, m = 3) => a.x < b.x + b.w + m && b.x < a.x + a.w + m && a.y < b.y + b.h + m && b.y < a.y + a.h + m;
const segHitsBox = (s, b) => {          // does the segment pass through the box (clip it side by side)
  let t0 = 0, t1 = 1; const x = s[0][0], y = s[0][1], dx = s[1][0] - x, dy = s[1][1] - y;
  for (const [p, q] of [[-dx, x - b.x + 1], [dx, b.x + b.w + 1 - x], [-dy, y - b.y + 1], [dy, b.y + b.h + 1 - y]]) {
    if (p === 0) { if (q < 0) return false; continue; }
    const t = q / p; if (p < 0) { if (t > t1) return false; if (t > t0) t0 = t; } else { if (t < t0) return false; if (t < t1) t1 = t; }
  }
  return true;
};

export const fmt = (v, unit_) => (v == null ? '–' : (Math.abs(v) >= 100 || unit_ === 'mL' && Math.abs(v) >= 100 ? Math.round(v) : v.toFixed(1)));
// every label says what it is
const SHORT = { length: 'length', width: 'width', depth: 'depth', thickness: 'thickest', volume: 'volume', body_width: 'body width', body_ap: 'body depth', canal_ap: 'canal', endplate: 'top plate',
  height_front: 'height, front', height_back: 'height, back', disc_front: 'disc, front', disc_back: 'disc, back', disc_angle: 'disc angle', slip: 'slip', turn: 'turn', curve_side: 'curve', curve_side_chest: 'curve', curve_front: 'side curve' };
const signed = (v, u) => (v > 0 ? '+' : v < 0 ? '−' : '±') + fmt(Math.abs(v), u);
export function words(r) {
  const u = r.unit === '°' ? '°' : ' ' + r.unit;
  const o = { title: r.name, from: r.from_to ? r.from_to : '', you: fmt(r.value, r.unit) + u, lines: [] };
  if (r.quiet) { o.diff = ''; o.range = r.ofStandard ? 'this is the standard body’s own size' : r.low != null ? `usual range ${r.low} to ${r.high}${u}; ${r.group}; ${r.n} people` : r.range_note || 'no normal range found'; return o; }
  if (r.standard != null) {
    o.std = 'standard ' + fmt(r.standard, r.unit) + u;
    o.diff = r.same_within_error ? 'same within measuring error (±' + fmt(r.error) + u + ')' : signed(r.diff, r.unit) + u + (r.diff > 0 ? ' more than' : ' less than') + ' the standard (measuring error ±' + fmt(r.error) + u + ')';
    o.lines.push(r.standard_group);
  } else o.diff = 'no standard value for this measure';
  if (r.low != null) o.range = `usual range ${r.low} to ${r.high}${u} (${r.how_range}); ${r.group}; ${r.n} people. ` + (r.outside_range ? 'This one is outside it. Outside is not by itself worse.' : 'This one is inside it.');
  else o.range = r.range_note || 'no normal range found';
  if (r.other_side) o.side = r.other_side.same_within_error ? `left and right: same within measuring error` : `this side is ${signed(r.other_side.diff, r.unit)}${u} against the ${r.other_side.side}. The two sides are often not alike.`;
  return o;
}

export async function createDims({ THREE, scene, camera, renderer, overlay, base = 'data/', requestRender = () => {}, occluders = () => [], theme = () => 'dark', onPick = () => {}, onChange = () => {}, avoid = () => [] }) {
  const need = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(u + ' ' + r.status); return r; };
  const [data, head, bin] = await Promise.all([need(base + 'dims.json').then((r) => r.json()), need(base + 'std_bent.bin.json').then((r) => r.json()), need(base + 'std_bent.bin').then((r) => r.arrayBuffer())]);
  const svg = el('svg', { class: 'dims-svg', width: '100%', height: '100%' }, overlay);
  svg.style.cssText = 'position:absolute;inset:0;overflow:hidden;pointer-events:none;touch-action:none';
  const measure = document.createElement('canvas').getContext('2d');
  const textW = (t, size, bold) => { measure.font = `${bold ? 600 : 400} ${size}px -apple-system, system-ui, sans-serif`; return measure.measureText(t).width; };
  let part = null, page = 0, list = [], group = null, samples = [], solo = null, layoutInfo = { boxes: [], lines: [] };
  const P3 = () => PAL[theme()] || PAL.dark;

  // ------------------------------------------------------------ the two shapes of the tapped part
  function shapes(pid) {
    const h = head[pid]; if (!h) return null;
    let o = h.off; const take = (T, n) => { const a = new T(bin.slice(o, o + n * 4)); o += n * 4; return a; };
    const sv = take(Float32Array, h.std_nv * 3), sf = take(Uint32Array, h.std_nf * 3), v = take(Float32Array, h.nv * 3), f = take(Uint32Array, h.nf * 3), d = take(Float32Array, h.nv);
    const geo = (pos, idx) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setIndex(new THREE.BufferAttribute(idx, 1)); g.computeVertexNormals(); return g; };
    return { std: geo(sv, sf), you: geo(v, f), dist: d, v };
  }
  function build() {
    clear3d(); samples = [];
    const s = part && shapes(part); if (!s) return;
    group = new THREE.Group(); group.name = 'dims'; const c = P3(), info = data.parts[part];
    if (info.state === 'scan' && info.far) {
      const col = new Float32Array(s.dist.length * 3), sc = info.far.scale;
      // distances in the file are true millimetres; the colour runs from "inside the standard" to "outside it"
      for (let i = 0; i < s.dist.length; i++) { const t = Math.max(-1, Math.min(1, s.dist[i] / sc)), to = t < 0 ? c.less : c.more; for (let a = 0; a < 3; a++) col[i * 3 + a] = c.mid[a] + (to[a] - c.mid[a]) * Math.abs(t); }
      s.you.setAttribute('color', new THREE.BufferAttribute(col, 3).convertSRGBToLinear ? new THREE.BufferAttribute(col, 3).convertSRGBToLinear() : new THREE.BufferAttribute(col, 3));
    }
    const you = new THREE.Mesh(s.you, new THREE.MeshLambertMaterial({ vertexColors: !!s.you.getAttribute('color'), color: s.you.getAttribute('color') ? 0xffffff : 0xb9b3a6, side: THREE.DoubleSide }));
    const std = new THREE.Mesh(s.std, new THREE.MeshLambertMaterial({ color: c.ghost, transparent: true, opacity: 0.34, depthWrite: false, side: THREE.FrontSide }));
    std.renderOrder = 3; you.userData.pid = part; group.add(you, std); group.userData = { you, std }; scene.add(group);
    const n = s.v.length / 3, step = Math.max(1, Math.floor(n / 350));
    for (let i = 0; i < n; i += step) samples.push(new THREE.Vector3(s.v[i * 3], s.v[i * 3 + 1], s.v[i * 3 + 2]));
  }
  function clear3d() { if (!group) return; group.traverse((m) => { if (m.geometry) { m.geometry.dispose(); m.material.dispose(); } }); scene.remove(group); group = null; }

  // ------------------------------------------------------------ what is shown
  const rowsOf = (pid) => data.dims.filter((r) => r.parts.includes(pid)).sort((a, b) => (a.kind === 'volume') - (b.kind === 'volume') || b.priority - a.priority);
  const pages = () => Math.max(1, Math.ceil(list.length / 3));
  // the app's view buttons: 'compare' (both, with differences), 'scan' and 'images' (the person's sizes alone), 'standard' (the standard's alone)
  let mode = 'compare';
  function asMode(r) {
    if (mode === 'compare') return r;
    const bare = { ...r, standard: null, points_standard: null, other_side: null, quiet: true };
    if (mode !== 'standard') return bare;
    if (r.standard == null || (r.kind === 'line' && !r.points_standard)) return null;     // an angle or gap with no standard points is not drawn
    if (r.kind === 'arc') return null;
    return { ...bare, value: r.standard, points: r.points_standard || r.points, axis: r.axis_standard || r.axis, low: null, error: null, view: null, ofStandard: true };
  }
  const shown = () => (solo ? [solo] : list.slice(page * 3, page * 3 + 3)).map(asMode).filter(Boolean);
  function dress() {
    if (!group) return; const { you, std } = group.userData;
    you.visible = mode !== 'standard'; std.visible = mode === 'compare' || mode === 'standard';
    std.material.opacity = mode === 'standard' ? 1 : 0.34; std.material.transparent = mode !== 'standard'; std.material.depthWrite = mode === 'standard';
    const col = mode === 'compare' && !!you.geometry.getAttribute('color'); you.material.vertexColors = col; you.material.color.set(col ? 0xffffff : 0xb9b3a6); you.material.needsUpdate = std.material.needsUpdate = true;
  }
  function setMode(m) { mode = m; solo = null; dress(); depthKey = ''; onChange(state()); requestRender(); }
  function select(pid) {
    part = pid && data.parts[pid] ? pid : null; page = 0; solo = null; list = part ? rowsOf(part) : [];
    build(); dress(); onChange(state()); requestRender();
  }
  function step(d = 1) { if (!list.length) return; solo = null; page = (page + d + pages()) % pages(); onChange(state()); requestRender(); }
  // the other parts the shown lines reach to, so the host can show them
  const near = () => [...new Set(shown().flatMap((r) => r.parts))].filter((p) => p !== part);
  const state = () => ({ near: near(), part,info: part ? data.parts[part] : null, rows: shown(), page, pages: pages(), total: list.length, data });

  // ------------------------------------------------------------ occlusion: a small depth picture of the others
  const RW = 300; let rt = null, depth = null, depthKey = '', dsize = [1, 1];
  const depthMat = new THREE.ShaderMaterial({ side: THREE.DoubleSide,
    vertexShader: 'varying float vd; void main(){ vec4 m = modelViewMatrix * vec4(position,1.0); vd = -m.z; gl_Position = projectionMatrix * m; }',
    fragmentShader: 'varying float vd; void main(){ float v = clamp(vd/8000.0, 0.0, 0.99999); vec3 e = fract(v * vec3(1.0, 255.0, 65025.0)); e -= e.yzz * vec3(1.0/255.0, 1.0/255.0, 0.0); gl_FragColor = vec4(e, 1.0); }' });
  function readDepth(W, H) {
    const objs = [...occluders()]; if (group) objs.push(group.userData.you);
    const key = [part, W, H, ...camera.matrixWorld.elements.map((x) => x.toFixed(2)), camera.projectionMatrix.elements[0].toFixed(4), objs.length].join();
    if (key === depthKey) return; depthKey = key;
    const w = RW, h = Math.max(1, Math.round(RW * H / W));
    if (!rt || rt.width !== w || rt.height !== h) { rt && rt.dispose(); rt = new THREE.WebGLRenderTarget(w, h, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }); depth = new Uint8Array(w * h * 4); }
    dsize = [w, h];
    const tmp = new THREE.Scene(), put = [];
    for (const o of objs) { if (!o.visible) continue; const m = new THREE.Mesh(o.geometry, depthMat); m.matrixAutoUpdate = false; o.updateWorldMatrix(true, false); m.matrix.copy(o.matrixWorld); tmp.add(m); put.push(m); }
    const prev = renderer.getRenderTarget(), col = renderer.getClearColor(new THREE.Color()), a = renderer.getClearAlpha();
    renderer.setRenderTarget(rt); renderer.setClearColor(0xffffff, 1); renderer.clear(); renderer.render(tmp, camera);
    renderer.readRenderTargetPixels(rt, 0, 0, w, h, depth); renderer.setRenderTarget(prev); renderer.setClearColor(col, a);
  }
  function hidden(pt, W, H) {          // pt = {s:[x,y], d: distance from the camera plane}
    if (!depth) return false;
    const x = Math.round(pt.s[0] / W * (dsize[0] - 1)), y = Math.round((1 - pt.s[1] / H) * (dsize[1] - 1));
    if (x < 0 || y < 0 || x >= dsize[0] || y >= dsize[1]) return false;
    const i = (y * dsize[0] + x) * 4; if (depth[i] === 255 && depth[i + 1] === 255) return false;
    const d = (depth[i] / 255 + depth[i + 1] / 65025 + depth[i + 2] / 16581375) * 8000;
    return d < pt.d - 4;
  }

  // ------------------------------------------------------------ drawing and label placing, every frame
  const v3 = new THREE.Vector3(), v4 = new THREE.Vector3();
  function project(app, W, H) { v3.set(...app); v4.copy(v3).applyMatrix4(camera.matrixWorldInverse); const d = -v4.z; v3.project(camera); return { s: [(v3.x + 1) / 2 * W, (1 - v3.y) / 2 * H], d, w: app }; }
  const mix = (A, B, t) => ({ s: [A.s[0] + (B.s[0] - A.s[0]) * t, A.s[1] + (B.s[1] - A.s[1]) * t], d: A.d + (B.d - A.d) * t });
  const W3 = (p) => toApp(p);

  function update() {
    svg.textContent = ''; layoutInfo = { boxes: [], lines: [], rows: [] };
    if (!part) return;
    const W = overlay.clientWidth, H = overlay.clientHeight; if (!W || !H) return;
    camera.updateMatrixWorld(); readDepth(W, H);
    const c = P3(), info = data.parts[part];
    const hull = samples.map((p) => { v3.copy(p).project(camera); return [(v3.x + 1) / 2 * W, (1 - v3.y) / 2 * H]; });
    if (!hull.length) return;
    const bb = hull.reduce((b, p) => [Math.min(b[0], p[0]), Math.min(b[1], p[1]), Math.max(b[2], p[0]), Math.max(b[3], p[1])], [1e9, 1e9, -1e9, -1e9]);
    const centre = [(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2];
    const boxes = avoid().map((b) => ({ ...b })), fixed = boxes.length, lines = [], texts = [];
    const L = (a, b, color, w = 1.4, dash = '', op = 1, row = null) => lines.push({ a, b, color, w, dash, op, row });
    const tick = (p, dir, color, row) => { const t = unit(add(unit(dir), [-unit(dir)[1], unit(dir)[0]])); L({ s: sub(p.s, mul(t, 5)), d: p.d }, { s: add(p.s, mul(t, 5)), d: p.d }, color, 2.2, '', 1, row); };
    const free = (b, segs) => {
      let bad = 0;
      if (b.x < 3 || b.y < 3 || b.x + b.w > W - 3 || b.y + b.h > H - 3) bad += 1000;
      for (const o of boxes) if (overlap(o, b)) bad += 500;
      for (const l of lines) if (l.a && segHitsBox([l.a.s, l.b.s], b)) bad += 4;
      for (const s of segs) for (const o of boxes) if (segHitsBox(s, o)) bad += 60;
      return bad;
    };
    const textOf = (r) => {
      const u = r.unit === '°' ? '°' : ' ' + r.unit;
      const one = fmt(r.value, r.unit) + u;
      const two = r.quiet ? (r.ofStandard ? 'standard' : '') : r.standard == null ? (info.state === 'scan' ? 'no standard value' : 'not compared') : r.same_within_error ? `std ${fmt(r.standard, r.unit)} · same` : `std ${fmt(r.standard, r.unit)} · ${signed(r.diff, r.unit)}`;
      const cap = SHORT[r.key] || r.name;
      return { cap, one, two, w: Math.ceil(Math.max(textW(one, 14, true), textW(two, 11.5), textW(cap, 10.5))) + 10, h: 43 };
    };
    const label = (b, r, t) => { boxes.push(b); texts.push({ b, r, t }); };
    // if no tidy place is left: the nearest free spot, joined back with a thin leader
    const anywhere = (t, at) => {
      let best = null;
      for (let y = 4; y < H - t.h - 3; y += 14) for (let x = 4; x < W - t.w - 3; x += 14) {
        const b = { x, y, w: t.w, h: t.h }, q = free(b, []) * 100 + Math.hypot(x + t.w / 2 - at[0], y + t.h / 2 - at[1]) + (overlap(b, { x: bb[0], y: bb[1], w: bb[2] - bb[0], h: bb[3] - bb[1] }, 0) ? 140 : 0);
        if (!best || q < best.q) best = { q, b };
      }
      return best && best.b;
    };
    const rows = shown(); let k = 0;
    for (const r of rows) {
      if (r.kind === 'line') {
        const p = r.points.map((q) => project(W3(q), W, H));
        const ax = project(W3(r.points[0].map((q, i) => q + r.axis[i] * 20)), W, H);
        let a = sub(ax.s, p[0].s); if (len(a) < 1e-6) a = [1, 0];
        a = unit(a);
        const along = dot(sub(p[1].s, p[0].s), a), endOn = Math.abs(along) < 14;
        const t = textOf(r);
        if (endOn) { t.two += ' · end on'; t.w = Math.max(t.w, Math.ceil(textW(t.two, 11.5)) + 10); }
        let best = null;
        for (const side of [1, -1]) for (let lv = 0; lv < 6; lv++) {
          let n = [-a[1] * side, a[0] * side];
          const reach = Math.max(...hull.map((h) => dot(sub(h, p[0].s), n)), dot(sub(p[1].s, p[0].s), n), 0);
          const off = reach + 14 + lv * 24;
          const q0 = add(p[0].s, mul(n, off)), q1 = add(q0, mul(a, along)), m = mul(add(q0, q1), 0.5);
          const fits = Math.abs(a[0]) * t.w + Math.abs(a[1]) * t.h + 16 < Math.abs(along);
          const places = fits ? [m] : [add(m, mul(n, Math.abs(n[0]) * t.w / 2 + Math.abs(n[1]) * t.h / 2 + 4)), add(q1, mul(a, Math.sign(along || 1) * (Math.abs(a[0]) * t.w / 2 + Math.abs(a[1]) * t.h / 2 + 8))), add(q0, mul(a, -Math.sign(along || 1) * (Math.abs(a[0]) * t.w / 2 + Math.abs(a[1]) * t.h / 2 + 8)))];
          places.forEach((at, j) => {
            const b = { x: at[0] - t.w / 2, y: at[1] - t.h / 2, w: t.w, h: t.h };
            const score = free(b, [[q0, q1], [p[0].s, q0], [p[1].s, q1]]) * 100 + off + j * 6 + (side < 0 ? 4 : 0) + (dot(n, sub(p[0].s, centre)) < 0 ? 40 : 0);
            if (!best || score < best.score) best = { score, n, off, q0, q1, b };
          });
        }
        const { n, q0, q1 } = best; let b = best.b;
        if (free(b, []) >= 500) b = anywhere(t, mul(add(q0, q1), 0.5)) || b;
        const Q0 = { s: q0, d: p[0].d }, Q1 = { s: q1, d: p[1].d };
        for (const [P, Q] of [[p[0], Q0], [p[1], Q1]]) { const d = unit(sub(Q.s, P.s)); L(mix(P, Q, Math.min(0.5, 3 / (len(sub(Q.s, P.s)) || 1))), { s: add(Q.s, mul(d, 7)), d: Q.d }, c.you, 0.9, '', 0.9, r); }
        L(Q0, Q1, c.you, 1.6, '', 1, r); if (!endOn) { tick(Q0, a, c.you, r); tick(Q1, a, c.you, r); }
        const bm = [b.x + b.w / 2, b.y + b.h / 2], lm = mul(add(q0, q1), 0.5);
        if (Math.abs(dot(sub(bm, lm), n)) > 30 || Math.abs(dot(sub(bm, lm), a)) > Math.abs(along) / 2 + t.w) L({ s: lm, d: p[0].d }, { s: bm, d: p[0].d }, c.you, 0.8, '2 3', 0.8, r);
        label(b, r, t);
        for (const P of p) lines.push({ dot: P, color: c.you, row: r });
        if (r.points_standard) {
          const s = r.points_standard.map((q) => project(W3(q), W, H));
          const sa = project(W3(r.points_standard[0].map((q, i) => q + r.axis_standard[i] * 20)), W, H);
          let u = unit(sub(sa.s, s[0].s)); if (dot(u, a) < 0) u = mul(u, -1);
          const al = dot(sub(s[1].s, s[0].s), u);
          // beside the person's line: same side, a little further out
          const t0 = add(mul(add(q0, q1), 0.5), mul(n, 9)), r0 = sub(t0, mul(u, al / 2)), r1 = add(t0, mul(u, al / 2));
          const R0 = { s: r0, d: s[0].d }, R1 = { s: r1, d: s[1].d };
          for (const [P, Q] of [[s[0], R0], [s[1], R1]]) L(P, Q, c.std, 0.7, '2 4', 0.45, r);
          L(R0, R1, c.std, 1.6, '', 1, r); if (Math.abs(al) >= 14) { tick(R0, u, c.std, r); tick(R1, u, c.std, r); }
          for (const P of s) lines.push({ dot: P, color: c.std, hollow: true, row: r });
        }
        k++;
      } else if (r.kind === 'arc') {
        const p = r.points.map((q) => project(W3(q), W, H));
        const u1 = unit(sub(p[1].s, p[0].s)), u2 = unit(sub(p[3].s, p[2].s));
        for (const [A, B] of [[p[0], p[1]], [p[2], p[3]]]) { const e = sub(B.s, A.s); L({ s: sub(A.s, mul(e, 0.15)), d: A.d }, { s: add(B.s, mul(e, 0.15)), d: B.d }, c.you, 1.6, '', 1, r); }
        const t = textOf(r), R = 34;
        let best = null;
        for (const side of [1, -1]) for (let lv = 0; lv < 5; lv++) {
          const e = mul(u1, side);
          const reach = Math.max(...hull.map((h) => dot(sub(h, centre), e)), 0);
          const mid = mul(add(add(p[0].s, p[1].s), add(p[2].s, p[3].s)), 0.25);
          const V = add(mid, mul(e, reach + 14 + lv * 26));
          const at = add(V, mul(e, R + 4 + Math.abs(e[0]) * t.w / 2 + Math.abs(e[1]) * t.h / 2));
          const b = { x: at[0] - t.w / 2, y: at[1] - t.h / 2, w: t.w, h: t.h };
          const score = free(b, [[V, add(V, mul(e, R))]]) * 100 + reach + lv * 26;
          if (!best || score < best.score) best = { score, V, e, b, mid };
        }
        let { V, e, b, mid } = best; if (free(b, []) >= 500) b = anywhere(t, V) || b;
        const d1 = e, d2raw = dot(u2, u1) < 0 ? mul(u2, -1) : u2, d2 = mul(d2raw, Math.sign(dot(e, u1)) || 1);
        const P = (d, rr) => ({ s: add(V, mul(d, rr)), d: p[0].d });
        L(P(d1, -6), P(d1, R + 8), c.you, 1.2, '', 1, r); L(P(d2, 0), P(d2, R + 8), c.you, 1.2, '', 1, r);
        L({ s: mid, d: p[0].d }, P(d1, -6), c.you, 0.8, '2 3', 0.7, r);
        const a1 = Math.atan2(d1[1], d1[0]); let da = Math.atan2(d2[1], d2[0]) - a1; while (da > Math.PI) da -= 2 * Math.PI; while (da < -Math.PI) da += 2 * Math.PI;
        const arc = (from, sweep, rr, color) => { for (let i = 0; i < 10; i++) { const x = from + sweep * i / 10, y = from + sweep * (i + 1) / 10; L(P([Math.cos(x), Math.sin(x)], rr), P([Math.cos(y), Math.sin(y)], rr), color, 1.8, '', 1, r); } };
        arc(a1, da, R - 6, c.you);
        if (r.standard != null && Math.abs(r.value) > 0.3) {
          // the standard's angle from the same first leg, turning the same way for the same sign
          const ds = da * Math.max(-8, Math.min(8, r.standard / r.value));
          L(P([Math.cos(a1 + ds), Math.sin(a1 + ds)], 0), P([Math.cos(a1 + ds), Math.sin(a1 + ds)], R + 8), c.std, 1.2, '3 3', 1, r); arc(a1, ds, R + 2, c.std);
        }
        label(b, r, t);
        for (const q of p) lines.push({ dot: q, color: c.you, row: r });
        k++;
      } else if (r.kind === 'volume') {
        const u = ' ' + r.unit, one = fmt(r.value, r.unit) + u, two = r.quiet ? (r.ofStandard ? 'standard' : '') : r.standard == null ? 'volume' :r.same_within_error ? `std ${fmt(r.standard, r.unit)} · same` : `std ${fmt(r.standard, r.unit)} · ${signed(r.diff, r.unit)}`;
        const t = { cap: 'volume', one, two, w: Math.ceil(Math.max(textW(one, 14, true), textW(two, 11.5))) + 24, h: 57, bar: true };
        let best = null;
        for (const x of [bb[2] + 12, bb[0] - t.w - 12, bb[2] + 40, bb[0] - t.w - 40, W - t.w - 6, 6]) for (const y of [centre[1] - t.h / 2, bb[1], bb[3] - t.h, bb[3] + 12, bb[1] - t.h - 12, H - t.h - 6]) {
          const b = { x, y, w: t.w, h: t.h }, q = free(b, []) * 100 + Math.hypot(x + t.w / 2 - centre[0], y - centre[1]) * 0.2;
          if (!best || q < best.q) best = { q, b };
        }
        label(free(best.b, []) >= 500 ? anywhere(t, centre) || best.b : best.b, r, t);
      }
    }
    if (mode === 'compare' && info.far && info.state === 'scan' && !solo && info.far.mm > 0) {
      const p = project(W3(info.far.point), W, H);
      lines.push({ ring: p, color: c.ink });
    }
    // lines: in short pieces, so a piece under any text is left out and a piece behind a part is drawn faint
    const g = el('g', {}, svg);
    for (const l of lines) {
      if (l.dot) { if (!boxes.some((b) => inBox(l.dot.s, b, 2))) el('circle', { cx: l.dot.s[0], cy: l.dot.s[1], r: 2.6, fill: l.hollow ? c.halo : l.color, stroke: l.color, 'stroke-width': 1.3, opacity: hidden(l.dot, W, H) ? 0.4 : 1 }, g); continue; }
      if (l.ring) { if (!boxes.some((b) => inBox(l.ring.s, b, 8))) { el('circle', { cx: l.ring.s[0], cy: l.ring.s[1], r: 7, fill: 'none', stroke: c.halo, 'stroke-width': 4 }, g); el('circle', { cx: l.ring.s[0], cy: l.ring.s[1], r: 7, fill: 'none', stroke: l.color, 'stroke-width': 1.6, opacity: hidden(l.ring, W, H) ? 0.45 : 1 }, g); } continue; }
      const L2 = len(sub(l.b.s, l.a.s)), n = Math.max(1, Math.min(90, Math.ceil(L2 / 4)));
      let run = null;
      const flush = () => { if (!run) return; const at = { x1: run.a[0], y1: run.a[1], x2: run.b[0], y2: run.b[1], 'stroke-linecap': 'round' }; if (!l.dash && !run.f) el('line', { ...at, stroke: c.halo, 'stroke-width': l.w + 2.4, opacity: 0.8 }, g); el('line', { ...at, stroke: l.color, 'stroke-width': l.w, opacity: run.f ? 0.35 * l.op : l.op, 'stroke-dasharray': run.f ? '2 3' : l.dash }, g); run = null; };
      for (let i = 0; i < n; i++) {
        const A = mix(l.a, l.b, i / n), B = mix(l.a, l.b, (i + 1) / n);
        if (boxes.some((b) => inBox(A.s, b, 1.5) || inBox(B.s, b, 1.5) || inBox(mix(A, B, 0.5).s, b, 1.5))) { flush(); continue; }
        const f = hidden(mix(A, B, 0.5), W, H);
        if (run && run.f !== f) flush();
        if (run) run.b = B.s; else run = { a: A.s, b: B.s, f };
      }
      flush();
      layoutInfo.lines.push([l.a.s, l.b.s]);
    }
    for (const { b, r, t } of texts) {
      const tg = el('g', { 'data-key': r.key }, svg); tg.style.pointerEvents = 'auto'; tg.style.cursor = 'pointer';
      el('rect', { x: b.x, y: b.y, width: b.w, height: b.h, rx: 4, fill: c.halo, opacity: 0.86, stroke: solo === r ? c.you : 'none' }, tg);
      const cx = b.x + b.w / 2 + (t.bar ? 7 : 0);
      el('text', { x: cx, y: b.y + 12, fill: c.ink, 'font-size': 10.5, 'text-anchor': 'middle', opacity: 0.85 }, tg).textContent = t.cap;
      el('text', { x: cx, y: b.y + (t.bar ? 29 : 26), fill: c.you, 'font-size': 14, 'font-weight': 600, 'text-anchor': 'middle' }, tg).textContent = t.one;
      el('text', { x: cx, y: b.y + (t.bar ? 46 : 39),fill: r.standard == null ? c.ink : c.std, 'font-size': 11.5, 'text-anchor': 'middle' }, tg).textContent = t.two;
      if (t.bar) {
        const top = Math.max(r.value, r.standard || 0, r.high || 0) * 1.1 || 1, y = (v) => b.y + 52 - 36 * v / top, x = b.x + 4;
        el('rect', { x, y: b.y + 16,width: 9, height: 36, fill: 'none', stroke: c.ink, 'stroke-width': 0.8 }, tg);
        if (r.low != null) el('rect', { x: x - 2, y: y(r.high), width: 13, height: Math.max(1, y(r.low) - y(r.high)), fill: c.band }, tg);
        el('rect', { x: x + 1.5, y: y(r.value), width: 6, height: b.y + 52 - y(r.value), fill: c.you }, tg);
        if (r.standard != null) el('line', { x1: x - 3, x2: x + 12, y1: y(r.standard), y2: y(r.standard), stroke: c.std, 'stroke-width': 2.2 }, tg);
      }
      tg.addEventListener('pointerup', (e) => { e.stopPropagation(); onPick(r); });
      layoutInfo.boxes.push(b); layoutInfo.rows.push(r.key);
    }
    layoutInfo.fixed = fixed; layoutInfo.size = [W, H];
  }

  // ------------------------------------------------------------ the same dimension on the real picture
  /** which picture shows row r best: {view} (side view made from the slices) or {slice: number} */
  const sliceFor = (r) => (r.view ? { view: r.view } : { slice: r.slice });
  /** draw row r into g, a group in the picture's pixel coordinates. sl = {origin,u,v,size} in the contract's mm.
      px = screen pixels per picture pixel. Returns the picture-pixel points (for zooming). */
  function drawOnSlice(g, sl, r, px = 1) {
    g.textContent = ''; if (r.ofStandard) return { points: [], label: '', offPlane: 0, hit: g };   // the standard body has no scan pictures
    const c = PAL.dark,uu = sl.u.reduce((s, x) => s + x * x, 0), vv = sl.v.reduce((s, x) => s + x * x, 0);
    const n = [sl.u[1] * sl.v[2] - sl.u[2] * sl.v[1], sl.u[2] * sl.v[0] - sl.u[0] * sl.v[2], sl.u[0] * sl.v[1] - sl.u[1] * sl.v[0]], nl = Math.hypot(...n);
    const on = (p) => { const d = p.map((x, i) => x - sl.origin[i]); return { s: [d.reduce((s, x, i) => s + x * sl.u[i], 0) / uu, d.reduce((s, x, i) => s + x * sl.v[i], 0) / vv], off: d.reduce((s, x, i) => s + x * n[i], 0) / nl / (data.place_scale || 1) }; };
    const k = 1 / px;
    const line = (a, b, color, w, dash = '') => { el('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: '#000', 'stroke-width': (w + 2.4) * k, opacity: 0.75 }, g); el('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: color, 'stroke-width': w * k, 'stroke-dasharray': dash ? dash.split(' ').map((x) => x * k).join(' ') : '' }, g); };
    const end = (P, color) => el('circle', { cx: P.s[0], cy: P.s[1], r: 3.4 * k, fill: Math.abs(P.off) > 4 ? '#000' : color, stroke: color, 'stroke-width': 1.4 * k }, g);
    const out = [];
    const draw = (pts, axis, color, dash, offset) => {
      const P = pts.map(on);
      if (r.kind === 'arc') { for (const [A, B] of [[P[0], P[1]], [P[2], P[3]]]) { line(A.s, B.s, color, 1.8, dash); end(A, color); end(B, color); } out.push(...P.map((p) => p.s)); return P; }
      const a = unit([axis.reduce((s, x, i) => s + x * sl.u[i], 0) / uu, axis.reduce((s, x, i) => s + x * sl.v[i], 0) / vv]);
      const along = dot(sub(P[1].s, P[0].s), a), nn = [-a[1], a[0]];
      const q0 = add(P[0].s, mul(nn, offset * k)), q1 = add(q0, mul(a, along));
      line(P[0].s, q0, color, 0.9, dash); line(P[1].s, q1, color, 0.9, dash); line(q0, q1, color, 1.8, dash);
      const t = mul(unit(add(a, nn)), 5 * k); for (const q of [q0, q1]) line(sub(q, t), add(q, t), color, 2.2);
      for (const p of P) end(p, color);
      out.push(P[0].s, P[1].s, q0, q1); return P;
    };
    const P = draw(r.points, r.axis, c.you, '', 14);
    if (r.points_standard) draw(r.points_standard, r.axis_standard, c.std, '4 3', 25);
    const u = r.unit === '°' ? '°' : ' ' + r.unit, off = Math.max(...P.map((p) => Math.abs(p.off)));
    return { points: out, label: fmt(r.value, r.unit) + u, offPlane: off > 4 ? Math.round(off) : 0, hit: g };
  }
  /** the way to look at row r so its line lies flat before the eye: unit vector from the target to the camera (host axes) */
  function faceOn(r) {
    const P = r.points.map(toApp), V = (a, b) => new THREE.Vector3(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    let n;
    if (r.about) n = new THREE.Vector3(...toApp(r.about));
    else {
      const a = new THREE.Vector3(...toApp(r.axis)).normalize(); const up = new THREE.Vector3(0, 1, 0);
      n = Math.abs(a.dot(up)) > 0.6 ? new THREE.Vector3(1, 0, 0) : Math.abs(a.x) > 0.7 ? new THREE.Vector3(0, 0.75, 0.66) : new THREE.Vector3(0.2, 1, 0.1);
      n.addScaledVector(a, -n.dot(a)).normalize();
    }
    const mid = V(P[0], [0, 0, 0]).add(V(P[1], [0, 0, 0])).multiplyScalar(0.5);
    return { dir: n.normalize(), target: mid };
  }

  return { data, near, setMode, select, step, update, state, words, sliceFor, drawOnSlice, faceOn, rowsOf, colors: P3,
    solo(r) { solo = r; onChange(state()); requestRender(); },
    mesh: () => (group ? group.userData.you : null),
    setStd(v) { if (group) group.userData.std.visible = v; requestRender(); },
    refresh() { build(); depthKey = ''; requestRender(); },
    layout: () => layoutInfo, dispose() { clear3d(); svg.remove(); rt && rt.dispose(); } };
}
