// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// section.js: body-section for the ACE app. Layer PEEL, standard-view CUBE, SECTION handle (3 directions, filled cuts), SLICE IN PLACE.
// One module, three.js only (passed in). Plug-in notes: README-PLUGIN.md. Public data only.
//
//   const sec = createSection({ THREE, scene, camera, mesh, mats:[matBase, matDetail], parts, faceToPart, host, skinUrl:'data/skin.bin' });
//   host = { cam, requestRender(), goTo(target,ms), fullView(), fit(wMM,hMM), winRect(), theme() -> {ink,paper,gray,paperMode}, }
//
// Needs from the host shader (ACE's): attribute aPart, uniform uN, varyings vCol vKnown vPart, uniforms uGray uInk uPaper uPaperMode.
const LAYERS = ['skin', 'fat', 'muscle', 'ribs', 'organs', 'vessels', 'spine'];
const DIRS = {   // which side goes, and the straight view that looks at the cut
  front:  { axis: 2, s: +1, name: 'Front to back',  yaw: 0,             pitch: 0,            u: [1, 0, 0],  v: [0, 1, 0] },
  side:   { axis: 0, s: +1, name: 'Side to side',   yaw: Math.PI / 2,   pitch: 0,            u: [0, 0, -1], v: [0, 1, 0] },
  across: { axis: 1, s: -1, name: 'Across',         yaw: 0,             pitch: -Math.PI / 2, u: [1, 0, 0],  v: [0, 0, 1] },
};
const ORDER = ['front', 'side', 'across'];
const VIEWS = { front: [0, 0], back: [Math.PI, 0], left: [Math.PI / 2, 0], right: [-Math.PI / 2, 0], top: [0, Math.PI / 2], bottom: [0, -Math.PI / 2] };

const CSS = `
.sec-ui{position:fixed;inset:0;z-index:6;pointer-events:none;--sf:var(--face,#25282b);--sh:var(--hi,#5b6168);--sl:var(--lo,#050606);--sm:var(--mid,#3a3e43);--st:var(--txt,#f1fbf8);--sa:var(--acc,#ffb347);--sg:var(--tbg1,#0e3b47);--sx:var(--ttx,#b9f6ff);font:13px/1.2 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;touch-action:none}
.sec-ui *{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent;touch-action:none}
.sec-rail{position:absolute;width:46px;pointer-events:auto}
.sec-track{position:absolute;left:21px;top:0;bottom:0;width:4px;background:var(--sl);border:1px solid var(--sh);border-color:var(--sl) var(--sh) var(--sh) var(--sl);opacity:.9}
.sec-tick{pointer-events:none;position:absolute;left:14px;width:18px;height:2px;background:var(--st);opacity:.55;transform:translateY(-1px)}
.sec-tick.slice{left:9px;width:28px;height:6px;margin-top:-3px;background:var(--sa);opacity:.95;border-radius:3px}
.sec-tickhit{position:absolute;left:0;width:46px;height:30px;margin-top:-15px;background:none;border:0;padding:0;pointer-events:auto}
.sec-h{z-index:2;position:absolute;left:3px;width:40px;height:40px;margin-top:-20px;display:grid;place-items:center;background:var(--sf);color:var(--st);border:2px solid;border-color:var(--sh) var(--sl) var(--sl) var(--sh);box-shadow:inset -1px -1px 0 var(--sm);border-radius:8px;cursor:grab}
.sec-h svg{width:26px;height:26px;pointer-events:none}
.sec-lab{z-index:3;position:absolute;top:0;padding:3px 7px;white-space:nowrap;background:var(--sg);color:var(--sx);border:1px solid var(--sh);font-weight:700;font-size:13px;letter-spacing:.02em;opacity:0;transition:opacity .25s;pointer-events:none;transform:translateY(-50%);border-radius:4px}
.sec-cube{position:absolute;width:64px;height:64px;pointer-events:auto;perspective:230px}
.sec-cube i{position:absolute;left:12px;top:12px;width:40px;height:40px;transform-style:preserve-3d;display:block}
.sec-cube b{position:absolute;inset:0;display:grid;place-items:center;font-size:8.5px;font-weight:700;letter-spacing:0;background:var(--sf);color:var(--st);border:1px solid var(--sh);backface-visibility:hidden;-webkit-backface-visibility:hidden;text-transform:uppercase;cursor:pointer}
.sec-cube b.on{background:var(--sg);color:var(--sx);border-color:var(--sx)}
.sec-cap{position:absolute;display:none;pointer-events:auto;background:var(--sf);color:var(--st);border:2px solid;border-color:var(--sh) var(--sl) var(--sl) var(--sh);padding:5px 6px;font-size:12px;line-height:1.25;max-width:min(92vw,520px);align-items:center;gap:6px}
.sec-cap.on{display:flex}
.sec-ui.small .sec-lab{display:none}
.sec-ui.small .sec-cube{transform:scale(.72);transform-origin:100% 0}
.sec-cap span{flex:1;min-width:0}
.sec-cap button{flex:none;width:36px;height:34px;background:var(--sf);color:var(--st);border:2px solid;border-color:var(--sh) var(--sl) var(--sl) var(--sh);font-size:16px;padding:0;cursor:pointer}
.sec-cap button[disabled]{opacity:.35}
.sec-card canvas{width:100%;height:auto;display:block;background:#000;border:1px solid var(--sl)}
.sec-card p{margin:4px 0 0;font-size:13px;color:var(--st)}
`;

const VERT_HEAD = `uniform sampler2D uSecTex; varying vec3 sP; varying float sA;\nvoid main(){ sP = position; sA = texture2D(uSecTex, vec2((aPart + 0.5) / uN, 0.5)).r;`;
const FRAG_DECL = `uniform float uSecOn; uniform vec3 uSecN; uniform float uSecD; varying vec3 sP; varying float sA;
float secBayer(vec2 p){ vec2 q = mod(floor(p), 4.0); float a = mod(q.x, 2.0), b = floor(q.x / 2.0), c = mod(q.y, 2.0), d = floor(q.y / 2.0);
  return (abs(a - c) * 8.0 + c * 4.0 + abs(b - d) * 2.0 + d + 0.5) / 16.0; }
vec3 secFill(float sd){
  vec3 c = vCol; float dep = clamp(-sd / 260.0, 0.0, 0.16);
  if(uPaperMode < 0.5){
    if(vKnown < 0.25) c = uGray * 1.25; else if(vKnown < 0.75) c = mix(uGray * 1.7, c, 0.45) * 0.86;
    c *= (0.97 - dep);
  } else {
    c = mix(c * 0.82, uPaper, 0.22); c = mix(c, uInk, 0.08 + dep); if(vKnown < 0.25) c = mix(c, uPaper, 0.6);
  }
  float e = fwidth(vPart);
  return mix(c, uInk, clamp(e * 4.0, 0.0, 0.85));
}
void main(){
  if(sA < 0.004 || vW < 0.01) discard;
  if(sA < 0.996 && sA <= secBayer(gl_FragCoord.xy)) discard;
  if(uSecOn > 0.5){
    float sd = dot(sP, uSecN) - uSecD;
    if(sd > 0.0) discard;
    if(!gl_FrontFacing){ gl_FragColor = vec4(secFill(sd), 1.0); return; }
  }`;

const SHELL_V = `varying vec3 vN; varying vec3 vV; varying vec3 sP;
void main(){ sP = position; vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = mv.xyz; vN = normalize(normalMatrix * normal); gl_Position = projectionMatrix * mv; }`;
const SHELL_F = `precision highp float;
uniform vec3 uCol; uniform vec3 uFill; uniform float uAlpha; uniform float uSecOn; uniform vec3 uSecN; uniform float uSecD; uniform float uPaperMode; uniform vec3 uInk; uniform vec3 uPaper;
varying vec3 vN; varying vec3 vV; varying vec3 sP;
float secBayer(vec2 p){ vec2 q = mod(floor(p), 4.0); float a = mod(q.x, 2.0), b = floor(q.x / 2.0), c = mod(q.y, 2.0), d = floor(q.y / 2.0);
  return (abs(a - c) * 8.0 + c * 4.0 + abs(b - d) * 2.0 + d + 0.5) / 16.0; }
void main(){
  if(uAlpha < 0.004) discard;
  if(uAlpha < 0.996 && uAlpha <= secBayer(gl_FragCoord.xy)) discard;
  if(uSecOn > 0.5){
    float sd = dot(sP, uSecN) - uSecD;
    if(sd > 0.0) discard;
    if(!gl_FrontFacing){ vec3 f = uPaperMode > 0.5 ? mix(uFill * 0.85, uPaper, 0.2) : uFill; gl_FragColor = vec4(f, 1.0); return; }
  }
  vec3 n = normalize(vN); if(!gl_FrontFacing) n = -n;
  vec3 V = normalize(-vV); float ndv = clamp(dot(n, V), 0.0, 1.0);
  vec3 Lk = normalize(vec3(-0.5, 0.72, 0.62));
  float wrap = clamp((dot(n, Lk) + 0.4) / 1.4, 0.0, 1.0);
  vec3 hemi = mix(vec3(0.22, 0.18, 0.15), vec3(0.62, 0.66, 0.74), n.y * 0.5 + 0.5);
  vec3 lit = uCol * (hemi * 0.52 + vec3(1.0, 0.96, 0.9) * 0.86 * wrap);
  lit += vec3(1.0, 0.97, 0.92) * 0.16 * pow(max(dot(n, normalize(Lk + V)), 0.0), 30.0);
  lit += uCol * pow(1.0 - ndv, 3.0) * 0.16;
  vec3 col;
  if(uPaperMode < 0.5){ col = lit / (1.0 + 0.12 * lit); }
  else {
    float L = clamp(dot(lit, vec3(0.3, 0.59, 0.11)) * 1.15, 0.0, 1.0);
    col = mix(uInk, uPaper, smoothstep(0.05, 0.92, pow(L, 0.85))); col = mix(col, col * (0.5 + uCol * 0.8), 0.35);
    col = mix(col, uInk, clamp(smoothstep(0.86, 0.9, 1.0 - ndv) * 0.8, 0.0, 0.85));
  }
  gl_FragColor = vec4(col, 1.0);
}`;

export function createSection(o) {
  const { THREE, scene, camera, mesh, mats, parts, faceToPart, host } = o;
  const N = parts.length;
  const geo = mesh.geometry, P = geo.attributes.position.array, IDX = geo.index.array;
  const box = geo.boundingBox || (geo.computeBoundingBox(), geo.boundingBox);
  const lo3 = [box.min.x, box.min.y, box.min.z], hi3 = [box.max.x, box.max.y, box.max.z];
  const $el = (tag, cls, parent) => { const e = document.createElement(tag); if (cls) e.className = cls; if (parent) parent.appendChild(e); return e; };

  const S = {
    peel: o.peel != null ? o.peel : 2,      // 0..6, whole numbers = solid steps, between = the layer in between is fading
    dir: o.dir || 'front', t: 0,            // cut depth 0 (none) .. 1 (through)
    busy: false, lite: false, slices: [], slice: null, sliceOpacity: 1, picked: -1,
    on: { sliceTap: null, change: null },
  };

  /* ---------- which layer each part belongs to ---------- */
  const layerOf = (p) => p.layer === 'skin' ? 0 : p.layer === 'fat' ? 1 : p.layer === 'joint' ? (/costal/i.test(p.label) ? 3 : 6) : p.layer === 'muscle' ? 2 : p.layer === 'vessel' ? 5 : (p.layer === 'organ' || p.layer === 'nerve') ? 4
    : p.layer === 'bone' ? ((/ rib$|^(left |right )?(clavicle|scapula|hip bone|sternum)/i.test(p.label) || p.skull) ? 3 : 6) : 4;
  const partLayer = new Uint8Array(N); for (const p of parts) partLayer[p.i] = layerOf(p);
  const alpha = new Float32Array(N).fill(1);
  const layerA = new Float32Array(7).fill(1);
  const texData = new Float32Array(N * 4);
  const tex = new THREE.DataTexture(texData, N, 1, THREE.RGBAFormat, THREE.FloatType); tex.minFilter = tex.magFilter = THREE.NearestFilter; tex.needsUpdate = true;

  /* ---------- shared uniforms and the shader patch (works on the host's own materials) ---------- */
  const U = { uSecOn: { value: 0 }, uSecN: { value: new THREE.Vector3(0, 0, 1) }, uSecD: { value: 0 }, uSecTex: { value: tex } };
  function patch(m) {
    if (m.userData.secPatched) return;
    const v = m.vertexShader.replace('void main(){', VERT_HEAD), f = m.fragmentShader.replace('void main(){', FRAG_DECL);
    if (v === m.vertexShader || f === m.fragmentShader) { console.warn('section.js: host shader has no "void main(){" to patch'); return; }
    m.vertexShader = v; m.fragmentShader = f; Object.assign(m.uniforms, U); m.userData.secPatched = true; m.needsUpdate = true;
  }
  for (const m of mats) patch(m);

  /* ---------- the two stand-in shells: skin and fat (the public set has neither) ---------- */
  const shells = [];
  const shellDefs = [{ col: [0.80, 0.58, 0.47], fill: [0.90, 0.76, 0.40], layer: 0 }, { col: [0.93, 0.80, 0.42], fill: [0.62, 0.36, 0.32], layer: 1 }];
  const shellMat = (d) => new THREE.ShaderMaterial({ vertexShader: SHELL_V, fragmentShader: SHELL_F, side: THREE.DoubleSide, uniforms: Object.assign({
    uCol: { value: new THREE.Vector3(...d.col) }, uFill: { value: new THREE.Vector3(...d.fill) }, uAlpha: { value: 1 }, uPaperMode: { value: 0 },
    uInk: { value: new THREE.Vector3() }, uPaper: { value: new THREE.Vector3() } }, { uSecOn: U.uSecOn, uSecN: U.uSecN, uSecD: U.uSecD }) });
  async function loadShells(url) {
    try {
      const buf = await fetch(url).then(r => { if (!r.ok) throw new Error(url); return r.arrayBuffer(); });
      const dv = new DataView(buf); if (dv.getUint32(0, true) !== 0x314e4b53) throw new Error('not SKN1');
      const n = dv.getUint32(4, true); let off = 8;
      for (let k = 0; k < n; k++) {
        const nv = dv.getUint32(off, true), nf = dv.getUint32(off + 4, true); off += 8;
        const pos = new Float32Array(buf.slice(off, off + nv * 12)); off += nv * 12;
        const idx = new Uint32Array(buf.slice(off, off + nf * 12)); off += nf * 12;
        const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setIndex(new THREE.BufferAttribute(idx, 1)); g.computeVertexNormals();
        const d = shellDefs[k], m = shellMat(d), me = new THREE.Mesh(g, m); me.frustumCulled = false; me.renderOrder = 0;
        scene.add(me); shells.push({ mesh: me, mat: m, layer: d.layer, pos, idx, shellId: N + k });
      }
      applyPeel(); cutters.length = 0; cutDirty = true; host.requestRender();
    } catch (e) { console.warn('section.js: no skin shells (' + e.message + '); peel starts at muscle'); }
  }

  /* ---------- peel ---------- */
  function applyPeel() {
    if (typeof showLabs === 'function') showLabs();
    const t = S.peel;
    for (let k = 0; k < 7; k++) layerA[k] = Math.max(0, Math.min(1, k + 1 - t)); // layer k is gone at t >= k+1, solid at t <= k
    for (let i = 0; i < N; i++) { alpha[i] = layerA[partLayer[i]]; texData[i * 4] = alpha[i]; }
    tex.needsUpdate = true;
    for (const s of shells) s.mat.uniforms.uAlpha.value = layerA[s.layer];
    cutDirty = true; host.requestRender();
  }

  /* ---------- the cut plane ---------- */
  const dirInfo = () => { const d = DIRS[S.dir]; return S.flip ? { ...d, s: -d.s, yaw: d.yaw + Math.PI, pitch: -d.pitch } : d; };
  const aimAt = () => { const fv = host.fullView(), o = { tx: fv.tx, ty: fv.ty, tz: fv.tz }; if (S.t > 0.0008) o[['tx', 'ty', 'tz'][dirInfo().axis]] = depthMM(); return o; };
  const depthMM = () => { const d = dirInfo(), a = d.axis; return d.s > 0 ? hi3[a] - S.t * (hi3[a] - lo3[a]) : lo3[a] + S.t * (hi3[a] - lo3[a]); };
  const tOfDepth = (mm) => { const d = dirInfo(), a = d.axis; return Math.max(0, Math.min(1, d.s > 0 ? (hi3[a] - mm) / (hi3[a] - lo3[a]) : (mm - lo3[a]) / (hi3[a] - lo3[a]))); };
  let cutDirty = true, lastKey = '';
  function applyPlane() {
    if (typeof showLabs === 'function') showLabs();
    const d = dirInfo(), mm = depthMM(), on = S.t > 0.0008;
    U.uSecOn.value = on ? 1 : 0;
    U.uSecN.value.set(0, 0, 0).setComponent(d.axis, d.s); U.uSecD.value = d.s * mm;
    if (on) { // the camera target rides with the plane, so the cut face stays centred
      const c = host.cam; const k = ['tx', 'ty', 'tz'][d.axis]; c[k] = mm;
    }
    cutDirty = true; updateSliceForPlane(); host.requestRender();
  }

  /* ---------- cut outlines: the real edge of every part at the plane, from the same mesh the body is drawn from ---------- */
  const cutters = [];   // one per axis, built when needed, one at a time
  function buildBins(pos, idx, axis, partOf) {
    const BW = 3, nb = Math.ceil((hi3[axis] - lo3[axis] + 90) / BW) + 2, lo = lo3[axis] - 45, nt = idx.length / 3;
    const cnt = new Int32Array(nb + 1);
    const range = (f) => { const a = pos[idx[f * 3] * 3 + axis], b = pos[idx[f * 3 + 1] * 3 + axis], c = pos[idx[f * 3 + 2] * 3 + axis]; return [Math.max(0, Math.floor((Math.min(a, b, c) - lo) / BW)), Math.min(nb - 1, Math.floor((Math.max(a, b, c) - lo) / BW))]; };
    for (let f = 0; f < nt; f++) { const [a, b] = range(f); for (let k = a; k <= b; k++) cnt[k + 1]++; }
    for (let k = 0; k < nb; k++) cnt[k + 1] += cnt[k];
    const fill = cnt.slice(0, nb), list = new Int32Array(cnt[nb]);
    for (let f = 0; f < nt; f++) { const [a, b] = range(f); for (let k = a; k <= b; k++) list[fill[k]++] = f; }
    return { pos, idx, axis, BW, lo, nb, cnt, list, partOf };
  }
  function ensureCutters() {
    const ax = dirInfo().axis;
    if (cutters.length && cutters[0].axis === ax) return;
    cutters.length = 0;
    cutters.push(buildBins(P, IDX, ax, (f) => faceToPart[f]));
    for (const s of shells) cutters.push(buildBins(s.pos, s.idx, ax, () => s.shellId));
  }
  let seg = new Float32Array(3 * 2 * 4096), nseg = 0, segPart = new Int32Array(4096);
  function gatherSegments(d) {
    ensureCutters(); nseg = 0; const ax = dirInfo().axis, a1 = (ax + 1) % 3, a2 = (ax + 2) % 3;
    for (const c of cutters) {
      const bi = Math.floor((d - c.lo) / c.BW); if (bi < 0 || bi >= c.nb) continue;
      const pos = c.pos, idx = c.idx;
      for (let q = c.cnt[bi]; q < c.cnt[bi + 1]; q++) {
        const f = c.list[q], part = c.partOf(f);
        if ((part < N ? alpha[part] : layerA[shells[part - N].layer]) < 0.5 || (part < N && host.shown && !host.shown(part))) continue;
        const i0 = idx[f * 3] * 3, i1 = idx[f * 3 + 1] * 3, i2 = idx[f * 3 + 2] * 3;
        const h0 = pos[i0 + ax] - d, h1 = pos[i1 + ax] - d, h2 = pos[i2 + ax] - d;
        let n = 0, ox = 0, oy = 0, oz = 0, px = 0, py = 0, pz = 0;
        const edge = (ia, ha, ib, hb) => {
          if ((ha < 0) === (hb < 0)) return; const k = ha / (ha - hb);
          const x = pos[ia] + (pos[ib] - pos[ia]) * k, y = pos[ia + 1] + (pos[ib + 1] - pos[ia + 1]) * k, z = pos[ia + 2] + (pos[ib + 2] - pos[ia + 2]) * k;
          if (n === 0) { ox = x; oy = y; oz = z; } else { px = x; py = y; pz = z; } n++;
        };
        edge(i0, h0, i1, h1); edge(i1, h1, i2, h2); edge(i2, h2, i0, h0);
        if (n !== 2) continue;
        if ((nseg + 1) * 6 > seg.length) { const s2 = new Float32Array(seg.length * 2); s2.set(seg); seg = s2; const p2 = new Int32Array(segPart.length * 2); p2.set(segPart); segPart = p2; }
        const o6 = nseg * 6; seg[o6] = ox; seg[o6 + 1] = oy; seg[o6 + 2] = oz; seg[o6 + 3] = px; seg[o6 + 4] = py; seg[o6 + 5] = pz; segPart[nseg] = part; nseg++;
      }
    }
  }
  // thin lines while dragging; slim ribbons (constant width on the screen) at rest
  const lineGeo = new THREE.BufferGeometry(); lineGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(3 * 2 * 4096), 3)); lineGeo.setDrawRange(0, 0);
  const lineMat = new THREE.LineBasicMaterial({ color: 0x0b0806, depthTest: true });
  const lines = new THREE.LineSegments(lineGeo, lineMat); lines.frustumCulled = false; lines.renderOrder = 5; lines.visible = false; scene.add(lines);
  const ribGeo = new THREE.BufferGeometry(); ribGeo.setDrawRange(0, 0);
  const ribMat = new THREE.MeshBasicMaterial({ color: 0x0b0806, side: THREE.DoubleSide, depthTest: true });
  const rib = new THREE.Mesh(ribGeo, ribMat); rib.frustumCulled = false; rib.renderOrder = 5; rib.visible = false; scene.add(rib);
  function setBuf(g, name, arr, n, itemSize) {
    let at = g.attributes[name];
    if (!at || at.array.length < arr.length) { at = new THREE.BufferAttribute(new Float32Array(arr.length), itemSize); g.setAttribute(name, at); }
    at.array.set(arr.subarray(0, n * itemSize)); at.needsUpdate = true; return at;
  }
  let pxPerMM = 0.3, ribW = 0, ribBuf = new Float32Array(0), ribIdx = null;
  function rebuildLines() {
    const on = U.uSecOn.value > 0.5; lines.visible = rib.visible = false;
    if (!on || (S.slice && S.sliceOpacity > 0.6 && S.slice.img)) return;
    const d = dirInfo(), mm = depthMM(), ax = d.axis, off = -d.s * 0.35;   // a hair toward the viewer
    gatherSegments(mm);
    if (S.busy || S.lite) {
      const arr = new Float32Array(nseg * 6);
      for (let i = 0; i < nseg; i++) { for (let k = 0; k < 6; k++) arr[i * 6 + k] = seg[i * 6 + k]; arr[i * 6 + ax] += off; arr[i * 6 + 3 + ax] += off; }
      setBuf(lineGeo, 'position', arr, nseg * 2, 3); lineGeo.setDrawRange(0, nseg * 2); lines.visible = true; return;
    }
    const w = 0.5 * 0.8 / Math.max(pxPerMM, 1e-4), a1 = (ax + 1) % 3, a2 = (ax + 2) % 3;
    const vb = new Float32Array(nseg * 12), ib = new Uint32Array(nseg * 6);
    for (let i = 0; i < nseg; i++) {
      const o6 = i * 6; let dx = seg[o6 + 3 + a1] - seg[o6 + a1], dz = seg[o6 + 3 + a2] - seg[o6 + a2]; const L = Math.hypot(dx, dz) || 1;
      const nx = -dz / L * w, nz = dx / L * w, ex = dx / L * w * 0.6, ez = dz / L * w * 0.6;
      const pts = [[seg[o6], seg[o6 + 1], seg[o6 + 2], -1], [seg[o6 + 3], seg[o6 + 4], seg[o6 + 5], 1]];
      for (let e = 0; e < 2; e++) for (let sgn = -1; sgn <= 1; sgn += 2) {
        const v = i * 12 + (e * 2 + (sgn < 0 ? 0 : 1)) * 3, p = pts[e], sx = pts[e][3];
        vb[v] = p[0]; vb[v + 1] = p[1]; vb[v + 2] = p[2];
        vb[v + a1] += sgn * nx + sx * ex; vb[v + a2] += sgn * nz + sx * ez; vb[v + ax] += off;
      }
      const b = i * 4; ib.set([b, b + 1, b + 2, b + 1, b + 3, b + 2], i * 6);
    }
    setBuf(ribGeo, 'position', vb, nseg * 4, 3);
    ribGeo.setIndex(new THREE.BufferAttribute(ib, 1)); ribGeo.setDrawRange(0, nseg * 6); rib.visible = true;
  }

  /* ---------- UI shell ---------- */
  const style = $el('style'); style.textContent = CSS; document.head.appendChild(style);
  const ui = $el('div', 'sec-ui'); document.body.appendChild(ui);
  for (const ev of ['pointerdown', 'pointermove', 'pointerup', 'pointercancel']) ui.addEventListener(ev, (e) => e.stopPropagation());   // the host's gestures never see these
  const svg = (inner) => `<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">${inner}</svg>`;
  const ICON = {
    peel: svg('<path d="M4 8l10-4 10 4-10 4z"/><path d="M4 14l10 4 10-4"/><path d="M4 20l10 4 10-4"/>'),
    front: svg('<path d="M5 9l9-4 9 4v10l-9 4-9-4z" opacity=".45"/><path d="M5 9l9 4 9-4M14 13v10" opacity=".45"/><path d="M3 12h22v6H3z" fill="currentColor" fill-opacity=".35"/>'),
    side: svg('<path d="M5 9l9-4 9 4v10l-9 4-9-4z" opacity=".45"/><path d="M5 9l9 4 9-4M14 13v10" opacity=".45"/><path d="M14 3v22" stroke-width="3.2"/>'),
    across: svg('<path d="M5 9l9-4 9 4v10l-9 4-9-4z" opacity=".45"/><path d="M5 9l9 4 9-4M14 13v10" opacity=".45"/><path d="M3 14l11-5 11 5-11 5z" fill="currentColor" fill-opacity=".4"/>'),
  };
  function makeRail(side) {
    const r = $el('div', 'sec-rail', ui), tr = $el('div', 'sec-track', r), h = $el('div', 'sec-h', r), lab = $el('div', 'sec-lab', r);
    return { r, tr, h, lab, side, ticks: [] };
  }
  const peelR = makeRail('left'), cutR = makeRail('right');
  peelR.h.innerHTML = ICON.peel; peelR.h.setAttribute('aria-label', 'peel layers');
  cutR.h.setAttribute('aria-label', 'section: drag to cut, tap to change direction');
  for (let k = 0; k < 7; k++) { const t = $el('div', 'sec-tick', peelR.r); peelR.ticks.push(t); }

  function drag(rail, get, set, onTap) {
    let st = null;
    rail.h.addEventListener('pointerdown', (e) => { rail.h.setPointerCapture(e.pointerId); st = { y0: e.clientY, moved: 0 }; S.busy = true; S.lite = true; host.setLite && host.setLite(true); e.preventDefault(); });
    rail.h.addEventListener('pointermove', (e) => {
      if (!st) return; st.moved = Math.max(st.moved, Math.abs(e.clientY - st.y0));
      const b = rail.tr.getBoundingClientRect(); set(Math.max(0, Math.min(1, (e.clientY - b.top) / b.height)), true);
    });
    const end = (e) => { if (!st) return; const moved = st.moved; st = null; S.busy = false; S.lite = false; host.setLite && host.setLite(false); if (moved < 6 && onTap) onTap(); else set(null, false); cutDirty = true; host.requestRender(); };
    rail.h.addEventListener('pointerup', end); rail.h.addEventListener('pointercancel', end);
    rail.tr.parentElement.addEventListener('pointerdown', (e) => { if (e.target !== rail.r) return; const b = rail.tr.getBoundingClientRect(); set(Math.max(0, Math.min(1, (e.clientY - b.top) / b.height)), false); });
  }
  // peel: the rail runs over the layers that exist. Without skin and fat shells (none made up) it starts at muscle.
  const minPeel = (o.skinUrl || o.hasSkin) ? 0 : 2, span = 6 - minPeel;
  let snapRaf = 0;
  function peelTo(v, ease) {
    cancelAnimationFrame(snapRaf);
    if (!ease) { S.peel = v; applyPeel(); layoutRails(); return; }
    const from = S.peel, t0 = performance.now(); const step = (now) => { const k = Math.min(1, (now - t0) / 220); S.peel = from + (v - from) * (1 - Math.pow(1 - k, 3)); applyPeel(); layoutRails(); if (k < 1) snapRaf = requestAnimationFrame(step); }; snapRaf = requestAnimationFrame(step);
  }
  drag(peelR, null, (f, live) => { if (f == null) peelTo(Math.round(S.peel), true); else if (live) { S.peel = minPeel + f * span; applyPeel(); layoutRails(); } else peelTo(Math.round(minPeel + f * span), true); }, null);
  let cutDirTick = 0;
  drag(cutR, null, (f, live) => { if (f == null) return; setCut(1 - f); }, () => cycleDir());
  function setCut(t) { S.t = t < 0.012 ? 0 : t; applyPlane(); layoutRails(); S.on.change && S.on.change(state()); }
  function cycleDir() { setDir(ORDER[(ORDER.indexOf(S.dir) + 1) % 3], true); }
  function setDir(d, flash) {
    S.flip = false; S.dir = d; cutters.length = 0; cutR.h.innerHTML = ICON[d]; cutDirty = true;
    if (S.t === 0) S.t = 0.0;      // direction can be chosen with no cut yet
    const dd = DIRS[d]; applyPlane(); host.goTo({ ...aimAt(), yaw: dd.yaw, pitch: dd.pitch, dist: Math.min(host.fullView().dist, ...(host.fitCut ? [host.fitCut(d)] : [1e9])), shift: 0 }, 520);
     layoutRails(); if (flash) flashLab(dd.name);
    S.on.change && S.on.change(state());
  }
  let flashT = 0; const showLabs = () => { peelR.lab.style.opacity = cutR.lab.style.opacity = 1; clearTimeout(flashT); flashT = setTimeout(() => { if (!S.busy) peelR.lab.style.opacity = cutR.lab.style.opacity = 0; }, 1800); };
  const flashLab = showLabs;
  cutR.h.innerHTML = ICON[S.dir];

  /* ---------- layout: rails sit inside the host's window, away from the note box ---------- */
  const CUBE = 64;
  function layoutRails() {
    const R = host.winRect(), H = Math.max(40, Math.min(R.height * 0.5, 300, R.height - 96)), top = R.top + Math.min(78, Math.max(24, R.height - H - 24));
    ui.classList.toggle('small', R.height < 260);
    for (const rl of [peelR, cutR]) { rl.r.style.top = top + 'px'; rl.r.style.height = H + 'px'; rl.r.style.left = (rl === peelR ? R.left + 4 : R.right - 50) + 'px'; }
    const pf = (S.peel - minPeel) / span; peelR.h.style.top = pf * H + 'px'; peelR.lab.style.top = pf * H + 'px'; peelR.lab.style.left = '50px';
    peelR.ticks.forEach((t, k) => { t.style.display = k < minPeel ? 'none' : ''; t.style.top = (k - minPeel) / span * H + 'px'; });
    const whole = Math.abs(S.peel - Math.round(S.peel)) < 0.02;
    peelR.lab.textContent = whole ? LAYERS[Math.round(S.peel)] : LAYERS[Math.floor(S.peel)] + ' fading';
    const cf = 1 - S.t; cutR.h.style.top = cf * H + 'px'; cutR.lab.style.top = cf * H + 'px'; cutR.lab.style.left = 'auto'; cutR.lab.style.right = '50px';
    cutR.lab.textContent = S.t > 0 ? dirInfo().name : 'no cut';
    // slice ticks on the cut rail
    const tickKey = [S.dir, H, ...S.slices.map((q) => q.id)].join(); if (tickKey !== lastTicks) { lastTicks = tickKey;
    for (const t of cutTicks.splice(0)) t.remove();
    for (const sl of S.slices) {
      if (sl.dir !== S.dir) continue; const f = 1 - tOfDepth(sl.pos);
      const tk = $el('div', 'sec-tick slice', cutR.r); tk.style.top = f * H + 'px'; cutTicks.push(tk);
      const hit = $el('button', 'sec-tickhit', cutR.r); hit.style.top = f * H + 'px'; hit.setAttribute('aria-label', 'slice ' + (sl.ref && sl.ref.n || '')); hit.addEventListener('click', () => api.openSlice(sl)); cutTicks.push(hit);
    }
    }
    cube.el.style.left = (R.right - CUBE - 4) + 'px'; cube.el.style.top = (R.top + 6) + 'px';
    const cp = cap; cp.style.left = Math.max(8, R.left + 4) + 'px'; cp.style.bottom = 'auto'; cp.style.top = (R.top + 78 + H + 10) + 'px';
  }
  const cutTicks = []; let lastTicks = '';

  /* ---------- standard views: one small cube ---------- */
  const cube = { el: $el('div', 'sec-cube', ui), faces: {} };
  const cubeBox = $el('i', '', cube.el); cubeBox.style.transform = 'none';
  const FACE_T = { front: 'translateZ(20px)', back: 'rotateY(180deg) translateZ(20px)', left: 'rotateY(90deg) translateZ(20px)', right: 'rotateY(-90deg) translateZ(20px)', top: 'rotateX(90deg) translateZ(20px)', bottom: 'rotateX(-90deg) translateZ(20px)' };
  for (const k of Object.keys(VIEWS)) { const f = $el('b', '', cubeBox); f.textContent = k; f.style.transform = FACE_T[k]; f.dataset.view = k; cube.faces[k] = f; f.addEventListener('click', () => api.view(k)); }
  let cubeKey = '';
  function updateCube() {
    const e = camera.matrixWorld.elements, ax = [e[0], e[1], e[2]], ay = [e[4], e[5], e[6]], az = [e[8], e[9], e[10]], R = [ax, ay, az], f = [1, -1, 1];
    const m = []; for (let c = 0; c < 3; c++) { for (let r = 0; r < 3; r++) m.push(f[r] * R[r][c] * f[c]); m.push(0); } m.push(0, 0, 0, 1);
    const key = m.map(v => v.toFixed(3)).join(); if (key === cubeKey) return; cubeKey = key;
    cubeBox.style.transform = 'rotateX(-16deg) rotateY(20deg) matrix3d(' + m.map(v => +v.toFixed(5)).join(',') + ')';   // the small fixed tilt only shows it is a cube; the views themselves are exact
    const c = host.cam;
    for (const [k, [yw, pt]] of Object.entries(VIEWS)) { const dy = Math.abs((((c.yaw - yw) % (2 * Math.PI)) + 3 * Math.PI) % (2 * Math.PI) - Math.PI), flat = Math.abs(pt) > 1.5; cube.faces[k].classList.toggle('on', Math.abs(c.pitch - pt) < 0.06 && (flat || dy < 0.06)); }
  }

  /* ---------- slice in place ---------- */
  const cap = $el('div', 'sec-cap', ui); const capTxt = $el('span', '', cap), capPrev = $el('button', '', cap), capNext = $el('button', '', cap);
  capPrev.textContent = '‹'; capNext.textContent = '›'; capPrev.setAttribute('aria-label', 'previous slice'); capNext.setAttribute('aria-label', 'next slice');
  capPrev.onclick = () => stepSlice(-1); capNext.onclick = () => stepSlice(1);
  const imgMat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, transparent: true, toneMapped: false, depthWrite: true });
  const imgMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), imgMat); imgMesh.matrixAutoUpdate = false; imgMesh.visible = false; imgMesh.frustumCulled = false; imgMesh.renderOrder = 3; scene.add(imgMesh);
  const layerRGB = { 2: '#e8826f', 3: '#f2ead0', 4: '#ffc15a', 5: '#6fb3ff', 6: '#f2ead0' };
  const loadImg = (sl) => sl.img ? Promise.resolve(sl.img) : new Promise((res, rej) => { const im = new Image(); im.crossOrigin = 'anonymous'; im.onload = () => { sl.img = im; res(im); }; im.onerror = rej; im.src = sl.url; });
  // the picture with the outline of every part laid on it; the picked part brighter and thicker. Outlines are the parts' own cut edges, never redrawn.
  function sliceCanvas(sl, pickedPart, width) {
    const im = sl.img, W = width || im.naturalWidth, k = W / im.naturalWidth, cv = document.createElement('canvas'); cv.width = W; cv.height = Math.round(im.naturalHeight * k);
    const g = cv.getContext('2d'); g.drawImage(im, 0, 0, cv.width, cv.height); g.lineCap = 'round';
    const byId = {}; for (const p of parts) byId[p.id] = p;
    const draw = (id, bright) => { const segs = sl.outlines && sl.outlines[id]; if (!segs) return; const p = byId[id]; g.strokeStyle = bright ? '#ffffff' : (layerRGB[p ? partLayer[p.i] : 2] || '#e8826f'); g.globalAlpha = bright ? 1 : 0.7; g.lineWidth = bright ? 2.4 * Math.max(1, k) : 0.9 * Math.max(1, k); g.beginPath(); for (const s of segs) { g.moveTo(s[0] * k, s[1] * k); g.lineTo(s[2] * k, s[3] * k); } g.stroke(); };
    if (sl.outlines) { for (const id in sl.outlines) if (!pickedPart || id !== pickedPart.id) draw(id, false); if (pickedPart) { g.globalAlpha = 1; draw(pickedPart.id, true); } }
    return cv;
  }
  let imgTex = null;
  function paintImage() {
    const sl = S.slice; if (!sl || !sl.img) return;
    const cv = sliceCanvas(sl, S.picked >= 0 ? parts[S.picked] : null, Math.min(sl.img.naturalWidth, 768));
    if (imgTex) imgTex.dispose(); imgTex = new THREE.CanvasTexture(cv); imgTex.colorSpace = THREE.NoColorSpace; imgMat.map = imgTex; imgMat.needsUpdate = true;
  }
  function placeImage() {
    const sl = S.slice; if (!sl) { imgMesh.visible = false; return; }
    const d = dirInfo(), u = new THREE.Vector3(...d.u), v = new THREE.Vector3(...d.v), n = new THREE.Vector3().crossVectors(u, v);
    const c = new THREE.Vector3().addScaledVector(u, sl.center[0]).addScaledVector(v, sl.center[1]); c.setComponent(d.axis, sl.pos - d.s * 0.8);
    const m = new THREE.Matrix4().makeBasis(u.clone().multiplyScalar(sl.size[0]), v.clone().multiplyScalar(sl.size[1]), n); m.setPosition(c);
    if (sl.corners) { const [p0, p1, p2] = sl.corners.map((q) => new THREE.Vector3(...q)); const bu = p1.clone().sub(p0), bv = p0.clone().sub(p2), bn = new THREE.Vector3().crossVectors(bu, bv).normalize();
      const mid = p1.clone().add(p2).multiplyScalar(0.5); mid.setComponent(d.axis, mid.getComponent(d.axis) - d.s * 0.8); m.makeBasis(bu, bv, bn); m.setPosition(mid); }
    imgMesh.matrix.copy(m); imgMesh.matrixWorldNeedsUpdate = true; imgMesh.updateMatrixWorld(true); imgMesh.visible = true; imgMat.opacity = S.sliceOpacity;
  }
  function refText(sl) { const r = sl.ref || {}; const bits = [r.scan, r.date, r.series, r.n != null ? 'slice ' + r.n + (r.of ? ' of ' + r.of : '') : null].filter(Boolean); return (sl.example ? 'EXAMPLE, not a scan of a person. ' : '') + (bits.join(', ') || 'image') + (r.note ? '. ' + r.note : ''); }
  function sameDir() { return S.slices.filter(s => s.dir === (S.slice ? S.slice.dir : S.dir)).sort((a, b) => a.pos - b.pos); }
  function stepSlice(k) { const l = sameDir(), i = l.indexOf(S.slice); const j = i + k; if (j >= 0 && j < l.length) api.openSlice(l[j], true); }
  function showCaption() {
    const sl = S.slice; cap.classList.toggle('on', !!sl); if (!sl) return;
    capTxt.textContent = refText(sl); const l = sameDir(), i = l.indexOf(sl); capPrev.disabled = i <= 0; capNext.disabled = i >= l.length - 1;
  }
  function updateSliceForPlane() {   // an image within reach of the plane lays itself on it
    if (S.t <= 0) { if (S.slice && !S.slice.pinned) closeSlice(); return; }
    const mm = depthMM(); let best = null, bd = 9;
    for (const sl of S.slices) if (sl.dir === S.dir && Math.abs(sl.pos - mm) < bd) { bd = Math.abs(sl.pos - mm); best = sl; }
    if (best) { if (best !== S.slice) { S.slice = best; S.sliceOpacity = 1; loadImg(best).then(() => { if (S.slice === best) { paintImage(); placeImage(); showCaption(); layoutRails(); host.requestRender(); } }).catch(() => {}); } if (S.slice === best && best.img) placeImage(); showCaption(); }
    else if (S.slice && !S.slice.pinned) closeSlice();
  }
  function closeSlice() { S.slice = null; imgMesh.visible = false; cap.classList.remove('on'); }

  /* ---------- the frame hook and the host-facing API ---------- */
  const state = () => ({ peel: S.peel, dir: S.dir, t: S.t, depthMM: depthMM(), slice: S.slice && S.slice.id });
  const ray = new THREE.Raycaster();
  const api = {
    S, state, parts: partLayer, LAYERS, DIRS,
    /** call once per drawn frame before render; pxPerMM = screen pixels per mm at the body */
    frame(ppm) {
      pxPerMM = ppm || pxPerMM;
      const th = host.theme();
      for (const s of shells) { const u = s.mat.uniforms; u.uPaperMode.value = th.paperMode; u.uInk.value.set(...th.ink); u.uPaper.value.set(...th.paper); }
      lineMat.color.setRGB(th.ink[0] * 0.5, th.ink[1] * 0.5, th.ink[2] * 0.5); ribMat.color.copy(lineMat.color);
      const key = [S.t, S.dir, S.peel, S.busy, S.lite, Math.round(pxPerMM * 20), shells.length].join();
      if (key !== lastKey || cutDirty) { lastKey = key; cutDirty = false; rebuildLines(); }
      updateCube(); layoutRails();
    },
    /** the camera's up vector: stays valid when looking straight down or up (top and bottom views) */
    up(cam, out) { const sy = Math.sin(cam.yaw), cy = Math.cos(cam.yaw), sp = Math.sin(cam.pitch), cp = Math.cos(cam.pitch); return (out || new THREE.Vector3()).set(-sy * sp, cp, -cy * sp); },
    /** is a ray hit visible? false for the cut-away side and for peeled-off parts. h = three.js intersection with the body mesh */
    hitOK(h) { if (alpha[faceToPart[h.faceIndex]] < 0.5) return false; if (U.uSecOn.value > 0.5 && h.point.dot(U.uSecN.value) - U.uSecD.value > 0.01) return false; return true; },
    alpha(i) { return alpha[i]; },
    /** tap on the real image laid in place: returns true if the tap was used */
    tapSlice(x, y, pickedPartIndex) {
      if (!imgMesh.visible) return false; const r = host.winRect(); camera.updateMatrixWorld();
      ray.setFromCamera(new THREE.Vector2((x - r.left) / r.width * 2 - 1, -((y - r.top) / r.height * 2 - 1)), camera);
      const hit = ray.intersectObject(imgMesh, false)[0]; if (!hit) return false;
      const bodyHit = ray.intersectObject(mesh, false).filter(api.hitOK)[0]; if (bodyHit && bodyHit.distance < hit.distance - 1) return false;
      if (S.on.sliceTap) S.on.sliceTap(S.slice, hit.uv); else { S.sliceOpacity = S.sliceOpacity > 0.9 ? 0.35 : 1; imgMat.opacity = S.sliceOpacity; cutDirty = true; host.requestRender(); }
      return true;
    },
    redraw() { cutDirty = true; },
    dir: dirInfo,
    setPicked(i) { S.picked = i; if (S.slice && S.slice.img) { paintImage(); host.requestRender(); } },
    /** slices: [{id, dir:'front'|'side'|'across', pos:mm, url, size:[w,h]mm, center:[u,v]mm, outlines:{partId:[[x1,y1,x2,y2]..]} in image px, ref:{scan,date,series,n,of,note}}] */
    setSlices(list) { S.slices = list || []; layoutRails(); },
    /** open the body at this slice: cut at its place, turn straight to it, lay the image on it */
    async openSlice(sl, keepView) {
      if (typeof sl === 'string') sl = S.slices.find(s => s.id === sl); if (!sl) return;
      await loadImg(sl); S.dir = sl.dir; cutters.length = 0; cutR.h.innerHTML = ICON[sl.dir]; S.t = Math.max(0.02, tOfDepth(sl.pos)); sl.pinned = true;
      if (S.slice && S.slice !== sl) S.slice.pinned = false; S.slice = sl; S.sliceOpacity = 1;
      const dd = dirInfo(); applyPlane(); if (!keepView) host.goTo({ ...aimAt(), yaw: dd.yaw, pitch: dd.pitch, dist: host.fitCut ? host.fitCut(sl.dir) : host.fullView().dist, shift: 0 }, 520);
       paintImage(); placeImage(); showCaption(); layoutRails(); host.requestRender();
    },
    closeSlice() { if (S.slice) S.slice.pinned = false; closeSlice(); host.requestRender(); },
    /** a small card for the host's tap window: the nearest real slice through this part with its outline, and the reference. null = none */
    async card(partIndex) {
      const p = parts[partIndex]; const cands = S.slices.filter(s => s.outlines && s.outlines[p.id]); if (!cands.length) return null;
      const c = p.centre; const best = cands.sort((a, b) => Math.abs(a.pos - c[DIRS[a.dir].axis]) - Math.abs(b.pos - c[DIRS[b.dir].axis]))[0];
      await loadImg(best); const el = $el('div', 'sec-card'); el.appendChild(sliceCanvas(best, p, 640)); const t = $el('p', '', el); t.textContent = refText(best);
      const b = $el('button', '', el); b.textContent = 'Open in the body'; b.onclick = () => api.openSlice(best); return el;
    },
    /** straight standard view: front back left right top bottom */
    view(name) { const [yaw, pitch] = VIEWS[name]; const fv = host.fullView(); host.goTo({ ...fv, ...aimAt(), yaw, pitch }, 480); },
    set(opts) { if (opts.peel != null) { S.peel = opts.peel; applyPeel(); } if (opts.dir) { S.dir = opts.dir; cutters.length = 0; cutR.h.innerHTML = ICON[opts.dir]; const fv = host.fullView(); Object.assign(host.cam, { tx: fv.tx, ty: fv.ty, tz: fv.tz }); } if (opts.t != null) { S.t = opts.t < 0.012 ? 0 : opts.t; } applyPlane(); layoutRails(); host.requestRender(); },
    setDir, layout: layoutRails, dispose() { ui.remove(); style.remove(); },
    get busy() { return S.busy; }, get lite() { return S.lite; },
  };
  if (o.ownCut) cutR.r.style.display = 'none';
  applyPeel(); layoutRails(); addEventListener('resize', layoutRails);
  if (o.skinUrl) loadShells(o.skinUrl); else if (!o.hasSkin) S.peel = Math.max(S.peel, 2);
  return api;
}
